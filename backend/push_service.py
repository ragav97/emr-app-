"""Web Push — VAPID-signed push notifications for critical alerts.

Flow:
  1. Frontend fetches VAPID public key from GET /api/push/vapid-public-key
  2. Browser subscribes via PushManager → returns a PushSubscription (endpoint + keys)
  3. Frontend POSTs the subscription to /api/push/subscribe → stored in db.push_subscriptions
  4. On critical escalation, backend picks on-call recipients, formats a role-aware payload,
     and sends via pywebpush. Failed endpoints (410 Gone) are pruned.
"""
from __future__ import annotations

import base64
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pywebpush import webpush, WebPushException

logger = logging.getLogger("neuroalert.push")


def _vapid_private_pem() -> Optional[str]:
    b64 = os.environ.get("VAPID_PRIVATE_KEY_PEM_B64", "")
    if not b64:
        return None
    try:
        return base64.b64decode(b64).decode()
    except Exception:
        return None


_cached_vapid_raw: Optional[str] = None


def _vapid_private_raw_b64url() -> Optional[str]:
    """pywebpush expects base64url-encoded 32-byte private value (or DER b64)."""
    global _cached_vapid_raw
    if _cached_vapid_raw is not None:
        return _cached_vapid_raw
    pem = _vapid_private_pem()
    if not pem:
        return None
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec  # <-- NEW IMPORT

        priv = serialization.load_pem_private_key(pem.encode(), password=None)
        
        # <-- NEW CHECK TO SATISFY PYLANCE -->
        if not isinstance(priv, ec.EllipticCurvePrivateKey):
            logger.warning("VAPID key is not an Elliptic Curve key.")
            return None
            
        raw = priv.private_numbers().private_value.to_bytes(32, "big")
        _cached_vapid_raw = base64.urlsafe_b64encode(raw).decode().rstrip("=")
        return _cached_vapid_raw
    except Exception as e:
        logger.warning(f"vapid private key parse: {e}")
        return None


def vapid_public_key() -> str:
    return os.environ.get("VAPID_PUBLIC_KEY_B64URL", "")


def vapid_subject() -> str:
    return os.environ.get("VAPID_SUBJECT", "mailto:admin@neuroalert.in")


async def store_subscription(db, user_id: str, subscription: Dict[str, Any], user_agent: str = "") -> str:
    """Upsert the subscription by endpoint (endpoints are globally unique per device)."""
    endpoint = subscription.get("endpoint")
    if not endpoint:
        raise ValueError("subscription.endpoint required")
    now = datetime.now(timezone.utc).isoformat()
    await db.push_subscriptions.update_one(
        {"endpoint": endpoint},
        {"$set": {
            "endpoint": endpoint,
            "user_id": user_id,
            "keys": subscription.get("keys", {}),
            "user_agent": user_agent[:200],
            "updated_at": now,
        },
        "$setOnInsert": {"created_at": now}},
        upsert=True,
    )
    return endpoint


async def remove_subscription(db, endpoint: str) -> int:
    r = await db.push_subscriptions.delete_one({"endpoint": endpoint})
    return r.deleted_count


def _build_payload(
    *, patient: Dict[str, Any], vitals: Dict[str, Any], triggers: List[str],
    severity: str, alert_id: str, user_role: str,
) -> Dict[str, Any]:
    """Role-aware payload. Full detail for consultant/senior_resident/admin;
    minimal for nurse/doctor/intern/allied (PHI-safe lock-screen)."""
    bed = patient.get("bed", "—")
    uhid_tail = (patient.get("uhid") or "")[-6:]
    full_detail = user_role in ("admin", "consultant", "senior_resident")
    if full_detail:
        title = f"🚨 {patient.get('name','Patient')} · bed {bed}"
        body_parts = triggers[:3]
        body_parts.append(
            f"HR {vitals.get('hr','—')} · SpO₂ {vitals.get('spo2','—')}% · GCS {vitals.get('gcs','—')}"
        )
        body = " · ".join(body_parts)
    else:
        title = "🚨 NeuroAlert critical alert"
        body = f"Bed {bed} · UHID …{uhid_tail} — tap to view"
    return {
        "title": title,
        "body": body,
        "severity": severity,
        "alert_id": alert_id,
        "patient_id": patient.get("id"),
        "ward_id": patient.get("ward_id"),
        "url": f"/patients/{patient.get('id','')}",
        "tag": f"alert-{alert_id[:8]}",
        "ts": datetime.now(timezone.utc).isoformat(),
    }


async def push_critical_alert(
    db, *, patient: Dict[str, Any], vitals: Dict[str, Any],
    triggers: List[str], severity: str, alert_id: str, ward_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Fan out a push notification to every on-call subscribed user.

    On-call = user.assigned_wards empty (all wards) OR ward_id in assigned_wards.
    """
    priv_pem = _vapid_private_raw_b64url()
    if not priv_pem:
        return {"pushed": 0, "error": "vapid_not_configured"}

    # Who should be notified? Any user with at least one active subscription AND on-call.
    q: Dict[str, Any] = {"is_deleted": {"$ne": True}}
    users = await db.users.find(q, {
        "_id": 0, "id": 1, "name": 1, "role": 1, "assigned_wards": 1
    }).to_list(500)
    eligible = [
        u for u in users
        if (not u.get("assigned_wards")) or (ward_id and ward_id in u["assigned_wards"])
    ]
    if not eligible:
        return {"pushed": 0, "error": "no_eligible_users"}

    eligible_ids = [u["id"] for u in eligible]
    subs = await db.push_subscriptions.find(
        {"user_id": {"$in": eligible_ids}}, {"_id": 0}
    ).to_list(1000)
    if not subs:
        return {"pushed": 0, "error": "no_subscriptions"}

    role_map = {u["id"]: u.get("role", "nurse") for u in eligible}
    name_map = {u["id"]: u.get("name", "—") for u in eligible}
    pushed: List[Dict[str, Any]] = []
    pruned: List[str] = []
    vapid_claims: Dict[str, Any] = {"sub": vapid_subject()}

    for s in subs:
        payload = _build_payload(
            patient=patient, vitals=vitals, triggers=triggers,
            severity=severity, alert_id=alert_id,
            user_role=role_map.get(s["user_id"], "nurse"),
        )
        try:
            webpush(
                subscription_info={"endpoint": s["endpoint"], "keys": s.get("keys", {})},
                data=json.dumps(payload),
                vapid_private_key=priv_pem,
                vapid_claims=vapid_claims,
                ttl=300,
            )
            pushed.append({"user_id": s["user_id"], "name": name_map.get(s["user_id"]), "endpoint_tail": s["endpoint"][-24:]})
        except WebPushException as e:
            status = getattr(e.response, "status_code", None) if getattr(e, "response", None) else None
            # Prune: 404/410 gone; no response = malformed client-side validation.
            if status in (404, 410) or getattr(e, "response", None) is None:
                await db.push_subscriptions.delete_one({"endpoint": s["endpoint"]})
                pruned.append(s["endpoint"][-24:])
            else:
                logger.warning(f"webpush failed: {e}")
        except Exception as e:
            # Malformed keys etc. — prune quietly so escalation pipeline never blocks.
            await db.push_subscriptions.delete_one({"endpoint": s["endpoint"]})
            pruned.append(s["endpoint"][-24:])
            logger.warning(f"webpush pruned malformed: {e}")

    return {"pushed": len(pushed), "pruned": len(pruned),
            "recipients": pushed, "pruned_endpoints": pruned}
