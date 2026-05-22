import React, { useEffect, useState, useMemo } from "react";
import { Link, useParams, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import {
  Bed, Plus, MagnifyingGlass, ArrowLeft, TrashSimple, ChatCircleDots, Heartbeat, Users,
  X, Stethoscope,
} from "@phosphor-icons/react";
import { useAuth } from "../lib/AuthContext";
import WardAiChatModal from "../components/WardAiChatModal";

// ─────────────────────────────────────────────────────────────────────────────
// Ward Dashboard (the new primary hub)
// ─────────────────────────────────────────────────────────────────────────────
export function Wards() {
  const [wards, setWards] = useState([]);
  const [patients, setPatients] = useState([]);
  const [mode, setMode] = useState("dashboard"); // dashboard | search
  const [aiWard, setAiWard] = useState(null); // { id, name } when modal open
  const nav = useNavigate();

  useEffect(() => {
    (async () => {
      const [w, p] = await Promise.all([
        api.get("/wards"),
        api.get("/patients?include_deleted=false"),
      ]);
      setWards(w.data || []);
      setPatients(p.data || []);
    })();
  }, []);

  const criticalCount = useMemo(
    () => patients.filter((p) => (p.diagnosis_summary || "").match(/SAH|EDH|SDH|ICH|CVA|ICP|COMA/i)).length,
    [patients]
  );

  if (mode === "search") {
    return <InlinePatientSearch onBack={() => setMode("dashboard")} />;
  }

  return (
    <div className="space-y-8" data-testid="ward-dashboard">
      {/* Top Row: All Patients search button */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <div className="label-micro mb-1">Ward Dashboard</div>
          <h1 className="text-4xl" style={{ fontFamily: "Instrument Serif" }}>Your wards today</h1>
        </div>
        <button
          onClick={() => setMode("search")}
          className="btn-primary"
          data-testid="all-patients-btn"
        >
          <MagnifyingGlass size={16} weight="bold" /> All Patients
        </button>
      </div>

      {/* Ward Selector grid — each ward has an AI Chat button attached */}
      <div>
        <div className="label-micro mb-3">Select a ward</div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {wards.map((w) => (
            <WardTile
              key={w.id}
              ward={w}
              onOpen={() => nav(`/wards/${w.id}`)}
              onChat={() => setAiWard({ id: w.id, name: w.name })}
            />
          ))}
        </div>
      </div>

      <WardAiChatModal
        wardId={aiWard?.id}
        wardName={aiWard?.name}
        open={!!aiWard}
        onClose={() => setAiWard(null)}
      />

      {/* Stats at the bottom, visually smaller */}
      <div className="pt-4 mt-4 border-t" style={{ borderColor: "var(--border)" }}>
        <div className="label-micro mb-2">Department totals</div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
          <SmallStat label="Active cases" value={patients.length} icon={Users} testid="stat-active" />
          <SmallStat label="Critical cases" value={criticalCount} icon={Heartbeat} tone="alert" testid="stat-critical" />
          <SmallStat label="Wards with patients" value={wards.filter((w) => w.active_patient_count > 0).length} icon={Bed} testid="stat-wards-active" />
          <SmallStat label="Total bed capacity" value={wards.reduce((s, w) => s + (w.capacity || 0), 0)} icon={Stethoscope} testid="stat-capacity" />
        </div>
      </div>
    </div>
  );
}

function WardTile({ ward, onOpen, onChat }) {
  const pct = Math.min(100, ((ward.active_patient_count || 0) / (ward.capacity || 1)) * 100);
  return (
    <div
      className="card-flat overflow-hidden flex"
      data-testid={`ward-card-${ward.id}`}
    >
      <button
        onClick={onOpen}
        className="flex-1 text-left p-5 hover:bg-[var(--surface-2)] transition-colors"
        data-testid={`ward-open-${ward.id}`}
      >
        <div className="flex items-start justify-between mb-2">
          <div>
            <div className="label-micro" style={{ color: "var(--ink-3)" }}>{ward.kind}</div>
            <div className="text-xl">{ward.name}</div>
          </div>
          <Bed size={22} weight="duotone" color="var(--primary)" />
        </div>
        <div className="flex items-baseline gap-2">
          <span className="font-mono text-3xl" style={{ color: "var(--primary)" }}>
            {ward.active_patient_count}
          </span>
          <span className="text-xs" style={{ color: "var(--ink-3)" }}>
            active / {ward.capacity} beds
          </span>
        </div>
        <div className="mt-3 h-1.5 rounded-full overflow-hidden" style={{ background: "var(--surface-2)" }}>
          <div style={{ width: `${pct}%`, background: "var(--primary)", height: "100%" }} />
        </div>
      </button>

      {/* Ward AI Chat — smaller, attached button */}
      <button
        onClick={onChat}
        className="shrink-0 w-12 flex flex-col items-center justify-center gap-1 border-l transition-colors hover:bg-[var(--primary)] hover:text-[var(--inverse)]"
        style={{ borderColor: "var(--border)", color: "var(--ink-2)" }}
        data-testid={`ward-chat-${ward.id}`}
        title={`Open AI chat for ${ward.name}`}
      >
        <ChatCircleDots size={18} weight="fill" />
        <span className="text-[9px] uppercase tracking-wider">AI</span>
      </button>
    </div>
  );
}

function SmallStat({ label, value, icon: Icon, tone, testid }) {
  return (
    <div className="card-flat p-3 flex items-center gap-3" data-testid={testid}>
      <div
        className="w-8 h-8 rounded-md flex items-center justify-center shrink-0"
        style={{
          background: tone === "alert" ? "rgba(192,57,43,0.1)" : "var(--surface-2)",
          color: tone === "alert" ? "#c0392b" : "var(--ink-3)",
        }}
      >
        <Icon size={14} weight="duotone" />
      </div>
      <div className="min-w-0">
        <div className="text-[10px] uppercase tracking-wider truncate" style={{ color: "var(--ink-3)" }}>
          {label}
        </div>
        <div className="font-mono text-lg leading-tight">{value}</div>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Inline All-Patients search (no route change — "Back to Dashboard" restores)
// ─────────────────────────────────────────────────────────────────────────────
function InlinePatientSearch({ onBack }) {
  const [rows, setRows] = useState([]);
  const [q, setQ] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const refresh = async () => {
    const res = await api.get(`/patients?${q ? `search=${encodeURIComponent(q)}` : ""}`);
    setRows(res.data || []);
  };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { refresh(); }, [q]);

  return (
    <div className="space-y-6" data-testid="inline-patient-search">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <button
            onClick={onBack}
            className="btn-ghost"
            data-testid="back-to-dashboard-btn"
          >
            <ArrowLeft size={14} /> Back to Dashboard
          </button>
          <div>
            <div className="label-micro mb-0.5">Search</div>
            <h1 className="text-3xl" style={{ fontFamily: "Instrument Serif" }}>All Patients</h1>
          </div>
        </div>
        <button onClick={() => setShowCreate(true)} className="btn-primary" data-testid="new-patient-btn">
          <Plus size={16} weight="bold" /> New patient
        </button>
      </div>

      <div className="relative max-w-xl">
        <MagnifyingGlass size={16} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: "var(--ink-3)" }} />
        <input
          data-testid="patient-search"
          className="input-field pl-9"
          placeholder="Search by name or UHID"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          autoFocus
        />
        {q && (
          <button
            onClick={() => setQ("")}
            className="absolute right-3 top-1/2 -translate-y-1/2 p-1 rounded-md hover:bg-[var(--surface-2)]"
            data-testid="patient-search-clear"
          >
            <X size={12} />
          </button>
        )}
      </div>

      <PatientTable rows={rows} onChange={refresh} />
      {showCreate && <CreatePatientModal onClose={() => setShowCreate(false)} onCreated={refresh} />}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Ward detail — unchanged behaviour (opened from ward tile)
// ─────────────────────────────────────────────────────────────────────────────
export function WardDetail() {
  const { ward_id } = useParams();
  const [patients, setPatients] = useState([]);
  const [ward, setWard] = useState(null);
  const [aiOpen, setAiOpen] = useState(false);

  useEffect(() => {
    (async () => {
      const [w, p] = await Promise.all([api.get("/wards"), api.get(`/patients?ward_id=${ward_id}`)]);
      setWard((w.data || []).find((x) => x.id === ward_id));
      setPatients(p.data || []);
    })();
  }, [ward_id]);

  return (
    <div className="space-y-6">
      <Link to="/wards" className="flex items-center gap-1 text-sm" style={{ color: "var(--ink-2)" }} data-testid="back-wards">
        <ArrowLeft size={14} /> All wards
      </Link>
      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <div className="label-micro mb-1">{ward?.kind}</div>
          <h1 className="text-4xl" style={{ fontFamily: "Instrument Serif" }}>{ward?.name}</h1>
          <p className="text-sm mt-1" style={{ color: "var(--ink-2)" }}>{patients.length} active patients</p>
        </div>
        <button
          onClick={() => setAiOpen(true)}
          className="btn-primary"
          data-testid={`ward-detail-chat-${ward_id}`}
        >
          <ChatCircleDots size={14} weight="fill" /> Ward AI Chat
        </button>
      </div>
      <PatientTable rows={patients} />
      <WardAiChatModal
        wardId={ward_id}
        wardName={ward?.name}
        open={aiOpen}
        onClose={() => setAiOpen(false)}
      />
    </div>
  );
}

// Kept as a route target (old /patients URL), but sidebar no longer links to it.
export function PatientList() {
  return <InlinePatientSearch onBack={() => window.history.back()} />;
}

function PatientTable({ rows, onChange }) {
  const { user } = useAuth();
  const nav = useNavigate();
  const remove = async (id) => {
    const reason = prompt("Delete reason (required for audit):");
    if (!reason) return;
    await api.delete(`/patients/${id}`, { data: { reason } });
    onChange && onChange();
  };
  if (!rows.length) return (
    <div className="card-flat p-12 text-center" style={{ color: "var(--ink-3)" }}>
      No patients in this view.
    </div>
  );
  return (
    <div className="card-flat overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr style={{ borderBottom: "1px solid var(--border)" }}>
              <th className="text-left px-4 py-3 label-micro">Name</th>
              <th className="text-left px-4 py-3 label-micro">UHID</th>
              <th className="text-left px-4 py-3 label-micro">Age/Sex</th>
              <th className="text-left px-4 py-3 label-micro">Bed</th>
              <th className="text-left px-4 py-3 label-micro">Diagnosis</th>
              <th className="text-right px-4 py-3 label-micro">Actions</th>
            </tr>
          </thead>
          <tbody className="zebra">
            {rows.map((p) => (
              <tr key={p.id} className="table-row cursor-pointer" onClick={() => nav(`/patients/${p.id}`)} data-testid={`patient-row-${p.id}`}>
                <td className="px-4 py-3">{p.name}</td>
                <td className="px-4 py-3 font-mono text-xs">{p.uhid}</td>
                <td className="px-4 py-3 font-mono text-xs">{p.age}{p.gender}</td>
                <td className="px-4 py-3 font-mono text-xs">{p.bed || "—"}</td>
                <td className="px-4 py-3 truncate max-w-[320px]" style={{ color: "var(--ink-2)" }}>{p.diagnosis_summary}</td>
                <td className="px-4 py-3 text-right">
                  {(user?.role === "admin" || user?.role === "consultant") && (
                    <button onClick={(e) => { e.stopPropagation(); remove(p.id); }}
                            className="p-1.5 rounded hover:bg-[var(--surface-2)]" data-testid={`delete-${p.id}`}>
                      <TrashSimple size={14} color="var(--critical)" />
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function CreatePatientModal({ onClose, onCreated }) {
  const [form, setForm] = useState({ name: "", age: 40, gender: "M", ward_id: "general", bed: "", diagnosis_summary: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true); setErr("");
    try {
      await api.post("/patients", form);
      onCreated(); onClose();
    } catch (e) {
      setErr(e?.response?.data?.detail || "Failed");
    } finally { setBusy(false); }
  };
  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" onClick={onClose}>
      <div className="card-flat max-w-lg w-full p-6 space-y-4" onClick={(e) => e.stopPropagation()} data-testid="create-patient-modal">
        <h2 className="text-2xl">New patient</h2>
        <div className="grid grid-cols-2 gap-3">
          <div className="col-span-2"><label className="label-micro">Name</label>
            <input className="input-field" data-testid="patient-name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
          <div><label className="label-micro">Age</label>
            <input type="number" className="input-field" data-testid="patient-age" value={form.age} onChange={(e) => setForm({ ...form, age: +e.target.value })} /></div>
          <div><label className="label-micro">Gender</label>
            <select className="input-field" data-testid="patient-gender" value={form.gender} onChange={(e) => setForm({ ...form, gender: e.target.value })}>
              <option>M</option><option>F</option><option>Other</option>
            </select></div>
          <div><label className="label-micro">Ward</label>
            <select className="input-field" data-testid="patient-ward" value={form.ward_id} onChange={(e) => setForm({ ...form, ward_id: e.target.value })}>
              <option value="icu">ICU</option><option value="er">ER</option>
              <option value="general">General</option><option value="opd">OPD</option><option value="opinions">Opinions</option>
            </select></div>
          <div><label className="label-micro">Bed</label>
            <input className="input-field" data-testid="patient-bed" value={form.bed} onChange={(e) => setForm({ ...form, bed: e.target.value })} /></div>
          <div className="col-span-2"><label className="label-micro">Diagnosis summary</label>
            <textarea rows={2} className="input-field" data-testid="patient-diagnosis" value={form.diagnosis_summary} onChange={(e) => setForm({ ...form, diagnosis_summary: e.target.value })} /></div>
        </div>
        {err && <div className="text-sm" style={{ color: "var(--critical)" }}>{err}</div>}
        <div className="flex justify-end gap-2 pt-2">
          <button onClick={onClose} className="btn-secondary">Cancel</button>
          <button onClick={submit} disabled={busy} className="btn-primary" data-testid="create-patient-submit">Create</button>
        </div>
      </div>
    </div>
  );
}
