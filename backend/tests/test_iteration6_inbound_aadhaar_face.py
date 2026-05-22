"""
Iteration 6 Tests: Twilio Inbound Webhook, Aadhaar 2FA, Face-api.js 128-d Descriptor

Features tested:
1. Twilio inbound webhook /api/twilio/inbound (PUBLIC no-auth)
2. Aadhaar last-4 enrolment and login flow
3. Face-api.js 128-d descriptor enrolment and verification
4. GET /api/chat/whatsapp/config with inbound_webhook_url
5. GET /api/twilio/inbound/recent (admin/consultant only)
6. End-to-end ACK cycle via inbound webhook
"""

import pytest
import requests
import os
import random
import time
import math

from . import _creds
from ._creds import (
    ADMIN_EMAIL, ADMIN_PASSWORD, CONSULTANT_EMAIL, CONSULTANT_PASSWORD,
    SR_RESIDENT_EMAIL, SR_RESIDENT_PASSWORD,
    NURSE_EMAIL, NURSE_PASSWORD, INTERN_EMAIL, INTERN_PASSWORD,
)

BASE_URL = _creds.require_base_url()

# GPS inside geofence
LAT = 12.9716
LNG = 77.5946

# Twilio test number
TWILIO_TEST_NUMBER = "+15005550006"


@pytest.fixture(scope="module")
def admin_session():
    """Login as admin and return session with token."""
    session = requests.Session()
    resp = session.post(f"{BASE_URL}/api/auth/login", json={
        "email": ADMIN_EMAIL,
        "password": ADMIN_PASSWORD,
        "lat": LAT,
        "lng": LNG,
    })
    assert resp.status_code == 200, f"Admin login failed: {resp.text}"
    data = resp.json()
    session.headers.update({"Authorization": f"Bearer {data['access_token']}"})
    return session


@pytest.fixture(scope="module")
def consultant_session():
    """Login as consultant and return session with token."""
    session = requests.Session()
    resp = session.post(f"{BASE_URL}/api/auth/login", json={
        "email": CONSULTANT_EMAIL,
        "password": CONSULTANT_PASSWORD,
        "lat": LAT,
        "lng": LNG,
    })
    assert resp.status_code == 200, f"Consultant login failed: {resp.text}"
    data = resp.json()
    session.headers.update({"Authorization": f"Bearer {data['access_token']}"})
    return session


@pytest.fixture(scope="module")
def nurse_session():
    """Login as nurse and return session with token."""
    session = requests.Session()
    resp = session.post(f"{BASE_URL}/api/auth/login", json={
        "email": NURSE_EMAIL,
        "password": NURSE_PASSWORD,
        "lat": LAT,
        "lng": LNG,
    })
    assert resp.status_code == 200, f"Nurse login failed: {resp.text}"
    data = resp.json()
    session.headers.update({"Authorization": f"Bearer {data['access_token']}"})
    return session


def generate_128d_descriptor():
    """Generate a random 128-dimensional face descriptor (normalized)."""
    desc = [random.gauss(0, 1) for _ in range(128)]
    # Normalize to unit vector
    norm = math.sqrt(sum(x*x for x in desc))
    return [x / norm for x in desc]


def generate_64d_descriptor():
    """Generate a random 64-dimensional descriptor (legacy)."""
    desc = [random.gauss(0, 1) for _ in range(64)]
    norm = math.sqrt(sum(x*x for x in desc))
    return [x / norm for x in desc]


# ============================================================================
# SECTION 1: Aadhaar Enrolment Tests
# ============================================================================
class TestAadhaarEnrolment:
    """Test Aadhaar last-4 enrolment and login flow."""

    def test_enroll_aadhaar_valid(self, admin_session):
        """POST /api/auth/enroll-aadhaar with valid 4-digit → success."""
        resp = admin_session.post(f"{BASE_URL}/api/auth/enroll-aadhaar", json={
            "aadhaar_last4": "9876"
        })
        assert resp.status_code == 200, f"Enroll aadhaar failed: {resp.text}"
        data = resp.json()
        assert data["ok"] is True
        assert data["aadhaar_enrolled"] is True
        assert data["masked"] == "XXXX-9876"

    def test_me_shows_aadhaar_enrolled(self, admin_session):
        """GET /api/auth/me returns aadhaar_enrolled=true and masked value."""
        resp = admin_session.get(f"{BASE_URL}/api/auth/me")
        assert resp.status_code == 200
        user = resp.json()["user"]
        assert user["aadhaar_enrolled"] is True
        assert user["aadhaar_last4_masked"] == "XXXX-9876"

    def test_login_without_aadhaar_when_enrolled_fails(self):
        """Login without aadhaar_last4 when enrolled → 401."""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "lat": LAT,
            "lng": LNG,
        })
        assert resp.status_code == 401, f"Expected 401, got {resp.status_code}: {resp.text}"
        assert "Aadhaar last-4 required" in resp.json().get("detail", "")

    def test_login_with_wrong_aadhaar_fails(self):
        """Login with wrong aadhaar_last4 → 401 mismatch."""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "lat": LAT,
            "lng": LNG,
            "aadhaar_last4": "1234",  # Wrong
        })
        assert resp.status_code == 401, f"Expected 401, got {resp.status_code}: {resp.text}"
        assert "mismatch" in resp.json().get("detail", "").lower()

    def test_login_with_correct_aadhaar_succeeds(self):
        """Login with correct aadhaar_last4 → 200 and aadhaar_verified=true."""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "lat": LAT,
            "lng": LNG,
            "aadhaar_last4": "9876",  # Correct
        })
        assert resp.status_code == 200, f"Login with aadhaar failed: {resp.text}"
        data = resp.json()
        assert data["session"]["aadhaar_verified"] is True

    def test_enroll_aadhaar_invalid_format(self, admin_session):
        """POST /api/auth/enroll-aadhaar with non-4-digit → 400."""
        # First need to re-login with aadhaar since we're testing admin
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "lat": LAT,
            "lng": LNG,
            "aadhaar_last4": "9876",
        })
        assert resp.status_code == 200
        token = resp.json()["access_token"]
        session.headers.update({"Authorization": f"Bearer {token}"})
        
        # Test invalid formats
        for invalid in ["123", "12345", "abcd", "12ab"]:
            resp = session.post(f"{BASE_URL}/api/auth/enroll-aadhaar", json={
                "aadhaar_last4": invalid
            })
            assert resp.status_code == 400, f"Expected 400 for '{invalid}', got {resp.status_code}"

    def test_clear_aadhaar_enrolment(self):
        """DELETE /api/auth/enroll-aadhaar clears enrolment."""
        # Login with aadhaar first
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "lat": LAT,
            "lng": LNG,
            "aadhaar_last4": "9876",
        })
        assert resp.status_code == 200
        token = resp.json()["access_token"]
        session.headers.update({"Authorization": f"Bearer {token}"})
        
        # Clear aadhaar
        resp = session.delete(f"{BASE_URL}/api/auth/enroll-aadhaar")
        assert resp.status_code == 200, f"Clear aadhaar failed: {resp.text}"
        data = resp.json()
        assert data["ok"] is True
        assert data["aadhaar_enrolled"] is False

    def test_login_without_aadhaar_after_clear(self):
        """After clearing aadhaar, login without it should work (back-compat)."""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "lat": LAT,
            "lng": LNG,
        })
        assert resp.status_code == 200, f"Login after clear failed: {resp.text}"


# ============================================================================
# SECTION 2: Face Descriptor 128-d Tests
# ============================================================================
class TestFaceDescriptor128d:
    """Test face-api.js 128-d descriptor enrolment and verification."""

    def test_enroll_face_128d(self, consultant_session):
        """POST /api/auth/enroll-face with 128-float array → success."""
        desc = generate_128d_descriptor()
        resp = consultant_session.post(f"{BASE_URL}/api/auth/enroll-face", json={
            "face_descriptor": desc
        })
        assert resp.status_code == 200, f"Enroll face failed: {resp.text}"
        data = resp.json()
        assert data["ok"] is True
        assert data["face_enrolled"] is True
        assert data["descriptor_dim"] == 128

    def test_me_shows_face_descriptor_dim(self, consultant_session):
        """GET /api/auth/me returns face_descriptor_dim=128."""
        resp = consultant_session.get(f"{BASE_URL}/api/auth/me")
        assert resp.status_code == 200
        user = resp.json()["user"]
        assert user["face_enrolled"] is True
        assert user["face_descriptor_dim"] == 128

    def test_login_with_matching_face_descriptor(self):
        """Login with same 128-d descriptor → face_verified=true."""
        # First enroll a known descriptor
        desc = generate_128d_descriptor()
        
        # Login as consultant to enroll
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": CONSULTANT_EMAIL,
            "password": CONSULTANT_PASSWORD,
            "lat": LAT,
            "lng": LNG,
        })
        assert resp.status_code == 200
        token = resp.json()["access_token"]
        session.headers.update({"Authorization": f"Bearer {token}"})
        
        # Enroll the descriptor
        resp = session.post(f"{BASE_URL}/api/auth/enroll-face", json={
            "face_descriptor": desc
        })
        assert resp.status_code == 200
        
        # Now login with the same descriptor
        session2 = requests.Session()
        resp = session2.post(f"{BASE_URL}/api/auth/login", json={
            "email": CONSULTANT_EMAIL,
            "password": CONSULTANT_PASSWORD,
            "lat": LAT,
            "lng": LNG,
            "face_descriptor": desc,  # Same descriptor
        })
        assert resp.status_code == 200, f"Login with face failed: {resp.text}"
        data = resp.json()
        assert data["session"]["face_verified"] is True
        # Cosine similarity should be 1.0 (same vector)
        assert data["session"]["face_similarity"] >= 0.99

    def test_login_with_mismatched_face_descriptor_fails(self):
        """Login with unrelated 128-d descriptor → 401."""
        # Generate a completely different descriptor
        different_desc = generate_128d_descriptor()
        
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": CONSULTANT_EMAIL,
            "password": CONSULTANT_PASSWORD,
            "lat": LAT,
            "lng": LNG,
            "face_descriptor": different_desc,  # Different descriptor
        })
        # Should fail because cosine similarity will be low
        assert resp.status_code == 401, f"Expected 401 for face mismatch, got {resp.status_code}"
        assert "Face mismatch" in resp.json().get("detail", "")

    def test_enroll_face_legacy_64d(self, nurse_session):
        """POST /api/auth/enroll-face with 64-float array → still accepted (legacy)."""
        desc = generate_64d_descriptor()
        resp = nurse_session.post(f"{BASE_URL}/api/auth/enroll-face", json={
            "face_descriptor": desc
        })
        assert resp.status_code == 200, f"Enroll 64d face failed: {resp.text}"
        data = resp.json()
        assert data["ok"] is True
        assert data["face_enrolled"] is True
        assert data["descriptor_dim"] == 64

    def test_enroll_face_too_short_fails(self, nurse_session):
        """POST /api/auth/enroll-face with <64 floats → 400."""
        desc = [random.random() for _ in range(32)]  # Too short
        resp = nurse_session.post(f"{BASE_URL}/api/auth/enroll-face", json={
            "face_descriptor": desc
        })
        assert resp.status_code == 400, f"Expected 400 for short descriptor, got {resp.status_code}"


# ============================================================================
# SECTION 3: WhatsApp Config with Inbound Webhook URL
# ============================================================================
class TestWhatsAppConfigInbound:
    """Test GET /api/chat/whatsapp/config returns inbound_webhook_url."""

    def test_config_returns_inbound_webhook_url_admin(self, admin_session):
        """GET /api/chat/whatsapp/config as admin → includes inbound_webhook_url."""
        resp = admin_session.get(f"{BASE_URL}/api/chat/whatsapp/config")
        assert resp.status_code == 200, f"Config failed: {resp.text}"
        data = resp.json()
        assert "inbound_webhook_url" in data
        assert data["inbound_webhook_url"].endswith("/api/twilio/inbound")
        assert "inbound_hint" in data

    def test_config_returns_inbound_webhook_url_consultant(self, consultant_session):
        """GET /api/chat/whatsapp/config as consultant → includes inbound_webhook_url."""
        resp = consultant_session.get(f"{BASE_URL}/api/chat/whatsapp/config")
        assert resp.status_code == 200
        data = resp.json()
        assert "inbound_webhook_url" in data
        assert data["inbound_webhook_url"].endswith("/api/twilio/inbound")

    def test_config_forbidden_for_nurse(self, nurse_session):
        """GET /api/chat/whatsapp/config as nurse → 403."""
        resp = nurse_session.get(f"{BASE_URL}/api/chat/whatsapp/config")
        assert resp.status_code == 403


# ============================================================================
# SECTION 4: Twilio Inbound Webhook Tests
# ============================================================================
class TestTwilioInboundWebhook:
    """Test /api/twilio/inbound webhook (PUBLIC, no auth)."""

    def test_inbound_webhook_accepts_form_urlencoded(self):
        """POST /api/twilio/inbound with form-urlencoded → 200 TwiML."""
        resp = requests.post(
            f"{BASE_URL}/api/twilio/inbound",
            data={
                "From": "whatsapp:+919876543210",
                "To": "whatsapp:+14155238886",
                "Body": "Hello from test",
                "MessageSid": "SM_TEST_001",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        assert resp.status_code == 200, f"Inbound webhook failed: {resp.text}"
        assert resp.headers.get("content-type", "").startswith("application/xml")
        assert "<?xml" in resp.text
        assert "<Response>" in resp.text
        assert "<Message>" in resp.text

    def test_inbound_persisted_in_db(self, admin_session):
        """Inbound messages are persisted in whatsapp_inbound collection."""
        # Send an inbound message
        unique_sid = f"SM_TEST_{int(time.time())}"
        resp = requests.post(
            f"{BASE_URL}/api/twilio/inbound",
            data={
                "From": "whatsapp:+919876543211",
                "To": "whatsapp:+14155238886",
                "Body": "Test persistence",
                "MessageSid": unique_sid,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        assert resp.status_code == 200
        
        # Check recent inbound
        resp = admin_session.get(f"{BASE_URL}/api/twilio/inbound/recent?limit=10")
        assert resp.status_code == 200
        rows = resp.json()
        assert any(r.get("message_sid") == unique_sid for r in rows)

    def test_inbound_unknown_sender_returns_help(self):
        """Inbound from unknown number → help text reply."""
        resp = requests.post(
            f"{BASE_URL}/api/twilio/inbound",
            data={
                "From": "whatsapp:+919999999999",
                "To": "whatsapp:+14155238886",
                "Body": "random message",
                "MessageSid": "SM_UNKNOWN_001",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        assert resp.status_code == 200
        assert "not mapped" in resp.text.lower() or "ward" in resp.text.lower()


# ============================================================================
# SECTION 5: Twilio Inbound Recent (RBAC)
# ============================================================================
class TestTwilioInboundRecent:
    """Test GET /api/twilio/inbound/recent RBAC."""

    def test_recent_inbound_admin(self, admin_session):
        """GET /api/twilio/inbound/recent as admin → 200."""
        resp = admin_session.get(f"{BASE_URL}/api/twilio/inbound/recent?limit=30")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)

    def test_recent_inbound_consultant(self, consultant_session):
        """GET /api/twilio/inbound/recent as consultant → 200."""
        resp = consultant_session.get(f"{BASE_URL}/api/twilio/inbound/recent?limit=30")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)

    def test_recent_inbound_nurse_forbidden(self, nurse_session):
        """GET /api/twilio/inbound/recent as nurse → 403."""
        resp = nurse_session.get(f"{BASE_URL}/api/twilio/inbound/recent")
        assert resp.status_code == 403


# ============================================================================
# SECTION 6: ACK via Inbound Webhook
# ============================================================================
class TestAckViaInbound:
    """Test alert acknowledgement via inbound webhook."""

    @pytest.fixture
    def create_critical_alert(self, admin_session):
        """Create a critical alert by posting critical vitals."""
        # Get a patient
        resp = admin_session.get(f"{BASE_URL}/api/patients?ward_id=icu")
        assert resp.status_code == 200
        patients = resp.json()
        assert len(patients) > 0
        patient_id = patients[0]["id"]
        
        # Post critical vitals to trigger alert
        resp = admin_session.post(f"{BASE_URL}/api/vitals", json={
            "patient_id": patient_id,
            "hr": 160,
            "bp_sys": 85,
            "bp_dia": 50,
            "spo2": 80,
            "gcs": 7,
            "temp": 38.5,
            "rr": 32,
        })
        assert resp.status_code == 200, f"Vitals post failed: {resp.text}"
        data = resp.json()
        
        # Should have escalation
        assert "escalation" in data, "No escalation triggered for critical vitals"
        alert_id = data["escalation"]["alert_id"]
        return alert_id, patient_id

    def test_ack_with_full_alert_id(self, admin_session, create_critical_alert):
        """ACK with full alert ID resolves the alert."""
        alert_id, patient_id = create_critical_alert
        
        # Send ack via inbound webhook
        resp = requests.post(
            f"{BASE_URL}/api/twilio/inbound",
            data={
                "From": f"whatsapp:{TWILIO_TEST_NUMBER}",
                "To": "whatsapp:+14155238886",
                "Body": f"ack {alert_id}",
                "MessageSid": f"SM_ACK_FULL_{int(time.time())}",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        assert resp.status_code == 200
        assert "Acknowledged" in resp.text or "✅" in resp.text

    def test_ack_with_prefix_8_chars(self, admin_session):
        """ACK with first 8 chars of alert ID resolves the alert."""
        # Create another critical alert
        resp = admin_session.get(f"{BASE_URL}/api/patients?ward_id=icu")
        patients = resp.json()
        patient_id = patients[0]["id"]
        
        resp = admin_session.post(f"{BASE_URL}/api/vitals", json={
            "patient_id": patient_id,
            "spo2": 82,
            "gcs": 6,
        })
        assert resp.status_code == 200
        data = resp.json()
        
        if "escalation" not in data:
            pytest.skip("No escalation triggered")
        
        alert_id = data["escalation"]["alert_id"]
        prefix = alert_id[:8]
        
        # ACK with prefix
        resp = requests.post(
            f"{BASE_URL}/api/twilio/inbound",
            data={
                "From": f"whatsapp:{TWILIO_TEST_NUMBER}",
                "To": "whatsapp:+14155238886",
                "Body": f"ack {prefix}",
                "MessageSid": f"SM_ACK_PREFIX_{int(time.time())}",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        assert resp.status_code == 200
        assert "Acknowledged" in resp.text or "✅" in resp.text

    def test_ack_alone_resolves_most_recent_critical(self, admin_session):
        """ACK without ID resolves most recent critical unresolved alert."""
        # Create a critical alert
        resp = admin_session.get(f"{BASE_URL}/api/patients?ward_id=icu")
        patients = resp.json()
        patient_id = patients[0]["id"]
        
        resp = admin_session.post(f"{BASE_URL}/api/vitals", json={
            "patient_id": patient_id,
            "spo2": 78,
            "gcs": 5,
        })
        assert resp.status_code == 200
        data = resp.json()
        
        if "escalation" not in data:
            pytest.skip("No escalation triggered")
        
        # ACK without ID
        resp = requests.post(
            f"{BASE_URL}/api/twilio/inbound",
            data={
                "From": f"whatsapp:{TWILIO_TEST_NUMBER}",
                "To": "whatsapp:+14155238886",
                "Body": "ack",
                "MessageSid": f"SM_ACK_ALONE_{int(time.time())}",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        assert resp.status_code == 200
        # Should either ack or say no matching alert
        assert "Acknowledged" in resp.text or "No matching" in resp.text or "✅" in resp.text

    def test_ack_no_match_returns_help(self):
        """ACK with non-existent ID returns help text."""
        resp = requests.post(
            f"{BASE_URL}/api/twilio/inbound",
            data={
                "From": f"whatsapp:{TWILIO_TEST_NUMBER}",
                "To": "whatsapp:+14155238886",
                "Body": "ack ffffffff-ffff-ffff-ffff-ffffffffffff",
                "MessageSid": f"SM_ACK_NOMATCH_{int(time.time())}",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        assert resp.status_code == 200
        assert "No matching" in resp.text or "open alert" in resp.text.lower()


# ============================================================================
# SECTION 7: End-to-End ACK Cycle with User Matching
# ============================================================================
class TestEndToEndAckCycle:
    """Test full ACK cycle with user matching and chat message insertion."""

    def test_e2e_ack_cycle_with_consultant_whatsapp(self, admin_session, consultant_session):
        """
        End-to-end: 
        1. Set consultant's personal_whatsapp
        2. Create critical alert
        3. Simulate inbound ACK from consultant's number
        4. Verify alert resolved with consultant's name
        5. Verify chat message inserted
        """
        # Step 1: Set consultant's personal_whatsapp
        resp = consultant_session.post(f"{BASE_URL}/api/users/me/whatsapp", json={
            "personal_whatsapp": TWILIO_TEST_NUMBER
        })
        assert resp.status_code == 200
        
        # Step 2: Create critical alert
        resp = admin_session.get(f"{BASE_URL}/api/patients?ward_id=icu")
        patients = resp.json()
        patient_id = patients[0]["id"]
        ward_id = patients[0]["ward_id"]
        
        resp = admin_session.post(f"{BASE_URL}/api/vitals", json={
            "patient_id": patient_id,
            "spo2": 75,
            "gcs": 4,
            "hr": 180,
        })
        assert resp.status_code == 200
        data = resp.json()
        
        if "escalation" not in data:
            pytest.skip("No escalation triggered")
        
        alert_id = data["escalation"]["alert_id"]
        
        # Step 3: Simulate inbound ACK from consultant's number
        resp = requests.post(
            f"{BASE_URL}/api/twilio/inbound",
            data={
                "From": f"whatsapp:{TWILIO_TEST_NUMBER}",
                "To": "whatsapp:+14155238886",
                "Body": f"ack {alert_id[:8]}",
                "MessageSid": f"SM_E2E_{int(time.time())}",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        assert resp.status_code == 200
        assert "Acknowledged" in resp.text or "✅" in resp.text
        
        # Step 4: Verify chat message was inserted with ACK
        time.sleep(0.5)  # Small delay for DB write
        resp = admin_session.get(f"{BASE_URL}/api/chat/messages/{ward_id}?limit=20")
        assert resp.status_code == 200
        messages = resp.json()
        
        # Look for ACK message
        ack_messages = [m for m in messages if "ACK" in m.get("text", "") and alert_id[:8] in m.get("text", "")]
        assert len(ack_messages) > 0, "ACK message not found in ward chat"
        
        # Verify it has the consultant's name
        ack_msg = ack_messages[0]
        assert "Dr. Arjun Mehta" in ack_msg.get("text", "") or "Mehta" in ack_msg.get("text", "")


# ============================================================================
# SECTION 8: Ward Chat Mirroring via Inbound
# ============================================================================
class TestWardChatMirroring:
    """Test that non-ACK inbound messages are mirrored to ward chat."""

    def test_inbound_mirrored_to_ward_chat(self, admin_session):
        """Inbound from mapped number → mirrored to ward chat."""
        # First, map a number to a ward
        resp = admin_session.post(f"{BASE_URL}/api/chat/whatsapp/ward-map", json={
            "ward_id": "icu",
            "recipients": ["+919876500001"],
            "label": "ICU Test"
        })
        assert resp.status_code == 200
        
        # Send inbound from that number
        unique_text = f"Test mirror message {int(time.time())}"
        resp = requests.post(
            f"{BASE_URL}/api/twilio/inbound",
            data={
                "From": "whatsapp:+919876500001",
                "To": "whatsapp:+14155238886",
                "Body": unique_text,
                "MessageSid": f"SM_MIRROR_{int(time.time())}",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        assert resp.status_code == 200
        assert "Received in NeuroAlert" in resp.text
        
        # Check ward chat
        time.sleep(0.5)
        resp = admin_session.get(f"{BASE_URL}/api/chat/messages/icu?limit=20")
        assert resp.status_code == 200
        messages = resp.json()
        
        # Find our message
        found = any(unique_text in m.get("text", "") for m in messages)
        assert found, f"Mirrored message not found in ward chat"


# ============================================================================
# SECTION 9: Audit Chain Integrity
# ============================================================================
class TestAuditChainIntegrity:
    """Verify audit chain remains intact after all operations."""

    def test_audit_chain_integrity(self, admin_session):
        """GET /api/audit-logs/verify → broken_count=0."""
        resp = admin_session.get(f"{BASE_URL}/api/audit-logs/verify")
        assert resp.status_code == 200
        data = resp.json()
        assert data["broken_count"] == 0, f"Audit chain broken: {data}"
        assert data["integrity_ok"] is True


# ============================================================================
# SECTION 10: Regression Tests
# ============================================================================
class TestRegression:
    """Regression tests for prior functionality."""

    def test_login_still_works(self):
        """Basic login still works."""
        session = requests.Session()
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": NURSE_EMAIL,
            "password": NURSE_PASSWORD,
            "lat": LAT,
            "lng": LNG,
        })
        assert resp.status_code == 200

    def test_patients_endpoint(self, admin_session):
        """GET /api/patients still works."""
        resp = admin_session.get(f"{BASE_URL}/api/patients")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_wards_endpoint(self, admin_session):
        """GET /api/wards still works."""
        resp = admin_session.get(f"{BASE_URL}/api/wards")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_vitals_endpoint(self, admin_session):
        """GET /api/vitals/{patient_id} still works."""
        resp = admin_session.get(f"{BASE_URL}/api/patients")
        patients = resp.json()
        if patients:
            resp = admin_session.get(f"{BASE_URL}/api/vitals/{patients[0]['id']}")
            assert resp.status_code == 200

    def test_escalation_rules_endpoint(self, admin_session):
        """GET /api/escalation/rules still works."""
        resp = admin_session.get(f"{BASE_URL}/api/escalation/rules")
        assert resp.status_code == 200
        data = resp.json()
        assert "rules" in data
        assert "defaults" in data

    def test_handover_pdf_endpoint(self, admin_session):
        """GET /api/handover/generate/{ward_id}/pdf still works."""
        resp = admin_session.get(f"{BASE_URL}/api/handover/generate/icu/pdf?hours=12")
        assert resp.status_code == 200
        assert resp.headers.get("content-type") == "application/pdf"

    def test_chat_channels_endpoint(self, admin_session):
        """GET /api/chat/channels still works."""
        resp = admin_session.get(f"{BASE_URL}/api/chat/channels")
        assert resp.status_code == 200

    def test_abbreviations_endpoint(self, admin_session):
        """GET /api/abbreviations still works."""
        resp = admin_session.get(f"{BASE_URL}/api/abbreviations")
        assert resp.status_code == 200
        assert len(resp.json()) > 100


# ============================================================================
# CLEANUP: Ensure admin aadhaar is cleared after tests
# ============================================================================
@pytest.fixture(scope="module", autouse=True)
def cleanup_admin_aadhaar():
    """Ensure admin's aadhaar is cleared after all tests."""
    yield
    # Cleanup: try to clear admin's aadhaar
    try:
        session = requests.Session()
        # Try login without aadhaar first
        resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "lat": LAT,
            "lng": LNG,
        })
        if resp.status_code == 401 and "Aadhaar" in resp.json().get("detail", ""):
            # Need to login with aadhaar
            resp = session.post(f"{BASE_URL}/api/auth/login", json={
                "email": ADMIN_EMAIL,
                "password": ADMIN_PASSWORD,
                "lat": LAT,
                "lng": LNG,
                "aadhaar_last4": "9876",
            })
        if resp.status_code == 200:
            token = resp.json()["access_token"]
            session.headers.update({"Authorization": f"Bearer {token}"})
            session.delete(f"{BASE_URL}/api/auth/enroll-aadhaar")
    except Exception:
        pass
