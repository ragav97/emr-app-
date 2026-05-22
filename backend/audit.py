"""Immutable audit log with cryptographic hash chaining for NABH compliance.

Concurrency note: The prev-hash read + insert MUST be serialized, otherwise two
concurrent writes race to read the same `cryptographic_hash` and produce a broken
chain. A module-level asyncio.Lock guarantees sequential append within this
process. For multi-worker deployments, MongoDB `findOneAndUpdate` on a singleton
tail document would be required; we stay single-worker (supervisor uvicorn) so
the lock is sufficient and cheap.
"""
import asyncio
import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Optional


# Serialize all audit writes within this process to preserve chain integrity.
_AUDIT_LOCK = asyncio.Lock()


async def compute_hash(prev_hash: str, payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256((prev_hash + body).encode("utf-8")).hexdigest()


async def log_audit(
    db,
    user_id: Optional[str],
    action_type: str,
    resource_type: str,
    resource_id: str,
    ip_address_or_device: str,
    metadata: Optional[dict] = None,
):
    """
    action_type: VIEW | CREATE | EDIT | EXPORT | SOFT_DELETE | SYNC | LOGIN | LOGOUT | DELEGATE | REVOKE | SIGN
    resource_type: CASE_SHEET | VITALS | WHATSAPP_ALERT | PATIENT | VOICE_NOTE | DELEGATION | USER | CHAT | OFFLINE_BATCH
    """
    async with _AUDIT_LOCK:
        last = await db.audit_logs.find_one(
            {}, sort=[("timestamp", -1)], projection={"_id": 0, "cryptographic_hash": 1}
        )
        prev_hash = last["cryptographic_hash"] if last else "GENESIS"

        entry = {
            "id": str(uuid.uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "user_id": user_id,
            "action_type": action_type,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "ip_address_or_device": ip_address_or_device,
            "metadata": metadata or {},
            "prev_hash": prev_hash,
        }
        entry["cryptographic_hash"] = await compute_hash(prev_hash, entry)
        await db.audit_logs.insert_one(entry)
        return entry["id"]


def client_fingerprint(request) -> str:
    client_ip = request.client.host if request.client else "unknown"
    ua = request.headers.get("user-agent", "unknown")[:120]
    return f"{client_ip} | {ua}"
