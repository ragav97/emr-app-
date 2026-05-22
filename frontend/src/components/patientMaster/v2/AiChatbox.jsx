import React, { useState, useRef, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Sparkle, X, PaperPlaneTilt, Microphone, Brain, ArrowRight,
} from "@phosphor-icons/react";
import { api } from "../../../lib/api";

let _midCounter = 0;
function mid() {
  // Stable message key for chat history (monotonic counter + random suffix)
  _midCounter += 1;
  return `m${_midCounter}_${Math.random().toString(36).slice(2, 7)}`;
}

/**
 * AiChatbox — floating Apple-Intelligence-style command bar.
 * Posts free-text to /api/ai-chatbox/intent. The parent handles routing based
 * on the returned `intent` + `route_to_tab` + `prefill`.
 */
export default function AiChatbox({ patientId, patientName, onAction }) {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [history, setHistory] = useState([]);
  const [busy, setBusy] = useState(false);
  const [rec, setRec] = useState(false);
  const recRef = useRef(null);
  const scrollRef = useRef(null);  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [history]);

  const toggleVoice = () => {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { alert("Speech recognition not supported."); return; }
    if (rec) { recRef.current?.stop(); return; }
    const r = new SR();
    r.lang = "en-IN"; r.continuous = true; r.interimResults = true;
    r.onresult = (e) => setInput(Array.from(e.results).map((x) => x[0].transcript).join(" "));
    r.onend = () => setRec(false);
    recRef.current = r; setRec(true); r.start();
  };

  const send = async () => {
    if (!input.trim() || busy) return;
    const msg = input.trim();
    setInput("");
    const userMsgId = mid();
    setHistory((h) => [...h, { _k: userMsgId, role: "user", text: msg }]);
    setBusy(true);
    try {
      const { data } = await api.post("/ai-chatbox/intent", { patient_id: patientId, message: msg });
      setHistory((h) => [...h, { _k: mid(), role: "ai", ...data }]);
      if (onAction) onAction(data);
    } catch (e) {
      console.warn("[AiChatbox] intent failed:", e);
      setHistory((h) => [...h, {
        _k: mid(), role: "ai", intent: "error",
        reply: e?.response?.data?.detail || "Request failed.", confidence: "low",
      }]);
    } finally { setBusy(false); }
  };

  return (
    <>
      {/* Floating trigger */}
      <AnimatePresence>
        {!open && (
          <motion.button
            key="trigger"
            initial={{ scale: 0.8, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ scale: 0.8, opacity: 0 }}
            onClick={() => setOpen(true)}
            className="fixed bottom-6 right-6 z-40 rounded-full shadow-lg px-4 py-3 flex items-center gap-2"
            style={{
              background: "linear-gradient(135deg, #0B3B40 0%, #0d7e7e 60%, #7c3aed 100%)",
              color: "white",
            }}
            data-testid="ai-chatbox-open"
          >
            <motion.span
              animate={{ rotate: [0, 15, -15, 0] }}
              transition={{ duration: 2.4, repeat: Infinity, repeatDelay: 3 }}
            >
              <Sparkle size={18} weight="fill" />
            </motion.span>
            <span className="text-sm font-medium">Ask AI</span>
          </motion.button>
        )}
      </AnimatePresence>

      {/* Chat panel */}
      <AnimatePresence>
        {open && (
          <motion.div
            key="panel"
            initial={{ y: 24, opacity: 0, scale: 0.95 }}
            animate={{ y: 0, opacity: 1, scale: 1 }}
            exit={{ y: 24, opacity: 0, scale: 0.95 }}
            className="fixed bottom-6 right-6 z-40 w-[380px] max-w-[92vw] max-h-[76vh] flex flex-col rounded-xl shadow-2xl overflow-hidden"
            style={{
              background: "rgba(255,255,255,0.85)",
              backdropFilter: "blur(18px)",
              WebkitBackdropFilter: "blur(18px)",
              border: "1px solid rgba(255,255,255,0.6)",
            }}
            data-testid="ai-chatbox-panel"
          >
            <div
              className="px-4 py-3 flex items-center justify-between"
              style={{
                background: "linear-gradient(90deg, #0B3B40 0%, #7c3aed 100%)",
                color: "white",
              }}
            >
              <div className="flex items-center gap-2">
                <Sparkle size={14} weight="fill" />
                <div className="text-sm font-medium">Ask AI about {patientName || "this patient"}</div>
              </div>
              <button onClick={() => setOpen(false)} data-testid="ai-chatbox-close"
                className="p-1 rounded hover:bg-white/15">
                <X size={14} />
              </button>
            </div>

            <div ref={scrollRef} className="flex-1 overflow-y-auto p-3 space-y-2" style={{ minHeight: 140 }}>
              {history.length === 0 && <ExamplesHint onPick={setInput} />}
              {history.map((m) => m.role === "user"
                ? <UserBubble key={m._k} text={m.text} />
                : <AiBubble key={m._k} data={m} onAction={onAction} />
              )}
              {busy && <AiThinking />}
            </div>

            <div className="p-2 border-t" style={{ borderColor: "rgba(0,0,0,0.08)" }}>
              <div className="flex items-center gap-1">
                <button
                  onClick={toggleVoice}
                  className="p-2 rounded-lg"
                  style={rec ? { background: "#dc2626", color: "white" } : { background: "rgba(0,0,0,0.05)" }}
                  data-testid="ai-chatbox-voice" title="Voice dictation"
                >
                  <Microphone size={14} weight={rec ? "fill" : "regular"} />
                </button>
                <input
                  className="flex-1 text-sm px-3 py-2 rounded-lg outline-none"
                  style={{ background: "rgba(0,0,0,0.04)", border: "1px solid rgba(0,0,0,0.08)" }}
                  placeholder="e.g. Add progress note: BP 180/100, GCS 10…"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
                  data-testid="ai-chatbox-input"
                />
                <button
                  onClick={send} disabled={busy || !input.trim()}
                  className="p-2 rounded-lg disabled:opacity-50"
                  style={{ background: "#0B3B40", color: "white" }}
                  data-testid="ai-chatbox-send"
                >
                  <PaperPlaneTilt size={14} weight="fill" />
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}

function UserBubble({ text }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[80%] px-3 py-2 rounded-xl text-sm"
        style={{ background: "#0B3B40", color: "white", borderBottomRightRadius: 4 }}>
        {text}
      </div>
    </div>
  );
}

function AiBubble({ data, onAction }) {
  const badgeColor = data.confidence === "high" ? "#059669"
                    : data.confidence === "moderate" ? "#D97706" : "#6b7280";
  return (
    <div className="flex justify-start">
      <div className="max-w-[90%] px-3 py-2.5 rounded-xl text-sm space-y-1.5"
        style={{
          background: "rgba(124,58,237,0.08)",
          color: "var(--ink)",
          border: "1px solid rgba(124,58,237,0.25)",
          borderBottomLeftRadius: 4,
        }}
        data-testid={`ai-chatbox-bubble-${data.intent}`}
      >
        <div className="flex items-center gap-1.5">
          <Brain size={11} weight="fill" color="#7c3aed" />
          <span className="text-[10px] uppercase tracking-wider font-medium">{data.intent}</span>
          <span className="text-[9px] px-1.5 py-0.5 rounded"
            style={{ background: `${badgeColor}20`, color: badgeColor }}>
            {data.confidence}
          </span>
          {data.offline && (
            <span className="text-[9px] px-1.5 py-0.5 rounded"
              style={{ background: "rgba(217,119,6,0.15)", color: "#D97706" }}>offline</span>
          )}
        </div>
        <div>{data.reply || "Action prepared."}</div>
        {data.route_to_tab && onAction && (
          <button
            onClick={() => onAction(data)}
            className="text-[11px] font-medium flex items-center gap-1 mt-1 underline"
            style={{ color: "#7c3aed" }}
            data-testid={`ai-chatbox-apply-${data.intent}`}
          >
            Go to {data.route_to_tab} <ArrowRight size={10} weight="bold" />
          </button>
        )}
      </div>
    </div>
  );
}

function AiThinking() {
  return (
    <div className="flex justify-start">
      <div className="px-3 py-2 rounded-xl flex gap-1 items-center"
        style={{ background: "rgba(124,58,237,0.08)", border: "1px solid rgba(124,58,237,0.25)" }}>
        {[0, 150, 300].map((d) => (
          <span key={d} className="w-1.5 h-1.5 rounded-full animate-bounce"
            style={{ background: "#7c3aed", animationDelay: `${d}ms` }} />
        ))}
      </div>
    </div>
  );
}

function ExamplesHint({ onPick }) {
  const examples = [
    "Add progress note: BP 180/100, GCS 10, mannitol given",
    "Find all BP readings in last 24h",
    "Prescribe Levetiracetam 1g BID IV for 5 days",
    "Upload insurance card",
    "Track drain output in mL",
  ];
  return (
    <div className="text-[11px] space-y-1" style={{ color: "var(--ink-3)" }}>
      <div className="font-medium">Try:</div>
      {examples.map((t) => (
        <button key={t}
          onClick={() => onPick(t)}
          className="block text-left w-full px-2 py-1.5 rounded hover:bg-black/5 text-xs"
          style={{ color: "var(--ink-2)" }}
          data-testid="ai-chatbox-example"
        >
          “{t}”
        </button>
      ))}
    </div>
  );
}
