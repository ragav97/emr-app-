import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, Link } from "react-router-dom";
import {
  ArrowLeft, SquareHalf, NoteBlank, Pill, Flask, FileText, CurrencyInr,
} from "@phosphor-icons/react";
import { api } from "../../../lib/api";
import { useAuth } from "../../../lib/AuthContext";

import MasterHeaderV2 from "./MasterHeaderV2";
import VitalsSidebar from "./VitalsSidebar";
import AiChatbox from "./AiChatbox";
import OverviewTab       from "./tabs/OverviewTab";
import ProgressNotesTab  from "./tabs/ProgressNotesTab";
import DrugChartTab      from "./tabs/DrugChartTab";
import LabsTab           from "./tabs/LabsTab";
import DocumentsTab      from "./tabs/DocumentsTab";
import BillingTab        from "./tabs/BillingTab";
import { PatientContextProvider, usePatientContext } from "./PatientContext";
import { derivePatientLock } from "./lockState";

const TABS = [
  { id: "overview",  label: "Overview",        icon: SquareHalf },
  { id: "progress",  label: "Progress Notes",  icon: NoteBlank },
  { id: "drugs",     label: "Drug Chart",      icon: Pill },
  { id: "labs",      label: "Labs & Imaging",  icon: Flask },
  { id: "documents", label: "Documents",       icon: FileText },
  { id: "billing",   label: "Billing",         icon: CurrencyInr },
];

export default function PatientProfileMasterV2() {
  return (
    <PatientContextProvider>
      <ProfileMasterInner />
    </PatientContextProvider>
  );
}

function ProfileMasterInner() {
  const { id } = useParams();
  const { user } = useAuth();
  const { emitPrefill } = usePatientContext();
  const [patient, setPatient] = useState(null);
  const [notes, setNotes] = useState([]);
  const [activeTab, setActiveTab] = useState("overview");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [busySign, setBusySign] = useState(false);
  const [busyExport, setBusyExport] = useState(false);

  const reload = useCallback(async () => {
    const [p, n] = await Promise.all([
      api.get(`/patients/${id}`),
      api.get(`/clinical-notes/case/${id}`).catch(() => ({ data: [] })),
    ]);
    setPatient(p.data);
    setNotes(n.data || []);
  }, [id]);
  useEffect(() => { reload(); }, [reload]);

  const unapproved = useMemo(() => notes.filter((n) => !n.is_signed), [notes]);

  const handleSignAll = async () => {
    if (!unapproved.length) return;
    setBusySign(true);
    try {
      await Promise.all(unapproved.map((n) =>
        api.post(`/clinical-notes/${n.id}/sign`).catch(() => null)));
      await reload();
    } finally { setBusySign(false); }
  };

  const handleExport = async () => {
    setBusyExport(true);
    try {
      await api.post("/audit/log", {
        action_type: "EXPORT", resource_type: "CASE_SHEET",
        resource_id: patient.id,
        metadata: { uhid: patient.uhid, scope: "master_v2", format: "json" },
      }).catch(() => null);
      const payload = {
        patient, notes, exported_at: new Date().toISOString(), exported_by: user,
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = `case_${patient.uhid}_v2.json`; a.click();
      URL.revokeObjectURL(url);
    } finally { setBusyExport(false); }
  };

  // AI Chatbox action handler — route to tab and emit prefill signal
  const handleAiAction = (intent) => {
    const map = {
      overview: "overview",
      progress: "progress",
      drugs:    "drugs",
      labs:     "labs",
      documents: "documents",
      billing:  "billing",
    };
    const target = map[intent?.route_to_tab];
    if (target) setActiveTab(target);
    if (intent?.intent && intent?.prefill) {
      emitPrefill(intent.intent, intent.prefill);
      // Ensure sidebar is open for add_custom_metric intent so the builder is reachable
      if (intent.intent === "add_custom_metric") setSidebarOpen(true);
    }
  };

  if (!patient) {
    return <div className="py-16 text-center text-sm" style={{ color: "var(--ink-3)" }}>
      Loading patient profile…
    </div>;
  }

  return (
    <div
      className="flex flex-col"
      style={{ paddingRight: sidebarOpen ? 360 : 0, transition: "padding 200ms ease" }}
      data-testid="patient-profile-master-v2"
    >
      <Link to="/patients" className="flex items-center gap-1 text-sm mb-2"
        style={{ color: "var(--ink-2)" }} data-testid="master-v2-back">
        <ArrowLeft size={14} /> Patients
      </Link>

      <MasterHeaderV2
        patient={patient}
        unapprovedCount={unapproved.length}
        onSignApproveAll={handleSignAll}
        onExportPdf={handleExport}
        busySign={busySign} busyExport={busyExport}
      />

      <nav className="flex gap-1 mt-4 mb-4 border-b overflow-x-auto"
        style={{ borderColor: "var(--border)" }} data-testid="master-v2-tabs">
        {TABS.map((t) => {
          const Icon = t.icon;
          const on = activeTab === t.id;
          return (
            <button key={t.id} onClick={() => setActiveTab(t.id)}
              data-testid={`master-v2-tab-${t.id}`}
              className="px-4 py-2.5 text-sm flex items-center gap-2 whitespace-nowrap transition"
              style={{
                borderBottom: on ? "2px solid var(--primary)" : "2px solid transparent",
                color: on ? "var(--primary)" : "var(--ink-2)",
                fontWeight: on ? 600 : 400,
              }}>
              <Icon size={14} weight={on ? "fill" : "regular"} />
              {t.label}
            </button>
          );
        })}
      </nav>

      <div className="workspace" key={activeTab}>
        {activeTab === "overview"  && <OverviewTab patient={patient} onRefresh={reload} />}
        {activeTab === "progress"  && <ProgressNotesTab patient={patient} notes={notes}
          onRefresh={reload} />}
        {activeTab === "drugs"     && <DrugChartTab patientId={patient.id} patient={patient} />}
        {activeTab === "labs"      && <LabsTab patientId={patient.id} patient={patient} />}
        {activeTab === "documents" && <DocumentsTab patientId={patient.id} patient={patient} />}
        {activeTab === "billing"   && <BillingTab patientId={patient.id} />}
      </div>

      <VitalsSidebar
        patientId={patient.id}
        open={sidebarOpen}
        onToggle={() => setSidebarOpen((v) => !v)}
      />

      <AiChatbox
        patientId={patient.id} patientName={patient.name}
        onAction={handleAiAction}
      />
    </div>
  );
}
