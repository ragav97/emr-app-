import React from "react";
import { X, Pulse, User, Stamp } from "@phosphor-icons/react";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { LAB_METRICS, gradeMetric, gradeBg } from "./labGrading";
import { formatStamp } from "./EntryStampFooter";

/**
 * Detail drawer for a single lab/vital row: shows grade, reference range,
 * latest trend mini-chart, and who recorded/approved.
 */
export default function LabResultModal({ row, history, onClose }) {
  if (!row) return null;
  const def = LAB_METRICS[row.metric] || {};
  const grade = gradeMetric(row.metric, row.value);

  const trend = (history || [])
    .slice(-30)
    .map((h) => ({
      t: new Date(h.timestamp).toLocaleTimeString("en-IN", {
        hour: "2-digit", minute: "2-digit",
      }),
      v: h[row.metric],
    }))
    .filter((p) => p.v != null);

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4"
      onClick={onClose}
      data-testid="lab-result-modal"
    >
      <div
        className="card-flat max-w-lg w-full p-6 space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="label-micro mb-1 flex items-center gap-1">
              <Pulse size={11} /> Lab / Vital Detail
            </div>
            <h2 className="text-2xl" style={{ fontFamily: "Instrument Serif" }}>
              {def.label || row.metric}
            </h2>
          </div>
          <button onClick={onClose} className="btn-ghost p-1.5" data-testid="lab-modal-close">
            <X size={16} />
          </button>
        </div>

        <div
          className="p-4 rounded-md flex items-baseline gap-3"
          style={{ background: gradeBg(grade.tone) }}
        >
          <span
            className="font-mono text-4xl"
            style={{ color: grade.color }}
            data-testid="lab-modal-value"
          >
            {row.value ?? "—"}
          </span>
          <span className="text-sm" style={{ color: "var(--ink-3)" }}>
            {def.unit}
          </span>
          <span
            className="ml-auto px-2 py-1 rounded-md text-[11px] font-medium"
            style={{ background: "white", color: grade.color, border: `1px solid ${grade.color}55` }}
          >
            {grade.label}
          </span>
        </div>

        <div className="grid grid-cols-3 gap-2 text-xs">
          <InfoBox label="Reference" value={`${def.low ?? "—"}–${def.high ?? "—"} ${def.unit || ""}`} />
          <InfoBox label="Submitted" value={formatStamp(row.submitted_at)} mono />
          <InfoBox
            label="Approved"
            value={row.approved_at ? formatStamp(row.approved_at) : "Pending"}
            mono={!!row.approved_at}
          />
        </div>

        {trend.length > 1 && (
          <div>
            <div className="label-micro mb-2">Trend (recent samples)</div>
            <div style={{ height: 160 }}>
              <ResponsiveContainer>
                <LineChart data={trend}>
                  <XAxis dataKey="t" tick={{ fontSize: 10, fill: "#8A9496" }} stroke="#E5E5E0" />
                  <YAxis tick={{ fontSize: 10, fill: "#8A9496" }} stroke="#E5E5E0" />
                  <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8 }} />
                  <Line
                    type="monotone"
                    dataKey="v"
                    stroke={grade.color}
                    strokeWidth={2}
                    dot={{ r: 2 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        <div
          className="pt-3 border-t text-[11px] flex items-center justify-between"
          style={{ borderColor: "var(--border)", color: "var(--ink-3)" }}
        >
          <div className="flex items-center gap-1.5">
            <User size={11} /> Recorded by{" "}
            <strong style={{ color: "var(--ink-2)" }}>{row.submitted_by || "—"}</strong>
          </div>
          {row.approved_by && (
            <div className="flex items-center gap-1.5">
              <Stamp size={11} weight="fill" color="var(--safe)" /> Signed by{" "}
              <strong style={{ color: "var(--ink-2)" }}>{row.approved_by}</strong>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function InfoBox({ label, value, mono }) {
  return (
    <div className="p-2 rounded-md" style={{ background: "var(--surface-2)" }}>
      <div className="label-micro mb-0.5">{label}</div>
      <div className={`text-sm ${mono ? "font-mono" : ""}`} style={{ color: "var(--ink)" }}>
        {value}
      </div>
    </div>
  );
}
