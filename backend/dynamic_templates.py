"""Dynamic Template Engine — Forms & Metrics CMS for the EHR.

This module replaces hardcoded case sheet forms and single-value metrics 
with a flexible, schema-driven approach. 

Collections:
  - ehr_templates: Stores the UI definitions (fields, dropdowns) for Notes and Metrics.
  - ehr_records: Stores the actual patient data submitted against those templates.

Features:
  - Flexible, schema-driven form definitions
  - Multi-specialty template support
  - Audit logging of all record submissions
  - Efficient aggregation and filtering
  - Type-safe field validation
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, Field

# ──────────────────────────────────────────────────────────────────────────────
# 1. SCHEMA DEFINITIONS (The "Rules" for building a Form/Metric)
# ──────────────────────────────────────────────────────────────────────────────

class FieldDefinition(BaseModel):
    """Defines a single input on the screen (e.g., a dropdown or text box)."""
    field_id: str = Field(..., description="Unique ID for this field, e.g., 'gcs_motor'")
    label: str = Field(..., description="Human readable label, e.g., 'Motor Response'")
    type: Literal["number", "text", "textarea", "boolean", "select", "multiselect"]
    
    # Optional constraints based on the type
    options: Optional[List[str]] = Field(None, description="Used if type is 'select'")
    min_val: Optional[float] = None
    max_val: Optional[float] = None
    unit: Optional[str] = Field(None, description="e.g., 'mmHg', 'ml'")
    required: bool = False

class TemplateCreate(BaseModel):
    """Defines an entire clinical form or complex metric."""
    name: str = Field(..., description="e.g., 'Neurosurgery Post-Op Note' or 'GCS Score'")
    kind: Literal["clinical_note", "vitals_metric"] = Field(..., description="Determines where this shows up in the UI")
    specialty_tags: List[str] = Field(default=[], description="e.g., ['Neurosurgery', 'ICU']")
    fields: List[FieldDefinition]

class RecordSubmit(BaseModel):
    """The payload sent when a doctor actually fills out the form."""
    patient_id: str
    encounter_id: Optional[str] = None
    template_id: str
    data: Dict[str, Any] = Field(..., description="A flexible JSON dictionary containing the answers.")


# ──────────────────────────────────────────────────────────────────────────────
# 2. THE API ROUTER
# ──────────────────────────────────────────────────────────────────────────────

def build_dynamic_templates_router(*, db, get_current_user, log_audit, client_fingerprint=None):
    r = APIRouter(prefix="/api/dynamic", tags=["dynamic_templates"])

    # --- TEMPLATE MANAGEMENT (Building the Forms) ---

    @r.post("/templates")
    async def create_template(t: TemplateCreate, request: Request, user: dict = Depends(get_current_user)):
        """Creates a new form blueprint that clinicians can use."""
        tid = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        
        doc = t.dict()
        doc.update({
            "id": tid,
            "created_by": user["id"],
            "created_by_name": user.get("name"),
            "created_at": now,
            "is_active": True
        })
        
        await db.ehr_templates.insert_one(doc)
        
        # Audit log
        if log_audit and client_fingerprint:
            await log_audit(db, user["id"], "CREATE", "DYNAMIC_TEMPLATE", tid,
                          client_fingerprint(request),
                          {"template_name": t.name, "kind": t.kind})
        
        doc.pop("_id", None)
        return doc

    @r.get("/templates")
    async def list_active_templates(
        kind: Optional[str] = None,
        specialty: Optional[str] = None,
        limit: int = Query(100, ge=1, le=1000),
        user: dict = Depends(get_current_user)
    ):
        """Fetches available forms, optionally filtered by 'clinical_note' or 'vitals_metric', and specialty."""
        query: Dict[str, Any] = {"is_active": True}
        
        if kind:
            query["kind"] = kind
        
        if specialty:
            query["specialty_tags"] = {"$in": [specialty]}
            
        rows = await db.ehr_templates.find(query, {"_id": 0}).sort("created_at", -1).to_list(limit)
        return rows

    @r.get("/templates/{template_id}")
    async def get_template(template_id: str, user: dict = Depends(get_current_user)):
        """Fetches a specific template by ID."""
        template = await db.ehr_templates.find_one(
            {"id": template_id, "is_active": True},
            {"_id": 0}
        )
        if not template:
            raise HTTPException(404, "Template not found")
        return template

    @r.put("/templates/{template_id}")
    async def update_template(
        template_id: str,
        updates: Dict[str, Any],
        request: Request,
        user: dict = Depends(get_current_user)
    ):
        """Updates an existing template (admin/creator only)."""
        template = await db.ehr_templates.find_one({"id": template_id}, {"_id": 0})
        if not template:
            raise HTTPException(404, "Template not found")
        
        # Only creator or admin can edit
        if template.get("created_by") != user["id"] and user.get("role") != "admin":
            raise HTTPException(403, "Only creator or admin can edit template")
        
        # Prevent changing ID and creation metadata
        safe_updates = {k: v for k, v in updates.items() 
                       if k not in ["id", "created_by", "created_by_name", "created_at"]}
        safe_updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        safe_updates["updated_by"] = user["id"]
        
        result = await db.ehr_templates.update_one(
            {"id": template_id},
            {"$set": safe_updates}
        )
        
        if result.matched_count == 0:
            raise HTTPException(404, "Template not found")
        
        # Audit log
        if log_audit and client_fingerprint:
            await log_audit(db, user["id"], "UPDATE", "DYNAMIC_TEMPLATE", template_id,
                          client_fingerprint(request), safe_updates)
        
        return {"ok": True, "updated_count": result.modified_count}

    @r.delete("/templates/{template_id}")
    async def delete_template(
        template_id: str,
        request: Request,
        user: dict = Depends(get_current_user)
    ):
        """Soft-deletes a template (admin/creator only)."""
        template = await db.ehr_templates.find_one({"id": template_id}, {"_id": 0})
        if not template:
            raise HTTPException(404, "Template not found")
        
        # Only creator or admin can delete
        if template.get("created_by") != user["id"] and user.get("role") != "admin":
            raise HTTPException(403, "Only creator or admin can delete template")
        
        await db.ehr_templates.update_one(
            {"id": template_id},
            {"$set": {
                "is_active": False,
                "deleted_at": datetime.now(timezone.utc).isoformat(),
                "deleted_by": user["id"]
            }}
        )
        
        # Audit log
        if log_audit and client_fingerprint:
            await log_audit(db, user["id"], "SOFT_DELETE", "DYNAMIC_TEMPLATE", template_id,
                          client_fingerprint(request), {})
        
        return {"ok": True}


    # --- RECORD MANAGEMENT (Filling out the Forms) ---

    @r.post("/records")
    async def submit_record(
        rec: RecordSubmit,
        request: Request,
        user: dict = Depends(get_current_user)
    ):
        """Saves a patient's data against a specific template."""
        # 1. Validate the template exists
        tpl = await db.ehr_templates.find_one({"id": rec.template_id, "is_active": True})
        if not tpl:
            raise HTTPException(404, "Template not found or inactive")

        # 2. Save the flexible schema
        rid = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        
        doc = rec.dict()
        doc.update({
            "id": rid,
            "template_name": tpl.get("name"),
            "template_kind": tpl.get("kind"),
            "recorded_by": user["id"],
            "recorded_by_name": user.get("name"),
            "recorded_at": now
        })
        
        await db.ehr_records.insert_one(doc)
        
        # Audit log
        if log_audit and client_fingerprint:
            await log_audit(db, user["id"], "CREATE", "DYNAMIC_RECORD", rid,
                          client_fingerprint(request),
                          {"patient_id": rec.patient_id, "template_id": rec.template_id})
        
        doc.pop("_id", None)
        return doc

    @r.get("/records/{record_id}")
    async def get_record(record_id: str, user: dict = Depends(get_current_user)):
        """Fetches a specific record."""
        record = await db.ehr_records.find_one({"id": record_id}, {"_id": 0})
        if not record:
            raise HTTPException(404, "Record not found")
        return record
        
    @r.get("/records/patient/{patient_id}")
    async def get_patient_records(
        patient_id: str,
        kind: Optional[str] = None,
        template_id: Optional[str] = None,
        days_back: int = Query(30, ge=1, le=365),
        limit: int = Query(200, ge=1, le=500),
        user: dict = Depends(get_current_user)
    ):
        """Fetches all records for a patient with efficient aggregation and filtering.
        
        Supports:
        - kind filter: 'clinical_note' or 'vitals_metric'
        - template_id: specific template
        - days_back: only records from N days ago to now (default 30)
        - limit: max records to return (default 200, max 500)
        """
        cutoff_date = (datetime.now(timezone.utc) - timedelta(days=days_back)).isoformat()
        
        # Build MongoDB aggregation pipeline for efficiency
        pipeline = []
        
        # Stage 1: Match patient and date
        match_stage: Dict[str, Any] = {
            "patient_id": patient_id,
            "recorded_at": {"$gte": cutoff_date}
        }
        
        if template_id:
            match_stage["template_id"] = template_id
        
        pipeline.append({"$match": match_stage})
        
        # Stage 2: If kind is specified, add template lookup to filter by kind
        if kind:
            pipeline.append({
                "$lookup": {
                    "from": "ehr_templates",
                    "localField": "template_id",
                    "foreignField": "id",
                    "as": "template_info"
                }
            })
            pipeline.append({
                "$match": {
                    "template_info.kind": kind
                }
            })
            pipeline.append({
                "$unwind": "$template_info"
            })
            pipeline.append({
                "$project": {
                    "_id": 0,
                    "id": 1,
                    "patient_id": 1,
                    "encounter_id": 1,
                    "template_id": 1,
                    "template_name": 1,
                    "template_kind": "$template_info.kind",
                    "data": 1,
                    "recorded_by": 1,
                    "recorded_by_name": 1,
                    "recorded_at": 1
                }
            })
        else:
            pipeline.append({
                "$project": {"_id": 0}
            })
        
        # Stage 3: Sort and limit
        pipeline.append({"$sort": {"recorded_at": -1}})
        pipeline.append({"$limit": limit})
        
        # Execute aggregation
        records = await db.ehr_records.aggregate(pipeline).to_list(limit)
        
        return {
            "patient_id": patient_id,
            "count": len(records),
            "records": records
        }

    return r 