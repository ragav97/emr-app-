"""
NeuroAlert NABH Platform - Iteration 3 Tests
Tests NEW endpoints: abbreviations count, audit/log, clinical-evidence, drug-orders, vitals insight, patient timeline
Plus key regression tests for existing endpoints.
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
DOCTOR_EMAIL = "dr.rao@neuroalert.in"
DOCTOR_PASSWORD = "Doctor@2026"
# ============================================================================
# FIXTURES
# ============================================================================
@pytest.fixture
def admin_token():
    """Get admin auth token"""
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": ADMIN_EMAIL, "password": ADMIN_PASSWORD
    })
    assert resp.status_code == 200, f"Admin login failed: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture
def consultant_token():
    """Get consultant auth token"""
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": CONSULTANT_EMAIL, "password": CONSULTANT_PASSWORD
    })
    assert resp.status_code == 200, f"Consultant login failed: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture
def doctor_token():
    """Get doctor auth token"""
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": DOCTOR_EMAIL, "password": DOCTOR_PASSWORD
    })
    assert resp.status_code == 200, f"Doctor login failed: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture
def nurse_token():
    """Get nurse auth token"""
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": NURSE_EMAIL, "password": NURSE_PASSWORD
    })
    assert resp.status_code == 200, f"Nurse login failed: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture
def patient_id(admin_token):
    """Get first patient ID for testing"""
    resp = requests.get(f"{BASE_URL}/api/patients",
                        headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    patients = resp.json()
    assert len(patients) > 0, "No patients found"
    return patients[0]["id"]


# ============================================================================
# TEST: ABBREVIATIONS COUNT (~747 total: 670 neuro + 65 general + dangerous)
# ============================================================================
class TestAbbreviationsCount:
    """Test abbreviations dictionary has expected count and entries"""
    
    def test_abbreviations_total_count(self, admin_token):
        """GET /api/abbreviations — total count should be ~747 (670 neuro + 65 general + dangerous)"""
        resp = requests.get(f"{BASE_URL}/api/abbreviations",
                            headers={"Authorization": f"Bearer {admin_token}"})
        assert resp.status_code == 200
        abbrs = resp.json()
        
        # Total should be around 747 (may vary slightly due to test additions)
        total = len(abbrs)
        assert total >= 700, f"Expected ~747 abbreviations, got {total}"
        print(f"Total abbreviations: {total}")
        
        # Count by category
        neuro_count = sum(1 for a in abbrs if a.get("category") == "neuro")
        general_count = sum(1 for a in abbrs if a.get("category") == "general")
        dangerous_count = sum(1 for a in abbrs if a.get("category") == "dangerous")
        
        print(f"  - neuro: {neuro_count}")
        print(f"  - general: {general_count}")
        print(f"  - dangerous: {dangerous_count}")
        
        # Neuro should be >= 500 (from 670 in docx)
        assert neuro_count >= 500, f"Expected >=500 neuro abbreviations, got {neuro_count}"
    
    def test_abbreviations_contains_expected_entries(self, admin_token):
        """Verify specific abbreviations exist: EDH, CPAM, NIHSS, GCS, H&H, WFNS, mRS"""
        resp = requests.get(f"{BASE_URL}/api/abbreviations",
                            headers={"Authorization": f"Bearer {admin_token}"})
        abbrs = resp.json()
        abbr_dict = {a["abbr"]: a for a in abbrs}
        
        # Check for expected neuro abbreviations
        expected_neuro = ["EDH", "NIHSS", "GCS", "H&H", "WFNS", "mRS", "SAH", "TBI", "ICP"]
        for exp in expected_neuro:
            assert exp in abbr_dict, f"Missing neuro abbreviation: {exp}"
            print(f"Found: {exp} = {abbr_dict[exp]['full_form'][:50]}...")
        
        # Check for general abbreviation (CPAM)
        assert "CPAM" in abbr_dict, "Missing general abbreviation: CPAM"
        print(f"Found: CPAM = {abbr_dict['CPAM']['full_form']}")
    
    def test_abbreviations_neuro_category_filter(self, admin_token):
        """Verify category='neuro' count >= 500"""
        resp = requests.get(f"{BASE_URL}/api/abbreviations",
                            headers={"Authorization": f"Bearer {admin_token}"})
        abbrs = resp.json()
        
        neuro_abbrs = [a for a in abbrs if a.get("category") == "neuro"]
        assert len(neuro_abbrs) >= 500, f"Expected >=500 neuro category, got {len(neuro_abbrs)}"
        print(f"Neuro category count: {len(neuro_abbrs)}")


# ============================================================================
# TEST: PUBLIC AUDIT LOG ENDPOINT (POST /api/audit/log)
# ============================================================================
class TestPublicAuditLog:
    """Test POST /api/audit/log for frontend-triggered audit entries"""
    
    def test_audit_log_export_action(self, admin_token, patient_id):
        """POST /api/audit/log as admin with EXPORT action — returns {ok:true, audit_id}"""
        resp = requests.post(f"{BASE_URL}/api/audit/log",
                             headers={"Authorization": f"Bearer {admin_token}"},
                             json={
                                 "action_type": "EXPORT",
                                 "resource_type": "CASE_SHEET",
                                 "resource_id": patient_id
                             })
        assert resp.status_code == 200, f"Audit log failed: {resp.text}"
        data = resp.json()
        
        assert data["ok"] == True
        assert "audit_id" in data
        print(f"Audit log created: audit_id={data['audit_id']}")
        return data["audit_id"]
    
    def test_audit_log_appears_in_list(self, admin_token, patient_id):
        """Verify new EXPORT audit entry appears in GET /api/audit-logs"""
        # First create an audit entry
        create_resp = requests.post(f"{BASE_URL}/api/audit/log",
                                    headers={"Authorization": f"Bearer {admin_token}"},
                                    json={
                                        "action_type": "EXPORT",
                                        "resource_type": "CASE_SHEET",
                                        "resource_id": patient_id,
                                        "metadata": {"test": "iteration3"}
                                    })
        assert create_resp.status_code == 200
        audit_id = create_resp.json()["audit_id"]
        
        # Now check it appears in audit logs
        list_resp = requests.get(f"{BASE_URL}/api/audit-logs?action_type=EXPORT",
                                 headers={"Authorization": f"Bearer {admin_token}"})
        assert list_resp.status_code == 200
        logs = list_resp.json()
        
        # Find our entry
        found = any(log.get("id") == audit_id for log in logs)
        assert found, f"Audit entry {audit_id} not found in audit logs"
        print(f"Verified audit entry {audit_id} in audit logs")
    
    def test_audit_log_unauthenticated(self, patient_id):
        """POST /api/audit/log unauthenticated — returns 401"""
        resp = requests.post(f"{BASE_URL}/api/audit/log",
                             json={
                                 "action_type": "EXPORT",
                                 "resource_type": "CASE_SHEET",
                                 "resource_id": patient_id
                             })
        assert resp.status_code == 401
        print("Unauthenticated audit log correctly rejected (401)")


# ============================================================================
# TEST: CLINICAL EVIDENCE RAG ENDPOINT (POST /api/clinical-evidence)
# ============================================================================
class TestClinicalEvidence:
    """Test POST /api/clinical-evidence powered by Gemini 2.5 Flash"""
    
    def test_clinical_evidence_with_diagnosis(self, consultant_token, patient_id):
        """POST /api/clinical-evidence with diagnosis — returns insights with sources"""
        resp = requests.post(f"{BASE_URL}/api/clinical-evidence",
                             headers={"Authorization": f"Bearer {consultant_token}"},
                             json={
                                 "patient_id": patient_id,
                                 "diagnosis": "EDH post craniotomy"
                             })
        assert resp.status_code == 200, f"Clinical evidence failed: {resp.text}"
        data = resp.json()
        
        # Validate response structure
        assert "insights" in data
        assert "watch_outs" in data
        assert isinstance(data["insights"], list)
        assert len(data["insights"]) >= 1, "Expected at least 1 insight"
        
        # Validate insight structure
        for insight in data["insights"]:
            assert "title" in insight
            assert "summary" in insight
            assert "source" in insight
            assert "confidence" in insight
            
            # Validate source structure
            source = insight["source"]
            assert "reference" in source
            assert "chapter_or_section" in source
            
            print(f"Insight: {insight['title']}")
            print(f"  Source: {source['reference']}")
            print(f"  Confidence: {insight['confidence']}")
        
        # Check at least one source references a recognized neuro text
        recognized_sources = ["Greenberg", "Youmans", "Bradley", "AANS", "AHA", "ASA", 
                              "UpToDate", "NICE", "WFNS", "NABH", "Indian Stroke"]
        found_recognized = False
        for insight in data["insights"]:
            ref = insight["source"]["reference"]
            if any(src.lower() in ref.lower() for src in recognized_sources):
                found_recognized = True
                print(f"Found recognized source: {ref}")
                break
        
        assert found_recognized, "No recognized neuro text source found in insights"
    
    def test_clinical_evidence_with_question(self, consultant_token):
        """POST /api/clinical-evidence with specific question — returns evidence-based response"""
        resp = requests.post(f"{BASE_URL}/api/clinical-evidence",
                             headers={"Authorization": f"Bearer {consultant_token}"},
                             json={
                                 "question": "Levetiracetam vs phenytoin in TBI seizure prophylaxis?"
                             })
        assert resp.status_code == 200, f"Clinical evidence failed: {resp.text}"
        data = resp.json()
        
        assert "insights" in data
        assert len(data["insights"]) >= 1, "Expected at least 1 insight for question"
        
        print(f"Question: Levetiracetam vs phenytoin in TBI seizure prophylaxis?")
        print(f"Got {len(data['insights'])} insights")
        for insight in data["insights"]:
            print(f"  - {insight['title']}: {insight['summary'][:80]}...")
    
    def test_clinical_evidence_unauthenticated(self):
        """POST /api/clinical-evidence unauthenticated — returns 401"""
        resp = requests.post(f"{BASE_URL}/api/clinical-evidence",
                             json={"diagnosis": "EDH"})
        assert resp.status_code == 401
        print("Unauthenticated clinical evidence correctly rejected (401)")
    
    def test_clinical_evidence_no_input(self, consultant_token):
        """POST /api/clinical-evidence with no input — returns 400"""
        resp = requests.post(f"{BASE_URL}/api/clinical-evidence",
                             headers={"Authorization": f"Bearer {consultant_token}"},
                             json={})
        assert resp.status_code == 400
        print("Empty clinical evidence request correctly rejected (400)")


# ============================================================================
# TEST: DRUG ORDERS (Digital MAR)
# ============================================================================
class TestDrugOrders:
    """Test drug order CRUD and administration"""
    
    def test_create_drug_order_as_doctor(self, doctor_token, patient_id):
        """POST /api/drug-orders as doctor — returns order with status='active'"""
        resp = requests.post(f"{BASE_URL}/api/drug-orders",
                             headers={"Authorization": f"Bearer {doctor_token}"},
                             json={
                                 "patient_id": patient_id,
                                 "drug": "Mannitol",
                                 "dose": "1 g/kg",
                                 "route": "IV",
                                 "frequency": "STAT",
                                 "indication": "ICP management"
                             })
        assert resp.status_code == 200, f"Create drug order failed: {resp.text}"
        order = resp.json()
        
        # Validate response
        assert order["status"] == "active"
        assert "e_signature_token" in order
        assert order["administrations"] == []
        assert order["drug"] == "Mannitol"
        assert order["dose"] == "1 g/kg"
        assert order["route"] == "IV"
        assert order["frequency"] == "STAT"
        
        print(f"Drug order created: {order['id']}")
        print(f"  Drug: {order['drug']} {order['dose']} {order['route']} {order['frequency']}")
        print(f"  Status: {order['status']}")
        print(f"  e_signature_token present: {bool(order['e_signature_token'])}")
        return order["id"]
    
    def test_list_drug_orders(self, doctor_token, patient_id):
        """GET /api/drug-orders/{patient_id} — returns list including created order"""
        # First create an order
        create_resp = requests.post(f"{BASE_URL}/api/drug-orders",
                                    headers={"Authorization": f"Bearer {doctor_token}"},
                                    json={
                                        "patient_id": patient_id,
                                        "drug": "TEST_Levetiracetam",
                                        "dose": "500 mg",
                                        "route": "IV",
                                        "frequency": "BID"
                                    })
        assert create_resp.status_code == 200
        order_id = create_resp.json()["id"]
        
        # List orders
        list_resp = requests.get(f"{BASE_URL}/api/drug-orders/{patient_id}",
                                 headers={"Authorization": f"Bearer {doctor_token}"})
        assert list_resp.status_code == 200
        orders = list_resp.json()
        
        assert isinstance(orders, list)
        order_ids = [o["id"] for o in orders]
        assert order_id in order_ids, "Created order not found in list"
        print(f"Drug orders for patient: {len(orders)} orders")
    
    def test_administer_drug_as_nurse(self, doctor_token, nurse_token, patient_id):
        """POST /api/drug-orders/{order_id}/administer as nurse — returns administration entry"""
        # First create an order as doctor
        create_resp = requests.post(f"{BASE_URL}/api/drug-orders",
                                    headers={"Authorization": f"Bearer {doctor_token}"},
                                    json={
                                        "patient_id": patient_id,
                                        "drug": "TEST_Paracetamol",
                                        "dose": "1 g",
                                        "route": "IV",
                                        "frequency": "QID"
                                    })
        assert create_resp.status_code == 200
        order_id = create_resp.json()["id"]
        
        # Administer as nurse
        admin_resp = requests.post(f"{BASE_URL}/api/drug-orders/{order_id}/administer",
                                   headers={"Authorization": f"Bearer {nurse_token}"},
                                   json={"status": "given"})
        assert admin_resp.status_code == 200, f"Administer failed: {admin_resp.text}"
        entry = admin_resp.json()
        
        # Validate administration entry
        assert "nurse_id" in entry
        assert "nurse_name" in entry
        assert "e_signature_token" in entry
        assert entry["status"] == "given"
        
        print(f"Administration recorded: {entry['id']}")
        print(f"  Nurse: {entry['nurse_name']}")
        print(f"  Status: {entry['status']}")
        print(f"  e_signature_token present: {bool(entry['e_signature_token'])}")
        
        # Verify administration appears in order
        verify_resp = requests.get(f"{BASE_URL}/api/drug-orders/{patient_id}",
                                   headers={"Authorization": f"Bearer {nurse_token}"})
        orders = verify_resp.json()
        order = next((o for o in orders if o["id"] == order_id), None)
        assert order is not None
        assert len(order["administrations"]) >= 1
        print(f"Verified: order has {len(order['administrations'])} administration(s)")
    
    def test_update_order_status_to_held(self, consultant_token, patient_id):
        """PATCH /api/drug-orders/{order_id}/status as consultant — updates to 'held'"""
        # Create order
        create_resp = requests.post(f"{BASE_URL}/api/drug-orders",
                                    headers={"Authorization": f"Bearer {consultant_token}"},
                                    json={
                                        "patient_id": patient_id,
                                        "drug": "TEST_Phenytoin",
                                        "dose": "100 mg",
                                        "route": "IV",
                                        "frequency": "TID"
                                    })
        assert create_resp.status_code == 200
        order_id = create_resp.json()["id"]
        
        # Update status to held
        update_resp = requests.patch(f"{BASE_URL}/api/drug-orders/{order_id}/status",
                                     headers={"Authorization": f"Bearer {consultant_token}"},
                                     json={"status": "held"})
        assert update_resp.status_code == 200
        assert update_resp.json()["status"] == "held"
        print(f"Order {order_id} status updated to 'held'")
        return order_id
    
    def test_administer_held_order_fails(self, consultant_token, nurse_token, patient_id):
        """POST /api/drug-orders/{order_id}/administer on held order — returns 400"""
        # Create and hold order
        create_resp = requests.post(f"{BASE_URL}/api/drug-orders",
                                    headers={"Authorization": f"Bearer {consultant_token}"},
                                    json={
                                        "patient_id": patient_id,
                                        "drug": "TEST_HeldDrug",
                                        "dose": "50 mg",
                                        "route": "PO",
                                        "frequency": "OD"
                                    })
        order_id = create_resp.json()["id"]
        
        # Hold the order
        requests.patch(f"{BASE_URL}/api/drug-orders/{order_id}/status",
                       headers={"Authorization": f"Bearer {consultant_token}"},
                       json={"status": "held"})
        
        # Try to administer
        admin_resp = requests.post(f"{BASE_URL}/api/drug-orders/{order_id}/administer",
                                   headers={"Authorization": f"Bearer {nurse_token}"},
                                   json={"status": "given"})
        assert admin_resp.status_code == 400
        print("Administering held order correctly rejected (400)")
    
    def test_nurse_cannot_create_drug_order(self, nurse_token, patient_id):
        """RBAC: nurse trying POST /api/drug-orders must 403"""
        resp = requests.post(f"{BASE_URL}/api/drug-orders",
                             headers={"Authorization": f"Bearer {nurse_token}"},
                             json={
                                 "patient_id": patient_id,
                                 "drug": "Unauthorized",
                                 "dose": "1 mg",
                                 "route": "IV",
                                 "frequency": "STAT"
                             })
        assert resp.status_code == 403
        print("Nurse correctly denied drug order creation (403)")


# ============================================================================
# TEST: VITALS INSIGHT ENDPOINT
# ============================================================================
class TestVitalsInsight:
    """Test GET /api/vitals/{pid}/insight/{metric}"""
    
    def test_vitals_insight_hr(self, admin_token, patient_id):
        """GET /api/vitals/{patient_id}/insight/hr?hours=48 — returns trend and insight"""
        resp = requests.get(f"{BASE_URL}/api/vitals/{patient_id}/insight/hr?hours=48",
                            headers={"Authorization": f"Bearer {admin_token}"})
        assert resp.status_code == 200, f"Vitals insight failed: {resp.text}"
        data = resp.json()
        
        # Validate response structure
        assert data["metric"] == "hr"
        assert data["label"] == "Heart Rate"
        assert data["unit"] == "bpm"
        assert "normal_range" in data
        assert data["normal_range"]["low"] == 60
        assert data["normal_range"]["high"] == 100
        assert "latest" in data
        assert "trend" in data
        assert data["trend"] in ["stable", "rising", "falling"]
        assert "series" in data
        assert isinstance(data["series"], list)
        assert "insight" in data
        assert len(data["insight"]) >= 10, f"Insight too short: {data['insight']}"
        
        print(f"HR Insight:")
        print(f"  Latest: {data['latest']} {data['unit']}")
        print(f"  Trend: {data['trend']}")
        print(f"  Series points: {len(data['series'])}")
        print(f"  Insight: {data['insight'][:100]}...")
    
    def test_vitals_insight_gcs(self, admin_token, patient_id):
        """GET /api/vitals/{patient_id}/insight/gcs — returns /15 unit and clinical insight"""
        resp = requests.get(f"{BASE_URL}/api/vitals/{patient_id}/insight/gcs",
                            headers={"Authorization": f"Bearer {admin_token}"})
        assert resp.status_code == 200, f"GCS insight failed: {resp.text}"
        data = resp.json()
        
        assert data["metric"] == "gcs"
        assert data["unit"] == "/15"
        assert "insight" in data
        assert len(data["insight"]) >= 10
        
        print(f"GCS Insight:")
        print(f"  Latest: {data['latest']}{data['unit']}")
        print(f"  Trend: {data['trend']}")
        print(f"  Insight: {data['insight'][:100]}...")
    
    def test_vitals_insight_unknown_metric(self, admin_token, patient_id):
        """GET /api/vitals/{patient_id}/insight/foo — returns 400 (unknown metric)"""
        resp = requests.get(f"{BASE_URL}/api/vitals/{patient_id}/insight/foo",
                            headers={"Authorization": f"Bearer {admin_token}"})
        assert resp.status_code == 400
        print("Unknown metric 'foo' correctly rejected (400)")
    
    def test_vitals_insight_bp_sys(self, admin_token, patient_id):
        """GET /api/vitals/{patient_id}/insight/bp_sys — returns BP insight"""
        resp = requests.get(f"{BASE_URL}/api/vitals/{patient_id}/insight/bp_sys",
                            headers={"Authorization": f"Bearer {admin_token}"})
        assert resp.status_code == 200
        data = resp.json()
        
        assert data["metric"] == "bp_sys"
        assert data["unit"] == "mmHg"
        print(f"BP Systolic: {data['latest']} {data['unit']}, trend: {data['trend']}")


# ============================================================================
# TEST: PATIENT TIMELINE
# ============================================================================
class TestPatientTimeline:
    """Test GET /api/patients/{pid}/timeline"""
    
    def test_patient_timeline(self, admin_token, patient_id):
        """GET /api/patients/{patient_id}/timeline?hours=168 — returns events with significant flag"""
        resp = requests.get(f"{BASE_URL}/api/patients/{patient_id}/timeline?hours=168",
                            headers={"Authorization": f"Bearer {admin_token}"})
        assert resp.status_code == 200, f"Timeline failed: {resp.text}"
        data = resp.json()
        
        # Validate response structure
        assert "events" in data
        assert isinstance(data["events"], list)
        
        events = data["events"]
        print(f"Timeline: {len(events)} events")
        
        # Count event kinds
        kinds = {}
        for e in events:
            assert "kind" in e
            assert "at" in e
            assert "significant" in e
            assert isinstance(e["significant"], bool)
            assert "data" in e
            
            kind = e["kind"]
            kinds[kind] = kinds.get(kind, 0) + 1
        
        print(f"Event kinds: {kinds}")
        
        # Should have at least one event type (vitals are seeded)
        assert len(events) > 0, "Expected at least some events"
        
        # Check significant flag logic: GCS<13 or alerts should be significant
        for e in events:
            if e["kind"] == "vitals":
                gcs = e["data"].get("gcs")
                if gcs is not None and gcs < 13:
                    assert e["significant"] == True, f"GCS {gcs} should be significant"
            if e["kind"] == "alert":
                assert e["significant"] == True, "Alerts should always be significant"
    
    def test_patient_timeline_admission_event(self, admin_token, patient_id):
        """Verify admission event is included and marked significant"""
        resp = requests.get(f"{BASE_URL}/api/patients/{patient_id}/timeline?hours=720",
                            headers={"Authorization": f"Bearer {admin_token}"})
        assert resp.status_code == 200
        events = resp.json()["events"]
        
        admission_events = [e for e in events if e["kind"] == "admission"]
        if admission_events:
            assert admission_events[0]["significant"] == True
            print(f"Admission event found and marked significant")
        else:
            print("No admission event in timeline window (may be older)")


# ============================================================================
# TEST: REGRESSION - KEY EXISTING ENDPOINTS
# ============================================================================
class TestRegression:
    """Regression tests for existing endpoints"""
    
    def test_auth_login(self):
        """Regression: POST /api/auth/login still works"""
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL, "password": ADMIN_PASSWORD
        })
        assert resp.status_code == 200
        assert "access_token" in resp.json()
        print("Regression: auth/login OK")
    
    def test_voice_note_ingest(self, admin_token, patient_id):
        """Regression: POST /api/ingest/voice-note still works"""
        resp = requests.post(f"{BASE_URL}/api/ingest/voice-note",
                             headers={"Authorization": f"Bearer {admin_token}"},
                             json={
                                 "case_id": patient_id,
                                 "raw_text": "Patient stable, GCS 15, BP 120/80"
                             })
        assert resp.status_code == 200
        assert "structured_data" in resp.json()
        print("Regression: voice-note ingest OK")
    
    def test_live_update(self, admin_token, patient_id):
        """Regression: POST /api/case/{pid}/live-update still works"""
        resp = requests.post(f"{BASE_URL}/api/case/{patient_id}/live-update",
                             headers={"Authorization": f"Bearer {admin_token}"},
                             json={"text": "BP 130/85, HR 72"})
        assert resp.status_code == 200
        assert "applied" in resp.json()
        print("Regression: live-update OK")
    
    def test_patient_bot(self, admin_token, patient_id):
        """Regression: POST /api/chat/patient-bot still works"""
        resp = requests.post(f"{BASE_URL}/api/chat/patient-bot",
                             headers={"Authorization": f"Bearer {admin_token}"},
                             json={
                                 "patient_id": patient_id,
                                 "message": "What is the patient's current GCS?"
                             })
        assert resp.status_code == 200
        data = resp.json()
        assert "reply" in data
        assert len(data["reply"]) > 10
        print("Regression: patient-bot OK")
    
    def test_audit_logs_verify(self, admin_token):
        """Regression: GET /api/audit-logs/verify returns integrity_ok=true"""
        resp = requests.get(f"{BASE_URL}/api/audit-logs/verify",
                            headers={"Authorization": f"Bearer {admin_token}"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["integrity_ok"] == True
        print(f"Regression: audit chain integrity OK ({data['total']} entries)")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
