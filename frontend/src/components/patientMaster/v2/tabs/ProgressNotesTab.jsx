import React, { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import {
  Microphone, Stamp, Warning, Clock, CheckCircle, Pill, Flask, ImageSquare,
  LinkSimple, User,
} from "@phosphor-icons/react";
import { api } from "../../../../lib/api";
import { useAuth } from "../../../../lib/AuthContext";
import { derivePatientLock } from "../lockState";
import { formatStamp } from "../../EntryStampFooter";
import { usePatientContext } from "../PatientContext";

const SOAP_COLORS = {
  S: { name: "Subjective", color: "#2563eb", bg: "rgba(37,99,235,0.08)",  border: "rgba(37,99,235,0.3)" },
  O: { name: "Objective",  color: "#059669", bg: "rgba(5,150,105,0.08)",  border: "rgba(5,150,105,0.3)" },
  A: { name: "Assessment", color: "#7c3aed", bg: "rgba(124,58,237,0.08)", border: "rgba(124,58,237,0.3)" },
  P: { name: "Plan",       color: "#ea580c", bg: "rgba(234,88,12,0.08)",  border: "rgba(234,88,12,0.3)" },
};

const MED_REGEX = /\b(Levetiracetam|Mannitol|Phenytoin|Aspirin|Clopidogrel|Heparin|Enoxaparin|Paracetamol|Dexamethasone|Ceftriaxone|Metronidazole|Vancomycin|Amoxicillin|Piperacillin|Midazolam|Propofol|Fentanyl|Morphine|Noradrenaline|Adrenaline|Dopamine|Atorvastatin|Insulin|Labetalol|Nimodipine|Thiopental)\b/gi;

/**
 * TAB 2 — Progress Notes (SOAP).
 * Sticky "In Progress" section + chronological feed with color-coded sections.
 * Linked Items UI: badges for orders/labs/imaging; auto-linked medication
 * mentions are underlined.
 */
export default function ProgressNotesTab({ patient, notes, onRefresh }) {
  const { user } = useAuth();
  const { consumePrefill } = usePatientContext();
  const lock = derivePatientLock(patient);
  const [soap, setSoap] = useState({ S: "", O: "", A: "", P: "" });
  const [busy, setBusy] = useState(false);

  // Consume AI prefill when the tab mounts/re-renders
  useEffect(() => {
    const p = consumePrefill("add_progress_note");
    if (p) {
      if (p.soap) {
        setSoap({
          S: p.soap.S || "", O: p.soap.O || "",
          A: p.soap.A || "", P: p.soap.P || "",
        });
      } else if (p.raw_text) {
        // Fallback: dump the raw message into Subjective
        setSoap((prev) => ({ ...prev, S: p.raw_text }));
      }
    }
  }, [consumePrefill]);

  const inProgress = useMemo(() => notes.filter((n) => !n.is_signed), [notes]);
  const finalised  = useMemo(() => notes.filter((n) =>  n.is_signed), [notes]);

  const saveAsDraft = async () => {
    if (!Object.values(soap).some((v) => v.trim())) return;
    setBusy(true);
    try {
      await api.post("/clinical-notes", {
        case_id: patient.id, source: "MANUAL",
        structured_data: {
          reason_for_admission: soap.S, assessments: soap.O,
          diagnosis: soap.A, care_plan: soap.P, consultations: "",
        },
        raw_text: `S: ${soap.S}\nO: ${soap.O}\nA: ${soap.A}\nP: ${soap.P}`,
      });
      setSoap({ S: "", O: "", A: "", P: "" });
      onRefresh && onRefresh();
    } finally { setBusy(false); }
  };

  const signAndSave = async () => {
    if (!Object.values(soap).some((v) => v.trim())) return;
    setBusy(true);
    try {
      const { data } = await api.post("/clinical-notes", {
        case_id: patient.id, source: "MANUAL",
        structured_data: {
          reason_for_admission: soap.S, assessments: soap.O,
          diagnosis: soap.A, care_plan: soap.P, consultations: "",
        },
        raw_text: `S: ${soap.S}\nO: ${soap.O}\nA: ${soap.A}\nP: ${soap.P}`,
      });
      await api.post(`/clinical-notes/${data.id}/sign`);
      setSoap({ S: "", O: "", A: "", P: "" });
      onRefresh && onRefresh();
    } finally { setBusy(false); }
  };

  return (
    <div className="space-y-5" data-testid="progress-notes-tab">
      {/* Composer */}
      <div className="card-flat p-5 space-y-3">
        <div className="label-micro flex items-center gap-1">
          <User size={10} /> {user?.name} · {user?.role}
        </div>
        {Object.entries(SOAP_COLORS).map(([k, meta]) => (
          <SoapField key={k} letter={k} meta={meta}
            value={soap[k]}
            onChange={(v) => setSoap({ ...soap, [k]: v })}
            disabled={!lock.canEdit} />
        ))}
        <div className="flex items-center justify-between pt-2 border-t"
          style={{ borderColor: "var(--border)" }}>
          <div className="text-xs" style={{ color: "var(--ink-3)" }}>
            {lock.canEdit
              ? "Save as draft to capture in-progress work, or Sign & Save to finalise."
              : "Record locked — notes cannot be added."}
          </div>
          <div className="flex gap-2">
            <button
              onClick={saveAsDraft}
              disabled={busy || !lock.canEdit || !Object.values(soap).some((v) => v.trim())}
              className="btn-secondary text-sm disabled:opacity-50"
              data-testid="progress-save-draft"
            >
              <Clock size={12} /> Save as draft
            </button>
            <button
              onClick={signAndSave}
              disabled={busy || !lock.canEdit || !Object.values(soap).some((v) => v.trim())}
              className="btn-primary text-sm disabled:opacity-50"
              data-testid="progress-sign-save"
            >
              <Stamp size={12} weight="fill" /> {busy ? "Saving…" : "Sign & Save"}
            </button>
          </div>
        </div>
      </div>

      {/* Sticky "In Progress" section */}
      {inProgress.length > 0 && (
        <section className="sticky top-[160px] z-10 -mx-2 px-2 pt-1">
          <div
            className="rounded-lg p-4 border"
            style={{
              background: "rgba(217,119,6,0.08)",
              borderColor: "rgba(217,119,6,0.4)",
            }}
            data-testid="in-progress-section"
          >
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-1.5 font-medium">
                <Warning size={13} weight="fill" color="#D97706" />
                <span style={{ color: "#a16207" }}>
                  In Progress — {inProgress.length} unfinalised note{inProgress.length === 1 ? "" : "s"}
                </span>
              </div>
            </div>
            <div className="space-y-2">
              {inProgress.map((n) => (
                <ProgressEntryCard key={n.id} note={n} onSigned={onRefresh} highlight />
              ))}
            </div>
          </div>
        </section>
      )}

      {/* Finalised feed */}
      <section className="space-y-2">
        <div className="label-micro mb-1">Chronological feed ({finalised.length})</div>
        {finalised.length === 0 ? (
          <div className="card-flat p-8 text-center text-sm" style={{ color: "var(--ink-3)" }}>
            No finalised progress notes yet.
          </div>
        ) : (
          finalised.map((n) => <ProgressEntryCard key={n.id} note={n} />)
        )}
      </section>
    </div>
  );
}

function SoapField({ letter, meta, value, onChange, disabled }) {
  const recRef = useRef(null);
  const [rec, setRec] = useState(false);
  const toggleVoice = () => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { alert("Voice not supported"); return; }
    if (rec) { recRef.current?.stop(); return; }
    const r = new SR();
    r.lang = "en-IN"; r.continuous = true; r.interimResults = true;
    r.onresult = (e) => onChange(Array.from(e.results).map((x) => x[0].transcript).join(" "));
    r.onend = () => setRec(false);
    recRef.current = r; setRec(true); r.start();
  };
  return (
    <div>
      <div className="flex items-center gap-2 mb-1">
        <span className="w-6 h-6 rounded-md flex items-center justify-center text-xs font-bold font-mono"
          style={{ background: meta.color, color: "white" }}>{letter}</span>
        <span className="label-micro" style={{ color: meta.color }}>{meta.name}</span>
        <button onClick={toggleVoice} disabled={disabled}
          className="ml-auto text-[10px] flex items-center gap-1 px-2 py-0.5 rounded disabled:opacity-50"
          style={rec
            ? { background: "#dc2626", color: "white" }
            : { background: "rgba(0,0,0,0.05)", color: "var(--ink-2)" }}>
          <Microphone size={10} weight={rec ? "fill" : "regular"} /> {rec ? "Stop" : "Voice"}
        </button>
      </div>
      <textarea
        rows={letter === "S" || letter === "P" ? 3 : 2}
        className="input-field text-sm"
        style={{ borderLeft: `3px solid ${meta.color}`, background: meta.bg }}
        value={value} onChange={(e) => onChange(e.target.value)} disabled={disabled}
        data-testid={`soap-input-${letter}`}
      />
    </div>
  );
}

function ProgressEntryCard({ note, onSigned, highlight }) {
  const [busy, setBusy] = useState(false);
  const sign = async () => {
    setBusy(true);
    try {
      await api.post(`/clinical-notes/${note.id}/sign`);
      onSigned && onSigned();
    } finally { setBusy(false); }
  };

  const sections = [
    ["S", note.structured_data?.reason_for_admission],
    ["O", note.structured_data?.assessments],
    ["A", note.structured_data?.diagnosis],
    ["P", note.structured_data?.care_plan],
  ].filter(([, v]) => v);

  // Detect linked medications anywhere in the raw text / sections
  const fullText = [note.raw_text, ...sections.map(([, v]) => v)].join(" ");
  const linkedMeds = [...new Set(((fullText || "").match(MED_REGEX) || []).map((x) => x.trim()))];

  return (
    <motion.div
      initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }}
      className="card-flat p-4"
      style={highlight ? { background: "rgba(255,255,255,0.8)" } : undefined}
      data-testid={`progress-entry-${note.id}`}
    >
      <div className="flex items-center justify-between gap-3 mb-2">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="chip text-[10px] uppercase">{note.source || "note"}</span>
          {note.is_signed ? (
            <span className="chip chip-safe text-[10px]">
              <CheckCircle size={10} weight="fill" /> e-signed
            </span>
          ) : (
            <span className="chip text-[10px]"
              style={{ background: "rgba(217,119,6,0.15)", color: "#a16207", border: "1px solid rgba(217,119,6,0.35)" }}>
              <Clock size={10} weight="fill" /> In Progress
            </span>
          )}
          {linkedMeds.length > 0 && (
            <span className="chip text-[10px]"
              style={{ background: "rgba(124,58,237,0.1)", color: "#7c3aed", border: "1px solid rgba(124,58,237,0.3)" }}
              title={linkedMeds.join(", ")}>
              <Pill size={10} weight="fill" /> {linkedMeds.length} drug link
            </span>
          )}
          {note.flagged_abbreviations?.length > 0 && (
            <span className="chip text-[10px]"
              style={{ background: "rgba(220,38,38,0.1)", color: "#dc2626", border: "1px solid rgba(220,38,38,0.3)" }}>
              <Warning size={10} weight="fill" /> {note.flagged_abbreviations.length} flagged abbr
            </span>
          )}
        </div>
        {!note.is_signed && (
          <button onClick={sign} disabled={busy} className="btn-primary text-xs disabled:opacity-50"
            data-testid={`progress-sign-${note.id}`}>
            <Stamp size={11} weight="fill" /> {busy ? "Signing…" : "E-sign"}
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
        {sections.map(([letter, val]) => {
          const meta = SOAP_COLORS[letter];
          return (
            <div key={letter} className="rounded-md p-2 text-sm"
              style={{ borderLeft: `3px solid ${meta.color}`, background: meta.bg }}>
              <div className="text-[10px] font-medium uppercase mb-0.5" style={{ color: meta.color }}>
                {letter} · {meta.name}
              </div>
              <div style={{ color: "var(--ink-2)" }}>
                {highlightMeds(val)}
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-3 pt-2 border-t text-[11px] flex items-center justify-between flex-wrap gap-2"
        style={{ borderColor: "var(--border)", color: "var(--ink-3)" }}>
        <div>
          <User size={10} className="inline mr-1" />
          Entered by <strong style={{ color: "var(--ink-2)" }}>{note.author_name}</strong>
          {" on "}<span className="font-mono">{formatStamp(note.created_at)}</span>
        </div>
        {note.is_signed && (
          <div>
            <Stamp size={10} weight="fill" color="#059669" className="inline mr-1" />
            Approved by <strong style={{ color: "var(--ink-2)" }}>{note.signed_by_name || note.author_name}</strong>
            {" on "}<span className="font-mono">{formatStamp(note.signed_at || note.created_at)}</span>
          </div>
        )}
      </div>
    </motion.div>
  );
}

function highlightMeds(text) {
  if (!text) return null;
  const out = [];
  let last = 0;
  text.replace(MED_REGEX, (match, _p1, offset) => {
    if (offset > last) out.push(text.slice(last, offset));
    out.push(
      <span key={offset}
        className="inline-flex items-center gap-0.5 px-1 py-0 rounded text-[12px]"
        style={{
          background: "rgba(124,58,237,0.12)", color: "#7c3aed",
          textDecoration: "underline", textUnderlineOffset: 2,
        }}
        title="Auto-linked to Drug Chart"
        data-testid="med-link">
        <LinkSimple size={9} weight="bold" />{match}
      </span>
    );
    last = offset + match.length;
    return match;
  });
  if (last < text.length) out.push(text.slice(last));
  return out;
}
