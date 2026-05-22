import React, { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api, API } from "../lib/api";
import ImagingViewer from "../components/ImagingViewer";
import {
  Microphone, Stop, Plus, X, FilePdf, CheckCircle, Stethoscope, Brain, Warning,
  CalendarBlank, PaperPlaneTilt, Pill, Spinner, MagnifyingGlass, Pencil, Flask,
} from "@phosphor-icons/react";
import { useAuth } from "../lib/AuthContext";

const COMPLAINT_CHIPS = [
  "Headache", "Seizures", "Weakness", "Numbness", "Altered sensorium", "Vomiting",
  "Neck pain", "Back pain", "Gait instability", "Tremor", "Blurred vision",
  "Speech difficulty", "Loss of consciousness", "Memory loss", "Tingling",
];
const EXAM_FIELDS = [
  { key: "gcs", label: "GCS", placeholder: "e.g. 15/15 (E4V5M6)" },
  { key: "cranial_nerves", label: "Cranial Nerves", placeholder: "CN II-XII intact" },
  { key: "motor", label: "Motor", placeholder: "5/5 in all 4 limbs" },
  { key: "sensory", label: "Sensory", placeholder: "Intact to all modalities" },
  { key: "gait", label: "Gait", placeholder: "Normal / ataxic / hemiparetic" },
  { key: "reflexes", label: "Reflexes", placeholder: "Symmetric 2+" },
];
const INV_CATALOG = {
  Bloods: ["CBC", "Creatinine", "Na/K", "LFT", "ESR", "CRP", "Coag profile", "HbA1c", "TSH", "Vit B12"],
  Imaging: ["CT Brain plain", "CT Brain contrast", "MRI Brain plain", "MRI Brain + contrast", "MRA", "MRV", "CT Spine", "MRI Spine"],
  Special: ["EEG", "EMG/NCS", "CSF study", "Vestibular assessment", "Visual fields", "OCT"],
};

export default function OpdCaseSheet() {
  const { patient_id: paramId } = useParams();
  const nav = useNavigate();
  const { user } = useAuth();

  const [patients, setPatients] = useState([]);
  const [patient, setPatient] = useState(null);

  const [cc, setCc] = useState({ tags: [], text: "", mode: "quick" });
  const [hopi, setHopi] = useState("");
  const [exam, setExam] = useState({ tags: {}, text: "", mode: "quick" });
  const [comments, setComments] = useState("");
  const [investigations, setInvestigations] = useState([]);
  const [diagnosis, setDiagnosis] = useState("");
  const [plan, setPlan] = useState("");
  const [prescriptions, setPrescriptions] = useState([]);
  const [followUp, setFollowUp] = useState("");
  const [imagingIds, setImagingIds] = useState([]);

  const [showInvModal, setShowInvModal] = useState(false);
  const [showInsights, setShowInsights] = useState(false);
  const [insights, setInsights] = useState(null);
  const [insightsBusy, setInsightsBusy] = useState(false);
  const [savedId, setSavedId] = useState(null);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState(null);
  const flash = (msg, kind = "ok") => { setToast({ msg, kind }); setTimeout(() => setToast(null), 3500); };

  useEffect(() => {
    api.get("/patients").then((r) => {
      setPatients(r.data || []);
      if (paramId) setPatient((r.data || []).find((p) => p.id === paramId));
    });
  }, [paramId]);

  const fetchInsights = async () => {
    if (!patient) return flash("Select a patient first", "err");
    setInsightsBusy(true); setShowInsights(true);
    try {
      const q = `${diagnosis || cc.tags.join(", ") || "neurosurgical assessment"}; plan: ${plan}`;
      const r = await api.post("/clinical-evidence", { patient_id: patient.id, query: q });
      setInsights(r.data);
    } catch (e) { flash("Evidence fetch failed", "err"); }
    finally { setInsightsBusy(false); }
  };

  const save = async () => {
    if (!patient) return flash("Select a patient first", "err");
    setBusy(true);
    try {
      const payload = {
        patient_id: patient.id,
        chief_complaints: cc.text,
        chief_complaints_tags: cc.tags,
        hopi,
        examination: exam.text,
        exam_tags: exam.tags,
        additional_comments: comments,
        investigations,
        diagnosis,
        plan,
        prescriptions,
        follow_up_date: followUp || null,
        imaging_ids: imagingIds,
      };
      const r = await api.post("/opd/notes", payload);
      setSavedId(r.data.id);
      flash("Signed & saved");
    } catch (e) {
      flash(e?.response?.data?.detail || "Save failed", "err");
    } finally { setBusy(false); }
  };

  const generatePdf = async () => {
    if (!savedId) { await save(); }
    const id = savedId || (await (async () => {
      await save();
      // setSavedId is async — pull fresh from latest list
      const r = await api.get(`/opd/notes/${patient.id}`);
      return r.data?.[0]?.id;
    })());
    if (!id) return;
    const res = await fetch(`${API}/opd/notes/${id}/pdf`, { credentials: "include" });
    if (!res.ok) return flash("PDF failed", "err");
    const blob = await res.blob();
    const u = URL.createObjectURL(blob);
    const a = document.createElement("a"); a.href = u;
    a.download = `opd_${patient.uhid || patient.id}_${new Date().toISOString().slice(0, 10)}.pdf`;
    document.body.appendChild(a); a.click(); a.remove();
    URL.revokeObjectURL(u);
    flash("PDF downloaded");
  };

  const sendToPharmacy = async () => {
    if (!prescriptions.length) return flash("Add prescriptions first", "err");
    if (!savedId) await save();
    try {
      const id = savedId || (await api.get(`/opd/notes/${patient.id}`)).data?.[0]?.id;
      const r = await api.post("/opd/pharmacy/send", { note_id: id });
      flash(`Routed Rx to ${r.data.pharmacy_id} (${r.data.prescriptions.length} drugs)`);
    } catch (e) {
      flash(e?.response?.data?.detail || "Pharmacy send failed", "err");
    }
  };

  return (
    <div className="pb-28" data-testid="opd-case-sheet">
      {/* STICKY DEMOGRAPHICS HEADER */}
      <div
        className="sticky top-16 z-20 -mx-4 md:-mx-8 px-4 md:px-8 py-3 mb-4 border-b"
        style={{ background: "var(--bg)", borderColor: "var(--border)" }}
      >
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2">
            <Stethoscope size={18} weight="duotone" style={{ color: "var(--primary)" }} />
            <span className="label-micro">OPD Case Sheet</span>
          </div>
          {patient ? (
            <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
              <Demog label="Name" value={patient.name} />
              <Demog label="Age/Sex" value={`${patient.age}${patient.gender}`} mono />
              <Demog label="UHID" value={patient.uhid} mono />
              <Demog label="Date" value={new Date().toLocaleDateString("en-IN")} mono />
            </div>
          ) : (
            <PatientPicker patients={patients} onPick={setPatient} />
          )}
          {patient && (
            <button onClick={() => setPatient(null)} className="btn-ghost text-xs ml-auto" data-testid="opd-change-patient">
              <Pencil size={12} /> Change
            </button>
          )}
        </div>
      </div>

      {/* MAIN CONTENT */}
      <div className="space-y-4">
        {/* Chief Complaints */}
        <Section title="Chief Complaints" icon={Microphone}>
          <ModeToggle value={cc.mode} onChange={(mode) => setCc({ ...cc, mode })} />
          {cc.mode === "quick" ? (
            <div className="flex flex-wrap gap-2">
              {COMPLAINT_CHIPS.map((c) => {
                const on = cc.tags.includes(c);
                return (
                  <button
                    key={c}
                    onClick={() => setCc({ ...cc, tags: on ? cc.tags.filter((x) => x !== c) : [...cc.tags, c] })}
                    className="chip"
                    data-testid={`cc-chip-${c}`}
                    style={{
                      background: on ? "var(--primary)" : "var(--surface-2)",
                      color: on ? "var(--inverse)" : "var(--ink-2)",
                      cursor: "pointer",
                    }}
                  >
                    {on ? "✓ " : ""}{c}
                  </button>
                );
              })}
            </div>
          ) : (
            <VoiceEnabledTextarea
              value={cc.text} onChange={(t) => setCc({ ...cc, text: t })}
              placeholder="Free-text complaints…" rows={3}
              testid="cc-freetext"
            />
          )}
        </Section>

        {/* HOPI */}
        <Section title="History of Presenting Illness (HOPI)" icon={Microphone}>
          <VoiceEnabledTextarea
            value={hopi} onChange={setHopi}
            placeholder="Onset, duration, progression, associated symptoms, red flags…"
            rows={4}
            testid="hopi-input"
          />
        </Section>

        {/* Examination */}
        <Section title="Examination" icon={Microphone}>
          <ModeToggle value={exam.mode} onChange={(mode) => setExam({ ...exam, mode })} />
          {exam.mode === "quick" ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
              {EXAM_FIELDS.map((f) => (
                <div key={f.key}>
                  <label className="label-micro">{f.label}</label>
                  <input
                    className="input-field text-sm"
                    placeholder={f.placeholder}
                    value={exam.tags[f.key] || ""}
                    onChange={(e) => setExam({ ...exam, tags: { ...exam.tags, [f.key]: e.target.value } })}
                    data-testid={`exam-${f.key}`}
                  />
                </div>
              ))}
            </div>
          ) : (
            <VoiceEnabledTextarea
              value={exam.text} onChange={(t) => setExam({ ...exam, text: t })}
              placeholder="Free-text examination…" rows={4}
              testid="exam-freetext"
            />
          )}
        </Section>

        {/* Additional Comments */}
        <Section title="Additional Comments">
          <VoiceEnabledTextarea
            value={comments} onChange={setComments}
            placeholder="Clinical reasoning, social context, consent, patient preferences…"
            rows={3}
            testid="comments-input"
          />
        </Section>

        {/* Investigations & Imaging */}
        <Section title="Investigations & Imaging" icon={Flask}>
          <div className="flex items-center gap-2 mb-3 flex-wrap">
            <button onClick={() => setShowInvModal(true)} className="btn-primary text-sm" data-testid="add-investigations">
              <Plus size={12} weight="bold" /> Add Investigations
            </button>
            <span className="text-xs" style={{ color: "var(--ink-3)" }}>
              {investigations.length} selected
            </span>
          </div>
          {investigations.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mb-3">
              {investigations.map((inv, i) => (
                <span key={i} className="chip chip-primary text-[11px]" data-testid={`inv-${inv.name}`}>
                  {inv.category}: {inv.name}
                  <button onClick={() => setInvestigations(investigations.filter((_, idx) => idx !== i))}>
                    <X size={10} />
                  </button>
                </span>
              ))}
            </div>
          )}

          <div className="label-micro mt-2 mb-2">Imaging</div>
          <ImagingViewer
            patientId={patient?.id}
            selectedIds={imagingIds}
            onSelectedChange={setImagingIds}
          />
        </Section>

        {/* Diagnosis & Plan with RAG insights */}
        <Section title="Diagnosis & Plan" icon={Brain}>
          <div className="flex items-center justify-end mb-2">
            <button onClick={fetchInsights} className="btn-ghost text-xs" data-testid="opd-ai-insights">
              <Brain size={12} weight="fill" /> AI Insights (evidence-based)
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label className="label-micro">Diagnosis</label>
              <VoiceEnabledTextarea
                value={diagnosis} onChange={setDiagnosis} rows={4}
                placeholder="Primary + differentials"
                testid="diagnosis-input"
              />
            </div>
            <div>
              <label className="label-micro">Plan</label>
              <VoiceEnabledTextarea
                value={plan} onChange={setPlan} rows={4}
                placeholder="Imaging, consults, admission, outpatient care…"
                testid="plan-input"
              />
            </div>
          </div>
        </Section>

        {/* Pharmacy / Rx */}
        <Section title="Prescriptions" icon={Pill}>
          <PrescriptionEditor rx={prescriptions} onChange={setPrescriptions} />
        </Section>

        {/* Follow-up */}
        <Section title="Follow-up" icon={CalendarBlank}>
          <input
            type="date"
            className="input-field text-sm max-w-[240px]"
            value={followUp}
            onChange={(e) => setFollowUp(e.target.value)}
            data-testid="follow-up-date"
          />
        </Section>
      </div>

      {/* ACTION BAR */}
      <div
        className="fixed bottom-0 left-0 right-0 md:left-[260px] z-30 border-t px-4 md:px-8 py-3 flex flex-wrap items-center justify-end gap-2"
        style={{ background: "var(--surface)", borderColor: "var(--border)" }}
      >
        <div className="mr-auto text-xs" style={{ color: "var(--ink-3)" }}>
          {savedId ? <><CheckCircle size={12} weight="fill" className="inline" /> Signed as {user?.name}</> : "Unsigned draft"}
        </div>
        <button onClick={generatePdf} className="btn-secondary text-sm" disabled={busy} data-testid="opd-pdf-btn">
          <FilePdf size={14} /> Generate PDF
        </button>
        <button onClick={sendToPharmacy} className="btn-secondary text-sm" disabled={busy} data-testid="opd-pharmacy-btn">
          <PaperPlaneTilt size={14} /> Send to Pharmacy
        </button>
        <button onClick={save} className="btn-primary text-sm" disabled={busy || !patient} data-testid="opd-sign-btn">
          {busy ? <Spinner size={14} className="animate-spin" /> : <CheckCircle size={14} weight="fill" />}
          Sign & Save
        </button>
      </div>

      {showInvModal && (
        <InvestigationModal
          selected={investigations}
          onClose={() => setShowInvModal(false)}
          onSave={(list) => { setInvestigations(list); setShowInvModal(false); }}
        />
      )}
      {showInsights && (
        <InsightsSidePanel
          onClose={() => setShowInsights(false)}
          data={insights}
          busy={insightsBusy}
        />
      )}
      {toast && (
        <div
          className="fixed bottom-20 right-6 z-50 px-4 py-3 rounded-md text-sm shadow-lg flex items-center gap-2"
          style={{ background: toast.kind === "ok" ? "var(--primary)" : "var(--danger, #dc3545)", color: "var(--inverse)" }}
          data-testid="opd-toast"
        >
          {toast.kind === "ok" ? <CheckCircle size={14} weight="fill" /> : <Warning size={14} weight="fill" />}
          {toast.msg}
        </div>
      )}
    </div>
  );
}

// ─────────────────────────────────────────────────────────────────────────────
// Sub-components
// ─────────────────────────────────────────────────────────────────────────────
function Demog({ label, value, mono }) {
  return (
    <div>
      <div className="text-[9px] uppercase tracking-wider" style={{ color: "var(--ink-3)" }}>{label}</div>
      <div className={mono ? "font-mono text-xs" : "text-sm"}>{value || "—"}</div>
    </div>
  );
}

function PatientPicker({ patients, onPick }) {
  const [q, setQ] = useState("");
  const filt = patients.filter((p) =>
    !q || p.name.toLowerCase().includes(q.toLowerCase()) || (p.uhid || "").includes(q)
  ).slice(0, 8);
  return (
    <div className="flex items-center gap-2 relative flex-1 min-w-[280px]">
      <MagnifyingGlass size={14} style={{ color: "var(--ink-3)" }} />
      <input
        className="input-field text-sm flex-1" placeholder="Select patient by name or UHID…"
        value={q} onChange={(e) => setQ(e.target.value)}
        data-testid="opd-patient-search"
      />
      {q && filt.length > 0 && (
        <div className="absolute top-full mt-1 left-6 right-0 card-flat p-1 z-30 max-h-64 overflow-y-auto" style={{ background: "var(--surface)" }}>
          {filt.map((p) => (
            <button
              key={p.id} onClick={() => onPick(p)}
              className="w-full text-left px-2 py-1.5 text-xs hover:bg-[var(--surface-2)] rounded"
              data-testid={`opd-pick-${p.id}`}
            >
              {p.name} <span className="font-mono" style={{ color: "var(--ink-3)" }}>{p.uhid}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Section({ title, icon: Icon, children }) {
  return (
    <div className="card-flat p-4">
      <div className="flex items-center gap-2 mb-3">
        {Icon && <Icon size={14} weight="duotone" style={{ color: "var(--primary)" }} />}
        <h3 className="text-sm font-semibold">{title}</h3>
      </div>
      {children}
    </div>
  );
}

function ModeToggle({ value, onChange }) {
  return (
    <div className="inline-flex text-[10px] rounded-md mb-3 overflow-hidden" style={{ border: "1px solid var(--border)" }}>
      {["quick", "text"].map((m) => (
        <button
          key={m}
          onClick={() => onChange(m)}
          className="px-3 py-1.5 uppercase tracking-wider"
          style={{
            background: value === m ? "var(--primary)" : "transparent",
            color: value === m ? "var(--inverse)" : "var(--ink-2)",
          }}
          data-testid={`toggle-${m}`}
        >
          {m === "quick" ? "Quick Select" : "Free Text"}
        </button>
      ))}
    </div>
  );
}

function VoiceEnabledTextarea({ value, onChange, placeholder, rows = 3, testid }) {
  const [rec, setRec] = useState(false);
  const recRef = React.useRef(null);

  const toggle = () => {
    if (rec) {
      recRef.current?.stop();
      setRec(false);
      return;
    }
    const Sp = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Sp) { alert("SpeechRecognition not supported on this browser"); return; }
    const r = new Sp();
    r.lang = "en-IN"; r.interimResults = true; r.continuous = true;
    let finalTranscript = "";
    r.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) finalTranscript += t + " ";
        else interim += t;
      }
      const combined = (value ? value + " " : "") + (finalTranscript + interim).trim();
      onChange(combined);
    };
    r.onend = () => setRec(false);
    r.start();
    recRef.current = r;
    setRec(true);
  };

  return (
    <div className="relative">
      <textarea
        rows={rows}
        className="input-field text-sm w-full pr-10"
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        data-testid={testid}
      />
      <button
        type="button"
        onClick={toggle}
        className="absolute top-2 right-2 p-1.5 rounded-md"
        style={{ background: rec ? "#c0392b" : "var(--surface-2)", color: rec ? "white" : "var(--ink-2)" }}
        title={rec ? "Stop" : "Dictate"}
        data-testid={`${testid}-mic`}
      >
        {rec ? <Stop size={12} weight="fill" /> : <Microphone size={12} weight="fill" />}
      </button>
    </div>
  );
}

function PrescriptionEditor({ rx, onChange }) {
  const addRx = () => onChange([...rx, { drug: "", dose: "", route: "PO", frequency: "q8h", duration: "5 days" }]);
  const upd = (i, k, v) => onChange(rx.map((r, idx) => idx === i ? { ...r, [k]: v } : r));
  const rm = (i) => onChange(rx.filter((_, idx) => idx !== i));
  return (
    <div className="space-y-2">
      {rx.length === 0 && <div className="text-xs" style={{ color: "var(--ink-3)" }}>No prescriptions yet.</div>}
      {rx.map((r, i) => (
        <div key={i} className="grid grid-cols-[1fr,100px,100px,100px,100px,auto] gap-2 items-center">
          <input className="input-field text-sm" placeholder="Drug" value={r.drug} onChange={(e) => upd(i, "drug", e.target.value)} data-testid={`rx-drug-${i}`} />
          <input className="input-field text-sm" placeholder="500 mg" value={r.dose} onChange={(e) => upd(i, "dose", e.target.value)} />
          <select className="input-field text-sm" value={r.route} onChange={(e) => upd(i, "route", e.target.value)}>
            {["PO", "IV", "IM", "SC", "PR", "SL", "INH"].map((o) => <option key={o}>{o}</option>)}
          </select>
          <input className="input-field text-sm" placeholder="q8h" value={r.frequency} onChange={(e) => upd(i, "frequency", e.target.value)} />
          <input className="input-field text-sm" placeholder="5 days" value={r.duration} onChange={(e) => upd(i, "duration", e.target.value)} />
          <button onClick={() => rm(i)} className="p-2 rounded hover:bg-[var(--surface-2)]"><X size={12} /></button>
        </div>
      ))}
      <button onClick={addRx} className="btn-ghost text-xs" data-testid="add-rx"><Plus size={12} weight="bold" /> Add drug</button>
    </div>
  );
}

function InvestigationModal({ selected, onClose, onSave }) {
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState(selected || []);
  const toggle = (category, name) => {
    const exists = picked.find((p) => p.name === name && p.category === category);
    setPicked(exists ? picked.filter((p) => !(p.name === name && p.category === category))
                     : [...picked, { category, name, note: "" }]);
  };
  const isOn = (c, n) => picked.some((p) => p.category === c && p.name === n);

  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" onClick={onClose}>
      <div className="card-flat w-[720px] max-w-full max-h-[85vh] overflow-hidden flex flex-col" onClick={(e) => e.stopPropagation()} data-testid="inv-modal">
        <div className="sticky top-0 p-3 border-b flex items-center gap-3" style={{ background: "var(--surface)", borderColor: "var(--border)" }}>
          <MagnifyingGlass size={14} style={{ color: "var(--ink-3)" }} />
          <input className="input-field text-sm flex-1" placeholder="Search investigations…" value={q} onChange={(e) => setQ(e.target.value)} autoFocus data-testid="inv-search" />
          <button onClick={onClose} className="btn-ghost text-xs"><X size={12} /></button>
        </div>
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {Object.entries(INV_CATALOG).map(([cat, items]) => {
            const filt = items.filter((n) => !q || n.toLowerCase().includes(q.toLowerCase()));
            if (!filt.length) return null;
            return (
              <div key={cat}>
                <div className="label-micro mb-2">{cat}</div>
                <div className="flex flex-wrap gap-1.5">
                  {filt.map((name) => {
                    const on = isOn(cat, name);
                    return (
                      <button
                        key={name} onClick={() => toggle(cat, name)}
                        className="chip"
                        data-testid={`inv-chip-${name}`}
                        style={{ background: on ? "var(--primary)" : "var(--surface-2)",
                                 color: on ? "var(--inverse)" : "var(--ink-2)", cursor: "pointer" }}
                      >
                        {on ? "✓ " : ""}{name}
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
        <div className="p-3 border-t flex justify-end gap-2" style={{ borderColor: "var(--border)" }}>
          <span className="text-xs mr-auto" style={{ color: "var(--ink-3)" }}>{picked.length} selected</span>
          <button onClick={onClose} className="btn-ghost text-sm">Cancel</button>
          <button onClick={() => onSave(picked)} className="btn-primary text-sm" data-testid="inv-save">
            <CheckCircle size={12} weight="fill" /> Add to note
          </button>
        </div>
      </div>
    </div>
  );
}

function InsightsSidePanel({ onClose, data, busy }) {
  return (
    <>
      <div className="fixed inset-0 z-40 bg-black/40 md:bg-transparent" onClick={onClose} />
      <div
        className="fixed top-0 right-0 bottom-0 z-50 w-full md:w-[420px] overflow-y-auto border-l"
        style={{ background: "var(--surface)", borderColor: "var(--border)" }}
        data-testid="insights-panel"
      >
        <div className="sticky top-0 px-4 py-3 border-b flex items-center justify-between" style={{ background: "var(--surface)", borderColor: "var(--border)" }}>
          <div className="flex items-center gap-2">
            <Brain size={16} weight="duotone" style={{ color: "var(--primary)" }} />
            <div>
              <div className="label-micro">AI Insights</div>
              <div className="text-sm font-semibold">Evidence-Based Protocols</div>
            </div>
          </div>
          <button onClick={onClose} className="btn-ghost text-xs"><X size={12} /></button>
        </div>
        <div className="p-4 space-y-3">
          {busy && <div className="flex items-center gap-2 text-sm"><Spinner size={14} className="animate-spin" /> Consulting evidence base…</div>}
          {!busy && !data && <div className="text-xs" style={{ color: "var(--ink-3)" }}>No insights yet.</div>}
          {!busy && data && (
            <>
              {(data.insights || []).map((it, i) => (
                <div key={i} className="p-3 rounded-md" style={{ background: "var(--surface-2)" }} data-testid={`insight-${i}`}>
                  <div className="text-xs font-semibold mb-1">{it.title || `Insight ${i + 1}`}</div>
                  <div className="text-xs" style={{ color: "var(--ink-2)" }}>{it.body || it.text || it}</div>
                  {it.sources?.length > 0 && (
                    <div className="mt-2 text-[10px]" style={{ color: "var(--ink-3)" }}>
                      Sources: {it.sources.slice(0, 3).join(" · ")}
                    </div>
                  )}
                </div>
              ))}
              {(data.watch_outs || []).length > 0 && (
                <div className="p-3 rounded-md" style={{ background: "rgba(220,53,69,0.08)" }}>
                  <div className="text-xs font-semibold flex items-center gap-1 mb-1" style={{ color: "#c0392b" }}>
                    <Warning size={12} weight="fill" /> Watch-outs
                  </div>
                  <ul className="text-xs ml-4 list-disc space-y-0.5">
                    {(data.watch_outs || []).map((w, i) => <li key={i}>{typeof w === "string" ? w : (w.text || w.body)}</li>)}
                  </ul>
                </div>
              )}
              <div className="p-2.5 rounded-md text-[10px] flex items-start gap-2" style={{ background: "rgba(220,53,69,0.12)", color: "#c0392b" }}>
                <Warning size={11} weight="fill" className="mt-0.5" />
                <span>Clinical Decision Support Only. Must be verified by a Consultant.</span>
              </div>
            </>
          )}
        </div>
      </div>
    </>
  );
}
