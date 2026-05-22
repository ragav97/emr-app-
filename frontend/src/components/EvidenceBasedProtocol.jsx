import React, { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { api } from "../lib/api";
import {
  BookOpen, Sparkle, X, Warning, CheckCircle, CopySimple, Stamp, Brain,
} from "@phosphor-icons/react";

/**
 * Evidence-Based Protocol button + modal.
 * Packages patient context on the server, calls the local RAG sidecar
 * (ChromaDB + Ollama) via /api/case/{case_id}/generate-plan,
 * and renders the grounded management plan with source attribution.
 */
export default function EvidenceBasedProtocol({ patient, onSaved }) {
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [err, setErr] = useState("");
  const [copied, setCopied] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [committed, setCommitted] = useState(false);

  const generate = async () => {
    setOpen(true);
    setLoading(true);
    setErr("");
    setResult(null);
    setCommitted(false);
    try {
      const { data } = await api.post(`/case/${patient.id}/generate-plan`);
      setResult(data);
    } catch (e) {
      setErr(e?.response?.data?.detail || e?.message || "Failed to fetch evidence");
    } finally {
      setLoading(false);
    }
  };

  const commit = async () => {
    if (!result?.note_id) return;
    setCommitting(true);
    try {
      await api.post(`/clinical-notes/${result.note_id}/commit-plan`);
      setCommitted(true);
      onSaved && onSaved();
    } catch (e) {
      setErr(e?.response?.data?.detail || "Failed to commit plan");
    } finally {
      setCommitting(false);
    }
  };

  const copy = () => {
    if (!result?.evidence) return;
    const text = `${result.evidence}\n\nSOURCE: ${result.source}`;
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <>
      <button
        onClick={generate}
        data-testid="evidence-protocol-btn"
        className="btn-primary text-sm"
        title="Generate an evidence-based management plan from local RAG"
      >
        <Brain size={14} weight="fill" /> Evidence-Based Protocol
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            onClick={() => !loading && setOpen(false)}
          >
            <motion.div
              className="card-flat w-full max-w-2xl max-h-[85vh] overflow-hidden flex flex-col"
              initial={{ y: 12, scale: 0.96 }} animate={{ y: 0, scale: 1 }}
              onClick={(e) => e.stopPropagation()}
              data-testid="evidence-protocol-modal"
            >
              {/* Header */}
              <div className="px-6 py-4 border-b flex items-center justify-between" style={{ borderColor: "var(--border)" }}>
                <div>
                  <div className="label-micro mb-0.5 flex items-center gap-1.5">
                    <Sparkle size={11} weight="fill" color="var(--primary)" />
                    Evidence-Based Management Plan
                  </div>
                  <div className="text-lg" style={{ fontFamily: "Instrument Serif" }}>
                    {patient?.name} · <span className="font-mono text-sm">{patient?.uhid}</span>
                  </div>
                </div>
                <button
                  onClick={() => setOpen(false)}
                  className="p-1.5 rounded hover:bg-[var(--surface-2)]"
                  data-testid="evidence-close"
                  disabled={loading}
                >
                  <X size={16} />
                </button>
              </div>

              {/* Body */}
              <div className="flex-1 overflow-y-auto p-6 space-y-4">
                {loading && (
                  <div className="py-12 text-center" style={{ color: "var(--ink-3)" }}>
                    <div className="flex justify-center gap-1 mb-3">
                      <span className="w-2 h-2 rounded-full animate-bounce" style={{ background: "var(--primary)", animationDelay: "0ms" }} />
                      <span className="w-2 h-2 rounded-full animate-bounce" style={{ background: "var(--primary)", animationDelay: "150ms" }} />
                      <span className="w-2 h-2 rounded-full animate-bounce" style={{ background: "var(--primary)", animationDelay: "300ms" }} />
                    </div>
                    <div className="text-sm">Packaging patient context…</div>
                    <div className="text-xs mt-1">Querying local evidence base (ChromaDB + Ollama)…</div>
                  </div>
                )}

                {err && !loading && (
                  <div className="card-flat p-4 flex items-start gap-3"
                       style={{ background: "rgba(220,38,38,0.05)", borderColor: "rgba(220,38,38,0.3)" }}
                       data-testid="evidence-error">
                    <Warning size={18} weight="fill" color="var(--critical)" className="shrink-0 mt-0.5" />
                    <div className="text-sm">
                      <div className="font-medium mb-1" style={{ color: "var(--critical)" }}>
                        Evidence service unavailable
                      </div>
                      <div style={{ color: "var(--ink-2)" }}>{err}</div>
                      <div className="text-xs mt-2" style={{ color: "var(--ink-3)" }}>
                        Verify the local RAG microservice is running
                        (default <span className="font-mono">http://localhost:8000</span>).
                      </div>
                    </div>
                  </div>
                )}

                {result && !loading && (
                  <>
                    {/* Plan card */}
                    <div className="card-flat p-5" data-testid="evidence-plan-card">
                      <div className="label-micro mb-2 flex items-center gap-1.5">
                        <Brain size={11} weight="fill" color="var(--primary)" />
                        Recommended plan
                      </div>
                      <div className="text-[15px] leading-relaxed whitespace-pre-wrap"
                           style={{ color: "var(--ink)" }}>
                        {result.evidence}
                      </div>
                    </div>

                    {/* Source attribution */}
                    <div className="card-flat p-4 flex items-start gap-3"
                         style={{ background: "rgba(11,59,64,0.04)", borderColor: "rgba(11,59,64,0.2)" }}
                         data-testid="evidence-source-card">
                      <BookOpen size={18} weight="fill" color="var(--primary)" className="shrink-0 mt-0.5" />
                      <div className="flex-1 min-w-0">
                        <div className="label-micro mb-0.5" style={{ color: "var(--primary)" }}>
                          Source
                        </div>
                        <div className="text-sm font-medium">{result.source}</div>
                        <div className="text-[10px] mt-1" style={{ color: "var(--ink-3)" }}>
                          Retrieved from local corpus · not a cloud LLM response
                        </div>
                      </div>
                    </div>

                    {/* Patient context (collapsible) */}
                    <details className="card-flat p-3" data-testid="evidence-context">
                      <summary className="text-xs cursor-pointer" style={{ color: "var(--ink-3)" }}>
                        Show patient context sent to RAG
                      </summary>
                      <pre className="mt-2 text-xs font-mono whitespace-pre-wrap"
                           style={{ color: "var(--ink-2)" }}>{result.patient_context}</pre>
                    </details>

                    <div className="text-[10px] italic pt-2 border-t"
                         style={{ borderColor: "var(--border)", color: "var(--ink-3)" }}>
                      Saved as clinical note · verify against primary source before prescribing.
                    </div>
                  </>
                )}
              </div>

              {/* Footer */}
              {result && !loading && (
                <div className="px-6 py-3 border-t flex items-center justify-between flex-wrap gap-2"
                     style={{ borderColor: "var(--border)" }}>
                  <div className="text-xs" style={{ color: "var(--ink-3)" }}>
                    <Stamp size={11} className="inline mr-1" />
                    Generated by {result.generated_by} ·{" "}
                    <span className="font-mono">
                      {new Date(result.generated_at).toLocaleTimeString("en-IN",
                        { hour: "2-digit", minute: "2-digit" })}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    {copied && (
                      <span className="chip chip-safe text-[11px]">
                        <CheckCircle size={11} weight="fill" /> Copied
                      </span>
                    )}
                    <button onClick={copy} className="btn-secondary text-xs"
                            data-testid="evidence-copy">
                      <CopySimple size={12} /> Copy
                    </button>
                    {!committed ? (
                      <button
                        onClick={commit}
                        disabled={committing}
                        className="btn-primary text-xs disabled:opacity-50"
                        data-testid="evidence-commit"
                        title="E-sign this plan and merge into patient's live Care Plan"
                      >
                        <Stamp size={12} weight="fill" />
                        {committing ? "Committing…" : "E-sign & commit to Care Plan"}
                      </button>
                    ) : (
                      <motion.div
                        initial={{ scale: 1.3, rotate: -6, opacity: 0 }}
                        animate={{ scale: 1, rotate: -3, opacity: 1 }}
                        className="ink-stamp flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs"
                        style={{
                          background: "rgba(5,150,105,0.15)",
                          color: "var(--safe)",
                          border: "1.5px solid var(--safe)",
                        }}
                        data-testid="evidence-committed-stamp"
                      >
                        <CheckCircle size={12} weight="fill" />
                        Committed to Care Plan
                      </motion.div>
                    )}
                    <button
                      onClick={() => { onSaved && onSaved(); setOpen(false); }}
                      className="btn-secondary text-xs"
                      data-testid="evidence-done"
                    >
                      Close
                    </button>
                  </div>
                </div>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
