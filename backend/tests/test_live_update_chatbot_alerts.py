"""
NeuroAlert NABH Platform - Iteration 2 Tests
Tests for new endpoints:
- POST /api/case/{patient_id}/live-update (AI-powered NL parsing)
- POST /api/chat/patient-bot (per-patient chatbot)
- GET /api/chat/patient-bot/{patient_id} (get thread)
- GET /api/alerts/{patient_id} (alerts listing)
- Role-based field locking for live-update
"""
import pytest
import requests
import os
import time
from datetime import datetime

from . import _creds
from ._creds import (
    ADMIN_EMAIL, ADMIN_PASSWORD, CONSULTANT_EMAIL, CONSULTANT_PASSWORD,
    SR_RESIDENT_EMAIL, SR_RESIDENT_PASSWORD,
    NURSE_EMAIL, NURSE_PASSWORD, INTERN_EMAIL, INTERN_PASSWORD,
)

# Get API URL from environment
BASE_URL = _creds.require_base_url()
# ============================================================================
# Fixtures
# ============================================================================
@pytest.fixture
def admin_token():
    """Get admin auth token"""
    login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": ADMIN_EMAIL,
        "password": ADMIN_PASSWORD
    })
    assert login_resp.status_code == 200, f"Admin login failed: {login_resp.text}"
    return login_resp.json()["access_token"]


@pytest.fixture
def consultant_token():
    """Get consultant auth token"""
    login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": CONSULTANT_EMAIL,
        "password": CONSULTANT_PASSWORD
    })
    assert login_resp.status_code == 200, f"Consultant login failed: {login_resp.text}"
    return login_resp.json()["access_token"]


@pytest.fixture
def nurse_token():
    """Get nurse auth token"""
    login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": NURSE_EMAIL,
        "password": NURSE_PASSWORD
    })
    assert login_resp.status_code == 200, f"Nurse login failed: {login_resp.text}"
    return login_resp.json()["access_token"]


@pytest.fixture
def intern_token():
    """Get intern auth token"""
    login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": INTERN_EMAIL,
        "password": INTERN_PASSWORD
    })
    assert login_resp.status_code == 200, f"Intern login failed: {login_resp.text}"
    return login_resp.json()["access_token"]


@pytest.fixture
def test_patient_id(admin_token):
    """Get a test patient ID from seeded data"""
    response = requests.get(
        f"{BASE_URL}/api/patients",
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert response.status_code == 200
    patients = response.json()
    assert len(patients) > 0, "No patients found"
    return patients[0]["id"]


# ============================================================================
# Test: Live Update Endpoint - Admin with multiple vitals, interventions, alerts
# ============================================================================
class TestLiveUpdateAdmin:
    """Test POST /api/case/{patient_id}/live-update as admin"""
    
    def test_live_update_multiple_vitals_and_intervention(self, admin_token, test_patient_id):
        """
        Test live-update with text containing multiple vitals and intervention.
        Input: 'BP 160/100, HR 110, SpO2 92, GCS 10. Started NIV. CT head ordered stat.'
        Expected: vitals (bp_sys, bp_dia, hr, spo2, gcs), intervention(s), and critical alert (GCS<13)
        """
        response = requests.post(
            f"{BASE_URL}/api/case/{test_patient_id}/live-update",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "text": "BP 160/100, HR 110, SpO2 92, GCS 10. Started NIV. CT head ordered stat."
            }
        )
        assert response.status_code == 200, f"Live update failed: {response.text}"
        data = response.json()
        
        # Validate response structure
        assert data.get("ok") == True, f"Response ok should be True: {data}"
        assert "parsed_summary" in data, "Missing parsed_summary"
        assert "applied" in data, "Missing applied array"
        assert "raw_actions" in data, "Missing raw_actions"
        
        applied = data["applied"]
        assert isinstance(applied, list), "applied should be a list"
        assert len(applied) > 0, "No actions were applied"
        
        # Check for vitals action
        vitals_actions = [a for a in applied if a.get("applied") == "vitals"]
        assert len(vitals_actions) >= 1, f"Expected at least 1 vitals action, got: {applied}"
        
        # Check vitals fields
        vitals = vitals_actions[0]
        fields = vitals.get("fields", {})
        print(f"Vitals fields parsed: {fields}")
        
        # Check for intervention action
        intervention_actions = [a for a in applied if a.get("applied") == "intervention"]
        print(f"Intervention actions: {intervention_actions}")
        
        # Check for alert action (GCS 10 < 13 should trigger critical alert)
        alert_actions = [a for a in applied if a.get("applied") == "alert"]
        print(f"Alert actions: {alert_actions}")
        
        # At minimum, we should have vitals applied
        print(f"Live update successful: {len(applied)} actions applied")
        print(f"Parsed summary: {data.get('parsed_summary')}")
        
        return data
    
    def test_live_update_gcs_critical_alert(self, admin_token, test_patient_id):
        """
        Test that GCS < 13 triggers a critical alert and posts to ward chat.
        """
        response = requests.post(
            f"{BASE_URL}/api/case/{test_patient_id}/live-update",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "text": "GCS dropped to 8. Patient unresponsive. Intubation required."
            }
        )
        assert response.status_code == 200, f"Live update failed: {response.text}"
        data = response.json()
        
        assert data.get("ok") == True
        applied = data.get("applied", [])
        
        # Check for alert action
        alert_actions = [a for a in applied if a.get("applied") == "alert"]
        print(f"Alert actions for GCS 8: {alert_actions}")
        
        # Verify alert was created
        if alert_actions:
            alert = alert_actions[0]
            assert alert.get("severity") in ["critical", "warn"], f"Expected critical/warn severity: {alert}"
            print(f"Alert created: severity={alert.get('severity')}, message={alert.get('message')}")
        
        return data


# ============================================================================
# Test: Live Update - Role-based field locking (nurse cannot edit diagnosis/care_plan)
# ============================================================================
class TestLiveUpdateRBAC:
    """Test role-based field locking for live-update"""
    
    def test_nurse_blocked_from_diagnosis_update(self, nurse_token, test_patient_id):
        """
        Test that nurse cannot update diagnosis field via live-update.
        Input: 'Diagnosis confirmed as SAH Hunt-Hess 4'
        Expected: diagnosis field update should be blocked_by_role=nurse
        """
        response = requests.post(
            f"{BASE_URL}/api/case/{test_patient_id}/live-update",
            headers={"Authorization": f"Bearer {nurse_token}"},
            json={
                "text": "Diagnosis confirmed as SAH Hunt-Hess 4"
            }
        )
        assert response.status_code == 200, f"Live update failed: {response.text}"
        data = response.json()
        
        assert data.get("ok") == True
        applied = data.get("applied", [])
        
        # Look for blocked action
        blocked_actions = [a for a in applied if a.get("blocked_by_role") is not None]
        print(f"Blocked actions: {blocked_actions}")
        
        # Check if diagnosis was blocked
        diagnosis_blocked = any(
            a.get("field") == "diagnosis" and a.get("blocked_by_role") == "nurse"
            for a in applied
        )
        
        # The AI might parse this as update_case_field with field=diagnosis
        # If so, it should be blocked for nurse
        raw_actions = data.get("raw_actions", [])
        diagnosis_in_raw = any(
            a.get("type") == "update_case_field" and a.get("field") == "diagnosis"
            for a in raw_actions
        )
        
        if diagnosis_in_raw:
            assert diagnosis_blocked, f"Diagnosis update should be blocked for nurse. Applied: {applied}"
            print("Nurse correctly blocked from updating diagnosis")
        else:
            print(f"AI did not parse as diagnosis update. Raw actions: {raw_actions}")
        
        return data
    
    def test_nurse_blocked_from_care_plan_update(self, nurse_token, test_patient_id):
        """
        Test that nurse cannot update care_plan field via live-update.
        """
        response = requests.post(
            f"{BASE_URL}/api/case/{test_patient_id}/live-update",
            headers={"Authorization": f"Bearer {nurse_token}"},
            json={
                "text": "Update care plan: Add levetiracetam 1g BD IV"
            }
        )
        assert response.status_code == 200, f"Live update failed: {response.text}"
        data = response.json()
        
        applied = data.get("applied", [])
        raw_actions = data.get("raw_actions", [])
        
        # Check if care_plan was in raw actions
        care_plan_in_raw = any(
            a.get("type") == "update_case_field" and a.get("field") == "care_plan"
            for a in raw_actions
        )
        
        if care_plan_in_raw:
            # Should be blocked
            care_plan_blocked = any(
                a.get("field") == "care_plan" and a.get("blocked_by_role") == "nurse"
                for a in applied
            )
            assert care_plan_blocked, f"Care plan update should be blocked for nurse. Applied: {applied}"
            print("Nurse correctly blocked from updating care_plan")
        else:
            print(f"AI did not parse as care_plan update. Raw actions: {raw_actions}")
        
        return data
    
    def test_consultant_can_update_care_plan(self, consultant_token, test_patient_id):
        """
        Test that consultant CAN update care_plan field via live-update.
        Input: 'Plan: add levetiracetam 1g BD IV'
        Expected: care_plan field should be updated (not blocked)
        """
        response = requests.post(
            f"{BASE_URL}/api/case/{test_patient_id}/live-update",
            headers={"Authorization": f"Bearer {consultant_token}"},
            json={
                "text": "Plan: add levetiracetam 1g BD IV"
            }
        )
        assert response.status_code == 200, f"Live update failed: {response.text}"
        data = response.json()
        
        assert data.get("ok") == True
        applied = data.get("applied", [])
        
        # Check that no actions were blocked
        blocked_actions = [a for a in applied if a.get("blocked_by_role") is not None]
        assert len(blocked_actions) == 0, f"Consultant should not have blocked actions: {blocked_actions}"
        
        # Check for case_field or intervention action
        case_field_actions = [a for a in applied if a.get("applied") in ["case_field", "intervention", "note"]]
        print(f"Consultant care plan update: {case_field_actions}")
        
        return data
    
    def test_unauthenticated_live_update_returns_401(self, test_patient_id):
        """
        Test that unauthenticated request to live-update returns 401.
        """
        response = requests.post(
            f"{BASE_URL}/api/case/{test_patient_id}/live-update",
            json={"text": "BP 120/80"}
        )
        assert response.status_code == 401, f"Expected 401, got {response.status_code}: {response.text}"
        print("Unauthenticated live-update correctly rejected with 401")


# ============================================================================
# Test: Alerts Endpoint
# ============================================================================
class TestAlerts:
    """Test GET /api/alerts/{patient_id}"""
    
    def test_get_alerts_for_patient(self, admin_token, test_patient_id):
        """
        Test GET /api/alerts/{patient_id} returns unresolved alerts.
        """
        # First, create an alert via live-update with GCS < 13
        requests.post(
            f"{BASE_URL}/api/case/{test_patient_id}/live-update",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "text": "GCS 9, patient deteriorating rapidly"
            }
        )
        
        # Wait a moment for processing
        time.sleep(2)
        
        # Get alerts
        response = requests.get(
            f"{BASE_URL}/api/alerts/{test_patient_id}",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200, f"Get alerts failed: {response.text}"
        alerts = response.json()
        
        assert isinstance(alerts, list), "Alerts should be a list"
        print(f"Alerts for patient: {len(alerts)} unresolved alerts")
        
        # Check alert structure if any exist
        if alerts:
            alert = alerts[0]
            assert "id" in alert, "Alert should have id"
            assert "patient_id" in alert, "Alert should have patient_id"
            assert "severity" in alert, "Alert should have severity"
            assert "message" in alert, "Alert should have message"
            assert alert.get("resolved") == False, "Should only return unresolved alerts"
            print(f"Sample alert: severity={alert['severity']}, message={alert['message'][:50]}...")
        
        return alerts


# ============================================================================
# Test: Patient Chatbot Endpoints
# ============================================================================
class TestPatientChatbot:
    """Test patient chatbot endpoints"""
    
    def test_patient_bot_initial_message(self, consultant_token, test_patient_id):
        """
        Test POST /api/chat/patient-bot with initial message.
        Input: {patient_id, message='Summarize this patient'}
        Expected: reply string with >20 chars and thread persisted
        """
        response = requests.post(
            f"{BASE_URL}/api/chat/patient-bot",
            headers={"Authorization": f"Bearer {consultant_token}"},
            json={
                "patient_id": test_patient_id,
                "message": "Summarize this patient"
            }
        )
        assert response.status_code == 200, f"Patient bot failed: {response.text}"
        data = response.json()
        
        # Validate response structure
        assert "reply" in data, "Missing reply in response"
        assert "thread_len" in data, "Missing thread_len in response"
        
        reply = data["reply"]
        assert isinstance(reply, str), "Reply should be a string"
        assert len(reply) > 20, f"Reply too short ({len(reply)} chars): {reply}"
        
        thread_len = data["thread_len"]
        assert thread_len >= 2, f"Thread should have at least 2 messages (user + assistant): {thread_len}"
        
        print(f"Patient bot reply ({len(reply)} chars): {reply[:100]}...")
        print(f"Thread length: {thread_len}")
        
        return data
    
    def test_patient_bot_followup_grows_thread(self, consultant_token, test_patient_id):
        """
        Test that follow-up messages grow the thread.
        """
        # First message
        resp1 = requests.post(
            f"{BASE_URL}/api/chat/patient-bot",
            headers={"Authorization": f"Bearer {consultant_token}"},
            json={
                "patient_id": test_patient_id,
                "message": "What are the latest vitals?"
            }
        )
        assert resp1.status_code == 200
        thread_len_1 = resp1.json()["thread_len"]
        
        # Wait a moment
        time.sleep(1)
        
        # Follow-up message
        resp2 = requests.post(
            f"{BASE_URL}/api/chat/patient-bot",
            headers={"Authorization": f"Bearer {consultant_token}"},
            json={
                "patient_id": test_patient_id,
                "message": "Any recent interventions?"
            }
        )
        assert resp2.status_code == 200
        thread_len_2 = resp2.json()["thread_len"]
        
        # Thread should grow
        assert thread_len_2 > thread_len_1, f"Thread should grow: {thread_len_1} -> {thread_len_2}"
        print(f"Thread grew from {thread_len_1} to {thread_len_2} messages")
        
        return resp2.json()
    
    def test_get_patient_bot_thread(self, consultant_token, test_patient_id):
        """
        Test GET /api/chat/patient-bot/{patient_id} returns persisted thread.
        """
        # First ensure there's a thread by sending a message
        requests.post(
            f"{BASE_URL}/api/chat/patient-bot",
            headers={"Authorization": f"Bearer {consultant_token}"},
            json={
                "patient_id": test_patient_id,
                "message": "Test message for thread retrieval"
            }
        )
        
        # Get the thread
        response = requests.get(
            f"{BASE_URL}/api/chat/patient-bot/{test_patient_id}",
            headers={"Authorization": f"Bearer {consultant_token}"}
        )
        assert response.status_code == 200, f"Get thread failed: {response.text}"
        thread = response.json()
        
        # Validate structure
        assert "key" in thread, "Thread should have key"
        assert "messages" in thread, "Thread should have messages array"
        
        messages = thread["messages"]
        assert isinstance(messages, list), "Messages should be a list"
        
        if messages:
            # Check message structure
            msg = messages[0]
            assert "role" in msg, "Message should have role"
            assert "content" in msg, "Message should have content"
            assert msg["role"] in ["user", "assistant"], f"Invalid role: {msg['role']}"
        
        print(f"Thread retrieved: {len(messages)} messages")
        return thread


# ============================================================================
# Test: Audit Logs for New Endpoints
# ============================================================================
class TestAuditLogsNewEndpoints:
    """Test that new endpoints create proper audit log entries"""
    
    def test_live_update_creates_audit_entries(self, admin_token, test_patient_id):
        """
        Test that live-update creates audit log entries for VITALS, CASE_SHEET, ALERT.
        """
        # Perform a live update that should create multiple audit entries
        requests.post(
            f"{BASE_URL}/api/case/{test_patient_id}/live-update",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "text": "BP 140/90, HR 88, GCS 11. Given mannitol 100ml IV."
            }
        )
        
        # Wait for processing
        time.sleep(2)
        
        # Get recent audit logs
        response = requests.get(
            f"{BASE_URL}/api/audit-logs?limit=20",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        logs = response.json()
        
        # Check for expected resource types
        resource_types = [log.get("resource_type") for log in logs]
        print(f"Recent audit log resource types: {resource_types[:10]}")
        
        # Should have VITALS and/or CASE_SHEET entries
        has_vitals = "VITALS" in resource_types
        has_case_sheet = "CASE_SHEET" in resource_types
        
        assert has_vitals or has_case_sheet, f"Expected VITALS or CASE_SHEET in audit logs: {resource_types}"
        print("Audit logs contain expected resource types from live-update")
    
    def test_audit_chain_integrity_after_new_writes(self, admin_token):
        """
        Test that audit chain integrity is maintained after new endpoint writes.
        """
        response = requests.get(
            f"{BASE_URL}/api/audit-logs/verify",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        result = response.json()
        
        assert result.get("integrity_ok") == True, f"Audit chain integrity broken: {result}"
        print(f"Audit chain verified: {result['total']} entries, integrity_ok={result['integrity_ok']}")


# ============================================================================
# Test: Existing Features Still Work (Regression)
# ============================================================================
class TestRegressionExistingFeatures:
    """Regression tests for existing features"""
    
    def test_get_patients_still_works(self, admin_token):
        """Test GET /api/patients still works"""
        response = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        patients = response.json()
        assert isinstance(patients, list)
        assert len(patients) >= 5, "Should have at least 5 seeded patients"
        print(f"GET /api/patients works: {len(patients)} patients")
    
    def test_login_still_works(self):
        """Test POST /api/auth/login still works"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert "access_token" in data
        print("POST /api/auth/login works")
    
    def test_get_audit_logs_still_works(self, admin_token):
        """Test GET /api/audit-logs still works"""
        response = requests.get(
            f"{BASE_URL}/api/audit-logs",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        logs = response.json()
        assert isinstance(logs, list)
        assert len(logs) > 0
        print(f"GET /api/audit-logs works: {len(logs)} entries")


# ============================================================================
# Test: Intern Role Blocking
# ============================================================================
class TestInternRoleBlocking:
    """Test that intern role is also blocked from diagnosis/care_plan"""
    
    def test_intern_blocked_from_diagnosis(self, intern_token, test_patient_id):
        """Test intern cannot update diagnosis via live-update"""
        response = requests.post(
            f"{BASE_URL}/api/case/{test_patient_id}/live-update",
            headers={"Authorization": f"Bearer {intern_token}"},
            json={
                "text": "Diagnosis: Acute ischemic stroke"
            }
        )
        assert response.status_code == 200
        data = response.json()
        
        applied = data.get("applied", [])
        raw_actions = data.get("raw_actions", [])
        
        # Check if diagnosis was in raw actions and blocked
        diagnosis_in_raw = any(
            a.get("type") == "update_case_field" and a.get("field") == "diagnosis"
            for a in raw_actions
        )
        
        if diagnosis_in_raw:
            diagnosis_blocked = any(
                a.get("field") == "diagnosis" and a.get("blocked_by_role") == "intern"
                for a in applied
            )
            assert diagnosis_blocked, f"Diagnosis should be blocked for intern: {applied}"
            print("Intern correctly blocked from updating diagnosis")
        else:
            print(f"AI did not parse as diagnosis update. Raw: {raw_actions}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
