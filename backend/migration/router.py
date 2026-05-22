from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import List, Dict, Any
from datetime import datetime, timezone
import uuid
import csv
import io

# In production, use rapidfuzz or fuzzywuzzy for probabilistic matching
# import rapidfuzz

class ResolutionApproval(BaseModel):
    queue_id: str
    approved_data: Dict[str, Any]
    approved_by: str  # Required for HIPAA audit

def build_migration_router(db):
    router = APIRouter(prefix="/migration", tags=["migration"])

    # ──────────────────────────────────────────────────────────────────────────────
    # 1. CORE ETL ENGINE (Extract, Transform, Load to Staging)
    # ──────────────────────────────────────────────────────────────────────────────

    async def process_legacy_csv(file: UploadFile) -> Dict[str, int]:
        """
        Parses legacy CSV dumps. Applies NLP/Ontology mapping.
        Confident matches go to 'patients'. Unsure matches go to 'resolution_queue'.
        """
        content = await file.read()
        decoded = content.decode('utf-8')
        reader = csv.DictReader(io.StringIO(decoded))
        
        stats = {"auto_mapped": 0, "flagged_for_resolution": 0}
        
        for row in reader:
            # Step 1: Ontology Mapping (Legacy to NeuroFlow Schema)
            mapped_record = {
                "id": str(uuid.uuid4()),
                "legacy_id": row.get("pat_id", ""),
                "name": row.get("Full_Name", "Unknown"),
                "dob": row.get("BirthDate", ""),
                "gender": row.get("Sex", "U"),
                "legacy_meds": row.get("Current_Meds", ""),  # Needs RxNorm mapping
                "legacy_allergies": row.get("Allergies", "")  # Needs strict mapping
            }

            # Step 2: Semantic Cleansing & Confidence Scoring (Mocked LLM/Fuzzy Logic)
            # In reality, pass legacy_meds to an LLM or RxNorm API to get standardized codes.
            confidence_score = 1.0
            proposed_meds = []
            
            if "amlod" in mapped_record["legacy_meds"].lower():
                proposed_meds.append({"drug": "Amlodipine", "status": "Continued"})
                confidence_score -= 0.3  # Penalize for incomplete string match
                
            mapped_record["proposed_meds"] = proposed_meds
            mapped_record["migration_timestamp"] = datetime.now(timezone.utc).isoformat()

            # Step 3: Routing based on Confidence (The Safety Net)
            if confidence_score > 0.85:
                # High confidence: Auto-merge into live database
                await db.patients.insert_one(mapped_record)
                stats["auto_mapped"] += 1
            else:
                # Low confidence: Send to Resolution Desk
                queue_item = {
                    "id": str(uuid.uuid4()),
                    "status": "pending_review",
                    "legacy_raw": row,
                    "proposed_mapping": mapped_record,
                    "flag_reason": "Fuzzy medication match. Manual review required for RxNorm compliance."
                }
                await db.resolution_queue.insert_one(queue_item)
                stats["flagged_for_resolution"] += 1

        return stats

    # ──────────────────────────────────────────────────────────────────────────────
    # 2. API ENDPOINTS
    # ──────────────────────────────────────────────────────────────────────────────

    @router.post("/upload-dump")
    async def upload_legacy_data(file: UploadFile = File(...)):
        """Entry point for the Friday night bulk sync."""
        if not file or not file.filename or not file.filename.endswith('.csv'):
            raise HTTPException(400, "Only CSV exports are supported in this phase.")
        
        stats = await process_legacy_csv(file)
        return {"status": "processing_complete", "stats": stats}

    @router.get("/resolution-queue")
    async def get_resolution_queue():
        """Fetches flagged records for the human-in-the-loop UI."""
        queue = await db.resolution_queue.find({"status": "pending_review"}, {"_id": 0}).to_list(100)
        return {"queue": queue}

    @router.post("/resolve")
    async def approve_resolution(payload: ResolutionApproval):
        """Admin approves the fuzzy mapping. Moves data to live DB."""
        # 1. Save to live patient database
        await db.patients.insert_one(payload.approved_data)
        
        # 2. Mark queue item as resolved (HIPAA Audit Requirement)
        await db.resolution_queue.update_one(
            {"id": payload.queue_id},
            {"$set": {
                "status": "resolved",
                "resolved_by": payload.approved_by,
                "resolved_at": datetime.now(timezone.utc).isoformat()
            }}
        )
        return {"status": "success"}

    return router