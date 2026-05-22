from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


DEFAULT_RULES: List[Dict[str, Any]] = []


async def _load_rules(db) -> List[Dict[str, Any]]:
    row = await db.escalation_rules.find_one({"id": "default"}, {"_id": 0, "rules": 1})
    return row.get("rules", []) if row else []


def evaluate_vitals(vitals: Dict[str, Any], rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    for rule in rules:
        metric = rule.get("metric")
        op = rule.get("op")
        threshold = rule.get("value")
        label = rule.get("label", "rule")
        severity = rule.get("severity", "critical")

        if metric is None or op not in ("<", "<=", ">", ">=", "=="):
            continue

        actual = vitals.get(metric)
        if actual is None or threshold is None:
            continue

        try:
            actual_value = float(actual)
            threshold_value = float(threshold)
        except (TypeError, ValueError):
            continue

        match = False
        if op == "<":
            match = actual_value < threshold_value
        elif op == "<=":
            match = actual_value <= threshold_value
        elif op == ">":
            match = actual_value > threshold_value
        elif op == ">=":
            match = actual_value >= threshold_value
        elif op == "==":
            match = actual_value == threshold_value

        if match:
            hits.append({"metric": metric, "label": label, "severity": severity, "rule": rule})

    return hits


async def _resolve_escalation_recipients(db, ward_id: Optional[str]) -> List[Dict[str, Any]]:
    users = await db.users.find(
        {"personal_whatsapp": {"$exists": True, "$ne": ""}},
        {"_id": 0, "id": 1, "name": 1, "assigned_wards": 1, "personal_whatsapp": 1}
    ).to_list(1000)
    recipients: List[Dict[str, Any]] = []
    for user in users:
        assigned_wards = user.get("assigned_wards") or []
        if not assigned_wards or (ward_id and ward_id in assigned_wards):
            to = (user.get("personal_whatsapp") or "").strip()
            if to:
                recipients.append({"to": to, "user_id": user["id"], "name": user.get("name", "")})
    return recipients


def HOSPITAL_LABEL() -> str:
    return os.environ.get("HOSPITAL_LABEL", "NeuroAlert")


def _short_time(timestamp: str) -> str:
    try:
        return datetime.fromisoformat(timestamp).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(timestamp)


async def escalate_if_critical(
    db, *, patient: Dict[str, Any], vitals: Dict[str, Any],
    recorded_by: Dict[str, Any],
    send_whatsapp_fn,  # async callable(body, ward_id=None, to_override=None) -> {sent, to, error}
    log_audit_fn,      # async callable(db, user_id, action_type, resource_type, resource_id, fp, meta)
    fingerprint: str,
) -> Optional[Dict[str, Any]]:
    """Full critical-alert pipeline. Returns summary or None if nothing fired."""
    rules = await _load_rules(db)
    hits = evaluate_vitals(vitals, rules)
    if not hits:
        return None

    severity = "critical" if any(h.get("severity") == "critical" for h in hits) else "warn"
    triggers = [h["label"] for h in hits]
    now = datetime.now(timezone.utc).isoformat()
    alert_id = str(uuid.uuid4())

    alert_doc = {
        "id": alert_id,
        "patient_id": patient["id"],
        "ward_id": patient.get("ward_id"),
        "severity": severity,
        "message": " · ".join(triggers),
        "source": "ESCALATION_RULE",
        "triggered_rules": hits,
        "vitals_snapshot": {k: vitals.get(k) for k in ("hr","bp_sys","bp_dia","spo2","temp","rr","gcs")},
        "created_at": now,
        "raised_by": recorded_by.get("id"),
        "resolved": False,
    }
    await db.alerts.insert_one(alert_doc)

    # Ward chat mirror (so anyone on the ward sees it)
    ward_chat_msg = (
        f"🚨 CRITICAL · {patient.get('name','')} (bed {patient.get('bed','')}, "
        f"UHID {patient.get('uhid','')}): {alert_doc['message']}"
    )
    
    # TYPE FIX: Use .get("id", "system") to guarantee a string
    sender_id = str(recorded_by.get("id", "system"))
    
    await db.chat_messages.insert_one({
        "id": str(uuid.uuid4()),
        "channel_id": "neuro-dept",
        "thread_id": patient.get("ward_id"),
        "text": ward_chat_msg,
        "patient_id": patient["id"],
        "sender_id": sender_id,
        "sender_name": recorded_by.get("name", "System"),
        "sender_role": recorded_by.get("role", "system"),
        "timestamp": now,
        "is_alert": True,
        "severity": severity,
    })

    # TYPE FIX: Provide fallback "" instead of None for ward_id
    safe_ward_id = patient.get("ward_id", "") or ""
    ward_fanout = await send_whatsapp_fn(ward_chat_msg, safe_ward_id)

    # Personal escalation fan-out
    personal_recipients = await _resolve_escalation_recipients(db, patient.get("ward_id"))
    personal_results: List[Dict[str, Any]] = []
    escalation_body = (
        f"🚨 ESCALATION · {HOSPITAL_LABEL()}\n"
        f"{patient.get('name','')} ({patient.get('age','')}{patient.get('gender','')}), "
        f"bed {patient.get('bed','')}, UHID {patient.get('uhid','')}\n"
        f"Ward: {(patient.get('ward_id') or '').upper()}\n"
        f"Triggers: {', '.join(triggers)}\n"
        f"Vitals: HR {vitals.get('hr','—')} · BP {vitals.get('bp_sys','—')}/"
        f"{vitals.get('bp_dia','—')} · SpO₂ {vitals.get('spo2','—')}% · "
        f"GCS {vitals.get('gcs','—')}\n"
        f"By: {recorded_by.get('name','System')} at {_short_time(now)}\n"
        f"Reply: 'ack {alert_id[:8]}' to acknowledge."
    )
    for r in personal_recipients:
        # TYPE FIX: Explicitly pass empty string "" instead of None
        res = await send_whatsapp_fn(escalation_body, "", to_override=r["to"])
        personal_results.append({**r, **res})

    # TYPE FIX: Pass the guaranteed string sender_id
    await log_audit_fn(
        db, sender_id, "CREATE", "ALERT", alert_id, fingerprint,
        {
            "patient_id": patient["id"], "severity": severity, "triggers": triggers,
            "ward_fanout": ward_fanout, "personal_fanout_count": len(personal_results),
            "personal_to": [r.get("to") for r in personal_results],
        },
    )

    return {
        "alert_id": alert_id,
        "severity": severity,
        "triggers": triggers,
        "ward_fanout": ward_fanout,
        "personal_fanout": personal_results,
    }