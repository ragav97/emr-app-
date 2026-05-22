import React, { useMemo, useState } from "react";
import { motion } from "framer-motion";
import {
  Microphone, NoteBlank, Stamp, Stethoscope, Heartbeat, CheckCircle, PlusCircle,
} from "@phosphor-icons/react";
import { api } from "../../../lib/api";
import { useAuth } from "../../../lib/AuthContext";
import EntryStampFooter, { SignedStamp, InProgressPill } from "../EntryStampFooter";

const QUICK_TOGGLES = [
  { id: "SOAP",      label: "SOAP Note",    icon: NoteBlank },
  { id: "PROGRESS",  label: "Progress",     icon: Stethoscope },
  { id: "TREATMENT", label: "Treatment",    icon: Heartbeat },
  { id: "DIAGNOSIS", label: "Diagnosis",    icon: PlusCircle },
];

/**
 * TAB 1 — Clinical & SOAP.
 * Hybrid voice/text input bar + quick-type toggles + chronological feed of notes.
 * Every entry card shows "Entered by/on" and "Approved by/on" (or In-Progress).
 */
export default function ClinicalSoapTab({ patient, notes, onRefresh, activeDate }) {
  const [kind, setKind] = useState("SOAP");

  const filtered = useMemo(() => {
    if (!activeDate) return notes;
    const hit = notes.filter((n) => n.created_at?.slice(0, 10) === activeDate);
    return hit.length ? hit : notes;
  }, [notes, activeDate]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        {QUICK_TOGGLES.map((t) => {
          const Icon = t.icon;
          const on = kind === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setKind(t.id)}
              data-testid={`soap-kind-${t.id}`}
              className="px-3 py-2 rounded-md text-sm border flex items-center gap-2 transition"
              style={{
                background: on ? "var(--primary)" : "transparent",
                color: on ? "var(--inverse)" : "var(--ink)",
                borderColor: on ? "var(--primary)" : "var(--border-strong)",
              }}
            >
              <Icon size={14} weight={on ? "fill" : "regular"} />
              {t.label}
            </button>
          );
        })}
      </div>

      <HybridInputBar patient={patient} kind={kind} onSaved={onRefresh} />

      <div className="space-y-3" data-testid="soap-feed">
        {filtered.length === 0 ? (
          <div className="card-flat p-10 text-center text-sm" style={{ color: "var(--ink-3)" }}>
            No clinical entries yet. Use the voice/text bar above to author one.
          </div>
        ) : (
          filtered.map((n) => <ClinicalEntryCard key={n.id} note={n} onSigned={onRefresh} />)
        )}
      </div>
    </div>
  );
}

// ── Input Bar ─────────────────────────────────────────────────────────────────
function HybridInputBar({ patient, kind, onSaved }) {
  const { user } = useAuth();
  const [text, setText] = useState("");
  const [rec, setRec] = useState(false);
  const [busy, setBusy] = useState(false);
  const recRef = React.useRef(null);

  const toggleVoice = () => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { alert("Speech recognition not supported in this browser."); return; }
    if (rec) { recRef.current?.stop(); return; }
    const r = new SR();
    r.lang = "en-IN"; r.continuous = true; r.interimResults = true;
    r.onresult = (e) => {
      const t = Array.from(e.results).map((x) => x[0].transcript).join(" ");
      setText(t);
    };
    r.onend = () => setRec(false);
    recRef.current = r; setRec(true); r.start();
  };

  const save = async () => {
    if (!text.trim()) return;
    setBusy(true);
    try {
      const structured = { reason_for_admission: "", assessments: "", diagnosis: "", care_plan: "", consultations: "" };
      const map = {
        SOAP: "assessments", PROGRESS: "assessments",
        TREATMENT: "care_plan", DIAGNOSIS: "diagnosis",
      };
      structured[map[kind] || "assessments"] = text;
      await api.post("/clinical-notes", {
        case_id: patient.id,
        source: rec ? "VOICE" : "MANUAL",
        structured_data: structured,
        raw_text: `[${kind}] ${text}`,
      });
      setText("");
      onSaved && onSaved();
    } finally { setBusy(false); }
  };

  return (
    <div className="card-flat p-4" data-testid="hybrid-input-bar">
      <div className="label-micro mb-2">
        {kind} · by {user?.name} ({user?.role})
      </div>
      <div className="flex gap-2">
        <button
          onClick={toggleVoice}
          className="btn-secondary shrink-0"
          data-testid="voice-toggle-btn"
          title={rec ? "Stop recording" : "Start voice dictation"}
          style={rec ? { background: "var(--critical)", color: "white", borderColor: "var(--critical)" } : {}}
        >
          <Microphone size={14} weight={rec ? "fill" : "regular"} />
          {rec ? "Stop" : "Voice"}
        </button>
        <textarea
          rows={3}
          className="input-field flex-1"
          placeholder={`Type ${kind.toLowerCase()} details or tap Voice to dictate…`}
          value={text}
          onChange={(e) => setText(e.target.value)}
          data-testid="hybrid-input-text"
        />
        <button
          onClick={save}
          disabled={busy || !text.trim()}
          className="btn-primary shrink-0 disabled:opacity-50"
          data-testid="hybrid-input-save"
        >
          <Stamp size={14} weight="fill" /> {busy ? "Saving…" : "Save"}
        </button>
      </div>
    </div>
  );
}

// ── Entry Card ────────────────────────────────────────────────────────────────
function ClinicalEntryCard({ note, onSigned }) {
  const [busy, setBusy] = useState(false);
  const sign = async () => {
    setBusy(true);
    try {
      await api.post(`/clinical-notes/${note.id}/sign`);
      onSigned && onSigned();
    } finally { setBusy(false); }
  };

  const sections = [
    ["Subjective / Reason",    note.structured_data?.reason_for_admission],
    ["Objective / Assessment", note.structured_data?.assessments],
    ["Diagnosis",              note.structured_data?.diagnosis],
    ["Plan / Treatment",       note.structured_data?.care_plan],
    ["Consultation",           note.structured_data?.consultations],
  ].filter(([, v]) => v);

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}
      className="card-flat p-5" data-testid={`soap-entry-${note.id}`}
    >
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-2">
          <span className="chip text-[10px] uppercase">{note.source || "note"}</span>
          {note.is_signed ? (
            <SignedStamp signer={note.signed_by_name} />
          ) : (
            <InProgressPill />
          )}
        </div>
        {!note.is_signed && (
          <button
            onClick={sign}
            disabled={busy}
            className="btn-primary text-xs"
            data-testid={`soap-sign-${note.id}`}
          >
            <Stamp size={12} weight="fill" /> {busy ? "Signing…" : "E-sign"}
          </button>
        )}
      </div>

      <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
        {sections.length === 0 && note.raw_text && (
          <div className="md:col-span-2 whitespace-pre-wrap" style={{ color: "var(--ink-2)" }}>
            {note.raw_text}
          </div>
        )}
        {sections.map(([label, val]) => (
          <div key={label}>
            <div className="label-micro mb-0.5">{label}</div>
            <div style={{ color: "var(--ink-2)" }}>{val}</div>
          </div>
        ))}
      </div>

      <EntryStampFooter
        enteredBy={note.author_name}
        enteredAt={note.created_at}
        approvedBy={note.is_signed ? (note.signed_by_name || note.author_name) : null}
        approvedAt={note.is_signed ? (note.signed_at || note.created_at) : null}
        testid={`soap-footer-${note.id}`}
      />
    </motion.div>
  );
}
