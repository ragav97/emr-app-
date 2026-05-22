"""Insurance & TPA Management Module.
Tracks the lifecycle of cashless claims, split billing, and bank settlements.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

class ClaimInitiate(BaseModel):
    patient_id: str
    encounter_id: str
    tpa_name: str = Field(..., description="e.g., Star Health, CMCHIS, HDFC Ergo")
    policy_number: str
    estimated_bill_amount: float
    notes: Optional[str] = None

class PreAuthUpdate(BaseModel):
    status: str = Field(..., description="PRE_AUTH_APPROVED | PRE_AUTH_REJECTED | QUERY_RAISED")
    approved_amount: Optional[float] = None
    tpa_reference_id: Optional[str] = None
    notes: Optional[str] = None

class ClaimSettlement(BaseModel):
    amount_settled_by_bank: float
    disallowance_amount: float
    utr_number: str = Field(..., description="Bank transaction reference")
    notes: Optional[str] = None

def build_insurance_router(*, db, require_roles, log_audit, client_fingerprint) -> APIRouter:
    r = APIRouter(prefix="/api/insurance", tags=["insurance"])

    @r.post("/claims/initiate")
    async def initiate_claim(payload: ClaimInitiate, request: Request, user: dict = Depends(require_roles("admin", "tpa_coordinator", "billing_clerk"))):
        claim_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        
        doc = {
            "id": claim_id, "patient_id": payload.patient_id, "encounter_id": payload.encounter_id,
            "tpa_name": payload.tpa_name, "policy_number": payload.policy_number,
            "estimated_bill_amount": payload.estimated_bill_amount, "status": "PRE_AUTH_PENDING",
            "pre_auth_approved_amount": 0.0, "final_settled_amount": 0.0, "disallowance_amount": 0.0,
            "created_at": now, "initiated_by": user["id"]
        }
        await db.insurance_claims.insert_one(doc)
        await log_audit(db, user["id"], "CREATE", "INSURANCE_CLAIM", claim_id, client_fingerprint(request), {"tpa": payload.tpa_name})
        return doc

    @r.patch("/claims/{claim_id}/preauth")
    async def update_preauth(claim_id: str, payload: PreAuthUpdate, request: Request, user: dict = Depends(require_roles("admin", "tpa_coordinator"))):
        claim = await db.insurance_claims.find_one({"id": claim_id})
        if not claim: raise HTTPException(404, "Claim not found")

        update_data = {
            "status": payload.status,
            "pre_auth_approved_amount": payload.approved_amount or claim.get("pre_auth_approved_amount", 0.0),
            "tpa_reference_id": payload.tpa_reference_id,
            "last_updated_at": datetime.now(timezone.utc).isoformat(),
            "last_updated_by": user["id"]
        }
        await db.insurance_claims.update_one({"id": claim_id}, {"$set": update_data})
        await log_audit(db, user["id"], "UPDATE", "INSURANCE_PREAUTH", claim_id, client_fingerprint(request), {"status": payload.status})
        return {"status": "success", "claim_id": claim_id}

    @r.post("/claims/{claim_id}/settle")
    async def settle_claim(claim_id: str, payload: ClaimSettlement, request: Request, user: dict = Depends(require_roles("admin", "finance_manager"))):
        claim = await db.insurance_claims.find_one({"id": claim_id})
        if not claim: raise HTTPException(404, "Claim not found")
        
        now = datetime.now(timezone.utc).isoformat()
        
        await db.insurance_claims.update_one(
            {"id": claim_id},
            {"$set": {
                "status": "SETTLED", "final_settled_amount": payload.amount_settled_by_bank,
                "disallowance_amount": payload.disallowance_amount, "utr_number": payload.utr_number,
                "settled_at": now, "settled_by": user["id"]
            }}
        )

        payment_doc = {
            "id": str(uuid.uuid4()), "patient_id": claim["patient_id"], "amount": payload.amount_settled_by_bank,
            "method": "TPA_BANK_TRANSFER", "status": "SUCCESS", "receipt_number": payload.utr_number,
            "notes": f"TPA Settlement for {claim['tpa_name']}. Disallowance written off: {payload.disallowance_amount}",
            "collected_by": "SYSTEM_TPA", "completed_at": now
        }
        await db.billing_payments.insert_one(payment_doc)
        await log_audit(db, user["id"], "UPDATE", "CLAIM_SETTLED", claim_id, client_fingerprint(request), {"settled": payload.amount_settled_by_bank})
        return {"status": "settled", "payment_id": payment_doc["id"]}

    return r
