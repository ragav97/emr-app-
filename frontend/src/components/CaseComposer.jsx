import React, { useState, useRef, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { api } from "../lib/api";
import {
  Microphone, Stop, Camera, PaperPlaneTilt, X, Image as ImageIcon, Sparkle,
  CheckCircle, Warning, Pulse, Pill, NoteBlank, Siren,
} from "@phosphor-icons/react";

/**
 * Bottom composer bar for case sheets — accepts text + voice + photo input.
 * On submit, POSTs to /api/case/{patient_id}/live-update and displays applied actions.
 */
export default function CaseComposer({ patientId, onApplied }) {
  const [text, setText] = useState("");
  const [recording, setRecording] = useState(false);
  const [interim, setInterim] = useState("");
  const [photo, setPhoto] = useState(null); // {data, preview, mime}
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState(null);
  const [err, setErr] = useState("");
  const recRef = useRef(null);
  const fileRef = useRef(null);

  useEffect(() => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SR) {
      const rec = new SR();
      rec.continuous = true; rec.interimResults = true; rec.lang = "en-IN";
      rec.onresult = (ev) => {
        let f = "", i = "";
        for (let k = ev.resultIndex; k < ev.results.length; k++) {
          const t = ev.results[k][0].transcript;
          if (ev.results[k].isFinal) f += t + " "; else i += t;
        }
        if (f) setText((prev) => (prev ? prev + " " : "") + f.trim());
        setInterim(i);
      };
      rec.onend = () => { setRecording(false); setInterim(""); };
      recRef.current = rec;
    }
  }, []);

  const toggleRec = () => {
    if (!recRef.current) { setErr("Voice input requires Chrome / Edge."); return; }
    if (recording) { try { recRef.current.stop(); } catch (e) { /* ignore */ } }
    else { try { recRef.current.start(); setRecording(true); setErr(""); } catch (e) { setErr(String(e)); } }
  };

  const onPhoto = async (e) => {
    const f = e.target.files?.[0]; if (!f) return;
    if (f.size > 5 * 1024 * 1024) { setErr("Photo must be under 5 MB"); return; }
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = reader.result;
      const b64 = dataUrl.split(",")[1];
      setPhoto({ data: b64, preview: dataUrl, mime: f.type });
    };
    reader.readAsDataURL(f);
  };

  const submit = async () => {
    if (!text.trim() && !photo) { setErr("Add text, dictate, or attach a photo."); return; }
    setBusy(true); setErr(""); setResults(null);
    try {
      const body = {
        text: text.trim() || "[photo attached — no text]",
        image_base64: photo?.data || null,
        image_mime: photo?.mime || null,
      };
      const { data } = await api.post(`/case/${patientId}/live-update`, body);
      setResults(data);
      setText(""); setPhoto(null);
      onApplied && onApplied(data);
    } catch (e) {
      setErr(e?.response?.data?.detail || "Failed to apply update");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="sticky bottom-0 left-0 right-0 z-20" style={{ background: "linear-gradient(to top, var(--bg) 60%, transparent)" }}>
      {/* Results banner */}
      <AnimatePresence>
        {results && (
          <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            className="card-flat p-3 mb-2 mx-4 md:mx-0"
            style={{ borderColor: "rgba(5,150,105,0.4)", background: "rgba(5,150,105,0.06)" }}>
            <div className="flex items-start gap-2">
              <Sparkle size={16} weight="fill" color="var(--safe)" className="shrink-0 mt-0.5" />
              <div className="flex-1 min-w-0">
                <div className="text-xs font-medium" style={{ color: "var(--safe)" }}>
                  {results.parsed_summary}
                </div>
                <div className="flex flex-wrap gap-1.5 mt-2">
                  {results.applied?.map((a, i) => <ActionChip key={i} action={a} />)}
                </div>
              </div>
              <button onClick={() => setResults(null)} className="p-1 rounded hover:bg-[var(--surface-2)]">
                <X size={14} />
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Photo preview */}
      {photo && (
        <div className="card-flat p-2 mb-2 mx-4 md:mx-0 flex items-center gap-3">
          <img src={photo.preview} alt="attachment" className="w-14 h-14 object-cover rounded-md" />
          <div className="flex-1 text-xs" style={{ color: "var(--ink-2)" }}>
            <div className="flex items-center gap-1"><ImageIcon size={12} /> Photo attached</div>
            <div className="font-mono text-[10px]" style={{ color: "var(--ink-3)" }}>{photo.mime}</div>
          </div>
          <button onClick={() => setPhoto(null)} className="p-1 rounded hover:bg-[var(--surface-2)]" data-testid="composer-remove-photo">
            <X size={14} />
          </button>
        </div>
      )}

      {err && (
        <div className="text-xs px-4 md:px-0 pb-1" style={{ color: "var(--critical)" }} data-testid="composer-error">{err}</div>
      )}

      {/* Composer */}
      <div className="card-flat p-2 flex items-end gap-2" style={{ borderColor: "var(--border-strong)" }}>
        <button onClick={toggleRec} title="Voice"
          className={`p-2.5 rounded-md shrink-0 transition ${recording ? "pulse-record" : "hover:bg-[var(--surface-2)]"}`}
          style={{
            background: recording ? "var(--critical)" : "transparent",
            color: recording ? "white" : "var(--ink-2)",
          }}
          data-testid="composer-voice">
          {recording ? <Stop size={18} weight="fill" /> : <Microphone size={18} />}
        </button>
        <button onClick={() => fileRef.current?.click()} title="Photo"
          className="p-2.5 rounded-md shrink-0 hover:bg-[var(--surface-2)]"
          style={{ color: "var(--ink-2)" }} data-testid="composer-photo">
          <Camera size={18} />
        </button>
        <input ref={fileRef} type="file" accept="image/*" capture="environment" className="hidden" onChange={onPhoto} />

        <div className="flex-1 min-w-0">
          <textarea
            rows={1} value={text + (interim ? ` ${interim}` : "")}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }}
            placeholder='Dictate, type or paste: "BP 150/90", "GCS 12", "Give mannitol 1g/kg IV"'
            className="input-field resize-none leading-relaxed"
            style={{ minHeight: 42, maxHeight: 140, padding: "10px 14px" }}
            data-testid="composer-input"
          />
        </div>

        <button onClick={submit} disabled={busy || (!text.trim() && !photo)}
          className="btn-primary disabled:opacity-40 shrink-0"
          data-testid="composer-submit"
          title="Apply with AI">
          {busy ? <Pulse size={18} weight="fill" className="animate-spin" /> : <PaperPlaneTilt size={18} weight="fill" />}
        </button>
      </div>

      <div className="text-[10px] mt-1.5 px-1 flex items-center gap-1.5" style={{ color: "var(--ink-3)" }}>
        <Sparkle size={10} weight="fill" /> AI auto-structures into vitals, interventions, plan, or alerts. Nurses &amp; interns cannot edit Diagnosis / Care Plan.
      </div>
    </div>
  );
}

function ActionChip({ action }) {
  const { applied } = action || {};
  if (applied === "vitals") {
    const f = action.fields || {};
    const label = Object.entries(f).map(([k, v]) => `${k.toUpperCase()} ${v}`).join(" · ");
    return <span className="chip chip-primary" data-testid="applied-vitals"><Pulse size={11} weight="fill" /> {label}</span>;
  }
  if (applied === "intervention")
    return <span className="chip chip-primary" data-testid="applied-intervention"><Pill size={11} weight="fill" /> {action.intervention}</span>;
  if (applied === "case_field")
    return <span className="chip chip-safe" data-testid="applied-field"><NoteBlank size={11} weight="fill" /> {action.field}</span>;
  if (applied === "alert")
    return <span className="chip chip-critical" data-testid="applied-alert"><Siren size={11} weight="fill" /> {action.severity?.toUpperCase()} · {action.message?.slice(0, 60)}</span>;
  if (applied === "note")
    return <span className="chip" data-testid="applied-note"><NoteBlank size={11} /> note</span>;
  if (action.blocked_by_role)
    return <span className="chip chip-alert" data-testid="applied-blocked"><Warning size={11} weight="fill" /> role {action.blocked_by_role} cannot edit {action.field}</span>;
  return <span className="chip"><CheckCircle size={11} /> applied</span>;
}
