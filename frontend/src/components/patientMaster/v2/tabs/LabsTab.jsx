import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer,
  ReferenceArea, ReferenceLine,
} from "recharts";
import { toast } from "sonner";
import { api, formatApiError } from "../../../../lib/api";
import ImagingViewer from "../../../ImagingViewer";
import { formatStamp } from "../../EntryStampFooter";
import { derivePatientLock } from "../lockState";
import {
  Flask, ImageSquare, Heart, Bug, List, ChartLine,
  Warning, Plus, X,
} from "@phosphor-icons/react";

/**
 * TAB 4 — Labs & Imaging.
 *   Blood  → CBC, BMP, LFT, Coagulation, HbA1c, Lipids, Inflammatory, TFT,
 *            ABG, Urine routine (clinician-entered panels)
 *   Micro  → cultures uploaded via Documents (read-only note here)
 *   Imaging → X-ray / CT / MRI via <ImagingViewer />
 *   Cardiac → Troponin, BNP, CK-MB, etc. (NOT vitals — vitals live in the sidebar)
 */
const MODALITIES = [
  { id: "blood",   label: "Blood Tests",  icon: Flask,       categories: ["blood"] },
  { id: "micro",   label: "Microbiology", icon: Bug,         categories: [] },
  { id: "imaging", label: "Imaging",      icon: ImageSquare, categories: [] },
  { id: "cardiac", label: "Cardiac",      icon: Heart,       categories: ["cardiac"] },
];

const FLAG_STYLE = {
  critical: { color: "#dc2626", bg: "rgba(220,38,38,0.12)", label: "Critical" },
  low:      { color: "#dc2626", bg: "rgba(220,38,38,0.10)", label: "Low" },
  high:     { color: "#D97706", bg: "rgba(217,119,6,0.12)", label: "High" },
  normal:   { color: "#059669", bg: "rgba(5,150,105,0.10)", label: "Normal" },
  muted:    { color: "#6b7280", bg: "rgba(107,114,128,0.10)", label: "—" },
};

export default function LabsTab({ patientId, patient }) {
  const [mod, setMod] = useState("blood");
  const [view, setView] = useState("list");
  const [catalog, setCatalog] = useState({});
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showNew, setShowNew] = useState(false);

  const lock = useMemo(() => derivePatientLock(patient), [patient]);
  const canEdit = lock.canEdit;

  const reload = useCallback(async () => {
    setLoading(true);
    try {
      const [c, r] = await Promise.all([
        api.get("/labs/catalog"),
        api.get(`/labs/${patientId}`),
      ]);
      setCatalog(c.data || {});
      setResults(r.data || []);
    } catch (e) {
      toast.error(formatApiError(e?.response?.data?.detail) || "Failed to load labs");
    } finally {
      setLoading(false);
    }
  }, [patientId]);

  useEffect(() => { reload(); }, [reload]);

  const activeMod = MODALITIES.find((m) => m.id === mod);
  const visibleResults = useMemo(() => {
    if (!activeMod.categories.length) return [];
    return results.filter((r) => activeMod.categories.includes(r.category));
  }, [results, activeMod]);

  // Flat metric rows for List view + Trend grouping.
  const flatRows = useMemo(() => {
    const out = [];
    visibleResults.forEach((panel) => {
      (panel.metrics || []).forEach((m) => {
        out.push({
          id: `${panel.id}:${m.key}`,
          panel_id: panel.id,
          panel: panel.panel,
          panel_label: panel.panel_label,
          metric_key: m.key,
          metric_label: m.label,
          unit: m.unit,
          value: m.value,
          value_numeric: m.value_numeric,
          low: m.low,
          high: m.high,
          flag: m.flag,
          collected_at: panel.collected_at,
          author_name: panel.author_name,
        });
      });
    });
    return out.sort((a, b) =>
      a.collected_at < b.collected_at ? 1 : -1
    );
  }, [visibleResults]);

  return (
    <div className="space-y-4" data-testid="labs-tab">
      {/* Modality sub-tabs + action bar */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="flex gap-1">
          {MODALITIES.map((m) => {
            const Icon = m.icon;
            const on = mod === m.id;
            return (
              <button key={m.id} onClick={() => setMod(m.id)}
                data-testid={`labs-modality-${m.id}`}
                className="px-3 py-1.5 rounded-md text-sm flex items-center gap-1.5 transition"
                style={{
                  background: on ? "var(--primary)" : "transparent",
                  color: on ? "var(--inverse)" : "var(--ink-2)",
                  border: `1px solid ${on ? "var(--primary)" : "var(--border)"}`,
                }}>
                <Icon size={13} weight={on ? "fill" : "regular"} />
                {m.label}
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-2">
          {activeMod.categories.length > 0 && (
            <div className="flex gap-1">
              <ToggleBtn active={view === "list"} onClick={() => setView("list")}
                icon={List} label="List" testid="labs-view-list" />
              <ToggleBtn active={view === "trend"} onClick={() => setView("trend")}
                icon={ChartLine} label="Trend" testid="labs-view-trend" />
            </div>
          )}
          {activeMod.categories.length > 0 && canEdit && (
            <button
              onClick={() => setShowNew(true)}
              data-testid="labs-new-panel-btn"
              className="px-3 py-1.5 rounded-md text-sm flex items-center gap-1.5"
              style={{
                background: "var(--primary)",
                color: "var(--inverse)",
                border: "1px solid var(--primary)",
              }}>
              <Plus size={13} weight="bold" /> New {activeMod.label === "Cardiac" ? "Cardiac Panel" : "Blood Panel"}
            </button>
          )}
        </div>
      </div>

      {/* Body */}
      {mod === "imaging" ? (
        <div className="card-flat p-4">
          <ImagingViewer patientId={patientId} />
        </div>
      ) : mod === "micro" ? (
        <div className="card-flat p-8 text-center text-sm" style={{ color: "var(--ink-3)" }}>
          Culture & sensitivity reports are uploaded as PDFs in the Documents tab.
          Use the search there with the tag <span className="font-mono">microbiology</span>.
        </div>
      ) : loading ? (
        <div className="card-flat p-8 text-center text-sm" style={{ color: "var(--ink-3)" }}>
          Loading lab results…
        </div>
      ) : view === "list" ? (
        <ListView rows={flatRows} />
      ) : (
        <TrendView rows={flatRows} />
      )}

      {showNew && (
        <NewPanelDialog
          modality={mod}
          catalog={catalog}
          patientId={patientId}
          onClose={() => setShowNew(false)}
          onSaved={() => { setShowNew(false); reload(); }}
        />
      )}
    </div>
  );
}

function ToggleBtn({ active, onClick, icon: Icon, label, testid }) {
  return (
    <button onClick={onClick} data-testid={testid}
      className="px-2.5 py-1 rounded-md text-[11px] font-medium flex items-center gap-1"
      style={{
        background: active ? "var(--primary)" : "transparent",
        color: active ? "var(--inverse)" : "var(--ink-2)",
        border: `1px solid ${active ? "var(--primary)" : "var(--border)"}`,
      }}>
      <Icon size={11} weight="fill" /> {label}
    </button>
  );
}

function ListView({ rows }) {
  if (rows.length === 0) {
    return (
      <div className="card-flat p-8 text-center text-sm"
        style={{ color: "var(--ink-3)" }}
        data-testid="labs-empty">
        No lab results recorded yet. Click <span className="font-medium">New Blood Panel</span>{" "}
        to enter CBC, BMP, LFT, coagulation, HbA1c and more.
      </div>
    );
  }

  return (
    <div className="card-flat overflow-x-auto">
      <table className="w-full text-sm" data-testid="labs-list-table">
        <thead>
          <tr className="text-left" style={{ color: "var(--ink-3)" }}>
            <Th>Panel</Th><Th>Test</Th><Th>Value</Th><Th>Reference</Th>
            <Th>Collected</Th><Th>Flag</Th>
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, 120).map((r) => {
            const flag = FLAG_STYLE[r.flag] || FLAG_STYLE.muted;
            const critical = r.flag === "critical";
            return (
              <tr key={r.id} className="border-t"
                style={{ borderColor: "var(--border)" }}
                data-testid={`labs-row-${r.id}`}>
                <Td>
                  <span className="px-1.5 py-0.5 rounded text-[10px] font-mono"
                    style={{ background: "var(--surface-2)", color: "var(--ink-2)" }}>
                    {r.panel_label}
                  </span>
                </Td>
                <Td>
                  <div className="font-medium">{r.metric_label}</div>
                  <div className="text-[10px]" style={{ color: "var(--ink-3)" }}>
                    {r.metric_key}
                  </div>
                </Td>
                <Td>
                  <span className="font-mono text-base"
                    style={{ color: flag.color, fontWeight: critical ? 700 : 500 }}>
                    {r.value}
                  </span>
                  {r.unit && (
                    <span className="text-[10px] ml-1" style={{ color: "var(--ink-3)" }}>
                      {r.unit}
                    </span>
                  )}
                </Td>
                <Td>
                  <span className="text-[11px] font-mono" style={{ color: "var(--ink-3)" }}>
                    {r.low != null && r.high != null
                      ? `${r.low}–${r.high}${r.unit ? " " + r.unit : ""}`
                      : "—"}
                  </span>
                </Td>
                <Td>
                  <span className="font-mono text-[11px]">
                    {formatStamp(r.collected_at)}
                  </span>
                </Td>
                <Td>
                  <span className="px-2 py-0.5 rounded text-[11px] font-medium inline-flex items-center"
                    style={{
                      background: flag.bg, color: flag.color,
                      border: `1px solid ${flag.color}40`,
                    }}>
                    {critical && <Warning size={9} weight="fill" className="mr-1" />}
                    {flag.label}
                  </span>
                </Td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function TrendView({ rows }) {
  // Group by metric key.
  const grouped = useMemo(() => {
    const g = {};
    rows.forEach((r) => {
      if (r.value_numeric == null) return;
      if (!g[r.metric_key]) {
        g[r.metric_key] = {
          label: r.metric_label,
          unit: r.unit,
          low: r.low,
          high: r.high,
          points: [],
        };
      }
      g[r.metric_key].points.push({
        t: new Date(r.collected_at).toLocaleString("en-IN",
          { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }),
        v: r.value_numeric,
      });
    });
    // Chronological order for chart.
    Object.values(g).forEach((m) => m.points.reverse());
    return g;
  }, [rows]);

  const keys = Object.keys(grouped);
  if (keys.length === 0) {
    return (
      <div className="card-flat p-8 text-center text-sm"
        style={{ color: "var(--ink-3)" }}>
        No numeric lab values to plot yet.
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
      {keys.map((k) => {
        const m = grouped[k];
        return (
          <div key={k} className="card-flat p-4" data-testid={`labs-trend-${k}`}>
            <div className="flex items-baseline justify-between mb-2">
              <div className="font-medium">{m.label}</div>
              <div className="text-[11px]" style={{ color: "var(--ink-3)" }}>
                {m.low != null && m.high != null
                  ? `reference ${m.low}–${m.high}${m.unit ? " " + m.unit : ""}`
                  : m.unit || ""}
              </div>
            </div>
            <div style={{ height: 180 }}>
              <ResponsiveContainer>
                <LineChart data={m.points}>
                  <XAxis dataKey="t" tick={{ fontSize: 10, fill: "#8A9496" }}
                    stroke="#E5E5E0" />
                  <YAxis tick={{ fontSize: 10, fill: "#8A9496" }} stroke="#E5E5E0" />
                  {m.low != null && m.high != null && (
                    <ReferenceArea y1={m.low} y2={m.high} fill="#05966910" />
                  )}
                  {m.low != null && (
                    <ReferenceLine y={m.low} stroke="#cbd5e0" strokeDasharray="3 3" />
                  )}
                  {m.high != null && (
                    <ReferenceLine y={m.high} stroke="#cbd5e0" strokeDasharray="3 3" />
                  )}
                  <Tooltip contentStyle={{ fontSize: 11, borderRadius: 6 }} />
                  <Line type="monotone" dataKey="v" stroke="#0B3B40"
                    strokeWidth={2} dot={{ r: 2 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function NewPanelDialog({ modality, catalog, patientId, onClose, onSaved }) {
  const panels = useMemo(() => {
    const wanted = modality === "cardiac" ? ["cardiac"] : ["blood"];
    return Object.entries(catalog)
      .filter(([, v]) => wanted.includes(v.category))
      .map(([k, v]) => ({ key: k, ...v }));
  }, [catalog, modality]);

  const [panelKey, setPanelKey] = useState(panels[0]?.key || "");
  useEffect(() => {
    if (!panelKey && panels.length) setPanelKey(panels[0].key);
  }, [panels, panelKey]);

  const panel = panels.find((p) => p.key === panelKey);
  const [values, setValues] = useState({});
  const [specimen, setSpecimen] = useState("");
  const [collectedAt, setCollectedAt] = useState(() => {
    const d = new Date();
    d.setSeconds(0, 0);
    // datetime-local format
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
  });
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);

  // Reset values when switching panel.
  useEffect(() => { setValues({}); }, [panelKey]);

  if (!panel) return null;

  const submit = async () => {
    const metrics = Object.entries(values)
      .filter(([, v]) => (v ?? "").toString().trim() !== "")
      .map(([key, value]) => ({ key, value: String(value).trim() }));

    if (metrics.length === 0) {
      toast.error("Enter at least one value");
      return;
    }

    setSaving(true);
    try {
      await api.post("/labs", {
        patient_id: patientId,
        panel: panelKey,
        collected_at: new Date(collectedAt).toISOString(),
        specimen: specimen.trim(),
        note: note.trim(),
        metrics,
      });
      toast.success(`${panel.panel} saved`);
      onSaved();
    } catch (e) {
      toast.error(formatApiError(e?.response?.data?.detail) || "Failed to save");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center p-4 overflow-y-auto"
      style={{ background: "rgba(11,59,64,0.35)", backdropFilter: "blur(4px)" }}
      onClick={onClose}
      data-testid="labs-new-panel-dialog">
      <div
        className="w-full max-w-2xl mt-12 rounded-lg shadow-xl"
        style={{ background: "var(--surface)", border: "1px solid var(--border)" }}
        onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 py-3 border-b"
          style={{ borderColor: "var(--border)" }}>
          <div>
            <div className="text-[11px] uppercase tracking-wider"
              style={{ color: "var(--ink-3)" }}>
              New {modality === "cardiac" ? "cardiac" : "blood"} panel
            </div>
            <div className="text-lg font-semibold">Enter lab results</div>
          </div>
          <button onClick={onClose} data-testid="labs-dialog-close"
            className="p-1 rounded hover:opacity-70">
            <X size={18} />
          </button>
        </div>

        <div className="px-5 py-4 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <Field label="Panel">
              <select value={panelKey} onChange={(e) => setPanelKey(e.target.value)}
                data-testid="labs-dialog-panel"
                className="w-full px-3 py-2 rounded-md text-sm"
                style={{ background: "var(--surface-2)", border: "1px solid var(--border)" }}>
                {panels.map((p) => (
                  <option key={p.key} value={p.key}>{p.label}</option>
                ))}
              </select>
            </Field>
            <Field label="Collected at">
              <input type="datetime-local" value={collectedAt}
                onChange={(e) => setCollectedAt(e.target.value)}
                data-testid="labs-dialog-collected"
                className="w-full px-3 py-2 rounded-md text-sm"
                style={{ background: "var(--surface-2)", border: "1px solid var(--border)" }} />
            </Field>
            <Field label="Specimen (optional)">
              <input value={specimen} onChange={(e) => setSpecimen(e.target.value)}
                placeholder="serum / plasma / urine / arterial"
                data-testid="labs-dialog-specimen"
                className="w-full px-3 py-2 rounded-md text-sm"
                style={{ background: "var(--surface-2)", border: "1px solid var(--border)" }} />
            </Field>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {Object.entries(panel.metrics).map(([mk, md]) => (
              <div key={mk}
                className="flex items-center gap-2 px-3 py-2 rounded-md"
                style={{ background: "var(--surface-2)", border: "1px solid var(--border)" }}>
                <div className="flex-1 min-w-0">
                  <div className="text-sm font-medium truncate">{md.label}</div>
                  <div className="text-[10px] font-mono" style={{ color: "var(--ink-3)" }}>
                    {md.low != null && md.high != null
                      ? `${md.low}–${md.high}${md.unit ? " " + md.unit : ""}`
                      : md.unit || ""}
                  </div>
                </div>
                <input
                  type="text"
                  inputMode="decimal"
                  value={values[mk] ?? ""}
                  onChange={(e) => setValues((v) => ({ ...v, [mk]: e.target.value }))}
                  placeholder="—"
                  data-testid={`labs-dialog-input-${mk}`}
                  className="w-24 px-2 py-1 rounded text-sm font-mono text-right"
                  style={{ background: "var(--surface)", border: "1px solid var(--border)" }}
                />
              </div>
            ))}
          </div>

          <Field label="Note (optional)">
            <textarea value={note} onChange={(e) => setNote(e.target.value)}
              rows={2} placeholder="e.g. repeat in 6h"
              data-testid="labs-dialog-note"
              className="w-full px-3 py-2 rounded-md text-sm"
              style={{ background: "var(--surface-2)", border: "1px solid var(--border)" }} />
          </Field>
        </div>

        <div className="flex items-center justify-end gap-2 px-5 py-3 border-t"
          style={{ borderColor: "var(--border)" }}>
          <button onClick={onClose}
            data-testid="labs-dialog-cancel"
            className="px-4 py-1.5 rounded-md text-sm"
            style={{ background: "transparent", color: "var(--ink-2)",
                     border: "1px solid var(--border)" }}>
            Cancel
          </button>
          <button onClick={submit} disabled={saving}
            data-testid="labs-dialog-save"
            className="px-4 py-1.5 rounded-md text-sm font-medium disabled:opacity-60"
            style={{ background: "var(--primary)", color: "var(--inverse)",
                     border: "1px solid var(--primary)" }}>
            {saving ? "Saving…" : "Save panel"}
          </button>
        </div>
      </div>
    </div>
  );
}

function Field({ label, children }) {
  return (
    <label className="block">
      <div className="text-[11px] uppercase tracking-wider mb-1"
        style={{ color: "var(--ink-3)" }}>
        {label}
      </div>
      {children}
    </label>
  );
}

function Th({ children }) {
  return <th className="px-4 py-2 text-[11px] uppercase tracking-wider font-medium">{children}</th>;
}
function Td({ children }) {
  return <td className="px-4 py-2.5 align-top">{children}</td>;
}
