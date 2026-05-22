"""
Iteration 4 Tests: Twilio WhatsApp per-ward routing + Audit hash chain race condition fix

Tests:
1. P0 FIX — audit hash chain integrity under concurrent writes
2. Twilio WhatsApp config GET /api/chat/whatsapp/config
3. Ward→WhatsApp map: POST /api/chat/whatsapp/ward-map
4. Test send to single number: POST /api/chat/whatsapp/test
5. Test send by ward: POST /api/chat/whatsapp/test with ward_id
6. Chat message fan-out with WhatsApp fields
7. RBAC: non-admin/non-consultant users get 403
8. Regression tests for existing endpoints
"""
import pytest
import requests
import os
import asyncio
import sys
import pathlib

from . import _creds
from ._creds import (
    ADMIN_EMAIL, ADMIN_PASSWORD, CONSULTANT_EMAIL, CONSULTANT_PASSWORD,
    SR_RESIDENT_EMAIL, SR_RESIDENT_PASSWORD,
    NURSE_EMAIL, NURSE_PASSWORD, INTERN_EMAIL, INTERN_PASSWORD,
)

# Add backend to path for direct imports
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

BASE_URL = _creds.require_base_url()

# Twilio magic test number (always succeeds without real delivery)
TWILIO_MAGIC_NUMBER = "+15005550006"


class TestAuth:
    """Helper class for authentication"""
    
    @staticmethod
    def login(email: str, password: str) -> dict:
        """Login and return token + session"""
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": email,
            "password": password,
            "lat": 12.9716,
            "lng": 77.5946
        })
        assert resp.status_code == 200, f"Login failed for {email}: {resp.text}"
        data = resp.json()
        return {
            "token": data.get("access_token"),
            "user": data.get("user"),
            "cookies": resp.cookies
        }
    
    @staticmethod
    def get_headers(token: str) -> dict:
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }


@pytest.fixture(scope="module")
def admin_auth():
    """Admin authentication fixture"""
    return TestAuth.login(ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture(scope="module")
def consultant_auth():
    """Consultant authentication fixture"""
    return TestAuth.login(CONSULTANT_EMAIL, CONSULTANT_PASSWORD)


@pytest.fixture(scope="module")
def nurse_auth():
    """Nurse authentication fixture"""
    return TestAuth.login(NURSE_EMAIL, NURSE_PASSWORD)


# ============================================================================
# P0 FIX: Audit Hash Chain Integrity Tests
# ============================================================================
class TestAuditHashChainIntegrity:
    """Test that audit hash chain remains intact under concurrent writes"""
    
    def test_audit_chain_verify_endpoint(self, admin_auth):
        """GET /api/audit-logs/verify should return integrity_ok=true"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/audit-logs/verify", headers=headers)
        assert resp.status_code == 200, f"Verify failed: {resp.text}"
        data = resp.json()
        assert "integrity_ok" in data
        assert "broken_count" in data
        assert "total" in data
        print(f"Audit chain: total={data['total']}, broken={data['broken_count']}, integrity_ok={data['integrity_ok']}")
        assert data["integrity_ok"] == True, f"Chain broken! broken_count={data['broken_count']}"
        assert data["broken_count"] == 0
    
    def test_concurrent_audit_writes_preserve_chain(self, admin_auth):
        """Fire concurrent requests that generate audit logs and verify chain integrity"""
        import concurrent.futures
        
        headers = TestAuth.get_headers(admin_auth["token"])
        
        # Get initial chain state
        resp = requests.get(f"{BASE_URL}/api/audit-logs/verify", headers=headers)
        initial = resp.json()
        initial_total = initial["total"]
        print(f"Initial audit count: {initial_total}")
        
        # Fire 50 concurrent requests that generate audit logs (GET /api/patients/{pid} generates VIEW audit)
        # First get a patient ID
        patients_resp = requests.get(f"{BASE_URL}/api/patients", headers=headers)
        patients = patients_resp.json()
        if not patients:
            pytest.skip("No patients to test with")
        patient_id = patients[0]["id"]
        
        def make_view_request(i):
            try:
                r = requests.get(f"{BASE_URL}/api/patients/{patient_id}", headers=headers)
                return r.status_code
            except Exception as e:
                return str(e)
        
        # Fire 50 concurrent requests
        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
            futures = [executor.submit(make_view_request, i) for i in range(50)]
            results = [f.result() for f in concurrent.futures.as_completed(futures)]
        
        success_count = sum(1 for r in results if r == 200)
        print(f"Concurrent requests: {success_count}/50 succeeded")
        
        # Verify chain integrity after concurrent writes
        resp = requests.get(f"{BASE_URL}/api/audit-logs/verify", headers=headers)
        final = resp.json()
        print(f"Final audit count: {final['total']}, broken: {final['broken_count']}")
        
        assert final["integrity_ok"] == True, f"Chain broken after concurrent writes! broken_count={final['broken_count']}"
        assert final["broken_count"] == 0
        assert final["total"] >= initial_total + success_count, "Audit logs not created"


# ============================================================================
# Twilio WhatsApp Config Tests
# ============================================================================
class TestWhatsAppConfig:
    """Test GET /api/chat/whatsapp/config endpoint"""
    
    def test_whatsapp_config_as_admin(self, admin_auth):
        """Admin can access WhatsApp config"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/chat/whatsapp/config", headers=headers)
        assert resp.status_code == 200, f"Config failed: {resp.text}"
        data = resp.json()
        
        # Verify expected fields
        assert "configured" in data
        assert data["configured"] == True, "Twilio should be configured"
        
        assert "account_sid_tail" in data
        assert data["account_sid_tail"].endswith("e3b0fc"), f"SID tail mismatch: {data['account_sid_tail']}"
        
        assert "from_number" in data
        assert data["from_number"] == "+14155238886", f"From number mismatch: {data['from_number']}"
        
        assert "sandbox_hint" in data
        assert data["sandbox_hint"], "sandbox_hint should be present"
        
        assert "ward_map" in data
        print(f"WhatsApp config: configured={data['configured']}, sid_tail=...{data['account_sid_tail']}, from={data['from_number']}")
    
    def test_whatsapp_config_as_consultant(self, consultant_auth):
        """Consultant can access WhatsApp config"""
        headers = TestAuth.get_headers(consultant_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/chat/whatsapp/config", headers=headers)
        assert resp.status_code == 200, f"Config failed for consultant: {resp.text}"
        data = resp.json()
        assert data["configured"] == True
    
    def test_whatsapp_config_as_nurse_forbidden(self, nurse_auth):
        """Nurse should get 403 for WhatsApp config"""
        headers = TestAuth.get_headers(nurse_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/chat/whatsapp/config", headers=headers)
        assert resp.status_code == 403, f"Expected 403 for nurse, got {resp.status_code}: {resp.text}"


# ============================================================================
# Ward→WhatsApp Map Tests
# ============================================================================
class TestWardWhatsAppMap:
    """Test POST /api/chat/whatsapp/ward-map endpoint"""
    
    def test_set_ward_map_as_admin(self, admin_auth):
        """Admin can set ward→WhatsApp map"""
        headers = TestAuth.get_headers(admin_auth["token"])
        payload = {
            "ward_id": "icu",
            "recipients": [TWILIO_MAGIC_NUMBER],
            "label": "ICU Line"
        }
        resp = requests.post(f"{BASE_URL}/api/chat/whatsapp/ward-map", json=payload, headers=headers)
        assert resp.status_code == 200, f"Ward map failed: {resp.text}"
        data = resp.json()
        
        assert data["ok"] == True
        assert data["ward_id"] == "icu"
        assert TWILIO_MAGIC_NUMBER in data["recipients"]
        print(f"Ward map set: ward_id={data['ward_id']}, recipients={data['recipients']}")
    
    def test_set_ward_map_filters_non_plus_numbers(self, admin_auth):
        """Non-plus numbers should be filtered out"""
        headers = TestAuth.get_headers(admin_auth["token"])
        payload = {
            "ward_id": "er",
            "recipients": [TWILIO_MAGIC_NUMBER, "9876543210", "invalid", "+15005550007"],
            "label": "ER Line"
        }
        resp = requests.post(f"{BASE_URL}/api/chat/whatsapp/ward-map", json=payload, headers=headers)
        assert resp.status_code == 200, f"Ward map failed: {resp.text}"
        data = resp.json()
        
        # Only E.164 numbers (starting with +) should be kept
        assert data["ok"] == True
        for num in data["recipients"]:
            assert num.startswith("+"), f"Non-E.164 number not filtered: {num}"
        assert "9876543210" not in data["recipients"]
        assert "invalid" not in data["recipients"]
        print(f"Filtered recipients: {data['recipients']}")
    
    def test_set_ward_map_as_consultant(self, consultant_auth):
        """Consultant can set ward→WhatsApp map"""
        headers = TestAuth.get_headers(consultant_auth["token"])
        payload = {
            "ward_id": "general",
            "recipients": [TWILIO_MAGIC_NUMBER],
            "label": "General Ward Line"
        }
        resp = requests.post(f"{BASE_URL}/api/chat/whatsapp/ward-map", json=payload, headers=headers)
        assert resp.status_code == 200, f"Ward map failed for consultant: {resp.text}"
    
    def test_set_ward_map_as_nurse_forbidden(self, nurse_auth):
        """Nurse should get 403 for ward map"""
        headers = TestAuth.get_headers(nurse_auth["token"])
        payload = {
            "ward_id": "icu",
            "recipients": [TWILIO_MAGIC_NUMBER],
            "label": "Test"
        }
        resp = requests.post(f"{BASE_URL}/api/chat/whatsapp/ward-map", json=payload, headers=headers)
        assert resp.status_code == 403, f"Expected 403 for nurse, got {resp.status_code}: {resp.text}"


# ============================================================================
# WhatsApp Test Send Tests
# ============================================================================
class TestWhatsAppTestSend:
    """Test POST /api/chat/whatsapp/test endpoint"""
    
    def test_send_to_single_number(self, admin_auth):
        """Test send to Twilio magic number should succeed"""
        headers = TestAuth.get_headers(admin_auth["token"])
        payload = {
            "to": TWILIO_MAGIC_NUMBER,
            "text": "hello from test"
        }
        resp = requests.post(f"{BASE_URL}/api/chat/whatsapp/test", json=payload, headers=headers)
        
        # May get rate limited, which is acceptable
        if resp.status_code == 400 and "rate" in resp.text.lower():
            pytest.skip("Twilio rate limited - acceptable")
        
        assert resp.status_code == 200, f"Test send failed: {resp.text}"
        data = resp.json()
        
        assert data.get("sent") == True, f"Expected sent=true: {data}"
        assert "sid" in data, f"Expected sid in response: {data}"
        assert data.get("to") == TWILIO_MAGIC_NUMBER
        print(f"Test send success: sid={data.get('sid')}, to={data.get('to')}")
    
    def test_send_by_ward_id(self, admin_auth):
        """Test send by ward_id should resolve recipients from ward map"""
        headers = TestAuth.get_headers(admin_auth["token"])
        
        # First ensure ICU ward has recipients
        map_payload = {
            "ward_id": "icu",
            "recipients": [TWILIO_MAGIC_NUMBER],
            "label": "ICU Line"
        }
        requests.post(f"{BASE_URL}/api/chat/whatsapp/ward-map", json=map_payload, headers=headers)
        
        # Now test send by ward
        payload = {
            "ward_id": "icu",
            "text": "hello from ward test"
        }
        resp = requests.post(f"{BASE_URL}/api/chat/whatsapp/test", json=payload, headers=headers)
        
        # May get rate limited
        if resp.status_code == 400 and "rate" in resp.text.lower():
            pytest.skip("Twilio rate limited - acceptable")
        
        assert resp.status_code == 200, f"Ward test send failed: {resp.text}"
        data = resp.json()
        
        assert data.get("sent") == True, f"Expected sent=true: {data}"
        assert "to" in data, f"Expected 'to' in response: {data}"
        print(f"Ward test send success: sent={data.get('sent')}, to={data.get('to')}")
    
    def test_send_as_consultant(self, consultant_auth):
        """Consultant can send test messages"""
        headers = TestAuth.get_headers(consultant_auth["token"])
        payload = {
            "to": TWILIO_MAGIC_NUMBER,
            "text": "consultant test"
        }
        resp = requests.post(f"{BASE_URL}/api/chat/whatsapp/test", json=payload, headers=headers)
        
        if resp.status_code == 400 and "rate" in resp.text.lower():
            pytest.skip("Twilio rate limited - acceptable")
        
        assert resp.status_code == 200, f"Consultant test send failed: {resp.text}"
    
    def test_send_as_nurse_forbidden(self, nurse_auth):
        """Nurse should get 403 for test send"""
        headers = TestAuth.get_headers(nurse_auth["token"])
        payload = {
            "to": TWILIO_MAGIC_NUMBER,
            "text": "nurse test"
        }
        resp = requests.post(f"{BASE_URL}/api/chat/whatsapp/test", json=payload, headers=headers)
        assert resp.status_code == 403, f"Expected 403 for nurse, got {resp.status_code}: {resp.text}"


# ============================================================================
# Chat Message Fan-out Tests
# ============================================================================
class TestChatMessageFanout:
    """Test POST /api/chat/messages with WhatsApp fan-out"""
    
    def test_chat_message_includes_whatsapp_fields(self, admin_auth):
        """Chat message response should include whatsapp_sent, whatsapp_to, whatsapp_error fields"""
        headers = TestAuth.get_headers(admin_auth["token"])
        
        # Get a patient in ICU ward
        patients_resp = requests.get(f"{BASE_URL}/api/patients?ward_id=icu", headers=headers)
        patients = patients_resp.json()
        if not patients:
            pytest.skip("No ICU patients to test with")
        patient = patients[0]
        
        # Ensure ICU ward has WhatsApp recipients
        map_payload = {
            "ward_id": "icu",
            "recipients": [TWILIO_MAGIC_NUMBER],
            "label": "ICU Line"
        }
        requests.post(f"{BASE_URL}/api/chat/whatsapp/ward-map", json=map_payload, headers=headers)
        
        # Send chat message
        payload = {
            "channel_id": "neuro-dept",
            "thread_id": "icu",
            "text": "Test message for WhatsApp fan-out",
            "patient_id": patient["id"]
        }
        resp = requests.post(f"{BASE_URL}/api/chat/messages", json=payload, headers=headers)
        assert resp.status_code == 200, f"Chat message failed: {resp.text}"
        data = resp.json()
        
        # Verify WhatsApp fields are present
        assert "whatsapp_sent" in data, f"Missing whatsapp_sent field: {data}"
        assert "whatsapp_to" in data, f"Missing whatsapp_to field: {data}"
        assert "whatsapp_error" in data, f"Missing whatsapp_error field: {data}"
        
        print(f"Chat message WhatsApp: sent={data['whatsapp_sent']}, to={data['whatsapp_to']}, error={data['whatsapp_error']}")
        
        # If sent, verify to field has recipients
        if data["whatsapp_sent"]:
            assert data["whatsapp_to"], "whatsapp_to should have recipients when sent=true"
    
    def test_chat_message_audit_includes_whatsapp_metadata(self, admin_auth):
        """Audit log for chat message should include whatsapp_sent and whatsapp_to"""
        headers = TestAuth.get_headers(admin_auth["token"])
        
        # Send a chat message
        payload = {
            "channel_id": "neuro-dept",
            "thread_id": "icu",
            "text": "Audit test message"
        }
        resp = requests.post(f"{BASE_URL}/api/chat/messages", json=payload, headers=headers)
        assert resp.status_code == 200
        msg_id = resp.json()["id"]
        
        # Check audit log for this message
        audit_resp = requests.get(f"{BASE_URL}/api/audit-logs?resource_id={msg_id}&limit=1", headers=headers)
        assert audit_resp.status_code == 200
        logs = audit_resp.json()
        
        if logs:
            log = logs[0]
            metadata = log.get("metadata", {})
            assert "whatsapp_sent" in metadata, f"Audit metadata missing whatsapp_sent: {metadata}"
            print(f"Audit metadata: whatsapp_sent={metadata.get('whatsapp_sent')}, whatsapp_to={metadata.get('whatsapp_to')}")


# ============================================================================
# RBAC Tests
# ============================================================================
class TestRBAC:
    """Test RBAC for WhatsApp endpoints"""
    
    def test_nurse_cannot_access_whatsapp_config(self, nurse_auth):
        """Nurse gets 403 on /api/chat/whatsapp/config"""
        headers = TestAuth.get_headers(nurse_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/chat/whatsapp/config", headers=headers)
        assert resp.status_code == 403
    
    def test_nurse_cannot_set_ward_map(self, nurse_auth):
        """Nurse gets 403 on /api/chat/whatsapp/ward-map"""
        headers = TestAuth.get_headers(nurse_auth["token"])
        resp = requests.post(f"{BASE_URL}/api/chat/whatsapp/ward-map", json={
            "ward_id": "icu",
            "recipients": [TWILIO_MAGIC_NUMBER]
        }, headers=headers)
        assert resp.status_code == 403
    
    def test_nurse_cannot_send_test(self, nurse_auth):
        """Nurse gets 403 on /api/chat/whatsapp/test"""
        headers = TestAuth.get_headers(nurse_auth["token"])
        resp = requests.post(f"{BASE_URL}/api/chat/whatsapp/test", json={
            "to": TWILIO_MAGIC_NUMBER,
            "text": "test"
        }, headers=headers)
        assert resp.status_code == 403
    
    def test_unauthenticated_cannot_access_whatsapp_endpoints(self):
        """Unauthenticated requests get 401"""
        endpoints = [
            ("GET", f"{BASE_URL}/api/chat/whatsapp/config"),
            ("POST", f"{BASE_URL}/api/chat/whatsapp/ward-map"),
            ("POST", f"{BASE_URL}/api/chat/whatsapp/test"),
        ]
        for method, url in endpoints:
            if method == "GET":
                resp = requests.get(url)
            else:
                resp = requests.post(url, json={})
            assert resp.status_code == 401, f"Expected 401 for {method} {url}, got {resp.status_code}"


# ============================================================================
# Regression Tests
# ============================================================================
class TestRegression:
    """Regression tests for existing endpoints"""
    
    def test_auth_login(self):
        """POST /api/auth/login still works"""
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "lat": 12.9716,
            "lng": 77.5946
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert "user" in data
    
    def test_patients_list(self, admin_auth):
        """GET /api/patients still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/patients", headers=headers)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
    
    def test_vitals_list(self, admin_auth):
        """GET /api/vitals/{patient_id} still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        patients_resp = requests.get(f"{BASE_URL}/api/patients", headers=headers)
        patients = patients_resp.json()
        if patients:
            resp = requests.get(f"{BASE_URL}/api/vitals/{patients[0]['id']}", headers=headers)
            assert resp.status_code == 200
    
    def test_clinical_notes_list(self, admin_auth):
        """GET /api/clinical-notes/case/{case_id} still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        patients_resp = requests.get(f"{BASE_URL}/api/patients", headers=headers)
        patients = patients_resp.json()
        if patients:
            resp = requests.get(f"{BASE_URL}/api/clinical-notes/case/{patients[0]['id']}", headers=headers)
            assert resp.status_code == 200
    
    def test_wards_list(self, admin_auth):
        """GET /api/wards still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/wards", headers=headers)
        assert resp.status_code == 200
        wards = resp.json()
        assert isinstance(wards, list)
        assert len(wards) > 0
    
    def test_abbreviations_list(self, admin_auth):
        """GET /api/abbreviations still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/abbreviations", headers=headers)
        assert resp.status_code == 200
        abbrs = resp.json()
        assert len(abbrs) > 600  # Should have 670+ neuro abbreviations
    
    def test_handover_generate(self, admin_auth):
        """GET /api/handover/generate/{ward_id} still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/handover/generate/icu", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "ward_id" in data
        assert "timeline" in data
    
    def test_offline_sync(self, admin_auth):
        """POST /api/sync/offline-cache still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        patients_resp = requests.get(f"{BASE_URL}/api/patients", headers=headers)
        patients = patients_resp.json()
        if not patients:
            pytest.skip("No patients for offline sync test")
        
        payload = {
            "actions": [{
                "local_id": "test-local-1",
                "timestamp": "2026-01-15T10:00:00Z",
                "action": "ADD_VITALS",
                "payload": {
                    "patient_id": patients[0]["id"],
                    "hr": 72,
                    "bp_sys": 120,
                    "bp_dia": 80
                }
            }]
        }
        resp = requests.post(f"{BASE_URL}/api/sync/offline-cache", json=payload, headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "batch_id" in data
        assert "results" in data
    
    def test_audit_logs_list(self, admin_auth):
        """GET /api/audit-logs still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/audit-logs?limit=10", headers=headers)
        assert resp.status_code == 200
        logs = resp.json()
        assert isinstance(logs, list)
    
    def test_audit_logs_verify(self, admin_auth):
        """GET /api/audit-logs/verify still works and chain is intact"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/audit-logs/verify", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["integrity_ok"] == True
        assert data["broken_count"] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
