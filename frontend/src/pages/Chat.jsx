import React, { useState, useEffect, useRef } from "react";
import { useLocation } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import { PaperPlaneTilt, Hash, MagnifyingGlass, ChatCircle } from "@phosphor-icons/react";

export default function ChatConsole() {
  const { user } = useAuth();
  const loc = useLocation();
  const patientHint = new URLSearchParams(loc.search).get("patient");
  const wardHint = new URLSearchParams(loc.search).get("ward");

  const [channels, setChannels] = useState([]);
  const [activeThread, setActiveThread] = useState(null);
  const [messages, setMessages] = useState([]);
  const [patients, setPatients] = useState([]);
  const [draft, setDraft] = useState("");
  const [linkedPatient, setLinkedPatient] = useState("");
  const listRef = useRef(null);
  const pollRef = useRef(null);

  useEffect(() => {
    (async () => {
      const [c, p] = await Promise.all([api.get("/chat/channels"), api.get("/patients")]);
      setChannels(c.data || []); setPatients(p.data || []);
      if (wardHint) {
        // Jump straight to the ward thread when deep-linked from Ward Dashboard.
        setActiveThread(wardHint);
      } else if (c.data?.[0]?.threads?.[0]) {
        setActiveThread(c.data[0].threads[0].id);
      }
      if (patientHint) {
        const pp = (p.data || []).find((x) => x.id === patientHint);
        if (pp) { setLinkedPatient(patientHint); setActiveThread(pp.ward_id); }
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const loadMessages = async (tid) => {
    const r = await api.get(`/chat/messages/${tid}`);
    setMessages(r.data || []);
    setTimeout(() => { listRef.current && (listRef.current.scrollTop = listRef.current.scrollHeight); }, 50);
  };

  useEffect(() => {
    if (!activeThread) return;
    loadMessages(activeThread);
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(() => loadMessages(activeThread), 4000);
    return () => clearInterval(pollRef.current);
  }, [activeThread]);

  const send = async () => {
    if (!draft.trim() || !activeThread) return;
    const payload = {
      channel_id: "neuro-dept", thread_id: activeThread, text: draft,
      patient_id: linkedPatient || null,
    };
    await api.post("/chat/messages", payload);
    setDraft("");
    loadMessages(activeThread);
  };

  const channel = channels[0];
  const activeInfo = channel?.threads.find((t) => t.id === activeThread);

  return (
    <div className="space-y-2">
      <div className="mb-4">
        <div className="label-micro mb-1">Department · Ward-routed messaging</div>
        <h1 className="text-3xl md:text-4xl" style={{ fontFamily: "Instrument Serif" }}>Ward chat</h1>
        <p className="text-sm mt-1" style={{ color: "var(--ink-2)" }}>
          Messages route automatically to the ward thread based on the linked patient.
        </p>
      </div>

      <div className="card-flat overflow-hidden grid grid-cols-1 md:grid-cols-[280px,1fr]" style={{ height: "calc(100vh - 240px)", minHeight: 480 }}>
        {/* Sidebar — threads */}
        <aside className="border-r flex flex-col" style={{ borderColor: "var(--border)", background: "var(--surface)" }}>
          <div className="p-4 border-b" style={{ borderColor: "var(--border)" }}>
            <div className="label-micro mb-1">Channel</div>
            <div className="flex items-center gap-2">
              <Hash size={16} />
              <span className="font-medium">{channel?.name}</span>
            </div>
          </div>
          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {channel?.threads.map((t) => (
              <button key={t.id} onClick={() => setActiveThread(t.id)} data-testid={`thread-${t.id}`}
                className="w-full text-left px-3 py-2.5 rounded-md flex items-center justify-between transition"
                style={{
                  background: activeThread === t.id ? "var(--primary)" : "transparent",
                  color: activeThread === t.id ? "var(--inverse)" : "var(--ink)",
                }}>
                <div>
                  <div className="text-sm font-medium">{t.name}</div>
                  <div className="text-[10px] uppercase tracking-wider opacity-70">{t.kind}</div>
                </div>
                <ChatCircle size={14} weight={activeThread === t.id ? "fill" : "regular"} />
              </button>
            ))}
          </div>
        </aside>

        {/* Chat area */}
        <section className="flex flex-col">
          <div className="h-14 px-5 border-b flex items-center justify-between" style={{ borderColor: "var(--border)" }}>
            <div>
              <div className="text-sm font-medium">#{activeInfo?.name}</div>
              <div className="text-xs" style={{ color: "var(--ink-3)" }}>{activeInfo?.kind} · {messages.length} messages</div>
            </div>
            <select className="input-field py-1.5 text-xs max-w-[220px]" value={linkedPatient} onChange={(e) => setLinkedPatient(e.target.value)} data-testid="chat-patient-link">
              <option value="">Link patient (optional)</option>
              {patients.filter((p) => p.ward_id === activeThread).map((p) => (
                <option key={p.id} value={p.id}>{p.name} — {p.bed}</option>
              ))}
            </select>
          </div>

          <div ref={listRef} className="flex-1 overflow-y-auto p-4 space-y-3" style={{ background: "var(--bg)" }}>
            {messages.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center text-center py-12" style={{ color: "var(--ink-3)" }}>
                <ChatCircle size={40} weight="duotone" />
                <div className="mt-2 text-sm">No messages yet in this ward thread.</div>
              </div>
            )}
            {messages.map((m) => {
              const mine = m.sender_id === user?.id;
              return (
                <div key={m.id} className={`flex ${mine ? "justify-end" : "justify-start"}`} data-testid={`msg-${m.id}`}>
                  <div className="max-w-[75%] px-4 py-2.5 rounded-2xl"
                    style={{
                      background: mine ? "var(--bubble-sent)" : "var(--surface)",
                      borderBottomRightRadius: mine ? 4 : 16,
                      borderBottomLeftRadius: mine ? 16 : 4,
                      border: "1px solid var(--border)",
                    }}>
                    <div className="text-[10px] mb-0.5 flex items-center gap-1.5" style={{ color: "var(--ink-3)" }}>
                      <span>{m.sender_name}</span>
                      <span className="uppercase tracking-wider">{m.sender_role?.replace("_", " ")}</span>
                      {m.patient_id && (
                        <span className="chip chip-primary" style={{ fontSize: 9, padding: "1px 6px" }}>
                          {patients.find((x) => x.id === m.patient_id)?.bed || "PT"}
                        </span>
                      )}
                    </div>
                    <div className="text-sm whitespace-pre-wrap">{m.text}</div>
                    <div className="text-[10px] mt-1 text-right font-mono" style={{ color: "var(--ink-3)" }}>
                      {new Date(m.timestamp).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="p-3 border-t flex items-center gap-2" style={{ borderColor: "var(--border)" }}>
            <input className="input-field flex-1" placeholder={`Message #${activeInfo?.name || "..."}`}
              value={draft} onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") send(); }} data-testid="chat-input" />
            <button onClick={send} className="btn-primary" data-testid="chat-send">
              <PaperPlaneTilt size={14} weight="fill" />
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}
