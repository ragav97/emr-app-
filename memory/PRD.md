# NeuroAlert — NABH-Compliant Ward Management Platform

## Original Problem Statement
Transform NeuroAlert from a functional ward tool into an NABH-compliant platform deployable in Indian hospitals. Keep frontend lightweight while backend handles audit trails, stamping, encryption, voice-note parsing, offline sync. Serve neuro-department consultants, senior/junior residents, nurses, interns & allied-health staff during EDH/CPAM cases, ICU handovers, and high-pressure post-call moments.

## Architecture
- **Backend:** FastAPI + Motor (async MongoDB). Single `server.py` with focused helpers (`auth_utils.py`, `audit.py`, `abbreviations.py`).
- **Frontend:** React 19 + Tailwind + Shadcn + Framer Motion + Recharts + Phosphor Icons. AuthContext w/ httpOnly cookie sessions.
- **Database:** MongoDB (`neuroalert`). Collections: users, patients, clinical_notes, vitals, audit_logs, delegations, abbreviations, wards, chat_messages, login_attempts.
- **LLM:** Gemini 2.5 Flash via `emergentintegrations` (strict JSON → 5 NABH fields).
- **Security:** bcrypt + JWT (12h access + 7d refresh), AES-GCM offline payload decryption, SHA-256 hash-chained audit log, face-api-style descriptor cosine match, GPS haversine geofence (2 km default).
- **WhatsApp:** In-app WhatsApp-style clinical chat w/ ward-routed threads; Twilio Business API hook ready (activates when TWILIO_* env vars are provided).

## User Personas & RBAC
- **Admin** — total access, audit reviewer, abbreviation curator, user manager
- **Consultant** — remote-order privilege (outside geofence), delegation grantor, soft-delete permission
- **Senior Resident** — can receive consultant delegation (time-bound remote write)
- **Doctor (Junior Res)** — standard clinical write
- **Nurse** — vitals, notes, chat, no delete
- **Intern / Allied Health** — read + limited write

## Core Requirements (static)
1. **Unique ID / Stamping** — NABH UHID format (`NA{YYYY}{NNNNNN}`), every write server-stamped w/ author, timestamp, unique e-signature JWT.
2. **Continuity / Handover** — Chronological, filtered non-deleted records, consolidated per-patient timeline (12/24/48h).
3. **Security / Audit** — Every action → immutable `audit_logs` entry with SHA-256 prev-hash chain; integrity verifiable on demand.
4. **Offline Sync** — IndexedDB queue, AES-GCM encrypted payload, chronological server-side replay, audit SYNC.
5. **Lightweight UI** — Under-50-line components; keyboard-friendly; 44px tap targets; mobile/tablet/desktop responsive.

## Implemented (dates: 2026-04-18)
**Backend (320+ tests — 48 new this turn, 100% pass):**
- Multi-factor auth (password + Aadhaar + face-api.js 128-d).
- Patients/Vitals/Notes/Voice-ingest/Abbreviations (747)/Drug orders/RAG/Alerts.
- Handover JSON + PDF; Shift Handover Digest scheduler (07:00 / 19:00 IST).
- Audit hash-chain + asyncio.Lock.
- Offline AES-GCM sync + auto-flush + SW background-sync.
- Twilio WhatsApp (per-ward + inbound webhook + ACK loop + signature enforcement).
- **[2026-04-18] Added `POST /api/whatsapp/webhook`** alias with structured per-message trace logging (`[wa:<id>]`); tolerant signature validation; try/except around every subsystem (form parse, persist, lookup, ACK, mirror).
- **[2026-04-18] Ward AI Chat** (`POST /api/ward/ai-chat`) — authenticated ingest that mirrors the ward thread, regex-matches `Bed N` → active patient, runs the same Gemini 2.5 Flash parser as `/ingest/voice-note` / the WhatsApp webhook, and appends an e-signed `clinical_note` with the caller's user_id + `WARD_CHAT_GEMINI` source. Also auto-invoked by inbound WhatsApp when the ward mapping resolves.
- Critical Alert Escalation (personal WhatsApp + ward-scoped + Web Push VAPID).
- OPD module (`/app/backend/opd_module.py` + `opd_pdf.py`) — upload, Vision AI, PDF, pharmacy.
- **[NEW 2026-04-18] Discharge Summary module** (`/app/backend/discharge.py`)
  - `POST /api/discharge/generate` — structured discharge record, server-stamps e-signature + audit log.
  - `GET /api/discharge/patient/{patient_id}` — list for one patient.
  - `GET /api/discharge/{did}` + `/pdf` — detail and reportlab A4 PDF (audit-logged EXPORT).

**Frontend (19 pages + 15 shared components, installable PWA):**
- All previous pages + `<EnhancedCaseSheet />`, `<TimeMachineTimeline />`, `<CaseComposer />`, `<PatientBot />`, `<RoleGuard />`, `<DrugChart />`.
- PWA manifest + service worker (cache-first static, network-first API, offline fallback, push + sync handlers). Local face-api.js models under `/face-models/`.
- Dashboard hub with Ward tiles + per-ward AI Chat button, inline All-Patients search. Sidebar has OPD + Calendar buttons + System Status block.
- `<OpdCaseSheet />` + `<ImagingViewer />` with Gemini Vision AI.
- `/admin/whatsapp` + `/escalation` + Handover PDF + Session Context (at `/session`).
- **[2026-04-20] `<PatientProfileMasterV2 />` — complete 6-tab overhaul** (replaces the 5-tab v1) at `/patients/:id/master`:
  - **Lock-state header** with pre-admission/active/discharged states driven by `patient.admission_date` + `discharge_date`, color-coded badge, RBAC access level, global **Sign & Approve All** + **Export PDF**.
  - **Right Vitals Sidebar** — 7 standard metrics with grade badges; **Num/Graph toggle**; **Custom Metrics Builder** (`/api/custom-metrics/*`). Each custom metric renders a trend graph and is deletable by author/admin.
  - **Tab 1 Overview** — Collapsible Admission Record (Chief Complaint, HOPI, PMH, PSH, Personal, Family, Comorbidities, Summary, Provisional Diagnosis, Plan) + Initial Drug Orders list with include/exclude-from-chart toggle.
  - **Tab 2 Progress Notes** — Color-coded SOAP composer (S=Blue, O=Green, A=Purple, P=Orange) with voice dictation per section; sticky yellow **"In Progress"** section; chronological finalised feed; auto-linked medication highlighting (26-drug regex) + linked-items chip; flagged-abbreviation chip.
  - **Tab 3 Drug Chart** — ICU-style 7-day horizontal grid · green ✓ administered, white dashed pending, gray line inactive · hover tooltips + Previous/Next week navigation.
  - **Tab 4 Labs & Investigations** — Blood/Microbiology/Imaging/Cardiac sub-tabs · **List ↔ Trend** toggle · Critical red / High amber / Low red / Normal green grade badges with reference ranges.
  - **Tab 5 Documents** — 4-category uploads (Consent/Legal/Insurance/Administrative) · drag-and-drop + click dropzone (25 MB, PDF/JPG/PNG/DOC/DOCX/TXT) · Signed/Verified chip with signer name.
  - **Tab 6 Billing** — Summary cards (Total Charges, Payments, Outstanding) · Insurance card with deductible progress · Transaction Ledger with Running Balance · Claims with status badges · RoleGuard admin+consultant.
  - **Floating AI Chatbox** (Apple-Intelligence style) — Gemini 2.5 Flash intent parser at `POST /api/ai-chatbox/intent`. 9 intents classified, strict tab validation, offline regex fallback; returns prefill entities so frontend auto-routes.

**Backend additions (2026-04-20):**
- `/app/backend/custom_metrics.py` — list/create/delete templates + record values, audit-logged.
- `/app/backend/documents.py` — 5 endpoints, category whitelist, 25 MB cap, `/data/patients/{uhid}/documents/{category}/`, sign + soft-delete RBAC.
- `/app/backend/billing.py` — 7 endpoints (snapshot, add/delete txn, get/set insurance, submit/patch claim). Running-balance + outstanding computed.
- `/app/backend/ai_chatbox.py` — Gemini via `emergentintegrations` with strict tab validation + offline regex fallback. Every call audit-logged.
- **[2026-04-20 deeper integration]** `/app/backend/in_hospital_services.py` — OT, interventions, diagnostic procedures (FNAC/biopsy/USG-guided), ICU transfers, transfusions. Full CRUD + `highlight` flag.
- `discharge.py` enhanced: `GET /discharge/patient/{id}/events-preview` auto-collects highlighted events (in_hospital_services + critical alerts). `POST /discharge/generate` now merges user-edited + auto-derived events, renders them in PDF's "Important In-Hospital Events" table, and atomically stamps `patient.discharge_date` to activate permanent lock state.
- `PATCH /api/drug-orders/{id}/chart-inclusion` — persists `included_in_chart` boolean so the Overview toggle survives reloads (audit-logged EDIT).
- `PatientUpdate` model extended: `admission_record` (10-field dict) + `discharge_date` ISO string.

**Frontend additions (2026-04-20 deeper integration):**
- `/app/frontend/src/components/patientMaster/v2/PatientContext.jsx` — React context with `emitPrefill`/`consumePrefill` for AI-to-tab wiring.
- `/app/frontend/src/components/patientMaster/v2/InHospitalServicesSection.jsx` — Appears in Overview tab. 6 service-type chips (Syringe/OT, FirstAidKit/Intervention, Magnifier/Diagnostic, Bed/ICU, Drop/Transfusion, Other), 11 diagnostic presets (FNAC, Biopsy, USG-/CT-guided Biopsy, LP, Endoscopy, Colonoscopy, Bronchoscopy, BMA, Pleural/Ascitic Tap). Full scheduler with date/time/location/doctor/department, inline status transitions (scheduled→in_progress→completed→cancelled), result field, and "in summary" highlight toggle.
- `/app/frontend/src/components/patientMaster/v2/DischargeSummaryGeneratorV2.jsx` — Overview-tab-integrated generator. Auto-fetches `/discharge/patient/{id}/events-preview` on open, pre-populates "Important In-Hospital Events" table; shows admission snapshot at top (chief complaint, provisional diagnosis, plan) so it coincides with admission. Checkbox: "Stamp patient as discharged now" → server sets `patient.discharge_date` → profile transitions to "Discharged · Locked".
- `tabs/OverviewTab.jsx` — fully rewritten. Consumes `add_drug_order` AI prefill → opens new-order modal pre-filled with drug/dose/route/frequency/duration; persists `included_in_chart` via PATCH.
- `tabs/ProgressNotesTab.jsx` — consumes `add_progress_note` prefill → seeds SOAP composer with S/O/A/P (or dumps raw_text into S).
- `VitalsSidebar.jsx` — consumes `add_custom_metric` prefill → auto-opens the Custom Metric Builder with name/unit/low/high pre-populated.

**Superseded (kept in git history):**
- `PatientProfileMaster.jsx` v1 (3-pane, 5-tab) — replaced by v2 at same route.

### Superseded (v1, kept in git history)
- **[2026-04-18] `<PatientProfileMaster />` at `/patients/:id/master`** — 3-pane clinical master view:
  - **Top sticky header** — Name · UHID · Age/Sex · Ward/Bed · RBAC badge ("Full Access" / "Clinical Write" / "Nursing Access" / "Read Only") · "Sign & Approve All (N)" batch-sign button · "Export PDF" (audit-logged).
  - **Left timeline axis** — chronological date nodes with Admission/Discharge markers; click to scroll focus.
  - **5 tabs** (all stamped with strict "Entered by/on" + "Approved by/on" footers; unapproved notes show yellow "In Progress" badge):
    1. `ClinicalSoapTab` — hybrid voice/text input bar + Quick Toggles (SOAP/Progress/Treatment/Diagnosis) + chronological entries with per-card E-sign.
    2. `InvestigationsTab` — labs table (vitals-backed) with Red Low / Amber High / Green Normal / Critical grade badges, clickable rows → `<LabResultModal />` with mini-chart trend. Re-uses `<ImagingViewer />` for scans.
    3. `OrdersNursingTab` — active medications table (Drug/Notes/Ordered On/Balance Qty computed from freq×duration − admins given), new-order modal, and stamped nurse history feed (vitals + administrations).
    4. `AiInsightsTab` — queries `/api/clinical-evidence` (local ChromaDB corpus) and renders each insight with mandatory `Source: <reference>` citation.
    5. `AdminAdmissionsTab` — wrapped in `<RoleGuard allowedRoles={["admin","consultant"]}>`. Shows Admission → Discharge lifecycle rows + existing Discharge Summaries. Hosts `<DischargeSummaryGenerator />` modal: structured template (final diagnosis · course · condition · meds · follow-up · advice) → `POST /discharge/generate` → PDF open link.

## Credentials
See `/app/memory/test_credentials.md`. Admin: `admin@neuroalert.in / Admin@NeuroAlert2026`.

## Prioritized Backlog (P0→P2)
- **P0** ~~Audit chain race condition~~ ✅
- **P0** ~~Twilio WhatsApp (sandbox)~~ ✅
- **P1** ~~Handover PDF~~ ✅
- **P1** ~~Critical Alert Escalation + personal WhatsApp~~ ✅
- **P1** ~~Aadhaar last-4~~ ✅
- **P1** ~~face-api.js 128-d + local models~~ ✅
- **P1** ~~Twilio inbound + ACK loop~~ ✅
- **P1** ~~PWA + offline shell~~ ✅
- **P1** ~~Shift handover digest~~ ✅
- **P2** ~~Ward-scoped consultant assignment~~ ✅
- **P2** ~~Twilio signature enforcement flag~~ ✅
- **P2** ~~Web Push critical alerts (VAPID)~~ ✅ 2026-04-18
- **P2** ~~Background sync / auto-flush offline queue~~ ✅ 2026-04-18
- **P2** Production WhatsApp Business number (user-side — currently still sandbox `+14155238886`).
- **P2** ~~Discharge summary template generator.~~ ✅ 2026-04-18
- **P2** Dark mode toggle.
- **P2** Quiet-hours policy (23:00–06:00 IST → one on-call consultant only).
- **Future** Deploy `/app/rag_service/` on hospital GPU (user action).

## 2026-04-20 — Unified Patient Profile (Figma-inspired)
- **Route consolidation**: `/patients/:id` now goes directly to `PatientProfileMasterV2`. The old dual-profile confusion (`PatientDetail` + `/patients/:id/master`) is gone. `/master` redirects to the canonical URL; legacy case sheet moved to `/patients/:id/legacy` for fallback only.
- **Header redesign** (`MasterHeaderV2.jsx`): clean single-card layout — avatar initials, name + IP/Active chips, 2nd row with Age/Sex, UHID, phone, email, bed/ward; red allergies strip; primary actions `Virtual Visit · Chat · New Visit`. Lock & sign-all controls moved to a slim secondary strip (shown only when relevant).
- **Overview tab** (`OverviewTab.jsx`): 3 stat cards at the top (Active Medications / Active Conditions / Recent Visits) + a `Current Medications` card with per-row Active badge + Edit link. Admission Record now collapsed by default.
- **Uncaught-error hardening** (previous step): axios interceptor auto-redirects on 401, unhandled rejection swallows axios errors, Overview `Promise.all` wrapped in try/catch.

## 2026-04-20 — Labs tab uses real clinical panels
- Added `backend/lab_results.py` (CBC, BMP, LFT, Coag, HbA1c, Lipid, Inflammatory, TFT, Cardiac markers, ABG, Urine). Values auto-flagged normal/low/high/critical against reference ranges. Cardiac modality now shows Troponin/CK-MB/BNP instead of vitals.

## Next Tasks
1. Quiet-hours policy for escalations (23:00–06:00 IST on-call consultant only).
2. Dark mode toggle.
3. Backend refactor: split `server.py` into `/routes/*` domain modules.
4. Move `TWILIO_WHATSAPP_FROM` to approved WA Business number when ready.
5. Wire the new **New Visit** header button to open the Progress Notes tab with a fresh note.
6. Add real `phone`/`email`/`allergies` fields to the patient create flow (the header now shows them if present).

## Architecture Decisions
- Single-file backend retained for readability; auth/audit/abbreviation extracted.
- AES-GCM key derived in-browser via PBKDF2 from session passphrase (user.id|email|t) so ciphertext is client-unique; plaintext fallback included so server is resilient during key derivation mismatch.
- Audit chain uses SHA-256 of (prev_hash + JSON payload) — tamper-evident genesis chain.
- Hospital geofence: 12.9716°N, 77.5946°E / 2 km radius (override via `HOSPITAL_LAT / LNG / GEOFENCE_KM`).
