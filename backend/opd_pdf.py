"""OPD note PDF — clinic-ready A4 with signature block, follow-up, and prescriptions."""
from __future__ import annotations

import io
from datetime import datetime
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether,
)


def _fmt(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%d-%b-%Y %H:%M")
    except Exception:
        return (iso or "—")[:16]


def build_opd_pdf(*, note: Dict[str, Any], patient: Dict[str, Any],
                    imaging: List[Dict[str, Any]]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm,
        topMargin=15 * mm, bottomMargin=18 * mm,
        title=f"OPD · {patient.get('uhid', '')}",
        author=note.get("author_name") or "NeuroAlert",
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle("H1", parent=styles["Title"], fontSize=16,
                               textColor=colors.HexColor("#0d3b3b"), spaceAfter=2))
    styles.add(ParagraphStyle("H2", parent=styles["Heading3"], fontSize=10.5,
                               textColor=colors.HexColor("#0d7e7e"),
                               spaceBefore=10, spaceAfter=3))
    styles.add(ParagraphStyle("Micro", parent=styles["Normal"], fontSize=7.5,
                               textColor=colors.HexColor("#666"), leading=9))
    styles.add(ParagraphStyle("Body8", parent=styles["Normal"], fontSize=9, leading=12))

    story: List[Any] = []
    story.append(Paragraph("OPD Consultation Record", styles["H1"]))
    story.append(Paragraph(
        f"UHID <font face='Courier'>{patient.get('uhid','—')}</font> · "
        f"{patient.get('name','—')} · {patient.get('age','—')}{patient.get('gender','')} · "
        f"Seen on {_fmt(note.get('created_at',''))}",
        styles["Micro"],
    ))
    story.append(Spacer(1, 8))

    def section(title: str, body: str):
        if not body:
            return
        story.append(Paragraph(title, styles["H2"]))
        story.append(Paragraph(body.replace("\n", "<br/>"), styles["Body8"]))

    section("Chief Complaints", note.get("chief_complaints", "") or
            ", ".join(note.get("chief_complaints_tags", [])))
    section("History of Presenting Illness", note.get("hopi", ""))

    exam_text = note.get("examination", "") or ""
    tags = note.get("exam_tags") or {}
    if tags:
        bits = [f"<b>{k}:</b> {v}" for k, v in tags.items() if v]
        if bits:
            exam_text = (exam_text + "<br/>" if exam_text else "") + " · ".join(bits)
    section("Examination", exam_text)
    section("Additional Comments", note.get("additional_comments", ""))

    invs = note.get("investigations") or []
    if invs:
        rows = [["Category", "Test", "Note"]] + [
            [i.get("category", "—"), i.get("name", "—"), i.get("note", "")] for i in invs
        ]
        t = Table(rows, colWidths=[35 * mm, 70 * mm, 75 * mm], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef5f4")),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d0d0d0")),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(Paragraph("Investigations", styles["H2"]))
        story.append(t)

    if imaging:
        story.append(Paragraph("Imaging", styles["H2"]))
        rows = [["File", "Type", "Uploaded", "Vision AI"]]
        for im in imaging:
            v = (im.get("vision_ai") or {}).get("result", {})
            rows.append([
                im.get("original_name", "—"),
                im.get("mime", ""),
                _fmt(im.get("uploaded_at", "")),
                (v.get("summary", "—") if v else "—")[:140],
            ])
        t = Table(rows, colWidths=[55 * mm, 30 * mm, 30 * mm, 65 * mm], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef5f4")),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d0d0d0")),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(t)

    section("Diagnosis", note.get("diagnosis", ""))
    section("Plan", note.get("plan", ""))

    rx = note.get("prescriptions") or []
    if rx:
        story.append(Paragraph("Prescriptions (Rx)", styles["H2"]))
        rows = [["Drug", "Dose", "Route", "Frequency", "Duration"]]
        for p in rx:
            rows.append([p.get("drug", "—"), p.get("dose", ""), p.get("route", ""),
                          p.get("frequency", ""), p.get("duration", "")])
        t = Table(rows, colWidths=[55 * mm, 30 * mm, 25 * mm, 35 * mm, 35 * mm], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef5f4")),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d0d0d0")),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
        ]))
        story.append(t)

    if note.get("follow_up_date"):
        story.append(Spacer(1, 8))
        story.append(Paragraph(
            f"<b>Follow-up:</b> {note['follow_up_date']}",
            styles["Body8"],
        ))

    # Signature block
    story.append(Spacer(1, 14))
    sig_tail = (note.get("e_signature_token") or "")[-12:]
    story.append(Paragraph(
        f"Consulted by <b>{note.get('author_name','—')}</b> ({note.get('author_role','—')}) · "
        f"e-signature …{sig_tail} · "
        f"Digitally signed at {_fmt(note.get('created_at',''))}",
        styles["Micro"],
    ))
    doc.build(story)
    return buf.getvalue()
