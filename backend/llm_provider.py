"""Enterprise LLM Provider — Agnostic router for Local GPU or Cloud Inference.

Handles routing to specific models based on workload requirements (Fast vs Strict),
enforces JSON schemas, and securely strips/rehydrates PHI (Protected Health Info).
"""
import os
import re
import logging
from typing import Any, Dict, List, Optional
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

logger = logging.getLogger("neuroalert.llm")

# --- IT DEPARTMENT CONFIGURATION ---
# These variables should be set in the .env file.
# Default is set to a local Ollama server on the hospital network.
AI_BASE_URL = os.environ.get("AI_BASE_URL", "http://localhost:11434/v1")
AI_API_KEY = os.environ.get("AI_API_KEY", "ollama-local") 

# Workload A: Fast Parsing (e.g., Llama-3-8B-Instruct)
FAST_MODEL = os.environ.get("AI_FAST_MODEL", "llama3") 

# Workload B: Strict Clinical Reasoning (e.g., Meditron-70B or Llama-3-70B)
STRICT_MODEL = os.environ.get("AI_STRICT_MODEL", "meditron")

# Workload C: Vision Analysis (e.g., Llama-3.2-Vision or LLaVA)
VISION_MODEL = os.environ.get("AI_VISION_MODEL", "llama3.2-vision") 

# Initialize the universal Async client
client = AsyncOpenAI(
    base_url=AI_BASE_URL,
    api_key=AI_API_KEY
)

# ──────────────────────────────────────────────────────────────────────────────
# 1. PHI SECURITY GUARD
# ──────────────────────────────────────────────────────────────────────────────
class PHIStripper:
    """Strips PHI from text before sending to LLMs, and rehydrates responses."""
    
    def __init__(self, patient: Dict[str, Any]):
        self.mapping = {}
        
        # Build mapping (Highest risk identifiers)
        if patient.get("name") and patient["name"] != "—":
            self.mapping["[PATIENT_NAME]"] = patient["name"]
        if patient.get("uhid"):
            self.mapping["[UHID]"] = patient["uhid"]
        if patient.get("emergency_contact"):
            self.mapping["[CONTACT]"] = patient["emergency_contact"]
        if patient.get("aadhaar_last4"):
            self.mapping["[AADHAAR]"] = patient["aadhaar_last4"]

    def strip(self, text: str) -> str:
        """Replaces real PHI with safe placeholder tags."""
        stripped = text
        # Sort by length descending to prevent partial word replacements
        for placeholder, actual in sorted(self.mapping.items(), key=lambda x: len(x[1]), reverse=True):
            # Case-insensitive replacement
            pattern = re.compile(re.escape(str(actual)), re.IGNORECASE)
            stripped = pattern.sub(placeholder, stripped)
        return stripped

    def rehydrate(self, text: str) -> str:
        """Restores real PHI from placeholder tags."""
        rehydrated = text
        for placeholder, actual in self.mapping.items():
            rehydrated = rehydrated.replace(placeholder, str(actual))
        return rehydrated

# ──────────────────────────────────────────────────────────────────────────────
# 2. WORKLOAD ROUTERS
# ──────────────────────────────────────────────────────────────────────────────
async def call_fast_llm(system_prompt: str, user_prompt: str, require_json: bool = True) -> str:
    """
    WORKLOAD A: Fast Parsing & Formatting.
    Uses smaller models, slight temperature (0.2) to handle typos/shorthand, 
    and strictly enforces JSON outputs.
    """
    kwargs = {
        "model": FAST_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "temperature": 0.2,
    }
    
    # Force the model to output valid JSON (Supported by Ollama, Groq, TogetherAI)
    if require_json:
        kwargs["response_format"] = {"type": "json_object"}
    
    try:
        response = await client.chat.completions.create(**kwargs)
        return response.choices[0].message.content or "{}"
    except Exception as e:
        logger.error(f"Fast LLM call failed: {e}")
        raise RuntimeError(f"AI Parsing Engine Unavailable: {str(e)}")

async def call_strict_llm(messages: Any) -> str:
    """
    WORKLOAD B: Medical Guidelines, Chatbots, and Evidence.
    Uses large enterprise models, 0.0 temperature for maximum determinism.
    Does NOT enforce JSON, allows conversational formatting.
    """
    try:
        response = await client.chat.completions.create(
            model=STRICT_MODEL,
            messages=messages,
            temperature=0.0,
        )
        return response.choices[0].message.content or ""
    except Exception as e:
        logger.error(f"Strict LLM call failed: {e}")
        raise RuntimeError(f"Clinical AI Engine Unavailable: {str(e)}")

async def call_vision_llm(system_prompt: str, user_prompt: str, base64_image: str, mime_type: str) -> str:
    """
    WORKLOAD C: Vision AI (Radiology/Wound Analysis).
    Uses vision-capable models via the standard OpenAI API structure.
    """
    # Standard OpenAI Vision payload format
    messages = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": user_prompt},
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type};base64,{base64_image}"}
                }
            ]
        }
    ]
    
    try:
        response = await client.chat.completions.create(
            model=VISION_MODEL,
            messages=messages,
            temperature=0.0,  # Keep it strict for medical imaging
        )
        return response.choices[0].message.content or ""
    except Exception as e:
        logger.error(f"Vision LLM call failed: {e}")
        raise RuntimeError(f"Vision AI Engine Unavailable: {str(e)}")   