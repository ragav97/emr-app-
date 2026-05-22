import React, { useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { api } from "../../lib/api";
import { Sparkle, BookOpen, Warning } from "@phosphor-icons/react";

export default function AiInsightsTab({ patient, notes }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [question, setQuestion] = useState("");

  const latestSoap = useMemo(() => {
    const n = notes[0];
    if (!n) return null;
    const s = n.structured_data || {};
    return { S: s.reason_for_admission, O: s.assessments, A: s.diagnosis, P: s.care_plan };
  }, [notes]);

  const fetchInsights = async (q) => {
    setLoading(true);
    try {
      const { data: d } = await api.post("/clinical-evidence", {
        patient_id: patient.id,
        soap: latestSoap,
        diagnosis: patient.diagnosis_summary,
        question: q || null,
      });
      setData(d);
    } catch (e) {
      setData({
        insights: [],
        watch_outs: [e?.response?.data?.detail || "Evidence service error"],
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchInsights();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [patient.id]);

  return (
    <div className="space-y-4">
      <Header onRefresh={() => fetchInsights()} loading={loading} />
      <QuestionBar
        question={question}
        setQuestion={setQuestion}
        onAsk={() => fetchInsights(question)}
        loading={loading}
      />

      {loading && <LoadingState />}

      {data && !loading && (
        <div className="space-y-3">
          {data.insights?.length === 0 && (
            <div
              className="card-flat p-8 text-center text-sm"
              style={{ color: "var(--ink-3)" }}
            >
              No insights generated. Try a different question.
            </div>
          )}
          {data.insights?.map((ins, i) => (
            <InsightCard key={ins.id || `${ins.title}-${i}`} ins={ins} index={i} />
          ))}
          {data.watch_outs?.length > 0 && <WatchOuts items={data.watch_outs} />}
          <div
            className="text-[10px] text-center pt-2"
            style={{ color: "var(--ink-3)" }}
          >
            AI-generated with grounded citations · verify against primary source before action.
          </div>
        </div>
      )}
    </div>
  );
}

function Header({ onRefresh, loading }) {
  return (
    <div className="flex items-start justify-between gap-3 flex-wrap">
      <div>
        <div className="label-micro">Context-Aware Insights</div>
        <h2 className="text-xl">Evidence-based recommendations</h2>
        <div className="text-xs mt-1" style={{ color: "var(--ink-3)" }}>
          Grounded in recognized neuro references (Greenberg, Youmans, AHA/ASA, NICE, UpToDate).
        </div>
      </div>
      <button
        onClick={onRefresh}
        disabled={loading}
        className="btn-secondary text-sm"
        data-testid="refresh-insights"
      >
        <Sparkle size={13} weight="fill" /> {loading ? "Analyzing…" : "Refresh"}
      </button>
    </div>
  );
}

function QuestionBar({ question, setQuestion, onAsk, loading }) {
  return (
    <div className="card-flat p-4 flex gap-2">
      <input
        className="input-field flex-1 text-sm"
        placeholder='Ask: "Best anti-epileptic for TBI prophylaxis in this patient?"'
        value={question}
        onChange={(e) => setQuestion(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && question.trim()) onAsk();
        }}
        data-testid="evidence-question"
      />
      <button
        onClick={onAsk}
        disabled={!question.trim() || loading}
        className="btn-primary text-sm disabled:opacity-50"
        data-testid="ask-evidence"
      >
        <BookOpen size={14} /> Ask
      </button>
    </div>
  );
}

function LoadingState() {
  return (
    <div className="card-flat p-10 text-center" style={{ color: "var(--ink-3)" }}>
      <div className="flex justify-center gap-1 mb-3">
        <span
          className="w-2 h-2 rounded-full animate-bounce"
          style={{ background: "var(--primary)", animationDelay: "0ms" }}
        />
        <span
          className="w-2 h-2 rounded-full animate-bounce"
          style={{ background: "var(--primary)", animationDelay: "150ms" }}
        />
        <span
          className="w-2 h-2 rounded-full animate-bounce"
          style={{ background: "var(--primary)", animationDelay: "300ms" }}
        />
      </div>
      <div className="text-sm">Consulting evidence base…</div>
    </div>
  );
}

function InsightCard({ ins, index }) {
  const tone =
    ins.confidence === "high"
      ? "var(--safe)"
      : ins.confidence === "moderate"
      ? "var(--alert)"
      : "var(--ink-3)";
  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.05 }}
      className="card-flat p-5"
      data-testid={`insight-${index}`}
    >
      <div className="flex items-start justify-between gap-3 mb-2">
        <h3 className="text-base font-medium">{ins.title}</h3>
        <span
          className="chip text-[10px]"
          style={{ color: tone, borderColor: "var(--border)" }}
        >
          {ins.confidence} confidence
        </span>
      </div>
      <div
        className="text-sm leading-relaxed mb-3"
        style={{ color: "var(--ink)" }}
      >
        {ins.summary}
      </div>
      <div
        className="pt-3 border-t flex items-start gap-2 text-xs"
        style={{ borderColor: "var(--border)", color: "var(--ink-2)" }}
      >
        <BookOpen
          size={13}
          color="var(--primary)"
          className="shrink-0 mt-0.5"
        />
        <div>
          <div className="font-medium">Source: {ins.source?.reference}</div>
          <div style={{ color: "var(--ink-3)" }}>
            {ins.source?.chapter_or_section}
            {ins.source?.edition_or_year && ` · ${ins.source.edition_or_year}`}
          </div>
        </div>
      </div>
    </motion.div>
  );
}

function WatchOuts({ items }) {
  return (
    <div
      className="card-flat p-4"
      style={{ background: "rgba(217,119,6,0.05)", borderColor: "rgba(217,119,6,0.3)" }}
    >
      <div className="label-micro mb-2" style={{ color: "var(--alert)" }}>
        <Warning size={12} weight="fill" className="inline mr-1" /> Watch-outs
      </div>
      <ul
        className="text-sm space-y-1 list-disc pl-5"
        style={{ color: "var(--ink-2)" }}
      >
        {items.map((w, i) => (
          <li key={`${i}-${w.slice(0, 16)}`}>{w}</li>
        ))}
      </ul>
    </div>
  );
}
