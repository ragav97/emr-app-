"""Custom Metrics module — user-defined vital/observation templates + values.

Lets clinicians create ad-hoc trackable metrics (e.g. "Drain Output", "Pain Score",
"ICP") on the fly, save them as reusable templates, and record timestamped values.

Templates are shared per-ward + user so a nurse's custom metric is available to
colleagues in the same ward. Values are patient-scoped.

Endpoints:
  GET    /api/custom-metrics/templates              — list shared templates
  POST   /api/custom-metrics/templates              — create
  DELETE /api/custom-metrics/templates/{template_id}
  GET    /api/custom-metrics/values/{patient_id}    — all custom values, grouped
  POST   /api/custom-metrics/values                 — record a value
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field


class MetricTemplateIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    unit: Optional[str] = ""
    # Reference range for graph shading
    low: Optional[float] = None
    high: Optional[float] = None
    # If numeric=False, value is stored as a string (e.g. pain descriptor)
    numeric: bool = True
    color: Optional[str] = "#0B3B40"


class MetricValueIn(BaseModel):
    patient_id: str
    template_id: str
    value: str                    # stored as string; parsed float when numeric
    note: Optional[str] = ""
    recorded_at: Optional[str] = None  # optional override


def build_custom_metrics_router(*, db, get_current_user, log_audit, client_fingerprint):
    r = APIRouter(prefix="/custom-metrics", tags=["custom-metrics"])

    @r.get("/templates")
    async def list_templates(user: dict = Depends(get_current_user)):
        rows = await db.custom_metric_templates.find(
            {"is_deleted": {"$ne": True}}, {"_id": 0}
        ).sort("created_at", -1).to_list(200)
        return rows

    @r.post("/templates")
    async def create_template(t: MetricTemplateIn, request: Request,
                              user: dict = Depends(get_current_user)):
        tid = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        doc = {
            "id": tid, "name": t.name.strip(), "unit": (t.unit or "").strip(),
            "low": t.low, "high": t.high, "numeric": t.numeric,
            "color": t.color or "#0B3B40",
            "author_id": user["id"], "author_name": user.get("name"),
            "author_role": user.get("role"),
            "created_at": now, "is_deleted": False,
        }
        await db.custom_metric_templates.insert_one(doc)
        await log_audit(db, user["id"], "CREATE", "CASE_SHEET", tid,
                        client_fingerprint(request),
                        {"kind": "custom_metric_template", "name": t.name})
        doc.pop("_id", None)
        return doc

    @r.delete("/templates/{template_id}")
    async def delete_template(template_id: str, request: Request,
                               user: dict = Depends(get_current_user)):
        t = await db.custom_metric_templates.find_one(
            {"id": template_id}, {"_id": 0}
        )
        if not t:
            raise HTTPException(404, "template_not_found")
        # Only author or admin can delete
        if t.get("author_id") != user["id"] and user.get("role") != "admin":
            raise HTTPException(403, "only_author_or_admin_can_delete")
        await db.custom_metric_templates.update_one(
            {"id": template_id}, {"$set": {"is_deleted": True,
                                             "deleted_at": datetime.now(timezone.utc).isoformat(),
                                             "deleted_by": user["id"]}},
        )
        await log_audit(db, user["id"], "SOFT_DELETE", "CASE_SHEET", template_id,
                        client_fingerprint(request),
                        {"kind": "custom_metric_template"})
        return {"ok": True}

    @r.get("/values/{patient_id}")
    async def list_values(patient_id: str, user: dict = Depends(get_current_user)):
        rows = await db.custom_metric_values.find(
            {"patient_id": patient_id}, {"_id": 0}
        ).sort("recorded_at", 1).to_list(2000)
        return rows

    @r.post("/values")
    async def record_value(v: MetricValueIn, request: Request,
                            user: dict = Depends(get_current_user)):
        tpl = await db.custom_metric_templates.find_one(
            {"id": v.template_id, "is_deleted": {"$ne": True}}, {"_id": 0}
        )
        if not tpl:
            raise HTTPException(404, "template_not_found")
        vid = str(uuid.uuid4())
        now = v.recorded_at or datetime.now(timezone.utc).isoformat()

        parsed_numeric: Optional[float] = None
        if tpl.get("numeric"):
            try:
                parsed_numeric = float(v.value)
            except (ValueError, TypeError):
                parsed_numeric = None

        doc = {
            "id": vid,
            "patient_id": v.patient_id,
            "template_id": v.template_id,
            "template_name": tpl.get("name"),
            "unit": tpl.get("unit"),
            "value": v.value,
            "value_numeric": parsed_numeric,
            "note": v.note or "",
            "recorded_at": now,
            "recorded_by": user["id"],
            "recorded_by_name": user.get("name"),
            "recorded_by_role": user.get("role"),
        }
        await db.custom_metric_values.insert_one(doc)
        await log_audit(db, user["id"], "CREATE", "VITALS", vid,
                        client_fingerprint(request),
                        {"kind": "custom_metric_value", "template": tpl.get("name"),
                         "patient_id": v.patient_id})
        doc.pop("_id", None)
        return doc

    return r
