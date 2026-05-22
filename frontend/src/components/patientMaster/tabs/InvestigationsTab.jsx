import React, { useEffect, useMemo, useState } from "react";
import { api } from "../../../lib/api";
import ImagingViewer from "../../ImagingViewer";
import LabResultModal from "../LabResultModal";
import { LAB_METRICS, gradeMetric, gradeBg } from "../labGrading";
import { formatStamp } from "../EntryStampFooter";
import { Flask, ImageSquare, CalendarBlank } from "@phosphor-icons/react";

/**
 * TAB 2 — Investigations & Imaging.
 * Upper panel: labs table (sourced from vitals) with grade badges + modal drill-down.
 * Lower panel: ImagingViewer re-use for scans.
 */
export default function InvestigationsTab({ patientId }) {
  const [vitals, setVitals] = useState([]);
  const [pickedRow, setPickedRow] = useState(null);

  useEffect(() => {
    let stop = false;
    api.get(`/vitals/${patientId}`).then((r) => { if (!stop) setVitals(r.data || []); });
    return () => { stop = true; };
  }, [patientId]);

  // Transform vitals snapshots → flat "lab-like" rows for the table.
  const rows = useMemo(() => {
    const out = [];
    (vitals || []).forEach((v) => {
      Object.keys(LAB_METRICS).forEach((metric) => {
        const value = v[metric];
        if (value == null) return;
        out.push({
          id: `${v.id}:${metric}`,
          vital_id: v.id,
          metric,
          test_name: LAB_METRICS[metric].label,
          value,
          unit: LAB_METRICS[metric].unit,
          submitted_at: v.timestamp,
          submitted_by: v.author_name || v.recorded_by_name || "—",
          approved_at: v.signed_at || v.timestamp,
          approved_by: v.signed_by_name || v.author_name || null,
        });
      });
    });
    return out.sort((a, b) => (a.submitted_at < b.submitted_at ? 1 : -1));
  }, [vitals]);

  return (
    <div className="space-y-6" data-testid="investigations-tab">
      {/* Labs */}
      <section>
        <SectionHeader icon={Flask} title="Laboratory & Bedside Tests" subtitle={`${rows.length} result${rows.length === 1 ? "" : "s"}`} />
        {rows.length === 0 ? (
          <div className="card-flat p-8 text-center text-sm" style={{ color: "var(--ink-3)" }}>
            No lab results yet.
          </div>
        ) : (
          <div className="card-flat overflow-x-auto">
            <table className="w-full text-sm" data-testid="labs-table">
              <thead>
                <tr className="text-left" style={{ color: "var(--ink-3)" }}>
                  <Th>Test</Th>
                  <Th>Result</Th>
                  <Th>Submitted On</Th>
                  <Th>Approved On</Th>
                  <Th>Grade</Th>
                </tr>
              </thead>
              <tbody>
                {rows.slice(0, 40).map((row) => {
                  const g = gradeMetric(row.metric, row.value);
                  return (
                    <tr
                      key={row.id}
                      onClick={() => setPickedRow(row)}
                      className="cursor-pointer border-t transition"
                      style={{ borderColor: "var(--border)" }}
                      onMouseEnter={(e) => (e.currentTarget.style.background = "var(--surface-2)")}
                      onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
                      data-testid={`lab-row-${row.id}`}
                    >
                      <Td>
                        <div className="font-medium">{row.test_name}</div>
                        <div className="text-[10px]" style={{ color: "var(--ink-3)" }}>{row.metric}</div>
                      </Td>
                      <Td>
                        <span className="font-mono text-base" style={{ color: g.color }}>
                          {row.value}
                        </span>{" "}
                        <span className="text-[10px]" style={{ color: "var(--ink-3)" }}>{row.unit}</span>
                      </Td>
                      <Td>
                        <span className="font-mono text-[11px]">
                          <CalendarBlank size={10} className="inline mr-1" />
                          {formatStamp(row.submitted_at)}
                        </span>
                      </Td>
                      <Td>
                        {row.approved_at ? (
                          <span className="font-mono text-[11px]">
                            {formatStamp(row.approved_at)}
                          </span>
                        ) : (
                          <span className="text-[11px]" style={{ color: "var(--alert)" }}>Pending</span>
                        )}
                      </Td>
                      <Td>
                        <span
                          className="px-2 py-0.5 rounded-md text-[11px] font-medium"
                          style={{
                            background: gradeBg(g.tone),
                            color: g.color,
                            border: `1px solid ${g.color}40`,
                          }}
                          data-testid={`lab-grade-${row.id}`}
                        >
                          {g.label}
                        </span>
                      </Td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Imaging */}
      <section>
        <SectionHeader icon={ImageSquare} title="Imaging & Scans" subtitle="CT · MRI · X-ray · Ultrasound · DICOM" />
        <div className="card-flat p-4">
          <ImagingViewer patientId={patientId} />
        </div>
      </section>

      {pickedRow && (
        <LabResultModal
          row={pickedRow}
          history={vitals}
          onClose={() => setPickedRow(null)}
        />
      )}
    </div>
  );
}

function SectionHeader({ icon: Icon, title, subtitle }) {
  return (
    <div className="flex items-baseline justify-between mb-3">
      <div className="flex items-center gap-2">
        <Icon size={18} weight="duotone" style={{ color: "var(--primary)" }} />
        <h3 className="text-lg">{title}</h3>
      </div>
      <span className="text-xs" style={{ color: "var(--ink-3)" }}>{subtitle}</span>
    </div>
  );
}

function Th({ children }) {
  return <th className="px-4 py-2 text-[11px] uppercase tracking-wider font-medium">{children}</th>;
}
function Td({ children }) {
  return <td className="px-4 py-2.5 align-top">{children}</td>;
}
