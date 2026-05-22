"""
Iteration 9 - OPD Module Tests
Tests for:
1. Imaging upload (POST /api/opd/imaging/upload)
2. Imaging list (GET /api/opd/imaging/{patient_id})
3. Imaging file fetch (GET /api/opd/imaging/file/{file_id})
4. Vision AI analyze (POST /api/opd/imaging/{file_id}/analyze)
5. OPD Note CRUD (POST /api/opd/notes, GET /api/opd/notes/{patient_id})
6. OPD PDF export (GET /api/opd/notes/{note_id}/pdf)
7. Pharmacy routing (POST /api/opd/pharmacy/send)
8. Audit chain verification
9. RBAC verification (nurse can use OPD endpoints)
10. Regression tests for existing features
"""

import pytest
import requests
import os
import io
from typing import Any, Dict, Optional
from PIL import Image

from . import _creds


class _OpdTestState:
    uploaded_image_id: Optional[str] = None
    uploaded_image_patient_id: Optional[str] = None
    vision_ai_result: Optional[Dict[str, Any]] = None
    opd_note_id: Optional[str] = None
    opd_note_patient_id: Optional[str] = None
    nurse_uploaded_image_id: Optional[str] = None


STATE = _OpdTestState()
from ._creds import (
    ADMIN_EMAIL, ADMIN_PASSWORD, CONSULTANT_EMAIL, CONSULTANT_PASSWORD,
    SR_RESIDENT_EMAIL, SR_RESIDENT_PASSWORD,
    NURSE_EMAIL, NURSE_PASSWORD, INTERN_EMAIL, INTERN_PASSWORD,
)

BASE_URL = _creds.require_base_url()

ADMIN_CREDS = {"email": "admin@neuroalert.in", "password": "Admin@NeuroAlert2026"}
CONSULTANT_CREDS = {"email": "dr.mehta@neuroalert.in", "password": "Consultant@2026"}
NURSE_CREDS = {"email": "nurse.sneha@neuroalert.in", "password": "Nurse@2026"}


@pytest.fixture(scope="module")
def admin_session():
    """Login as admin and return session with token"""
    session = requests.Session()
    resp = session.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS)
    assert resp.status_code == 200, f"Admin login failed: {resp.text}"
    token = resp.json().get("access_token")
    session.headers.update({"Authorization": f"Bearer {token}"})
    return session


@pytest.fixture(scope="module")
def consultant_session():
    """Login as consultant and return session with token"""
    session = requests.Session()
    resp = session.post(f"{BASE_URL}/api/auth/login", json=CONSULTANT_CREDS)
    assert resp.status_code == 200, f"Consultant login failed: {resp.text}"
    token = resp.json().get("access_token")
    session.headers.update({"Authorization": f"Bearer {token}"})
    return session


@pytest.fixture(scope="module")
def nurse_session():
    """Login as nurse and return session with token"""
    session = requests.Session()
    resp = session.post(f"{BASE_URL}/api/auth/login", json=NURSE_CREDS)
    assert resp.status_code == 200, f"Nurse login failed: {resp.text}"
    token = resp.json().get("access_token")
    session.headers.update({"Authorization": f"Bearer {token}"})
    return session


@pytest.fixture(scope="module")
def test_patient(admin_session):
    """Get a test patient for OPD tests"""
    resp = admin_session.get(f"{BASE_URL}/api/patients")
    assert resp.status_code == 200
    patients = resp.json()
    assert len(patients) > 0, "No patients found for testing"
    return patients[0]


@pytest.fixture(scope="module")
def test_png_bytes():
    """Generate a test PNG image in memory"""
    img = Image.new('RGB', (400, 300), color='white')
    # Add some content to make it more realistic
    from PIL import ImageDraw
    draw = ImageDraw.Draw(img)
    draw.rectangle([50, 50, 350, 250], outline='black', width=2)
    draw.text((100, 130), "Test X-Ray Image", fill='black')
    
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return buf.read()


@pytest.fixture(scope="module")
def test_pdf_bytes():
    """Generate a minimal PDF for testing non-image analyze"""
    # Minimal valid PDF
    pdf_content = b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [3 0 R] /Count 1 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>
endobj
xref
0 4
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
trailer
<< /Size 4 /Root 1 0 R >>
startxref
196
%%EOF"""
    return pdf_content


class TestImagingUpload:
    """Tests for POST /api/opd/imaging/upload"""
    
    def test_upload_png_success(self, consultant_session, test_patient, test_png_bytes):
        """Upload a PNG image successfully"""
        files = {'file': ('test_xray.png', io.BytesIO(test_png_bytes), 'image/png')}
        data = {'patient_id': test_patient['id']}
        
        resp = consultant_session.post(
            f"{BASE_URL}/api/opd/imaging/upload",
            files=files,
            data=data
        )
        
        assert resp.status_code == 200, f"Upload failed: {resp.text}"
        result = resp.json()
        
        # Verify response structure
        assert 'id' in result
        assert result['patient_id'] == test_patient['id']
        assert 'uhid' in result
        assert 'path' in result
        assert result['mime'] == 'image/png'
        assert 'size_bytes' in result
        assert result['size_bytes'] > 0
        assert 'sha256' in result
        assert len(result['sha256']) == 64  # SHA256 hex length
        assert result['original_name'] == 'test_xray.png'
        assert 'uploaded_by' in result
        
        # Store for later tests
        STATE.uploaded_image_id = result['id']
        STATE.uploaded_image_patient_id = test_patient['id']
    
    def test_upload_unsupported_extension_400(self, consultant_session, test_patient):
        """Upload with unsupported extension (.exe) returns 400"""
        files = {'file': ('malware.exe', io.BytesIO(b'fake exe content'), 'application/octet-stream')}
        data = {'patient_id': test_patient['id']}
        
        resp = consultant_session.post(
            f"{BASE_URL}/api/opd/imaging/upload",
            files=files,
            data=data
        )
        
        assert resp.status_code == 400, f"Expected 400, got {resp.status_code}: {resp.text}"
        assert 'unsupported_extension' in resp.text.lower()
    
    def test_upload_invalid_patient_404(self, consultant_session, test_png_bytes):
        """Upload with non-existent patient returns 404"""
        files = {'file': ('test.png', io.BytesIO(test_png_bytes), 'image/png')}
        data = {'patient_id': 'nonexistent-patient-id'}
        
        resp = consultant_session.post(
            f"{BASE_URL}/api/opd/imaging/upload",
            files=files,
            data=data
        )
        
        assert resp.status_code == 404
    
    def test_upload_without_auth_401(self, test_patient, test_png_bytes):
        """Upload without authentication returns 401"""
        files = {'file': ('test.png', io.BytesIO(test_png_bytes), 'image/png')}
        data = {'patient_id': test_patient['id']}
        
        resp = requests.post(
            f"{BASE_URL}/api/opd/imaging/upload",
            files=files,
            data=data
        )
        
        assert resp.status_code == 401


class TestImagingList:
    """Tests for GET /api/opd/imaging/{patient_id}"""
    
    def test_list_imaging_success(self, consultant_session):
        """List imaging for a patient"""
        patient_id = STATE.uploaded_image_patient_id
        
        resp = consultant_session.get(f"{BASE_URL}/api/opd/imaging/{patient_id}")
        
        assert resp.status_code == 200
        result = resp.json()
        assert isinstance(result, list)
        assert len(result) > 0
        
        # Verify the uploaded image is in the list
        image_ids = [img['id'] for img in result]
        assert STATE.uploaded_image_id in image_ids
        
        # Verify sorted by uploaded_at desc (most recent first)
        if len(result) > 1:
            for i in range(len(result) - 1):
                assert result[i]['uploaded_at'] >= result[i+1]['uploaded_at']
    
    def test_list_imaging_empty_patient(self, consultant_session):
        """List imaging for patient with no images returns empty list"""
        resp = consultant_session.get(f"{BASE_URL}/api/opd/imaging/nonexistent-patient")
        
        assert resp.status_code == 200
        assert resp.json() == []
    
    def test_list_imaging_without_auth_401(self):
        """List imaging without auth returns 401"""
        resp = requests.get(f"{BASE_URL}/api/opd/imaging/some-patient-id")
        assert resp.status_code == 401


class TestImagingFileFetch:
    """Tests for GET /api/opd/imaging/file/{file_id}"""
    
    def test_fetch_file_success(self, consultant_session):
        """Fetch uploaded file successfully"""
        file_id = STATE.uploaded_image_id
        
        resp = consultant_session.get(f"{BASE_URL}/api/opd/imaging/file/{file_id}")
        
        assert resp.status_code == 200
        assert resp.headers.get('content-type') == 'image/png'
        assert len(resp.content) > 0
        
        # Verify it's a valid PNG (starts with PNG signature)
        assert resp.content[:8] == b'\x89PNG\r\n\x1a\n'
    
    def test_fetch_file_not_found_404(self, consultant_session):
        """Fetch non-existent file returns 404"""
        resp = consultant_session.get(f"{BASE_URL}/api/opd/imaging/file/nonexistent-file-id")
        
        assert resp.status_code == 404
    
    def test_fetch_file_without_auth_401(self):
        """Fetch file without auth returns 401"""
        resp = requests.get(f"{BASE_URL}/api/opd/imaging/file/some-file-id")
        assert resp.status_code == 401


class TestVisionAIAnalyze:
    """Tests for POST /api/opd/imaging/{file_id}/analyze"""
    
    def test_analyze_image_success(self, consultant_session):
        """Analyze an image with Vision AI (Gemini 2.5 Flash)"""
        file_id = STATE.uploaded_image_id
        
        resp = consultant_session.post(
            f"{BASE_URL}/api/opd/imaging/{file_id}/analyze",
            json={"question": "Describe any abnormalities visible in this image."}
        )
        
        assert resp.status_code == 200, f"Analyze failed: {resp.text}"
        result = resp.json()
        
        # Verify response structure
        assert 'summary' in result
        assert 'findings' in result
        assert isinstance(result['findings'], list)
        assert 'confidence' in result
        assert 'disclaimer' in result
        assert 'model' in result
        
        # CRITICAL: Disclaimer MUST contain 'Radiologist/Consultant'
        assert 'Radiologist/Consultant' in result['disclaimer'], \
            f"Disclaimer missing required text: {result['disclaimer']}"
        
        # Model should be gemini-2.5-flash for images
        assert result['model'] == 'gemini-2.5-flash', f"Expected gemini-2.5-flash, got {result['model']}"
        
        # Store for verification
        STATE.vision_ai_result = result
    
    def test_analyze_stores_result_on_imaging_row(self, consultant_session):
        """Verify vision_ai.result is stored on the imaging document"""
        patient_id = STATE.uploaded_image_patient_id
        file_id = STATE.uploaded_image_id
        
        resp = consultant_session.get(f"{BASE_URL}/api/opd/imaging/{patient_id}")
        assert resp.status_code == 200
        
        images = resp.json()
        target_image = next((img for img in images if img['id'] == file_id), None)
        assert target_image is not None
        
        # Verify vision_ai field is populated
        assert target_image.get('vision_ai') is not None
        assert 'result' in target_image['vision_ai']
        assert 'analyzed_at' in target_image['vision_ai']
        assert 'analyzed_by' in target_image['vision_ai']
    
    def test_analyze_nonexistent_file_404(self, consultant_session):
        """Analyze non-existent file returns 404"""
        resp = consultant_session.post(
            f"{BASE_URL}/api/opd/imaging/nonexistent-file/analyze",
            json={"question": "test"}
        )
        assert resp.status_code == 404
    
    def test_analyze_without_auth_401(self):
        """Analyze without auth returns 401"""
        resp = requests.post(
            f"{BASE_URL}/api/opd/imaging/some-file/analyze",
            json={"question": "test"}
        )
        assert resp.status_code == 401


class TestVisionAINonImage:
    """Tests for Vision AI with non-image files (PDF)"""
    
    def test_upload_pdf_and_analyze_returns_skipped(self, consultant_session, test_patient, test_pdf_bytes):
        """Upload PDF and analyze returns model='skipped' with disclaimer"""
        # Upload PDF
        files = {'file': ('report.pdf', io.BytesIO(test_pdf_bytes), 'application/pdf')}
        data = {'patient_id': test_patient['id']}
        
        upload_resp = consultant_session.post(
            f"{BASE_URL}/api/opd/imaging/upload",
            files=files,
            data=data
        )
        assert upload_resp.status_code == 200
        pdf_file_id = upload_resp.json()['id']
        
        # Analyze PDF
        analyze_resp = consultant_session.post(
            f"{BASE_URL}/api/opd/imaging/{pdf_file_id}/analyze",
            json={"question": "Analyze this document"}
        )
        
        assert analyze_resp.status_code == 200
        result = analyze_resp.json()
        
        # For non-image, model should be 'skipped'
        assert result['model'] == 'skipped', f"Expected 'skipped', got {result['model']}"
        
        # Disclaimer MUST still contain 'Radiologist/Consultant'
        assert 'Radiologist/Consultant' in result['disclaimer'], \
            f"Disclaimer missing required text: {result['disclaimer']}"
        
        # Summary should indicate preview/review required
        assert 'preview' in result['summary'].lower() or 'review' in result['summary'].lower()


class TestOpdNoteCRUD:
    """Tests for OPD Note CRUD operations"""
    
    def test_create_opd_note_success(self, consultant_session, test_patient):
        """Create an OPD note with full payload"""
        note_payload = {
            "patient_id": test_patient['id'],
            "chief_complaints": "Headache and dizziness for 3 days",
            "chief_complaints_tags": ["headache", "dizziness", "vertigo"],
            "hopi": "Patient reports sudden onset of headache 3 days ago, associated with mild vertigo. No nausea or vomiting.",
            "examination": "Alert and oriented. Cranial nerves intact. No focal neurological deficits.",
            "exam_tags": {"BP": "130/85", "HR": "78", "GCS": "15/15"},
            "additional_comments": "Recommend MRI brain to rule out structural lesions.",
            "investigations": [
                {"category": "Imaging", "name": "MRI Brain", "note": "With contrast"},
                {"category": "Lab", "name": "CBC", "note": "Routine"}
            ],
            "diagnosis": "Tension-type headache, rule out vestibular migraine",
            "plan": "1. MRI Brain with contrast\n2. Tab Paracetamol 500mg TDS x 5 days\n3. Review after MRI",
            "prescriptions": [
                {"drug": "Paracetamol", "dose": "500mg", "route": "Oral", "frequency": "TDS", "duration": "5 days"},
                {"drug": "Betahistine", "dose": "16mg", "route": "Oral", "frequency": "BD", "duration": "7 days"}
            ],
            "follow_up_date": "2026-04-25",
            "imaging_ids": [STATE.uploaded_image_id]
        }
        
        resp = consultant_session.post(f"{BASE_URL}/api/opd/notes", json=note_payload)
        
        assert resp.status_code == 200, f"Create note failed: {resp.text}"
        result = resp.json()
        
        # Verify response structure
        assert 'id' in result
        assert result['type'] == 'opd'
        assert 'uhid' in result
        assert 'e_signature_token' in result
        assert 'author_id' in result
        assert 'author_name' in result
        assert 'author_role' in result
        assert 'created_at' in result
        
        # Verify all sent fields are returned
        assert result['chief_complaints'] == note_payload['chief_complaints']
        assert result['diagnosis'] == note_payload['diagnosis']
        assert result['prescriptions'] == note_payload['prescriptions']
        assert result['follow_up_date'] == note_payload['follow_up_date']
        assert result['imaging_ids'] == note_payload['imaging_ids']
        
        # Store for later tests
        STATE.opd_note_id = result['id']
        STATE.opd_note_patient_id = test_patient['id']
    
    def test_list_opd_notes_success(self, consultant_session):
        """List OPD notes for a patient"""
        patient_id = STATE.opd_note_patient_id
        
        resp = consultant_session.get(f"{BASE_URL}/api/opd/notes/{patient_id}")
        
        assert resp.status_code == 200
        result = resp.json()
        assert isinstance(result, list)
        assert len(result) > 0
        
        # Verify the created note is in the list
        note_ids = [n['id'] for n in result]
        assert STATE.opd_note_id in note_ids
        
        # Verify sorted by created_at desc
        if len(result) > 1:
            for i in range(len(result) - 1):
                assert result[i]['created_at'] >= result[i+1]['created_at']
    
    def test_create_note_invalid_patient_404(self, consultant_session):
        """Create note with invalid patient returns 404"""
        resp = consultant_session.post(
            f"{BASE_URL}/api/opd/notes",
            json={"patient_id": "nonexistent-patient"}
        )
        assert resp.status_code == 404
    
    def test_create_note_without_auth_401(self, test_patient):
        """Create note without auth returns 401"""
        resp = requests.post(
            f"{BASE_URL}/api/opd/notes",
            json={"patient_id": test_patient['id']}
        )
        assert resp.status_code == 401


class TestOpdPdfExport:
    """Tests for GET /api/opd/notes/{note_id}/pdf"""
    
    def test_export_pdf_success(self, consultant_session):
        """Export OPD note as PDF"""
        note_id = STATE.opd_note_id
        
        resp = consultant_session.get(f"{BASE_URL}/api/opd/notes/{note_id}/pdf")
        
        assert resp.status_code == 200
        assert resp.headers.get('content-type') == 'application/pdf'
        
        # Verify it's a valid PDF (starts with %PDF)
        assert resp.content[:4] == b'%PDF', "Response is not a valid PDF"
        
        # Verify Content-Disposition header
        content_disp = resp.headers.get('content-disposition', '')
        assert 'attachment' in content_disp
        assert 'opd_' in content_disp
    
    def test_export_pdf_creates_audit_entry(self, admin_session):
        """Verify PDF export creates audit entry with metadata.kind='opd_pdf'"""
        resp = admin_session.get(
            f"{BASE_URL}/api/audit-logs",
            params={"resource_id": STATE.opd_note_id, "action_type": "EXPORT", "limit": 10}
        )
        
        assert resp.status_code == 200
        logs = resp.json()
        
        # Find the EXPORT audit entry
        export_logs = [l for l in logs if l.get('action_type') == 'EXPORT']
        assert len(export_logs) > 0, "No EXPORT audit entry found"
        
        # Verify metadata.kind='opd_pdf'
        opd_pdf_logs = [l for l in export_logs if l.get('metadata', {}).get('kind') == 'opd_pdf']
        assert len(opd_pdf_logs) > 0, "No audit entry with metadata.kind='opd_pdf' found"
    
    def test_export_pdf_nonexistent_note_404(self, consultant_session):
        """Export PDF for non-existent note returns 404"""
        resp = consultant_session.get(f"{BASE_URL}/api/opd/notes/nonexistent-note/pdf")
        assert resp.status_code == 404
    
    def test_export_pdf_without_auth_401(self):
        """Export PDF without auth returns 401"""
        resp = requests.get(f"{BASE_URL}/api/opd/notes/some-note/pdf")
        assert resp.status_code == 401


class TestPharmacyRouting:
    """Tests for POST /api/opd/pharmacy/send"""
    
    def test_send_to_pharmacy_success(self, consultant_session):
        """Send prescriptions to pharmacy"""
        resp = consultant_session.post(
            f"{BASE_URL}/api/opd/pharmacy/send",
            json={"note_id": STATE.opd_note_id}
        )
        
        assert resp.status_code == 200, f"Pharmacy send failed: {resp.text}"
        result = resp.json()
        
        # Verify response structure
        assert result['status'] == 'ROUTED'
        assert 'prescriptions' in result
        assert isinstance(result['prescriptions'], list)
        assert len(result['prescriptions']) > 0
        assert 'pharmacy_id' in result
        assert 'e_signature_token' in result
    
    def test_send_to_pharmacy_no_prescriptions_400(self, consultant_session, test_patient):
        """Send to pharmacy with note having no prescriptions returns 400"""
        # Create a note without prescriptions
        note_resp = consultant_session.post(
            f"{BASE_URL}/api/opd/notes",
            json={
                "patient_id": test_patient['id'],
                "chief_complaints": "Follow-up visit",
                "diagnosis": "Stable",
                "prescriptions": []  # Empty prescriptions
            }
        )
        assert note_resp.status_code == 200
        empty_note_id = note_resp.json()['id']
        
        # Try to send to pharmacy
        resp = consultant_session.post(
            f"{BASE_URL}/api/opd/pharmacy/send",
            json={"note_id": empty_note_id}
        )
        
        assert resp.status_code == 400
        assert 'no_prescriptions' in resp.text.lower()
    
    def test_send_to_pharmacy_nonexistent_note_404(self, consultant_session):
        """Send to pharmacy with non-existent note returns 404"""
        resp = consultant_session.post(
            f"{BASE_URL}/api/opd/pharmacy/send",
            json={"note_id": "nonexistent-note-id"}
        )
        assert resp.status_code == 404
    
    def test_send_to_pharmacy_without_auth_401(self):
        """Send to pharmacy without auth returns 401"""
        resp = requests.post(
            f"{BASE_URL}/api/opd/pharmacy/send",
            json={"note_id": "some-note"}
        )
        assert resp.status_code == 401


class TestOpdRBAC:
    """Tests for RBAC - any logged-in user (including nurse) can use OPD endpoints"""
    
    def test_nurse_can_upload_imaging(self, nurse_session, test_patient, test_png_bytes):
        """Nurse can upload imaging"""
        files = {'file': ('nurse_upload.png', io.BytesIO(test_png_bytes), 'image/png')}
        data = {'patient_id': test_patient['id']}
        
        resp = nurse_session.post(
            f"{BASE_URL}/api/opd/imaging/upload",
            files=files,
            data=data
        )
        
        assert resp.status_code == 200, f"Nurse upload failed: {resp.text}"
        STATE.nurse_uploaded_image_id = resp.json()['id']
    
    def test_nurse_can_list_imaging(self, nurse_session, test_patient):
        """Nurse can list imaging"""
        resp = nurse_session.get(f"{BASE_URL}/api/opd/imaging/{test_patient['id']}")
        assert resp.status_code == 200
    
    def test_nurse_can_fetch_imaging_file(self, nurse_session):
        """Nurse can fetch imaging file"""
        resp = nurse_session.get(f"{BASE_URL}/api/opd/imaging/file/{STATE.nurse_uploaded_image_id}")
        assert resp.status_code == 200
    
    def test_nurse_can_create_opd_note(self, nurse_session, test_patient):
        """Nurse can create OPD note"""
        resp = nurse_session.post(
            f"{BASE_URL}/api/opd/notes",
            json={
                "patient_id": test_patient['id'],
                "chief_complaints": "Nurse assessment",
                "examination": "Vitals stable"
            }
        )
        assert resp.status_code == 200, f"Nurse create note failed: {resp.text}"
    
    def test_nurse_can_list_opd_notes(self, nurse_session, test_patient):
        """Nurse can list OPD notes"""
        resp = nurse_session.get(f"{BASE_URL}/api/opd/notes/{test_patient['id']}")
        assert resp.status_code == 200
    
    def test_nurse_can_export_pdf(self, nurse_session):
        """Nurse can export OPD PDF"""
        resp = nurse_session.get(f"{BASE_URL}/api/opd/notes/{STATE.opd_note_id}/pdf")
        assert resp.status_code == 200
    
    def test_nurse_can_send_to_pharmacy(self, nurse_session):
        """Nurse can send to pharmacy"""
        resp = nurse_session.post(
            f"{BASE_URL}/api/opd/pharmacy/send",
            json={"note_id": STATE.opd_note_id}
        )
        # Should succeed (200) since note has prescriptions
        assert resp.status_code == 200


class TestAuditChain:
    """Tests for audit chain integrity after OPD operations"""
    
    def test_audit_chain_integrity(self, admin_session):
        """Verify audit chain has no broken entries"""
        resp = admin_session.get(f"{BASE_URL}/api/audit-logs/verify")
        
        assert resp.status_code == 200
        result = resp.json()
        
        assert result['broken_count'] == 0, f"Audit chain has {result['broken_count']} broken entries"
        assert result['integrity_ok'] is True
    
    def test_imaging_upload_creates_audit(self, admin_session):
        """Verify imaging upload creates CREATE/CASE_SHEET audit entry"""
        resp = admin_session.get(
            f"{BASE_URL}/api/audit-logs",
            params={"resource_id": STATE.uploaded_image_id, "action_type": "CREATE", "limit": 10}
        )
        
        assert resp.status_code == 200
        logs = resp.json()
        
        create_logs = [l for l in logs if l.get('action_type') == 'CREATE' and l.get('resource_type') == 'CASE_SHEET']
        assert len(create_logs) > 0, "No CREATE/CASE_SHEET audit entry for imaging upload"
    
    def test_vision_ai_creates_audit(self, admin_session):
        """Verify vision AI analyze creates CREATE/CASE_SHEET audit with metadata.kind='vision_ai'"""
        resp = admin_session.get(
            f"{BASE_URL}/api/audit-logs",
            params={"resource_id": STATE.uploaded_image_id, "limit": 20}
        )
        
        assert resp.status_code == 200
        logs = resp.json()
        
        # Find vision_ai audit entry
        vision_logs = [l for l in logs if l.get('metadata', {}).get('kind') == 'vision_ai']
        assert len(vision_logs) > 0, "No audit entry with metadata.kind='vision_ai' found"


class TestRegression:
    """Regression tests for existing features"""
    
    def test_health_endpoint(self):
        """Health endpoint still works"""
        resp = requests.get(f"{BASE_URL}/api/health")
        assert resp.status_code == 200
        assert resp.json()['status'] == 'ok'
    
    def test_login_still_works(self):
        """Login still works"""
        resp = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS)
        assert resp.status_code == 200
        assert 'access_token' in resp.json()
    
    def test_patients_list_still_works(self, admin_session):
        """Patients list still works"""
        resp = admin_session.get(f"{BASE_URL}/api/patients")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
    
    def test_wards_list_still_works(self, admin_session):
        """Wards list still works"""
        resp = admin_session.get(f"{BASE_URL}/api/wards")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
    
    def test_vitals_still_works(self, admin_session, test_patient):
        """Vitals endpoint still works"""
        resp = admin_session.get(f"{BASE_URL}/api/vitals/{test_patient['id']}")
        assert resp.status_code == 200
    
    def test_escalation_rules_still_works(self, admin_session):
        """Escalation rules endpoint still works"""
        resp = admin_session.get(f"{BASE_URL}/api/escalation/rules")
        assert resp.status_code == 200
    
    def test_shift_digest_list_still_works(self, admin_session):
        """Shift digest list still works"""
        resp = admin_session.get(f"{BASE_URL}/api/shift-digest/list")
        assert resp.status_code == 200
    
    def test_handover_pdf_still_works(self, admin_session):
        """Handover PDF still works"""
        resp = admin_session.get(f"{BASE_URL}/api/handover/generate/icu/pdf")
        assert resp.status_code == 200
        assert resp.content[:4] == b'%PDF'
    
    def test_push_vapid_key_still_works(self):
        """Push VAPID key endpoint still works"""
        resp = requests.get(f"{BASE_URL}/api/push/vapid-public-key")
        assert resp.status_code == 200
        assert 'public_key' in resp.json()
    
    def test_audit_logs_still_works(self, admin_session):
        """Audit logs endpoint still works"""
        resp = admin_session.get(f"{BASE_URL}/api/audit-logs", params={"limit": 10})
        assert resp.status_code == 200
    
    def test_drug_orders_endpoint_exists(self, admin_session):
        """Drug orders endpoint exists (regression)"""
        # Just verify the endpoint responds (may be empty)
        resp = admin_session.get(f"{BASE_URL}/api/drug-orders")
        # Should be 200 or 404 if not implemented, but not 500
        assert resp.status_code in [200, 404, 405]


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
