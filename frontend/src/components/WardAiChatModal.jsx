import React, { useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { api } from "../lib/api";
import {
  X, Microphone, PaperPlaneTilt, Brain, CheckCircle, Warning, Link as LinkIcon,
} from "@phosphor-icons/react";
import { Link } from "react-router-dom";

/**
 * Ward AI Chat modal — posts to /api/ward/ai-chat so the backend can:
 *  • mirror the message into the ward thread
 *  • regex-match "Bed N" → look up an active patient in this ward
 *  • Gemini-parse the free text into the 5 NABH fields
 *  • append a clinical note to that patient, audit-logged with the caller's id
 */
export default function WardAiChatModal({ wardId, wardName, open, onClose }) {
  const [text, setText] = useState("");
  const [rec, setRec] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [err, setErr] = useState("");
  const recRef = useRef(null);

  const close = () => {
    setText(""); setResult(null); setErr(""); setRec(false);
    try { recRef.current?.stop(); } catch (_) { /* noop */ }
    onClose && onClose();
  };

  const toggleVoice = () => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { alert("Speech recognition not supported."); return; }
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

  const send = async () => {
    if (!text.trim()) return;
    setBusy(true); setErr(""); setResult(null);
    try {
      const { data } = await api.post("/ward/ai-chat", {
        ward_id: wardId,
        message: text.trim(),
      });
      setResult(data);
    } catch (e) {
      setErr(e?.response?.data?.detail || e?.message || "Request failed");
    } finally { setBusy(false); }
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
          onClick={() => !busy && close()}
          data-testid={`ward-ai-modal-${wardId}`}
        >
          <motion.div
            className="card-flat w-full max-w-xl max-h-[90vh] overflow-hidden flex flex-col"
            initial={{ y: 12, scale: 0.96 }} animate={{ y: 0, scale: 1 }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="px-5 py-4 border-b flex items-center justify-between"
              style={{ borderColor: "var(--border)" }}>
              <div>
                <div className="label-micro flex items-center gap-1 mb-0.5">
                  <Brain size={11} weight="fill" color="var(--primary)" />
                  Ward AI Chat
                </div>
                <div className="text-lg" style={{ fontFamily: "Instrument Serif" }}>
                  {wardName || wardId?.toUpperCase()}
                </div>
                <div className="text-[11px]" style={{ color: "var(--ink-3)" }}>
                  Mention a bed (e.g. <span className="font-mono">Bed 4</span>) to auto-link the note to that patient.
                </div>
              </div>
              <button onClick={close} className="btn-ghost p-1.5" data-testid="ward-ai-close">
                <X size={16} />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-5 space-y-3">
              <div className="flex gap-2">
                <button
                  onClick={toggleVoice}
                  className="btn-secondary shrink-0"
                  data-testid="ward-ai-voice"
                  style={rec ? { background: "var(--critical)", color: "white", borderColor: "var(--critical)" } : {}}
                >
                  <Microphone size={14} weight={rec ? "fill" : "regular"} />
                  {rec ? "Stop" : "Voice"}
                </button>
                <textarea
                  rows={4} className="input-field flex-1"
                  placeholder='e.g. "Bed 4 GCS dropped to 8, pupils sluggish. Need urgent review."'
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  data-testid="ward-ai-text"
                />
              </div>

              {err && (
                <div className="card-flat p-3 text-sm flex items-start gap-2"
                  style={{ background: "rgba(220,38,38,0.06)", borderColor: "rgba(220,38,38,0.35)" }}
                  data-testid="ward-ai-error">
                  <Warning size={14} weight="fill" color="var(--critical)" />
                  <span style={{ color: "var(--critical)" }}>{err}</span>
                </div>
              )}

              {result && <ResultCard result={result} />}
            </div>

            <div className="px-5 py-3 border-t flex items-center justify-between flex-wrap gap-2"
              style={{ borderColor: "var(--border)" }}>
              <div className="text-[11px]" style={{ color: "var(--ink-3)" }}>
                Posted to <span className="font-mono">/api/ward/ai-chat</span> · audit-logged
              </div>
              <div className="flex gap-2">
                {result ? (
                  <button onClick={close} className="btn-secondary text-sm" data-testid="ward-ai-done">
                    Done
                  </button>
                ) : (
                  <button
                    onClick={send} disabled={busy || !text.trim()}
                    className="btn-primary text-sm disabled:opacity-50"
                    data-testid="ward-ai-send"
                  >
                    <PaperPlaneTilt size={13} weight="fill" />
                    {busy ? "Parsing…" : "Send to AI parser"}
                  </button>
                )}
              </div>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

function ResultCard({ result }) {
  const fields = Object.entries(result.structured_data || {}).filter(([, v]) => v);
  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}
      className="card-flat p-4 space-y-3" data-testid="ward-ai-result"
    >
      <div className="flex items-center gap-2">
        {result.patient_matched ? (
          <span className="chip chip-safe text-[11px]">
            <CheckCircle size={11} weight="fill" /> Patient matched (Bed {result.bed})
          </span>
        ) : result.bed ? (
          <span className="chip chip-alert text-[11px]">
            <Warning size={11} weight="fill" /> Bed {result.bed} — no active patient
          </span>
        ) : (
          <span className="chip text-[11px]">Chat-only (no bed mentioned)</span>
        )}
        {result.note_id && (
          <span className="chip text-[11px]">
            Note <span className="font-mono">{result.note_id.slice(0, 8)}</span>
          </span>
        )}
      </div>

      {fields.length > 0 ? (
        <div className="grid grid-cols-1 gap-2 text-sm">
          {fields.map(([k, v]) => (
            <div key={k}>
              <div className="label-micro mb-0.5">{k.replace(/_/g, " ")}</div>
              <div style={{ color: "var(--ink-2)" }}>{v}</div>
            </div>
          ))}
        </div>
      ) : (
        <div className="text-xs italic" style={{ color: "var(--ink-3)" }}>
          Gemini could not extract structured fields; the raw message is stored in the ward chat.
        </div>
      )}

      {result.patient_id && (
        <Link
          to={`/patients/${result.patient_id}/master`}
          className="btn-secondary text-xs inline-flex"
          data-testid="ward-ai-open-patient"
        >
          <LinkIcon size={12} /> Open patient profile
        </Link>
      )}

      {result.errors?.length > 0 && (
        <div className="text-[11px]" style={{ color: "var(--alert)" }}>
          Non-fatal: {result.errors.join(" · ")}
        </div>
      )}
    </motion.div>
  );
}
