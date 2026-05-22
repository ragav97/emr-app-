"""
NeuroAlert NABH-Compliant Ward Management Platform - Backend API Tests
Tests all CRUD operations, auth flows, RBAC, and NABH compliance features.
"""
import pytest
import requests
import os
import json
import base64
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
class TestHealthAndRoot:
    """Health check and root endpoint tests"""
    
    def test_health_endpoint(self):
        """Test /api/health returns ok status"""
        response = requests.get(f"{BASE_URL}/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "timestamp" in data
        print(f"Health check passed: {data}")
    
    def test_root_endpoint(self):
        """Test /api/ returns app info"""
        response = requests.get(f"{BASE_URL}/api/")
        assert response.status_code == 200
        data = response.json()
        assert data["app"] == "NeuroAlert"
        assert data["nabh_compliant"] == True
        print(f"Root endpoint passed: {data}")


class TestAuthLogin:
    """Authentication login tests"""
    
    def test_admin_login_success(self):
        """Test admin login with correct credentials"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        
        # Validate response structure
        assert "user" in data
        assert "access_token" in data
        assert "session" in data
        
        # Validate user data
        user = data["user"]
        assert user["email"] == ADMIN_EMAIL
        assert user["role"] == "admin"
        assert "id" in user
        assert "name" in user
        
        # Validate session info
        session = data["session"]
        assert "in_geofence" in session
        assert "can_write_remote" in session
        assert "face_verified" in session
        
        print(f"Admin login success: user={user['email']}, role={user['role']}")
        return data["access_token"]
    
    def test_login_wrong_password(self):
        """Test login with wrong password returns 401"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": "WrongPassword123"
        })
        assert response.status_code == 401
        data = response.json()
        assert "detail" in data
        print(f"Wrong password correctly rejected: {data['detail']}")
    
    def test_consultant_login(self):
        """Test consultant login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": CONSULTANT_EMAIL,
            "password": CONSULTANT_PASSWORD
        })
        assert response.status_code == 200
        data = response.json()
        assert data["user"]["role"] == "consultant"
        print(f"Consultant login success: {data['user']['name']}")
        return data["access_token"]
    
    def test_nurse_login(self):
        """Test nurse login"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": NURSE_EMAIL,
            "password": NURSE_PASSWORD
        })
        assert response.status_code == 200
        data = response.json()
        assert data["user"]["role"] == "nurse"
        print(f"Nurse login success: {data['user']['name']}")
        return data["access_token"]


class TestAuthMe:
    """Test /api/auth/me endpoint"""
    
    def test_auth_me_with_token(self):
        """Test GET /api/auth/me with valid token"""
        # First login
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        token = login_resp.json()["access_token"]
        
        # Then call /me
        response = requests.get(
            f"{BASE_URL}/api/auth/me",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert "user" in data
        assert data["user"]["email"] == ADMIN_EMAIL
        print(f"Auth me passed: {data['user']['email']}")
    
    def test_auth_me_without_token(self):
        """Test GET /api/auth/me without token returns 401"""
        response = requests.get(f"{BASE_URL}/api/auth/me")
        assert response.status_code == 401
        print("Auth me without token correctly rejected")


class TestAuthLogout:
    """Test logout endpoint"""
    
    def test_logout(self):
        """Test POST /api/auth/logout clears session"""
        # Login first
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        token = login_resp.json()["access_token"]
        
        # Logout
        response = requests.post(
            f"{BASE_URL}/api/auth/logout",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] == True
        print("Logout successful")


class TestWards:
    """Test wards endpoints"""
    
    def test_list_wards(self):
        """Test GET /api/wards returns 5 seeded wards"""
        # Login first
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        token = login_resp.json()["access_token"]
        
        response = requests.get(
            f"{BASE_URL}/api/wards",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        wards = response.json()
        
        # Should have 5 wards
        assert len(wards) == 5
        
        # Check ward IDs
        ward_ids = [w["id"] for w in wards]
        expected_ids = ["icu", "er", "general", "opd", "opinions"]
        for eid in expected_ids:
            assert eid in ward_ids, f"Missing ward: {eid}"
        
        # Each ward should have active_patient_count
        for w in wards:
            assert "active_patient_count" in w
            assert isinstance(w["active_patient_count"], int)
        
        print(f"Wards test passed: {[w['id'] for w in wards]}")


class TestPatients:
    """Test patient CRUD operations"""
    
    @pytest.fixture
    def admin_token(self):
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        return login_resp.json()["access_token"]
    
    def test_list_patients(self, admin_token):
        """Test GET /api/patients returns seeded patients with valid UHIDs"""
        response = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        patients = response.json()
        
        # Should have at least 5 seeded patients
        assert len(patients) >= 5
        
        # Validate UHID format: NA{YYYY}{6digits}
        import re
        for p in patients:
            assert "uhid" in p
            assert re.match(r"^NA\d{4}\d{6}$", p["uhid"]), f"Invalid UHID format: {p['uhid']}"
            assert "name" in p
            assert "ward_id" in p
        
        print(f"Patients list passed: {len(patients)} patients with valid UHIDs")
        return patients
    
    def test_get_single_patient(self, admin_token):
        """Test GET /api/patients/{pid} returns patient and logs VIEW audit"""
        # First get list
        list_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        patients = list_resp.json()
        pid = patients[0]["id"]
        
        # Get single patient
        response = requests.get(
            f"{BASE_URL}/api/patients/{pid}",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        patient = response.json()
        assert patient["id"] == pid
        print(f"Single patient fetch passed: {patient['name']}")
    
    def test_create_patient_valid_uhid(self, admin_token):
        """Test POST /api/patients creates patient with valid UHID"""
        year = datetime.now().year
        uhid = f"NA{year}999001"  # Test UHID
        
        response = requests.post(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "name": "TEST_Patient Create",
                "age": 45,
                "gender": "M",
                "uhid": uhid,
                "ward_id": "general",
                "bed": "G-99",
                "diagnosis_summary": "Test patient for API testing"
            }
        )
        
        # May fail if UHID already exists from previous test run
        if response.status_code == 400 and "already exists" in response.text:
            print("UHID already exists (from previous test run), skipping create test")
            pytest.skip("UHID already exists")
        
        assert response.status_code == 200, f"Create failed: {response.text}"
        patient = response.json()
        assert patient["uhid"] == uhid
        assert patient["name"] == "TEST_Patient Create"
        print(f"Patient created: {patient['uhid']}")
        return patient["id"]
    
    def test_create_patient_invalid_uhid(self, admin_token):
        """Test POST /api/patients rejects invalid UHID format"""
        response = requests.post(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "name": "TEST_Invalid UHID",
                "age": 30,
                "gender": "F",
                "uhid": "INVALID123",  # Invalid format
                "ward_id": "general"
            }
        )
        assert response.status_code == 400
        assert "UHID" in response.json()["detail"]
        print("Invalid UHID correctly rejected")
    
    def test_soft_delete_patient(self, admin_token):
        """Test DELETE /api/patients/{pid} with reason performs soft delete"""
        # First get a patient
        list_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        patients = list_resp.json()
        
        # Find a test patient or use first one
        test_patient = None
        for p in patients:
            if "TEST_" in p.get("name", ""):
                test_patient = p
                break
        
        if not test_patient:
            # Create one for deletion test
            year = datetime.now().year
            create_resp = requests.post(
                f"{BASE_URL}/api/patients",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={
                    "name": "TEST_Delete Patient",
                    "age": 50,
                    "gender": "M",
                    "ward_id": "general"
                }
            )
            if create_resp.status_code == 200:
                test_patient = create_resp.json()
            else:
                pytest.skip("Could not create test patient for deletion")
        
        pid = test_patient["id"]
        
        # Soft delete with reason
        response = requests.delete(
            f"{BASE_URL}/api/patients/{pid}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"reason": "Test deletion - API testing"}
        )
        assert response.status_code == 200
        assert response.json()["ok"] == True
        
        # Verify patient is soft deleted (not in default list)
        verify_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        patient_ids = [p["id"] for p in verify_resp.json()]
        assert pid not in patient_ids, "Soft deleted patient should not appear in default list"
        print(f"Soft delete passed for patient {pid}")


class TestVitals:
    """Test vitals CRUD operations"""
    
    @pytest.fixture
    def admin_token(self):
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        return login_resp.json()["access_token"]
    
    def test_add_vitals(self, admin_token):
        """Test POST /api/vitals adds vitals for a patient"""
        # Get a patient
        patients_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        patient_id = patients_resp.json()[0]["id"]
        
        response = requests.post(
            f"{BASE_URL}/api/vitals",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "patient_id": patient_id,
                "hr": 78,
                "bp_sys": 125,
                "bp_dia": 82,
                "spo2": 98,
                "temp": 37.2,
                "rr": 18,
                "gcs": 15,
                "notes": "TEST_Vitals entry from API test"
            }
        )
        assert response.status_code == 200
        vitals = response.json()
        assert vitals["patient_id"] == patient_id
        assert vitals["hr"] == 78
        assert "id" in vitals
        assert "timestamp" in vitals
        print(f"Vitals added: HR={vitals['hr']}, BP={vitals['bp_sys']}/{vitals['bp_dia']}")
        return vitals
    
    def test_get_vitals(self, admin_token):
        """Test GET /api/vitals/{patient_id} returns chronological vitals"""
        # Get a patient
        patients_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        patient_id = patients_resp.json()[0]["id"]
        
        response = requests.get(
            f"{BASE_URL}/api/vitals/{patient_id}",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        vitals = response.json()
        assert isinstance(vitals, list)
        
        # Should have seeded vitals
        assert len(vitals) >= 1
        
        # Verify chronological order (oldest first)
        if len(vitals) > 1:
            for i in range(len(vitals) - 1):
                assert vitals[i]["timestamp"] <= vitals[i+1]["timestamp"]
        
        print(f"Vitals retrieved: {len(vitals)} entries")


class TestVoiceNoteIngest:
    """Test Gemini voice note parsing"""
    
    @pytest.fixture
    def admin_token(self):
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        return login_resp.json()["access_token"]
    
    def test_voice_note_ingest(self, admin_token):
        """Test POST /api/ingest/voice-note with Gemini 2.5 Flash parsing"""
        # Get a patient (case_id)
        patients_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        patient = patients_resp.json()[0]
        case_id = patient["id"]
        
        # Voice note text about ICU patient
        raw_text = """
        Patient Rajesh Kumar, 58 year old male, admitted for EDH post RTA. 
        Day 2 post craniotomy. GCS improved from 10 to 14. 
        BP stable at 130/85, HR 72, SpO2 98% on room air.
        Care plan: Continue IV antibiotics, monitor ICP, physiotherapy.
        Neurosurgery consult done, Dr. Mehta reviewed.
        Assessment: Improving neurological status, no new deficits.
        """
        
        response = requests.post(
            f"{BASE_URL}/api/ingest/voice-note",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "case_id": case_id,
                "raw_text": raw_text
            }
        )
        assert response.status_code == 200, f"Voice note ingest failed: {response.text}"
        note = response.json()
        
        # Validate response structure
        assert "id" in note
        assert "structured_data" in note
        assert "e_signature_token" in note
        assert "flagged_abbreviations" in note
        assert "dangerous_abbreviations" in note
        
        # Validate 5 NABH keys in structured_data
        sd = note["structured_data"]
        required_keys = ["reason_for_admission", "diagnosis", "care_plan", "assessments", "consultations"]
        for key in required_keys:
            assert key in sd, f"Missing NABH key: {key}"
        
        print(f"Voice note parsed successfully:")
        print(f"  - structured_data keys: {list(sd.keys())}")
        print(f"  - flagged_abbreviations: {note['flagged_abbreviations']}")
        print(f"  - dangerous_abbreviations: {note['dangerous_abbreviations']}")
        print(f"  - e_signature_token present: {bool(note['e_signature_token'])}")
        return note


class TestClinicalNotes:
    """Test clinical notes CRUD and signing"""
    
    @pytest.fixture
    def admin_token(self):
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        return login_resp.json()["access_token"]
    
    def test_create_clinical_note(self, admin_token):
        """Test POST /api/clinical-notes creates manual note"""
        # Get a patient
        patients_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        case_id = patients_resp.json()[0]["id"]
        
        response = requests.post(
            f"{BASE_URL}/api/clinical-notes",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "case_id": case_id,
                "source": "MANUAL",
                "structured_data": {
                    "reason_for_admission": "TEST_Headache and dizziness",
                    "diagnosis": "Migraine with aura",
                    "care_plan": "Pain management, hydration",
                    "assessments": "Neurological exam normal",
                    "consultations": "None required"
                },
                "raw_text": "Manual clinical note for testing"
            }
        )
        assert response.status_code == 200
        note = response.json()
        assert note["case_id"] == case_id
        assert note["source"] == "MANUAL"
        assert "e_signature_token" in note
        print(f"Clinical note created: {note['id']}")
        return note
    
    def test_sign_clinical_note(self, admin_token):
        """Test POST /api/clinical-notes/{id}/sign adds signature"""
        # First create a note
        patients_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        case_id = patients_resp.json()[0]["id"]
        
        create_resp = requests.post(
            f"{BASE_URL}/api/clinical-notes",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "case_id": case_id,
                "source": "MANUAL",
                "structured_data": {
                    "reason_for_admission": "TEST_For signing",
                    "diagnosis": "Test",
                    "care_plan": "Test",
                    "assessments": "Test",
                    "consultations": "Test"
                }
            }
        )
        note_id = create_resp.json()["id"]
        
        # Sign the note
        response = requests.post(
            f"{BASE_URL}/api/clinical-notes/{note_id}/sign",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        assert response.json()["ok"] == True
        print(f"Clinical note signed: {note_id}")
    
    def test_list_case_notes(self, admin_token):
        """Test GET /api/clinical-notes/case/{case_id} lists notes"""
        # Get a patient
        patients_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        case_id = patients_resp.json()[0]["id"]
        
        response = requests.get(
            f"{BASE_URL}/api/clinical-notes/case/{case_id}",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        notes = response.json()
        assert isinstance(notes, list)
        print(f"Case notes retrieved: {len(notes)} notes")


class TestHandover:
    """Test handover generation"""
    
    @pytest.fixture
    def admin_token(self):
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        return login_resp.json()["access_token"]
    
    def test_generate_handover(self, admin_token):
        """Test GET /api/handover/generate/icu returns timeline"""
        response = requests.get(
            f"{BASE_URL}/api/handover/generate/icu?hours=24",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        handover = response.json()
        
        # Validate structure
        assert "ward_id" in handover
        assert handover["ward_id"] == "icu"
        assert "generated_at" in handover
        assert "generated_by" in handover
        assert "window_hours" in handover
        assert "timeline" in handover
        
        # Timeline should have patients with events
        timeline = handover["timeline"]
        assert isinstance(timeline, list)
        
        for item in timeline:
            assert "patient" in item
            assert "events" in item
        
        print(f"Handover generated: {len(timeline)} patients in ICU timeline")


class TestAuditLogs:
    """Test audit log endpoints (admin only)"""
    
    @pytest.fixture
    def admin_token(self):
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        return login_resp.json()["access_token"]
    
    def test_list_audit_logs(self, admin_token):
        """Test GET /api/audit-logs returns entries with cryptographic_hash"""
        response = requests.get(
            f"{BASE_URL}/api/audit-logs",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        logs = response.json()
        assert isinstance(logs, list)
        assert len(logs) > 0
        
        # Each log should have cryptographic_hash
        for log in logs[:5]:  # Check first 5
            assert "cryptographic_hash" in log
            assert "action_type" in log
            assert "resource_type" in log
            assert "timestamp" in log
        
        print(f"Audit logs retrieved: {len(logs)} entries")
    
    def test_verify_chain_integrity(self, admin_token):
        """Test GET /api/audit-logs/verify returns integrity_ok:true"""
        response = requests.get(
            f"{BASE_URL}/api/audit-logs/verify",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        result = response.json()
        
        assert "integrity_ok" in result
        assert "total" in result
        assert "broken_count" in result
        
        # Chain should be intact
        assert result["integrity_ok"] == True, f"Chain integrity broken: {result}"
        print(f"Audit chain verified: {result['total']} entries, integrity_ok={result['integrity_ok']}")


class TestDelegation:
    """Test consultant delegation to senior resident"""
    
    def test_create_delegation(self):
        """Test POST /api/auth/delegation as consultant"""
        # Login as consultant
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": CONSULTANT_EMAIL,
            "password": CONSULTANT_PASSWORD
        })
        consultant_token = login_resp.json()["access_token"]
        
        # Get senior resident user ID
        users_resp = requests.get(
            f"{BASE_URL}/api/users?role=senior_resident",
            headers={"Authorization": f"Bearer {consultant_token}"}
        )
        sr_users = users_resp.json()
        assert len(sr_users) > 0
        sr_user_id = sr_users[0]["id"]
        
        # Create delegation
        response = requests.post(
            f"{BASE_URL}/api/auth/delegation",
            headers={"Authorization": f"Bearer {consultant_token}"},
            json={
                "to_user_id": sr_user_id,
                "hours": 8,
                "reason": "TEST_Delegation for API testing"
            }
        )
        assert response.status_code == 200
        delegation = response.json()
        
        assert delegation["to_user_id"] == sr_user_id
        assert "expires_at" in delegation  # hours is converted to expires_at
        assert "id" in delegation
        print(f"Delegation created: {delegation['id']}")
        return delegation
    
    def test_list_delegations(self):
        """Test GET /api/auth/delegations"""
        # Login as consultant
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": CONSULTANT_EMAIL,
            "password": CONSULTANT_PASSWORD
        })
        token = login_resp.json()["access_token"]
        
        response = requests.get(
            f"{BASE_URL}/api/auth/delegations",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        delegations = response.json()
        assert isinstance(delegations, list)
        print(f"Delegations listed: {len(delegations)} entries")
    
    def test_revoke_delegation(self):
        """Test DELETE /api/auth/delegation/{id}"""
        # Login as consultant
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": CONSULTANT_EMAIL,
            "password": CONSULTANT_PASSWORD
        })
        consultant_token = login_resp.json()["access_token"]
        
        # Get senior resident user ID
        users_resp = requests.get(
            f"{BASE_URL}/api/users?role=senior_resident",
            headers={"Authorization": f"Bearer {consultant_token}"}
        )
        sr_user_id = users_resp.json()[0]["id"]
        
        # Create a delegation to revoke
        create_resp = requests.post(
            f"{BASE_URL}/api/auth/delegation",
            headers={"Authorization": f"Bearer {consultant_token}"},
            json={
                "to_user_id": sr_user_id,
                "hours": 1,
                "reason": "TEST_Delegation to revoke"
            }
        )
        delegation_id = create_resp.json()["id"]
        
        # Revoke it
        response = requests.delete(
            f"{BASE_URL}/api/auth/delegation/{delegation_id}",
            headers={"Authorization": f"Bearer {consultant_token}"}
        )
        assert response.status_code == 200
        assert response.json()["ok"] == True
        print(f"Delegation revoked: {delegation_id}")


class TestAbbreviations:
    """Test abbreviation dictionary"""
    
    @pytest.fixture
    def admin_token(self):
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        return login_resp.json()["access_token"]
    
    def test_list_abbreviations(self, admin_token):
        """Test GET /api/abbreviations returns seeded list"""
        response = requests.get(
            f"{BASE_URL}/api/abbreviations",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        abbrs = response.json()
        assert isinstance(abbrs, list)
        
        # Check for expected abbreviations
        abbr_dict = {a["abbr"]: a for a in abbrs}
        expected = ["BP", "HR", "EDH", "CPAM"]
        for exp in expected:
            assert exp in abbr_dict, f"Missing abbreviation: {exp}"
        
        # Check for dangerous abbreviations
        dangerous = ["U", "QD", "cc"]
        for d in dangerous:
            if d in abbr_dict:
                assert abbr_dict[d].get("dangerous") == True
        
        print(f"Abbreviations retrieved: {len(abbrs)} entries")
    
    def test_add_abbreviation(self, admin_token):
        """Test POST /api/abbreviations adds new entry"""
        response = requests.post(
            f"{BASE_URL}/api/abbreviations",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "abbr": "TEST_ABBR",
                "full_form": "Test Abbreviation for API Testing",
                "approved": True
            }
        )
        assert response.status_code == 200
        assert response.json()["ok"] == True
        print("Abbreviation added successfully")

    def test_add_dangerous_abbreviation(self, admin_token):
        """Test POST /api/abbreviations can save dangerous entries"""
        dangerous_abbr = "TEST_DANG"
        response = requests.post(
            f"{BASE_URL}/api/abbreviations",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "abbr": dangerous_abbr,
                "full_form": "Dangerous test abbreviation",
                "approved": False,
                "dangerous": True
            }
        )
        assert response.status_code == 200
        assert response.json()["ok"] == True

        resp = requests.get(
            f"{BASE_URL}/api/abbreviations",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert resp.status_code == 200
        abbr_dict = {a["abbr"]: a for a in resp.json()}
        assert dangerous_abbr in abbr_dict
        assert abbr_dict[dangerous_abbr].get("dangerous") is True
        assert abbr_dict[dangerous_abbr].get("approved") is False
        assert abbr_dict[dangerous_abbr].get("category") == "dangerous"
        print("Dangerous abbreviation saved successfully")


class TestChat:
    """Test chat/messaging endpoints"""
    
    @pytest.fixture
    def admin_token(self):
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        return login_resp.json()["access_token"]
    
    def test_list_channels(self, admin_token):
        """Test GET /api/chat/channels returns neuro-dept with 5 threads"""
        response = requests.get(
            f"{BASE_URL}/api/chat/channels",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        channels = response.json()
        
        assert len(channels) >= 1
        neuro_channel = channels[0]
        assert neuro_channel["id"] == "neuro-dept"
        assert "threads" in neuro_channel
        assert len(neuro_channel["threads"]) == 5  # 5 wards
        
        print(f"Chat channels: {neuro_channel['id']} with {len(neuro_channel['threads'])} threads")
    
    def test_send_message_with_patient_routing(self, admin_token):
        """Test POST /api/chat/messages auto-routes to patient's ward"""
        # Get a patient
        patients_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        patient = patients_resp.json()[0]
        patient_id = patient["id"]
        patient_ward = patient["ward_id"]
        
        # Send message with patient_id
        response = requests.post(
            f"{BASE_URL}/api/chat/messages",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "channel_id": "neuro-dept",
                "thread_id": "general",  # Will be overridden by patient's ward
                "text": "TEST_Message about patient status",
                "patient_id": patient_id
            }
        )
        assert response.status_code == 200
        msg = response.json()
        
        # Thread should be auto-routed to patient's ward
        assert msg["thread_id"] == patient_ward
        assert msg["patient_id"] == patient_id
        print(f"Message sent and routed to ward: {msg['thread_id']}")
        
        # Verify via GET
        verify_resp = requests.get(
            f"{BASE_URL}/api/chat/messages/{patient_ward}",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert verify_resp.status_code == 200
        messages = verify_resp.json()
        msg_ids = [m["id"] for m in messages]
        assert msg["id"] in msg_ids
        print(f"Message verified in thread: {len(messages)} messages")


class TestOfflineSync:
    """Test offline sync endpoints"""
    
    @pytest.fixture
    def admin_token(self):
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        return login_resp.json()["access_token"]
    
    def test_offline_sync_plaintext(self, admin_token):
        """Test POST /api/sync/offline-cache with plaintext actions"""
        # Get a patient
        patients_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        patient_id = patients_resp.json()[0]["id"]
        
        timestamp = datetime.utcnow().isoformat() + "Z"
        
        response = requests.post(
            f"{BASE_URL}/api/sync/offline-cache",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "actions": [
                    {
                        "local_id": "local-chat-001",
                        "timestamp": timestamp,
                        "action": "CHAT_MESSAGE",
                        "payload": {
                            "channel_id": "neuro-dept",
                            "thread_id": "icu",
                            "text": "TEST_Offline sync chat message"
                        }
                    },
                    {
                        "local_id": "local-vitals-001",
                        "timestamp": timestamp,
                        "action": "ADD_VITALS",
                        "payload": {
                            "patient_id": patient_id,
                            "hr": 75,
                            "bp_sys": 120,
                            "bp_dia": 80
                        }
                    },
                    {
                        "local_id": "local-note-001",
                        "timestamp": timestamp,
                        "action": "CREATE_NOTE",
                        "payload": {
                            "case_id": patient_id,
                            "structured_data": {
                                "reason_for_admission": "TEST_Offline note",
                                "diagnosis": "Test",
                                "care_plan": "Test",
                                "assessments": "Test",
                                "consultations": "Test"
                            }
                        }
                    }
                ],
                "device": "test-device-001"
            }
        )
        assert response.status_code == 200
        result = response.json()
        
        assert "batch_id" in result
        assert "results" in result
        assert len(result["results"]) == 3
        
        # All should succeed
        for r in result["results"]:
            assert r["ok"] == True, f"Action failed: {r}"
        
        print(f"Offline sync completed: batch_id={result['batch_id']}, {len(result['results'])} actions")
    
    def test_offline_sync_encrypted(self, admin_token):
        """Test POST /api/sync/offline-cache with encrypted payload (AES-GCM)"""
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        import os as os_module
        
        # Get encryption secret from env (same as backend uses)
        secret = "7f2c9e1a4b8d6f3c5a9e2b7d4c1f8a6e3b9d5c2f7a4e1b8c6d9a3f5e2c7b4d1a"
        key = bytes.fromhex(secret)[:32]
        if len(key) < 32:
            key = (secret.encode()[:32]).ljust(32, b"\0")
        
        # Get a patient
        patients_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        patient_id = patients_resp.json()[0]["id"]
        
        timestamp = datetime.utcnow().isoformat() + "Z"
        
        # Create payload
        payload = {
            "actions": [
                {
                    "local_id": "encrypted-chat-001",
                    "timestamp": timestamp,
                    "action": "CHAT_MESSAGE",
                    "payload": {
                        "channel_id": "neuro-dept",
                        "thread_id": "er",
                        "text": "TEST_Encrypted offline sync message"
                    }
                }
            ]
        }
        
        # Encrypt with AES-GCM
        aesgcm = AESGCM(key)
        iv = os_module.urandom(12)
        plaintext = json.dumps(payload).encode('utf-8')
        ciphertext = aesgcm.encrypt(iv, plaintext, None)
        
        # Base64 encode
        encrypted_payload = base64.b64encode(ciphertext).decode('utf-8')
        iv_b64 = base64.b64encode(iv).decode('utf-8')
        
        response = requests.post(
            f"{BASE_URL}/api/sync/offline-cache",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "encrypted_payload": encrypted_payload,
                "iv": iv_b64,
                "device": "test-encrypted-device"
            }
        )
        assert response.status_code == 200, f"Encrypted sync failed: {response.text}"
        result = response.json()
        
        assert "batch_id" in result
        assert "results" in result
        assert len(result["results"]) == 1
        assert result["results"][0]["ok"] == True
        
        print(f"Encrypted offline sync completed: batch_id={result['batch_id']}")


class TestRBAC:
    """Test Role-Based Access Control"""
    
    def test_nurse_cannot_delete_patient(self):
        """Test nurse cannot call DELETE /api/patients/{pid} (should 403)"""
        # Login as nurse
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": NURSE_EMAIL,
            "password": NURSE_PASSWORD
        })
        nurse_token = login_resp.json()["access_token"]
        
        # Get a patient
        patients_resp = requests.get(
            f"{BASE_URL}/api/patients",
            headers={"Authorization": f"Bearer {nurse_token}"}
        )
        patient_id = patients_resp.json()[0]["id"]
        
        # Try to delete
        response = requests.delete(
            f"{BASE_URL}/api/patients/{patient_id}",
            headers={"Authorization": f"Bearer {nurse_token}"},
            json={"reason": "Unauthorized deletion attempt"}
        )
        assert response.status_code == 403
        print("Nurse correctly denied patient deletion (403)")
    
    def test_intern_cannot_create_delegation(self):
        """Test intern cannot call POST /api/auth/delegation (should 403)"""
        # Login as intern
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": INTERN_EMAIL,
            "password": INTERN_PASSWORD
        })
        intern_token = login_resp.json()["access_token"]
        
        # Try to create delegation
        response = requests.post(
            f"{BASE_URL}/api/auth/delegation",
            headers={"Authorization": f"Bearer {intern_token}"},
            json={
                "to_user_id": "some-user-id",
                "hours": 8,
                "reason": "Unauthorized delegation attempt"
            }
        )
        assert response.status_code == 403
        print("Intern correctly denied delegation creation (403)")
    
    def test_nurse_cannot_access_audit_logs(self):
        """Test nurse cannot access admin-only audit logs"""
        # Login as nurse
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": NURSE_EMAIL,
            "password": NURSE_PASSWORD
        })
        nurse_token = login_resp.json()["access_token"]
        
        response = requests.get(
            f"{BASE_URL}/api/audit-logs",
            headers={"Authorization": f"Bearer {nurse_token}"}
        )
        assert response.status_code == 403
        print("Nurse correctly denied audit log access (403)")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
