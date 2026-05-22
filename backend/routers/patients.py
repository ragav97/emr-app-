"""ABDM Compliant Patient Registration & Demographics.
Handles local UHID generation, ABHA ID linking, and FHIR R4 interoperability.
"""
from __future__ import annotations
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

# --- Models ---
class PatientRegistration(BaseModel):
    first_name: str = Field(..., min_length=2)
    last_name: str = Field(..., min_length=1)
    dob: str = Field(..., description="YYYY-MM-DD")
    gender: str = Field(..., description="male | female | other | unknown")
    phone_number: str = Field(..., min_length=10, max_length=15)
    email: Optional[str] = None
    address_line: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None
    blood_group: Optional[str] = None
    
    # ABDM / ABHA Requirements
    abha_number: Optional[str] = Field(None, description="14-digit ABHA ID (e.g., 91-XXXX-XXXX-XXXX)")
    abha_address: Optional[str] = Field(None, description="e.g., patient@abdm")
    emergency_contact_name: Optional[str] = None
    emergency_contact_number: Optional[str] = None

# --- Router ---
def build_patients_router(*, db, require_roles, log_audit, client_fingerprint) -> APIRouter:
    r = APIRouter(prefix="/api/patients", tags=["patients"])

    def generate_uhid(sequence_num: int) -> str:
        """Generates a standard local Hospital ID (e.g., UHID-26-00142)"""
        year = datetime.now(timezone.utc).strftime("%y")
        return f"UHID-{year}-{str(sequence_num).zfill(5)}"    

    @r.post("/register")
    async def register_patient(payload: PatientRegistration, request: Request, user: dict = Depends(require_roles("admin", "front_desk", "doctor", "nurse"))):
        """Registers a new patient with ABDM compliance fields."""
        if payload.abha_number:
            existing_abha = await db.patients.find_one({"abha_number": payload.abha_number})
            if existing_abha:
                raise HTTPException(400, "Patient with this ABHA number already registered.")

        counter = await db.counters.find_one_and_update(
            {"_id": "patient_uhid"},
            {"$inc": {"sequence_value": 1}},
            upsert=True,
            return_document=True
        )
        seq_val = counter.get("sequence_value", 1) if counter else 1
        uhid = generate_uhid(seq_val)
        now = datetime.now(timezone.utc).isoformat()
        patient_id = str(uuid.uuid4())

        patient_doc = {
            "id": patient_id, "uhid": uhid, **payload.model_dump(),
            "is_active": True, "registered_at": now, "registered_by": user["id"]
        }
        await db.patients.insert_one(patient_doc)
        await log_audit(db, user["id"], "CREATE", "PATIENT_PROFILE", patient_id, client_fingerprint(request), {"uhid": uhid, "abha_linked": bool(payload.abha_number)})
        return {"status": "success", "patient_id": patient_id, "uhid": uhid}    

    @r.get("/{patient_id}/fhir")
    async def get_patient_fhir(patient_id: str, request: Request, user: dict = Depends(require_roles("admin", "system", "doctor"))):
        """Exports the patient demographic data in the mandated HL7 FHIR R4 format."""
        patient = await db.patients.find_one({"id": patient_id}, {"_id": 0})
        if not patient: raise HTTPException(404, "Patient not found")

        identifiers = [{"use": "usual", "type": {"coding": [{"system": "[http://terminology.hl7.org/CodeSystem/v2-0203](http://terminology.hl7.org/CodeSystem/v2-0203)", "code": "MR", "display": "Medical record number"}]}, "system": "[http://yourhospital.in/uhid](http://yourhospital.in/uhid)", "value": patient["uhid"]}]
        if patient.get("abha_number"):
            identifiers.append({"use": "official", "type": {"coding": [{"system": "[https://ndhm.gov.in/standards](https://ndhm.gov.in/standards)", "code": "ABHA", "display": "Ayushman Bharat Health Account"}]}, "system": "[https://healthid.ndhm.gov.in](https://healthid.ndhm.gov.in)", "value": patient["abha_number"]})

        fhir_payload = {
            "resourceType": "Patient", "id": patient_id, "identifier": identifiers,
            "name": [{"use": "official", "text": f"{patient['first_name']} {patient['last_name']}", "family": patient["last_name"], "given": [patient["first_name"]]}],
            "telecom": [{"system": "phone", "value": patient["phone_number"], "use": "mobile"}],
            "gender": patient["gender"], "birthDate": patient["dob"],
            "address": [{"use": "home", "line": [patient.get("address_line", "")], "city": patient.get("city", ""), "state": patient.get("state", ""), "postalCode": patient.get("pincode", "")}]
        }
        await log_audit(db, user["id"], "EXPORT", "FHIR_PATIENT_RESOURCE", patient_id, client_fingerprint(request))
        return fhir_payload

    return r
