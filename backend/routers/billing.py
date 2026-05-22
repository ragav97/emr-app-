"""Billing module — Immutable ledger, Payments, Transparent Invoicing, and External Export.

Collections:
  - billing_charges: Immutable records of clinical services rendered.
  - billing_payments: Records of funds collected (Cash & Digital).
  - billing_packages: Applied treatment packages.
"""
from __future__ import annotations

import os
import uuid
import hmac
import hashlib
from datetime import datetime, timezone
from typing import Any, Dict, Optional, List

from fastapi import APIRouter, Depends, HTTPException, Request, Header
from pydantic import BaseModel, Field

# Razorpay Configuration
try:
    import razorpay
except ImportError:
    razorpay = None

RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET")
RAZORPAY_WEBHOOK_SECRET = os.environ.get("RAZORPAY_WEBHOOK_SECRET")

rzp_client = None
if razorpay and RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET:
    rzp_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

# --- Models ---
class ChargeCreate(BaseModel):
    patient_id: str
    encounter_id: str
    service_name: str = Field(..., description="e.g., Neurosurgery Consult, CT Scan")
    category: str = Field(..., description="consultation | investigation | pharmacy | procedure")
    amount: float = Field(..., ge=0)
    package_id: Optional[str] = Field(None, description="Applied package identifier")
    package_name: Optional[str] = Field(None)
    is_package_inclusion: bool = False

class PackageApplyRequest(BaseModel):
    patient_id: str
    encounter_id: str
    package_id: str
    package_name: str
    expires_at: Optional[str] = None
    status: str = "ACTIVE"

class ChargeReverse(BaseModel):
    reason: str = Field(..., min_length=5)

class PaymentInitiate(BaseModel):
    patient_id: str
    amount: float = Field(..., gt=0, description="Amount in INR")
    description: Optional[str] = "Hospital Bill Payment"

class CashPaymentRecord(BaseModel):
    patient_id: str
    amount: float = Field(..., gt=0)
    receipt_number: Optional[str] = None
    notes: Optional[str] = None

# --- Router Factory ---
def build_billing_router(*, db, require_roles, log_audit, client_fingerprint, get_current_user) -> APIRouter:
    r = APIRouter(prefix="/api/billing", tags=["billing"])

    async def _fetch_active_package(patient_id: str, encounter_id: str, package_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        query = {"patient_id": patient_id, "encounter_id": encounter_id, "status": "ACTIVE"}
        if package_id: query["package_id"] = package_id
        return await db.billing_packages.find_one(query)

    # 1. Clinical Charging & Packages
    @r.post("/packages/apply")
    async def apply_package(payload: PackageApplyRequest, request: Request, user: dict = Depends(require_roles("admin", "consultant", "doctor", "nurse"))):
        now = datetime.now(timezone.utc).isoformat()
        package_record = {"id": str(uuid.uuid4()), **payload.model_dump(), "applied_at": now, "created_at": now}
        await db.billing_packages.insert_one(package_record)
        await log_audit(db, user["id"], "CREATE", "BILLING_PACKAGE", package_record["id"], client_fingerprint(request), payload.model_dump())
        return package_record

    @r.get("/packages/active/{patient_id}")
    async def get_active_packages(patient_id: str, request: Request, user: dict = Depends(require_roles("admin", "consultant", "doctor", "nurse", "allied_health"))):
        active_packages = await db.billing_packages.find({"patient_id": patient_id, "status": "ACTIVE"}).to_list(50)
        await log_audit(db, user["id"], "VIEW", "BILLING_PACKAGE", patient_id, client_fingerprint(request), {"count": len(active_packages)})
        return {"patient_id": patient_id, "active_packages": active_packages, "count": len(active_packages)}

    @r.post("/charges")
    async def create_charge(c: ChargeCreate, request: Request, user: dict = Depends(require_roles("admin", "consultant", "doctor", "nurse", "pharmacist"))):
        now = datetime.now(timezone.utc).isoformat()
        charge_id = str(uuid.uuid4())
        
        active_package = None
        if c.package_id: active_package = await _fetch_active_package(c.patient_id, c.encounter_id, c.package_id)
        elif c.is_package_inclusion: active_package = await _fetch_active_package(c.patient_id, c.encounter_id)
        
        is_package_charge = bool(active_package) or c.is_package_inclusion
        actual_billed_amount = 0.0 if is_package_charge else c.amount

        doc = {
            "id": charge_id, "patient_id": c.patient_id, "encounter_id": c.encounter_id,
            "service_name": c.service_name, "category": c.category,
            "package_id": c.package_id if c.package_id else (active_package["package_id"] if active_package else None),
            "package_name": c.package_name if c.package_name else (active_package["package_name"] if active_package else None),
            "base_cost": c.amount, "billed_amount": actual_billed_amount,
            "is_package_inclusion": is_package_charge, "status": "PENDING", "created_at": now
        }
        await db.billing_charges.insert_one(doc)
        await log_audit(db, user["id"], "CREATE", "BILLING_CHARGE", charge_id, client_fingerprint(request), {"amount": actual_billed_amount})
        return doc

    @r.post("/charges/{charge_id}/reverse")
    async def reverse_charge(charge_id: str, payload: ChargeReverse, request: Request, user: dict = Depends(require_roles("admin", "consultant"))):
        now = datetime.now(timezone.utc).isoformat()
        charge = await db.billing_charges.find_one({"id": charge_id})
        if not charge: raise HTTPException(404, "Charge not found")
        if charge.get("status") in ("REVERSED", "INVOICED"):
            raise HTTPException(400, "Cannot reverse charge (already reversed or invoiced)")
        
        await db.billing_charges.update_one(
            {"id": charge_id}, 
            {"$set": {"status": "REVERSED", "reversed_at": now, "reversal_reason": payload.reason, "reversed_by": user["id"]}}
        )
        await log_audit(db, user["id"], "REVERSE", "BILLING_CHARGE", charge_id, client_fingerprint(request), {"reason": payload.reason})
        return {"status": "success", "charge_id": charge_id}

    # 2. Transparent Invoicing (Swiggy Style Breakdown)
    @r.get("/patient/{patient_id}/invoice-breakdown")
    async def get_transparent_invoice_breakdown(patient_id: str, request: Request, user: dict = Depends(get_current_user)):
        """Generates a Zomato/Swiggy-style transparent bill breakdown."""
        charges = await db.billing_charges.find(
            {"patient_id": patient_id, "status": {"$ne": "REVERSED"}},
            {"_id": 0}
        ).to_list(500)

        clinical_subtotal = 0.0
        itemized_clinical_charges = []
        for c in charges:
            clinical_subtotal += c["billed_amount"]
            itemized_clinical_charges.append({
                "service": c["service_name"], "category": c["category"], "amount": c["billed_amount"]
            })

        # The NeuroAlert Platform Fee
        PLATFORM_FEE_BASE = 150.00 
        PLATFORM_FEE_GST = round(PLATFORM_FEE_BASE * 0.18, 2) 
        TOTAL_PLATFORM_FEE = PLATFORM_FEE_BASE + PLATFORM_FEE_GST

        payments = await db.billing_payments.aggregate([
            {"$match": {"patient_id": patient_id, "status": "SUCCESS"}},
            {"$group": {"_id": None, "total_payments": {"$sum": "$amount"}}}
        ]).to_list(1)
        total_paid = payments[0]["total_payments"] if payments else 0.0

        grand_total = clinical_subtotal + TOTAL_PLATFORM_FEE
        amount_due = grand_total - total_paid

        receipt = {
            "patient_id": patient_id,
            "hospital_name": "Partner Hospital", 
            "breakdown": {
                "1_clinical_services": {
                    "label": "Hospital Charges (GST Exempt)",
                    "items": itemized_clinical_charges,
                    "subtotal": clinical_subtotal
                },
                "2_platform_fees": {
                    "label": "NeuroAlert Digital Convenience Fee",
                    "items": [
                        {"service": "Technology Platform Fee", "amount": PLATFORM_FEE_BASE},
                        {"service": "Taxes on Platform Fee (18% GST)", "amount": PLATFORM_FEE_GST}
                    ],
                    "subtotal": TOTAL_PLATFORM_FEE
                },
                "3_summary": {
                    "grand_total_billed": grand_total,
                    "total_paid_advance": total_paid,
                    "net_payable_now": max(amount_due, 0.0)
                }
            },
            "generated_at": datetime.now(timezone.utc).isoformat()
        }
        await log_audit(db, user["id"], "VIEW", "TRANSPARENT_INVOICE", patient_id, client_fingerprint(request))
        return receipt

    # 3. Digital Payments (UPI, Cards)
    @r.post("/payments/initiate")
    async def initiate_payment(payload: PaymentInitiate, request: Request, user: dict = Depends(get_current_user)):
        if not rzp_client: raise HTTPException(501, "Payment gateway is not configured.")
        
        amount_paise = int(payload.amount * 100)
        receipt_id = f"rcpt_{uuid.uuid4().hex[:8]}"

        try:
            rzp_order = rzp_client.order.create({  # type: ignore[attr-defined]
                "amount": amount_paise, "currency": "INR", "receipt": receipt_id,
                "notes": {"patient_id": payload.patient_id, "description": payload.description}
            })
        except Exception as e:
            raise HTTPException(500, f"Gateway Error: {str(e)}")

        pending_payment = {
            "id": str(uuid.uuid4()), "gateway_order_id": rzp_order["id"], "patient_id": payload.patient_id,
            "amount": payload.amount, "method": "DIGITAL_PENDING", "status": "PENDING",
            "created_at": datetime.now(timezone.utc).isoformat(), "initiated_by": user["id"]
        }
        await db.billing_payments.insert_one(pending_payment)
        await log_audit(db, user["id"], "CREATE", "PAYMENT_INTENT", pending_payment["id"], client_fingerprint(request))
        
        return {"gateway": "razorpay", "order_id": rzp_order["id"], "amount": payload.amount, "currency": "INR", "key_id": RAZORPAY_KEY_ID}

    @r.post("/payments/webhook/razorpay")
    async def razorpay_webhook(request: Request, x_razorpay_signature: str = Header(None)):
        if not RAZORPAY_WEBHOOK_SECRET: raise HTTPException(500, "Webhook secret not configured")

        payload_bytes = await request.body()
        expected_signature = hmac.new(bytes(RAZORPAY_WEBHOOK_SECRET, 'utf-8'), msg=payload_bytes, digestmod=hashlib.sha256).hexdigest()

        if not hmac.compare_digest(expected_signature, x_razorpay_signature):
            raise HTTPException(400, "Invalid signature")

        event = await request.json()
        if event.get("event") == "payment.captured":
            payment_entity = event["payload"]["payment"]["entity"]
            order_id = payment_entity.get("order_id")
            method = payment_entity.get("method") 
            gateway_payment_id = payment_entity.get("id")

            record = await db.billing_payments.find_one({"gateway_order_id": order_id})
            if record and record["status"] != "SUCCESS":
                await db.billing_payments.update_one(
                    {"id": record["id"]},
                    {"$set": {"status": "SUCCESS", "method": method.upper(), "gateway_payment_id": gateway_payment_id, "completed_at": datetime.now(timezone.utc).isoformat()}}
                )
                await log_audit(db, "SYSTEM", "UPDATE", "PAYMENT_SUCCESS", record["id"], "webhook", {"method": method})
        return {"status": "ok"}

    # 4. Cash Handling
    @r.post("/payments/cash")
    async def record_cash_payment(payload: CashPaymentRecord, request: Request, user: dict = Depends(require_roles("admin", "billing_clerk"))):
        now = datetime.now(timezone.utc).isoformat()
        payment_id = str(uuid.uuid4())
        doc = {
            "id": payment_id, "patient_id": payload.patient_id, "amount": payload.amount,
            "method": "CASH", "status": "SUCCESS", "receipt_number": payload.receipt_number,
            "notes": payload.notes, "collected_by": user["id"], "collected_by_name": user["name"], "completed_at": now
        }
        await db.billing_payments.insert_one(doc)
        await log_audit(db, user["id"], "CREATE", "CASH_PAYMENT", payment_id, client_fingerprint(request), {"amount": payload.amount})
        return doc

    # 5. External ERP Export
    @r.get("/export/transactions")
    async def export_transactions_for_erp(start_date: str, end_date: str, request: Request, user: dict = Depends(require_roles("admin", "system"))):
        if len(start_date) != 10 or len(end_date) != 10: raise HTTPException(400, "Format: YYYY-MM-DD")
        start_iso, end_iso = f"{start_date}T00:00:00Z", f"{end_date}T23:59:59Z"

        charges = await db.billing_charges.find({"created_at": {"$gte": start_iso, "$lte": end_iso}, "status": {"$ne": "REVERSED"}}, {"_id": 0}).to_list(1000)
        payments = await db.billing_payments.find({"completed_at": {"$gte": start_iso, "$lte": end_iso}, "status": "SUCCESS"}, {"_id": 0}).to_list(1000)

        await log_audit(db, user["id"], "EXPORT", "FINANCIAL_DATA", "system", client_fingerprint(request), {"start": start_date, "end": end_date})
        return {
            "export_metadata": {"generated_at": datetime.now(timezone.utc).isoformat(), "requested_by": user["name"], "period": {"start": start_date, "end": end_date}},
            "charges": charges, "payments": payments
        }

    return r
