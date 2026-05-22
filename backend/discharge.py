"""Discharge Summary module — structured generation + reportlab PDF + audit.

Exposes `build_discharge_router(...)` which mounts:
    POST   /api/discharge/generate
    GET    /api/discharge/patient/{patient_id}
    GET    /api/discharge/{did}
    GET    /api/discharge/{did}/pdf
"""
from __future__ import annotations

import io
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle, StyleSheet1
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
)


class DischargeMed(BaseModel):
    drug: str
    dose: Optional[str] = ""
    route: Optional[str] = ""
    frequency: Optional[str] = ""
    duration: Optional[str] = ""
    notes: Optional[str] = ""


class DischargeHighlightedEvent(BaseModel):
    at: str
    kind: str            # ot_surgery | intervention | diagnostic | icu_transfer | transfusion | other | alert | procedure
    title: str
    detail: Optional[str] = ""


class DischargeIn(BaseModel):
    patient_id: str
    final_diagnosis: str
    course_of_stay: str
    condition_at_discharge: Optional[str] = "Stable"
    meds_on_discharge: List[DischargeMed] = []
    follow_up_plan: str = ""
    advice: Optional[str] = ""
    next_review_date: Optional[str] = None
    # Events highlighted in the summary's "Important In-Hospital Events" section
    highlighted_events: List[DischargeHighlightedEvent] = []
    # If True, also stamp `patient.discharge_date` → activates "Discharged · Locked"
    set_discharge_date: bool = True


def _fmt(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%d-%b-%Y %H:%M")
    except Exception:
        return (iso or "—")[:16]


# ──────────────────────────────────────────────────────────────────────────────
# PDF helpers — extracted from the 100-line build_discharge_pdf for readability.
# ──────────────────────────────────────────────────────────────────────────────
_HEADER_BG = colors.HexColor("#e6f1f1")
_HEADER_TX = colors.HexColor("#0d3b3b")
_GRID_CLR = colors.HexColor("#cccccc")


def _pdf_styles() -> StyleSheet1:
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle("H1", parent=styles["Title"], fontSize=16,
                              textColor=colors.HexColor("#0d3b3b"), spaceAfter=2))
    styles.add(ParagraphStyle("H2", parent=styles["Heading3"], fontSize=10.5,
                              textColor=colors.HexColor("#0d7e7e"),
                              spaceBefore=10, spaceAfter=3))
    styles.add(ParagraphStyle("Micro", parent=styles["Normal"], fontSize=7.5,
                              textColor=colors.HexColor("#666"), leading=9))
    styles.add(ParagraphStyle("Body8", parent=styles["Normal"], fontSize=9, leading=12))
    return styles


def _meds_table(meds: List[Dict[str, Any]]) -> Table:
    rows: List[List[str]] = [["Drug", "Dose", "Route", "Frequency", "Duration"]]
    for m in meds:
        rows.append([
            m.get("drug", ""), m.get("dose", ""),
            m.get("route", ""), m.get("frequency", ""),
            m.get("duration", ""),
        ])
    tbl = Table(rows, colWidths=[45 * mm, 25 * mm, 25 * mm, 30 * mm, 25 * mm])
    tbl.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 8),
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
        ("BACKGROUND", (0, 0), (-1, 0), _HEADER_BG),
        ("TEXTCOLOR", (0, 0), (-1, 0), _HEADER_TX),
        ("GRID", (0, 0), (-1, -1), 0.25, _GRID_CLR),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    return tbl


def _events_table(events: List[Dict[str, Any]]) -> Table:
    rows: List[List[str]] = [["Date", "Type", "Title", "Detail"]]
    for e in events:
        rows.append([
            (e.get("at") or "")[:16].replace("T", " "),
            (e.get("kind") or "").replace("_", " "),
            e.get("title") or "",
            e.get("detail") or "",
        ])
    tbl = Table(rows, colWidths=[28 * mm, 28 * mm, 55 * mm, 69 * mm])
    tbl.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 7.5),
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7.5),
        ("BACKGROUND", (0, 0), (-1, 0), _HEADER_BG),
        ("TEXTCOLOR", (0, 0), (-1, 0), _HEADER_TX),
        ("GRID", (0, 0), (-1, -1), 0.25, _GRID_CLR),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    return tbl


def _merge_highlighted_events(
    auto: List[Dict[str, Any]],
    user_provided: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Dedup by (at-truncated-to-minute, lowercased title). User edits after auto."""
    seen: set = set()
    merged: List[Dict[str, Any]] = []
    for e in [*auto, *user_provided]:
        key = ((e.get("at") or "")[:16], (e.get("title") or "").strip().lower())
        if key in seen:
            continue
        seen.add(key)
        merged.append(e)
    merged.sort(key=lambda e: e.get("at") or "")
    return merged


def build_discharge_pdf(*, record: Dict[str, Any], patient: Dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm,
        topMargin=15 * mm, bottomMargin=18 * mm,
        title=f"Discharge · {patient.get('uhid', '')}",
        author=record.get("author_name") or "NeuroAlert",
    )
    styles = _pdf_styles()

    story: List[Any] = []
    story.append(Paragraph("Discharge Summary", styles["H1"]))
    story.append(Paragraph(
        f"UHID <font face='Courier'>{patient.get('uhid','—')}</font> · "
        f"{patient.get('name','—')} · {patient.get('age','—')}{patient.get('gender','')} · "
        f"Bed {patient.get('bed','—')} · Discharged {_fmt(record.get('created_at',''))}",
        styles["Micro"],
    ))
    story.append(Spacer(1, 8))

    def section(title: str, body: str) -> None:
        if not body:
            return
        story.append(Paragraph(title, styles["H2"]))
        story.append(Paragraph(body.replace("\n", "<br/>"), styles["Body8"]))

    section("Final Diagnosis", record.get("final_diagnosis", ""))
    section("Condition at Discharge", record.get("condition_at_discharge", ""))
    section("Course of Stay", record.get("course_of_stay", ""))

    meds: List[Dict[str, Any]] = record.get("meds_on_discharge") or []
    if meds:
        story.append(Paragraph("Medications on Discharge", styles["H2"]))
        story.append(_meds_table(meds))

    section("Follow-up Plan", record.get("follow_up_plan", ""))
    section("Advice at Discharge", record.get("advice", ""))
    if record.get("next_review_date"):
        story.append(Paragraph(
            f"<b>Next Review:</b> {record['next_review_date']}", styles["Body8"]
        ))

    events: List[Dict[str, Any]] = record.get("highlighted_events") or []
    if events:
        story.append(Paragraph("Important In-Hospital Events", styles["H2"]))
        story.append(_events_table(events))

    story.append(Spacer(1, 14))
    story.append(Paragraph(
        f"Issued by {record.get('author_name','—')} ({record.get('author_role','—')}) · "
        f"{_fmt(record.get('created_at',''))}",
        styles["Micro"],
    ))
    story.append(Paragraph(
        f"e-Signature: <font face='Courier'>{(record.get('e_signature_token') or '')[:32]}…</font>",
        styles["Micro"],
    ))

    doc.build(story)
    return buf.getvalue()


def build_discharge_router(*, db, get_current_user, require_roles, log_audit,
                           client_fingerprint, create_esignature_token) -> APIRouter:
    r = APIRouter(prefix="/discharge", tags=["discharge"])

    async def _collect_events(patient_id: str) -> List[Dict[str, Any]]:
        """Auto-derive highlighted events from existing collections:
          • in_hospital_services (any with highlight=True)
          • critical alerts (unresolved or resolved with severity==critical)
          • opd_records linked to this patient (procedures done in OPD)
        """
        out: List[Dict[str, Any]] = []

        # In-hospital services
        async for svc in db.in_hospital_services.find(
            {"patient_id": patient_id, "is_deleted": False, "highlight": True},
            {"_id": 0},
        ):
            at = svc.get("completed_at") or svc.get("scheduled_at") or svc.get("created_at")
            if not at:
                continue
            out.append({
                "at": at,
                "kind": svc.get("service_type") or "other",
                "title": svc.get("title") or "",
                "detail": " · ".join([
                    svc.get("category") or "",
                    svc.get("doctor_name") or "",
                    svc.get("status") or "",
                    (svc.get("result") or "")[:80],
                ]).strip(" ·"),
            })

        # Critical alerts
        async for al in db.alerts.find(
            {"patient_id": patient_id, "severity": "critical"},
            {"_id": 0},
        ).sort("created_at", 1):
            out.append({
                "at": al.get("created_at", ""),
                "kind": "alert",
                "title": f"Critical alert: {al.get('message','')[:60]}",
                "detail": f"Triggers: {', '.join((al.get('triggers') or [])[:3])[:80]}",
            })

        out.sort(key=lambda e: e.get("at") or "")
        return out

    @r.get("/patient/{patient_id}/events-preview")
    async def events_preview(
        patient_id: str,
        user: dict = Depends(get_current_user),
    ) -> Dict[str, Any]:
        """Return auto-discovered events so the frontend can pre-populate the
        Discharge Summary modal's 'Important In-Hospital Events' section."""
        patient = await db.patients.find_one({"id": patient_id}, {"_id": 0})
        if not patient:
            raise HTTPException(404, "patient_not_found")
        return {"events": await _collect_events(patient_id)}

    @r.post("/generate")
    async def generate_discharge(
        payload: DischargeIn, request: Request,
        user: dict = Depends(require_roles("admin", "consultant", "senior_resident")),
    ) -> Dict[str, Any]:
        patient = await db.patients.find_one({"id": payload.patient_id}, {"_id": 0})
        if not patient:
            raise HTTPException(404, "patient_not_found")

        did = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        sig = create_esignature_token(user["id"], did)

        auto_events = await _collect_events(payload.patient_id)
        user_events = [ev.model_dump() for ev in payload.highlighted_events]
        merged = _merge_highlighted_events(auto_events, user_events)

        doc: Dict[str, Any] = {
            "id": did,
            "patient_id": payload.patient_id,
            "uhid": patient.get("uhid"),
            "final_diagnosis": payload.final_diagnosis,
            "course_of_stay": payload.course_of_stay,
            "condition_at_discharge": payload.condition_at_discharge or "Stable",
            "meds_on_discharge": [m.model_dump() for m in payload.meds_on_discharge],
            "follow_up_plan": payload.follow_up_plan,
            "advice": payload.advice or "",
            "next_review_date": payload.next_review_date,
            "highlighted_events": merged,
            "author_id": user["id"],
            "author_name": user.get("name"),
            "author_role": user.get("role"),
            "e_signature_token": sig,
            "created_at": now,
        }
        await db.discharge_summaries.insert_one(doc)

        if payload.set_discharge_date and not patient.get("discharge_date"):
            await db.patients.update_one(
                {"id": payload.patient_id},
                {"$set": {"discharge_date": now,
                           "discharge_summary_id": did}},
            )
            await log_audit(
                db, user["id"], "EDIT", "PATIENT", payload.patient_id,
                client_fingerprint(request),
                {"kind": "discharge_date_set", "discharge_summary_id": did},
            )

        await log_audit(
            db, user["id"], "CREATE", "DISCHARGE_SUMMARY", did,
            client_fingerprint(request),
            {"patient_id": payload.patient_id, "uhid": patient.get("uhid"),
             "events_count": len(merged),
             "discharge_date_set": bool(payload.set_discharge_date)},
        )
        doc.pop("_id", None)
        return doc

    @r.get("/patient/{patient_id}")
    async def list_for_patient(
        patient_id: str,
        user: dict = Depends(get_current_user),
    ) -> List[Dict[str, Any]]:
        rows = await db.discharge_summaries.find(
            {"patient_id": patient_id}, {"_id": 0}
        ).sort("created_at", -1).to_list(50)
        return rows

    @r.get("/{did}")
    async def get_one(
        did: str,
        user: dict = Depends(get_current_user),
    ) -> Dict[str, Any]:
        d = await db.discharge_summaries.find_one({"id": did}, {"_id": 0})
        if not d:
            raise HTTPException(404, "discharge_not_found")
        return d

    @r.get("/{did}/pdf")
    async def get_pdf(
        did: str, request: Request,
        user: dict = Depends(get_current_user),
    ) -> Response:
        d = await db.discharge_summaries.find_one({"id": did}, {"_id": 0})
        if not d:
            raise HTTPException(404, "discharge_not_found")
        patient = await db.patients.find_one({"id": d["patient_id"]}, {"_id": 0}) or {}
        pdf = build_discharge_pdf(record=d, patient=patient)
        await log_audit(
            db, user["id"], "EXPORT", "DISCHARGE_SUMMARY", did,
            client_fingerprint(request),
            {"patient_id": d["patient_id"], "format": "pdf"},
        )
        return Response(
            content=pdf, media_type="application/pdf",
            headers={
                "Content-Disposition":
                    f'inline; filename="discharge_{d.get("uhid","")}.pdf"'
            },
        )

    return r
