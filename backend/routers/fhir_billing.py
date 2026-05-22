"""FHIR R4 Billing Gateway.

Accepts standard HL7 FHIR R4 ChargeItem resources from the clinical EMR
and converts them into our internal MongoDB immutable ledger items.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

# ──────────────────────────────────────────────────────────────────────────────
# 1. FHIR R4 PYDANTIC MODELS (Strict Interoperability Payloads)
# ──────────────────────────────────────────────────────────────────────────────
class FHIRReference(BaseModel):
    reference: str  # e.g., "Patient/12345-uuid"
    display: Optional[str] = None

class FHIRCodeableConcept(BaseModel):
    # e.g., {"coding": [{"system": "http://www.ama-assn.org/go/cpt", "code": "99213"}]}
    coding: List[Dict[str, str]]
    text: Optional[str] = None

class FHIRQuantity(BaseModel):
    value: float
    unit: Optional[str] = None

class ChargeItemFHIR(BaseModel):
    """HL7 FHIR R4 Standard Payload for a ChargeItem"""
    resourceType: str = Field(default="ChargeItem")
    status: str = Field(..., description="billable | not-billable | aborted | billed")
    code: FHIRCodeableConcept
    subject: FHIRReference
    context: Optional[FHIRReference] = None # The Encounter
    occurrenceDateTime: Optional[str] = None
    enterer: Optional[FHIRReference] = None
    quantity: Optional[FHIRQuantity] = None


# ──────────────────────────────────────────────────────────────────────────────
# 2. THE API ROUTER
# ──────────────────────────────────────────────────────────────────────────────
def build_fhir_billing_router(*, db, require_roles) -> APIRouter:
    r = APIRouter(prefix="/api/fhir", tags=["fhir_interoperability"])

    @r.post("/ChargeItem")
    async def receive_fhir_charge_item(
        payload: ChargeItemFHIR, 
        request: Request,
        # In prod, this would use a machine-to-machine OAuth2 token
        user: dict = Depends(require_roles("admin", "system", "doctor")) 
    ) -> Dict[str, Any]:
        """
        Receives a FHIR ChargeItem from the clinical EMR, calculates the price 
        based on the patient's active fee schedule, and drops it into the billing queue.
        """
        if payload.resourceType != "ChargeItem":
            raise HTTPException(400, "Payload must be a ChargeItem resource")

        # 1. Parse the FHIR References (Extracting UUIDs from "Patient/uuid")
        try:
            patient_id = payload.subject.reference.split("/")[-1]
            encounter_id = payload.context.reference.split("/")[-1] if payload.context else None
            doctor_id = payload.enterer.reference.split("/")[-1] if payload.enterer else None
            service_code = payload.code.coding[0]["code"]
            service_name = payload.code.text or service_code # Fallback to code if text missing
        except (IndexError, KeyError, AttributeError):
            raise HTTPException(400, "Malformed FHIR References or Coding")

        qty = payload.quantity.value if payload.quantity else 1.0

        # 2. The Pricing Engine (Scalable integration point)
        # TODO for Production: Await a DB call to a 'service_master' collection
        # e.g., catalog_item = await db.service_master.find_one({"code": service_code})
        # For now, mock the lookup:
        unit_price = 150.00 
        total_amount = unit_price * qty

        # 3. Translate to our Immutable MongoDB Ledger Schema
        charge_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        
        internal_charge = {
            "id": charge_id,
            "patient_id": patient_id,
            "encounter_id": encounter_id,
            "service_name": service_name,
            "category": "fhir_import",       # Tagged so we know it came from an external system
            "base_cost": total_amount,       # Standardized to our billing.py architecture
            "billed_amount": total_amount,   # Standardized to our billing.py architecture
            "is_package_inclusion": False,   # Default to false for external imports
            "status": "PENDING",             # Waiting to be invoiced/paid
            "created_at": now,
            "source": "FHIR_EMR_INTEGRATION",
            "ordering_physician_id": doctor_id,
            "fhir_original_status": payload.status
        }

        # Insert into our standardized MongoDB collection
        await db.billing_charges.insert_one(internal_charge)

        # 4. Return standard FHIR 201 Created Response
        return {
            "resourceType": "ChargeItem",
            "id": charge_id,
            "status": internal_charge["status"],
            "meta": {"lastUpdated": now}
        }

    return r