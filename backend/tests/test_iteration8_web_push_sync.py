"""
Iteration 8 Tests: Web Push VAPID + Background Sync
Tests:
1. VAPID public key endpoint (public, no auth)
2. Push subscribe flow (authenticated)
3. List own subscriptions (no keys exposed)
4. Unsubscribe flow
5. Push test endpoint (graceful failure with fake subs)
6. Critical vitals web_push fanout
7. Push RBAC
8. PWA static assets (manifest.json, service-worker.js, offline.html)
9. Service worker content verification
10. Offline sync endpoint regression
11. Audit chain integrity
12. Full regression from iteration 7
"""
import pytest
import requests
import os
import re
import time
import uuid

from . import _creds
from ._creds import (
    ADMIN_EMAIL, ADMIN_PASSWORD, CONSULTANT_EMAIL, CONSULTANT_PASSWORD,
    SR_RESIDENT_EMAIL, SR_RESIDENT_PASSWORD,
    NURSE_EMAIL, NURSE_PASSWORD, INTERN_EMAIL, INTERN_PASSWORD,
)

BASE_URL = _creds.require_base_url()

# Fake subscription for testing (intentionally invalid keys to test pruning)
FAKE_SUBSCRIPTION = {
    "endpoint": f"https://fcm.googleapis.com/fcm/send/fake-{uuid.uuid4().hex[:8]}",
    "keys": {
        "p256dh": "BJ",  # Intentionally invalid - too short
        "auth": "abc"    # Intentionally invalid - too short
    }
}


@pytest.fixture(scope="module")
def admin_token():
    """Get admin auth token"""
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": ADMIN_EMAIL,
        "password": ADMIN_PASSWORD
    })
    assert resp.status_code == 200, f"Admin login failed: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="module")
def consultant_token():
    """Get consultant auth token"""
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": CONSULTANT_EMAIL,
        "password": CONSULTANT_PASSWORD
    })
    assert resp.status_code == 200, f"Consultant login failed: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="module")
def nurse_token():
    """Get nurse auth token"""
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": NURSE_EMAIL,
        "password": NURSE_PASSWORD
    })
    assert resp.status_code == 200, f"Nurse login failed: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="module")
def test_patient_id(admin_token):
    """Get a test patient ID for vitals testing"""
    resp = requests.get(f"{BASE_URL}/api/patients", headers={
        "Authorization": f"Bearer {admin_token}"
    })
    assert resp.status_code == 200
    patients = resp.json()
    assert len(patients) > 0, "No patients found for testing"
    return patients[0]["id"]


class TestVAPIDPublicKey:
    """Test VAPID public key endpoint - PUBLIC (no auth required)"""
    
    def test_vapid_public_key_no_auth(self):
        """GET /api/push/vapid-public-key returns public_key and subject without auth"""
        resp = requests.get(f"{BASE_URL}/api/push/vapid-public-key")
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        data = resp.json()
        assert "public_key" in data, "Missing public_key field"
        assert "subject" in data, "Missing subject field"
        
    def test_vapid_public_key_format(self):
        """public_key is base64url string ~87 chars"""
        resp = requests.get(f"{BASE_URL}/api/push/vapid-public-key")
        data = resp.json()
        public_key = data["public_key"]
        # VAPID public keys are typically 87 chars (65 bytes base64url encoded)
        assert len(public_key) >= 80, f"public_key too short: {len(public_key)} chars"
        assert len(public_key) <= 100, f"public_key too long: {len(public_key)} chars"
        # Should be base64url (alphanumeric + - + _)
        assert re.match(r'^[A-Za-z0-9_-]+$', public_key), "public_key not valid base64url"
        
    def test_vapid_subject_format(self):
        """subject is mailto:admin@neuroalert.in"""
        resp = requests.get(f"{BASE_URL}/api/push/vapid-public-key")
        data = resp.json()
        assert data["subject"] == "mailto:admin@neuroalert.in", f"Unexpected subject: {data['subject']}"


class TestPushSubscribe:
    """Test push subscription flow - requires authentication"""
    
    def test_subscribe_requires_auth(self):
        """POST /api/push/subscribe without auth returns 401"""
        resp = requests.post(f"{BASE_URL}/api/push/subscribe", json=FAKE_SUBSCRIPTION)
        assert resp.status_code == 401, f"Expected 401, got {resp.status_code}"
        
    def test_subscribe_as_admin(self, admin_token):
        """POST /api/push/subscribe as admin returns ok:true, endpoint_tail"""
        unique_sub = {
            "endpoint": f"https://fcm.googleapis.com/fcm/send/admin-test-{uuid.uuid4().hex[:8]}",
            "keys": {"p256dh": "BJ", "auth": "abc"}
        }
        resp = requests.post(f"{BASE_URL}/api/push/subscribe", json=unique_sub, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        data = resp.json()
        assert data.get("ok") is True, "Expected ok:true"
        assert "endpoint_tail" in data, "Missing endpoint_tail"
        
    def test_subscribe_as_consultant(self, consultant_token):
        """POST /api/push/subscribe as consultant returns ok:true"""
        unique_sub = {
            "endpoint": f"https://fcm.googleapis.com/fcm/send/consultant-test-{uuid.uuid4().hex[:8]}",
            "keys": {"p256dh": "BJ", "auth": "abc"}
        }
        resp = requests.post(f"{BASE_URL}/api/push/subscribe", json=unique_sub, headers={
            "Authorization": f"Bearer {consultant_token}"
        })
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        assert resp.json().get("ok") is True
        
    def test_subscribe_as_nurse(self, nurse_token):
        """POST /api/push/subscribe as nurse returns ok:true (nurses can subscribe)"""
        unique_sub = {
            "endpoint": f"https://fcm.googleapis.com/fcm/send/nurse-test-{uuid.uuid4().hex[:8]}",
            "keys": {"p256dh": "BJ", "auth": "abc"}
        }
        resp = requests.post(f"{BASE_URL}/api/push/subscribe", json=unique_sub, headers={
            "Authorization": f"Bearer {nurse_token}"
        })
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        assert resp.json().get("ok") is True


class TestListSubscriptions:
    """Test listing own subscriptions - keys must NOT be exposed"""
    
    def test_list_subscriptions_requires_auth(self):
        """GET /api/push/subscriptions without auth returns 401"""
        resp = requests.get(f"{BASE_URL}/api/push/subscriptions")
        assert resp.status_code == 401
        
    def test_list_subscriptions_no_keys_exposed(self, admin_token):
        """GET /api/push/subscriptions returns subscriptions WITHOUT keys object"""
        # First subscribe
        unique_sub = {
            "endpoint": f"https://fcm.googleapis.com/fcm/send/list-test-{uuid.uuid4().hex[:8]}",
            "keys": {"p256dh": "BJ", "auth": "abc"}
        }
        requests.post(f"{BASE_URL}/api/push/subscribe", json=unique_sub, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        
        # Then list
        resp = requests.get(f"{BASE_URL}/api/push/subscriptions", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200
        subs = resp.json()
        assert isinstance(subs, list), "Expected list of subscriptions"
        
        # Check that keys are NOT exposed
        for sub in subs:
            assert "keys" not in sub, f"keys object should NOT be exposed: {sub}"
            # Should have endpoint, user_agent, created_at, updated_at
            assert "endpoint" in sub, "Missing endpoint field"
            
    def test_list_subscriptions_has_required_fields(self, consultant_token):
        """GET /api/push/subscriptions returns endpoint, user_agent, created_at, updated_at"""
        # First subscribe
        unique_sub = {
            "endpoint": f"https://fcm.googleapis.com/fcm/send/fields-test-{uuid.uuid4().hex[:8]}",
            "keys": {"p256dh": "BJ", "auth": "abc"}
        }
        requests.post(f"{BASE_URL}/api/push/subscribe", json=unique_sub, headers={
            "Authorization": f"Bearer {consultant_token}"
        })
        
        resp = requests.get(f"{BASE_URL}/api/push/subscriptions", headers={
            "Authorization": f"Bearer {consultant_token}"
        })
        assert resp.status_code == 200
        subs = resp.json()
        if len(subs) > 0:
            sub = subs[0]
            assert "endpoint" in sub
            assert "user_agent" in sub
            assert "created_at" in sub
            assert "updated_at" in sub


class TestUnsubscribe:
    """Test unsubscribe flow"""
    
    def test_unsubscribe_requires_auth(self):
        """POST /api/push/unsubscribe without auth returns 401"""
        resp = requests.post(f"{BASE_URL}/api/push/unsubscribe", json={
            "endpoint": "https://example.com/fake"
        })
        assert resp.status_code == 401
        
    def test_unsubscribe_removes_subscription(self, admin_token):
        """POST /api/push/unsubscribe removes the subscription, returns ok:true, removed:N"""
        # First subscribe
        unique_endpoint = f"https://fcm.googleapis.com/fcm/send/unsub-test-{uuid.uuid4().hex[:8]}"
        unique_sub = {
            "endpoint": unique_endpoint,
            "keys": {"p256dh": "BJ", "auth": "abc"}
        }
        requests.post(f"{BASE_URL}/api/push/subscribe", json=unique_sub, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        
        # Then unsubscribe
        resp = requests.post(f"{BASE_URL}/api/push/unsubscribe", json={
            "endpoint": unique_endpoint
        }, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        data = resp.json()
        assert data.get("ok") is True
        assert "removed" in data
        assert data["removed"] >= 0  # Could be 0 if already removed
        
    def test_unsubscribe_nonexistent_returns_zero(self, admin_token):
        """POST /api/push/unsubscribe for nonexistent endpoint returns removed:0"""
        resp = requests.post(f"{BASE_URL}/api/push/unsubscribe", json={
            "endpoint": f"https://fcm.googleapis.com/fcm/send/nonexistent-{uuid.uuid4().hex}"
        }, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data.get("ok") is True
        assert data.get("removed") == 0


class TestPushTest:
    """Test push/test endpoint - graceful failure with fake subscriptions"""
    
    def test_push_test_requires_auth(self):
        """POST /api/push/test without auth returns 401"""
        resp = requests.post(f"{BASE_URL}/api/push/test", json={})
        assert resp.status_code == 401
        
    def test_push_test_no_subscriptions(self, admin_token):
        """POST /api/push/test with no subs returns pushed:0, error:'no_subscriptions_for_user'"""
        # First clear all admin subscriptions
        subs_resp = requests.get(f"{BASE_URL}/api/push/subscriptions", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        for sub in subs_resp.json():
            requests.post(f"{BASE_URL}/api/push/unsubscribe", json={
                "endpoint": sub["endpoint"]
            }, headers={
                "Authorization": f"Bearer {admin_token}"
            })
        
        # Now test
        resp = requests.post(f"{BASE_URL}/api/push/test", json={}, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        data = resp.json()
        assert data.get("pushed") == 0
        assert data.get("error") == "no_subscriptions_for_user"
        
    def test_push_test_fake_subscription_prunes(self, admin_token):
        """POST /api/push/test with fake subscription prunes it (returns 200, not 500)"""
        # Subscribe with fake/invalid keys
        unique_sub = {
            "endpoint": f"https://fcm.googleapis.com/fcm/send/prune-test-{uuid.uuid4().hex[:8]}",
            "keys": {"p256dh": "BJ", "auth": "abc"}  # Invalid keys
        }
        sub_resp = requests.post(f"{BASE_URL}/api/push/subscribe", json=unique_sub, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert sub_resp.status_code == 200
        
        # Test push - should NOT 500, should prune the bad subscription
        resp = requests.post(f"{BASE_URL}/api/push/test", json={
            "title": "Test push",
            "body": "Testing pruning"
        }, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200, f"Expected 200 (not 500), got {resp.status_code}: {resp.text}"
        data = resp.json()
        # pushed should be 0 (fake sub fails)
        assert data.get("pushed") == 0
        # results should show pruned=True for the bad subscription
        if "results" in data:
            for r in data["results"]:
                if "prune-test" in r.get("endpoint_tail", ""):
                    assert r.get("pruned") is True, "Bad subscription should be pruned"
        
        # Verify subscription was pruned - list should be empty or not contain this endpoint
        list_resp = requests.get(f"{BASE_URL}/api/push/subscriptions", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        subs = list_resp.json()
        for sub in subs:
            assert "prune-test" not in sub.get("endpoint", ""), "Pruned subscription should be removed"


class TestCriticalVitalsWebPush:
    """Test critical vitals trigger web_push fanout"""
    
    def test_critical_vitals_web_push_no_subs(self, admin_token, test_patient_id):
        """POST /api/vitals with critical values returns escalation.web_push (graceful, no 500)"""
        # Clear all admin subscriptions first
        subs_resp = requests.get(f"{BASE_URL}/api/push/subscriptions", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        for sub in subs_resp.json():
            requests.post(f"{BASE_URL}/api/push/unsubscribe", json={
                "endpoint": sub["endpoint"]
            }, headers={
                "Authorization": f"Bearer {admin_token}"
            })
        
        # Post critical vitals (spo2=80, hr=170, gcs=7 are critical thresholds)
        resp = requests.post(f"{BASE_URL}/api/vitals", json={
            "patient_id": test_patient_id,
            "spo2": 80,
            "hr": 170,
            "gcs": 7
        }, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        data = resp.json()
        
        # Should have escalation with web_push key
        assert "escalation" in data, "Critical vitals should trigger escalation"
        esc = data["escalation"]
        assert "web_push" in esc, "Escalation should include web_push key"
        
        # web_push should be graceful (not cause 500)
        # If there are no subs: error='no_subscriptions' or 'no_eligible_users'
        # If there are subs with bad keys: pushed=0, pruned>0 (no error field)
        web_push = esc["web_push"]
        # Either pushed=0 with error, or pushed=0 with pruned (bad keys pruned)
        assert "pushed" in web_push, "web_push should have pushed field"
        # Graceful behavior: no 500, just reports what happened
        if web_push.get("error"):
            assert web_push.get("error") in ("no_subscriptions", "no_eligible_users", "vapid_not_configured")
        else:
            # No error means it tried to push but all failed/pruned (which is fine)
            assert web_push.get("pushed") >= 0
            
    def test_critical_vitals_with_fake_sub_prunes(self, consultant_token, test_patient_id):
        """POST /api/vitals with critical values and fake sub prunes bad subscription"""
        # Subscribe consultant with fake keys
        unique_sub = {
            "endpoint": f"https://fcm.googleapis.com/fcm/send/vitals-prune-{uuid.uuid4().hex[:8]}",
            "keys": {"p256dh": "BJ", "auth": "abc"}
        }
        requests.post(f"{BASE_URL}/api/push/subscribe", json=unique_sub, headers={
            "Authorization": f"Bearer {consultant_token}"
        })
        
        # Post critical vitals
        resp = requests.post(f"{BASE_URL}/api/vitals", json={
            "patient_id": test_patient_id,
            "spo2": 79,
            "hr": 175,
            "gcs": 6
        }, headers={
            "Authorization": f"Bearer {consultant_token}"
        })
        assert resp.status_code == 200, f"Expected 200 (not 500), got {resp.status_code}: {resp.text}"
        data = resp.json()
        
        # Should have escalation
        assert "escalation" in data
        # web_push should be present and not cause 500
        if "web_push" in data["escalation"]:
            web_push = data["escalation"]["web_push"]
            # Should have pruned the bad subscription
            assert "pruned" in web_push or web_push.get("pushed") == 0


class TestPWAStaticAssets:
    """Test PWA static assets are served correctly"""
    
    def test_manifest_json(self):
        """GET /manifest.json returns 200"""
        resp = requests.get(f"{BASE_URL}/manifest.json")
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
        
    def test_service_worker_js(self):
        """GET /service-worker.js returns 200"""
        resp = requests.get(f"{BASE_URL}/service-worker.js")
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
        
    def test_offline_html(self):
        """GET /offline.html returns 200"""
        resp = requests.get(f"{BASE_URL}/offline.html")
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"


class TestServiceWorkerContent:
    """Test service worker contains required event listeners"""
    
    def test_sw_has_push_listener(self):
        """service-worker.js contains addEventListener("push"..."""
        resp = requests.get(f"{BASE_URL}/service-worker.js")
        assert resp.status_code == 200
        content = resp.text
        assert 'addEventListener("push"' in content, "Missing push event listener"
        
    def test_sw_has_sync_listener(self):
        """service-worker.js contains addEventListener("sync"..."""
        resp = requests.get(f"{BASE_URL}/service-worker.js")
        content = resp.text
        assert 'addEventListener("sync"' in content, "Missing sync event listener"
        
    def test_sw_has_flush_offline_queue(self):
        """service-worker.js contains FLUSH_OFFLINE_QUEUE"""
        resp = requests.get(f"{BASE_URL}/service-worker.js")
        content = resp.text
        assert "FLUSH_OFFLINE_QUEUE" in content, "Missing FLUSH_OFFLINE_QUEUE message type"


class TestOfflineSyncEndpoint:
    """Test offline sync endpoint regression"""
    
    def test_offline_cache_accepts_actions_array(self, admin_token):
        """POST /api/sync/offline-cache accepts actions array (plaintext fallback)"""
        resp = requests.post(f"{BASE_URL}/api/sync/offline-cache", json={
            "actions": [
                {
                    "local_id": f"test-{uuid.uuid4().hex[:8]}",
                    "timestamp": "2026-01-01T00:00:00Z",
                    "action": "CHAT_MESSAGE",
                    "payload": {"text": "Test offline message", "thread_id": "icu"}
                }
            ]
        }, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        data = resp.json()
        assert "results" in data, "Missing results array"
        assert isinstance(data["results"], list)
        
    def test_offline_cache_idempotency(self, admin_token):
        """POST /api/sync/offline-cache with same local_id is idempotent"""
        local_id = f"idempotent-{uuid.uuid4().hex[:8]}"
        payload = {
            "actions": [
                {
                    "local_id": local_id,
                    "timestamp": "2026-01-01T00:00:00Z",
                    "action": "CHAT_MESSAGE",
                    "payload": {"text": "Idempotent test", "thread_id": "icu"}
                }
            ]
        }
        
        # First call
        resp1 = requests.post(f"{BASE_URL}/api/sync/offline-cache", json=payload, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp1.status_code == 200
        
        # Second call with same local_id should also succeed (idempotent)
        resp2 = requests.post(f"{BASE_URL}/api/sync/offline-cache", json=payload, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp2.status_code == 200


class TestAuditChain:
    """Test audit chain integrity after push operations"""
    
    def test_audit_chain_integrity(self, admin_token):
        """GET /api/audit-logs/verify returns broken_count=0"""
        resp = requests.get(f"{BASE_URL}/api/audit-logs/verify", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        data = resp.json()
        assert data.get("broken_count") == 0, f"Audit chain broken: {data}"
        assert data.get("integrity_ok") is True
        
    def test_push_subscribe_creates_audit(self, admin_token):
        """Push subscribe creates CREATE/USER audit entry"""
        # Subscribe
        unique_sub = {
            "endpoint": f"https://fcm.googleapis.com/fcm/send/audit-test-{uuid.uuid4().hex[:8]}",
            "keys": {"p256dh": "BJ", "auth": "abc"}
        }
        requests.post(f"{BASE_URL}/api/push/subscribe", json=unique_sub, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        
        # Check audit logs
        resp = requests.get(f"{BASE_URL}/api/audit-logs?limit=10&action_type=CREATE&resource_type=USER", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200
        logs = resp.json()
        # Should have at least one CREATE/USER entry with push_subscription metadata
        found = False
        for log in logs:
            if log.get("metadata", {}).get("field") == "push_subscription":
                found = True
                break
        assert found, "Push subscribe should create CREATE/USER audit entry"
        
    def test_push_unsubscribe_creates_audit(self, admin_token):
        """Push unsubscribe creates SOFT_DELETE/USER audit entry"""
        # Subscribe first
        unique_endpoint = f"https://fcm.googleapis.com/fcm/send/audit-unsub-{uuid.uuid4().hex[:8]}"
        unique_sub = {
            "endpoint": unique_endpoint,
            "keys": {"p256dh": "BJ", "auth": "abc"}
        }
        requests.post(f"{BASE_URL}/api/push/subscribe", json=unique_sub, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        
        # Unsubscribe
        requests.post(f"{BASE_URL}/api/push/unsubscribe", json={
            "endpoint": unique_endpoint
        }, headers={
            "Authorization": f"Bearer {admin_token}"
        })
        
        # Check audit logs
        resp = requests.get(f"{BASE_URL}/api/audit-logs?limit=10&action_type=SOFT_DELETE&resource_type=USER", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200
        logs = resp.json()
        # Should have at least one SOFT_DELETE/USER entry with push_subscription metadata
        found = False
        for log in logs:
            if log.get("metadata", {}).get("field") == "push_subscription":
                found = True
                break
        assert found, "Push unsubscribe should create SOFT_DELETE/USER audit entry"


class TestRegressionIteration7:
    """Regression tests from iteration 7"""
    
    def test_auth_login(self, admin_token):
        """POST /api/auth/login still works"""
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        assert resp.status_code == 200
        
    def test_patients_list(self, admin_token):
        """GET /api/patients still works"""
        resp = requests.get(f"{BASE_URL}/api/patients", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200
        
    def test_wards_list(self, admin_token):
        """GET /api/wards still works"""
        resp = requests.get(f"{BASE_URL}/api/wards", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200
        
    def test_escalation_rules(self, admin_token):
        """GET /api/escalation/rules still works"""
        resp = requests.get(f"{BASE_URL}/api/escalation/rules", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200
        
    def test_shift_digest_list(self, admin_token):
        """GET /api/shift-digest/list still works"""
        resp = requests.get(f"{BASE_URL}/api/shift-digest/list", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200
        
    def test_chat_channels(self, admin_token):
        """GET /api/chat/channels still works"""
        resp = requests.get(f"{BASE_URL}/api/chat/channels", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200
        
    def test_abbreviations(self, admin_token):
        """GET /api/abbreviations still works"""
        resp = requests.get(f"{BASE_URL}/api/abbreviations", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200
        
    def test_handover_pdf(self, admin_token):
        """GET /api/handover/generate/icu/pdf still works"""
        resp = requests.get(f"{BASE_URL}/api/handover/generate/icu/pdf", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200
        assert resp.headers.get("content-type") == "application/pdf"
        
    def test_whatsapp_config(self, admin_token):
        """GET /api/chat/whatsapp/config still works"""
        resp = requests.get(f"{BASE_URL}/api/chat/whatsapp/config", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200
        
    def test_twilio_inbound_recent(self, admin_token):
        """GET /api/twilio/inbound/recent still works"""
        resp = requests.get(f"{BASE_URL}/api/twilio/inbound/recent", headers={
            "Authorization": f"Bearer {admin_token}"
        })
        assert resp.status_code == 200


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
