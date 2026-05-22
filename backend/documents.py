"""Patient Documents module — consent forms, legal, insurance, administrative scans.

Separate from OPD imaging (/opd/imaging/*). Files live under
    /data/patients/{uhid}/documents/{category}/<uuid>.<ext>

Endpoints:
  POST   /api/documents/upload                — multipart: patient_id, category, file
  GET    /api/documents/patient/{patient_id}  — list all
  GET    /api/documents/file/{doc_id}         — stream file
  POST   /api/documents/{doc_id}/sign         — mark as verified/signed
  DELETE /api/documents/{doc_id}              — soft delete
"""
from __future__ import annotations

import hashlib
import mimetypes
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

DOCUMENTS_ROOT = Path(os.environ.get("DOCUMENTS_ROOT", "/data/patients"))
DOCUMENTS_ROOT.mkdir(parents=True, exist_ok=True)

ALLOWED_EXT = {
    ".pdf", ".jpg", ".jpeg", ".png", ".webp",
    ".doc", ".docx", ".txt",
}
MAX_UPLOAD_MB = int(os.environ.get("DOCUMENTS_MAX_MB", "25"))

VALID_CATEGORIES = {"consent", "legal", "insurance", "administrative"}


async def _stream_upload_to_disk(
    file: UploadFile, target: Path, cap_bytes: int,
) -> tuple[int, str]:
    """Write `file` to `target` in 64 KiB chunks, enforcing `cap_bytes` cap.
    Returns (total_size, sha256_hex). Raises HTTPException(413) on overflow.
    """
    size = 0
    sha = hashlib.sha256()
    with open(target, "wb") as out:
        while True:
            chunk = await file.read(1024 * 64)
            if not chunk:
                break
            size += len(chunk)
            if size > cap_bytes:
                out.close()
                target.unlink(missing_ok=True)
                raise HTTPException(
                    413,
                    f"file_too_large: max {cap_bytes // (1024 * 1024)} MB",
                )
            sha.update(chunk)
            out.write(chunk)
    return size, sha.hexdigest()


def _build_document_doc(
    *, file_id: str, patient_id: str, uhid: str, category: str,
    title: Optional[str], file: UploadFile, rel_path: str,
    size: int, sha_hex: str, user: dict,
) -> Dict[str, object]:
    mime = (
        file.content_type
        or mimetypes.guess_type(file.filename or "")[0]
        or "application/octet-stream"
    )
    return {
        "id": file_id,
        "patient_id": patient_id,
        "uhid": uhid,
        "category": category,
        "title": title or (file.filename or "Untitled"),
        "original_name": file.filename,
        "path": rel_path, "mime": mime, "size_bytes": size,
        "sha256": sha_hex,
        "uploaded_by": user["id"],
        "uploaded_by_name": user.get("name"),
        "uploaded_by_role": user.get("role"),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "signed_at": None, "signed_by": None, "signed_by_name": None,
        "e_signature_token": None,
        "is_deleted": False,
    }


def build_documents_router(*, db, get_current_user, require_roles, log_audit,
                            client_fingerprint, create_esignature_token) -> APIRouter:
    r = APIRouter(prefix="/documents", tags=["documents"])

    @r.post("/upload")
    async def upload_document(
        request: Request,
        patient_id: str = Form(...),
        category: str = Form(...),
        title: Optional[str] = Form(None),
        file: UploadFile = File(...),
        user: dict = Depends(get_current_user),
    ) -> Dict[str, object]:
        if category not in VALID_CATEGORIES:
            raise HTTPException(400, f"invalid_category: must be one of {sorted(VALID_CATEGORIES)}")
        patient = await db.patients.find_one({"id": patient_id}, {"_id": 0})
        if not patient:
            raise HTTPException(404, "patient_not_found")
        uhid = patient.get("uhid") or patient_id
        ext = Path(file.filename or "").suffix.lower() or ".bin"
        if ext not in ALLOWED_EXT:
            raise HTTPException(400, f"unsupported_extension: {ext}")

        target_dir = DOCUMENTS_ROOT / uhid / "documents" / category
        target_dir.mkdir(parents=True, exist_ok=True)
        file_id = str(uuid.uuid4())
        target = target_dir / f"{file_id}{ext}"

        cap = MAX_UPLOAD_MB * 1024 * 1024
        size, sha_hex = await _stream_upload_to_disk(file, target, cap)

        rel = str(target.relative_to(DOCUMENTS_ROOT))
        doc = _build_document_doc(
            file_id=file_id, patient_id=patient_id, uhid=uhid,
            category=category, title=title, file=file,
            rel_path=rel, size=size, sha_hex=sha_hex, user=user,
        )
        await db.patient_documents.insert_one(doc)
        await log_audit(db, user["id"], "CREATE", "CASE_SHEET", file_id,
                        client_fingerprint(request),
                        {"kind": "document", "category": category,
                         "patient_id": patient_id, "uhid": uhid, "size": size})
        doc.pop("_id", None)
        return doc

    @r.get("/patient/{patient_id}")
    async def list_for_patient(
        patient_id: str, user: dict = Depends(get_current_user),
    ) -> list:
        rows = await db.patient_documents.find(
            {"patient_id": patient_id, "is_deleted": False}, {"_id": 0}
        ).sort("uploaded_at", -1).to_list(500)
        return rows

    @r.get("/file/{doc_id}")
    async def stream_document(
        doc_id: str, request: Request,
        user: dict = Depends(get_current_user),
    ) -> FileResponse:
        d = await db.patient_documents.find_one(
            {"id": doc_id, "is_deleted": False}, {"_id": 0}
        )
        if not d:
            raise HTTPException(404, "document_not_found")
        full = DOCUMENTS_ROOT / d["path"]
        if not full.exists():
            raise HTTPException(410, "file_missing_on_disk")
        await log_audit(db, user["id"], "VIEW", "CASE_SHEET", doc_id,
                        client_fingerprint(request),
                        {"kind": "document", "patient_id": d["patient_id"]})
        return FileResponse(str(full), media_type=d.get("mime", "application/octet-stream"),
                            filename=d.get("original_name"))

    @r.post("/{doc_id}/sign")
    async def sign_document(
        doc_id: str, request: Request,
        user: dict = Depends(require_roles(
            "admin", "consultant", "senior_resident", "doctor", "nurse")),
    ) -> Dict[str, object]:
        d = await db.patient_documents.find_one(
            {"id": doc_id, "is_deleted": False}, {"_id": 0}
        )
        if not d:
            raise HTTPException(404, "document_not_found")
        now = datetime.now(timezone.utc).isoformat()
        sig = create_esignature_token(user["id"], doc_id)
        await db.patient_documents.update_one(
            {"id": doc_id},
            {"$set": {"signed_at": now, "signed_by": user["id"],
                       "signed_by_name": user.get("name"),
                       "signed_by_role": user.get("role"),
                       "e_signature_token": sig}},
        )
        await log_audit(db, user["id"], "SIGN", "CASE_SHEET", doc_id,
                        client_fingerprint(request),
                        {"kind": "document", "category": d.get("category")})
        return {"ok": True, "signed_at": now, "signed_by_name": user.get("name")}

    @r.delete("/{doc_id}")
    async def delete_document(
        doc_id: str, request: Request,
        user: dict = Depends(require_roles("admin", "consultant")),
    ) -> Dict[str, bool]:
        d = await db.patient_documents.find_one(
            {"id": doc_id, "is_deleted": False}, {"_id": 0}
        )
        if not d:
            raise HTTPException(404, "document_not_found")
        await db.patient_documents.update_one(
            {"id": doc_id},
            {"$set": {"is_deleted": True,
                       "deleted_at": datetime.now(timezone.utc).isoformat(),
                       "deleted_by": user["id"]}},
        )
        await log_audit(db, user["id"], "SOFT_DELETE", "CASE_SHEET", doc_id,
                        client_fingerprint(request), {"kind": "document"})
        return {"ok": True}

    return r
