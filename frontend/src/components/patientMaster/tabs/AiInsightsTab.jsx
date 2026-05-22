import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { api } from "../../../lib/api";
import {
  Sparkle, BookOpen, Warning, Brain,
} from "@phosphor-icons/react";

/**
 * TAB 4 — AI Insights.
 * Queries local ChromaDB textbook corpus via POST /api/clinical-evidence.
 * Every insight MUST show the textbook Source citation block.
 */
export default function AiInsightsTab({ patient, notes }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [question, setQuestion] = useState("");

  const latestSoap = () => {
    const n = notes?.[0];
    if (!n) return null;
    const s = n.structured_data || {};
    return {
      S: s.reason_for_admission,
      O: s.assessments,
      A: s.diagnosis,
      P: s.care_plan,
    };
  };

  const fetchInsights = async (q) => {
    setLoading(true);
    try {
      const r = await api.post("/clinical-evidence", {
        patient_id: patient.id,
        soap: latestSoap(),
        diagnosis: patient.diagnosis_summary,
        question: q || null,
      });
      setData(r.data);
    } catch (e) {
      setData({ insights: [], watch_outs: [e?.response?.data?.detail || "Evidence service error"] });
    } finally { setLoading(false); }
  };

  useEffect(() => { fetchInsights(); }, [patient.id]); // eslint-disable-line

  return (
    <div className="space-y-4" data-testid="ai-insights-tab">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <div className="label-micro flex items-center gap-1">
            <Brain size={11} weight="fill" color="var(--primary)" /> Context-aware insights
          </div>
          <h2 className="text-xl">Evidence-based protocol</h2>
          <div className="text-xs mt-1" style={{ color: "var(--ink-3)" }}>
            Grounded in local textbook corpus (Greenberg · Youmans · AHA/ASA · NICE · UpToDate).
          </div>
        </div>
        <button
          onClick={() => fetchInsights()} disabled={loading}
          className="btn-secondary text-sm"
          data-testid="ai-insights-refresh"
        >
          <Sparkle size={13} weight="fill" /> {loading ? "Analyzing…" : "Refresh"}
        </button>
      </div>

      <div className="card-flat p-4 flex gap-2">
        <input
          className="input-field flex-1 text-sm"
          placeholder='Ask: "Best anti-epileptic for TBI prophylaxis in this patient?"'
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && question.trim()) fetchInsights(question); }}
          data-testid="ai-insights-question"
        />
        <button
          onClick={() => fetchInsights(question)}
          disabled={!question.trim() || loading}
          className="btn-primary text-sm disabled:opacity-50"
          data-testid="ai-insights-ask"
        >
          <BookOpen size={14} /> Ask
        </button>
      </div>

      {loading && (
        <div className="card-flat p-10 text-center" style={{ color: "var(--ink-3)" }}>
          <div className="flex justify-center gap-1 mb-3">
            {[0, 150, 300].map((d) => (
              <span key={d} className="w-2 h-2 rounded-full animate-bounce"
                style={{ background: "var(--primary)", animationDelay: `${d}ms` }} />
            ))}
          </div>
          <div className="text-sm">Consulting evidence base…</div>
        </div>
      )}

      {data && !loading && (
        <div className="space-y-3">
          {data.insights?.length === 0 && (
            <div className="card-flat p-8 text-center text-sm" style={{ color: "var(--ink-3)" }}>
              No insights generated. Try a different question.
            </div>
          )}

          {data.insights?.map((ins, i) => (
            <motion.div
              key={i}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.05 }}
              className="card-flat p-5"
              data-testid={`ai-insight-${i}`}
            >
              <div className="flex items-start justify-between gap-3 mb-2">
                <h3 className="text-base font-medium">{ins.title}</h3>
                <span
                  className="chip text-[10px]"
                  style={{
                    color: ins.confidence === "high" ? "var(--safe)"
                          : ins.confidence === "moderate" ? "var(--alert)"
                          : "var(--ink-3)",
                    borderColor: "var(--border)",
                  }}
                >
                  {ins.confidence} confidence
                </span>
              </div>
              <div className="text-sm leading-relaxed mb-3">{ins.summary}</div>

              {/* Source citation — mandatory */}
              <div
                className="pt-3 border-t flex items-start gap-2 text-xs"
                style={{ borderColor: "var(--border)", color: "var(--ink-2)" }}
              >
                <BookOpen size={13} color="var(--primary)" className="shrink-0 mt-0.5" />
                <div>
                  <div className="font-medium">
                    Source: {ins.source?.reference || "Unspecified"}
                  </div>
                  {ins.source?.chapter_or_section && (
                    <div style={{ color: "var(--ink-3)" }}>
                      {ins.source.chapter_or_section}
                      {ins.source.edition_or_year && ` · ${ins.source.edition_or_year}`}
                    </div>
                  )}
                </div>
              </div>
            </motion.div>
          ))}

          {data.watch_outs?.length > 0 && (
            <div className="card-flat p-4"
              style={{ background: "rgba(217,119,6,0.05)", borderColor: "rgba(217,119,6,0.3)" }}
              data-testid="ai-insights-watchouts"
            >
              <div className="label-micro mb-2" style={{ color: "var(--alert)" }}>
                <Warning size={12} weight="fill" className="inline mr-1" /> Watch-outs
              </div>
              <ul className="text-sm space-y-1 list-disc pl-5" style={{ color: "var(--ink-2)" }}>
                {data.watch_outs.map((w, i) => <li key={i}>{w}</li>)}
              </ul>
            </div>
          )}

          <div className="text-[10px] text-center pt-2" style={{ color: "var(--ink-3)" }}>
            Local-corpus retrieval · verify against primary source before action.
          </div>
        </div>
      )}
    </div>
  );
}
