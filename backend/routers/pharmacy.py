from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
import uuid

class InventoryAdd(BaseModel):
    drug_name: str
    batch_number: str
    distributor_name: str
    quantity: int
    expiry_date: str

class DispenseRequest(BaseModel):
    order_id: str
    quantity_dispensed: int
    batch_number: str

def build_pharmacy_router(*, db, get_current_user, require_roles, log_audit, client_fingerprint):
    r = APIRouter(prefix="/api/pharmacy", tags=["pharmacy"])

    @r.post("/inventory")
    async def add_stock(item: InventoryAdd, request: Request, user: dict = Depends(require_roles("admin", "pharmacist"))):
        """Logs incoming stock from distributors with batch tracking."""
        doc = {
            "id": str(uuid.uuid4()),
            **item.model_dump(),
            "added_by": user["id"],
            "added_at": datetime.now(timezone.utc).isoformat()
        }
        await db.pharmacy_inventory.insert_one(doc)
        await log_audit(db, user["id"], "CREATE", "INVENTORY", doc["id"], client_fingerprint(request), {"drug": item.drug_name})
        return {"status": "success", "inventory_id": doc["id"]}

    @r.post("/dispense")
    async def dispense_drug(req: DispenseRequest, request: Request, user: dict = Depends(require_roles("pharmacist", "admin"))):
        """Deducts stock and unlocks the MAR for nursing administration."""
        order = await db.drug_orders.find_one({"id": req.order_id})
        if not order:
            raise HTTPException(404, "Drug order not found")

        # Inventory Deduction Logic
        stock = await db.pharmacy_inventory.find_one({"batch_number": req.batch_number, "drug_name": order["drug"]})
        if not stock or stock["quantity"] < req.quantity_dispensed:
            raise HTTPException(400, "Insufficient stock in specified batch")

        await db.pharmacy_inventory.update_one(
            {"id": stock["id"]},
            {"$inc": {"quantity": -req.quantity_dispensed}}
        )

        # Log Dispensing Event
        dispense_id = str(uuid.uuid4())
        await db.pharmacy_dispense_logs.insert_one({
            "id": dispense_id,
            "order_id": req.order_id,
            "patient_id": order["patient_id"],
            "batch_number": req.batch_number,
            "quantity": req.quantity_dispensed,
            "dispensed_by": user["name"],
            "timestamp": datetime.now(timezone.utc).isoformat()
        })

        await log_audit(db, user["id"], "EDIT", "DRUG_ORDER", req.order_id, client_fingerprint(request), {"action": "dispensed"})
        return {"status": "dispensed", "remaining_stock": stock["quantity"] - req.quantity_dispensed}
    
    @r.get("/queue")
    async def get_dispense_queue(user: dict = Depends(require_roles("pharmacist", "admin"))):
        """Fetches all active drug orders across the hospital that need dispensing."""
        # In a production app, we would join patient names here. 
        # For the MVP, we pull the orders and sort by newest.
        orders = await db.drug_orders.find(
            {"status": "active", "is_deleted": False}
        ).sort("created_at", -1).to_list(200)
        return orders

    @r.get("/inventory")
    async def get_inventory(user: dict = Depends(require_roles("pharmacist", "admin"))):
        """Fetches current live stock levels."""
        stock = await db.pharmacy_inventory.find({}).sort("drug_name", 1).to_list(500)
        return stock

    return r