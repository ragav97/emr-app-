"""Shift-handover digest — auto-generates 12h handover PDFs at shift change times
and fans them out to each ward's WhatsApp map.

Schedule: SHIFT_DIGEST_HOURS_IST env (default "07,19") — IST hours of day.
Delivery: WhatsApp body with a token-signed PDF URL valid for 24 hours.
Storage: `db.shift_digests` holds metadata + base64 PDF blob (PDFs are ~35KB).
"""
from __future__ import annotations

import base64
import hmac
import hashlib
import logging
import os
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler  # type: ignore[import]
from apscheduler.triggers.cron import CronTrigger  # type: ignore[import]

logger = logging.getLogger("neuroalert.shift_digest")

TOKEN_TTL_HOURS = 24


def _secret() -> str:
    return os.environ.get("SHIFT_DIGEST_TOKEN_SECRET", "change-me-insecure")


def sign_token(digest_id: str, expires_iso: str) -> str:
    exp_ts = int(datetime.fromisoformat(expires_iso).timestamp())
    body = f"{digest_id}|{exp_ts}"
    mac = hmac.new(_secret().encode(), body.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{digest_id}.{exp_ts}.{mac}"


def parse_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        digest_id, exp_ts_str, mac = token.split(".")
        exp_ts = int(exp_ts_str)
        body = f"{digest_id}|{exp_ts}"
        expected = hmac.new(_secret().encode(), body.encode(), hashlib.sha256).hexdigest()[:32]
        if not hmac.compare_digest(expected, mac):
            return None
        if datetime.now(timezone.utc).timestamp() > exp_ts:
            return None
        expires_iso = datetime.fromtimestamp(exp_ts, tz=timezone.utc).isoformat()
        return {"digest_id": digest_id, "expires_iso": expires_iso}
    except Exception:
        return None


async def generate_digest_for_ward(
    db, ward_id: str, ward_name: str, hours: int = 12,
    *, build_pdf_fn, create_esig_fn, system_user: Dict[str, Any],
) -> Dict[str, Any]:
    """Build and persist one ward's digest PDF. Returns stored doc (minus blob)."""
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    patients = await db.patients.find(
        {"ward_id": ward_id, "is_deleted": False}, {"_id": 0}
    ).to_list(200)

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

    generated_at = datetime.now(timezone.utc).isoformat()
    digest_id = str(uuid.uuid4())
    e_sig = create_esig_fn(system_user["id"], f"shift_digest:{ward_id}:{digest_id}")

    pdf_bytes = build_pdf_fn(
        ward_name=ward_name, ward_id=ward_id, window_hours=hours,
        timeline=timeline, generated_by=system_user,
        generated_at=generated_at, e_signature_token=e_sig,
    )

    expires_iso = (datetime.now(timezone.utc) + timedelta(hours=TOKEN_TTL_HOURS)).isoformat()
    token = sign_token(digest_id, expires_iso)

    doc = {
        "id": digest_id,
        "ward_id": ward_id,
        "ward_name": ward_name,
        "window_hours": hours,
        "generated_at": generated_at,
        "expires_at": expires_iso,
        "patient_count": len(patients),
        "token": token,
        "e_signature_token": e_sig,
        "pdf_b64": base64.b64encode(pdf_bytes).decode("ascii"),
        "pdf_bytes": len(pdf_bytes),
    }
    await db.shift_digests.insert_one(doc)
    return {k: v for k, v in doc.items() if k != "pdf_b64"}


async def dispatch_shift_digests(
    db, *, build_pdf_fn, create_esig_fn, send_ward_whatsapp_fn,
    log_audit_fn, public_base_url: str,
    hours: int = 12,
) -> List[Dict[str, Any]]:
    """For every ward, generate the digest and WhatsApp-fan-out a link to the ward map."""
    results: List[Dict[str, Any]] = []
    wards = await db.wards.find({}, {"_id": 0}).to_list(200)
    system_user = {
        "id": "system-shift-digest",
        "name": "NeuroAlert Shift Digest",
        "role": "system",
    }
    for w in wards:
        try:
            digest = await generate_digest_for_ward(
                db, w["id"], w.get("name", w["id"]), hours=hours,
                build_pdf_fn=build_pdf_fn, create_esig_fn=create_esig_fn,
                system_user=system_user,
            )
            url = f"{public_base_url.rstrip('/')}/api/shift-digest/{digest['token']}/pdf"
            body = (
                f"📋 NeuroAlert Shift Handover · {w.get('name', w['id'])}\n"
                f"Last {hours}h · {digest['patient_count']} patient(s)\n"
                f"PDF (valid {TOKEN_TTL_HOURS}h): {url}\n"
                f"Audit e-sig: {digest['e_signature_token'][-10:]}"
            )
            fanout = await send_ward_whatsapp_fn(w["id"], body)
            await log_audit_fn(
                db, None, "EXPORT", "CASE_SHEET", digest["id"], "scheduler",
                {"kind": "shift_digest", "ward_id": w["id"], "hours": hours,
                 "patient_count": digest["patient_count"],
                 "token_tail": digest["token"][-12:], "fanout": fanout},
            )
            results.append({"ward_id": w["id"], "digest_id": digest["id"],
                            "url": url, "fanout": fanout})
        except Exception as e:
            logger.exception(f"shift digest for {w.get('id')} failed: {e}")
            results.append({"ward_id": w.get("id"), "error": str(e)[:300]})
    return results


def build_scheduler(
    *, dispatcher_fn, hours_ist_csv: str = "07,19",
) -> AsyncIOScheduler:
    """Return an AsyncIOScheduler with one CronTrigger per listed IST hour."""
    scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")
    hours: List[int] = []
    for h in hours_ist_csv.split(","):
        h = h.strip()
        if h.isdigit() and 0 <= int(h) < 24:
            hours.append(int(h))
    for hr in hours or [7, 19]:
        scheduler.add_job(
            dispatcher_fn,
            CronTrigger(hour=hr, minute=0, timezone="Asia/Kolkata"),
            id=f"shift_digest_{hr:02d}",
            replace_existing=True,
            misfire_grace_time=3600,
        )
    return scheduler
