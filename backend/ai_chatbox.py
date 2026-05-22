"""AI Chatbox intent parser — Gemini-powered natural language → routed action.

Parses a free-text command from the floating patient-context chatbox and
returns a structured `intent` the frontend can act on (tab navigation,
modal open w/ pre-fill, read-only query answer).

The LLM NEVER auto-writes to the database. It classifies the intent and
extracts entities; the frontend decides whether to show a confirmation UI.
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel


VALID_TABS = {"overview", "progress", "drugs", "labs", "documents", "billing"}

INTENT_DEFAULT_TAB = {
    "add_progress_note":   "progress",
    "find_vitals":         "overview",
    "add_admission":       "overview",
    "add_drug_order":      "drugs",
    "query_labs":          "labs",
    "upload_document":     "documents",
    "navigate":            "overview",
    "add_custom_metric":   "overview",
    "summary":             "overview",
    "unknown":             None,
}

INTENTS = list(INTENT_DEFAULT_TAB.keys())


class IntentRequest(BaseModel):
    patient_id: Optional[str] = None
    message: str


SYSTEM_PROMPT = (
    "You are a clinical copilot inside a hospital EHR. A clinician (nurse/doctor) "
    "is typing a free-text command inside a patient's profile. Classify the intent "
    "and extract entities. Respond ONLY with JSON matching this exact schema:\n"
    '{\n'
    '  "intent": "one of: add_progress_note | find_vitals | add_admission | '
    'add_drug_order | query_labs | upload_document | navigate | '
    'add_custom_metric | summary | unknown",\n'
    '  "confidence": "high | moderate | low",\n'
    '  "route_to_tab": "overview | progress | drugs | labs | documents | billing | null",\n'
    '  "prefill": { ...entities extracted... },\n'
    '  "reply": "short human-readable confirmation (<= 25 words)"\n'
    '}\n'
    "Entity extraction rules:\n"
    "• For add_progress_note: prefill = {soap: {S,O,A,P}, raw_text}\n"
    "• For add_drug_order: prefill = {drug, dose, route, frequency, duration_days}\n"
    "• For find_vitals / query_labs: prefill = {metric, window_hours}\n"
    "• For add_custom_metric: prefill = {name, unit, low, high}\n"
    "• For upload_document: prefill = {category: consent|legal|insurance|administrative}\n"
    "Keep JSON under 500 chars. No markdown fences, no extra commentary."
)

# Offline heuristic when Gemini is unavailable — keeps the demo responsive.
_FALLBACK_RULES = [
    (r"\b(add|write|new)\s+(progress|note|soap)\b", "add_progress_note", "progress"),
    (r"\b(find|show|get)\s+(all\s+)?(bp|blood\s+pressure|spo2|hr|heart\s+rate|gcs|temp|vitals?)\b",
     "find_vitals", "overview"),
    (r"\b(add|create|new)\s+(admission|admit)\b", "add_admission", "overview"),
    (r"\b(prescribe|order|start)\s+\w+", "add_drug_order", "drugs"),
    (r"\b(show|view|all)\s+labs?\b", "query_labs", "labs"),
    (r"\b(upload|attach)\s+(consent|insurance|document|form)\b", "upload_document", "documents"),
    (r"\b(custom\s+metric|track\s+(drain|pain|icp|custom))\b", "add_custom_metric", "overview"),
    (r"\b(summar|overview|snapshot)\b", "summary", "overview"),
]


def _fallback_parse(message: str) -> Dict[str, Any]:
    lower = message.lower().strip()
    for pat, intent, tab in _FALLBACK_RULES:
        if re.search(pat, lower):
            return {
                "intent": intent,
                "confidence": "moderate",
                "route_to_tab": tab,
                "prefill": {"raw_text": message},
                "reply": f"Routing to {tab} (offline parse).",
                "offline": True,
            }
    return {
        "intent": "unknown", "confidence": "low",
        "route_to_tab": None, "prefill": {"raw_text": message},
        "reply": "Could not determine intent. Try: 'Add progress note: …' or 'Find all BP readings'.",
        "offline": True,
    }


def build_ai_chatbox_router(*, db, get_current_user, log_audit, client_fingerprint, logger):
    r = APIRouter(prefix="/ai-chatbox", tags=["ai-chatbox"])

    @r.post("/intent")
    async def parse_intent(req: IntentRequest, request: Request,
                            user: dict = Depends(get_current_user)):
        import os
        key = os.environ.get("EMERGENT_LLM_KEY")
        message = (req.message or "").strip()
        if not message:
            raise HTTPException(400, "empty_message")

        parsed: Dict[str, Any] = {}
        if key:
            try:
                from emergentintegrations.llm.chat import LlmChat, UserMessage  # type: ignore[import]
                chat = LlmChat(api_key=key, session_id=f"aicb-{uuid.uuid4()}",
                                system_message=SYSTEM_PROMPT
                               ).with_model("gemini", "gemini-2.5-flash")
                ctx = f"Patient ID: {req.patient_id or '(no active patient)'}\n" \
                      f"Clinician: {user.get('name')} ({user.get('role')})\n\n" \
                      f"Command: {message}"
                raw = (await chat.send_message(UserMessage(text=ctx))).strip()
                if raw.startswith("```"):
                    raw = re.sub(r"^```(?:json)?\s*", "", raw)
                    raw = re.sub(r"\s*```$", "", raw)
                parsed = json.loads(raw)
            except Exception as e:
                logger.warning(f"ai-chatbox gemini failed, using fallback: {e}")
                parsed = _fallback_parse(message)
        else:
            parsed = _fallback_parse(message)

        # Normalise + sanity check
        if parsed.get("intent") not in INTENTS:
            parsed["intent"] = "unknown"
        parsed.setdefault("confidence", "low")
        # Validate route_to_tab strictly — coerce garbage / hallucinated tabs
        route = parsed.get("route_to_tab")
        if route not in VALID_TABS:
            route = INTENT_DEFAULT_TAB.get(parsed["intent"])
        parsed["route_to_tab"] = route
        parsed.setdefault("prefill", {})
        parsed.setdefault("reply", "")
        parsed["trace_id"] = uuid.uuid4().hex[:10]

        await log_audit(db, user["id"], "VIEW", "CASE_SHEET",
                        req.patient_id or parsed["trace_id"],
                        client_fingerprint(request),
                        {"kind": "ai_chatbox_intent", "intent": parsed["intent"],
                         "confidence": parsed["confidence"],
                         "offline": parsed.get("offline", False),
                         "message": message[:160]})
        return parsed

    return r
