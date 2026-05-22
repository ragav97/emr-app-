"""OPD module — file upload, Vision AI, OPD note CRUD, OPD PDF, Pharmacy routing.

Files stored at `/data/patients/{uhid}/imaging/<uuid>.<ext>` (local disk).
Only the relative path string is stored in MongoDB.
"""
from __future__ import annotations

import base64
import hashlib
import mimetypes
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

# Import our new universal LLM router
from llm_provider import call_vision_llm

IMAGING_ROOT = Path(os.environ.get("IMAGING_ROOT", "/data/patients"))
IMAGING_ROOT.mkdir(parents=True, exist_ok=True)

ALLOWED_EXT = {
    ".jpg", ".jpeg", ".png", ".webp", ".gif",
    ".mp4", ".mov", ".webm",
    ".dcm", ".dicom",
    ".pdf",
}
MAX_UPLOAD_MB = int(os.environ.get("IMAGING_MAX_MB", "50"))


class VisionAnalyzeRequest(BaseModel):
    question: Optional[str] = None


class OpdNoteIn(BaseModel):
    patient_id: str
    chief_complaints: Optional[str] = ""
    chief_complaints_tags: List[str] = []
    hopi: Optional[str] = ""
    examination: Optional[str] = ""
    exam_tags: Dict[str, Any] = {}
    additional_comments: Optional[str] = ""
    investigations: List[Dict[str, Any]] = []
    diagnosis: Optional[str] = ""
    plan: Optional[str] = ""
    prescriptions: List[Dict[str, Any]] = []
    follow_up_date: Optional[str] = None
    imaging_ids: List[str] = []


class PharmacyRxRequest(BaseModel):
    note_id: str
    pharmacy_id: Optional[str] = "internal-main"


def build_opd_router(
    *, db, require_roles, get_current_user, log_audit, client_fingerprint,
    create_esignature_token, build_opd_pdf_fn,
):
    r = APIRouter(prefix="/opd", tags=["opd"])

    # ── IMAGING UPLOAD / LIST / FETCH ────────────────────────────────────────
    @r.post("/imaging/upload")
    async def upload_imaging(
        request: Request,
        patient_id: str = Form(...),
        file: UploadFile = File(...),
        caption: Optional[str] = Form(None),
        user: dict = Depends(get_current_user),
    ):
        patient = await db.patients.find_one({"id": patient_id}, {"_id": 0})
        if not patient:
            raise HTTPException(404, "patient_not_found")
        uhid = patient.get("uhid") or patient_id
        ext = Path(file.filename or "").suffix.lower() or ".bin"
        if ext not in ALLOWED_EXT:
            raise HTTPException(400, f"unsupported_extension: {ext}")

        # Stream to disk; enforce max size.
        target_dir = IMAGING_ROOT / uhid / "imaging"
        target_dir.mkdir(parents=True, exist_ok=True)
        file_id = str(uuid.uuid4())
        target = target_dir / f"{file_id}{ext}"

        size = 0
        sha = hashlib.sha256()
        cap = MAX_UPLOAD_MB * 1024 * 1024
        with open(target, "wb") as out:
            while True:
                chunk = await file.read(1024 * 64)
                if not chunk:
                    break
                size += len(chunk)
                if size > cap:
                    out.close()
                    target.unlink(missing_ok=True)
                    raise HTTPException(413, f"file_too_large: max {MAX_UPLOAD_MB} MB")
                sha.update(chunk)
                out.write(chunk)

        mime = file.content_type or mimetypes.guess_type(file.filename or "")[0] or "application/octet-stream"
        rel_path = str(target.relative_to(IMAGING_ROOT))
        doc = {
            "id": file_id,
            "patient_id": patient_id,
            "uhid": uhid,
            "original_name": file.filename,
            "path": rel_path,
            "mime": mime,
            "size_bytes": size,
            "sha256": sha.hexdigest(),
            "caption": caption,
            "uploaded_by": user["id"],
            "uploaded_by_name": user.get("name"),
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "vision_ai": None,
        }
        await db.imaging.insert_one(doc)
        await log_audit(
            db, user["id"], "CREATE", "CASE_SHEET", file_id, client_fingerprint(request),
            {"patient_id": patient_id, "uhid": uhid, "mime": mime,
             "size": size, "sha_tail": sha.hexdigest()[-10:]},
        )
        doc.pop("_id", None)
        return doc

    @r.get("/imaging/{patient_id}")
    async def list_imaging(patient_id: str, user: dict = Depends(get_current_user)):
        rows = await db.imaging.find(
            {"patient_id": patient_id}, {"_id": 0}
        ).sort("uploaded_at", -1).to_list(200)
        return rows

    @r.get("/imaging/file/{file_id}")
    async def get_imaging_file(file_id: str, request: Request,
                                 user: dict = Depends(get_current_user)):
        row = await db.imaging.find_one({"id": file_id}, {"_id": 0})
        if not row:
            raise HTTPException(404, "file_not_found")
        abs_path = IMAGING_ROOT / row["path"]
        if not abs_path.exists():
            raise HTTPException(410, "file_gone_from_disk")
        await log_audit(
            db, user["id"], "VIEW", "CASE_SHEET", file_id, client_fingerprint(request),
            {"patient_id": row.get("patient_id"), "uhid": row.get("uhid")},
        )
        return FileResponse(str(abs_path), media_type=row.get("mime", "application/octet-stream"))

    # ── VISION AI ────────────────────────────────────────────────────────────
    @r.post("/imaging/{file_id}/analyze")
    async def analyze_imaging(file_id: str, req: VisionAnalyzeRequest, request: Request,
                                user: dict = Depends(get_current_user)):
        row = await db.imaging.find_one({"id": file_id}, {"_id": 0})
        if not row:
            raise HTTPException(404, "file_not_found")
        abs_path = IMAGING_ROOT / row["path"]
        if not abs_path.exists():
            raise HTTPException(410, "file_gone_from_disk")

        result = await _vision_analyze(abs_path, row.get("mime", ""), req.question, user.get("role"))

        await db.imaging.update_one(
            {"id": file_id},
            {"$set": {"vision_ai": {
                "result": result, "analyzed_at": datetime.now(timezone.utc).isoformat(),
                "analyzed_by": user["id"], "question": req.question,
            }}},
        )
        await log_audit(
            db, user["id"], "CREATE", "CASE_SHEET", file_id, client_fingerprint(request),
            {"kind": "vision_ai", "patient_id": row.get("patient_id"), "confidence": result.get("confidence")},
        )
        return result

    # ── OPD NOTE CRUD ────────────────────────────────────────────────────────
    @r.post("/notes")
    async def save_opd_note(n: OpdNoteIn, request: Request, user: dict = Depends(get_current_user)):
        patient = await db.patients.find_one({"id": n.patient_id}, {"_id": 0, "uhid": 1, "name": 1, "age": 1, "gender": 1})
        if not patient:
            raise HTTPException(404, "patient_not_found")
        now = datetime.now(timezone.utc).isoformat()
        note_id = str(uuid.uuid4())
        e_sig = create_esignature_token(user["id"], f"opd:{note_id}")
        doc = {
            **n.model_dump(),
            "id": note_id,
            "type": "opd",
            "uhid": patient["uhid"],
            "author_id": user["id"],
            "author_name": user.get("name"),
            "author_role": user.get("role"),
            "e_signature_token": e_sig,
            "created_at": now,
        }
        await db.opd_notes.insert_one(doc)
        await log_audit(db, user["id"], "CREATE", "CASE_SHEET", note_id, client_fingerprint(request),
                        {"patient_id": n.patient_id, "uhid": patient["uhid"],
                         "e_sig_tail": e_sig[-10:]})
        doc.pop("_id", None)
        return doc

    @r.get("/notes/{patient_id}")
    async def list_opd_notes(patient_id: str, user: dict = Depends(get_current_user)):
        rows = await db.opd_notes.find({"patient_id": patient_id}, {"_id": 0}).sort("created_at", -1).to_list(200)
        return rows

    # ── PDF EXPORT ──────────────────────────────────────────────────────────
    @r.get("/notes/{note_id}/pdf")
    async def opd_note_pdf(note_id: str, request: Request, user: dict = Depends(get_current_user)):
        note = await db.opd_notes.find_one({"id": note_id}, {"_id": 0})
        if not note:
            raise HTTPException(404, "note_not_found")
        patient = await db.patients.find_one({"id": note["patient_id"]}, {"_id": 0})
        imaging = await db.imaging.find(
            {"id": {"$in": note.get("imaging_ids", [])}}, {"_id": 0}
        ).to_list(50) if note.get("imaging_ids") else []
        pdf = build_opd_pdf_fn(note=note, patient=patient or {}, imaging=imaging)
        await log_audit(db, user["id"], "EXPORT", "CASE_SHEET", note_id, client_fingerprint(request),
                        {"kind": "opd_pdf", "size": len(pdf)})
        filename = f"opd_{(patient or {}).get('uhid', 'patient')}_{note['created_at'][:10]}.pdf"
        return Response(content=pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    # ── PHARMACY ROUTING ────────────────────────────────────────────────────
    @r.post("/pharmacy/send")
    async def send_to_pharmacy(req: PharmacyRxRequest, request: Request, user: dict = Depends(get_current_user)):
        note = await db.opd_notes.find_one({"id": req.note_id}, {"_id": 0})
        if not note:
            raise HTTPException(404, "note_not_found")
        if not note.get("prescriptions"):
            raise HTTPException(400, "no_prescriptions_on_note")
        order = {
            "id": str(uuid.uuid4()),
            "note_id": req.note_id,
            "patient_id": note["patient_id"],
            "uhid": note.get("uhid"),
            "pharmacy_id": req.pharmacy_id,
            "prescriptions": note["prescriptions"],
            "e_signature_token": note.get("e_signature_token"),
            "prescribed_by": user["id"],
            "prescribed_by_name": user.get("name"),
            "status": "ROUTED",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await db.pharmacy_orders.insert_one(order)
        await log_audit(db, user["id"], "CREATE", "CASE_SHEET", order["id"], client_fingerprint(request),
                        {"kind": "pharmacy_order", "patient_id": note["patient_id"],
                         "rx_count": len(note["prescriptions"])})
        order.pop("_id", None)
        return order

    return r


# ────────────────────────────────────────────────────────────────────────────────
# Vision AI helper — Re-routed through Universal LLM Provider
# ────────────────────────────────────────────────────────────────────────────────
async def _vision_analyze(path: Path, mime: str, question: Optional[str], role: Optional[str]) -> Dict[str, Any]:
    """Return {summary, findings[], confidence, raw_response, disclaimer}."""
    DISCLAIMER = (
        "Clinical Decision Support Only. Must be verified by a Radiologist/Consultant."
    )
    
    # Only analyze images; video/DICOM just stub with a note so the UI still shows something.
    if not mime.startswith("image/"):
        return {
            "summary": (
                "Preview and full radiologist review required — Vision AI currently "
                "supports JPEG/PNG/WEBP images only."
            ),
            "findings": [], "confidence": "n/a",
            "disclaimer": DISCLAIMER, "model": "skipped",
        }

    try:
        # Convert local image to base64
        with open(path, "rb") as image_file:
            base64_image = base64.b64encode(image_file.read()).decode('utf-8')

        role_hint = (
            "You are a radiology assistant. Return a concise clinical interpretation "
            "organised as: Summary (1-2 lines), Findings (bullet list of up to 6 items "
            "with anatomical location and modifier), and Suggested next step."
        )
        q = question or "Provide a structured radiological impression."
        
        # Call the universal router
        text = await call_vision_llm(
            system_prompt=role_hint, 
            user_prompt=q, 
            base64_image=base64_image, 
            mime_type=mime
        )

        findings: List[str] = []
        for line in text.splitlines():
            line = line.strip().lstrip("-•* ")
            if line and (line[0].isalpha() or line[0].isdigit()):
                findings.append(line)
                
        summary = findings[0] if findings else text.strip()[:240]
        confidence = "medium"
        
        return {
            "summary": summary,
            "findings": findings[:8],
            "confidence": confidence,
            "raw": text[:2000],
            "disclaimer": DISCLAIMER,
            "model": "vision-llm", # Generic name, specific model in .env
        }
    except Exception as e:
        import logging
        logging.error(f"Vision AI Failed: {e}")
        return {
            "summary": f"Vision analysis failed: {str(e)[:180]}",
            "findings": [],
            "confidence": "error",
            "disclaimer": DISCLAIMER,
            "model": "error",
        }