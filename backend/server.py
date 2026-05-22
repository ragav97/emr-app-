"""NeuroAlert NABH-Compliant Ward Management Platform - Main FastAPI server."""
from dotenv import load_dotenv
from pathlib import Path
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

import os
import re
import base64
import json
import uuid
import logging
import secrets
import pymongo
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any

from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request, Response, Query
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr

from auth_utils import (
    hash_password, verify_password, create_access_token, create_refresh_token,
    create_esignature_token, decode_token, extract_token, is_within_geofence, ROLES
)
from audit import log_audit, client_fingerprint
from abbreviations import DEFAULT_APPROVED_ABBREVIATIONS, DANGEROUS_ABBREVIATIONS
from abbreviations_neuro import NEURO_ABBREVIATIONS
from handover_pdf import build_handover_pdf
from escalation import (
    escalate_if_critical, evaluate_vitals, DEFAULT_RULES as ESCALATION_DEFAULT_RULES, _load_rules as load_escalation_rules,
)
from shift_digest import (
    dispatch_shift_digests, build_scheduler, parse_token as parse_digest_token,
)
from push_service import (
    store_subscription as push_store_sub, remove_subscription as push_remove_sub,
    vapid_public_key, push_critical_alert,
)
from opd_module import build_opd_router
from opd_pdf import build_opd_pdf
from discharge import build_discharge_router
from dynamic_templates import build_dynamic_templates_router
from documents import build_documents_router
from routers.billing import build_billing_router
from routers.insurance_claims import build_insurance_router
from routers.patients import build_patients_router
from ai_chatbox import build_ai_chatbox_router
from in_hospital_services import build_in_hospital_services_router
from lab_results import build_lab_results_router
from migration.router import build_migration_router

# UNIVERSAL ADAPTERS
from llm_provider import call_fast_llm, call_strict_llm, PHIStripper
from whatsapp_manager import send_template, send_session_message, send_media_template

# ────────────────────────────────────────────────────────────────────────────────
# App setup
# ────────────────────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("neuroalert")

mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]

app = FastAPI(title="NeuroAlert NABH Platform", version="1.0")
api = APIRouter(prefix="/api")

# ────────────────────────────────────────────────────────────────────────────────
# TWILIO WHATSAPP HELPERS (Moved up to satisfy Pylance)
# ────────────────────────────────────────────────────────────────────────────────
async def _resolve_ward_whatsapp_recipients(ward_id: Optional[str]) -> List[str]:
    """Return list of E.164 phone numbers for a ward. Falls back to global env."""
    numbers: List[str] = []
    if ward_id:
        row = await db.ward_whatsapp.find_one({"ward_id": ward_id}, {"_id": 0})
        if row and row.get("recipients"):
            numbers = [n for n in row["recipients"] if n]
    if not numbers:
        fallback = os.environ.get("TWILIO_WHATSAPP_TO", "").strip()
        if fallback:
            numbers = [n.strip() for n in fallback.split(",") if n.strip()]
    return numbers

async def send_ward_whatsapp(body: str, ward_id: Optional[str] = None, to_override: Optional[str] = None) -> dict:
    import asyncio as _aio
    sid = os.environ.get("TWILIO_ACCOUNT_SID")
    token = os.environ.get("TWILIO_AUTH_TOKEN")
    from_num = os.environ.get("TWILIO_WHATSAPP_FROM")
    if not (sid and token and from_num):
        return {"sent": False, "to": [], "error": "twilio_not_configured"}
    if to_override:
        recipients = [to_override] if to_override.startswith("+") else []
    else:
        recipients = await _resolve_ward_whatsapp_recipients(ward_id)
    if not recipients:
        return {"sent": False, "to": [], "error": "no_recipients_for_ward"}

    def _send_sync():
        from twilio.rest import Client as TwilioClient
        tc = TwilioClient(sid, token)
        out: List[dict] = []
        for to in recipients:
            try:
                tm = tc.messages.create(
                    from_=f"whatsapp:{from_num}",
                    to=f"whatsapp:{to}",
                    body=body,
                )
                out.append({"to": to, "sid": tm.sid, "status": tm.status})
            except Exception as e:
                out.append({"to": to, "error": str(e)[:200]})
        return out

    try:
        results = await _aio.to_thread(_send_sync)
        any_ok = any("sid" in r for r in results)
        errs = [r["error"] for r in results if "error" in r]
        err_msg = "; ".join(errs)
        return {
            "sent": any_ok,
            "to": [r["to"] for r in results if "sid" in r],
            "failed": [r for r in results if "error" in r],
            "error": err_msg[:300] if errs and not any_ok else None,
        }
    except Exception as e:
        logger.warning(f"Twilio WhatsApp send failed: {e}")
        return {"sent": False, "to": [], "error": str(e)[:300]}

# ────────────────────────────────────────────────────────────────────────────────
# Pydantic models
# ────────────────────────────────────────────────────────────────────────────────
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    name: str
    role: str = "nurse"
    employee_id: Optional[str] = None
    department: Optional[str] = "Neurology"

class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    lat: Optional[float] = None
    lng: Optional[float] = None
    face_descriptor: Optional[List[float]] = None  
    aadhaar_last4: Optional[str] = None  
    device: Optional[str] = None

class UserOut(BaseModel):
    id: str
    email: str
    name: str
    role: str
    employee_id: Optional[str] = None
    department: Optional[str] = None
    face_enrolled: bool = False
    created_at: str

class EnrollFaceRequest(BaseModel):
    face_descriptor: List[float]

class DelegationRequest(BaseModel):
    to_user_id: str
    hours: int = Field(default=8, ge=1, le=72)
    reason: str

class PatientCreate(BaseModel):
    name: str
    age: int
    gender: str
    uhid: Optional[str] = None 
    ward_id: str
    bed: Optional[str] = None
    admission_date: Optional[str] = None
    diagnosis_summary: Optional[str] = None
    aadhaar_last4: Optional[str] = None
    attending_consultant_id: Optional[str] = None
    emergency_contact: Optional[str] = None

class PatientUpdate(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    ward_id: Optional[str] = None
    bed: Optional[str] = None
    diagnosis_summary: Optional[str] = None
    attending_consultant_id: Optional[str] = None
    admission_record: Optional[Dict[str, Any]] = None
    discharge_date: Optional[str] = None

class VitalsEntry(BaseModel):
    patient_id: str
    hr: Optional[int] = None
    bp_sys: Optional[int] = None
    bp_dia: Optional[int] = None
    spo2: Optional[int] = None
    temp: Optional[float] = None
    rr: Optional[int] = None
    gcs: Optional[int] = None
    notes: Optional[str] = None

class ClinicalNoteStructured(BaseModel):
    reason_for_admission: Optional[str] = ""
    diagnosis: Optional[str] = ""
    care_plan: Optional[str] = ""
    assessments: Optional[str] = ""
    consultations: Optional[str] = ""

class ClinicalNoteCreate(BaseModel):
    case_id: str
    source: str = "MANUAL"
    structured_data: ClinicalNoteStructured
    raw_text: Optional[str] = None

class VoiceNoteIngest(BaseModel):
    case_id: str
    raw_text: str
    lat: Optional[float] = None
    lng: Optional[float] = None

class ChatMessage(BaseModel):
    channel_id: str
    thread_id: str  
    text: str
    patient_id: Optional[str] = None
    voice_note_url: Optional[str] = None

class OfflineAction(BaseModel):
    local_id: str
    timestamp: str
    action: str  
    payload: Dict[str, Any]

class OfflineSyncRequest(BaseModel):
    encrypted_payload: Optional[str] = None 
    iv: Optional[str] = None
    actions: Optional[List[OfflineAction]] = None  
    device: Optional[str] = None

class SoftDeleteRequest(BaseModel):
    reason: str

# ────────────────────────────────────────────────────────────────────────────────
# Auth dependencies
# ────────────────────────────────────────────────────────────────────────────────
async def get_current_user(request: Request) -> dict:
    token = extract_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid token type")
    
    # This requires 'db' which is why it must live in server.py
    user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0, "password_hash": 0})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user

def require_roles(*allowed: str):
    async def dep(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in allowed and user["role"] != "admin":
            raise HTTPException(status_code=403, detail=f"Requires role: {allowed}")
        return user
    return dep

async def has_active_delegation(user_id: str) -> bool:
    now = datetime.now(timezone.utc).isoformat()
    d = await db.delegations.find_one({
        "to_user_id": user_id,
        "revoked": False,
        "expires_at": {"$gt": now},
    }, {"_id": 0})
    return d is not None

async def can_write_remote(user: dict, lat: Optional[float], lng: Optional[float]) -> bool:
    if is_within_geofence(lat, lng):
        return True
    if user["role"] in ("admin", "consultant"):
        return True
    return await has_active_delegation(user["id"])

# ────────────────────────────────────────────────────────────────────────────────
# Startup: seed admin, indexes, wards, sample data
# ────────────────────────────────────────────────────────────────────────────────
SAMPLE_WARDS = [
    {"id": "icu", "name": "Neuro ICU", "kind": "ICU", "capacity": 12},
    {"id": "er", "name": "Emergency Room", "kind": "ER", "capacity": 20},
    {"id": "general", "name": "General Ward", "kind": "General", "capacity": 40},
    {"id": "opd", "name": "Neuro OPD", "kind": "OPD", "capacity": 60},
    {"id": "opinions", "name": "Opinions", "kind": "Opinions", "capacity": 8},
]

async def _seed_indexes():
    await db.users.create_index("email", unique=True)
    await db.users.create_index("id", unique=True)
    await db.patients.create_index("uhid", unique=True, sparse=True)
    await db.patients.create_index("ward_id")
    await db.patients.create_index("is_deleted")
    await db.clinical_notes.create_index("case_id")
    await db.clinical_notes.create_index("created_at")
    await db.audit_logs.create_index("timestamp")
    await db.audit_logs.create_index("user_id")
    await db.audit_logs.create_index("resource_id")
    await db.vitals.create_index([("patient_id", pymongo.ASCENDING), ("timestamp", pymongo.DESCENDING)])
    await db.chat_messages.create_index([("thread_id", pymongo.ASCENDING), ("timestamp", pymongo.ASCENDING)])
    await db.delegations.create_index("to_user_id")
    await db.login_attempts.create_index("identifier")

async def _seed_admin(admin_email: str, admin_pwd: str):
    existing = await db.users.find_one({"email": admin_email})
    if not existing:
        await db.users.insert_one({
            "id": str(uuid.uuid4()),
            "email": admin_email,
            "password_hash": hash_password(admin_pwd),
            "name": "NeuroAlert Administrator",
            "role": "admin",
            "employee_id": "ADM-0001",
            "department": "IT Administration",
            "face_descriptor": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        logger.info(f"Seeded admin: {admin_email}")
    elif not verify_password(admin_pwd, existing["password_hash"]):
        await db.users.update_one({"email": admin_email},
                                  {"$set": {"password_hash": hash_password(admin_pwd)}})

SAMPLE_STAFF = [
    ("dr.mehta@neuroalert.in", "Consultant@2026", "Dr. Arjun Mehta", "consultant", "CONS-101"),
    ("dr.kapoor@neuroalert.in", "SrRes@2026", "Dr. Priya Kapoor", "senior_resident", "SR-201"),
    ("dr.rao@neuroalert.in", "Doctor@2026", "Dr. Vikram Rao", "doctor", "JR-301"),
    ("nurse.sneha@neuroalert.in", "Nurse@2026", "Sneha Iyer", "nurse", "NUR-401"),
    ("intern.ravi@neuroalert.in", "Intern@2026", "Ravi Sharma", "intern", "INT-501"),
]

async def _seed_sample_staff():
    for email, pwd, name, role, emp_id in SAMPLE_STAFF:
        if await db.users.find_one({"email": email}):
            continue
        await db.users.insert_one({
            "id": str(uuid.uuid4()), "email": email,
            "password_hash": hash_password(pwd), "name": name, "role": role,
            "employee_id": emp_id, "department": "Neurology",
            "face_descriptor": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })

async def _seed_wards():
    for w in SAMPLE_WARDS:
        await db.wards.update_one({"id": w["id"]}, {"$setOnInsert": w}, upsert=True)

async def _seed_abbreviations():
    for abbr, full in DEFAULT_APPROVED_ABBREVIATIONS.items():
        await db.abbreviations.update_one(
            {"abbr": abbr},
            {"$setOnInsert": {"abbr": abbr, "full_form": full, "approved": True,
                              "added_by": "system", "category": "general"}},
            upsert=True,
        )
    for abbr, full in NEURO_ABBREVIATIONS.items():
        await db.abbreviations.update_one(
            {"abbr": abbr},
            {"$setOnInsert": {"abbr": abbr, "full_form": full, "approved": True,
                              "added_by": "system", "category": "neuro"}},
            upsert=True,
        )
    for abbr, reason in DANGEROUS_ABBREVIATIONS.items():
        await db.abbreviations.update_one(
            {"abbr": abbr},
            {"$setOnInsert": {"abbr": abbr, "full_form": reason, "approved": False,
                              "dangerous": True, "added_by": "system", "category": "dangerous"}},
            upsert=True,
        )

SAMPLE_PATIENTS = [
    {"name": "Rajesh Kumar", "age": 58, "gender": "M", "ward_id": "icu", "bed": "ICU-03",
     "diagnosis_summary": "EDH post-RTA, Day 2 post craniotomy"},
    {"name": "Lakshmi Nair", "age": 42, "gender": "F", "ward_id": "icu", "bed": "ICU-07",
     "diagnosis_summary": "SAH Hunt-Hess Grade 3, coiling done"},
    {"name": "Amit Desai", "age": 31, "gender": "M", "ward_id": "general", "bed": "G-12",
     "diagnosis_summary": "Post-op Day 4, L3-L4 discectomy"},
    {"name": "Sunita Reddy", "age": 67, "gender": "F", "ward_id": "general", "bed": "G-21",
     "diagnosis_summary": "CVA left MCA, day 5, rehab phase"},
    {"name": "Master Aarav", "age": 4, "gender": "M", "ward_id": "er", "bed": "ER-02",
     "diagnosis_summary": "CPAM right lower lobe, febrile"},
]

async def _seed_vitals_for_patient(patient_id: str):
    for i in range(6):
        await db.vitals.insert_one({
            "id": str(uuid.uuid4()),
            "patient_id": patient_id,
            "hr": 70 + (i * 3) % 20,
            "bp_sys": 120 + (i * 2) % 15,
            "bp_dia": 80 + (i % 8),
            "spo2": 96 + (i % 4),
            "temp": 36.8 + (i % 3) * 0.2,
            "rr": 16 + (i % 4),
            "gcs": 14 - (i % 2),
            "timestamp": (datetime.now(timezone.utc) - timedelta(hours=6 - i)).isoformat(),
            "recorded_by": None,
        })

async def _seed_sample_patients():
    if await db.patients.count_documents({}) > 0:
        return
    consultant = await db.users.find_one({"role": "consultant"}, {"_id": 0, "id": 1})
    cons_id = consultant["id"] if consultant else None
    for s in SAMPLE_PATIENTS:
        pid = str(uuid.uuid4())
        uhid = f"NA{datetime.now().year}{str(uuid.uuid4().int)[:6]}"
        await db.patients.insert_one({
            "id": pid, "uhid": uhid, **s,
            "admission_date": datetime.now(timezone.utc).isoformat(),
            "attending_consultant_id": cons_id,
            "is_deleted": False, "deleted_at": None, "deleted_by": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "emergency_contact": "+91-98765-43210",
            "aadhaar_last4": "1234",
        })
        await _seed_vitals_for_patient(pid)

def _write_credentials_file(admin_email: str, admin_pwd: str):
    try:
        creds_path = Path("/app/memory/test_credentials.md")
        creds_path.parent.mkdir(exist_ok=True)
        creds_path.write_text(f"""# NeuroAlert Test Credentials
## Admin
- email: `{admin_email}`
- password: `{admin_pwd}`
""")
    except Exception as e:
        logger.warning(f"Couldn't write test_credentials.md: {e}")

async def seed_data():
    """Orchestrate all startup seeding in focused steps."""
    admin_email = os.environ.get("ADMIN_EMAIL", "admin@neuroalert.in")
    admin_pwd = os.environ.get("ADMIN_PASSWORD", "Admin@NeuroAlert2026")
    await _seed_indexes()
    await _seed_admin(admin_email, admin_pwd)
    await _seed_sample_staff()
    await _seed_wards()
    await _seed_abbreviations()
    await _seed_sample_patients()
    _write_credentials_file(admin_email, admin_pwd)


@app.on_event("startup")
async def startup():
    await seed_data()
    await _start_shift_digest_scheduler()

@app.on_event("shutdown")
async def shutdown():
    try:
        if getattr(app.state, "shift_scheduler", None):
            app.state.shift_scheduler.shutdown(wait=False)
    except Exception as e:
        logger.warning(f"scheduler shutdown: {e}")
    client.close()

async def _run_shift_digest_dispatch(hours: int = 12) -> List[Dict[str, Any]]:
    public_base = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
    if not public_base:
        public_base = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
    # In Phase 2, this will be wired to Whatsapp Manager for PDF sending
    return await dispatch_shift_digests(
        db,
        build_pdf_fn=build_handover_pdf,
        create_esig_fn=create_esignature_token,
        send_ward_whatsapp_fn=send_session_message, # Temp bypass
        log_audit_fn=log_audit,
        public_base_url=public_base,
        hours=hours,
    )

async def _start_shift_digest_scheduler():
    if os.environ.get("SHIFT_DIGEST_ENABLED", "true").lower() not in ("1", "true", "yes"):
        logger.info("Shift digest scheduler disabled (SHIFT_DIGEST_ENABLED=false)")
        return
    hours_csv = os.environ.get("SHIFT_DIGEST_HOURS_IST", "07,19")
    scheduler = build_scheduler(dispatcher_fn=_run_shift_digest_dispatch, hours_ist_csv=hours_csv)
    try:
        scheduler.start()
        app.state.shift_scheduler = scheduler
        jobs = [j.id for j in scheduler.get_jobs()]
        logger.info(f"Shift digest scheduler started — jobs: {jobs}")
    except Exception as e:
        logger.warning(f"Failed to start shift digest scheduler: {e}")

# ────────────────────────────────────────────────────────────────────────────────
# Helpers
# ────────────────────────────────────────────────────────────────────────────────
def set_auth_cookies(response: Response, access: str, refresh: str):
    response.set_cookie("access_token", access, httponly=True, secure=True,
                        samesite="none", max_age=60 * 60 * 12, path="/")
    response.set_cookie("refresh_token", refresh, httponly=True, secure=True,
                        samesite="none", max_age=60 * 60 * 24 * 7, path="/")

def user_public(user: dict) -> dict:
    return {
        "id": user["id"],
        "email": user["email"],
        "name": user["name"],
        "role": user["role"],
        "employee_id": user.get("employee_id"),
        "department": user.get("department"),
        "face_enrolled": bool(user.get("face_descriptor")),
        "face_descriptor_dim": len(user["face_descriptor"]) if user.get("face_descriptor") else 0,
        "aadhaar_enrolled": bool(user.get("aadhaar_last4")),
        "aadhaar_last4_masked": ("XXXX-" + user["aadhaar_last4"]) if user.get("aadhaar_last4") else "",
        "personal_whatsapp": user.get("personal_whatsapp", ""),
        "assigned_wards": user.get("assigned_wards", []),
        "created_at": user.get("created_at"),
    }

def cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0

# ────────────────────────────────────────────────────────────────────────────────
# Health
# ────────────────────────────────────────────────────────────────────────────────
@api.get("/")
async def root():
    return {"app": "NeuroAlert", "version": "1.0", "nabh_compliant": True}

@api.get("/health")
async def health():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}

# ────────────────────────────────────────────────────────────────────────────────
# AUTH
# ────────────────────────────────────────────────────────────────────────────────
@api.post("/auth/register")
async def register(req: RegisterRequest, request: Request, response: Response):
    if req.role not in ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Allowed: {ROLES}")
    email = req.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="Email already registered")
    uid = str(uuid.uuid4())
    user = {
        "id": uid, "email": email, "password_hash": hash_password(req.password),
        "name": req.name, "role": req.role, "employee_id": req.employee_id,
        "department": req.department, "face_descriptor": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await db.users.insert_one(user)
    access = create_access_token(uid, email, req.role)
    refresh = create_refresh_token(uid)
    set_auth_cookies(response, access, refresh)
    await log_audit(db, uid, "CREATE", "USER", uid, client_fingerprint(request),
                    {"email": email, "role": req.role})
    return {"user": user_public(user), "access_token": access}

@api.post("/auth/login")
async def login(req: LoginRequest, request: Request, response: Response):
    email = req.email.lower()
    ip = request.client.host if request.client else "unknown"
    key = f"{ip}:{email}"

    attempt = await db.login_attempts.find_one({"identifier": key})
    if attempt and attempt.get("count", 0) >= 5:
        locked_until = attempt.get("locked_until")
        if locked_until and locked_until > datetime.now(timezone.utc).isoformat():
            raise HTTPException(status_code=429, detail="Too many attempts. Try in 15 min.")

    user = await db.users.find_one({"email": email})
    if not user or not verify_password(req.password, user["password_hash"]):
        await db.login_attempts.update_one(
            {"identifier": key},
            {"$inc": {"count": 1},
             "$set": {"locked_until": (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()}},
            upsert=True,
        )
        raise HTTPException(status_code=401, detail="Invalid credentials")

    face_verified = True
    face_threshold = 0.6
    face_sim = None
    if user.get("face_descriptor") and req.face_descriptor:
        face_sim = cosine_similarity(user["face_descriptor"], req.face_descriptor)
        face_verified = face_sim >= face_threshold
        if not face_verified:
            raise HTTPException(status_code=401, detail="Face mismatch. Please retry or use password only.")

    aadhaar_ok = True
    if user.get("aadhaar_last4"):
        if not req.aadhaar_last4:
            raise HTTPException(status_code=401, detail="Aadhaar last-4 required for this user.")
        if not re.fullmatch(r"\d{4}", req.aadhaar_last4):
            raise HTTPException(status_code=400, detail="Aadhaar last-4 must be exactly 4 digits.")
        if req.aadhaar_last4 != user["aadhaar_last4"]:
            raise HTTPException(status_code=401, detail="Aadhaar last-4 mismatch.")
        aadhaar_ok = True

    in_geofence = is_within_geofence(req.lat, req.lng)
    can_remote = user["role"] in ("admin", "consultant") or await has_active_delegation(user["id"])

    await db.login_attempts.delete_one({"identifier": key})
    access = create_access_token(user["id"], email, user["role"])
    refresh = create_refresh_token(user["id"])
    set_auth_cookies(response, access, refresh)

    await log_audit(db, user["id"], "LOGIN", "USER", user["id"], client_fingerprint(request),
                    {"in_geofence": in_geofence, "face_used": bool(req.face_descriptor),
                     "face_similarity": round(face_sim, 3) if face_sim is not None else None,
                     "aadhaar_used": bool(user.get("aadhaar_last4")),
                     "lat": req.lat, "lng": req.lng})

    return {
        "user": user_public(user),
        "access_token": access,
        "session": {
            "in_geofence": in_geofence,
            "can_write_remote": can_remote,
            "face_verified": face_verified,
            "face_similarity": round(face_sim, 3) if face_sim is not None else None,
            "aadhaar_verified": aadhaar_ok,
        },
    }

@api.post("/auth/logout")
async def logout(request: Request, response: Response, user: dict = Depends(get_current_user)):
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")
    await log_audit(db, user["id"], "LOGOUT", "USER", user["id"], client_fingerprint(request))
    return {"ok": True}

@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    active_delegation = await db.delegations.find_one({
        "to_user_id": user["id"],
        "revoked": False,
        "expires_at": {"$gt": datetime.now(timezone.utc).isoformat()},
    }, {"_id": 0})
    return {"user": user_public(user), "active_delegation": active_delegation}

@api.post("/auth/enroll-face")
async def enroll_face(req: EnrollFaceRequest, request: Request, user: dict = Depends(get_current_user)):
    if len(req.face_descriptor) < 64:
        raise HTTPException(status_code=400, detail="Face descriptor too short")
    await db.users.update_one({"id": user["id"]}, {"$set": {"face_descriptor": req.face_descriptor}})
    await log_audit(db, user["id"], "EDIT", "USER", user["id"], client_fingerprint(request),
                    {"action": "face_enrolled", "descriptor_dim": len(req.face_descriptor)})
    return {"ok": True, "face_enrolled": True, "descriptor_dim": len(req.face_descriptor)}

class AadhaarEnrolRequest(BaseModel):
    aadhaar_last4: str

@api.post("/auth/enroll-aadhaar")
async def enroll_aadhaar(req: AadhaarEnrolRequest, request: Request,
                          user: dict = Depends(get_current_user)):
    if not re.fullmatch(r"\d{4}", req.aadhaar_last4):
        raise HTTPException(400, "Aadhaar last-4 must be exactly 4 digits")
    await db.users.update_one({"id": user["id"]}, {"$set": {"aadhaar_last4": req.aadhaar_last4}})
    await log_audit(db, user["id"], "EDIT", "USER", user["id"], client_fingerprint(request),
                    {"action": "aadhaar_last4_enrolled"})
    return {"ok": True, "aadhaar_enrolled": True, "masked": "XXXX-" + req.aadhaar_last4}

@api.delete("/auth/enroll-aadhaar")
async def clear_aadhaar(request: Request, user: dict = Depends(get_current_user)):
    await db.users.update_one({"id": user["id"]}, {"$unset": {"aadhaar_last4": ""}})
    await log_audit(db, user["id"], "EDIT", "USER", user["id"], client_fingerprint(request),
                    {"action": "aadhaar_last4_cleared"})
    return {"ok": True, "aadhaar_enrolled": False}

@api.post("/auth/delegation")
async def create_delegation(req: DelegationRequest, request: Request,
                             user: dict = Depends(require_roles("consultant", "admin"))):
    target = await db.users.find_one({"id": req.to_user_id})
    if not target:
        raise HTTPException(status_code=404, detail="Target user not found")
    if target["role"] not in ("senior_resident", "doctor"):
        raise HTTPException(status_code=400, detail="Can only delegate to senior_resident or doctor")
    delegation = {
        "id": str(uuid.uuid4()),
        "from_user_id": user["id"],
        "to_user_id": req.to_user_id,
        "reason": req.reason,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=req.hours)).isoformat(),
        "revoked": False,
    }
    await db.delegations.insert_one(delegation)
    await log_audit(db, user["id"], "DELEGATE", "DELEGATION", delegation["id"],
                    client_fingerprint(request), {"to": req.to_user_id, "hours": req.hours})
    delegation.pop("_id", None)
    return delegation

@api.get("/auth/delegations")
async def list_delegations(user: dict = Depends(get_current_user)):
    q = {} if user["role"] == "admin" else {"$or": [{"from_user_id": user["id"]}, {"to_user_id": user["id"]}]}
    rows = await db.delegations.find(q, {"_id": 0}).sort("created_at", -1).to_list(200)
    return rows

@api.delete("/auth/delegation/{did}")
async def revoke_delegation(did: str, request: Request,
                             user: dict = Depends(require_roles("consultant", "admin"))):
    d = await db.delegations.find_one({"id": did})
    if not d:
        raise HTTPException(status_code=404, detail="Delegation not found")
    if d["from_user_id"] != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Only grantor or admin can revoke")
    await db.delegations.update_one({"id": did}, {"$set": {"revoked": True, "revoked_at": datetime.now(timezone.utc).isoformat()}})
    await log_audit(db, user["id"], "REVOKE", "DELEGATION", did, client_fingerprint(request))
    return {"ok": True}

# ────────────────────────────────────────────────────────────────────────────────
# USERS (admin) + directory
# ────────────────────────────────────────────────────────────────────────────────
@api.get("/users")
async def list_users(user: dict = Depends(get_current_user),
                     role: Optional[str] = None):
    q = {}
    if role:
        q["role"] = role
    rows = await db.users.find(q, {"_id": 0, "password_hash": 0, "face_descriptor": 0}).to_list(500)
    return rows

# ────────────────────────────────────────────────────────────────────────────────
# WARDS
# ────────────────────────────────────────────────────────────────────────────────
@api.get("/wards")
async def list_wards(user: dict = Depends(get_current_user)):
    wards = await db.wards.find({}, {"_id": 0}).to_list(50)
    for w in wards:
        w["active_patient_count"] = await db.patients.count_documents(
            {"ward_id": w["id"], "is_deleted": False}
        )
    return wards

def new_uhid() -> str:
    y = datetime.now().year
    n = secrets.randbelow(999999)
    return f"NA{y}{str(n).zfill(6)}"

# ────────────────────────────────────────────────────────────────────────────────
# PATIENTS
# ────────────────────────────────────────────────────────────────────────────────
@api.post("/patients")
async def create_patient(p: PatientCreate, request: Request,
                          user: dict = Depends(require_roles("admin", "consultant", "senior_resident", "doctor", "nurse"))):
    pid = str(uuid.uuid4())
    uhid = p.uhid or new_uhid()
    if not re.match(r"^NA\d{4}\d{6}$", uhid):
        raise HTTPException(status_code=400, detail="UHID must match NABH format NA{YYYY}{NNNNNN}")
    if await db.patients.find_one({"uhid": uhid}):
        raise HTTPException(status_code=400, detail="UHID already exists")
    doc = {
        "id": pid, "uhid": uhid,
        "name": p.name, "age": p.age, "gender": p.gender,
        "ward_id": p.ward_id, "bed": p.bed,
        "admission_date": p.admission_date or datetime.now(timezone.utc).isoformat(),
        "diagnosis_summary": p.diagnosis_summary,
        "aadhaar_last4": p.aadhaar_last4,
        "attending_consultant_id": p.attending_consultant_id,
        "emergency_contact": p.emergency_contact,
        "is_deleted": False, "deleted_at": None, "deleted_by": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "created_by": user["id"],
    }
    await db.patients.insert_one(doc)
    await log_audit(db, user["id"], "CREATE", "PATIENT", pid, client_fingerprint(request), {"uhid": uhid})
    doc.pop("_id", None)
    return doc

@api.get("/patients")
async def list_patients(ward_id: Optional[str] = None,
                         include_deleted: bool = False,
                         search: Optional[str] = None,
                         user: dict = Depends(get_current_user)):
    q: Dict[str, Any] = {}
    if not include_deleted or user["role"] != "admin":
        q["is_deleted"] = False
    if ward_id:
        q["ward_id"] = ward_id
    if search:
        q["$or"] = [
            {"name": {"$regex": search, "$options": "i"}},
            {"uhid": {"$regex": search, "$options": "i"}},
        ]
    rows = await db.patients.find(q, {"_id": 0}).sort("created_at", -1).to_list(500)
    return rows

@api.get("/patients/{pid}")
async def get_patient(pid: str, request: Request, user: dict = Depends(get_current_user)):
    p = await db.patients.find_one({"id": pid}, {"_id": 0})
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")
    await log_audit(db, user["id"], "VIEW", "PATIENT", pid, client_fingerprint(request))
    return p

@api.patch("/patients/{pid}")
async def update_patient(pid: str, upd: PatientUpdate, request: Request,
                          user: dict = Depends(require_roles("admin", "consultant", "senior_resident", "doctor", "nurse"))):
    p = await db.patients.find_one({"id": pid})
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")
    changes = {k: v for k, v in upd.model_dump().items() if v is not None}
    if changes:
        await db.patients.update_one({"id": pid}, {"$set": changes})
        await log_audit(db, user["id"], "EDIT", "PATIENT", pid, client_fingerprint(request), {"fields": list(changes.keys())})
    updated = await db.patients.find_one({"id": pid}, {"_id": 0})
    return updated

@api.delete("/patients/{pid}")
async def soft_delete_patient(pid: str, req: SoftDeleteRequest, request: Request,
                               user: dict = Depends(require_roles("admin", "consultant"))):
    p = await db.patients.find_one({"id": pid})
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")
    await db.patients.update_one({"id": pid}, {"$set": {
        "is_deleted": True,
        "deleted_at": datetime.now(timezone.utc).isoformat(),
        "deleted_by": user["id"],
        "delete_reason": req.reason,
    }})
    await log_audit(db, user["id"], "SOFT_DELETE", "PATIENT", pid, client_fingerprint(request), {"reason": req.reason})
    return {"ok": True}

@api.delete("/case/{case_id}")
async def soft_delete_case(case_id: str, req: SoftDeleteRequest, request: Request,
                            user: dict = Depends(require_roles("admin", "consultant"))):
    note = await db.clinical_notes.find_one({"id": case_id})
    if not note:
        raise HTTPException(status_code=404, detail="Case / note not found")
    await db.clinical_notes.update_one({"id": case_id}, {"$set": {
        "is_deleted": True,
        "deleted_at": datetime.now(timezone.utc).isoformat(),
        "deleted_by": user["id"],
        "delete_reason": req.reason,
    }})
    await log_audit(db, user["id"], "SOFT_DELETE", "CASE_SHEET", case_id, client_fingerprint(request), {"reason": req.reason})
    return {"ok": True}

# ────────────────────────────────────────────────────────────────────────────────
# VITALS
# ────────────────────────────────────────────────────────────────────────────────
@api.post("/vitals")
async def add_vitals(v: VitalsEntry, request: Request,
                      user: dict = Depends(require_roles("admin", "consultant", "senior_resident", "doctor", "nurse"))):
    row = {
        "id": str(uuid.uuid4()),
        "patient_id": v.patient_id,
        "hr": v.hr, "bp_sys": v.bp_sys, "bp_dia": v.bp_dia,
        "spo2": v.spo2, "temp": v.temp, "rr": v.rr, "gcs": v.gcs,
        "notes": v.notes,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "recorded_by": user["id"],
    }
    await db.vitals.insert_one(row)
    await log_audit(db, user["id"], "CREATE", "VITALS", row["id"], client_fingerprint(request), {"patient_id": v.patient_id})
    row.pop("_id", None)

    try:
        patient = await db.patients.find_one({"id": v.patient_id}, {"_id": 0})
        if patient:
            esc = await escalate_if_critical(
                db, patient=patient, vitals=row, recorded_by=user,
                send_whatsapp_fn=send_template, # Passed our new Universal Adapter
                log_audit_fn=log_audit,
                fingerprint=client_fingerprint(request),
            )
            if esc:
                row["escalation"] = esc
                try:
                    push_result = await push_critical_alert(
                        db, patient=patient, vitals=row,
                        triggers=esc.get("triggers", []),
                        severity=esc.get("severity", "critical"),
                        alert_id=esc.get("alert_id", ""),
                        ward_id=patient.get("ward_id"),
                    )
                    row["escalation"]["web_push"] = push_result
                except Exception as pe:
                    logger.warning(f"web-push fan-out failed: {pe}")
    except Exception as e:
        logger.warning(f"Escalation pipeline failed: {e}")

    return row

@api.get("/vitals/{patient_id}")
async def get_vitals(patient_id: str, limit: int = 50, user: dict = Depends(get_current_user)):
    rows = await db.vitals.find({"patient_id": patient_id}, {"_id": 0}).sort("timestamp", -1).to_list(limit)
    return list(reversed(rows))

# ────────────────────────────────────────────────────────────────────────────────
# CLINICAL NOTES + VOICE INGEST (LLM Powered via Standard OpenAI API)
# ────────────────────────────────────────────────────────────────────────────────
async def detect_abbreviations(text: str) -> Dict[str, Any]:
    candidates = set(re.findall(r"\b[A-Z][A-Z0-9]{1,5}\b", text))
    approved = await db.abbreviations.find({"approved": True}, {"_id": 0, "abbr": 1}).to_list(500)
    approved_set = {a["abbr"] for a in approved}
    dangerous_rows = await db.abbreviations.find({"dangerous": True}, {"_id": 0}).to_list(100)
    dangerous_map = {d["abbr"]: d["full_form"] for d in dangerous_rows}

    flagged = []
    dangerous = []
    for c in candidates:
        if c in dangerous_map:
            dangerous.append({"abbr": c, "message": dangerous_map[c]})
        elif c not in approved_set:
            flagged.append(c)
    return {"flagged": flagged, "dangerous": dangerous}

async def gemini_parse_voice_note(raw_text: str):
    try:
        system = (
            "You are a clinical documentation assistant for an NABH-compliant Indian hospital. "
            "Parse the voice-note into STRICT JSON with ONLY these 5 keys: "
            "reason_for_admission, diagnosis, care_plan, assessments, consultations. "
            "Use empty string '' for fields not present. Keep entries concise but clinically complete. "
            "Use full medical terms; keep approved abbreviations. "
            "Respond with ONLY the JSON object — no markdown, no commentary."
        )
        raw = await call_fast_llm(system_prompt=system, user_prompt=f"Voice note to parse:\n\n{raw_text}", require_json=True)
        data = json.loads(raw)
        keys = ["reason_for_admission", "diagnosis", "care_plan", "assessments", "consultations"]
        return {k: str(data.get(k, "") or "") for k in keys}
    except Exception as e:
        logger.error(f"Voice parse failed: {e}")
        return {
            "reason_for_admission": "", "diagnosis": "", "care_plan": "",
            "assessments": f"[Auto-parse failed, manual review required] {raw_text}", "consultations": "",
        }

@api.post("/ingest/voice-note")
async def ingest_voice_note(req: VoiceNoteIngest, request: Request,
                             user: dict = Depends(require_roles("admin", "consultant", "senior_resident", "doctor", "nurse", "intern"))):
    if not await can_write_remote(user, req.lat, req.lng):
        raise HTTPException(status_code=403, detail="You must be inside hospital geofence or hold an active delegation to write notes remotely.")

    structured = await gemini_parse_voice_note(req.raw_text)
    all_text = " ".join(structured.values())
    abbr_scan = await detect_abbreviations(all_text + " " + req.raw_text)

    note_id = str(uuid.uuid4())
    e_sig_token = create_esignature_token(user["id"], note_id)
    note = {
        "id": note_id, "case_id": req.case_id, "author_id": user["id"],
        "author_name": user["name"], "author_role": user["role"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "e_signature_token": e_sig_token, "source": "VOICE_GEMINI",
        "raw_text": req.raw_text, "structured_data": structured,
        "contains_flagged_abbreviations": bool(abbr_scan["flagged"] or abbr_scan["dangerous"]),
        "flagged_abbreviations": abbr_scan["flagged"],
        "dangerous_abbreviations": abbr_scan["dangerous"],
        "is_signed": False, "is_deleted": False,
    }
    await db.clinical_notes.insert_one(note)
    await log_audit(db, user["id"], "CREATE", "VOICE_NOTE", note_id, client_fingerprint(request),
                    {"case_id": req.case_id, "flagged_count": len(abbr_scan["flagged"])})
    note.pop("_id", None)
    return note

@api.post("/clinical-notes")
async def create_clinical_note(n: ClinicalNoteCreate, request: Request,
                                user: dict = Depends(require_roles("admin", "consultant", "senior_resident", "doctor", "nurse", "intern"))):
    all_text = " ".join(n.structured_data.model_dump().values()) + " " + (n.raw_text or "")
    abbr_scan = await detect_abbreviations(all_text)
    note_id = str(uuid.uuid4())
    note = {
        "id": note_id, "case_id": n.case_id,
        "author_id": user["id"], "author_name": user["name"], "author_role": user["role"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "e_signature_token": create_esignature_token(user["id"], note_id),
        "source": n.source,
        "raw_text": n.raw_text,
        "structured_data": n.structured_data.model_dump(),
        "contains_flagged_abbreviations": bool(abbr_scan["flagged"] or abbr_scan["dangerous"]),
        "flagged_abbreviations": abbr_scan["flagged"],
        "dangerous_abbreviations": abbr_scan["dangerous"],
        "is_signed": False,
        "is_deleted": False,
    }
    await db.clinical_notes.insert_one(note)
    await log_audit(db, user["id"], "CREATE", "CASE_SHEET", note_id, client_fingerprint(request), {"case_id": n.case_id})
    note.pop("_id", None)
    return note

@api.post("/clinical-notes/{note_id}/sign")
async def sign_note(note_id: str, request: Request,
                     user: dict = Depends(get_current_user)):
    note = await db.clinical_notes.find_one({"id": note_id})
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    if note["author_id"] != user["id"] and user["role"] not in ("admin", "consultant"):
        raise HTTPException(status_code=403, detail="Only author or consultant can sign")
    await db.clinical_notes.update_one({"id": note_id}, {"$set": {
        "is_signed": True,
        "signed_at": datetime.now(timezone.utc).isoformat(),
        "signed_by": user["id"],
    }})
    await log_audit(db, user["id"], "SIGN", "CASE_SHEET", note_id, client_fingerprint(request))
    return {"ok": True}

@api.post("/clinical-notes/{note_id}/commit-plan")
async def commit_plan(note_id: str, request: Request,
                       user: dict = Depends(require_roles(
                           "admin", "consultant", "senior_resident", "doctor"))):
    note = await db.clinical_notes.find_one({"id": note_id})
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    if note.get("is_deleted"):
        raise HTTPException(status_code=400, detail="Cannot commit a deleted note")
    care_plan_text = (note.get("structured_data") or {}).get("care_plan", "").strip()
    if not care_plan_text:
        raise HTTPException(status_code=400, detail="Note has no care_plan to commit")

    now = datetime.now(timezone.utc).isoformat()
    await db.clinical_notes.update_one(
        {"id": note_id},
        {"$set": {
            "is_signed": True,
            "signed_at": note.get("signed_at") or now,
            "signed_by": note.get("signed_by") or user["id"],
            "committed_to_plan": True,
            "committed_at": now,
            "committed_by": user["id"],
            "committed_by_name": user["name"],
        }},
    )
    await db.patients.update_one(
        {"id": note["case_id"]},
        {"$set": {
            "active_care_plan": {
                "text": care_plan_text,
                "source": note.get("rag_source") or note.get("source") or "",
                "committed_by": user["name"],
                "committed_by_role": user["role"],
                "committed_at": now,
                "note_id": note_id,
            }
        }},
    )
    if not note.get("is_signed"):
        await log_audit(db, user["id"], "SIGN", "CASE_SHEET", note_id,
                        client_fingerprint(request), {"via": "commit-plan"})
    await log_audit(db, user["id"], "COMMIT", "CARE_PLAN", note_id,
                    client_fingerprint(request), {
                        "patient_id": note["case_id"],
                        "source": note.get("rag_source") or note.get("source"),
                    })

    return {
        "ok": True, "note_id": note_id, "committed_at": now,
        "committed_by": user["name"], "care_plan_preview": care_plan_text[:240],
    }

@api.get("/clinical-notes/case/{case_id}")
async def list_case_notes(case_id: str, user: dict = Depends(get_current_user)):
    rows = await db.clinical_notes.find({"case_id": case_id, "is_deleted": False}, {"_id": 0}).sort("created_at", -1).to_list(200)
    return rows

# ────────────────────────────────────────────────────────────────────────────────
# HANDOVER
# ────────────────────────────────────────────────────────────────────────────────
@api.get("/handover/generate/{ward_id}")
async def generate_handover(ward_id: str, hours: int = 24, request: Optional[Request] = None,
                             user: dict = Depends(get_current_user)):
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    patients = await db.patients.find({"ward_id": ward_id, "is_deleted": False}, {"_id": 0}).to_list(200)

    timeline = []
    for p in patients:
        notes = await db.clinical_notes.find({
            "case_id": p["id"], "is_deleted": False, "created_at": {"$gte": since}
        }, {"_id": 0}).sort("created_at", 1).to_list(100)
        vitals = await db.vitals.find({
            "patient_id": p["id"], "timestamp": {"$gte": since}
        }, {"_id": 0}).sort("timestamp", 1).to_list(200)
        events = []
        for n in notes:
            events.append({"type": "note", "at": n["created_at"], "data": n})
        for v in vitals:
            events.append({"type": "vitals", "at": v["timestamp"], "data": v})
        events.sort(key=lambda x: x["at"])
        timeline.append({"patient": p, "events": events})

    if request:
        await log_audit(db, user["id"], "EXPORT", "CASE_SHEET", f"handover:{ward_id}",
                        client_fingerprint(request), {"hours": hours, "patient_count": len(patients)})
    return {
        "ward_id": ward_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "generated_by": user_public(user),
        "window_hours": hours,
        "timeline": timeline,
    }

@api.get("/handover/generate/{ward_id}/pdf")
async def generate_handover_pdf(ward_id: str, hours: int = 12, request: Optional[Request] = None,
                                  user: dict = Depends(get_current_user)):
    from fastapi.responses import Response
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    patients = await db.patients.find({"ward_id": ward_id, "is_deleted": False}, {"_id": 0}).to_list(200)
    timeline = []
    for p in patients:
        notes = await db.clinical_notes.find({
            "case_id": p["id"], "is_deleted": False, "created_at": {"$gte": since}
        }, {"_id": 0}).sort("created_at", 1).to_list(200)
        vitals = await db.vitals.find({
            "patient_id": p["id"], "timestamp": {"$gte": since}
        }, {"_id": 0}).sort("timestamp", 1).to_list(500)
        events = []
        for n in notes:
            events.append({"type": "note", "at": n["created_at"], "data": n})
        for v in vitals:
            events.append({"type": "vitals", "at": v["timestamp"], "data": v})
        events.sort(key=lambda x: x["at"])
        timeline.append({"patient": p, "events": events})

    ward_doc = await db.wards.find_one({"id": ward_id}, {"_id": 0})
    ward_name = (ward_doc or {}).get("name", ward_id)
    generated_at = datetime.now(timezone.utc).isoformat()
    export_id = str(uuid.uuid4())
    e_sig = create_esignature_token(user["id"], f"handover:{ward_id}:{export_id}")

    pdf_bytes = build_handover_pdf(
        ward_name=ward_name, ward_id=ward_id, window_hours=hours,
        timeline=timeline, generated_by=user_public(user),
        generated_at=generated_at, e_signature_token=e_sig,
    )

    if request:
        await log_audit(db, user["id"], "EXPORT", "CASE_SHEET", f"handover_pdf:{ward_id}",
                        client_fingerprint(request),
                        {"hours": hours, "patient_count": len(patients),
                         "export_id": export_id, "bytes": len(pdf_bytes),
                         "e_signature_token_tail": e_sig[-10:]})

    filename = f"handover_{ward_id}_{hours}h_{generated_at[:10]}.pdf"
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"',
                 "X-Export-Id": export_id,
                 "X-E-Signature-Tail": e_sig[-10:]},
    )

# ────────────────────────────────────────────────────────────────────────────────
# SHIFT HANDOVER DIGEST
# ────────────────────────────────────────────────────────────────────────────────
@api.post("/shift-digest/run-now")
async def run_shift_digest_now(hours: int = 12,
                                 user: dict = Depends(require_roles("admin", "consultant"))):
    results = await _run_shift_digest_dispatch(hours=hours)
    return {"ran_at": datetime.now(timezone.utc).isoformat(), "hours": hours,
            "ward_count": len(results), "results": results}

@api.get("/shift-digest/list")
async def list_shift_digests(limit: int = 30,
                               user: dict = Depends(require_roles("admin", "consultant"))):
    rows = await db.shift_digests.find(
        {}, {"_id": 0, "pdf_b64": 0}
    ).sort("generated_at", -1).to_list(limit)
    return rows

@api.get("/shift-digest/{token}/pdf")
async def get_shift_digest_pdf(token: str, request: Request):
    from fastapi.responses import Response as FastResponse
    parsed = parse_digest_token(token)
    if not parsed:
        raise HTTPException(status_code=403, detail="invalid_or_expired_token")
    row = await db.shift_digests.find_one({"id": parsed["digest_id"]}, {"_id": 0})
    if not row:
        raise HTTPException(status_code=404, detail="digest_not_found")
    if row.get("token") != token:
        raise HTTPException(status_code=403, detail="token_mismatch")

    try:
        pdf_bytes = base64.b64decode(row["pdf_b64"])
    except Exception:
        raise HTTPException(status_code=500, detail="pdf_decode_failed")

    await log_audit(db, None, "VIEW", "CASE_SHEET", row["id"], client_fingerprint(request),
                    {"kind": "shift_digest_fetch", "ward_id": row.get("ward_id"),
                     "token_tail": token[-12:]})
    filename = f"shift_digest_{row['ward_id']}_{row['generated_at'][:10]}.pdf"
    return FastResponse(
        content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"',
                 "X-Digest-Id": row["id"],
                 "X-Expires-At": row.get("expires_at", "")},
    )

# ────────────────────────────────────────────────────────────────────────────────
# CRITICAL ALERT ESCALATION
# ────────────────────────────────────────────────────────────────────────────────
class PersonalWhatsApp(BaseModel):
    personal_whatsapp: str  

@api.post("/users/me/whatsapp")
async def set_my_personal_whatsapp(req: PersonalWhatsApp, request: Request,
                                    user: dict = Depends(get_current_user)):
    num = req.personal_whatsapp.strip()
    if num and not num.startswith("+"):
        raise HTTPException(400, "E.164 required (start with +country-code)")
    await db.users.update_one({"id": user["id"]}, {"$set": {"personal_whatsapp": num}})
    await log_audit(db, user["id"], "EDIT", "USER", user["id"], client_fingerprint(request),
                    {"field": "personal_whatsapp"})
    return {"ok": True, "personal_whatsapp": num}

class EscalationRulesIn(BaseModel):
    rules: List[Dict[str, Any]]

@api.get("/escalation/rules")
async def get_escalation_rules(user: dict = Depends(require_roles("admin", "consultant"))):
    rules = await load_escalation_rules(db)
    return {"rules": rules, "defaults": ESCALATION_DEFAULT_RULES}

@api.put("/escalation/rules")
async def set_escalation_rules(req: EscalationRulesIn, request: Request,
                                user: dict = Depends(require_roles("admin"))):
    clean: List[Dict[str, Any]] = []
    for r in req.rules:
        if not all(k in r for k in ("metric", "op", "value", "severity", "label")):
            raise HTTPException(400, f"invalid rule: {r}")
        if r["op"] not in ("<", "<=", ">", ">=", "=="):
            raise HTTPException(400, f"invalid op: {r['op']}")
        clean.append({k: r[k] for k in ("metric", "op", "value", "severity", "label")})
    await db.escalation_rules.update_one(
        {"id": "default"}, {"$set": {"id": "default", "rules": clean,
                                       "updated_by": user["id"],
                                       "updated_at": datetime.now(timezone.utc).isoformat()}},
        upsert=True,
    )
    await log_audit(db, user["id"], "EDIT", "USER", "escalation_rules",
                    client_fingerprint(request), {"rule_count": len(clean)})
    return {"ok": True, "rules": clean}

class EscalationTest(BaseModel):
    patient_id: str
    hr: Optional[int] = None
    bp_sys: Optional[int] = None
    bp_dia: Optional[int] = None
    spo2: Optional[int] = None
    temp: Optional[float] = None
    rr: Optional[int] = None
    gcs: Optional[int] = None

@api.post("/escalation/test")
async def escalation_dry_run(req: EscalationTest,
                              user: dict = Depends(require_roles("admin", "consultant"))):
    rules = await load_escalation_rules(db)
    vitals = req.model_dump()
    hits = evaluate_vitals(vitals, rules)
    return {"would_fire": bool(hits), "triggers": hits, "patient_id": req.patient_id}

# ────────────────────────────────────────────────────────────────────────────────
# WEB PUSH (VAPID)
# ────────────────────────────────────────────────────────────────────────────────
@api.get("/push/vapid-public-key")
async def push_vapid_pubkey():
    return {"public_key": vapid_public_key(), "subject": os.environ.get("VAPID_SUBJECT", "")}

class PushSubscribeRequest(BaseModel):
    endpoint: str
    keys: Dict[str, str]

@api.post("/push/subscribe")
async def push_subscribe(req: PushSubscribeRequest, request: Request,
                          user: dict = Depends(get_current_user)):
    ua = request.headers.get("user-agent", "")
    endpoint = await push_store_sub(db, user["id"],
                                      {"endpoint": req.endpoint, "keys": req.keys}, ua)
    await log_audit(db, user["id"], "CREATE", "USER", user["id"], client_fingerprint(request),
                    {"field": "push_subscription", "endpoint_tail": endpoint[-24:]})
    return {"ok": True, "endpoint_tail": endpoint[-24:]}

class PushUnsubscribeRequest(BaseModel):
    endpoint: str

@api.post("/push/unsubscribe")
async def push_unsubscribe(req: PushUnsubscribeRequest, request: Request,
                            user: dict = Depends(get_current_user)):
    n = await push_remove_sub(db, req.endpoint)
    await log_audit(db, user["id"], "SOFT_DELETE", "USER", user["id"], client_fingerprint(request),
                    {"field": "push_subscription", "removed": n})
    return {"ok": True, "removed": n}

@api.get("/push/subscriptions")
async def list_my_subscriptions(user: dict = Depends(get_current_user)):
    rows = await db.push_subscriptions.find(
        {"user_id": user["id"]}, {"_id": 0, "keys": 0}
    ).sort("updated_at", -1).to_list(20)
    return rows

class PushTestRequest(BaseModel):
    title: Optional[str] = "NeuroAlert test push"
    body: Optional[str] = "If you see this, your PWA push is working."

@api.post("/push/test")
async def push_test(req: PushTestRequest, user: dict = Depends(get_current_user)):
    from pywebpush import webpush, WebPushException
    import json as _json
    from push_service import _vapid_private_raw_b64url, vapid_subject
    priv = _vapid_private_raw_b64url()
    if not priv:
        raise HTTPException(400, "vapid_not_configured")
    subs = await db.push_subscriptions.find({"user_id": user["id"]}, {"_id": 0}).to_list(20)
    if not subs:
        return {"pushed": 0, "error": "no_subscriptions_for_user"}
    results = []
    payload = _json.dumps({
        "title": req.title, "body": req.body, "url": "/escalation",
        "tag": "neuroalert-test",
        "ts": datetime.now(timezone.utc).isoformat(),
    })
    for s in subs:
        try:
            webpush(
                subscription_info={"endpoint": s["endpoint"], "keys": s.get("keys", {})},
                data=payload, vapid_private_key=priv,
                vapid_claims={"sub": vapid_subject()}, ttl=60,
            )
            results.append({"endpoint_tail": s["endpoint"][-24:], "ok": True})
        except WebPushException as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            if status in (404, 410) or getattr(e, "response", None) is None:
                await db.push_subscriptions.delete_one({"endpoint": s["endpoint"]})
                results.append({"endpoint_tail": s["endpoint"][-24:], "ok": False, "status": status, "pruned": True, "err": str(e)[:150]})
            else:
                results.append({"endpoint_tail": s["endpoint"][-24:], "ok": False, "status": status, "err": str(e)[:150]})
        except Exception as e:
            await db.push_subscriptions.delete_one({"endpoint": s["endpoint"]})
            results.append({"endpoint_tail": s["endpoint"][-24:], "ok": False, "pruned": True, "err": str(e)[:150]})
    return {"pushed": sum(1 for r in results if r.get("ok")), "results": results}

class AssignedWardsIn(BaseModel):
    assigned_wards: List[str] = []

@api.post("/users/me/assigned-wards")
async def set_my_assigned_wards(req: AssignedWardsIn, request: Request,
                                 user: dict = Depends(get_current_user)):
    clean = [w.strip() for w in req.assigned_wards if w and w.strip()]
    await db.users.update_one({"id": user["id"]}, {"$set": {"assigned_wards": clean}})
    await log_audit(db, user["id"], "EDIT", "USER", user["id"], client_fingerprint(request),
                    {"field": "assigned_wards", "count": len(clean)})
    return {"ok": True, "assigned_wards": clean}

@api.post("/users/{user_id}/assigned-wards")
async def admin_set_assigned_wards(user_id: str, req: AssignedWardsIn, request: Request,
                                    actor: dict = Depends(require_roles("admin"))):
    clean = [w.strip() for w in req.assigned_wards if w and w.strip()]
    result = await db.users.update_one({"id": user_id}, {"$set": {"assigned_wards": clean}})
    if result.matched_count == 0:
        raise HTTPException(404, "user not found")
    await log_audit(db, actor["id"], "EDIT", "USER", user_id, client_fingerprint(request),
                    {"field": "assigned_wards", "count": len(clean), "target_user": user_id})
    return {"ok": True, "user_id": user_id, "assigned_wards": clean}

# ────────────────────────────────────────────────────────────────────────────────
# AUDIT LOGS (admin)
# ────────────────────────────────────────────────────────────────────────────────
@api.get("/audit-logs")
async def list_audit(
    user: dict = Depends(require_roles("admin")),
    limit: int = Query(default=200, le=2000),
    user_id: Optional[str] = None,
    resource_type: Optional[str] = None,
    action_type: Optional[str] = None,
    resource_id: Optional[str] = None,
):
    q: Dict[str, Any] = {}
    if user_id:
        q["user_id"] = user_id
    if resource_type:
        q["resource_type"] = resource_type
    if action_type:
        q["action_type"] = action_type
    if resource_id:
        q["resource_id"] = resource_id
    rows = await db.audit_logs.find(q, {"_id": 0}).sort("timestamp", -1).to_list(limit)
    return rows

@api.get("/audit-logs/verify")
async def verify_chain(user: dict = Depends(require_roles("admin"))):
    from audit import compute_hash
    rows = await db.audit_logs.find({}, {"_id": 0}).sort("timestamp", 1).to_list(100000)
    prev = "GENESIS"
    broken = []
    for r in rows:
        entry = {k: v for k, v in r.items() if k != "cryptographic_hash"}
        expected = await compute_hash(prev, entry)
        if expected != r["cryptographic_hash"]:
            broken.append(r["id"])
        prev = r["cryptographic_hash"]
    return {"total": len(rows), "broken_count": len(broken), "broken_ids": broken[:20], "integrity_ok": not broken}

# ────────────────────────────────────────────────────────────────────────────────
# ABBREVIATION DICTIONARY
# ────────────────────────────────────────────────────────────────────────────────
@api.get("/abbreviations")
async def list_abbreviations(user: dict = Depends(get_current_user)):
    rows = await db.abbreviations.find({}, {"_id": 0}).sort("abbr", 1).to_list(1000)
    return rows

class AbbreviationAdd(BaseModel):
    abbr: str
    full_form: str
    approved: bool = True
    dangerous: bool = False

@api.post("/abbreviations")
async def add_abbreviation(a: AbbreviationAdd, request: Request,
                            user: dict = Depends(require_roles("admin", "consultant"))):
    update_data = {
        "abbr": a.abbr,
        "full_form": a.full_form,
        "approved": a.approved,
        "dangerous": a.dangerous,
        "added_by": user["id"],
    }
    if a.dangerous:
        update_data["category"] = "dangerous"

    await db.abbreviations.update_one(
        {"abbr": a.abbr},
        {"$set": update_data},
        upsert=True,
    )
    await log_audit(db, user["id"], "EDIT", "ABBREVIATION", a.abbr, client_fingerprint(request))
    return {"ok": True}

# ────────────────────────────────────────────────────────────────────────────────
# OFFLINE SYNC
# ────────────────────────────────────────────────────────────────────────────────
def decrypt_aes_gcm(b64_ciphertext: str, b64_iv: str) -> str:
    import base64
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    secret = os.environ["ENCRYPTION_SECRET"]
    key = bytes.fromhex(secret)[:32]
    if len(key) < 32:
        key = (secret.encode()[:32]).ljust(32, b"\0")
    aesgcm = AESGCM(key)
    iv = base64.b64decode(b64_iv)
    ct = base64.b64decode(b64_ciphertext)
    pt = aesgcm.decrypt(iv, ct, None)
    return pt.decode("utf-8")

@api.post("/sync/offline-cache")
async def offline_sync(req: OfflineSyncRequest, request: Request,
                        user: dict = Depends(get_current_user)):
    actions_to_apply: List[OfflineAction] = []
    if req.encrypted_payload and req.iv:
        try:
            decrypted = decrypt_aes_gcm(req.encrypted_payload, req.iv)
            data = json.loads(decrypted)
            actions_to_apply = [OfflineAction(**a) for a in data.get("actions", [])]
        except Exception as e:
            logger.error(f"Decrypt failed: {e}")
            raise HTTPException(status_code=400, detail=f"Decryption failed: {e}")
    elif req.actions:
        actions_to_apply = req.actions
    else:
        raise HTTPException(status_code=400, detail="No actions or encrypted payload provided")

    actions_to_apply.sort(key=lambda a: a.timestamp)
    results = []
    batch_id = str(uuid.uuid4())
    for a in actions_to_apply:
        try:
            if a.action == "CREATE_NOTE":
                payload = a.payload
                payload["id"] = str(uuid.uuid4())
                payload["case_id"] = payload.get("case_id")
                payload["author_id"] = user["id"]
                payload["author_name"] = user["name"]
                payload["author_role"] = user["role"]
                payload["created_at"] = a.timestamp
                payload["source"] = payload.get("source", "MANUAL")
                payload["e_signature_token"] = create_esignature_token(user["id"], payload["id"])
                payload["is_signed"] = False
                payload["is_deleted"] = False
                payload["synced_from_offline"] = True
                await db.clinical_notes.insert_one(payload)
                results.append({"local_id": a.local_id, "server_id": payload["id"], "ok": True})
            elif a.action == "ADD_VITALS":
                payload = a.payload
                payload["id"] = str(uuid.uuid4())
                payload["timestamp"] = a.timestamp
                payload["recorded_by"] = user["id"]
                payload["synced_from_offline"] = True
                await db.vitals.insert_one(payload)
                results.append({"local_id": a.local_id, "server_id": payload["id"], "ok": True})
            elif a.action == "CHAT_MESSAGE":
                payload = a.payload
                payload["id"] = str(uuid.uuid4())
                payload["sender_id"] = user["id"]
                payload["sender_name"] = user["name"]
                payload["timestamp"] = a.timestamp
                payload["synced_from_offline"] = True
                await db.chat_messages.insert_one(payload)
                results.append({"local_id": a.local_id, "server_id": payload["id"], "ok": True})
            else:
                results.append({"local_id": a.local_id, "ok": False, "error": f"unknown action: {a.action}"})
        except Exception as e:
            logger.error(f"Sync action failed: {e}")
            results.append({"local_id": a.local_id, "ok": False, "error": str(e)})

    await log_audit(db, user["id"], "SYNC", "OFFLINE_BATCH", batch_id, client_fingerprint(request),
                    {"device": req.device, "action_count": len(actions_to_apply), "success_count": sum(1 for r in results if r.get("ok"))})
    return {"batch_id": batch_id, "results": results}

# ────────────────────────────────────────────────────────────────────────────────
# CHAT
# ────────────────────────────────────────────────────────────────────────────────
@api.get("/chat/channels")
async def chat_channels(user: dict = Depends(get_current_user)):
    wards = await db.wards.find({}, {"_id": 0}).to_list(50)
    return [{
        "id": "neuro-dept",
        "name": "Neuro Department",
        "threads": [{"id": w["id"], "name": w["name"], "kind": w["kind"]} for w in wards],
    }]

@api.get("/chat/messages/{thread_id}")
async def chat_thread_messages(thread_id: str, limit: int = 100,
                                user: dict = Depends(get_current_user)):
    rows = await db.chat_messages.find(
        {"thread_id": thread_id}, {"_id": 0}
    ).sort("timestamp", -1).to_list(limit)
    return list(reversed(rows))

@api.post("/chat/messages")
async def send_chat(m: ChatMessage, request: Request, user: dict = Depends(get_current_user)):
    if m.patient_id:
        p = await db.patients.find_one({"id": m.patient_id}, {"_id": 0, "ward_id": 1, "name": 1, "bed": 1, "uhid": 1})
        if p:
            m.thread_id = p["ward_id"]
    msg = {
        "id": str(uuid.uuid4()),
        "channel_id": m.channel_id,
        "thread_id": m.thread_id,
        "text": m.text,
        "patient_id": m.patient_id,
        "voice_note_url": m.voice_note_url,
        "sender_id": user["id"],
        "sender_name": user["name"],
        "sender_role": user["role"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    await db.chat_messages.insert_one(msg)

    # Note: Phase 2 will properly refactor this, bypassing old Twilio logic for now.
    msg["whatsapp_sent"] = False
    msg["whatsapp_to"] = None
    msg["whatsapp_error"] = "Pending Phase 2 WhatsApp Migration"

    await log_audit(db, user["id"], "CREATE", "WHATSAPP_ALERT", msg["id"], client_fingerprint(request),
                    {"thread_id": m.thread_id, "patient_id": m.patient_id,
                     "whatsapp_sent": msg["whatsapp_sent"], "whatsapp_to": msg.get("whatsapp_to")})
    msg.pop("_id", None)
    return msg

# ────────────────────────────────────────────────────────────────────────────────
# INBOUND WEBHOOK (Meta Cloud API Structure - Replaces Twilio)
# ────────────────────────────────────────────────────────────────────────────────
@api.post("/api/whatsapp/inbound")
async def whatsapp_inbound(request: Request):
    """
    Generic webhook for receiving messages and button clicks from Meta Cloud API.
    """
    from fastapi.responses import JSONResponse
    trace_id = uuid.uuid4().hex[:10]
    now = datetime.now(timezone.utc).isoformat()
    
    try:
        if request.method == "GET":
            mode = request.query_params.get("hub.mode")
            token = request.query_params.get("hub.verify_token")
            challenge = request.query_params.get("hub.challenge")
            if mode == "subscribe" and token == os.environ.get("META_WEBHOOK_VERIFY_TOKEN") and challenge:
                return int(challenge)
            return JSONResponse({"status": "error", "message": "Verification failed"}, status_code=403)
            
        payload = await request.json()
        logger.info(f"[wa:{trace_id}] Incoming Meta payload: {json.dumps(payload)[:200]}")
        
        entries = payload.get("entry", [])
        if not entries:
            return {"status": "ignored"}
            
        for entry in entries:
            changes = entry.get("changes", [])
            for change in changes:
                value = change.get("value", {})
                messages = value.get("messages", [])
                
                for message in messages:
                    from_phone = message.get("from")
                    msg_id = message.get("id")
                    msg_type = message.get("type")
                    
                    body_raw = ""
                    if msg_type == "text":
                        body_raw = message.get("text", {}).get("body", "").strip()
                    elif msg_type == "button":
                        body_raw = message.get("button", {}).get("payload", "").strip()
                        
                    inbound_doc = {
                        "id": str(uuid.uuid4()), "trace_id": trace_id, "message_id": msg_id,
                        "from": from_phone, "body": body_raw, "timestamp": now,
                        "raw": payload
                    }
                    await db.whatsapp_inbound.insert_one(inbound_doc)
                    
                    matched_user = await db.users.find_one({"personal_whatsapp": from_phone}, {"_id": 0})
                    sender_label = matched_user["name"] if matched_user else from_phone
                    
                    m = re.match(r"^\s*ack(?:nowledge)?\s*([a-f0-9\-]{4,})?\s*$", body_raw, re.IGNORECASE)
                    if m:
                        alert_id_hint = m.group(1)
                        target_alert = None
                        if alert_id_hint:
                            target_alert = await db.alerts.find_one({"id": alert_id_hint, "resolved": False}, {"_id": 0})
                            if not target_alert:
                                target_alert = await db.alerts.find_one(
                                    {"id": {"$regex": f"^{re.escape(alert_id_hint)}"}, "resolved": False}, {"_id": 0})
                        else:
                            target_alert = await db.alerts.find_one(
                                {"resolved": False, "severity": "critical"}, {"_id": 0}, sort=[("created_at", -1)])
                                
                        if not target_alert:
                            await send_session_message(from_phone, "No matching open alert found.")
                            continue
                            
                        await db.alerts.update_one(
                            {"id": target_alert["id"]},
                            {"$set": {
                                "resolved": True, "resolved_at": now,
                                "resolved_by": matched_user["id"] if matched_user else None,
                                "resolved_by_name": sender_label,
                                "resolved_via": "whatsapp_inbound",
                            }}
                        )
                        
                        patient = await db.patients.find_one({"id": target_alert.get("patient_id")}, {"_id": 0, "name": 1, "bed": 1})
                        if target_alert.get("ward_id"):
                            p_name = patient.get("name", "—") if patient else "—"
                            p_bed = patient.get("bed", "—") if patient else "—"
                            alert_short = str(target_alert["id"])[:8]
                            ack_msg = f"✅ ACK by {sender_label} (WhatsApp) — alert {alert_short} on {p_name} (bed {p_bed})"
                            
                            await db.chat_messages.insert_one({
                                "id": str(uuid.uuid4()), "channel_id": "neuro-dept", "thread_id": target_alert["ward_id"],
                                "text": ack_msg, "sender_id": matched_user["id"] if matched_user else None,
                                "sender_name": sender_label, "sender_role": (matched_user or {}).get("role", "external"),
                                "timestamp": now, "is_alert": True, "severity": "info",
                            })
                            
                        await send_session_message(from_phone, f"✅ Acknowledged alert {str(target_alert['id'])[:8]}")
                        continue
                    
                    row = await db.ward_whatsapp.find_one({"recipients": from_phone}, {"_id": 0, "ward_id": 1})
                    ward_id = row["ward_id"] if row else None
                    
                    if ward_id:
                        chat_msg = {
                            "id": str(uuid.uuid4()), "channel_id": "neuro-dept", "thread_id": ward_id,
                            "text": body_raw, "sender_id": matched_user["id"] if matched_user else None,
                            "sender_name": sender_label, "sender_role": (matched_user or {}).get("role", "external"),
                            "timestamp": now, "inbound_whatsapp": True, "trace_id": trace_id,
                        }
                        await db.chat_messages.insert_one(chat_msg)
                        
                        try:
                            await _ward_ai_parse_and_attach(ward_id=ward_id, message=body_raw, user=matched_user, fingerprint=f"whatsapp | {from_phone}", source="WHATSAPP_GEMINI")
                        except Exception as e:
                            logger.warning(f"[wa:{trace_id}] AI parse failed: {e}")
                            
                        await send_session_message(from_phone, "Message received in NeuroAlert Ward Chat.")
                    else:
                        await send_session_message(from_phone, "Your number is not mapped to any ward.")
                        
        return {"status": "success"}
    except Exception as e:
        logger.exception(f"Webhook error: {e}")
        return {"status": "error"}

@api.get("/twilio/inbound/recent")
async def recent_inbound(limit: int = 50, user: dict = Depends(require_roles("admin", "consultant"))):
    rows = await db.whatsapp_inbound.find({}, {"_id": 0}).sort("timestamp", -1).to_list(limit)
    return rows

# ────────────────────────────────────────────────────────────────────────────────
# WARD AI CHAT
# ────────────────────────────────────────────────────────────────────────────────
BED_REGEX = re.compile(
    r"\b(?:bed|b|on\s*bed|in\s*bed)\s*[-#:]?\s*([A-Z]{0,4}-?\d{1,4}[A-Za-z]?)\b",
    re.IGNORECASE,
)

async def _find_patient_in_ward_by_bed(ward_id: str, bed_hint: Optional[str]) -> Optional[dict]:
    digits = re.sub(r"\D", "", bed_hint or "")
    query_plan = [
        {"ward_id": ward_id, "bed": bed_hint, "is_deleted": {"$ne": True}},
        {"ward_id": ward_id, "bed": {"$regex": f"^{re.escape(bed_hint or '')}$", "$options": "i"},
         "is_deleted": {"$ne": True}},
    ]
    if digits:
        query_plan.append({"ward_id": ward_id,
                           "bed": {"$regex": f"{re.escape(digits)}$"},
                           "is_deleted": {"$ne": True}})
    for q in query_plan:
        p = await db.patients.find_one(q, {"_id": 0})
        if p:
            return p
    return None

async def _ward_ai_parse_and_attach(
    *, ward_id: str, message: str, user: Optional[dict],
    fingerprint: str, source: str = "WARD_CHAT_GEMINI",
):
    trace_id = uuid.uuid4().hex[:10]
    now = datetime.now(timezone.utc).isoformat()
    result = {
        "trace_id": trace_id, "ward_id": ward_id, "message": message,
        "patient_matched": False, "patient_id": None, "bed": None,
        "note_id": None, "chat_msg_id": None, "structured_data": None,
        "source": source, "errors": [],
    }

    try:
        chat_doc = {
            "id": str(uuid.uuid4()), "channel_id": "neuro-dept", "thread_id": ward_id,
            "text": message, "sender_id": (user or {}).get("id"),
            "sender_name": (user or {}).get("name") or "ward-bot",
            "sender_role": (user or {}).get("role", "system"),
            "timestamp": now, "trace_id": trace_id, "source": source,
        }
        await db.chat_messages.insert_one(chat_doc)
        result["chat_msg_id"] = chat_doc["id"]
    except Exception as e:
        result["errors"].append(f"chat_persist_failed: {e!s}"[:200])

    patient: Optional[dict] = None
    bed_hint: Optional[str] = None
    try:
        m = BED_REGEX.search(message)
        if m:
            bed_hint = m.group(1).upper()
            result["bed"] = bed_hint
            patient = await _find_patient_in_ward_by_bed(ward_id, bed_hint)
            if patient:
                result["patient_matched"] = True
                result["patient_id"] = patient["id"]
    except Exception as e:
        result["errors"].append(f"bed_match_failed: {e!s}"[:200])

    structured: Dict[str, str] = {}
    try:
        system = "Parse voice-note to strictly JSON: reason_for_admission, diagnosis, care_plan, assessments, consultations."
        raw = await call_fast_llm(system_prompt=system, user_prompt=message, require_json=True)
        structured = json.loads(raw)
        result["structured_data"] = structured
    except Exception as e:
        result["errors"].append(f"llm_parse_failed: {e!s}"[:200])

    if patient:
        try:
            abbr_scan = await detect_abbreviations(message + " " + " ".join(structured.values()))
            note_id = str(uuid.uuid4())
            author_id = (user or {}).get("id")
            e_sig = create_esignature_token(author_id, note_id) if author_id else ""
            
            stripper = PHIStripper(patient)
            safe_msg = stripper.strip(message)
            safe_struct = {k: stripper.strip(v) for k,v in structured.items()} if structured else {}
            
            note = {
                "id": note_id, "case_id": patient["id"], "author_id": author_id,
                "author_name": (user or {}).get("name", "ward-bot"),
                "author_role": (user or {}).get("role", "system"),
                "created_at": now, "e_signature_token": e_sig, "source": source,
                "raw_text": message,
                "structured_data": safe_struct or {
                    "reason_for_admission": "", "diagnosis": "",
                    "care_plan": "", "assessments": safe_msg, "consultations": "",
                },
                "contains_flagged_abbreviations": bool(abbr_scan["flagged"] or abbr_scan["dangerous"]),
                "flagged_abbreviations": abbr_scan["flagged"],
                "dangerous_abbreviations": abbr_scan["dangerous"],
                "is_signed": False, "is_deleted": False, "ward_id": ward_id,
                "bed_hint": bed_hint, "trace_id": trace_id,
            }
            await db.clinical_notes.insert_one(note)
            result["note_id"] = note_id
            await log_audit(db, author_id, "CREATE", "VOICE_NOTE", note_id, fingerprint,
                            {"via": "ward_ai_chat", "ward_id": ward_id, "bed": bed_hint,
                             "patient_id": patient["id"], "uhid": patient.get("uhid"),
                             "trace_id": trace_id, "flagged_count": len(abbr_scan["flagged"])})
        except Exception as e:
            result["errors"].append(f"note_persist_failed: {e!s}"[:200])

    try:
        await log_audit(
            db, (user or {}).get("id"), "CREATE", "CHAT",
            result["chat_msg_id"] or trace_id, fingerprint,
            {"via": source, "ward_id": ward_id, "bed": bed_hint,
             "patient_matched": result["patient_matched"],
             "note_id": result["note_id"], "trace_id": trace_id},
        )
    except Exception as e:
        result["errors"].append(f"audit_failed: {e!s}"[:200])

    return result

class WardAiChatRequest(BaseModel):
    ward_id: str
    message: str

@api.post("/ward/ai-chat")
async def ward_ai_chat(req: WardAiChatRequest, request: Request,
                       user: dict = Depends(require_roles(
                           "admin", "consultant", "senior_resident", "doctor", "nurse", "intern"))):
    if not req.message.strip():
        raise HTTPException(400, "empty_message")
    ward = await db.wards.find_one({"id": req.ward_id}, {"_id": 0})
    if not ward:
        raise HTTPException(404, f"ward_not_found: {req.ward_id}")

    out = await _ward_ai_parse_and_attach(
        ward_id=req.ward_id, message=req.message, user=user,
        fingerprint=client_fingerprint(request), source="WARD_CHAT_GEMINI",
    )
    return out

# ────────────────────────────────────────────────────────────────────────────────
# LOCAL RAG
# ────────────────────────────────────────────────────────────────────────────────
async def _package_patient_context(patient_id: str) -> str:
    p = await db.patients.find_one({"id": patient_id}, {"_id": 0})
    if not p:
        raise HTTPException(status_code=404, detail="Patient not found")
    vitals = await db.vitals.find(
        {"patient_id": patient_id}, {"_id": 0}
    ).sort("timestamp", -1).to_list(3)
    notes = await db.clinical_notes.find(
        {"case_id": patient_id, "is_deleted": False}, {"_id": 0}
    ).sort("created_at", -1).to_list(3)
    alerts = await db.alerts.find(
        {"patient_id": patient_id, "resolved": False}, {"_id": 0}
    ).sort("created_at", -1).to_list(3)

    lines: List[str] = []
    lines.append(f"PATIENT: {p['name']}, {p['age']}{p['gender']}, UHID {p['uhid']}")
    lines.append(f"WARD/BED: {p['ward_id']} / {p.get('bed', '—')}")
    lines.append(f"ADMISSION: {p.get('admission_date', '')[:10]}")
    lines.append(f"DIAGNOSIS: {p.get('diagnosis_summary', '—')}")
    if vitals:
        v = vitals[0]
        lines.append(
            f"LATEST VITALS: HR {v.get('hr')} · BP {v.get('bp_sys')}/{v.get('bp_dia')}"
            f" · SpO2 {v.get('spo2')} · Temp {v.get('temp')} · GCS {v.get('gcs')}"
            f" · RR {v.get('rr')}"
        )
    for a in alerts:
        lines.append(f"ACTIVE ALERT ({a.get('severity')}): {a.get('message')}")
    for n in notes:
        s = n.get("structured_data", {})
        compact = "; ".join(f"{k}: {v}" for k, v in s.items() if v)
        if compact:
            lines.append(f"NOTE [{n['created_at'][:16]} by {n.get('author_name')}]: {compact}")
    return "\n".join(lines)

@api.post("/case/{case_id}/generate-plan")
async def generate_management_plan(case_id: str, request: Request,
                                    user: dict = Depends(get_current_user)):
    patient_data = await _package_patient_context(case_id)

    rag_url = os.environ.get("RAG_LOCAL_URL", "").rstrip("/")
    if not rag_url:
        raise HTTPException(
            status_code=503,
            detail="RAG_LOCAL_URL is not configured on the backend."
        )

    headers = {"Content-Type": "application/json"}
    tok = os.environ.get("RAG_LOCAL_TOKEN")
    if tok:
        headers["Authorization"] = f"Bearer {tok}"

    try:
        import requests as _rq
        r = _rq.post(
            f"{rag_url}/api/clinical-evidence",
            json={"patient_data": patient_data},
            headers=headers,
            timeout=60,
        )
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=(f"Local RAG microservice unreachable at {rag_url}. ({str(e)[:80]})")
        )

    if not r.ok:
        raise HTTPException(
            status_code=502,
            detail=f"RAG service returned {r.status_code}: {r.text[:160]}"
        )

    body = r.json()
    evidence = (body.get("evidence") or "").strip()
    source = (body.get("source") or "local corpus").strip()
    if not evidence:
        raise HTTPException(status_code=502,
                             detail="RAG service returned empty evidence field.")

    note_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    note = {
        "id": note_id, "case_id": case_id,
        "author_id": user["id"], "author_name": user["name"],
        "author_role": user["role"], "created_at": now,
        "e_signature_token": create_esignature_token(user["id"], note_id),
        "source": "RAG_PLAN",
        "raw_text": evidence,
        "structured_data": {
            "reason_for_admission": "", "diagnosis": "",
            "care_plan": evidence, "assessments": "",
            "consultations": f"Evidence source: {source}",
        },
        "contains_flagged_abbreviations": False,
        "flagged_abbreviations": [], "dangerous_abbreviations": [],
        "rag_source": source,
        "is_signed": False, "is_deleted": False,
    }
    await db.clinical_notes.insert_one(note)
    await log_audit(db, user["id"], "CREATE", "MANAGEMENT_PLAN", note_id,
                    client_fingerprint(request),
                    {"patient_id": case_id, "source": source, "provider": "local_rag"})

    return {
        "ok": True, "note_id": note_id, "evidence": evidence,
        "source": source, "patient_context": patient_data,
        "generated_at": now, "generated_by": user["name"],
    }

# ────────────────────────────────────────────────────────────────────────────────
# LIVE CASE UPDATE
# ────────────────────────────────────────────────────────────────────────────────
class LiveUpdateRequest(BaseModel):
    text: str
    image_base64: Optional[str] = None  
    image_mime: Optional[str] = None

LIVE_UPDATE_SYSTEM = """You are a clinical live-editor for an NABH-compliant Indian hospital case sheet.
Parse the clinician's short free-text input and return STRICT JSON with an "actions" array.
Each action is ONE of the following types:
1. {"type":"update_vitals","fields":{<any of: hr, bp_sys, bp_dia, spo2, temp, rr, gcs>}, "summary":"..."}
2. {"type":"add_intervention","intervention":"<free text of medication/procedure>","summary":"..."}
3. {"type":"update_case_field","field":"<one of: reason_for_admission|diagnosis|care_plan|assessments|consultations>","append":"<text>","summary":"..."}
4. {"type":"trigger_alert","severity":"<info|warn|critical>","message":"<reason>","summary":"..."}
5. {"type":"note_only","text":"<text>","summary":"..."}
Respond with ONLY JSON, no markdown, no commentary."""

async def gemini_live_parse(text: str, current_patient: dict, image_b64: Optional[str] = None,
                             image_mime: Optional[str] = None):
    try:
        stripper = PHIStripper(current_patient)
        
        ctx = (
            f"Patient: {current_patient.get('name')} ({current_patient.get('age')}{current_patient.get('gender')}), "
            f"bed {current_patient.get('bed')}, ward {current_patient.get('ward_id')}. "
            f"Diagnosis: {current_patient.get('diagnosis_summary')}."
        )
        
        safe_ctx = stripper.strip(ctx)
        safe_text = stripper.strip(text)
        msg_text = f"Patient context:\n{safe_ctx}\n\nClinician input:\n{safe_text}"
        
        raw = await call_fast_llm(system_prompt=LIVE_UPDATE_SYSTEM, user_prompt=msg_text, require_json=True)
        raw = stripper.rehydrate(raw)
        
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return {"actions": parsed, "parsed_summary": f"Parsed {len(parsed)} action(s)"}
        return parsed
    except Exception as e:
        logger.error(f"Live parse failed: {e}")
        return {"actions": [{"type": "note_only", "text": text, "summary": "Parse fallback"}],
                "parsed_summary": f"[Fallback] {text[:120]}"}

async def apply_live_action(action: dict, patient: dict, user: dict, request: Request,
                             image_b64: Optional[str] = None):
    t = action.get("type")
    now = datetime.now(timezone.utc).isoformat()

    if t == "update_vitals":
        fields = action.get("fields", {})
        vid = str(uuid.uuid4())
        row = {"id": vid, "patient_id": patient["id"], "timestamp": now,
               "recorded_by": user["id"], "notes": action.get("summary"), **{k: fields.get(k) for k in
               ["hr", "bp_sys", "bp_dia", "spo2", "temp", "rr", "gcs"]}}
        await db.vitals.insert_one(row)
        return {"applied": "vitals", "id": vid, "fields": fields, "summary": action.get("summary")}

    if t == "add_intervention":
        nid = str(uuid.uuid4())
        note = {
            "id": nid, "case_id": patient["id"], "author_id": user["id"],
            "author_name": user["name"], "author_role": user["role"], "created_at": now,
            "e_signature_token": create_esignature_token(user["id"], nid),
            "source": "LIVE_UPDATE",
            "raw_text": action.get("intervention", ""),
            "structured_data": {"reason_for_admission": "", "diagnosis": "", "care_plan": "",
                                 "assessments": f"[Intervention] {action.get('intervention')}",
                                 "consultations": ""},
            "contains_flagged_abbreviations": False,
            "flagged_abbreviations": [], "dangerous_abbreviations": [],
            "is_signed": True, "signed_at": now, "signed_by": user["id"],
            "is_deleted": False,
            "attachments": [{"mime": "image/jpeg", "data": image_b64}] if image_b64 else [],
        }
        await db.clinical_notes.insert_one(note)
        return {"applied": "intervention", "id": nid, "intervention": action.get("intervention"),
                "summary": action.get("summary")}

    if t == "update_case_field":
        field = action.get("field")
        append = action.get("append", "")
        valid = {"reason_for_admission", "diagnosis", "care_plan", "assessments", "consultations"}
        if field not in valid:
            return {"applied": None, "error": f"invalid field {field}"}
        nid = str(uuid.uuid4())
        structured = {k: "" for k in valid}
        structured[field] = append
        note = {
            "id": nid, "case_id": patient["id"], "author_id": user["id"],
            "author_name": user["name"], "author_role": user["role"], "created_at": now,
            "e_signature_token": create_esignature_token(user["id"], nid),
            "source": "LIVE_UPDATE", "raw_text": append,
            "structured_data": structured,
            "contains_flagged_abbreviations": False,
            "flagged_abbreviations": [], "dangerous_abbreviations": [],
            "is_signed": True, "signed_at": now, "signed_by": user["id"],
            "is_deleted": False,
            "attachments": [{"mime": "image/jpeg", "data": image_b64}] if image_b64 else [],
        }
        await db.clinical_notes.insert_one(note)
        return {"applied": "case_field", "id": nid, "field": field, "append": append,
                "summary": action.get("summary")}

    if t == "trigger_alert":
        aid = str(uuid.uuid4())
        alert_doc = {
            "id": aid, "patient_id": patient["id"],
            "severity": action.get("severity", "warn"),
            "message": action.get("message", ""), "created_at": now,
            "raised_by": user["id"], "resolved": False,
        }
        await db.alerts.insert_one(alert_doc)
        return {"applied": "alert", "id": aid, "severity": alert_doc["severity"],
                "message": alert_doc["message"], "summary": action.get("summary")}

    nid = str(uuid.uuid4())
    note = {
        "id": nid, "case_id": patient["id"], "author_id": user["id"],
        "author_name": user["name"], "author_role": user["role"], "created_at": now,
        "e_signature_token": create_esignature_token(user["id"], nid),
        "source": "LIVE_UPDATE", "raw_text": action.get("text", ""),
        "structured_data": {"reason_for_admission": "", "diagnosis": "", "care_plan": "",
                             "assessments": action.get("text", ""), "consultations": ""},
        "contains_flagged_abbreviations": False,
        "flagged_abbreviations": [], "dangerous_abbreviations": [],
        "is_signed": False, "is_deleted": False,
        "attachments": [{"mime": "image/jpeg", "data": image_b64}] if image_b64 else [],
    }
    await db.clinical_notes.insert_one(note)
    return {"applied": "note", "id": nid, "text": action.get("text"), "summary": action.get("summary")}

@api.post("/case/{patient_id}/live-update")
async def live_update(patient_id: str, req: LiveUpdateRequest, request: Request,
                       user: dict = Depends(require_roles(
                           "admin", "consultant", "senior_resident", "doctor", "nurse", "intern"))):
    patient = await db.patients.find_one({"id": patient_id}, {"_id": 0})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    parsed = await gemini_live_parse(req.text, patient, req.image_base64, req.image_mime)
    actions = parsed.get("actions", [])

    restricted_fields = {"diagnosis", "care_plan"}
    applied_results = []
    for a in actions:
        if user["role"] in ("nurse", "intern", "allied_health"):
            if a.get("type") == "update_case_field" and a.get("field") in restricted_fields:
                applied_results.append({"applied": None, "blocked_by_role": user["role"],
                                         "field": a.get("field")})
                continue
        res = await apply_live_action(a, patient, user, request, req.image_base64)
        applied_results.append(res)

    return {
        "ok": True,
        "parsed_summary": parsed.get("parsed_summary"),
        "applied": applied_results,
        "raw_actions": actions,
    }

# ────────────────────────────────────────────────────────────────────────────────
# Vitals trend
# ────────────────────────────────────────────────────────────────────────────────
METRIC_UNITS = {
    "hr": "bpm", "bp_sys": "mmHg", "bp_dia": "mmHg", "spo2": "%",
    "temp": "°C", "rr": "/min", "gcs": "/15",
}
METRIC_LABELS = {
    "hr": "Heart Rate", "bp_sys": "Systolic BP", "bp_dia": "Diastolic BP",
    "spo2": "Oxygen Saturation", "temp": "Temperature",
    "rr": "Respiratory Rate", "gcs": "GCS",
}
METRIC_NORMAL = {
    "hr": (60, 100), "bp_sys": (100, 140), "bp_dia": (60, 90), "spo2": (94, 100),
    "temp": (36.0, 37.5), "rr": (12, 20), "gcs": (13, 15),
}

@api.get("/vitals/{patient_id}/insight/{metric}")
async def vitals_insight(patient_id: str, metric: str, hours: int = 48,
                          user: dict = Depends(get_current_user)):
    if metric not in METRIC_UNITS:
        raise HTTPException(status_code=400, detail=f"Unknown metric {metric}")
    patient = await db.patients.find_one({"id": patient_id}, {"_id": 0})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    vitals = await db.vitals.find(
        {"patient_id": patient_id, "timestamp": {"$gte": since}},
        {"_id": 0}
    ).sort("timestamp", 1).to_list(500)
    series = [{"t": v["timestamp"], "v": v.get(metric)}
              for v in vitals if v.get(metric) is not None]

    low, high = METRIC_NORMAL[metric]
    latest = series[-1]["v"] if series else None
    trend = "stable"
    if len(series) >= 3:
        recent = [s["v"] for s in series[-3:]]
        if recent[-1] > recent[0] * 1.08:
            trend = "rising"
        elif recent[-1] < recent[0] * 0.92:
            trend = "falling"

    insight = ""
    try:
        system = (
            f"You are a neurocritical care decision-support assistant for an Indian hospital. "
            f"Produce 1 crisp sentence (max 25 words) with an actionable recommendation for the ward team. "
        )
        ctx = f"{METRIC_LABELS[metric]} last {hours}h. Latest: {latest}. Trend: {trend}."
        
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": ctx}
        ]
        insight = (await call_strict_llm(messages)).strip()
    except Exception as e:
        insight = f"{METRIC_LABELS[metric]} is {latest} {METRIC_UNITS[metric]}; trend {trend}."

    return {
        "metric": metric, "label": METRIC_LABELS[metric], "unit": METRIC_UNITS[metric],
        "normal_range": {"low": low, "high": high}, "latest": latest, "trend": trend,
        "series": series, "insight": insight,
    }

# ────────────────────────────────────────────────────────────────────────────────
# Patient timeline
# ────────────────────────────────────────────────────────────────────────────────
@api.get("/patients/{patient_id}/timeline")
async def patient_timeline(patient_id: str, hours: int = 168,
                            user: dict = Depends(get_current_user)):
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    patient = await db.patients.find_one({"id": patient_id}, {"_id": 0})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    notes = await db.clinical_notes.find(
        {"case_id": patient_id, "is_deleted": False, "created_at": {"$gte": since}},
        {"_id": 0}
    ).sort("created_at", 1).to_list(500)
    vitals = await db.vitals.find(
        {"patient_id": patient_id, "timestamp": {"$gte": since}},
        {"_id": 0}
    ).sort("timestamp", 1).to_list(500)
    alerts = await db.alerts.find(
        {"patient_id": patient_id, "created_at": {"$gte": since}},
        {"_id": 0}
    ).sort("created_at", 1).to_list(200)

    events = []
    if patient.get("admission_date") and patient["admission_date"] >= since:
        events.append({
            "kind": "admission", "at": patient["admission_date"],
            "significant": True,
            "data": {"bed": patient.get("bed"), "summary": patient.get("diagnosis_summary")},
        })
    for n in notes:
        sig = (n.get("source") == "LIVE_UPDATE" and "intervention" in (n.get("raw_text", "")).lower()) or bool(n.get("dangerous_abbreviations"))
        events.append({"kind": "note", "at": n["created_at"], "significant": sig, "data": n})
    for v in vitals:
        sig = (v.get("gcs") is not None and v["gcs"] < 13) or (v.get("spo2") is not None and v["spo2"] < 92)
        events.append({"kind": "vitals", "at": v["timestamp"], "significant": sig, "data": v})
    for a in alerts:
        events.append({"kind": "alert", "at": a["created_at"], "significant": True, "data": a})

    events.sort(key=lambda e: e["at"])
    return {"patient_id": patient_id, "window_hours": hours, "events": events}

# ────────────────────────────────────────────────────────────────────────────────
# PUBLIC AUDIT LOG
# ────────────────────────────────────────────────────────────────────────────────
class AuditLogRequest(BaseModel):
    action_type: str
    resource_type: str
    resource_id: str
    metadata: Optional[Dict[str, Any]] = None

@api.post("/audit/log")
async def audit_log_public(req: AuditLogRequest, request: Request,
                            user: dict = Depends(get_current_user)):
    log_id = await log_audit(
        db, user["id"], req.action_type.upper(), req.resource_type.upper(),
        req.resource_id, client_fingerprint(request), req.metadata or {}
    )
    return {"ok": True, "audit_id": log_id}

# ────────────────────────────────────────────────────────────────────────────────
# RAG CLINICAL EVIDENCE
# ────────────────────────────────────────────────────────────────────────────────
class EvidenceRequest(BaseModel):
    patient_id: Optional[str] = None
    soap: Optional[Dict[str, str]] = None       
    diagnosis: Optional[str] = None
    question: Optional[str] = None

EVIDENCE_SYSTEM = """You are a neurosurgery/neurology evidence assistant.
Return STRICT JSON. No markdown backticks."""

@api.post("/clinical-evidence")
async def clinical_evidence(req: EvidenceRequest, request: Request,
                             user: dict = Depends(get_current_user)):
    rag_url = os.environ.get("RAG_SERVICE_URL", "").rstrip("/")
    if rag_url:
        try:
            import requests as _rq
            headers = {"Content-Type": "application/json"}
            tok = os.environ.get("RAG_SERVICE_TOKEN")
            if tok:
                headers["Authorization"] = f"Bearer {tok}"
            payload: Dict[str, Any] = {
                "patient_id": req.patient_id, "diagnosis": req.diagnosis,
                "soap": req.soap, "question": req.question, "top_k": 3,
            }
            r = _rq.post(f"{rag_url}/api/clinical-evidence", json=payload,
                         headers=headers, timeout=90)
            if r.ok:
                raw = r.json()
                insight = {
                    "title": "Grounded evidence (local RAG)",
                    "summary": raw.get("answer", ""),
                    "source": {
                        "reference": raw["sources"][0]["reference"] if raw.get("sources") else "local corpus",
                        "chapter_or_section": f"page {raw['sources'][0]['page']}" if raw.get("sources") else "—",
                        "edition_or_year": "",
                    },
                    "confidence": "high" if raw.get("grounded") else "low",
                }
                out = {
                    "insights": [insight],
                    "watch_outs": [] if raw.get("grounded") else ["Response not grounded in retrieved evidence — verify manually."],
                    "provider": "local_rag",
                    "model": raw.get("model"),
                }
                return out
        except Exception as e:
            logger.warning(f"RAG proxy failed, falling back to LLM: {e}")

    ctx_bits = []
    if req.patient_id:
        p = await db.patients.find_one({"id": req.patient_id}, {"_id": 0})
        if p:
            ctx_bits.append(f"Patient: {p['name']}, {p['age']}{p['gender']}, ward {p['ward_id']}")
    if req.diagnosis:
        ctx_bits.append(f"Working diagnosis: {req.diagnosis}")

    if not ctx_bits:
        raise HTTPException(status_code=400, detail="Provide at least one piece of context")

    try:
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": EVIDENCE_SYSTEM},
            {"role": "user", "content": "\n".join(ctx_bits)}
        ]
        raw = (await call_strict_llm(messages)).strip()
        raw = raw.replace("```json", "").replace("```", "").strip()
        data = json.loads(raw)
    except Exception as e:
        data = {"insights": [], "watch_outs": [f"Evidence service unavailable: {str(e)[:80]}"]}
    return data

# ────────────────────────────────────────────────────────────────────────────────
# DRUG CHART
# ────────────────────────────────────────────────────────────────────────────────
class DrugOrder(BaseModel):
    patient_id: str
    drug: str
    dose: str                     
    route: str                    
    frequency: str                
    duration_days: Optional[int] = None
    start_time: Optional[str] = None    
    stop_time: Optional[str] = None
    indication: Optional[str] = None
    notes: Optional[str] = None
    # NEW FIELDS FOR CLMA & SAFETY
    intent: str = "WARD"  # 'WARD' for MAR grid, 'DISCHARGE' for take-home rx
    is_high_alert: bool = False
    lasa_tag: Optional[str] = None

@api.post("/drug-orders")
async def create_drug_order(order: DrugOrder, request: Request,
                             user: dict = Depends(require_roles(
                                 "admin", "consultant", "senior_resident", "doctor"))):
    oid = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    # Auto-calculate hard stop time for antibiotic/duration constraints
    calculated_stop = order.stop_time
    if order.duration_days and not calculated_stop:
        start_dt = datetime.fromisoformat(order.start_time.replace("Z", "+00:00")) if order.start_time else datetime.now(timezone.utc)
        calculated_stop = (start_dt + timedelta(days=order.duration_days)).isoformat()

    doc = {
        "id": oid,
        "patient_id": order.patient_id,
        "drug": order.drug, "dose": order.dose, "route": order.route,
        "frequency": order.frequency, "duration_days": order.duration_days,
        "start_time": order.start_time or now,
        "stop_time": calculated_stop,
        "indication": order.indication, "notes": order.notes,
        "intent": order.intent,
        "is_high_alert": order.is_high_alert,
        "lasa_tag": order.lasa_tag,
        "ordered_by": user["id"], "ordered_by_name": user["name"],
        "ordered_by_role": user["role"],
        "e_signature_token": create_esignature_token(user["id"], oid),
        "created_at": now,
        "status": "active",       
        "administrations": [],    
        "is_deleted": False,
    }
    await db.drug_orders.insert_one(doc)
    doc.pop("_id", None)
    return doc

@api.get("/drug-orders/{patient_id}")
async def list_drug_orders(patient_id: str, user: dict = Depends(get_current_user)):
    rows = await db.drug_orders.find(
        {"patient_id": patient_id, "is_deleted": False}, {"_id": 0}
    ).sort("created_at", -1).to_list(200)
    return rows

@api.get("/drug-orders/{patient_id}/indent/pdf")
async def generate_patient_indent_pdf(patient_id: str, request: Request, user: dict = Depends(require_roles("admin", "consultant", "senior_resident", "doctor", "nurse", "pharmacist"))):
    """Generates a downloadable Pharmacy Requisition PDF for a specific patient."""
    from fastapi.responses import Response
    import io
    try:
        from reportlab.pdfgen import canvas
        from reportlab.lib.pagesizes import letter
    except ImportError:
        raise HTTPException(500, "reportlab not installed. Run: pip install reportlab")

    patient = await db.patients.find_one({"id": patient_id}, {"_id": 0})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
        
    orders = await db.drug_orders.find(
        {"patient_id": patient_id, "status": "active", "is_deleted": False, "intent": "WARD"}, 
        {"_id": 0}
    ).to_list(200)
    
    # Audit log the print event
    await log_audit(db, user["id"], "EXPORT", "PHARMACY_INDENT", patient_id, client_fingerprint(request), {"order_count": len(orders)})
    
    # Generate the PDF in memory
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    
    # Header
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 750, "Pharmacy Requisition / Indent")
    
    # Patient Context
    c.setFont("Helvetica", 12)
    c.drawString(50, 720, f"Patient: {patient.get('name', 'Unknown')} (UHID: {patient.get('uhid', 'N/A')})")
    c.drawString(50, 700, f"Ward: {patient.get('ward_id', 'N/A')}  |  Bed: {patient.get('bed', 'N/A')}")
    c.drawString(50, 680, f"Generated By: {user.get('name', 'Unknown')}  |  Date: {datetime.now(timezone.utc).isoformat()[:10]}")
    
    c.line(50, 670, 550, 670)
    
    # Orders List
    y = 640
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Active Ward Medications Requested:")
    y -= 25
    
    c.setFont("Helvetica", 11)
    if not orders:
        c.drawString(60, y, "No active ward medications ordered.")
    else:
        for o in orders:
            if y < 50:  # Create a new page if we reach the bottom
                c.showPage()
                y = 750
            
            safety_flag = ""
            if o.get("is_high_alert"): safety_flag += "[HIGH ALERT] "
            if o.get("lasa_tag"): safety_flag += "[LASA] "
                
            c.drawString(60, y, f"• {safety_flag}{o.get('drug')}  -  {o.get('dose')}  ({o.get('route')} / {o.get('frequency')})")
            y -= 20
        
    c.save()
    pdf_bytes = buffer.getvalue()
    buffer.close()
    
    return Response(
        content=pdf_bytes, 
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Pharmacy_Indent_{patient_id}.pdf"'}
    )

class AdministrationRequest(BaseModel):
    status: str = "given"   
    notes: Optional[str] = None

@api.post("/drug-orders/{order_id}/administer")
async def administer_drug(order_id: str, req: AdministrationRequest, request: Request,
                           user: dict = Depends(require_roles(
                               "admin", "consultant", "senior_resident", "doctor", "nurse"))):
    order = await db.drug_orders.find_one({"id": order_id})
    if not order:
        raise HTTPException(status_code=404, detail="Drug order not found")
    admin_id = str(uuid.uuid4())
    entry = {
        "id": admin_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "nurse_id": user["id"], "nurse_name": user["name"], "nurse_role": user["role"],
        "e_signature_token": create_esignature_token(user["id"], admin_id),
        "status": req.status, "notes": req.notes,
    }
    await db.drug_orders.update_one(
        {"id": order_id},
        {"$push": {"administrations": entry}}
    )
    return entry

class OrderStatusRequest(BaseModel):
    status: str   

@api.patch("/drug-orders/{order_id}/status")
async def update_order_status(order_id: str, req: OrderStatusRequest, request: Request,
                               user: dict = Depends(require_roles(
                                   "admin", "consultant", "senior_resident", "doctor"))):
    r = await db.drug_orders.update_one(
        {"id": order_id}, {"$set": {"status": req.status,
                                     "status_changed_at": datetime.now(timezone.utc).isoformat(),
                                     "status_changed_by": user["id"]}}
    )
    if r.matched_count == 0:
        raise HTTPException(status_code=404, detail="Order not found")
    return {"ok": True, "status": req.status}

class OrderChartInclusionRequest(BaseModel):
    included_in_chart: bool

@api.patch("/drug-orders/{order_id}/chart-inclusion")
async def update_order_chart_inclusion(
    order_id: str, req: OrderChartInclusionRequest, request: Request,
    user: dict = Depends(require_roles(
        "admin", "consultant", "senior_resident", "doctor")),
):
    r = await db.drug_orders.update_one(
        {"id": order_id},
        {"$set": {"included_in_chart": req.included_in_chart,
                   "chart_inclusion_updated_at": datetime.now(timezone.utc).isoformat(),
                   "chart_inclusion_updated_by": user["id"]}},
    )
    if r.matched_count == 0:
        raise HTTPException(status_code=404, detail="Order not found")
    return {"ok": True, "included_in_chart": req.included_in_chart}

# ────────────────────────────────────────────────────────────────────────────────
# PATIENT CHATBOT
# ────────────────────────────────────────────────────────────────────────────────
class PatientBotRequest(BaseModel):
    patient_id: str
    message: str

async def build_patient_context(patient_id: str) -> str:
    p = await db.patients.find_one({"id": patient_id}, {"_id": 0, "password_hash": 0})
    if not p:
        return "Patient not found."
    ctx = [f"PATIENT: {p['name']} ({p['age']}{p['gender']})"]
    return "\n".join(ctx)

@api.post("/chat/patient-bot")
async def patient_bot(req: PatientBotRequest, request: Request, user: dict = Depends(get_current_user)):
    thread_key = f"{user['id']}::{req.patient_id}"
    thread = await db.patient_bot_threads.find_one({"key": thread_key})
    if not thread:
        thread = {"key": thread_key, "user_id": user["id"], "patient_id": req.patient_id,
                  "messages": [], "created_at": datetime.now(timezone.utc).isoformat()}
        await db.patient_bot_threads.insert_one(thread)

    history = thread.get("messages", [])[-20:]
    ctx = await build_patient_context(req.patient_id)
    system = "You are NeuroAlert Clinical Assistant. Answer concisely based on context.\n\n" + ctx

    try:
        messages: List[Dict[str, Any]] = [{"role": "system", "content": system}]
        for m in history:
            messages.append({"role": m["role"], "content": m["content"]})
        messages.append({"role": "user", "content": req.message})
        
        reply = await call_strict_llm(messages)
    except Exception as e:
        logger.error(f"Patient bot failed: {e}")
        reply = "[Assistant unavailable — please retry shortly.]"

    now = datetime.now(timezone.utc).isoformat()
    history.append({"role": "user", "content": req.message, "at": now})
    history.append({"role": "assistant", "content": reply, "at": now})
    await db.patient_bot_threads.update_one(
        {"key": thread_key}, {"$set": {"messages": history, "last_at": now}}, upsert=True
    )
    return {"reply": reply, "thread_len": len(history)}

@api.get("/chat/patient-bot/{patient_id}")
async def get_patient_bot_thread(patient_id: str, user: dict = Depends(get_current_user)):
    thread_key = f"{user['id']}::{patient_id}"
    thread = await db.patient_bot_threads.find_one({"key": thread_key}, {"_id": 0})
    return thread or {"key": thread_key, "messages": []}

# ────────────────────────────────────────────────────────────────────────────────
# Alerts
# ────────────────────────────────────────────────────────────────────────────────
@api.get("/alerts/{patient_id}")
async def list_alerts(patient_id: str, user: dict = Depends(get_current_user)):
    rows = await db.alerts.find({"patient_id": patient_id, "resolved": False},
                                 {"_id": 0}).sort("created_at", -1).to_list(50)
    return rows

# ────────────────────────────────────────────────────────────────────────────────
# Finalize
# ────────────────────────────────────────────────────────────────────────────────
api.include_router(
    build_opd_router(
        db=db, require_roles=require_roles, get_current_user=get_current_user,
        log_audit=log_audit, client_fingerprint=client_fingerprint,
        create_esignature_token=create_esignature_token, build_opd_pdf_fn=build_opd_pdf,
    )
)

api.include_router(
    build_discharge_router(
        db=db, get_current_user=get_current_user, require_roles=require_roles,
        log_audit=log_audit, client_fingerprint=client_fingerprint,
        create_esignature_token=create_esignature_token,
    )
)

api.include_router(build_dynamic_templates_router(
    db=db, 
    get_current_user=get_current_user, 
    log_audit=log_audit, 
    client_fingerprint=client_fingerprint
))

api.include_router(build_documents_router(
    db=db, get_current_user=get_current_user, require_roles=require_roles,
    log_audit=log_audit, client_fingerprint=client_fingerprint,
    create_esignature_token=create_esignature_token,
))
api.include_router(build_billing_router(
    db=db, 
    require_roles=require_roles,
    log_audit=log_audit, 
    client_fingerprint=client_fingerprint,
    get_current_user=get_current_user
))

api.include_router(build_insurance_router(
    db=db, 
    require_roles=require_roles, 
    log_audit=log_audit, 
    client_fingerprint=client_fingerprint
))
api.include_router(build_patients_router(
    db=db,
    require_roles=require_roles,
    log_audit=log_audit,
    client_fingerprint=client_fingerprint,
))
api.include_router(build_ai_chatbox_router(
    db=db, get_current_user=get_current_user,
    log_audit=log_audit, client_fingerprint=client_fingerprint, logger=logger,
))
api.include_router(build_in_hospital_services_router(
    db=db, get_current_user=get_current_user, require_roles=require_roles,
    log_audit=log_audit, client_fingerprint=client_fingerprint,
))
api.include_router(build_lab_results_router(
    db=db, get_current_user=get_current_user,
    log_audit=log_audit, client_fingerprint=client_fingerprint,
))
from routers.clinical_intelligence import build_clinical_intelligence_router
api.include_router(build_clinical_intelligence_router(
    db=db, 
    get_current_user=get_current_user, 
    log_audit=log_audit, 
    client_fingerprint=client_fingerprint
))
api.include_router(build_migration_router(db=db))

from routers.pharmacy import build_pharmacy_router
api.include_router(build_pharmacy_router(
    db=db, 
    get_current_user=get_current_user, 
    require_roles=require_roles,
    log_audit=log_audit, 
    client_fingerprint=client_fingerprint
))

app.include_router(api)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)