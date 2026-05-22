import React, { useState, useRef, useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import { motion, AnimatePresence } from "framer-motion";
import {
  Microphone, Stop, Stamp, CheckCircle, Warning, ArrowClockwise, Waveform,
} from "@phosphor-icons/react";

export default function VoiceParser() {
  const { session } = useAuth();
  const loc = useLocation();
  const nav = useNavigate();
  const searchParams = new URLSearchParams(loc.search);
  const initialCaseId = searchParams.get("case") || "";

  const [caseId, setCaseId] = useState(initialCaseId);
  const [patients, setPatients] = useState([]);
  const [recording, setRecording] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [interim, setInterim] = useState("");
  const [parsed, setParsed] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [signed, setSigned] = useState(false);

  const recognitionRef = useRef(null);

  useEffect(() => { api.get("/patients").then((r) => setPatients(r.data || [])); }, []);

  useEffect(() => {
    // Web Speech API init
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SR) {
      const rec = new SR();
      rec.continuous = true; rec.interimResults = true; rec.lang = "en-IN";
      rec.onresult = (ev) => {
        let f = "", i = "";
        for (let k = ev.resultIndex; k < ev.results.length; k++) {
          const txt = ev.results[k][0].transcript;
          if (ev.results[k].isFinal) f += txt + " "; else i += txt;
        }
        if (f) setTranscript((prev) => prev + f);
        setInterim(i);
      };
      rec.onend = () => setRecording(false);
      recognitionRef.current = rec;
    }
  }, []);

  const start = () => {
    if (!recognitionRef.current) { setErr("Speech recognition not supported in this browser. Use Chrome / Edge."); return; }
    setTranscript(""); setInterim(""); setParsed(null); setErr(""); setSigned(false);
    try { recognitionRef.current.start(); setRecording(true); } catch (e) { setErr(String(e)); }
  };
  const stop = () => {
    try { recognitionRef.current?.stop(); }
    catch (e) { console.warn("[VoiceParser] stop() failed:", e); }
    setRecording(false);
  };

  const parse = async () => {
    if (!caseId) { setErr("Select a patient first."); return; }
    if (!transcript.trim()) { setErr("No voice transcript captured yet."); return; }
    setBusy(true); setErr("");
    try {
      const coords = await new Promise((res) => {
        if (!navigator.geolocation) return res({});
        navigator.geolocation.getCurrentPosition(
          (p) => res({ lat: p.coords.latitude, lng: p.coords.longitude }),
          () => res({}), { timeout: 3000, maximumAge: 300000 }
        );
      });
      const { data } = await api.post("/ingest/voice-note", { case_id: caseId, raw_text: transcript, ...coords });
      setParsed(data);
    } catch (e) {
      setErr(e?.response?.data?.detail || "Parse failed");
    } finally { setBusy(false); }
  };

  const sign = async () => {
    if (!parsed) return;
    await api.post(`/clinical-notes/${parsed.id}/sign`);
    setSigned(true);
    setTimeout(() => nav(`/patients/${caseId}`), 900);
  };

  return (
    <div className="space-y-6">
      <div>
        <div className="label-micro mb-1">Module 1 — Unique ID & Stamping</div>
        <h1 className="text-4xl" style={{ fontFamily: "Instrument Serif" }}>Voice note</h1>
        <p className="text-sm mt-1" style={{ color: "var(--ink-2)" }}>
          Dictate in clinical shorthand. Gemini structures it into the 5 structured fields. Abbreviations are flagged for confirmation.
        </p>
      </div>

      {!session?.can_write_remote && !session?.in_geofence && (
        <div className="card-flat p-4 flex items-start gap-3" style={{ background: "rgba(217,119,6,0.08)", borderColor: "rgba(217,119,6,0.3)" }}>
          <Warning size={18} color="var(--alert)" weight="fill" className="shrink-0 mt-0.5" />
          <div className="text-sm">
            <strong>Remote write disabled.</strong> You are outside the hospital geofence and have no active delegation.
            Consultants and delegated senior residents can still submit notes.
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-[360px,1fr] gap-6">
        {/* Left column — patient + recorder */}
        <div className="space-y-4">
          <div className="card-flat p-5">
            <label className="label-micro">Patient</label>
            <select className="input-field mt-1" value={caseId} onChange={(e) => setCaseId(e.target.value)} data-testid="voice-patient">
              <option value="">Select patient...</option>
              {patients.map((p) => <option key={p.id} value={p.id}>{p.name} — {p.uhid} ({p.ward_id})</option>)}
            </select>
          </div>

          <div className="card-flat p-6 flex flex-col items-center text-center">
            <div className={`w-32 h-32 rounded-full flex items-center justify-center mb-5 ${recording ? "pulse-record" : ""}`}
              style={{ background: recording ? "var(--critical)" : "var(--primary)", color: "white", transition: "background 0.2s" }}>
              {recording
                ? <button onClick={stop} data-testid="stop-record" aria-label="Stop"><Stop size={44} weight="fill" /></button>
                : <button onClick={start} data-testid="start-record" aria-label="Start recording"><Microphone size={44} weight="fill" /></button>}
            </div>
            <div className="text-sm" style={{ color: "var(--ink-2)" }}>
              {recording ? "Listening — speak naturally." : "Tap to dictate. EN-IN recognized."}
            </div>
            {recording && (
              <div className="mt-3 flex items-center gap-1.5 text-xs" style={{ color: "var(--critical)" }}>
                <Waveform size={14} weight="bold" /> Live
              </div>
            )}
          </div>
        </div>

        {/* Right column — transcript + structured output */}
        <div className="space-y-4">
          <div className="card-flat p-5">
            <div className="flex items-center justify-between mb-2">
              <div className="label-micro">Transcript</div>
              <button onClick={() => { setTranscript(""); setInterim(""); }} className="text-xs flex items-center gap-1" style={{ color: "var(--ink-3)" }} data-testid="clear-transcript">
                <ArrowClockwise size={12} /> Clear
              </button>
            </div>
            <textarea rows={5} className="input-field font-mono text-[13px]" value={transcript + (interim ? ` ${interim}` : "")}
              onChange={(e) => setTranscript(e.target.value)} placeholder="Your dictated text appears here — you can also type directly..."
              data-testid="voice-transcript" />
            <div className="flex justify-end gap-2 mt-3">
              <button onClick={parse} disabled={busy || !transcript.trim()} className="btn-primary" data-testid="parse-btn">
                {busy ? "Parsing with Gemini..." : "Structure with AI"}
              </button>
            </div>
            {err && <div className="text-xs mt-2" style={{ color: "var(--critical)" }}>{err}</div>}
          </div>

          <AnimatePresence>
            {parsed && (
              <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="space-y-3">
                <div className="label-micro">5 Structured Fields</div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {[
                    ["reason_for_admission", "Reason for Admission"],
                    ["diagnosis", "Diagnosis"],
                    ["care_plan", "Care Plan"],
                    ["assessments", "Assessments"],
                    ["consultations", "Consultations"],
                  ].map(([k, l]) => (
                    <div key={k} className="card-flat p-4">
                      <div className="label-micro mb-1">{l}</div>
                      <div className="text-sm" style={{ color: parsed.structured_data[k] ? "var(--ink)" : "var(--ink-3)" }}>
                        {parsed.structured_data[k] || <em>—</em>}
                      </div>
                    </div>
                  ))}
                </div>

                {(parsed.flagged_abbreviations?.length > 0 || parsed.dangerous_abbreviations?.length > 0) && (
                  <div className="card-flat p-4" style={{ background: "rgba(217,119,6,0.08)", borderColor: "rgba(217,119,6,0.3)" }}>
                    <div className="flex items-center gap-2 mb-2">
                      <Warning size={16} weight="fill" color="var(--alert)" />
                      <div className="label-micro">Flagged Abbreviations — 1-tap confirm</div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {parsed.flagged_abbreviations?.map((a) => (
                        <span key={a} className="abbr-flag text-xs" data-testid={`flag-${a}`}>{a}</span>
                      ))}
                    </div>
                    {parsed.dangerous_abbreviations?.length > 0 && (
                      <div className="mt-3 text-xs" style={{ color: "var(--critical)" }}>
                        <strong>Dangerous:</strong>
                        <ul className="mt-1 space-y-1">
                          {parsed.dangerous_abbreviations.map((d) => (
                            <li key={d.abbr}><span className="font-mono">{d.abbr}</span> — {d.message}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                )}

                <div className="flex justify-end pt-2">
                  {!signed ? (
                    <motion.button whileTap={{ scale: 0.96 }} onClick={sign} className="btn-primary" data-testid="esign-btn">
                      <Stamp size={16} weight="fill" /> E-Sign & Commit
                    </motion.button>
                  ) : (
                    <motion.div initial={{ scale: 1.3, rotate: -8, opacity: 0 }} animate={{ scale: 1, rotate: -4, opacity: 1 }}
                      className="ink-stamp flex items-center gap-2 px-4 py-2 rounded-md"
                      style={{ background: "rgba(5,150,105,0.15)", color: "var(--safe)", border: "2px solid var(--safe)" }}
                      data-testid="esigned-indicator">
                      <CheckCircle size={18} weight="fill" /> E-Signed · committed to audit trail
                    </motion.div>
                  )}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
}
