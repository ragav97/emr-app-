"""
Iteration 10 Regression Tests — Backend Refactors + New Lab Results Module

Tests:
1. Discharge module (discharge.py) — POST /api/discharge/generate, GET /api/discharge/patient/{pid},
   GET /api/discharge/{did}/pdf, GET /api/discharge/patient/{pid}/events-preview
2. Documents module (documents.py) — POST /api/documents/upload, GET /api/documents/patient/{pid},
   POST /api/documents/{id}/sign, DELETE /api/documents/{id}
3. Billing module (billing.py) — GET /api/billing/patient/{pid}, POST /api/billing/transaction,
   PUT /api/billing/patient/{pid}/insurance, POST /api/billing/claims, PATCH /api/billing/claims/{id}
4. Lab Results module (lab_results.py) — GET /api/labs/catalog, POST /api/labs, GET /api/labs/{pid},
   DELETE /api/labs/{id}
"""

import os
import pytest
import requests
import io
import uuid

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")

# Test credentials
ADMIN_EMAIL = "admin@neuroalert.in"
ADMIN_PASSWORD = "Admin@NeuroAlert2026"
CONSULTANT_EMAIL = "dr.mehta@neuroalert.in"
CONSULTANT_PASSWORD = "Consultant@2026"
NURSE_EMAIL = "nurse.sneha@neuroalert.in"
NURSE_PASSWORD = "Nurse@2026"


@pytest.fixture(scope="module")
def admin_token():
    """Get admin auth token"""
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": ADMIN_EMAIL,
        "password": ADMIN_PASSWORD
    })
    assert resp.status_code == 200, f"Admin login failed: {resp.text}"
    return resp.json().get("token")


@pytest.fixture(scope="module")
def consultant_token():
    """Get consultant auth token"""
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": CONSULTANT_EMAIL,
        "password": CONSULTANT_PASSWORD
    })
    assert resp.status_code == 200, f"Consultant login failed: {resp.text}"
    return resp.json().get("token")


@pytest.fixture(scope="module")
def nurse_token():
    """Get nurse auth token"""
    resp = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": NURSE_EMAIL,
        "password": NURSE_PASSWORD
    })
    assert resp.status_code == 200, f"Nurse login failed: {resp.text}"
    return resp.json().get("token")


@pytest.fixture(scope="module")
def test_patient_id(admin_token):
    """Get a test patient ID"""
    headers = {"Authorization": f"Bearer {admin_token}"}
    resp = requests.get(f"{BASE_URL}/api/patients", headers=headers)
    assert resp.status_code == 200, f"Failed to get patients: {resp.text}"
    patients = resp.json()
    assert len(patients) > 0, "No patients found"
    return patients[0]["id"]


# ============================================================================
# DISCHARGE MODULE TESTS (discharge.py refactored)
# ============================================================================

class TestDischargeModule:
    """Tests for refactored discharge.py module"""

    def test_events_preview_returns_events_structure(self, admin_token, test_patient_id):
        """GET /api/discharge/patient/{pid}/events-preview returns {events: [...]}"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(
            f"{BASE_URL}/api/discharge/patient/{test_patient_id}/events-preview",
            headers=headers
        )
        assert resp.status_code == 200, f"Events preview failed: {resp.text}"
        data = resp.json()
        assert "events" in data, "Response missing 'events' key"
        assert isinstance(data["events"], list), "events should be a list"
        # Each event should have at/kind/title fields
        for event in data["events"]:
            assert "at" in event, "Event missing 'at' field"
            assert "kind" in event, "Event missing 'kind' field"
            assert "title" in event, "Event missing 'title' field"

    def test_events_preview_requires_auth(self, test_patient_id):
        """GET /api/discharge/patient/{pid}/events-preview requires auth"""
        resp = requests.get(f"{BASE_URL}/api/discharge/patient/{test_patient_id}/events-preview")
        assert resp.status_code == 401, "Should require auth"

    def test_events_preview_invalid_patient(self, admin_token):
        """GET /api/discharge/patient/{pid}/events-preview returns 404 for invalid patient"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(
            f"{BASE_URL}/api/discharge/patient/invalid-patient-id/events-preview",
            headers=headers
        )
        assert resp.status_code == 404, "Should return 404 for invalid patient"

    def test_generate_discharge_creates_summary(self, admin_token, test_patient_id):
        """POST /api/discharge/generate creates discharge summary with merged events"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        payload = {
            "patient_id": test_patient_id,
            "final_diagnosis": "TEST_Acute Ischemic Stroke - MCA territory",
            "course_of_stay": "Patient admitted with left hemiparesis. Thrombolysis done within window.",
            "condition_at_discharge": "Stable, improving",
            "meds_on_discharge": [
                {"drug": "Aspirin", "dose": "75mg", "route": "PO", "frequency": "OD", "duration": "lifelong"},
                {"drug": "Atorvastatin", "dose": "40mg", "route": "PO", "frequency": "HS", "duration": "lifelong"}
            ],
            "follow_up_plan": "Neurology OPD in 2 weeks",
            "advice": "Strict BP control, avoid smoking",
            "next_review_date": "2026-02-15",
            "highlighted_events": [
                {"at": "2026-01-10T08:00:00Z", "kind": "intervention", "title": "IV tPA administered", "detail": "Within 4.5h window"}
            ],
            "set_discharge_date": False  # Don't actually discharge the patient
        }
        resp = requests.post(f"{BASE_URL}/api/discharge/generate", json=payload, headers=headers)
        assert resp.status_code == 200, f"Generate discharge failed: {resp.text}"
        data = resp.json()
        
        # Verify response structure
        assert "id" in data, "Response missing 'id'"
        assert data["patient_id"] == test_patient_id
        assert data["final_diagnosis"] == payload["final_diagnosis"]
        assert "highlighted_events" in data, "Response missing 'highlighted_events'"
        assert "e_signature_token" in data, "Response missing 'e_signature_token'"
        assert "author_id" in data
        assert "author_name" in data
        assert "created_at" in data
        
        # Store discharge ID for later tests
        TestDischargeModule.discharge_id = data["id"]

    def test_list_discharge_summaries(self, admin_token, test_patient_id):
        """GET /api/discharge/patient/{pid} lists discharge summaries"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/discharge/patient/{test_patient_id}", headers=headers)
        assert resp.status_code == 200, f"List discharge failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, list), "Response should be a list"
        # Should contain our created discharge
        if hasattr(TestDischargeModule, 'discharge_id'):
            ids = [d["id"] for d in data]
            assert TestDischargeModule.discharge_id in ids, "Created discharge not in list"

    def test_get_discharge_pdf(self, admin_token):
        """GET /api/discharge/{did}/pdf returns valid PDF"""
        if not hasattr(TestDischargeModule, 'discharge_id'):
            pytest.skip("No discharge ID from previous test")
        
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(
            f"{BASE_URL}/api/discharge/{TestDischargeModule.discharge_id}/pdf",
            headers=headers
        )
        assert resp.status_code == 200, f"Get PDF failed: {resp.text}"
        assert resp.headers.get("Content-Type") == "application/pdf", "Should return PDF content type"
        assert len(resp.content) > 1024, "PDF should be > 1KB"
        assert resp.content[:4] == b"%PDF", "Content should start with PDF magic bytes"

    def test_get_discharge_pdf_invalid_id(self, admin_token):
        """GET /api/discharge/{did}/pdf returns 404 for invalid ID"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/discharge/invalid-id/pdf", headers=headers)
        assert resp.status_code == 404, "Should return 404 for invalid discharge ID"


# ============================================================================
# DOCUMENTS MODULE TESTS (documents.py refactored)
# ============================================================================

class TestDocumentsModule:
    """Tests for refactored documents.py module"""

    def test_upload_document_consent(self, admin_token, test_patient_id):
        """POST /api/documents/upload creates document with category='consent'"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        
        # Create a small text file
        file_content = b"TEST_CONSENT_DOCUMENT\nPatient consents to treatment.\nSigned: Test Patient"
        files = {
            "file": ("test_consent.txt", io.BytesIO(file_content), "text/plain")
        }
        data = {
            "patient_id": test_patient_id,
            "category": "consent",
            "title": "TEST_Consent Form"
        }
        
        resp = requests.post(f"{BASE_URL}/api/documents/upload", files=files, data=data, headers=headers)
        assert resp.status_code == 200, f"Upload failed: {resp.text}"
        doc = resp.json()
        
        # Verify response structure
        assert "id" in doc, "Response missing 'id'"
        assert doc["patient_id"] == test_patient_id
        assert doc["category"] == "consent"
        assert "path" in doc
        assert "mime" in doc
        assert "size_bytes" in doc
        assert doc["size_bytes"] > 0
        assert "sha256" in doc
        assert "uploaded_by" in doc
        assert "uploaded_at" in doc
        assert doc["is_deleted"] == False
        
        TestDocumentsModule.doc_id = doc["id"]

    def test_upload_document_invalid_category(self, admin_token, test_patient_id):
        """POST /api/documents/upload rejects invalid category"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        file_content = b"test content"
        files = {"file": ("test.txt", io.BytesIO(file_content), "text/plain")}
        data = {"patient_id": test_patient_id, "category": "invalid_category"}
        
        resp = requests.post(f"{BASE_URL}/api/documents/upload", files=files, data=data, headers=headers)
        assert resp.status_code == 400, "Should reject invalid category"

    def test_list_documents_for_patient(self, admin_token, test_patient_id):
        """GET /api/documents/patient/{pid} lists documents"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/documents/patient/{test_patient_id}", headers=headers)
        assert resp.status_code == 200, f"List documents failed: {resp.text}"
        data = resp.json()
        assert isinstance(data, list), "Response should be a list"
        
        # Should contain our uploaded document
        if hasattr(TestDocumentsModule, 'doc_id'):
            ids = [d["id"] for d in data]
            assert TestDocumentsModule.doc_id in ids, "Uploaded document not in list"

    def test_sign_document(self, admin_token):
        """POST /api/documents/{id}/sign signs the document"""
        if not hasattr(TestDocumentsModule, 'doc_id'):
            pytest.skip("No document ID from previous test")
        
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.post(
            f"{BASE_URL}/api/documents/{TestDocumentsModule.doc_id}/sign",
            headers=headers
        )
        assert resp.status_code == 200, f"Sign document failed: {resp.text}"
        data = resp.json()
        assert data.get("ok") == True
        assert "signed_at" in data
        assert "signed_by_name" in data

    def test_delete_document_soft_delete(self, admin_token):
        """DELETE /api/documents/{id} soft-deletes the document"""
        if not hasattr(TestDocumentsModule, 'doc_id'):
            pytest.skip("No document ID from previous test")
        
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.delete(
            f"{BASE_URL}/api/documents/{TestDocumentsModule.doc_id}",
            headers=headers
        )
        assert resp.status_code == 200, f"Delete document failed: {resp.text}"
        data = resp.json()
        assert data.get("ok") == True

    def test_deleted_document_not_in_list(self, admin_token, test_patient_id):
        """Soft-deleted document should not appear in list"""
        if not hasattr(TestDocumentsModule, 'doc_id'):
            pytest.skip("No document ID from previous test")
        
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/documents/patient/{test_patient_id}", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        ids = [d["id"] for d in data]
        assert TestDocumentsModule.doc_id not in ids, "Deleted document should not appear in list"


# ============================================================================
# BILLING MODULE TESTS (billing.py refactored)
# ============================================================================

class TestBillingModule:
    """Tests for refactored billing.py module"""

    def test_get_billing_snapshot(self, admin_token, test_patient_id):
        """GET /api/billing/patient/{pid} returns full billing snapshot"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/billing/patient/{test_patient_id}", headers=headers)
        assert resp.status_code == 200, f"Get billing failed: {resp.text}"
        data = resp.json()
        
        # Verify structure
        assert "patient_id" in data
        assert data["patient_id"] == test_patient_id
        assert "summary" in data
        assert "ledger" in data
        assert "claims" in data
        assert "insurance" in data
        
        # Verify summary structure
        summary = data["summary"]
        assert "total_charges" in summary
        assert "total_payments" in summary
        assert "balance" in summary
        assert "outstanding" in summary

    def test_add_charge_transaction(self, admin_token, test_patient_id):
        """POST /api/billing/transaction adds a charge"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        payload = {
            "patient_id": test_patient_id,
            "kind": "charge",
            "amount": 5000.00,
            "description": "TEST_Room charges - ICU Day 1",
            "category": "room"
        }
        resp = requests.post(f"{BASE_URL}/api/billing/transaction", json=payload, headers=headers)
        assert resp.status_code == 200, f"Add charge failed: {resp.text}"
        data = resp.json()
        
        assert "id" in data
        assert data["kind"] == "charge"
        assert data["amount"] == 5000.00
        assert data["patient_id"] == test_patient_id
        assert "created_at" in data
        
        TestBillingModule.charge_txn_id = data["id"]

    def test_add_payment_transaction(self, admin_token, test_patient_id):
        """POST /api/billing/transaction adds a payment"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        payload = {
            "patient_id": test_patient_id,
            "kind": "payment",
            "amount": 2000.00,
            "description": "TEST_Advance payment",
            "category": "payment"
        }
        resp = requests.post(f"{BASE_URL}/api/billing/transaction", json=payload, headers=headers)
        assert resp.status_code == 200, f"Add payment failed: {resp.text}"
        data = resp.json()
        
        assert data["kind"] == "payment"
        assert data["amount"] == 2000.00
        
        TestBillingModule.payment_txn_id = data["id"]

    def test_ledger_has_running_balance(self, admin_token, test_patient_id):
        """Verify ledger entries have running_balance in chronological order"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/billing/patient/{test_patient_id}", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        
        ledger = data["ledger"]
        # Ledger should have running_balance on each entry
        for entry in ledger:
            assert "running_balance" in entry, "Ledger entry missing running_balance"

    def test_upsert_insurance(self, admin_token, test_patient_id):
        """PUT /api/billing/patient/{pid}/insurance upserts insurance info"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        payload = {
            "provider": "TEST_Star Health Insurance",
            "policy_number": "SH-2026-TEST-001",
            "coverage_amount": 500000.00,
            "deductible": 10000.00,
            "deductible_met": 5000.00,
            "policy_holder": "Test Patient",
            "group_number": "GRP-001",
            "valid_until": "2027-12-31"
        }
        resp = requests.put(
            f"{BASE_URL}/api/billing/patient/{test_patient_id}/insurance",
            json=payload, headers=headers
        )
        assert resp.status_code == 200, f"Upsert insurance failed: {resp.text}"
        data = resp.json()
        
        assert data["provider"] == payload["provider"]
        assert data["policy_number"] == payload["policy_number"]
        assert data["coverage_amount"] == payload["coverage_amount"]

    def test_get_insurance(self, admin_token, test_patient_id):
        """GET /api/billing/patient/{pid}/insurance returns insurance info"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/billing/patient/{test_patient_id}/insurance", headers=headers)
        assert resp.status_code == 200, f"Get insurance failed: {resp.text}"
        data = resp.json()
        
        # Should have the insurance we just set
        assert data.get("provider") == "TEST_Star Health Insurance"

    def test_submit_claim(self, admin_token, test_patient_id):
        """POST /api/billing/claims submits a new claim"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        payload = {
            "patient_id": test_patient_id,
            "amount": 50000.00,
            "description": "TEST_ICU admission claim",
            "status": "submitted"
        }
        resp = requests.post(f"{BASE_URL}/api/billing/claims", json=payload, headers=headers)
        assert resp.status_code == 200, f"Submit claim failed: {resp.text}"
        data = resp.json()
        
        assert "id" in data
        assert data["amount"] == 50000.00
        assert data["status"] == "submitted"
        assert "history" in data
        assert len(data["history"]) >= 1
        assert data["history"][0]["status"] == "submitted"
        
        TestBillingModule.claim_id = data["id"]

    def test_update_claim_status(self, admin_token):
        """PATCH /api/billing/claims/{id} updates status and adds history entry"""
        if not hasattr(TestBillingModule, 'claim_id'):
            pytest.skip("No claim ID from previous test")
        
        headers = {"Authorization": f"Bearer {admin_token}"}
        payload = {
            "status": "approved",
            "note": "Claim approved by insurance"
        }
        resp = requests.patch(
            f"{BASE_URL}/api/billing/claims/{TestBillingModule.claim_id}",
            json=payload, headers=headers
        )
        assert resp.status_code == 200, f"Update claim failed: {resp.text}"
        data = resp.json()
        assert data.get("ok") == True
        assert data.get("status") == "approved"


# ============================================================================
# LAB RESULTS MODULE TESTS (lab_results.py - NEW)
# ============================================================================

class TestLabResultsModule:
    """Tests for NEW lab_results.py module"""

    def test_get_catalog_returns_panels(self, admin_token):
        """GET /api/labs/catalog returns 11 panels including cbc, bmp, lft, cardiac, abg"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/labs/catalog", headers=headers)
        assert resp.status_code == 200, f"Get catalog failed: {resp.text}"
        catalog = resp.json()
        
        # Should have at least 11 panels
        assert len(catalog) >= 11, f"Expected at least 11 panels, got {len(catalog)}"
        
        # Required panels
        required_panels = ["cbc", "bmp", "lft", "cardiac", "abg"]
        for panel in required_panels:
            assert panel in catalog, f"Missing required panel: {panel}"
            assert "panel" in catalog[panel]
            assert "label" in catalog[panel]
            assert "category" in catalog[panel]
            assert "metrics" in catalog[panel]

    def test_catalog_cbc_has_expected_metrics(self, admin_token):
        """CBC panel should have hb, wbc, plt metrics with reference ranges"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/labs/catalog", headers=headers)
        assert resp.status_code == 200
        catalog = resp.json()
        
        cbc = catalog.get("cbc", {})
        metrics = cbc.get("metrics", {})
        
        # Check required CBC metrics
        assert "hb" in metrics, "CBC missing 'hb' metric"
        assert "wbc" in metrics, "CBC missing 'wbc' metric"
        assert "plt" in metrics, "CBC missing 'plt' metric"
        
        # Check reference ranges
        hb = metrics["hb"]
        assert "low" in hb and "high" in hb, "Hb missing reference range"
        
        plt = metrics["plt"]
        assert "critLow" in plt, "Platelets should have critLow threshold"

    def test_create_cbc_panel_with_auto_grading(self, admin_token, test_patient_id):
        """POST /api/labs creates CBC panel with auto-graded flags"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        payload = {
            "patient_id": test_patient_id,
            "panel": "cbc",
            "collected_at": "2026-01-15T10:00:00Z",
            "specimen": "EDTA blood",
            "note": "TEST_CBC panel for regression testing",
            "metrics": [
                {"key": "hb", "value": "8.5"},    # Low (normal 12-17.5)
                {"key": "wbc", "value": "12.3"},  # High (normal 4-11)
                {"key": "plt", "value": "42"}     # Critical low (critLow=50)
            ]
        }
        resp = requests.post(f"{BASE_URL}/api/labs", json=payload, headers=headers)
        assert resp.status_code == 200, f"Create lab panel failed: {resp.text}"
        data = resp.json()
        
        # Verify response structure
        assert "id" in data
        assert data["patient_id"] == test_patient_id
        assert data["panel"] == "cbc"
        assert data["panel_label"] == "Complete Blood Count"
        assert "metrics" in data
        assert len(data["metrics"]) == 3
        
        # Verify auto-grading
        metrics_by_key = {m["key"]: m for m in data["metrics"]}
        
        # Hb=8.5 should be flagged as "low"
        assert metrics_by_key["hb"]["flag"] == "low", f"Hb=8.5 should be 'low', got {metrics_by_key['hb']['flag']}"
        
        # WBC=12.3 should be flagged as "high"
        assert metrics_by_key["wbc"]["flag"] == "high", f"WBC=12.3 should be 'high', got {metrics_by_key['wbc']['flag']}"
        
        # Plt=42 should be flagged as "critical" (below critLow=50)
        assert metrics_by_key["plt"]["flag"] == "critical", f"Plt=42 should be 'critical', got {metrics_by_key['plt']['flag']}"
        
        TestLabResultsModule.lab_result_id = data["id"]

    def test_create_panel_unknown_panel_rejected(self, admin_token, test_patient_id):
        """POST /api/labs rejects unknown panel"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        payload = {
            "patient_id": test_patient_id,
            "panel": "unknown_panel",
            "metrics": [{"key": "test", "value": "123"}]
        }
        resp = requests.post(f"{BASE_URL}/api/labs", json=payload, headers=headers)
        assert resp.status_code == 400, "Should reject unknown panel"

    def test_create_panel_no_valid_metrics_rejected(self, admin_token, test_patient_id):
        """POST /api/labs rejects if no valid metrics provided"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        payload = {
            "patient_id": test_patient_id,
            "panel": "cbc",
            "metrics": []  # Empty metrics
        }
        resp = requests.post(f"{BASE_URL}/api/labs", json=payload, headers=headers)
        assert resp.status_code == 400, "Should reject empty metrics"

    def test_list_lab_results(self, admin_token, test_patient_id):
        """GET /api/labs/{patient_id} lists lab results"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/labs/{test_patient_id}", headers=headers)
        assert resp.status_code == 200, f"List labs failed: {resp.text}"
        data = resp.json()
        
        assert isinstance(data, list), "Response should be a list"
        
        # Should contain our created lab result
        if hasattr(TestLabResultsModule, 'lab_result_id'):
            ids = [r["id"] for r in data]
            assert TestLabResultsModule.lab_result_id in ids, "Created lab result not in list"

    def test_delete_lab_result_author_can_delete(self, admin_token):
        """DELETE /api/labs/{id} - author can soft-delete"""
        if not hasattr(TestLabResultsModule, 'lab_result_id'):
            pytest.skip("No lab result ID from previous test")
        
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.delete(
            f"{BASE_URL}/api/labs/{TestLabResultsModule.lab_result_id}",
            headers=headers
        )
        assert resp.status_code == 200, f"Delete lab result failed: {resp.text}"
        data = resp.json()
        assert data.get("ok") == True

    def test_deleted_lab_not_in_list(self, admin_token, test_patient_id):
        """Soft-deleted lab result should not appear in list"""
        if not hasattr(TestLabResultsModule, 'lab_result_id'):
            pytest.skip("No lab result ID from previous test")
        
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/labs/{test_patient_id}", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        ids = [r["id"] for r in data]
        assert TestLabResultsModule.lab_result_id not in ids, "Deleted lab result should not appear"

    def test_delete_lab_result_non_author_forbidden(self, consultant_token, admin_token, test_patient_id):
        """DELETE /api/labs/{id} - non-author (non-admin) cannot delete"""
        # First create a lab result as admin
        headers_admin = {"Authorization": f"Bearer {admin_token}"}
        payload = {
            "patient_id": test_patient_id,
            "panel": "bmp",
            "metrics": [{"key": "na", "value": "140"}]
        }
        resp = requests.post(f"{BASE_URL}/api/labs", json=payload, headers=headers_admin)
        assert resp.status_code == 200
        lab_id = resp.json()["id"]
        
        # Try to delete as consultant (not the author)
        headers_consultant = {"Authorization": f"Bearer {consultant_token}"}
        resp = requests.delete(f"{BASE_URL}/api/labs/{lab_id}", headers=headers_consultant)
        assert resp.status_code == 403, "Non-author should not be able to delete"


# ============================================================================
# RBAC TESTS
# ============================================================================

class TestRBAC:
    """Role-based access control tests"""

    def test_nurse_cannot_add_billing_transaction(self, nurse_token, test_patient_id):
        """Nurse should not be able to add billing transactions"""
        headers = {"Authorization": f"Bearer {nurse_token}"}
        payload = {
            "patient_id": test_patient_id,
            "kind": "charge",
            "amount": 100.00,
            "description": "TEST_Unauthorized charge"
        }
        resp = requests.post(f"{BASE_URL}/api/billing/transaction", json=payload, headers=headers)
        assert resp.status_code in [401, 403], "Nurse should not be able to add billing transactions"

    def test_nurse_can_view_billing(self, nurse_token, test_patient_id):
        """Nurse can view billing snapshot"""
        headers = {"Authorization": f"Bearer {nurse_token}"}
        resp = requests.get(f"{BASE_URL}/api/billing/patient/{test_patient_id}", headers=headers)
        assert resp.status_code == 200, "Nurse should be able to view billing"

    def test_nurse_can_view_labs(self, nurse_token, test_patient_id):
        """Nurse can view lab results"""
        headers = {"Authorization": f"Bearer {nurse_token}"}
        resp = requests.get(f"{BASE_URL}/api/labs/{test_patient_id}", headers=headers)
        assert resp.status_code == 200, "Nurse should be able to view labs"

    def test_nurse_can_create_labs(self, nurse_token, test_patient_id):
        """Nurse can create lab results"""
        headers = {"Authorization": f"Bearer {nurse_token}"}
        payload = {
            "patient_id": test_patient_id,
            "panel": "cbc",
            "metrics": [{"key": "hb", "value": "14.5"}]
        }
        resp = requests.post(f"{BASE_URL}/api/labs", json=payload, headers=headers)
        assert resp.status_code == 200, "Nurse should be able to create lab results"


# ============================================================================
# REGRESSION TESTS
# ============================================================================

class TestRegression:
    """Regression tests for existing functionality"""

    def test_health_endpoint(self):
        """GET /api/health returns 200"""
        resp = requests.get(f"{BASE_URL}/api/health")
        assert resp.status_code == 200

    def test_login_works(self):
        """POST /api/auth/login works"""
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        })
        assert resp.status_code == 200
        assert "token" in resp.json()

    def test_patients_list(self, admin_token):
        """GET /api/patients returns list"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/patients", headers=headers)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_wards_list(self, admin_token):
        """GET /api/wards returns list"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/wards", headers=headers)
        assert resp.status_code == 200

    def test_audit_logs_verify(self, admin_token):
        """GET /api/audit-logs/verify returns integrity check"""
        headers = {"Authorization": f"Bearer {admin_token}"}
        resp = requests.get(f"{BASE_URL}/api/audit-logs/verify", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "integrity_ok" in data
