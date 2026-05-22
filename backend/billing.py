"""Billing module — Immutable ledger architecture for clinical workflows.

Collections:
  - billing_charges: Immutable records of clinical services rendered.
  - billing_payments: Records of funds collected.
  - billing_invoices: Frozen snapshots of finalized billing periods (v2).

Endpoints:
  POST /api/billing/packages/apply            — Apply a package to a patient encounter
  GET  /api/billing/packages/active/{patient_id} — Fetch currently active package applications
  POST /api/billing/charges                   — Log a new clinical charge
  POST /api/billing/charges/{charge_id}/reverse — Reverse an erroneous charge
  GET  /api/billing/patient/{patient_id}/balance — Fetch live financial snapshot
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field


# --- Models ---

class ChargeCreate(BaseModel):
    patient_id: str
    encounter_id: str
    service_name: str = Field(..., description="e.g., Neurosurgery Consult, CT Scan")
    category: str = Field(..., description="consultation | investigation | pharmacy | procedure")
    amount: float = Field(..., ge=0)
    package_id: Optional[str] = Field(None, description="Applied package identifier for package-linked charges")
    package_name: Optional[str] = Field(None, description="Name of the package linked to this charge")
    is_package_inclusion: bool = False


class PackageApplyRequest(BaseModel):
    patient_id: str
    encounter_id: str
    package_id: str = Field(..., description="Unique package identifier")
    package_name: str = Field(..., description="Human-readable package name")
    expires_at: Optional[str] = Field(None, description="ISO timestamp when the package expires")
    status: str = Field("ACTIVE", description="ACTIVE | EXPIRED | CANCELLED")


class ChargeReverse(BaseModel):
    reason: str = Field(..., min_length=5, description="Reason for reversing the charge")


# --- Router Factory ---

def build_billing_router(*, db, require_roles, log_audit, client_fingerprint) -> APIRouter:
    r = APIRouter(prefix="/api/billing", tags=["billing"])

    async def _fetch_active_package(
        patient_id: str,
        encounter_id: str,
        package_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        query = {
            "patient_id": patient_id,
            "encounter_id": encounter_id,
            "status": "ACTIVE",
        }
        if package_id:
            query["package_id"] = package_id
        return await db.billing_packages.find_one(query)

    @r.post("/packages/apply")
    async def apply_package(
        payload: PackageApplyRequest,
        request: Request,
        user: dict = Depends(require_roles("admin", "consultant", "doctor", "nurse")),
    ) -> Dict[str, Any]:
        """Apply a package to an encounter and record the actor in the audit trail."""
        now = datetime.now(timezone.utc).isoformat()
        package_record = {
            "id": str(uuid.uuid4()),
            "patient_id": payload.patient_id,
            "encounter_id": payload.encounter_id,
            "package_id": payload.package_id,
            "package_name": payload.package_name,
            "status": payload.status,
            "applied_at": now,
            "expires_at": payload.expires_at,
            "created_at": now,
        }

        await db.billing_packages.insert_one(package_record)
        await log_audit(
            db,
            user["id"],
            "CREATE",
            "BILLING_PACKAGE",
            package_record["id"],
            client_fingerprint(request),
            {
                "patient_id": payload.patient_id,
                "encounter_id": payload.encounter_id,
                "package_id": payload.package_id,
                "package_name": payload.package_name,
                "status": payload.status,
            },
        )

        return package_record

    @r.get("/packages/active/{patient_id}")
    async def get_active_packages(
        patient_id: str,
        request: Request,
        user: dict = Depends(require_roles("admin", "consultant", "doctor", "nurse", "allied_health")),
    ) -> Dict[str, Any]:
        """Return all active package applications for a patient."""
        active_packages = await db.billing_packages.find(
            {"patient_id": patient_id, "status": "ACTIVE"}
        ).to_list(length=50)

        await log_audit(
            db,
            user["id"],
            "VIEW",
            "BILLING_PACKAGE",
            patient_id,
            client_fingerprint(request),
            {"active_package_count": len(active_packages)},
        )

        return {
            "patient_id": patient_id,
            "active_packages": active_packages,
            "count": len(active_packages),
        }

    @r.post("/charges")
    async def create_charge(
        c: ChargeCreate,
        request: Request,
        user: dict = Depends(require_roles("admin", "consultant", "doctor", "nurse")),
    ) -> Dict[str, Any]:
        """Create an immutable charge and audit exactly who created it."""
        now = datetime.now(timezone.utc).isoformat()
        charge_id = str(uuid.uuid4())

        active_package = None
        if c.package_id:
            active_package = await _fetch_active_package(
                c.patient_id, c.encounter_id, c.package_id
            )
        elif c.is_package_inclusion:
            active_package = await _fetch_active_package(c.patient_id, c.encounter_id)

        is_package_charge = bool(active_package) or c.is_package_inclusion
        actual_billed_amount = 0.0 if is_package_charge else c.amount

        doc = {
            "id": charge_id,
            "patient_id": c.patient_id,
            "encounter_id": c.encounter_id,
            "service_name": c.service_name,
            "category": c.category,
            "package_id": c.package_id
            if c.package_id
            else (active_package["package_id"] if active_package else None),
            "package_name": c.package_name
            if c.package_name
            else (active_package["package_name"] if active_package else None),
            "base_cost": c.amount,
            "billed_amount": actual_billed_amount,
            "is_package_inclusion": is_package_charge,
            "status": "PENDING",
            "created_at": now,
        }

        await db.billing_charges.insert_one(doc)
        await log_audit(
            db,
            user["id"],
            "CREATE",
            "BILLING_CHARGE",
            charge_id,
            client_fingerprint(request),
            {
                "patient_id": c.patient_id,
                "encounter_id": c.encounter_id,
                "service_name": c.service_name,
                "amount": c.amount,
                "billed_amount": actual_billed_amount,
                "package_id": doc.get("package_id"),
                "is_package_inclusion": is_package_charge,
            },
        )

        return doc

    @r.post("/charges/{charge_id}/reverse")
    async def reverse_charge(
        charge_id: str,
        payload: ChargeReverse,
        request: Request,
        user: dict = Depends(require_roles("admin", "consultant")),
    ) -> Dict[str, Any]:
        """Reverse a charge while recording the exact user and reason."""
        now = datetime.now(timezone.utc).isoformat()

        charge = await db.billing_charges.find_one({"id": charge_id})
        if not charge:
            raise HTTPException(status_code=404, detail="Charge not found")
        if charge.get("status") == "REVERSED":
            raise HTTPException(status_code=400, detail="Charge is already reversed")
        if charge.get("status") == "INVOICED":
            raise HTTPException(
                status_code=400,
                detail="Cannot reverse a charge that has already been invoiced. Generate a credit note instead.",
            )

        reversal_data = {
            "status": "REVERSED",
            "reversed_at": now,
            "reversal_reason": payload.reason,
            "reversed_by": user["id"],
        }
        await db.billing_charges.update_one({"id": charge_id}, {"$set": reversal_data})

        await log_audit(
            db,
            user["id"],
            "REVERSE",
            "BILLING_CHARGE",
            charge_id,
            client_fingerprint(request),
            {"reason": payload.reason},
        )

        return {"status": "success", "message": "Charge successfully reversed", "charge_id": charge_id}

    @r.get("/patient/{patient_id}/balance")
    async def get_patient_balance(
        patient_id: str,
        request: Request,
        user: dict = Depends(require_roles("admin", "consultant", "doctor", "nurse", "allied_health")),
    ) -> Dict[str, Any]:
        """Return a live financial snapshot and audit the balance query."""
        charges_pipeline = [
            {"$match": {"patient_id": patient_id, "status": {"$ne": "REVERSED"}}},
            {"$group": {"_id": None, "total_charges": {"$sum": "$billed_amount"}}},
        ]
        charges_result = await db.billing_charges.aggregate(charges_pipeline).to_list(length=1)
        total_charges = charges_result[0]["total_charges"] if charges_result else 0.0

        payments_pipeline = [
            {"$match": {"patient_id": patient_id, "status": "SUCCESS"}},
            {"$group": {"_id": None, "total_payments": {"$sum": "$amount"}}},
        ]
        payments_result = await db.billing_payments.aggregate(payments_pipeline).to_list(length=1)
        total_payments = payments_result[0]["total_payments"] if payments_result else 0.0

        outstanding_balance = total_charges - total_payments

        await log_audit(
            db,
            user["id"],
            "VIEW",
            "PATIENT_BALANCE",
            patient_id,
            client_fingerprint(request),
            {
                "total_charges": total_charges,
                "total_payments": total_payments,
                "outstanding_balance": outstanding_balance,
            },
        )

        return {
            "patient_id": patient_id,
            "financial_summary": {
                "total_charges_incurred": total_charges,
                "total_payments_received": total_payments,
                "current_outstanding_balance": outstanding_balance,
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    return r
