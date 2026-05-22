"""In-hospital Services module — OT appointments, interventions, diagnostics.

Tracks significant clinical services during an admission that belong in the
discharge summary's "important events" section. Includes defensive guardrails
for state machine enforcement, consent tracking, and complication reporting.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field


SERVICE_TYPES = {
    "ot_surgery", "intervention", "diagnostic", "icu_transfer",
    "transfusion", "other",
}
SERVICE_STATUSES = {"scheduled", "in_progress", "completed", "cancelled"}
URGENCY_LEVELS = {"routine", "urgent", "stat"}
CONSENT_STATUSES = {"not_required", "pending", "obtained"}


class ServiceIn(BaseModel):
    patient_id: str
    admission_id: str = Field(..., description="Contextual ID to link to the current admission/encounter")
    service_type: str = Field(..., description=f"one of: {sorted(SERVICE_TYPES)}")
    title: str
    category: Optional[str] = None    # e.g. "FNAC", "USG-guided biopsy", "OT Table 3"
    scheduled_at: Optional[datetime] = None # Strict datetime validation
    location: Optional[str] = None
    doctor_id: Optional[str] = None
    doctor_name: Optional[str] = None
    department: Optional[str] = None
    notes: Optional[str] = ""
    highlight: bool = True            # auto-include in discharge summary events
    
    # Defensive & Workflow Fields
    status: str = "scheduled"
    urgency: str = Field(default="routine", description=f"one of: {sorted(URGENCY_LEVELS)}")
    consent_status: str = Field(default="not_required", description=f"one of: {sorted(CONSENT_STATUSES)}")
    consent_document_id: Optional[str] = None # Links to the physical uploaded document


class ServiceUpdate(BaseModel):
    status: Optional[str] = None
    completed_at: Optional[datetime] = None
    result: Optional[str] = None      # free-text outcome / report link
    notes: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    highlight: Optional[bool] = None
    location: Optional[str] = None
    
    # Defensive & Workflow Fields
    urgency: Optional[str] = None
    consent_status: Optional[str] = None
    consent_document_id: Optional[str] = None
    complications_noted: Optional[bool] = None


def build_in_hospital_services_router(
    *, db, get_current_user, require_roles, log_audit, client_fingerprint,
):
    r = APIRouter(prefix="/in-hospital-services", tags=["in-hospital-services"])

    @r.post("")
    async def create_service(
        s: ServiceIn, request: Request,
        user: dict = Depends(require_roles(
            "admin", "consultant", "senior_resident", "doctor", "nurse")),
    ):
        if s.service_type not in SERVICE_TYPES:
            raise HTTPException(400, f"invalid_service_type; one of {sorted(SERVICE_TYPES)}")
        if s.status not in SERVICE_STATUSES:
            raise HTTPException(400, f"invalid_status; one of {sorted(SERVICE_STATUSES)}")
        if s.urgency not in URGENCY_LEVELS:
            raise HTTPException(400, f"invalid_urgency; one of {sorted(URGENCY_LEVELS)}")
        if s.consent_status not in CONSENT_STATUSES:
            raise HTTPException(400, f"invalid_consent_status; one of {sorted(CONSENT_STATUSES)}")

        patient = await db.patients.find_one({"id": s.patient_id}, {"_id": 0})
        if not patient:
            raise HTTPException(404, "patient_not_found")

        sid = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        
        # Convert datetime to ISO string for MongoDB storage
        dump = s.model_dump()
        if dump.get("scheduled_at"):
            dump["scheduled_at"] = dump["scheduled_at"].isoformat()

        doc = {
            "id": sid,
            **dump,
            "created_at": now,
            "created_by": user["id"],
            "created_by_name": user.get("name"),
            "created_by_role": user.get("role"),
            "is_deleted": False,
        }
        
        await db.in_hospital_services.insert_one(doc)
        
        await log_audit(db, user["id"], "CREATE", "CASE_SHEET", sid,
                        client_fingerprint(request),
                        {"kind": "in_hospital_service", "service_type": s.service_type,
                         "title": s.title, "patient_id": s.patient_id})
        
        doc.pop("_id", None)
        return doc

    @r.get("/patient/{patient_id}")
    async def list_for_patient(
        patient_id: str, 
        admission_id: Optional[str] = None, # Allow filtering by specific admission
        user: dict = Depends(get_current_user)
    ):
        query = {"patient_id": patient_id, "is_deleted": False}
        if admission_id:
            query["admission_id"] = admission_id

        rows = await db.in_hospital_services.find(query, {"_id": 0}).sort("scheduled_at", 1).to_list(500)
        rows.sort(key=lambda x: x.get("scheduled_at") or x.get("created_at") or "")
        return rows

    @r.patch("/{service_id}")
    async def update_service(
        service_id: str, u: ServiceUpdate, request: Request,
        user: dict = Depends(require_roles(
            "admin", "consultant", "senior_resident", "doctor", "nurse")),
    ):
        existing = await db.in_hospital_services.find_one(
            {"id": service_id, "is_deleted": False}, {"_id": 0})
        if not existing:
            raise HTTPException(404, "service_not_found")
            
        updates = {k: v for k, v in u.model_dump(exclude_unset=True).items() if v is not None}
        
        # 1. State Machine Enforcement
        if existing["status"] in ["completed", "cancelled"]:
            if updates.get("status") and updates["status"] not in ["completed", "cancelled"]:
                # Only Admins/Consultants can revert a completed/cancelled surgery
                if user.get("role") not in ["admin", "consultant"]:
                    raise HTTPException(400, "Cannot revert status of a completed or cancelled service.")

        if "status" in updates and updates["status"] not in SERVICE_STATUSES:
            raise HTTPException(400, "invalid_status")

        # 2. Structured Outcomes Enforcement (Complications)
        is_complication = updates.get("complications_noted", existing.get("complications_noted", False))
        current_notes = updates.get("notes", existing.get("notes", ""))
        if is_complication and not current_notes:
            raise HTTPException(400, "Complications noted. Please provide details in the 'notes' field.")

        # 3. Soft Warning for Consent (The "Flag" logic)
        warnings = []
        new_status = updates.get("status", existing["status"])
        new_consent = updates.get("consent_status", existing.get("consent_status"))
        
        if new_status in ["in_progress", "completed"] and new_consent == "pending":
            warnings.append("WARNING: Procedure initiated with 'Pending' consent. Please upload the consent document to the patient's profile.")

        # Handle Date Formatting
        if updates.get("status") == "completed" and "completed_at" not in updates and "completed_at" not in existing:
            updates["completed_at"] = datetime.now(timezone.utc).isoformat()
        if "completed_at" in updates and isinstance(updates["completed_at"], datetime):
            updates["completed_at"] = updates["completed_at"].isoformat()
        if "scheduled_at" in updates and isinstance(updates["scheduled_at"], datetime):
            updates["scheduled_at"] = updates["scheduled_at"].isoformat()

        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        updates["updated_by"] = user["id"]
        updates["updated_by_name"] = user.get("name")
        
        await db.in_hospital_services.update_one(
            {"id": service_id}, {"$set": updates},
        )
        
        await log_audit(db, user["id"], "EDIT", "CASE_SHEET", service_id,
                        client_fingerprint(request),
                        {"kind": "in_hospital_service", "updates": list(updates.keys())})
                        
        response_payload = {"ok": True, **updates}
        if warnings:
            response_payload["warnings"] = warnings
            
        return response_payload

    @r.delete("/{service_id}")
    async def delete_service(
        service_id: str, request: Request,
        user: dict = Depends(require_roles("admin", "consultant")),
    ):
        r2 = await db.in_hospital_services.update_one(
            {"id": service_id, "is_deleted": False},
            {"$set": {"is_deleted": True,
                      "deleted_at": datetime.now(timezone.utc).isoformat(),
                      "deleted_by": user["id"]}},
        )
        if r2.matched_count == 0:
            raise HTTPException(404, "service_not_found")
            
        await log_audit(db, user["id"], "SOFT_DELETE", "CASE_SHEET", service_id,
                        client_fingerprint(request),
                        {"kind": "in_hospital_service"})
        return {"ok": True}

    return r
