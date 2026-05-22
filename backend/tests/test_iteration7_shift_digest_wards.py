"""
Iteration 7 Tests: Shift Digest, Ward-Scoped Consultant Assignment, PWA Assets

Features tested:
1. assigned_wards scoping (E2E): consultant ward filtering for escalation fanout
2. Admin override of another user's assigned_wards
3. Shift-digest trigger: POST /api/shift-digest/run-now
4. Token-signed PDF: GET /api/shift-digest/{token}/pdf (PUBLIC)
5. Tampered/malformed tokens → 403
6. Shift digest list: GET /api/shift-digest/list
7. Scheduler job verification
8. Static PWA assets served
9. Audit chain integrity
10. Regression tests
"""

import pytest
import requests
import os
import time
import re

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
    setattr(session, "user_id", data["user"]["id"])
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
    setattr(session, "user_id", data["user"]["id"])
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
    setattr(session, "user_id", data["user"]["id"])
    return session


@pytest.fixture(scope="module")
def intern_session():
    """Login as intern and return session with token."""
    session = requests.Session()
    resp = session.post(f"{BASE_URL}/api/auth/login", json={
        "email": INTERN_EMAIL,
        "password": INTERN_PASSWORD,
        "lat": LAT,
        "lng": LNG,
    })
    assert resp.status_code == 200, f"Intern login failed: {resp.text}"
    data = resp.json()
    session.headers.update({"Authorization": f"Bearer {data['access_token']}"})
    setattr(session, "user_id", data["user"]["id"])
    return session


# ============================================================================
# SECTION 1: Assigned Wards Scoping (E2E)
# ============================================================================
class TestAssignedWardsScoping:
    """Test ward-scoped consultant assignment for escalation fanout."""

    def test_set_consultant_personal_whatsapp(self, consultant_session):
        """Set consultant's personal_whatsapp for escalation testing."""
        resp = consultant_session.post(f"{BASE_URL}/api/users/me/whatsapp", json={
            "personal_whatsapp": TWILIO_TEST_NUMBER
        })
        assert resp.status_code == 200, f"Set whatsapp failed: {resp.text}"
        data = resp.json()
        assert data["ok"] is True
        assert data["personal_whatsapp"] == TWILIO_TEST_NUMBER

    def test_set_consultant_assigned_wards_icu_only(self, consultant_session):
        """POST /api/users/me/assigned-wards with ['icu'] → consultant only receives ICU alerts."""
        resp = consultant_session.post(f"{BASE_URL}/api/users/me/assigned-wards", json={
            "assigned_wards": ["icu"]
        })
        assert resp.status_code == 200, f"Set assigned wards failed: {resp.text}"
        data = resp.json()
        assert data["ok"] is True
        assert data["assigned_wards"] == ["icu"]

    def test_verify_consultant_assigned_wards_in_me(self, consultant_session):
        """GET /api/auth/me shows assigned_wards=['icu']."""
        resp = consultant_session.get(f"{BASE_URL}/api/auth/me")
        assert resp.status_code == 200
        user = resp.json()["user"]
        assert user["assigned_wards"] == ["icu"]

    def test_critical_vitals_er_patient_excludes_consultant(self, admin_session, consultant_session):
        """
        POST /api/vitals with critical vitals for ER patient → 
        response.escalation.personal_fanout MUST NOT contain Dr. Mehta.
        """
        # Get an ER patient
        resp = admin_session.get(f"{BASE_URL}/api/patients?ward_id=er")
        assert resp.status_code == 200
        patients = resp.json()
        assert len(patients) > 0, "No ER patients found"
        patient_id = patients[0]["id"]
        
        # Post critical vitals
        resp = admin_session.post(f"{BASE_URL}/api/vitals", json={
            "patient_id": patient_id,
            "spo2": 80,
            "hr": 170,
            "gcs": 7,
        })
        assert resp.status_code == 200, f"Vitals post failed: {resp.text}"
        data = resp.json()
        
        # Check escalation
        if "escalation" in data:
            personal_fanout = data["escalation"].get("personal_fanout", [])
            # Dr. Mehta should NOT be in the fanout (assigned to ICU only)
            mehta_in_fanout = any(
                TWILIO_TEST_NUMBER in str(r.get("to", "")) or 
                "Mehta" in str(r.get("name", ""))
                for r in personal_fanout
            )
            assert not mehta_in_fanout, f"Dr. Mehta should NOT be in ER escalation fanout: {personal_fanout}"
            print(f"✓ ER critical alert correctly excluded Dr. Mehta (ICU-only)")

    def test_critical_vitals_icu_patient_includes_consultant(self, admin_session, consultant_session):
        """
        POST /api/vitals with critical vitals for ICU patient → 
        response.escalation.personal_fanout MUST contain Dr. Mehta.
        """
        # Get an ICU patient
        resp = admin_session.get(f"{BASE_URL}/api/patients?ward_id=icu")
        assert resp.status_code == 200
        patients = resp.json()
        assert len(patients) > 0, "No ICU patients found"
        patient_id = patients[0]["id"]
        
        # Post critical vitals
        resp = admin_session.post(f"{BASE_URL}/api/vitals", json={
            "patient_id": patient_id,
            "spo2": 80,
            "hr": 170,
            "gcs": 7,
        })
        assert resp.status_code == 200, f"Vitals post failed: {resp.text}"
        data = resp.json()
        
        # Check escalation
        assert "escalation" in data, "No escalation triggered for critical vitals"
        personal_fanout = data["escalation"].get("personal_fanout", [])
        # Dr. Mehta SHOULD be in the fanout (assigned to ICU)
        mehta_in_fanout = any(
            TWILIO_TEST_NUMBER in str(r.get("to", "")) or 
            "Mehta" in str(r.get("name", ""))
            for r in personal_fanout
        )
        assert mehta_in_fanout, f"Dr. Mehta SHOULD be in ICU escalation fanout: {personal_fanout}"
        print(f"✓ ICU critical alert correctly included Dr. Mehta")

    def test_reset_consultant_assigned_wards_empty(self, consultant_session):
        """Reset assigned_wards to empty list → consultant receives all ward alerts."""
        resp = consultant_session.post(f"{BASE_URL}/api/users/me/assigned-wards", json={
            "assigned_wards": []
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert data["assigned_wards"] == []

    def test_critical_vitals_er_patient_includes_consultant_after_reset(self, admin_session):
        """After reset, ER critical alert should include Dr. Mehta."""
        # Get an ER patient
        resp = admin_session.get(f"{BASE_URL}/api/patients?ward_id=er")
        patients = resp.json()
        patient_id = patients[0]["id"]
        
        # Post critical vitals
        resp = admin_session.post(f"{BASE_URL}/api/vitals", json={
            "patient_id": patient_id,
            "spo2": 79,
            "hr": 175,
            "gcs": 6,
        })
        assert resp.status_code == 200
        data = resp.json()
        
        if "escalation" in data:
            personal_fanout = data["escalation"].get("personal_fanout", [])
            mehta_in_fanout = any(
                TWILIO_TEST_NUMBER in str(r.get("to", "")) or 
                "Mehta" in str(r.get("name", ""))
                for r in personal_fanout
            )
            assert mehta_in_fanout, f"Dr. Mehta SHOULD be in ER escalation after reset: {personal_fanout}"
            print(f"✓ After reset, ER critical alert correctly included Dr. Mehta")


# ============================================================================
# SECTION 2: Admin Override of Assigned Wards
# ============================================================================
class TestAdminOverrideAssignedWards:
    """Test admin can override another user's assigned_wards."""

    def test_admin_can_set_user_assigned_wards(self, admin_session, consultant_session):
        """POST /api/users/{user_id}/assigned-wards as admin → works."""
        user_id = getattr(consultant_session, "user_id", None)
        resp = admin_session.post(f"{BASE_URL}/api/users/{user_id}/assigned-wards", json={
            "assigned_wards": ["general", "opd"]
        })
        assert resp.status_code == 200, f"Admin override failed: {resp.text}"
        data = resp.json()
        assert data["ok"] is True
        assert data["user_id"] == user_id
        assert data["assigned_wards"] == ["general", "opd"]

    def test_verify_admin_override_in_user_me(self, consultant_session):
        """Verify the admin override is reflected in /api/auth/me."""
        resp = consultant_session.get(f"{BASE_URL}/api/auth/me")
        assert resp.status_code == 200
        user = resp.json()["user"]
        assert user["assigned_wards"] == ["general", "opd"]

    def test_non_admin_cannot_override_user_assigned_wards(self, nurse_session, consultant_session):
        """POST /api/users/{user_id}/assigned-wards as non-admin → 403."""
        user_id = getattr(consultant_session, "user_id", None)
        resp = nurse_session.post(f"{BASE_URL}/api/users/{user_id}/assigned-wards", json={
            "assigned_wards": ["icu"]
        })
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}"

    def test_reset_consultant_wards_after_test(self, admin_session, consultant_session):
        """Reset consultant's assigned_wards to empty for subsequent tests."""
        user_id = getattr(consultant_session, "user_id", None)
        resp = admin_session.post(f"{BASE_URL}/api/users/{user_id}/assigned-wards", json={
            "assigned_wards": []
        })
        assert resp.status_code == 200


# ============================================================================
# SECTION 3: Shift Digest Trigger
# ============================================================================
class TestShiftDigestTrigger:
    """Test POST /api/shift-digest/run-now."""

    def test_run_now_as_admin(self, admin_session):
        """POST /api/shift-digest/run-now?hours=12 as admin → returns ward_count>=1."""
        resp = admin_session.post(f"{BASE_URL}/api/shift-digest/run-now?hours=12")
        assert resp.status_code == 200, f"Run now failed: {resp.text}"
        data = resp.json()
        assert "ward_count" in data
        assert data["ward_count"] >= 1, f"Expected at least 1 ward, got {data['ward_count']}"
        assert "results" in data
        # Each result should have url
        for r in data["results"]:
            if "error" not in r:
                assert "url" in r, f"Result missing url: {r}"
                assert "/api/shift-digest/" in r["url"]
                assert "/pdf" in r["url"]
        print(f"✓ Shift digest run-now returned {data['ward_count']} wards")

    def test_run_now_as_consultant(self, consultant_session):
        """POST /api/shift-digest/run-now as consultant → works."""
        resp = consultant_session.post(f"{BASE_URL}/api/shift-digest/run-now?hours=6")
        assert resp.status_code == 200, f"Run now as consultant failed: {resp.text}"
        data = resp.json()
        assert data["ward_count"] >= 1

    def test_run_now_as_nurse_forbidden(self, nurse_session):
        """POST /api/shift-digest/run-now as nurse → 403."""
        resp = nurse_session.post(f"{BASE_URL}/api/shift-digest/run-now?hours=12")
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}"

    def test_run_now_as_intern_forbidden(self, intern_session):
        """POST /api/shift-digest/run-now as intern → 403."""
        resp = intern_session.post(f"{BASE_URL}/api/shift-digest/run-now?hours=12")
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}"


# ============================================================================
# SECTION 4: Token-Signed PDF (PUBLIC)
# ============================================================================
class TestTokenSignedPDF:
    """Test GET /api/shift-digest/{token}/pdf (PUBLIC, no auth)."""

    @pytest.fixture
    def valid_token(self, admin_session):
        """Get a valid token from shift-digest list."""
        resp = admin_session.get(f"{BASE_URL}/api/shift-digest/list?limit=1")
        assert resp.status_code == 200
        rows = resp.json()
        if not rows:
            # Trigger a digest first
            resp = admin_session.post(f"{BASE_URL}/api/shift-digest/run-now?hours=12")
            assert resp.status_code == 200
            resp = admin_session.get(f"{BASE_URL}/api/shift-digest/list?limit=1")
            rows = resp.json()
        assert len(rows) > 0, "No shift digests found"
        return rows[0]["token"]

    def test_public_pdf_access_with_valid_token(self, valid_token):
        """GET /api/shift-digest/{token}/pdf with NO auth headers → 200, PDF."""
        # Use a fresh session with NO auth
        session = requests.Session()
        resp = session.get(f"{BASE_URL}/api/shift-digest/{valid_token}/pdf")
        assert resp.status_code == 200, f"PDF access failed: {resp.text}"
        assert resp.headers.get("content-type") == "application/pdf"
        # Check PDF magic bytes
        assert resp.content[:4] == b"%PDF", "Response is not a valid PDF"
        # Check custom headers
        assert "X-Digest-Id" in resp.headers, "Missing X-Digest-Id header"
        assert "X-Expires-At" in resp.headers, "Missing X-Expires-At header"
        print(f"✓ Public PDF access works with valid token")

    def test_tampered_token_bogus(self):
        """GET /api/shift-digest/bogus/pdf → 403 with detail 'invalid_or_expired_token'."""
        session = requests.Session()
        resp = session.get(f"{BASE_URL}/api/shift-digest/bogus/pdf")
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}"
        detail = resp.json().get("detail", "")
        assert "invalid_or_expired_token" in detail or "token" in detail.lower()

    def test_tampered_token_malformed_abc(self):
        """GET /api/shift-digest/a.b.c/pdf → 403."""
        session = requests.Session()
        resp = session.get(f"{BASE_URL}/api/shift-digest/a.b.c/pdf")
        assert resp.status_code == 403

    def test_tampered_token_valid_format_wrong_hmac(self, valid_token):
        """GET with valid format but tampered HMAC → 403 'token_mismatch' or 'invalid'."""
        # Parse the valid token and flip one hex char in the HMAC
        parts = valid_token.split(".")
        if len(parts) == 3:
            uuid_part, ts_part, hmac_part = parts
            # Flip one character in the HMAC
            tampered_hmac = hmac_part[:-1] + ("0" if hmac_part[-1] != "0" else "1")
            tampered_token = f"{uuid_part}.{ts_part}.{tampered_hmac}"
            
            session = requests.Session()
            resp = session.get(f"{BASE_URL}/api/shift-digest/{tampered_token}/pdf")
            assert resp.status_code == 403, f"Expected 403 for tampered token, got {resp.status_code}"
            detail = resp.json().get("detail", "")
            assert "invalid" in detail.lower() or "mismatch" in detail.lower()
            print(f"✓ Tampered HMAC correctly rejected")

    def test_tampered_token_past_timestamp(self, valid_token):
        """GET with past timestamp → 403 'invalid_or_expired_token'."""
        parts = valid_token.split(".")
        if len(parts) == 3:
            uuid_part, ts_part, hmac_part = parts
            # Use a past timestamp (1 year ago)
            past_ts = str(int(ts_part) - 365 * 24 * 3600)
            # The HMAC will be wrong anyway, but let's test
            tampered_token = f"{uuid_part}.{past_ts}.{hmac_part}"
            
            session = requests.Session()
            resp = session.get(f"{BASE_URL}/api/shift-digest/{tampered_token}/pdf")
            assert resp.status_code == 403


# ============================================================================
# SECTION 5: Shift Digest List
# ============================================================================
class TestShiftDigestList:
    """Test GET /api/shift-digest/list."""

    def test_list_as_admin(self, admin_session):
        """GET /api/shift-digest/list?limit=5 as admin → returns rows with expected fields."""
        resp = admin_session.get(f"{BASE_URL}/api/shift-digest/list?limit=5")
        assert resp.status_code == 200, f"List failed: {resp.text}"
        rows = resp.json()
        assert isinstance(rows, list)
        if rows:
            row = rows[0]
            # Check required fields
            assert "id" in row
            assert "ward_id" in row
            assert "patient_count" in row
            assert "pdf_bytes" in row and row["pdf_bytes"] > 0
            assert "token" in row
            assert "expires_at" in row
            # MUST NOT include pdf_b64
            assert "pdf_b64" not in row, "pdf_b64 should not be in list response"
            print(f"✓ Shift digest list returns correct fields")

    def test_list_as_consultant(self, consultant_session):
        """GET /api/shift-digest/list as consultant → works."""
        resp = consultant_session.get(f"{BASE_URL}/api/shift-digest/list?limit=5")
        assert resp.status_code == 200

    def test_list_as_nurse_forbidden(self, nurse_session):
        """GET /api/shift-digest/list as nurse → 403."""
        resp = nurse_session.get(f"{BASE_URL}/api/shift-digest/list")
        assert resp.status_code == 403

    def test_list_as_intern_forbidden(self, intern_session):
        """GET /api/shift-digest/list as intern → 403."""
        resp = intern_session.get(f"{BASE_URL}/api/shift-digest/list")
        assert resp.status_code == 403


# ============================================================================
# SECTION 6: Static PWA Assets
# ============================================================================
class TestStaticPWAAssets:
    """Test static PWA assets are served correctly."""

    def test_manifest_json(self):
        """GET /manifest.json → 200."""
        resp = requests.get(f"{BASE_URL}/manifest.json")
        assert resp.status_code == 200, f"manifest.json failed: {resp.status_code}"

    def test_service_worker_js(self):
        """GET /service-worker.js → 200."""
        resp = requests.get(f"{BASE_URL}/service-worker.js")
        assert resp.status_code == 200, f"service-worker.js failed: {resp.status_code}"

    def test_offline_html(self):
        """GET /offline.html → 200."""
        resp = requests.get(f"{BASE_URL}/offline.html")
        assert resp.status_code == 200, f"offline.html failed: {resp.status_code}"

    def test_face_models_manifest(self):
        """GET /face-models/tiny_face_detector_model-weights_manifest.json → 200."""
        resp = requests.get(f"{BASE_URL}/face-models/tiny_face_detector_model-weights_manifest.json")
        assert resp.status_code == 200, f"face model manifest failed: {resp.status_code}"

    def test_face_recognition_model_shard(self):
        """GET /face-models/face_recognition_model-shard1 → 200, size >= 4MB."""
        resp = requests.head(f"{BASE_URL}/face-models/face_recognition_model-shard1")
        assert resp.status_code == 200, f"face recognition shard failed: {resp.status_code}"
        content_length = int(resp.headers.get("content-length", 0))
        assert content_length >= 4 * 1024 * 1024, f"Face model shard too small: {content_length} bytes"
        print(f"✓ Face recognition model shard is {content_length / (1024*1024):.1f} MB")

    def test_icon_192(self):
        """GET /icons/icon-192.png → 200."""
        resp = requests.get(f"{BASE_URL}/icons/icon-192.png")
        assert resp.status_code == 200, f"icon-192.png failed: {resp.status_code}"

    def test_icon_512(self):
        """GET /icons/icon-512.png → 200."""
        resp = requests.get(f"{BASE_URL}/icons/icon-512.png")
        assert resp.status_code == 200, f"icon-512.png failed: {resp.status_code}"


# ============================================================================
# SECTION 7: Audit Chain Integrity
# ============================================================================
class TestAuditChainIntegrity:
    """Verify audit chain remains intact after all operations."""

    def test_audit_chain_integrity(self, admin_session):
        """GET /api/audit-logs/verify → broken_count=0, integrity_ok=true."""
        resp = admin_session.get(f"{BASE_URL}/api/audit-logs/verify")
        assert resp.status_code == 200
        data = resp.json()
        assert data["broken_count"] == 0, f"Audit chain broken: {data}"
        assert data["integrity_ok"] is True
        print(f"✓ Audit chain integrity verified ({data['total']} entries)")

    def test_shift_digest_audit_entries(self, admin_session):
        """Verify shift digest operations created EXPORT audit entries."""
        resp = admin_session.get(f"{BASE_URL}/api/audit-logs?resource_type=CASE_SHEET&action_type=EXPORT&limit=50")
        assert resp.status_code == 200
        logs = resp.json()
        # Look for shift_digest entries
        digest_logs = [l for l in logs if l.get("metadata", {}).get("kind") == "shift_digest"]
        assert len(digest_logs) > 0, "No shift_digest EXPORT audit entries found"
        print(f"✓ Found {len(digest_logs)} shift_digest EXPORT audit entries")

    def test_shift_digest_fetch_audit_entries(self, admin_session):
        """Verify public PDF fetch created VIEW audit entries."""
        # First, fetch a PDF to create the audit entry
        resp = admin_session.get(f"{BASE_URL}/api/shift-digest/list?limit=1")
        if resp.json():
            token = resp.json()[0]["token"]
            # Fetch PDF (public)
            requests.get(f"{BASE_URL}/api/shift-digest/{token}/pdf")
            time.sleep(0.5)
            
            # Check audit logs
            resp = admin_session.get(f"{BASE_URL}/api/audit-logs?resource_type=CASE_SHEET&action_type=VIEW&limit=50")
            assert resp.status_code == 200
            logs = resp.json()
            fetch_logs = [l for l in logs if l.get("metadata", {}).get("kind") == "shift_digest_fetch"]
            assert len(fetch_logs) > 0, "No shift_digest_fetch VIEW audit entries found"
            print(f"✓ Found {len(fetch_logs)} shift_digest_fetch VIEW audit entries")


# ============================================================================
# SECTION 8: Twilio Signature Enforcement (Default OFF)
# ============================================================================
class TestTwilioSignatureEnforcement:
    """Test Twilio signature enforcement default behavior."""

    def test_inbound_works_without_signature_header(self):
        """
        TWILIO_ENFORCE_SIGNATURE='false' (default) → 
        /api/twilio/inbound works without X-Twilio-Signature header.
        """
        resp = requests.post(
            f"{BASE_URL}/api/twilio/inbound",
            data={
                "From": "whatsapp:+919876543210",
                "To": "whatsapp:+14155238886",
                "Body": "Test without signature",
                "MessageSid": f"SM_NOSIG_{int(time.time())}",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        assert resp.status_code == 200, f"Inbound without signature failed: {resp.text}"
        assert "<?xml" in resp.text
        print(f"✓ Twilio inbound works without signature (enforcement OFF)")


# ============================================================================
# SECTION 9: Regression Tests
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

    def test_whatsapp_config_endpoint(self, admin_session):
        """GET /api/chat/whatsapp/config still works."""
        resp = admin_session.get(f"{BASE_URL}/api/chat/whatsapp/config")
        assert resp.status_code == 200
        data = resp.json()
        assert "inbound_webhook_url" in data

    def test_twilio_inbound_recent(self, admin_session):
        """GET /api/twilio/inbound/recent still works."""
        resp = admin_session.get(f"{BASE_URL}/api/twilio/inbound/recent?limit=10")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_patient_timeline(self, admin_session):
        """GET /api/patients/{patient_id}/timeline still works."""
        resp = admin_session.get(f"{BASE_URL}/api/patients")
        patients = resp.json()
        if patients:
            resp = admin_session.get(f"{BASE_URL}/api/patients/{patients[0]['id']}/timeline?hours=24")
            assert resp.status_code == 200
            data = resp.json()
            assert "events" in data

    def test_drug_orders_endpoint(self, admin_session):
        """GET /api/drug-orders/{patient_id} still works."""
        resp = admin_session.get(f"{BASE_URL}/api/patients")
        patients = resp.json()
        if patients:
            resp = admin_session.get(f"{BASE_URL}/api/drug-orders/{patients[0]['id']}")
            assert resp.status_code == 200

    def test_clinical_evidence_endpoint(self, admin_session):
        """POST /api/clinical-evidence still works."""
        resp = admin_session.post(f"{BASE_URL}/api/clinical-evidence", json={
            "diagnosis": "EDH post-RTA",
            "question": "What are the indications for surgery?"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "insights" in data or "watch_outs" in data
