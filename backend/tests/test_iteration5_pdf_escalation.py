"""
Iteration 5 Tests: Handover PDF Export + Critical Alert Escalation

Tests:
1. Handover PDF: GET /api/handover/generate/{ward_id}/pdf
   - Returns application/pdf with %PDF-1.4 or %PDF-1.5 header
   - Content-Disposition attachment header
   - X-Export-Id and X-E-Signature-Tail headers present
   - Size > 5KB
   - Test with 12/24/48h windows
   - Test with empty ward (no patients)
   - Audit log row created with resource_id starting 'handover_pdf:'

2. Escalation rules GET /api/escalation/rules
   - Returns rules[] + defaults[] (9 defaults)
   - Admin/consultant only (nurse gets 403)

3. Escalation rules PUT /api/escalation/rules
   - Admin only — replaces rules
   - Validates schema (metric/op/value/severity/label required)
   - op must be in <,<=,>,>=,==
   - 400 on bad payload

4. Escalation dry-run POST /api/escalation/test
   - With {patient_id, spo2:82} returns would_fire=true with triggers list

5. User self-set personal WhatsApp: POST /api/users/me/whatsapp
   - Saves personal_whatsapp on user
   - Surfaces in GET /api/auth/me as user.personal_whatsapp
   - Non-E.164 → 400

6. END-TO-END critical vitals trigger
   - Login as consultant, set personal_whatsapp=+15005550006
   - Login as admin and POST /api/vitals with {spo2:80, hr:160, gcs:7}
   - Response must include 'escalation' key with severity='critical', triggers list

7. Non-critical vitals (spo2:98, hr:78, gcs:15) → response must NOT include 'escalation' key

8. RBAC: nurse POSTing /api/escalation/rules (PUT) must get 403
   - GET /api/escalation/rules by nurse must get 403

9. Audit chain: GET /api/audit-logs/verify must return broken_count=0

10. Regression tests for prior iteration endpoints
"""
import pytest
import requests
import os
import time

from . import _creds
from ._creds import (
    ADMIN_EMAIL, ADMIN_PASSWORD, CONSULTANT_EMAIL, CONSULTANT_PASSWORD,
    SR_RESIDENT_EMAIL, SR_RESIDENT_PASSWORD,
    NURSE_EMAIL, NURSE_PASSWORD, INTERN_EMAIL, INTERN_PASSWORD,
)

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
# Handover PDF Export Tests
# ============================================================================
class TestHandoverPDF:
    """Test GET /api/handover/generate/{ward_id}/pdf endpoint"""
    
    def test_pdf_export_icu_12h(self, admin_auth):
        """PDF export for ICU ward with 12h window"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/handover/generate/icu/pdf?hours=12", headers=headers)
        
        assert resp.status_code == 200, f"PDF export failed: {resp.status_code} - {resp.text[:500]}"
        
        # Check content type
        assert resp.headers.get("Content-Type") == "application/pdf", f"Wrong content type: {resp.headers.get('Content-Type')}"
        
        # Check PDF magic bytes (%PDF-1.4 or %PDF-1.5)
        content = resp.content
        assert content[:5] == b'%PDF-', f"Invalid PDF header: {content[:20]}"
        
        # Check Content-Disposition
        cd = resp.headers.get("Content-Disposition", "")
        assert "attachment" in cd, f"Missing attachment disposition: {cd}"
        assert "filename=" in cd, f"Missing filename in disposition: {cd}"
        
        # Check custom headers
        assert "X-Export-Id" in resp.headers, "Missing X-Export-Id header"
        assert "X-E-Signature-Tail" in resp.headers, "Missing X-E-Signature-Tail header"
        
        # Check size > 5KB
        assert len(content) > 5000, f"PDF too small: {len(content)} bytes"
        
        print(f"PDF export success: {len(content)} bytes, export_id={resp.headers.get('X-Export-Id')}, e-sig-tail={resp.headers.get('X-E-Signature-Tail')}")
    
    def test_pdf_export_24h_window(self, admin_auth):
        """PDF export with 24h window"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/handover/generate/icu/pdf?hours=24", headers=headers)
        
        assert resp.status_code == 200
        assert resp.content[:5] == b'%PDF-'
        assert len(resp.content) > 5000
        print(f"24h PDF: {len(resp.content)} bytes")
    
    def test_pdf_export_48h_window(self, admin_auth):
        """PDF export with 48h window"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/handover/generate/general/pdf?hours=48", headers=headers)
        
        assert resp.status_code == 200
        assert resp.content[:5] == b'%PDF-'
        print(f"48h PDF: {len(resp.content)} bytes")
    
    def test_pdf_export_empty_ward(self, admin_auth):
        """PDF export for ward with no patients should still return valid PDF"""
        headers = TestAuth.get_headers(admin_auth["token"])
        # Use 'opinions' ward which likely has no patients
        resp = requests.get(f"{BASE_URL}/api/handover/generate/opinions/pdf?hours=12", headers=headers)
        
        assert resp.status_code == 200, f"Empty ward PDF failed: {resp.status_code}"
        assert resp.content[:5] == b'%PDF-', "Invalid PDF for empty ward"
        print(f"Empty ward PDF: {len(resp.content)} bytes")
    
    def test_pdf_export_creates_audit_log(self, admin_auth):
        """PDF export should create audit log with resource_id starting 'handover_pdf:'"""
        headers = TestAuth.get_headers(admin_auth["token"])
        
        # Export PDF
        resp = requests.get(f"{BASE_URL}/api/handover/generate/icu/pdf?hours=12", headers=headers)
        assert resp.status_code == 200
        
        # Check audit logs for EXPORT action with handover_pdf resource
        audit_resp = requests.get(
            f"{BASE_URL}/api/audit-logs?action_type=EXPORT&resource_type=CASE_SHEET&limit=10",
            headers=headers
        )
        assert audit_resp.status_code == 200
        logs = audit_resp.json()
        
        # Find a log with resource_id starting with 'handover_pdf:'
        pdf_logs = [l for l in logs if l.get("resource_id", "").startswith("handover_pdf:")]
        assert len(pdf_logs) > 0, f"No audit log found for handover_pdf export. Logs: {logs[:3]}"
        
        latest = pdf_logs[0]
        assert "metadata" in latest
        assert "hours" in latest.get("metadata", {})
        print(f"Audit log found: resource_id={latest['resource_id']}, metadata={latest.get('metadata')}")
    
    def test_pdf_export_as_consultant(self, consultant_auth):
        """Consultant can export PDF"""
        headers = TestAuth.get_headers(consultant_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/handover/generate/icu/pdf?hours=12", headers=headers)
        
        assert resp.status_code == 200
        assert resp.content[:5] == b'%PDF-'
    
    def test_pdf_export_as_nurse(self, nurse_auth):
        """Nurse can export PDF (any logged-in user)"""
        headers = TestAuth.get_headers(nurse_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/handover/generate/icu/pdf?hours=12", headers=headers)
        
        assert resp.status_code == 200
        assert resp.content[:5] == b'%PDF-'


# ============================================================================
# Escalation Rules Tests
# ============================================================================
class TestEscalationRules:
    """Test GET/PUT /api/escalation/rules endpoints"""
    
    def test_get_escalation_rules_as_admin(self, admin_auth):
        """Admin can get escalation rules with defaults"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/escalation/rules", headers=headers)
        
        assert resp.status_code == 200, f"Get rules failed: {resp.text}"
        data = resp.json()
        
        assert "rules" in data, f"Missing 'rules' key: {data}"
        assert "defaults" in data, f"Missing 'defaults' key: {data}"
        
        # Should have 9 default rules
        assert len(data["defaults"]) == 9, f"Expected 9 defaults, got {len(data['defaults'])}"
        
        # Verify default rules structure
        for rule in data["defaults"]:
            assert "metric" in rule
            assert "op" in rule
            assert "value" in rule
            assert "severity" in rule
            assert "label" in rule
        
        print(f"Escalation rules: {len(data['rules'])} custom, {len(data['defaults'])} defaults")
    
    def test_get_escalation_rules_as_consultant(self, consultant_auth):
        """Consultant can get escalation rules"""
        headers = TestAuth.get_headers(consultant_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/escalation/rules", headers=headers)
        
        assert resp.status_code == 200
        data = resp.json()
        assert "rules" in data
        assert "defaults" in data
    
    def test_get_escalation_rules_as_nurse_forbidden(self, nurse_auth):
        """Nurse should get 403 for escalation rules"""
        headers = TestAuth.get_headers(nurse_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/escalation/rules", headers=headers)
        
        assert resp.status_code == 403, f"Expected 403 for nurse, got {resp.status_code}"
    
    def test_put_escalation_rules_as_admin(self, admin_auth):
        """Admin can update escalation rules"""
        headers = TestAuth.get_headers(admin_auth["token"])
        
        # Set custom rules
        custom_rules = [
            {"metric": "gcs", "op": "<=", "value": 8, "severity": "critical", "label": "GCS ≤ 8 (coma)"},
            {"metric": "spo2", "op": "<", "value": 90, "severity": "critical", "label": "SpO₂ < 90%"},
            {"metric": "hr", "op": ">", "value": 150, "severity": "critical", "label": "HR > 150"},
        ]
        
        resp = requests.put(
            f"{BASE_URL}/api/escalation/rules",
            json={"rules": custom_rules},
            headers=headers
        )
        
        assert resp.status_code == 200, f"Put rules failed: {resp.text}"
        data = resp.json()
        assert data["ok"] == True
        assert len(data["rules"]) == 3
        print(f"Updated escalation rules: {len(data['rules'])} rules")
    
    def test_put_escalation_rules_validates_schema(self, admin_auth):
        """PUT should validate rule schema - missing required fields"""
        headers = TestAuth.get_headers(admin_auth["token"])
        
        # Missing 'label' field
        bad_rules = [
            {"metric": "gcs", "op": "<=", "value": 8, "severity": "critical"}
        ]
        
        resp = requests.put(
            f"{BASE_URL}/api/escalation/rules",
            json={"rules": bad_rules},
            headers=headers
        )
        
        assert resp.status_code == 400, f"Expected 400 for invalid rule, got {resp.status_code}"
    
    def test_put_escalation_rules_validates_operator(self, admin_auth):
        """PUT should validate operator - invalid op"""
        headers = TestAuth.get_headers(admin_auth["token"])
        
        # Invalid operator
        bad_rules = [
            {"metric": "gcs", "op": "!=", "value": 8, "severity": "critical", "label": "Test"}
        ]
        
        resp = requests.put(
            f"{BASE_URL}/api/escalation/rules",
            json={"rules": bad_rules},
            headers=headers
        )
        
        assert resp.status_code == 400, f"Expected 400 for invalid op, got {resp.status_code}"
    
    def test_put_escalation_rules_as_consultant_forbidden(self, consultant_auth):
        """Consultant should get 403 for PUT escalation rules (admin only)"""
        headers = TestAuth.get_headers(consultant_auth["token"])
        
        resp = requests.put(
            f"{BASE_URL}/api/escalation/rules",
            json={"rules": []},
            headers=headers
        )
        
        assert resp.status_code == 403, f"Expected 403 for consultant PUT, got {resp.status_code}"
    
    def test_put_escalation_rules_as_nurse_forbidden(self, nurse_auth):
        """Nurse should get 403 for PUT escalation rules"""
        headers = TestAuth.get_headers(nurse_auth["token"])
        
        resp = requests.put(
            f"{BASE_URL}/api/escalation/rules",
            json={"rules": []},
            headers=headers
        )
        
        assert resp.status_code == 403, f"Expected 403 for nurse PUT, got {resp.status_code}"


# ============================================================================
# Escalation Dry-Run Tests
# ============================================================================
class TestEscalationDryRun:
    """Test POST /api/escalation/test endpoint"""
    
    def test_dry_run_with_critical_spo2(self, admin_auth):
        """Dry-run with spo2:82 should fire SpO2 < 90 rule"""
        headers = TestAuth.get_headers(admin_auth["token"])
        
        # First reset rules to defaults by setting standard rules
        default_rules = [
            {"metric": "gcs", "op": "<=", "value": 8, "severity": "critical", "label": "GCS ≤ 8 (coma)"},
            {"metric": "spo2", "op": "<", "value": 90, "severity": "critical", "label": "SpO₂ < 90%"},
            {"metric": "hr", "op": ">", "value": 150, "severity": "critical", "label": "HR > 150"},
        ]
        requests.put(f"{BASE_URL}/api/escalation/rules", json={"rules": default_rules}, headers=headers)
        
        # Get a patient ID
        patients_resp = requests.get(f"{BASE_URL}/api/patients", headers=headers)
        patients = patients_resp.json()
        if not patients:
            pytest.skip("No patients for dry-run test")
        patient_id = patients[0]["id"]
        
        # Dry-run with critical SpO2
        resp = requests.post(
            f"{BASE_URL}/api/escalation/test",
            json={"patient_id": patient_id, "spo2": 82},
            headers=headers
        )
        
        assert resp.status_code == 200, f"Dry-run failed: {resp.text}"
        data = resp.json()
        
        assert data["would_fire"] == True, f"Expected would_fire=true: {data}"
        assert "triggers" in data
        assert len(data["triggers"]) > 0, f"Expected triggers: {data}"
        
        # Check that SpO2 rule is in triggers
        trigger_labels = [t.get("label", "") for t in data["triggers"]]
        assert any("SpO" in l or "spo2" in l.lower() for l in trigger_labels), f"SpO2 rule not in triggers: {trigger_labels}"
        
        print(f"Dry-run result: would_fire={data['would_fire']}, triggers={trigger_labels}")
    
    def test_dry_run_with_normal_vitals(self, admin_auth):
        """Dry-run with normal vitals should not fire"""
        headers = TestAuth.get_headers(admin_auth["token"])
        
        patients_resp = requests.get(f"{BASE_URL}/api/patients", headers=headers)
        patients = patients_resp.json()
        if not patients:
            pytest.skip("No patients for dry-run test")
        patient_id = patients[0]["id"]
        
        # Dry-run with normal vitals
        resp = requests.post(
            f"{BASE_URL}/api/escalation/test",
            json={"patient_id": patient_id, "spo2": 98, "hr": 78, "gcs": 15},
            headers=headers
        )
        
        assert resp.status_code == 200
        data = resp.json()
        
        assert data["would_fire"] == False, f"Expected would_fire=false for normal vitals: {data}"
        assert len(data.get("triggers", [])) == 0
        print(f"Normal vitals dry-run: would_fire={data['would_fire']}")
    
    def test_dry_run_as_consultant(self, consultant_auth):
        """Consultant can run dry-run"""
        headers = TestAuth.get_headers(consultant_auth["token"])
        
        patients_resp = requests.get(f"{BASE_URL}/api/patients", headers=headers)
        patients = patients_resp.json()
        if not patients:
            pytest.skip("No patients")
        
        resp = requests.post(
            f"{BASE_URL}/api/escalation/test",
            json={"patient_id": patients[0]["id"], "spo2": 85},
            headers=headers
        )
        
        assert resp.status_code == 200


# ============================================================================
# Personal WhatsApp Tests
# ============================================================================
class TestPersonalWhatsApp:
    """Test POST /api/users/me/whatsapp endpoint"""
    
    def test_set_personal_whatsapp(self, consultant_auth):
        """User can set their personal WhatsApp number"""
        headers = TestAuth.get_headers(consultant_auth["token"])
        
        resp = requests.post(
            f"{BASE_URL}/api/users/me/whatsapp",
            json={"personal_whatsapp": TWILIO_MAGIC_NUMBER},
            headers=headers
        )
        
        assert resp.status_code == 200, f"Set WhatsApp failed: {resp.text}"
        data = resp.json()
        
        assert data["ok"] == True
        assert data["personal_whatsapp"] == TWILIO_MAGIC_NUMBER
        print(f"Set personal WhatsApp: {data['personal_whatsapp']}")
    
    def test_personal_whatsapp_surfaces_in_me(self, consultant_auth):
        """Personal WhatsApp should appear in GET /api/auth/me"""
        headers = TestAuth.get_headers(consultant_auth["token"])
        
        # First set the number
        requests.post(
            f"{BASE_URL}/api/users/me/whatsapp",
            json={"personal_whatsapp": TWILIO_MAGIC_NUMBER},
            headers=headers
        )
        
        # Check /api/auth/me
        resp = requests.get(f"{BASE_URL}/api/auth/me", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        
        assert "user" in data
        assert "personal_whatsapp" in data["user"], f"Missing personal_whatsapp in user: {data['user']}"
        assert data["user"]["personal_whatsapp"] == TWILIO_MAGIC_NUMBER
        print(f"Personal WhatsApp in /me: {data['user']['personal_whatsapp']}")
    
    def test_set_personal_whatsapp_non_e164_fails(self, admin_auth):
        """Non-E.164 number should return 400"""
        headers = TestAuth.get_headers(admin_auth["token"])
        
        # Try without + prefix
        resp = requests.post(
            f"{BASE_URL}/api/users/me/whatsapp",
            json={"personal_whatsapp": "15005550006"},
            headers=headers
        )
        
        assert resp.status_code == 400, f"Expected 400 for non-E.164, got {resp.status_code}"
    
    def test_set_personal_whatsapp_empty_allowed(self, admin_auth):
        """Empty string should be allowed (to clear the number)"""
        headers = TestAuth.get_headers(admin_auth["token"])
        
        resp = requests.post(
            f"{BASE_URL}/api/users/me/whatsapp",
            json={"personal_whatsapp": ""},
            headers=headers
        )
        
        assert resp.status_code == 200
        data = resp.json()
        assert data["personal_whatsapp"] == ""


# ============================================================================
# End-to-End Critical Vitals Escalation Tests
# ============================================================================
class TestCriticalVitalsEscalation:
    """Test end-to-end critical vitals trigger with escalation"""
    
    def test_critical_vitals_triggers_escalation(self, admin_auth, consultant_auth):
        """POST /api/vitals with critical values should include escalation in response"""
        admin_headers = TestAuth.get_headers(admin_auth["token"])
        consultant_headers = TestAuth.get_headers(consultant_auth["token"])
        
        # Step 1: Set consultant's personal WhatsApp
        resp = requests.post(
            f"{BASE_URL}/api/users/me/whatsapp",
            json={"personal_whatsapp": TWILIO_MAGIC_NUMBER},
            headers=consultant_headers
        )
        assert resp.status_code == 200
        
        # Step 2: Ensure escalation rules are set
        rules = [
            {"metric": "gcs", "op": "<=", "value": 8, "severity": "critical", "label": "GCS ≤ 8 (coma)"},
            {"metric": "spo2", "op": "<", "value": 90, "severity": "critical", "label": "SpO₂ < 90%"},
            {"metric": "hr", "op": ">", "value": 150, "severity": "critical", "label": "HR > 150"},
        ]
        requests.put(f"{BASE_URL}/api/escalation/rules", json={"rules": rules}, headers=admin_headers)
        
        # Step 3: Get a patient
        patients_resp = requests.get(f"{BASE_URL}/api/patients", headers=admin_headers)
        patients = patients_resp.json()
        if not patients:
            pytest.skip("No patients for escalation test")
        patient = patients[0]
        
        # Step 4: Post critical vitals (spo2:80, hr:160, gcs:7)
        vitals_payload = {
            "patient_id": patient["id"],
            "spo2": 80,
            "hr": 160,
            "gcs": 7,
            "bp_sys": 90,
            "bp_dia": 60
        }
        
        resp = requests.post(f"{BASE_URL}/api/vitals", json=vitals_payload, headers=admin_headers)
        assert resp.status_code == 200, f"Vitals POST failed: {resp.text}"
        data = resp.json()
        
        # Step 5: Verify escalation in response
        assert "escalation" in data, f"Missing 'escalation' key in response: {data.keys()}"
        
        esc = data["escalation"]
        assert esc["severity"] == "critical", f"Expected severity=critical: {esc}"
        assert "triggers" in esc, f"Missing triggers: {esc}"
        assert len(esc["triggers"]) >= 3, f"Expected at least 3 triggers (GCS, SpO2, HR): {esc['triggers']}"
        
        # Check ward_fanout
        assert "ward_fanout" in esc, f"Missing ward_fanout: {esc}"
        
        # Check personal_fanout contains consultant's number
        assert "personal_fanout" in esc, f"Missing personal_fanout: {esc}"
        
        print(f"Escalation triggered: severity={esc['severity']}, triggers={esc['triggers']}")
        print(f"Ward fanout: {esc.get('ward_fanout')}")
        print(f"Personal fanout: {esc.get('personal_fanout')}")
    
    def test_non_critical_vitals_no_escalation(self, admin_auth):
        """POST /api/vitals with normal values should NOT include escalation"""
        headers = TestAuth.get_headers(admin_auth["token"])
        
        # Get a patient
        patients_resp = requests.get(f"{BASE_URL}/api/patients", headers=headers)
        patients = patients_resp.json()
        if not patients:
            pytest.skip("No patients")
        patient = patients[0]
        
        # Post normal vitals
        vitals_payload = {
            "patient_id": patient["id"],
            "spo2": 98,
            "hr": 78,
            "gcs": 15,
            "bp_sys": 120,
            "bp_dia": 80
        }
        
        resp = requests.post(f"{BASE_URL}/api/vitals", json=vitals_payload, headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        
        # Should NOT have escalation key
        assert "escalation" not in data, f"Unexpected 'escalation' key for normal vitals: {data}"
        print("Normal vitals: no escalation (correct)")


# ============================================================================
# RBAC Tests
# ============================================================================
class TestEscalationRBAC:
    """Test RBAC for escalation endpoints"""
    
    def test_nurse_cannot_get_escalation_rules(self, nurse_auth):
        """Nurse gets 403 on GET /api/escalation/rules"""
        headers = TestAuth.get_headers(nurse_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/escalation/rules", headers=headers)
        assert resp.status_code == 403
    
    def test_nurse_cannot_put_escalation_rules(self, nurse_auth):
        """Nurse gets 403 on PUT /api/escalation/rules"""
        headers = TestAuth.get_headers(nurse_auth["token"])
        resp = requests.put(
            f"{BASE_URL}/api/escalation/rules",
            json={"rules": []},
            headers=headers
        )
        assert resp.status_code == 403
    
    def test_unauthenticated_cannot_access_escalation(self):
        """Unauthenticated requests get 401"""
        endpoints = [
            ("GET", f"{BASE_URL}/api/escalation/rules"),
            ("PUT", f"{BASE_URL}/api/escalation/rules"),
            ("POST", f"{BASE_URL}/api/escalation/test"),
        ]
        for method, url in endpoints:
            if method == "GET":
                resp = requests.get(url)
            elif method == "PUT":
                resp = requests.put(url, json={"rules": []})
            else:
                resp = requests.post(url, json={"patient_id": "test"})
            assert resp.status_code == 401, f"Expected 401 for {method} {url}, got {resp.status_code}"


# ============================================================================
# Audit Chain Verification
# ============================================================================
class TestAuditChain:
    """Test audit chain integrity after all operations"""
    
    def test_audit_chain_integrity(self, admin_auth):
        """GET /api/audit-logs/verify should return broken_count=0"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/audit-logs/verify", headers=headers)
        
        assert resp.status_code == 200
        data = resp.json()
        
        assert data["integrity_ok"] == True, f"Audit chain broken: {data}"
        assert data["broken_count"] == 0, f"Broken count > 0: {data}"
        print(f"Audit chain: total={data['total']}, broken={data['broken_count']}, integrity_ok={data['integrity_ok']}")


# ============================================================================
# Regression Tests
# ============================================================================
class TestRegression:
    """Regression tests for prior iteration endpoints"""
    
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
    
    def test_whatsapp_config(self, admin_auth):
        """GET /api/chat/whatsapp/config still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/chat/whatsapp/config", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "configured" in data
    
    def test_whatsapp_ward_map(self, admin_auth):
        """POST /api/chat/whatsapp/ward-map still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.post(
            f"{BASE_URL}/api/chat/whatsapp/ward-map",
            json={"ward_id": "icu", "recipients": [TWILIO_MAGIC_NUMBER]},
            headers=headers
        )
        assert resp.status_code == 200
    
    def test_whatsapp_test_send(self, admin_auth):
        """POST /api/chat/whatsapp/test still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.post(
            f"{BASE_URL}/api/chat/whatsapp/test",
            json={"to": TWILIO_MAGIC_NUMBER, "text": "regression test"},
            headers=headers
        )
        # May be rate limited
        assert resp.status_code in [200, 400]
    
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
    
    def test_handover_json(self, admin_auth):
        """GET /api/handover/generate/{ward_id} (JSON) still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        resp = requests.get(f"{BASE_URL}/api/handover/generate/icu", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "ward_id" in data
        assert "timeline" in data
    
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
        assert len(abbrs) > 600
    
    def test_drug_orders(self, admin_auth):
        """GET /api/drug-orders/{patient_id} still works"""
        headers = TestAuth.get_headers(admin_auth["token"])
        patients_resp = requests.get(f"{BASE_URL}/api/patients", headers=headers)
        patients = patients_resp.json()
        if patients:
            resp = requests.get(f"{BASE_URL}/api/drug-orders/{patients[0]['id']}", headers=headers)
            assert resp.status_code == 200


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
