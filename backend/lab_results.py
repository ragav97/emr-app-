"""Lab Results module — real clinical lab panels and individual test values.

Replaces the old pattern where the Labs tab re-used physical vitals. Now
clinicians enter proper lab panels (CBC, BMP, LFT, Coagulation, Cardiac
enzymes, etc.) with reference ranges and flagging.

Endpoints:
  GET  /api/labs/catalog            — standard panel & metric reference catalog
  GET  /api/labs/{patient_id}       — list lab results for a patient
  POST /api/labs                    — create a new lab panel entry
  DELETE /api/labs/{result_id}      — soft-delete a lab entry
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field


# ──────────────────────────────────────────────────────────────────────────────
# Standard clinical catalog — adult reference ranges (SI / conventional mixed).
# Keys are stable; changing a key would break history. Add, don't rename.
# ──────────────────────────────────────────────────────────────────────────────
LAB_CATALOG: Dict[str, Dict[str, Any]] = {
    # ── Blood Tests: Complete Blood Count ─────────────────────────────────
    "cbc": {
        "panel": "CBC",
        "label": "Complete Blood Count",
        "category": "blood",
        "metrics": {
            "hb":        {"label": "Hemoglobin",        "unit": "g/dL",     "low": 12.0, "high": 17.5},
            "wbc":       {"label": "WBC",               "unit": "10³/µL",   "low": 4.0,  "high": 11.0},
            "plt":       {"label": "Platelets",         "unit": "10³/µL",   "low": 150,  "high": 450, "critLow": 50},
            "hct":       {"label": "Hematocrit",        "unit": "%",        "low": 36.0, "high": 52.0},
            "rbc":       {"label": "RBC",               "unit": "10⁶/µL",   "low": 4.0,  "high": 5.9},
            "mcv":       {"label": "MCV",               "unit": "fL",       "low": 80,   "high": 100},
            "neut_pct":  {"label": "Neutrophils",       "unit": "%",        "low": 40,   "high": 75},
            "lymph_pct": {"label": "Lymphocytes",       "unit": "%",        "low": 20,   "high": 45},
        },
    },
    # ── Blood Tests: Basic Metabolic Panel ─────────────────────────────────
    "bmp": {
        "panel": "BMP",
        "label": "Basic Metabolic Panel",
        "category": "blood",
        "metrics": {
            "na":        {"label": "Sodium",            "unit": "mmol/L",   "low": 135,  "high": 145, "critLow": 125, "critHigh": 155},
            "k":         {"label": "Potassium",         "unit": "mmol/L",   "low": 3.5,  "high": 5.1, "critLow": 2.8, "critHigh": 6.0},
            "cl":        {"label": "Chloride",          "unit": "mmol/L",   "low": 98,   "high": 107},
            "hco3":      {"label": "Bicarbonate",       "unit": "mmol/L",   "low": 22,   "high": 29},
            "urea":      {"label": "Urea",              "unit": "mg/dL",    "low": 15,   "high": 45},
            "creat":     {"label": "Creatinine",        "unit": "mg/dL",    "low": 0.6,  "high": 1.3},
            "glucose":   {"label": "Glucose",           "unit": "mg/dL",    "low": 70,   "high": 110, "critLow": 50, "critHigh": 400},
            "ca":        {"label": "Calcium",           "unit": "mg/dL",    "low": 8.5,  "high": 10.5},
        },
    },
    # ── Blood Tests: Liver Function Tests ──────────────────────────────────
    "lft": {
        "panel": "LFT",
        "label": "Liver Function Tests",
        "category": "blood",
        "metrics": {
            "ast":       {"label": "AST (SGOT)",        "unit": "U/L",      "low": 10,   "high": 40},
            "alt":       {"label": "ALT (SGPT)",        "unit": "U/L",      "low": 7,    "high": 56},
            "alp":       {"label": "ALP",               "unit": "U/L",      "low": 44,   "high": 147},
            "bili_tot":  {"label": "Bilirubin (Total)", "unit": "mg/dL",    "low": 0.1,  "high": 1.2},
            "bili_dir":  {"label": "Bilirubin (Direct)","unit": "mg/dL",    "low": 0.0,  "high": 0.3},
            "albumin":   {"label": "Albumin",           "unit": "g/dL",     "low": 3.5,  "high": 5.0},
            "protein":   {"label": "Total Protein",     "unit": "g/dL",     "low": 6.0,  "high": 8.3},
        },
    },
    # ── Blood Tests: Coagulation Profile ───────────────────────────────────
    "coag": {
        "panel": "Coagulation",
        "label": "Coagulation Profile",
        "category": "blood",
        "metrics": {
            "pt":        {"label": "PT",                "unit": "sec",      "low": 11,   "high": 13.5},
            "inr":       {"label": "INR",               "unit": "",         "low": 0.8,  "high": 1.2, "critHigh": 4.0},
            "aptt":      {"label": "aPTT",              "unit": "sec",      "low": 25,   "high": 35},
            "d_dimer":   {"label": "D-Dimer",           "unit": "µg/mL",    "low": 0.0,  "high": 0.5},
            "fibrinogen":{"label": "Fibrinogen",        "unit": "mg/dL",    "low": 200,  "high": 400},
        },
    },
    # ── Blood Tests: Diabetes / Lipids ─────────────────────────────────────
    "hba1c": {
        "panel": "HbA1c",
        "label": "Glycated Hemoglobin",
        "category": "blood",
        "metrics": {
            "hba1c":     {"label": "HbA1c",             "unit": "%",        "low": 4.0,  "high": 5.6},
        },
    },
    "lipid": {
        "panel": "Lipid Profile",
        "label": "Lipid Profile",
        "category": "blood",
        "metrics": {
            "chol_tot":  {"label": "Total Cholesterol", "unit": "mg/dL",    "low": 0,    "high": 200},
            "ldl":       {"label": "LDL",               "unit": "mg/dL",    "low": 0,    "high": 100},
            "hdl":       {"label": "HDL",               "unit": "mg/dL",    "low": 40,   "high": 60},
            "tg":        {"label": "Triglycerides",     "unit": "mg/dL",    "low": 0,    "high": 150},
        },
    },
    # ── Blood Tests: Inflammation / Sepsis ─────────────────────────────────
    "inflam": {
        "panel": "Inflammatory",
        "label": "CRP / Procalcitonin",
        "category": "blood",
        "metrics": {
            "crp":       {"label": "CRP",               "unit": "mg/L",     "low": 0,    "high": 10},
            "pct":       {"label": "Procalcitonin",     "unit": "ng/mL",    "low": 0.0,  "high": 0.5, "critHigh": 2.0},
            "esr":       {"label": "ESR",               "unit": "mm/hr",    "low": 0,    "high": 20},
            "lactate":   {"label": "Lactate",           "unit": "mmol/L",   "low": 0.5,  "high": 2.0, "critHigh": 4.0},
        },
    },
    # ── Blood Tests: Thyroid ───────────────────────────────────────────────
    "tft": {
        "panel": "TFT",
        "label": "Thyroid Function",
        "category": "blood",
        "metrics": {
            "tsh":       {"label": "TSH",               "unit": "µIU/mL",   "low": 0.4,  "high": 4.5},
            "ft4":       {"label": "Free T4",           "unit": "ng/dL",    "low": 0.8,  "high": 1.8},
            "ft3":       {"label": "Free T3",           "unit": "pg/mL",    "low": 2.3,  "high": 4.2},
        },
    },
    # ── Cardiac enzymes & biomarkers (Cardiac modality) ────────────────────
    "cardiac": {
        "panel": "Cardiac Markers",
        "label": "Cardiac Markers",
        "category": "cardiac",
        "metrics": {
            "trop_i":    {"label": "Troponin I",        "unit": "ng/mL",    "low": 0.0,  "high": 0.04, "critHigh": 0.5},
            "trop_t":    {"label": "Troponin T (hs)",   "unit": "ng/L",     "low": 0,    "high": 14,   "critHigh": 50},
            "ck_mb":     {"label": "CK-MB",             "unit": "ng/mL",    "low": 0.0,  "high": 5.0},
            "ck_total":  {"label": "CK (Total)",        "unit": "U/L",      "low": 30,   "high": 200},
            "bnp":       {"label": "BNP",               "unit": "pg/mL",    "low": 0,    "high": 100,  "critHigh": 400},
            "nt_probnp": {"label": "NT-proBNP",         "unit": "pg/mL",    "low": 0,    "high": 125},
            "myoglobin": {"label": "Myoglobin",         "unit": "ng/mL",    "low": 0,    "high": 90},
        },
    },
    # ── Arterial Blood Gas ─────────────────────────────────────────────────
    "abg": {
        "panel": "ABG",
        "label": "Arterial Blood Gas",
        "category": "blood",
        "metrics": {
            "ph":        {"label": "pH",                "unit": "",         "low": 7.35, "high": 7.45, "critLow": 7.20, "critHigh": 7.55},
            "pco2":      {"label": "pCO₂",              "unit": "mmHg",     "low": 35,   "high": 45},
            "po2":       {"label": "pO₂",               "unit": "mmHg",     "low": 80,   "high": 100, "critLow": 55},
            "hco3_abg":  {"label": "HCO₃",              "unit": "mmol/L",   "low": 22,   "high": 26},
            "be":        {"label": "Base Excess",       "unit": "mmol/L",   "low": -2,   "high": 2},
        },
    },
    # ── Urine Routine ──────────────────────────────────────────────────────
    "urine": {
        "panel": "Urine Routine",
        "label": "Urine Analysis",
        "category": "blood",
        "metrics": {
            "sp_grav":   {"label": "Specific Gravity",  "unit": "",         "low": 1.005,"high": 1.030},
            "u_ph":      {"label": "pH",                "unit": "",         "low": 4.6,  "high": 8.0},
            "protein_u": {"label": "Protein",           "unit": "mg/dL",    "low": 0,    "high": 10},
            "glucose_u": {"label": "Glucose",           "unit": "mg/dL",    "low": 0,    "high": 15},
        },
    },
}


def _grade(metric_def: Dict[str, Any], value: Optional[float]) -> str:
    """Return one of: normal | low | high | critical | muted."""
    if value is None or metric_def is None:
        return "muted"
    low = metric_def.get("low")
    high = metric_def.get("high")
    crit_low = metric_def.get("critLow")
    crit_high = metric_def.get("critHigh")
    if crit_low is not None and value < crit_low:
        return "critical"
    if crit_high is not None and value > crit_high:
        return "critical"
    if low is not None and value < low:
        return "low"
    if high is not None and value > high:
        return "high"
    return "normal"


class LabMetricIn(BaseModel):
    key: str                      # must exist in the catalog panel
    value: str                    # stored as string; parsed numeric when possible


class LabPanelIn(BaseModel):
    patient_id: str
    panel: str                    # catalog key e.g. "cbc", "bmp", "cardiac"
    collected_at: Optional[str] = None
    specimen: Optional[str] = ""  # serum / plasma / urine / arterial blood
    note: Optional[str] = ""
    metrics: List[LabMetricIn] = Field(default_factory=list)


def build_lab_results_router(*, db, get_current_user, log_audit, client_fingerprint):
    r = APIRouter(prefix="/labs", tags=["labs"])

    @r.get("/catalog")
    async def get_catalog(_: dict = Depends(get_current_user)):
        """Return the full lab catalog (panels + metrics + ranges) for the UI."""
        return LAB_CATALOG

    @r.get("/{patient_id}")
    async def list_results(patient_id: str, _: dict = Depends(get_current_user)):
        rows = await db.lab_results.find(
            {"patient_id": patient_id, "is_deleted": {"$ne": True}}, {"_id": 0}
        ).sort("collected_at", -1).to_list(500)
        return rows

    @r.post("")
    async def create_panel(p: LabPanelIn, request: Request,
                           user: dict = Depends(get_current_user)):
        cat = LAB_CATALOG.get(p.panel)
        if not cat:
            raise HTTPException(400, "unknown_panel")

        now = datetime.now(timezone.utc).isoformat()
        collected = p.collected_at or now

        cleaned: List[Dict[str, Any]] = []
        for m in p.metrics:
            mdef = cat["metrics"].get(m.key)
            if not mdef:
                # silently skip unknown keys so stale UI doesn't explode
                continue
            v_str = (m.value or "").strip()
            if v_str == "":
                continue
            try:
                v_num: Optional[float] = float(v_str)
            except (TypeError, ValueError):
                v_num = None
            cleaned.append({
                "key": m.key,
                "label": mdef["label"],
                "unit": mdef.get("unit", ""),
                "value": v_str,
                "value_numeric": v_num,
                "low": mdef.get("low"),
                "high": mdef.get("high"),
                "crit_low": mdef.get("critLow"),
                "crit_high": mdef.get("critHigh"),
                "flag": _grade(mdef, v_num),
            })

        if not cleaned:
            raise HTTPException(400, "no_valid_metrics")

        rid = str(uuid.uuid4())
        doc = {
            "id": rid,
            "patient_id": p.patient_id,
            "panel": p.panel,
            "panel_label": cat["label"],
            "category": cat["category"],
            "specimen": (p.specimen or "").strip(),
            "note": (p.note or "").strip(),
            "metrics": cleaned,
            "collected_at": collected,
            "created_at": now,
            "author_id": user["id"],
            "author_name": user.get("name"),
            "author_role": user.get("role"),
            "is_deleted": False,
        }
        await db.lab_results.insert_one(doc)
        await log_audit(db, user["id"], "CREATE", "CASE_SHEET", rid,
                        client_fingerprint(request),
                        {"kind": "lab_panel", "panel": p.panel,
                         "patient_id": p.patient_id, "count": len(cleaned)})
        doc.pop("_id", None)
        return doc

    @r.delete("/{result_id}")
    async def delete_result(result_id: str, request: Request,
                            user: dict = Depends(get_current_user)):
        row = await db.lab_results.find_one({"id": result_id}, {"_id": 0})
        if not row:
            raise HTTPException(404, "not_found")
        if row.get("author_id") != user["id"] and user.get("role") != "admin":
            raise HTTPException(403, "only_author_or_admin_can_delete")
        await db.lab_results.update_one(
            {"id": result_id},
            {"$set": {"is_deleted": True,
                      "deleted_at": datetime.now(timezone.utc).isoformat(),
                      "deleted_by": user["id"]}},
        )
        await log_audit(db, user["id"], "SOFT_DELETE", "CASE_SHEET", result_id,
                        client_fingerprint(request), {"kind": "lab_panel"})
        return {"ok": True}

    return r
