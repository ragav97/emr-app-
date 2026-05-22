import React, { useState, useRef, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { api } from "../lib/api";
import {
  ChatCircle, PaperPlaneTilt, X, Sparkle, User, Robot,
} from "@phosphor-icons/react";

/**
 * Floating per-patient chatbot bubble.
 * Always visible when on a patient detail page. Context-aware: knows the patient.
 */
export default function PatientBot({ patient }) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const listRef = useRef(null);

  useEffect(() => {
    if (!patient?.id) return;
    api.get(`/chat/patient-bot/${patient.id}`).then(({ data }) => {
      setMessages(data.messages || []);
    });
  }, [patient?.id]);

  useEffect(() => {
    if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight;
  }, [messages, open]);

  const send = async () => {
    if (!draft.trim() || busy) return;
    const userMsg = { role: "user", content: draft, at: new Date().toISOString() };
    setMessages((m) => [...m, userMsg]);
    setDraft("");
    setBusy(true);
    try {
      const { data } = await api.post("/chat/patient-bot", {
        patient_id: patient.id, message: userMsg.content,
      });
      setMessages((m) => [...m, { role: "assistant", content: data.reply, at: new Date().toISOString() }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", content: "⚠️ Assistant error. Retry shortly.", at: new Date().toISOString() }]);
    } finally { setBusy(false); }
  };

  if (!patient) return null;

  return (
    <>
      {/* Floating launcher */}
      <AnimatePresence>
        {!open && (
          <motion.button
            initial={{ scale: 0, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0 }}
            onClick={() => setOpen(true)} data-testid="bot-launcher"
            className="fixed bottom-6 right-6 z-40 w-14 h-14 rounded-full shadow-lg flex items-center justify-center"
            style={{ background: "var(--primary)", color: "var(--inverse)", boxShadow: "0 10px 24px rgba(11,59,64,0.35)" }}
            whileHover={{ y: -2 }}
            whileTap={{ scale: 0.95 }}
            title="Ask about this patient"
          >
            <ChatCircle size={26} weight="fill" />
            <span className="absolute -top-1 -right-1 w-3.5 h-3.5 rounded-full flex items-center justify-center"
              style={{ background: "var(--alert)", color: "white", fontSize: 9 }}>
              <Sparkle size={9} weight="fill" />
            </span>
          </motion.button>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ opacity: 0, y: 20, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 20, scale: 0.95 }}
            transition={{ duration: 0.2, ease: "easeOut" }}
            className="fixed bottom-6 right-6 z-40 w-[360px] max-w-[calc(100vw-24px)] h-[520px] max-h-[calc(100vh-80px)] card-flat flex flex-col overflow-hidden"
            style={{ background: "var(--surface)", boxShadow: "0 20px 50px rgba(0,0,0,0.22)" }}
            data-testid="bot-panel"
          >
            {/* Header */}
            <div className="px-4 py-3 flex items-center justify-between border-b" style={{ borderColor: "var(--border)" }}>
              <div className="flex items-center gap-2">
                <div className="w-8 h-8 rounded-md flex items-center justify-center" style={{ background: "var(--primary)", color: "var(--inverse)" }}>
                  <Robot size={16} weight="duotone" />
                </div>
                <div>
                  <div className="text-sm font-medium">Clinical Assistant</div>
                  <div className="text-[10px]" style={{ color: "var(--ink-3)" }}>
                    Context: <span className="font-mono">{patient.uhid}</span> · {patient.name?.split(" ")[0]}
                  </div>
                </div>
              </div>
              <button onClick={() => setOpen(false)} className="p-1.5 rounded hover:bg-[var(--surface-2)]" data-testid="bot-close">
                <X size={16} />
              </button>
            </div>

            {/* Messages */}
            <div ref={listRef} className="flex-1 overflow-y-auto p-3 space-y-3" style={{ background: "var(--bg)" }}>
              {messages.length === 0 && (
                <div className="text-center py-8" style={{ color: "var(--ink-3)" }}>
                  <Sparkle size={24} weight="duotone" />
                  <div className="text-xs mt-2 max-w-[240px] mx-auto">
                    Ask about <strong>{patient.name}</strong>. Try: <em>"Is the GCS trend concerning?"</em> or <em>"Summarize last 4 hours."</em>
                  </div>
                </div>
              )}
              {messages.map((m, i) => (
                <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                  <div className="max-w-[82%] flex gap-2 items-start">
                    {m.role === "assistant" && <Robot size={16} weight="duotone" className="mt-1 shrink-0" color="var(--primary)" />}
                    <div className="px-3 py-2 rounded-2xl text-sm whitespace-pre-wrap"
                      style={{
                        background: m.role === "user" ? "var(--primary)" : "var(--surface)",
                        color: m.role === "user" ? "var(--inverse)" : "var(--ink)",
                        borderBottomRightRadius: m.role === "user" ? 4 : 16,
                        borderBottomLeftRadius: m.role === "user" ? 16 : 4,
                        border: m.role === "assistant" ? "1px solid var(--border)" : "none",
                      }}>{m.content}</div>
                    {m.role === "user" && <User size={16} className="mt-1 shrink-0" color="var(--ink-3)" />}
                  </div>
                </div>
              ))}
              {busy && (
                <div className="flex items-center gap-2 text-xs" style={{ color: "var(--ink-3)" }}>
                  <Robot size={14} weight="duotone" color="var(--primary)" />
                  <span className="flex gap-1">
                    <span className="w-1.5 h-1.5 rounded-full animate-bounce" style={{ background: "var(--ink-3)", animationDelay: "0ms" }} />
                    <span className="w-1.5 h-1.5 rounded-full animate-bounce" style={{ background: "var(--ink-3)", animationDelay: "150ms" }} />
                    <span className="w-1.5 h-1.5 rounded-full animate-bounce" style={{ background: "var(--ink-3)", animationDelay: "300ms" }} />
                  </span>
                </div>
              )}
            </div>

            {/* Input */}
            <div className="p-2 border-t flex items-center gap-1.5" style={{ borderColor: "var(--border)" }}>
              <input
                className="input-field flex-1 text-sm"
                placeholder="Ask about this patient..."
                value={draft} onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter") send(); }}
                data-testid="bot-input"
              />
              <button onClick={send} disabled={!draft.trim() || busy}
                className="btn-primary disabled:opacity-40 !px-3 !py-2" data-testid="bot-send">
                <PaperPlaneTilt size={14} weight="fill" />
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
