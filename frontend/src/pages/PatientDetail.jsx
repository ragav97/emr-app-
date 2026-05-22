import React, { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, Area, AreaChart } from "recharts";
import { api } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import { motion } from "framer-motion";
import CaseComposer from "../components/CaseComposer";
import PatientBot from "../components/PatientBot";
import TimeMachineTimeline from "../components/TimeMachineTimeline";
import EnhancedCaseSheet from "../components/EnhancedCaseSheet";
import { ArrowLeft, Stamp, Microphone, ChatsCircle, CheckCircle, Warning, Clock, Plus, IdentificationCard, User, Siren } from "@phosphor-icons/react";

export default function PatientDetail() {
  const { id } = useParams();
  const [patient, setPatient] = useState(null);
  const [vitals, setVitals] = useState([]);
  const [notes, setNotes] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [tab, setTab] = useState("case");
  const [showVitals, setShowVitals] = useState(false);
  const { user } = useAuth();

  const reload = async () => {
    const [p, v, n, a] = await Promise.all([
      api.get(`/patients/${id}`),
      api.get(`/vitals/${id}`),
      api.get(`/clinical-notes/case/${id}`),
      api.get(`/alerts/${id}`).catch(() => ({ data: [] })),
    ]);
    setPatient(p.data); setVitals(v.data || []); setNotes(n.data || []); setAlerts(a.data || []);
  };

  useEffect(() => { reload(); }, [id]);

  if (!patient) return <div style={{ color: "var(--ink-3)" }}>Loading...</div>;

  return (
    <div className="space-y-6">
      <Link to="/patients" className="flex items-center gap-1 text-sm" style={{ color: "var(--ink-2)" }} data-testid="back-patients"><ArrowLeft size={14} /> Patients</Link>
      
      <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="card-flat p-6">
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div>
            <div className="label-micro mb-1" style={{ color: "var(--ink-3)" }}><IdentificationCard size={12} className="inline mr-1" /> {patient.uhid}</div>
            <h1 className="text-3xl md:text-4xl" style={{ fontFamily: "Instrument Serif" }}>{patient.name}</h1>
            <div className="mt-2 flex flex-wrap gap-2 text-sm" style={{ color: "var(--ink-2)" }}>
              <span>{patient.age} {patient.gender}</span><span>·</span><span>Bed <span className="font-mono">{patient.bed}</span></span><span>·</span>
              <span className="chip chip-primary uppercase text-[10px]">{patient.ward_id}</span>
            </div>
          </div>
          <div className="flex gap-2">
            <Link to={`/patients/${id}/master`} className="btn-primary" data-testid="to-master-profile"><IdentificationCard size={16} /> Master profile</Link>
            <Link to={`/voice?case=${id}`} className="btn-secondary" data-testid="to-voice"><Microphone size={16} /> Voice note</Link>
            <Link to={`/chat?patient=${id}`} className="btn-secondary" data-testid="to-chat"><ChatsCircle size={16} /> Chat</Link>
          </div>
        </div>
      </motion.div>

      <div className="flex gap-1 border-b" style={{ borderColor: "var(--border)" }}>
        {[["case", "Case Sheet"], ["vitals", "Vitals"], ["notes", "Time Machine"]].map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} data-testid={`tab-${k}`} className="px-4 py-2.5 text-sm transition" style={{ borderBottom: tab === k ? "2px solid var(--primary)" : "2px solid transparent", color: tab === k ? "var(--primary)" : "var(--ink-2)", fontWeight: tab === k ? 600 : 400 }}>{l}</button>
        ))}
      </div>

      {tab === "case" && <EnhancedCaseSheet patient={patient} notes={notes} onRefresh={reload} />}
      {tab === "vitals" && <VitalsView vitals={vitals} onAdd={() => setShowVitals(true)} patientId={id} />}
      {tab === "notes" && <TimeMachineTimeline patientId={id} />}
      {showVitals && <AddVitalsModal patientId={id} onClose={() => setShowVitals(false)} onSaved={() => { setShowVitals(false); reload(); }} />}

      <div className="h-4" />
      <CaseComposer patientId={id} onApplied={reload} />
      <PatientBot patient={patient} />
    </div>
  );
}

function CaseSheet({ patient, notes, alerts = [] }) {
  const latest = notes[0];
  const s = latest?.structured_data || {};
  const sections = [
    ["Reason for Admission", s.reason_for_admission], ["Initial Assessment", s.assessments],
    ["Diagnosis", s.diagnosis || patient.diagnosis_summary], ["Care Plan", s.care_plan], ["Consultations", s.consultations],
  ];
  return (
    <div className="card-flat p-6 md:p-8 space-y-7">
      {alerts.length > 0 && (
        <div className="-mx-2 -mt-2">
          {alerts.slice(0, 3).map((a) => (
            <div key={a.id} className="flex items-start gap-2 p-3 rounded-md mb-2" style={{ background: a.severity === "critical" ? "rgba(220,38,38,0.08)" : "rgba(217,119,6,0.08)", border: `1px solid ${a.severity === "critical" ? "rgba(220,38,38,0.3)" : "rgba(217,119,6,0.3)"}` }} data-testid={`alert-${a.id}`}>
              <Siren size={16} weight="fill" color={a.severity === "critical" ? "var(--critical)" : "var(--alert)"} className="shrink-0 mt-0.5" />
              <div className="flex-1 min-w-0">
                <div className="text-xs label-micro" style={{ color: a.severity === "critical" ? "var(--critical)" : "var(--alert)" }}>{a.severity} alert</div>
                <div className="text-sm">{a.message}</div>
                <div className="text-[10px] font-mono mt-0.5" style={{ color: "var(--ink-3)" }}>{new Date(a.created_at).toLocaleString()}</div>
              </div>
            </div>
          ))}
        </div>
      )}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div><div className="label-micro mb-1">Case Sheet</div><h2 className="text-2xl">{patient.name} — {patient.uhid}</h2></div>
        <div className="text-xs text-right" style={{ color: "var(--ink-3)" }}>Admitted <span className="font-mono">{patient.admission_date?.slice(0, 10)}</span></div>
      </div>
      {sections.map(([label, value]) => (
        <div key={label}>
          <div className="label-micro mb-1.5">{label}</div>
          <div className="text-[15px] leading-relaxed whitespace-pre-line" style={{ color: value ? "var(--ink)" : "var(--ink-3)" }}>{value || <em>No entry yet.</em>}</div>
        </div>
      ))}
      {latest && (
        <div className="pt-5 border-t text-xs flex items-center gap-2" style={{ borderColor: "var(--border)", color: "var(--ink-3)" }}>
          <Stamp size={13} /> Last updated by <strong style={{ color: "var(--ink-2)" }}>{latest.author_name}</strong> via {latest.source} · <span className="font-mono">{new Date(latest.created_at).toLocaleString()}</span>
          {latest.is_signed ? <span className="chip chip-safe ml-2"><CheckCircle size={10} weight="fill" /> e-signed</span> : <span className="chip chip-alert ml-2"><Clock size={10} /> awaiting sign</span>}
        </div>
      )}
    </div>
  );
}

function VitalsView({ vitals, onAdd, patientId }) {
  const [metricModal, setMetricModal] = useState(null);
  const chartData = vitals.map((v) => ({ t: new Date(v.timestamp).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }), HR: v.hr, SpO2: v.spo2, BP: v.bp_sys, Temp: v.temp, GCS: v.gcs }));
  const latest = vitals[vitals.length - 1];

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h3 className="text-xl">Vitals — last {vitals.length} records</h3>
        <button onClick={onAdd} className="btn-primary" data-testid="add-vitals"><Plus size={14} weight="bold" /> Add vitals</button>
      </div>
      {latest && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          {[ ["HR", "hr", latest.hr, "bpm", "safe"], ["BP", "bp_sys", `${latest.bp_sys}/${latest.bp_dia}`, "mmHg", "safe"], ["SpO2", "spo2", `${latest.spo2}`, "%", latest.spo2 < 93 ? "alert" : "safe"], ["Temp", "temp", latest.temp?.toFixed(1), "°C", latest.temp > 38 ? "alert" : "safe"], ["GCS", "gcs", latest.gcs, "/15", latest.gcs < 13 ? "alert" : "safe"] ].map(([k, metric, v, u, tint]) => (
            <button key={k} onClick={() => setMetricModal(metric)} className="card-flat p-4 text-left hover:-translate-y-[1px] transition-transform" data-testid={`vital-card-${metric}`}>
              <div className="label-micro mb-1">{k}</div>
              <div className="flex items-baseline gap-1"><span className="font-mono text-3xl" style={{ color: tint === "alert" ? "var(--alert)" : "var(--primary)" }}>{v ?? "—"}</span><span className="text-xs" style={{ color: "var(--ink-3)" }}>{u}</span></div>
              <div className="text-[10px] mt-1" style={{ color: "var(--ink-3)" }}>Click for trend &amp; insight →</div>
            </button>
          ))}
        </div>
      )}
      <div className="card-flat p-5">
        <div className="label-micro mb-3">Heart rate trend</div>
        <div style={{ height: 220 }}>
          <ResponsiveContainer><AreaChart data={chartData}><defs><linearGradient id="hrGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#0B3B40" stopOpacity={0.28} /><stop offset="100%" stopColor="#0B3B40" stopOpacity={0} /></linearGradient></defs><XAxis dataKey="t" tick={{ fontSize: 11, fill: "#8A9496" }} stroke="#E5E5E0" /><YAxis tick={{ fontSize: 11, fill: "#8A9496" }} stroke="#E5E5E0" /><Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, border: "1px solid #E5E5E0" }} /><Area type="monotone" dataKey="HR" stroke="#0B3B40" strokeWidth={2} fill="url(#hrGrad)" /></AreaChart></ResponsiveContainer>
        </div>
      </div>
      <div className="card-flat p-5">
        <div className="label-micro mb-3">SpO2 & GCS</div>
        <div style={{ height: 200 }}>
          <ResponsiveContainer><LineChart data={chartData}><XAxis dataKey="t" tick={{ fontSize: 11, fill: "#8A9496" }} stroke="#E5E5E0" /><YAxis tick={{ fontSize: 11, fill: "#8A9496" }} stroke="#E5E5E0" /><Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} /><Line type="monotone" dataKey="SpO2" stroke="#059669" strokeWidth={2} dot={{ r: 2 }} /><Line type="monotone" dataKey="GCS" stroke="#D97706" strokeWidth={2} dot={{ r: 2 }} /></LineChart></ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}

function NotesList({ notes, onRefresh }) {
  const sign = async (id) => { await api.post(`/clinical-notes/${id}/sign`); onRefresh(); };
  if (!notes.length) return <div className="card-flat p-10 text-center" style={{ color: "var(--ink-3)" }}>No clinical notes yet. Use Voice Note to create one.</div>;
  return (
    <div className="space-y-3">
      {notes.map((n) => (
        <div key={n.id} className="card-flat p-5" data-testid={`note-${n.id}`}>
          <div className="flex items-start justify-between">
            <div>
              <div className="flex items-center gap-2 text-xs" style={{ color: "var(--ink-3)" }}>
                <User size={12} /> {n.author_name} <span>·</span><span className="font-mono">{new Date(n.created_at).toLocaleString()}</span>
                <span className="chip" style={{ fontSize: 10 }}>{n.source}</span>
                {n.is_signed ? <span className="chip chip-safe"><CheckCircle size={10} weight="fill" /> signed</span> : <span className="chip chip-alert"><Clock size={10} /> unsigned</span>}
              </div>
            </div>
            {!n.is_signed && <button onClick={() => sign(n.id)} className="btn-primary text-xs" data-testid={`sign-${n.id}`}><Stamp size={12} weight="fill" /> E-sign</button>}
          </div>
          <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
            {['reason_for_admission', 'diagnosis', 'care_plan', 'assessments', 'consultations'].map((k) => (
              n.structured_data?.[k] ? (
                <div key={k}><div className="label-micro mb-0.5">{k.replace(/_/g, " ")}</div><div style={{ color: "var(--ink-2)" }}>{n.structured_data[k]}</div></div>
              ) : null
            ))}
          </div>
          {n.flagged_abbreviations?.length > 0 && (
            <div className="mt-3 flex items-center gap-2 text-xs">
              <Warning size={14} weight="fill" color="var(--alert)" />
              <span style={{ color: "var(--alert)" }}>Unapproved abbreviations: </span>
              {n.flagged_abbreviations.map((a) => <span key={a} className="abbr-flag">{a}</span>)}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

function AddVitalsModal({ patientId, onClose, onSaved }) {
  const [form, setForm] = useState({ hr: 80, bp_sys: 120, bp_dia: 80, spo2: 98, temp: 36.8, rr: 16, gcs: 15 });
  const submit = async () => { await api.post("/vitals", { patient_id: patientId, ...form }); onSaved(); };
  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" onClick={onClose}>
      <div className="card-flat max-w-md w-full p-6 space-y-4" onClick={(e) => e.stopPropagation()} data-testid="add-vitals-modal">
        <h2 className="text-2xl">Record vitals</h2>
        <div className="grid grid-cols-2 gap-3">
          {[['hr','HR'], ['bp_sys','BP Sys'], ['bp_dia','BP Dia'], ['spo2','SpO2'], ['temp','Temp'], ['rr','RR'], ['gcs','GCS']].map(([k, l]) => (
            <div key={k}>
              <label className="label-micro">{l}</label>
              <input type="number" step={k === "temp" ? 0.1 : 1} className="input-field" data-testid={`vital-${k}`} value={form[k]} onChange={(e) => setForm({ ...form, [k]: +e.target.value })} />
            </div>
          ))}
        </div>
        <div className="flex justify-end gap-2">
          <button onClick={onClose} className="btn-secondary">Cancel</button>
          <button onClick={submit} className="btn-primary" data-testid="vitals-submit">Save</button>
        </div>
      </div>
    </div>
  );
}
