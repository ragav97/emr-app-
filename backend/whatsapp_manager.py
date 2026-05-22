"""Enterprise WhatsApp Manager — Universal Switchboard.

This module abstracts the WhatsApp API, allowing the hospital to switch between 
Meta Cloud API (Direct), Airtel Business, or Gupshup without changing internal medical logic.

Currently configured for: META CLOUD API (Direct)
"""
import os
import logging
import httpx
from typing import List, Optional, Dict, Any

logger = logging.getLogger("neuroalert.whatsapp")

# --- IT DEPARTMENT CONFIGURATION ---
WHATSAPP_PROVIDER = os.environ.get("WHATSAPP_PROVIDER", "META")

# Meta Cloud API Credentials (If using Meta)
META_ACCESS_TOKEN = os.environ.get("META_WHATSAPP_TOKEN", "")
META_PHONE_NUMBER_ID = os.environ.get("META_PHONE_NUMBER_ID", "")
META_API_VERSION = "v19.0"

# Hardcoded Template Mapping (Update these when you approve templates in Meta/Airtel dashboard)
TEMPLATES = {
    "critical_alert": "critical_alert_v1",  # Expected vars: [Patient Name, Bed, Triggers]
    "discharge_summary": "discharge_delivery_v1", # Expected vars: [Patient Name]
    "shift_digest": "shift_digest_v1" # Expected vars: [Ward Name, Date]
}

async def send_template(to_phone: str, template_key: str, variables: List[str]) -> Dict[str, Any]:
    """
    Sends a pre-approved WhatsApp template. Used for outbound alerts.
    """
    to_phone = to_phone.replace("+", "").strip() # Meta expects phone numbers without the +
    template_name = TEMPLATES.get(template_key)
    
    if not template_name:
        logger.error(f"Template key '{template_key}' not found in configuration.")
        return {"sent": False, "error": "template_not_mapped"}

    if WHATSAPP_PROVIDER == "META":
        return await _meta_send_template(to_phone, template_name, variables)
    
    # elif WHATSAPP_PROVIDER == "AIRTEL":
    #     return await _airtel_send_template(to_phone, template_name, variables)

    return {"sent": False, "error": "unknown_provider"}


async def send_media_template(to_phone: str, template_key: str, variables: List[str], file_bytes: bytes, filename: str, mime_type: str = "application/pdf") -> Dict[str, Any]:
    """
    Sends a pre-approved WhatsApp template with a document attached (e.g. Discharge PDF).
    """
    to_phone = to_phone.replace("+", "").strip()
    template_name = TEMPLATES.get(template_key)

    if not template_name:
        return {"sent": False, "error": "template_not_mapped"}

    if WHATSAPP_PROVIDER == "META":
        # 1. Meta requires uploading the media first to get an ID
        media_id = await _meta_upload_media(file_bytes, filename, mime_type)
        if not media_id:
            return {"sent": False, "error": "media_upload_failed"}
        
        # 2. Send the template with the media ID attached
        return await _meta_send_template(to_phone, template_name, variables, media_id=media_id)

    return {"sent": False, "error": "unknown_provider"}


async def send_session_message(to_phone: str, text: str) -> Dict[str, Any]:
    """
    Sends a free-text message. 
    WARNING: WhatsApp strictly enforces that this will ONLY deliver if the user 
    has replied to your business number within the last 24 hours.
    """
    to_phone = to_phone.replace("+", "").strip()

    if WHATSAPP_PROVIDER == "META":
        return await _meta_send_free_text(to_phone, text)

    return {"sent": False, "error": "unknown_provider"}

# ──────────────────────────────────────────────────────────────────────────────
# META CLOUD API IMPLEMENTATIONS (Direct to WhatsApp)
# ──────────────────────────────────────────────────────────────────────────────

async def _meta_send_template(to_phone: str, template_name: str, variables: List[str], media_id: Optional[str] = None) -> Dict[str, Any]:
    if not META_ACCESS_TOKEN or not META_PHONE_NUMBER_ID:
        logger.warning("Meta WhatsApp credentials missing in .env")
        return {"sent": False, "error": "credentials_missing"}

    url = f"https://graph.facebook.com/{META_API_VERSION}/{META_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {META_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }

    # Construct variable parameters for the body
    body_parameters = [{"type": "text", "text": str(v)} for v in variables]

    components = []
    
    # If it's a media template (like a PDF), we attach the Header component
    if media_id:
        components.append({
            "type": "header",
            "parameters": [{"type": "document", "document": {"id": media_id}}]
        })
    
    # Attach text variables to the body
    if body_parameters:
        components.append({
            "type": "body",
            "parameters": body_parameters
        })

    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": "en"},
            "components": components
        }
    }

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(url, headers=headers, json=payload, timeout=10.0)
            data = response.json()
            if response.status_code in (200, 201):
                return {"sent": True, "message_id": data.get("messages", [{}])[0].get("id")}
            else:
                logger.error(f"Meta Send Template Failed: {data}")
                return {"sent": False, "error": str(data)}
        except Exception as e:
            logger.error(f"Meta HTTP Error: {e}")
            return {"sent": False, "error": str(e)}


async def _meta_upload_media(file_bytes: bytes, filename: str, mime_type: str) -> Optional[str]:
    """Uploads media to Meta's servers and returns the Media ID."""
    if not META_ACCESS_TOKEN or not META_PHONE_NUMBER_ID:
        return None

    url = f"https://graph.facebook.com/{META_API_VERSION}/{META_PHONE_NUMBER_ID}/media"
    headers = {"Authorization": f"Bearer {META_ACCESS_TOKEN}"}
    
    files = {
        "file": (filename, file_bytes, mime_type),
        "messaging_product": (None, "whatsapp")
    }

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(url, headers=headers, files=files, timeout=30.0)
            data = response.json()
            if response.status_code in (200, 201):
                return data.get("id")
            else:
                logger.error(f"Meta Media Upload Failed: {data}")
                return None
        except Exception as e:
            logger.error(f"Meta Upload HTTP Error: {e}")
            return None


async def _meta_send_free_text(to_phone: str, text: str) -> Dict[str, Any]:
    url = f"https://graph.facebook.com/{META_API_VERSION}/{META_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {META_ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to_phone,
        "type": "text",
        "text": {"preview_url": False, "body": text}
    }

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(url, headers=headers, json=payload, timeout=10.0)
            data = response.json()
            if response.status_code in (200, 201):
                return {"sent": True, "message_id": data.get("messages", [{}])[0].get("id")}
            else:
                logger.error(f"Meta Send Free Text Failed: {data}")
                return {"sent": False, "error": str(data)}
        except Exception as e:
            logger.error(f"Meta HTTP Error: {e}")
            return {"sent": False, "error": str(e)}