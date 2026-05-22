import React, { useEffect, useState } from "react";
import { api } from "../lib/api";
import { motion, AnimatePresence } from "framer-motion";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceArea } from "recharts";
import {
  Stamp, Siren, Pulse, NoteBlank, Pill, Bed, CheckCircle, Clock, Warning, X, Sparkle, User,
} from "@phosphor-icons/react";

/**
 * Time-Machine style case-sheet timeline.
 * Timestamps pinned to the left; events cascade vertically.
 * Significant events (alerts, emergency interventions, critical vitals) pulse yellow.
 * Click a vitals chip → trend popup with AI-generated actionable insight.
 */
export default function TimeMachineTimeline({ patientId }) {
  const [data, setData] = useState(null);
  const [hours, setHours] = useState(72);
  const [metricModal, setMetricModal] = useState(null); // {metric} or null

  const load = async () => {
    const { data } = await api.get(`/patients/${patientId}/timeline?hours=${hours}`);
    setData(data);
  };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [patientId, hours]);

  if (!data) return <div style={{ color: "var(--ink-3)" }}>Loading timeline...</div>;

  const events = data.events || [];

  return (
    <div className="relative">
      <div className="flex items-center justify-between mb-4 flex-wrap gap-3">
        <div>
          <div className="label-micro">Time Machine</div>
          <div className="text-sm" style={{ color: "var(--ink-2)" }}>
            {events.length} events · <span style={{ color: "var(--alert)" }}>
              {events.filter((e) => e.significant).length} significant
            </span>
          </div>
        </div>
        <select className="input-field py-1.5 text-xs max-w-[160px]" value={hours}
                onChange={(e) => setHours(+e.target.value)} data-testid="timeline-hours">
          <option value={24}>Last 24h</option>
          <option value={72}>Last 3 days</option>
          <option value={168}>Last week</option>
          <option value={720}>Last 30 days</option>
        </select>
      </div>

      {events.length === 0 && (
        <div className="card-flat p-10 text-center" style={{ color: "var(--ink-3)" }}>
          No events in this window.
        </div>
      )}

      <div className="relative">
        {/* Central vertical rail */}
        <div className="absolute top-0 bottom-0 left-[116px] md:left-[148px] w-[2px]"
          style={{ background: "linear-gradient(to bottom, var(--border) 0%, var(--primary) 50%, var(--border) 100%)" }} />

        <ol className="space-y-4">
          {events.map((ev, idx) => (
            <TimelineRow key={`${ev.kind}-${ev.at}-${idx}`} ev={ev} prev={events[idx - 1]}
              onMetricClick={(m) => setMetricModal({ metric: m, patientId })} />
          ))}
        </ol>
      </div>

      <AnimatePresence>
        {metricModal && (
          <MetricTrendModal patientId={patientId} metric={metricModal.metric}
            onClose={() => setMetricModal(null)} />
        )}
      </AnimatePresence>
    </div>
  );
}

function TimelineRow({ ev, prev, onMetricClick }) {
  const d = new Date(ev.at);
  const prevD = prev ? new Date(prev.at) : null;
  const sameDay = prevD && d.toDateString() === prevD.toDateString();
  const timeStr = d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false });
  const dateStr = d.toLocaleDateString("en-IN", { day: "numeric", month: "short" });

  return (
    <li className="flex items-stretch gap-4 group">
      {/* Timestamp column */}
      <div className="w-[108px] md:w-[140px] shrink-0 text-right pr-2">
        {!sameDay && (
          <div className="text-[10px] uppercase tracking-[0.2em] mb-1" style={{ color: "var(--ink-3)" }}>
            {d.toLocaleDateString("en-IN", { weekday: "short" })}
          </div>
        )}
        {!sameDay && (
          <div className="font-mono text-xs mb-0.5" style={{ color: "var(--ink-2)" }}>{dateStr}</div>
        )}
        <div
          className={`font-mono text-[15px] leading-tight tabular-nums ${ev.significant ? "blink-yellow" : ""}`}
          style={{
            color: ev.significant ? "#854D0E" : "var(--ink)",
            background: ev.significant ? "#FEF08A" : "transparent",
            padding: ev.significant ? "2px 6px" : 0,
            borderRadius: 4,
            display: "inline-block",
          }}
          data-testid={ev.significant ? "significant-stamp" : "timestamp-stamp"}>
          {timeStr}
        </div>
      </div>

      {/* Dot on rail */}
      <div className="relative w-6 shrink-0 flex items-start justify-center pt-1">
        <motion.div
          initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
          className="w-4 h-4 rounded-full flex items-center justify-center ring-4 z-10"
          style={{
            background: badgeColor(ev),
            color: "white",
            boxShadow: ev.significant ? "0 0 0 4px rgba(254,240,138,0.7)" : "none",
          }}>
          <EventIcon ev={ev} />
        </motion.div>
      </div>

      {/* Content */}
      <div className="flex-1 min-w-0 pb-2">
        <EventCard ev={ev} onMetricClick={onMetricClick} />
      </div>
    </li>
  );
}

function badgeColor(ev) {
  if (ev.kind === "alert") return "var(--critical)";
  if (ev.kind === "admission") return "var(--primary)";
  if (ev.kind === "vitals") return ev.significant ? "var(--alert)" : "var(--primary-2)";
  if (ev.kind === "note") return ev.significant ? "var(--alert)" : "var(--primary)";
  return "var(--ink-3)";
}

function EventIcon({ ev }) {
  const p = { size: 9, weight: "bold" };
  if (ev.kind === "alert") return <Siren {...p} />;
  if (ev.kind === "admission") return <Bed {...p} />;
  if (ev.kind === "vitals") return <Pulse {...p} />;
  if (ev.kind === "note") {
    const src = ev.data?.source;
    if (src === "LIVE_UPDATE") return <Pill {...p} />;
    if (src === "VOICE_GEMINI") return <Sparkle {...p} />;
    return <NoteBlank {...p} />;
  }
  return <Clock {...p} />;
}

function EventCard({ ev, onMetricClick }) {
  if (ev.kind === "admission") {
    return (
      <div className="card-flat p-4">
        <div className="label-micro mb-1">Admission</div>
        <div className="text-base font-medium mb-1">Bed {ev.data.bed}</div>
        <div className="text-sm" style={{ color: "var(--ink-2)" }}>{ev.data.summary}</div>
        <div className="mt-2 text-xs italic" style={{ color: "var(--ink-3)" }}>
          S.O.A.P. baseline — new patient documented at admission.
        </div>
      </div>
    );
  }

  if (ev.kind === "alert") {
    return (
      <div className="card-flat p-4" style={{
        background: ev.data.severity === "critical" ? "rgba(220,38,38,0.06)" : "rgba(217,119,6,0.06)",
        borderColor: ev.data.severity === "critical" ? "rgba(220,38,38,0.35)" : "rgba(217,119,6,0.35)",
      }}>
        <div className="flex items-center gap-2 mb-1">
          <Siren size={14} weight="fill"
            color={ev.data.severity === "critical" ? "var(--critical)" : "var(--alert)"} />
          <span className="label-micro"
            style={{ color: ev.data.severity === "critical" ? "var(--critical)" : "var(--alert)" }}>
            {ev.data.severity} alert
          </span>
        </div>
        <div className="text-sm">{ev.data.message}</div>
      </div>
    );
  }

  if (ev.kind === "vitals") {
    const v = ev.data;
    const metrics = [
      ["hr", v.hr, "bpm"],
      ["bp", v.bp_sys && v.bp_dia ? `${v.bp_sys}/${v.bp_dia}` : null, "mmHg"],
      ["spo2", v.spo2, "%"],
      ["temp", v.temp, "°C"],
      ["gcs", v.gcs, "/15"],
      ["rr", v.rr, "/min"],
    ].filter(([_, val]) => val !== null && val !== undefined);

    return (
      <div className="card-flat p-3">
        <div className="flex flex-wrap gap-1.5">
          {metrics.map(([k, val, unit]) => {
            const metricKey = k === "bp" ? "bp_sys" : k;
            const abn = isAbnormal(k, v);
            return (
              <button
                key={k} onClick={() => onMetricClick(metricKey)}
                data-testid={`vital-chip-${k}`}
                className="px-2.5 py-1 rounded-md border text-xs flex items-center gap-1.5 transition hover:-translate-y-[1px]"
                style={{
                  background: abn ? "rgba(217,119,6,0.08)" : "var(--surface)",
                  borderColor: abn ? "rgba(217,119,6,0.4)" : "var(--border)",
                  color: abn ? "var(--alert)" : "var(--ink)",
                }}
              >
                <span className="label-micro" style={{ fontSize: 9, color: "var(--ink-3)" }}>
                  {k.toUpperCase()}
                </span>
                <span className="font-mono font-semibold tabular-nums">{val}</span>
                <span className="text-[10px]" style={{ color: "var(--ink-3)" }}>{unit}</span>
              </button>
            );
          })}
        </div>
        {v.notes && <div className="mt-2 text-xs italic" style={{ color: "var(--ink-3)" }}>{v.notes}</div>}
      </div>
    );
  }

  if (ev.kind === "note") {
    const n = ev.data;
    const s = n.structured_data || {};
    const isSoap = n.is_signed || n.source === "MANUAL" || n.source === "VOICE_GEMINI";
    // SOAP mapping: Subjective=reason_for_admission, Objective=assessments,
    // Assessment=diagnosis, Plan=care_plan
    return (
      <div className="card-flat p-4">
        <div className="flex items-center gap-2 mb-2 text-xs" style={{ color: "var(--ink-3)" }}>
          <User size={12} /> <span>{n.author_name}</span>
          <span>·</span>
          <span className="chip" style={{ fontSize: 9, padding: "1px 7px" }}>{n.source}</span>
          {n.is_signed ? (
            <span className="chip chip-safe" style={{ fontSize: 9, padding: "1px 7px" }}>
              <CheckCircle size={9} weight="fill" /> signed
            </span>
          ) : (
            <span className="chip chip-alert" style={{ fontSize: 9, padding: "1px 7px" }}>
              <Clock size={9} /> unsigned
            </span>
          )}
        </div>
        {isSoap ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-x-4 gap-y-2 text-sm">
            <SoapRow letter="S" label="Subjective" value={s.reason_for_admission} />
            <SoapRow letter="O" label="Objective" value={s.assessments} />
            <SoapRow letter="A" label="Assessment" value={s.diagnosis} />
            <SoapRow letter="P" label="Plan" value={s.care_plan} />
            {s.consultations && (
              <div className="col-span-2 pt-1 border-t text-xs" style={{ borderColor: "var(--border)", color: "var(--ink-2)" }}>
                <span className="label-micro mr-2">Consults</span>{s.consultations}
              </div>
            )}
          </div>
        ) : (
          <div className="text-sm" style={{ color: "var(--ink-2)" }}>{n.raw_text || JSON.stringify(s)}</div>
        )}
        {n.flagged_abbreviations?.length > 0 && (
          <div className="mt-2 flex items-center gap-2 text-xs">
            <Warning size={12} weight="fill" color="var(--alert)" />
            <span style={{ color: "var(--alert)" }}>Flagged:</span>
            {n.flagged_abbreviations.map((a) => <span key={a} className="abbr-flag">{a}</span>)}
          </div>
        )}
      </div>
    );
  }

  return null;
}

function SoapRow({ letter, label, value }) {
  return (
    <div>
      <div className="flex items-center gap-1.5 mb-0.5">
        <span className="w-5 h-5 rounded-md flex items-center justify-center text-[10px] font-bold font-mono"
          style={{ background: "var(--primary)", color: "var(--inverse)" }}>{letter}</span>
        <span className="label-micro">{label}</span>
      </div>
      <div className="text-sm pl-7" style={{ color: value ? "var(--ink-2)" : "var(--ink-3)" }}>
        {value || <em>—</em>}
      </div>
    </div>
  );
}

function isAbnormal(key, v) {
  if (key === "hr") return v.hr != null && (v.hr < 50 || v.hr > 110);
  if (key === "bp") return (v.bp_sys != null && (v.bp_sys < 90 || v.bp_sys > 160)) ||
                         (v.bp_dia != null && (v.bp_dia < 60 || v.bp_dia > 100));
  if (key === "spo2") return v.spo2 != null && v.spo2 < 94;
  if (key === "temp") return v.temp != null && (v.temp < 36 || v.temp > 37.8);
  if (key === "gcs") return v.gcs != null && v.gcs < 13;
  if (key === "rr") return v.rr != null && (v.rr < 12 || v.rr > 24);
  return false;
}

function MetricTrendModal({ patientId, metric, onClose }) {
  const [data, setData] = useState(null);

  useEffect(() => {
    let live = true;
    api.get(`/vitals/${patientId}/insight/${metric}?hours=48`).then(({ data }) => {
      if (live) setData(data);
    });
    return () => { live = false; };
  }, [patientId, metric]);

  return (
    <motion.div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4"
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
      onClick={onClose}>
      <motion.div className="card-flat max-w-lg w-full p-6"
        initial={{ scale: 0.92, y: 8 }} animate={{ scale: 1, y: 0 }}
        onClick={(e) => e.stopPropagation()}
        data-testid="metric-trend-modal">
        <div className="flex items-start justify-between mb-4">
          <div>
            <div className="label-micro mb-1">Trend · last 48h</div>
            <h2 className="text-2xl">{data?.label || metric.toUpperCase()}</h2>
          </div>
          <button onClick={onClose} className="p-1.5 rounded hover:bg-[var(--surface-2)]" data-testid="close-trend">
            <X size={16} />
          </button>
        </div>

        {!data ? (
          <div className="py-8 text-center" style={{ color: "var(--ink-3)" }}>Analyzing…</div>
        ) : (
          <>
            <div className="flex items-baseline gap-3 mb-3">
              <span className="font-mono text-4xl tabular-nums" style={{ color: "var(--primary)" }}>
                {data.latest ?? "—"}
              </span>
              <span className="text-sm" style={{ color: "var(--ink-3)" }}>{data.unit}</span>
              <span className="chip text-xs" data-testid="trend-badge">
                {data.trend === "rising" && "↑ rising"}
                {data.trend === "falling" && "↓ falling"}
                {data.trend === "stable" && "→ stable"}
              </span>
            </div>

            <div style={{ height: 180 }}>
              <ResponsiveContainer>
                <LineChart data={data.series.map((s) => ({
                  t: new Date(s.t).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }),
                  v: s.v,
                }))}>
                  <XAxis dataKey="t" tick={{ fontSize: 10, fill: "#8A9496" }} stroke="#E5E5E0" />
                  <YAxis tick={{ fontSize: 10, fill: "#8A9496" }} stroke="#E5E5E0"
                    domain={["dataMin - 5", "dataMax + 5"]} />
                  <ReferenceArea y1={data.normal_range.low} y2={data.normal_range.high}
                    fill="#059669" fillOpacity={0.08} stroke="none" />
                  <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                  <Line type="monotone" dataKey="v" stroke="#0B3B40" strokeWidth={2}
                    dot={{ r: 3, fill: "#0B3B40" }} />
                </LineChart>
              </ResponsiveContainer>
            </div>

            <div className="text-xs mt-2 font-mono" style={{ color: "var(--ink-3)" }}>
              Normal range: {data.normal_range.low} – {data.normal_range.high} {data.unit}
            </div>

            <div className="mt-5 p-4 rounded-md" style={{ background: "rgba(11,59,64,0.05)",
              border: "1px solid rgba(11,59,64,0.2)" }}>
              <div className="flex items-center gap-2 mb-2">
                <Sparkle size={14} weight="fill" color="var(--primary)" />
                <div className="label-micro" style={{ color: "var(--primary)" }}>Actionable insight</div>
              </div>
              <div className="text-sm leading-relaxed" data-testid="trend-insight">{data.insight}</div>
            </div>
          </>
        )}
      </motion.div>
    </motion.div>
  );
}
