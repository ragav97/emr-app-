from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from typing import Optional, Dict, Any
from datetime import datetime, timezone

# ──────────────────────────────────────────────────────────────────────────────
# Pydantic Models
# ──────────────────────────────────────────────────────────────────────────────
class VitalsPayload(BaseModel):
    patient_id: str
    patient_category: str = "adult"  # Options: adult, pediatric, maternal
    rr: Optional[int] = None
    spo2: Optional[int] = None
    on_oxygen: Optional[bool] = False
    sys_bp: Optional[int] = None
    hr: Optional[int] = None
    temp: Optional[float] = None
    consciousness: Optional[str] = "A" # A, C, V, P, U

# ──────────────────────────────────────────────────────────────────────────────
# Clinical Scoring Engines
# ──────────────────────────────────────────────────────────────────────────────
def calculate_news2(v: VitalsPayload) -> Dict[str, Any]:
    """Calculates NEWS2 score for General Adult populations."""
    score = 0
    single_parameter_max = False
    
    def add_points(pts):
        nonlocal score, single_parameter_max
        score += pts
        if pts == 3: single_parameter_max = True

    if v.rr is not None:
        if v.rr <= 8 or v.rr >= 25: add_points(3)
        elif 21 <= v.rr <= 24: add_points(2)
        elif 9 <= v.rr <= 11: add_points(1)

    if v.spo2 is not None:
        if v.spo2 <= 91: add_points(3)
        elif 92 <= v.spo2 <= 93: add_points(2)
        elif 94 <= v.spo2 <= 95: add_points(1)

    if v.on_oxygen: add_points(2)

    if v.sys_bp is not None:
        if v.sys_bp <= 90 or v.sys_bp >= 220: add_points(3)
        elif 91 <= v.sys_bp <= 100: add_points(2)
        elif 101 <= v.sys_bp <= 110: add_points(1)

    if v.hr is not None:
        if v.hr <= 40 or v.hr >= 131: add_points(3)
        elif 111 <= v.hr <= 130: add_points(2)
        elif 41 <= v.hr <= 50 or 91 <= v.hr <= 110: add_points(1)

    if v.temp is not None:
        if v.temp <= 35.0: add_points(3)
        elif v.temp >= 39.1: add_points(2)
        elif 35.1 <= v.temp <= 36.0 or 38.1 <= v.temp <= 39.0: add_points(1)

    if v.consciousness and v.consciousness.upper() != 'A': 
        add_points(3)

    if score >= 7:
        tier, action = "High", "Stat emergency assessment / ICU consult"
    elif score >= 5 or single_parameter_max:
        tier, action = "Medium", "Urgent review by ward doctor"
    else:
        tier, action = "Low", "Routine 4-6 hourly monitoring"

    return {
        "score": score,
        "tier": tier,
        "action": action,
        "single_parameter_max": single_parameter_max,
        "calculated_at": datetime.now(timezone.utc).isoformat()
    }

def calculate_pews(v: VitalsPayload) -> Dict[str, Any]:
    """Stub for Pediatric Early Warning Score (PEWS)."""
    return {
        "score": 0, "tier": "Pending", "action": "PEWS logic not yet implemented",
        "single_parameter_max": False, "calculated_at": datetime.now(timezone.utc).isoformat()
    }

def calculate_mews(v: VitalsPayload) -> Dict[str, Any]:
    """Stub for Maternal Early Warning Score (MEWS)."""
    return {
        "score": 0, "tier": "Pending", "action": "MEWS logic not yet implemented",
        "single_parameter_max": False, "calculated_at": datetime.now(timezone.utc).isoformat()
    }

# ──────────────────────────────────────────────────────────────────────────────
# Router Builder
# ──────────────────────────────────────────────────────────────────────────────
def build_clinical_intelligence_router(*, db, get_current_user, log_audit, client_fingerprint):
    r = APIRouter(prefix="/api/clinical-intelligence", tags=["clinical_intelligence"])

    @r.post("/evaluate-risk")
    async def evaluate_patient_risk(
        payload: VitalsPayload,
        request: Request,
        user: dict = Depends(get_current_user) # SECURED
    ):
        """
        Multi-Specialty Risk Evaluator.
        Routes vitals to the correct scoring engine based on patient category.
        """
        cat = payload.patient_category.lower()
        
        # 1. Routing Engine
        if cat == "pediatric":
            result = calculate_pews(payload)
            engine_used = "PEWS"
        elif cat == "maternal":
            result = calculate_mews(payload)
            engine_used = "MEWS"
        else:
            result = calculate_news2(payload)
            engine_used = "NEWS2"
        
        # 2. Cryptographic Audit Trail (NABH Compliance)
        await log_audit(
            db, 
            user["id"], 
            "CALCULATE", 
            "RISK_SCORE", 
            payload.patient_id, 
            client_fingerprint(request),
            {
                "patient_category": cat,
                "engine_used": engine_used,
                "score": result.get("score"),
                "tier": result.get("tier"),
                "vitals_snapshot": payload.model_dump()
            }
        )
        
        return {"status": "success", "engine": engine_used, "risk_profile": result}

    return r