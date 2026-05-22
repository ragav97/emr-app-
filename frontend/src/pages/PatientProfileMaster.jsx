import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { ArrowLeft, NoteBlank, Flask, Pill, Sparkle, UserFocus } from "@phosphor-icons/react";
import { api } from "../lib/api";
import { useAuth } from "../lib/AuthContext";

import MasterHeader from "../components/patientMaster/MasterHeader";
import TimelineAxis from "../components/patientMaster/TimelineAxis";
import ClinicalSoapTab from "../components/patientMaster/tabs/ClinicalSoapTab";
import InvestigationsTab from "../components/patientMaster/tabs/InvestigationsTab";
import OrdersNursingTab from "../components/patientMaster/tabs/OrdersNursingTab";
import AiInsightsTab from "../components/patientMaster/tabs/AiInsightsTab";
import AdminAdmissionsTab from "../components/patientMaster/tabs/AdminAdmissionsTab";

const TABS = [
  { id: "clinical",      label: "Clinical & SOAP",      icon: NoteBlank },
  { id: "investigations", label: "Investigations & Imaging", icon: Flask },
  { id: "orders",        label: "Orders & Nursing",      icon: Pill },
  { id: "ai",            label: "AI Insights",           icon: Sparkle },
  { id: "admin",         label: "Admin / Admissions",    icon: UserFocus },
];

export default function PatientProfileMaster() {
  const { id } = useParams();
  const { user } = useAuth();
  const [patient, setPatient] = useState(null);
  const [notes, setNotes] = useState([]);
  const [activeTab, setActiveTab] = useState("clinical");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [activeDate, setActiveDate] = useState(null);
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

  const events = useMemo(
    () => (notes || []).map((n) => ({ at: n.created_at, kind: "note", ref: n.id })),
    [notes]
  );

  useEffect(() => {
    if (!activeDate && events.length) setActiveDate(events[0].at?.slice(0, 10));
  }, [events, activeDate]);

  const unapproved = useMemo(() => notes.filter((n) => !n.is_signed), [notes]);

  const handleSignAll = async () => {
    if (!unapproved.length) return;
    setBusySign(true);
    try {
      await Promise.all(
        unapproved.map((n) => api.post(`/clinical-notes/${n.id}/sign`).catch(() => null))
      );
      await reload();
    } finally { setBusySign(false); }
  };

  const handleExport = async () => {
    setBusyExport(true);
    try {
      await api.post("/audit/log", {
        action_type: "EXPORT",
        resource_type: "CASE_SHEET",
        resource_id: patient.id,
        metadata: { uhid: patient.uhid, format: "json", scope: "master_profile" },
      }).catch(() => null);
      const payload = { patient, notes, exported_at: new Date().toISOString(), exported_by: user };
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = `case_${patient.uhid}.json`; a.click();
      URL.revokeObjectURL(url);
    } finally { setBusyExport(false); }
  };

  if (!patient) return <div className="py-16 text-center text-sm" style={{ color: "var(--ink-3)" }}>Loading patient profile…</div>;

  return (
    <div className="flex flex-col" data-testid="patient-profile-master">
      <Link to="/patients" className="flex items-center gap-1 text-sm mb-2" style={{ color: "var(--ink-2)" }} data-testid="master-back">
        <ArrowLeft size={14} /> Patients
      </Link>
      <MasterHeader patient={patient} unapprovedCount={unapproved.length} onSignApproveAll={handleSignAll} onExportPdf={handleExport} busySign={busySign} busyExport={busyExport} />

      <div className="flex gap-4 mt-4 items-stretch">
        <TimelineAxis events={events} activeDate={activeDate} onPick={setActiveDate} open={sidebarOpen} onToggle={() => setSidebarOpen((v) => !v)} admissionDate={patient.admission_date} dischargeDate={patient.discharge_date} />
        <div className="flex-1 min-w-0">
          <nav className="flex gap-1 mb-4 border-b overflow-x-auto" style={{ borderColor: "var(--border)" }} data-testid="master-tabs">
            {TABS.map((t) => {
              const Icon = t.icon; const on = activeTab === t.id;
              return (
                <button key={t.id} onClick={() => setActiveTab(t.id)} data-testid={`master-tab-${t.id}`} className="px-4 py-2.5 text-sm transition flex items-center gap-2 whitespace-nowrap" style={{ borderBottom: on ? "2px solid var(--primary)" : "2px solid transparent", color: on ? "var(--primary)" : "var(--ink-2)", fontWeight: on ? 600 : 400 }}>
                  <Icon size={14} weight={on ? "fill" : "regular"} /> {t.label}
                </button>
              );
            })}
          </nav>

          <div key={activeTab} className="workspace">
            {activeTab === "clinical" && <ClinicalSoapTab patient={patient} notes={notes} onRefresh={reload} activeDate={activeDate} />}
            {activeTab === "investigations" && <InvestigationsTab patientId={patient.id} />}
            {activeTab === "orders" && <OrdersNursingTab patientId={patient.id} />}
            {activeTab === "ai" && <AiInsightsTab patient={patient} notes={notes} />}
            {activeTab === "admin" && <AdminAdmissionsTab patient={patient} onRefresh={reload} />}
          </div>
        </div>
      </div>
    </div>
  );
}
