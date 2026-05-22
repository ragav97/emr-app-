import React, { useCallback, useEffect, useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Heartbeat, ChartLine, List, Plus, X, Trash, Pulse, CaretDoubleLeft,
  CaretDoubleRight, PencilSimple,
} from "@phosphor-icons/react";
import {
  LineChart, Line, XAxis, YAxis, ResponsiveContainer, ReferenceArea, Tooltip,
} from "recharts";
import { api } from "../../../lib/api";
import { formatStamp } from "../EntryStampFooter";
import { LAB_METRICS, gradeMetric } from "../labGrading";
import { usePatientContext } from "./PatientContext";

/**
 * VitalsSidebar — right-side drawer. Toggle num/graph view, 7-day trend charts,
 * and dynamic metrics rendering that persists to /api/dynamic/*.
 */
export default function VitalsSidebar({ patientId, open, onToggle }) {
  const [view, setView] = useState("numerical"); // numerical | graph
  const [vitals, setVitals] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [records, setRecords] = useState([]);
  const [showBuilder, setShowBuilder] = useState(false);
  const [builderPrefill, setBuilderPrefill] = useState(null);
  const [recordFor, setRecordFor] = useState(null);
  const { consumePrefill } = usePatientContext();

  // If AI intent `add_custom_metric` landed, pop the builder pre-filled.
  useEffect(() => {
    const p = consumePrefill("add_custom_metric");
    if (p) {
      setBuilderPrefill(p);
      setShowBuilder(true);
    }
  }, [consumePrefill, open]);

  const reload = useCallback(async () => {
    const [v, t, r] = await Promise.all([
      api.get(`/vitals/${patientId}`).catch(() => ({ data: [] })),
      api.get("/dynamic/templates?kind=vitals_metric").catch(() => ({ data: [] })),
      api.get(`/dynamic/records/patient/${patientId}?kind=vitals_metric&days_back=30`).catch(() => ({ data: { records: [] } })),
    ]);
    setVitals(v.data || []);
    setTemplates(t.data || []);
    setRecords(r.data?.records || []);
  }, [patientId]);

  useEffect(() => { if (patientId) reload(); }, [patientId, reload]);

  const latest = vitals[vitals.length - 1] || {};
  const recordsByTemplate = useMemo(() => {
    const out = {};
    records.forEach((r) => {
      out[r.template_id] = out[r.template_id] || [];
      out[r.template_id].push(r);
    });
    return out;
  }, [records]);

  if (!open) {
    return (
      <button
        onClick={onToggle}
        className="fixed right-0 top-1/2 -translate-y-1/2 z-30 p-2 rounded-l-md border-t border-b border-l shadow-md"
        style={{ background: "var(--bg)", borderColor: "var(--border)" }}
        data-testid="vitals-sidebar-open"
        title="Open vitals sidebar"
      >
        <CaretDoubleLeft size={14} />
        <Heartbeat size={14} weight="fill" style={{ color: "var(--primary)" }} />
      </button>
    );
  }

  return (
    <motion.aside
      initial={{ x: 360, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      exit={{ x: 360, opacity: 0 }}
      className="fixed right-0 top-[64px] bottom-0 z-30 w-[360px] border-l flex flex-col overflow-hidden"
      style={{ background: "var(--bg)", borderColor: "var(--border)" }}
      data-testid="vitals-sidebar"
    >
      <div className="px-4 py-3 border-b flex items-center justify-between" style={{ borderColor: "var(--border)" }}>
        <div className="flex items-center gap-2">
          <Heartbeat size={16} weight="fill" style={{ color: "var(--primary)" }} />
          <div className="font-medium">Vitals</div>
        </div>
        <div className="flex items-center gap-1">
          <ToggleBtn active={view === "numerical"} onClick={() => setView("numerical")}
            icon={List} label="Num" testid="vitals-view-num" />
          <ToggleBtn active={view === "graph"} onClick={() => setView("graph")}
            icon={ChartLine} label="Graph" testid="vitals-view-graph" />
          <button onClick={onToggle} className="btn-ghost p-1.5 ml-1" data-testid="vitals-sidebar-close">
            <CaretDoubleRight size={12} />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {/* Standard metrics */}
        {Object.keys(LAB_METRICS).map((k) => (
          <MetricBlock
            key={k} metricKey={k}
            def={LAB_METRICS[k]}
            latest={latest[k]}
            latestAt={latest.timestamp}
            history={vitals}
            view={view}
          />
        ))}

        {/* Custom metrics section */}
        <div
          className="pt-3 mt-3 border-t flex items-center justify-between"
          style={{ borderColor: "var(--border)" }}
        >
          <div className="label-micro">Custom metrics</div>
          <button
            onClick={() => setShowBuilder(true)}
            className="btn-ghost text-[11px]"
            data-testid="custom-metric-add-btn"
          >
            <Plus size={11} weight="bold" /> Add custom metric
          </button>
        </div>

        {templates.length === 0 ? (
          <div className="text-[11px] italic" style={{ color: "var(--ink-3)" }}>
            No dynamic metrics yet. Tap "Add metric" to create one from the admin panel.
          </div>
        ) : (
          templates.map((t) => (
            <DynamicMetricBlock
              key={t.id} template={t} records={recordsByTemplate[t.id] || []}
              view={view}
              onRecord={() => setRecordFor(t)}
              onDelete={async () => {
                if (!window.confirm(`Delete "${t.name}" template?`)) return;
                try {
                  await api.delete(`/dynamic/templates/${t.id}`);
                  reload();
                } catch (e) { alert(e?.response?.data?.detail || "Delete failed"); }
              }}
            />
          ))
        )}
      </div>

      {showBuilder && (
        <CustomMetricBuilder
          prefill={builderPrefill}
          onClose={() => { setShowBuilder(false); setBuilderPrefill(null); }}
          onCreated={() => { setShowBuilder(false); setBuilderPrefill(null); reload(); }}
        />
      )}
      {recordFor && (
        <RecordValueModal
          template={recordFor} patientId={patientId}
          onClose={() => setRecordFor(null)}
          onSaved={() => { setRecordFor(null); reload(); }}
        />
      )}
    </motion.aside>
  );
}

function ToggleBtn({ active, onClick, icon: Icon, label, testid }) {
  return (
    <button
      onClick={onClick} data-testid={testid}
      className="px-2 py-1 rounded-md text-[11px] font-medium flex items-center gap-1 transition"
      style={{
        background: active ? "var(--primary)" : "transparent",
        color: active ? "var(--inverse)" : "var(--ink-2)",
        border: `1px solid ${active ? "var(--primary)" : "var(--border)"}`,
      }}
    >
      <Icon size={11} weight="fill" /> {label}
    </button>
  );
}

function MetricBlock({ metricKey, def, latest, latestAt, history, view }) {
  const grade = gradeMetric(metricKey, latest);
  const trend = useMemo(() => {
    const now = Date.now();
    const since = now - 7 * 24 * 60 * 60 * 1000;
    return (history || [])
      .filter((h) => h[metricKey] != null && new Date(h.timestamp).getTime() >= since)
      .map((h) => ({
        t: new Date(h.timestamp).toLocaleString("en-IN", { day: "2-digit", hour: "2-digit" }),
        v: h[metricKey],
      }));
  }, [history, metricKey]);

  return (
    <div
      className="p-3 rounded-md"
      style={{ background: "var(--surface-2)" }}
      data-testid={`vital-block-${metricKey}`}
    >
      <div className="flex items-start justify-between">
        <div>
          <div className="text-[10px] uppercase tracking-wider font-medium" style={{ color: "var(--ink-3)" }}>
            {def.label}
          </div>
          <div className="flex items-baseline gap-1 mt-0.5">
            <span className="font-mono text-2xl" style={{ color: grade.color }}>
              {latest ?? "—"}
            </span>
            <span className="text-[11px]" style={{ color: "var(--ink-3)" }}>{def.unit}</span>
          </div>
        </div>
        <span
          className="px-1.5 py-0.5 rounded text-[10px] font-medium"
          style={{ color: grade.color, background: `${grade.color}18` }}
        >
          {grade.label}
        </span>
      </div>
      {latestAt && (
        <div className="text-[10px] mt-1" style={{ color: "var(--ink-3)" }}>
          {formatStamp(latestAt)} · ref {def.low}–{def.high}
        </div>
      )}
      {view === "graph" && trend.length > 1 && (
        <div style={{ height: 70 }} className="mt-2">
          <ResponsiveContainer>
            <LineChart data={trend}>
              <XAxis dataKey="t" hide />
              <YAxis hide domain={["auto", "auto"]} />
              <ReferenceArea y1={def.low} y2={def.high} fill="#05966910" />
              <Tooltip contentStyle={{ fontSize: 10, borderRadius: 6, padding: 4 }} />
              <Line type="monotone" dataKey="v" stroke={grade.color} strokeWidth={1.5} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

function DynamicMetricBlock({ template, records, view, onRecord, onDelete }) {
  const latest = records[records.length - 1];
  
  // Extract numeric values from the flexible data object for graphing
  const trend = useMemo(() => {
    const since = Date.now() - 7 * 24 * 60 * 60 * 1000;
    // For numeric metrics, try to extract the first numeric field
    return records
      .filter((r) => new Date(r.recorded_at).getTime() >= since)
      .map((r) => {
        let numValue = null;
        // Try to find first numeric value in the data object
        Object.values(r.data || {}).forEach((v) => {
          if (numValue === null && typeof v === 'number') {
            numValue = v;
          }
        });
        return {
          t: new Date(r.recorded_at).toLocaleString("en-IN", { day: "2-digit", hour: "2-digit" }),
          v: numValue,
        };
      })
      .filter((p) => p.v !== null);
  }, [records]);

  return (
    <div className="p-3 rounded-md" style={{ background: "var(--surface-2)" }} data-testid={`dynamic-metric-${template.id}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="flex-1 min-w-0">
          <div className="text-[10px] uppercase tracking-wider font-medium flex items-center gap-1"
            style={{ color: "var(--ink-3)" }}>
            <Pulse size={9} weight="fill" style={{ color: "var(--primary)" }} />
            {template.name}
          </div>
          <div className="text-[12px] mt-1" style={{ color: "var(--ink)" }}>
            {latest ? JSON.stringify(latest.data, null, 0).substring(0, 50) + '...' : "No records"}
          </div>
          {latest && (
            <div className="text-[10px] mt-0.5" style={{ color: "var(--ink-3)" }}>
              {formatStamp(latest.recorded_at)} · by {latest.recorded_by_name}
            </div>
          )}
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <button onClick={onRecord} className="btn-ghost p-1" title="Record value"
            data-testid={`dynamic-metric-record-${template.id}`}>
            <PencilSimple size={11} />
          </button>
          <button onClick={onDelete} className="btn-ghost p-1" title="Delete template"
            data-testid={`dynamic-metric-delete-${template.id}`}>
            <Trash size={11} />
          </button>
        </div>
      </div>
      {view === "graph" && trend.length > 1 && (
        <div style={{ height: 60 }} className="mt-2">
          <ResponsiveContainer>
            <LineChart data={trend}>
              <XAxis dataKey="t" hide />
              <YAxis hide domain={["auto", "auto"]} />
              <Tooltip contentStyle={{ fontSize: 10, borderRadius: 6, padding: 4 }} />
              <Line type="monotone" dataKey="v" stroke="var(--primary)" strokeWidth={1.5} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

function CustomMetricBuilder({ onClose, onCreated, prefill }) {
  const [f, setF] = useState(() => ({
    name: prefill?.name || "",
    kind: "vitals_metric",
    specialty_tags: prefill?.specialty_tags || [],
    fields: prefill?.fields || [
      {
        field_id: "value_1",
        label: "Value",
        type: "number",
        required: true,
      }
    ],
  }));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  
  const save = async () => {
    if (!f.name.trim()) { setErr("Name is required."); return; }
    if (f.fields.length === 0) { setErr("Add at least one field."); return; }
    setBusy(true); setErr("");
    try {
      await api.post("/dynamic/templates", f);
      onCreated();
    } catch (e) {
      setErr(e?.response?.data?.detail || "Failed to create");
    } finally { setBusy(false); }
  };
  
  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" onClick={onClose}>
      <div className="card-flat max-w-sm w-full p-5 space-y-3" onClick={(e) => e.stopPropagation()}
        data-testid="custom-metric-builder">
        <div className="flex items-center justify-between">
          <div className="text-lg" style={{ fontFamily: "Instrument Serif" }}>New metric template</div>
          <button onClick={onClose} className="btn-ghost p-1"><X size={14} /></button>
        </div>
        <div>
          <label className="label-micro">Name *</label>
          <input className="input-field" placeholder="e.g. Pain Score"
            value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })}
            data-testid="cm-builder-name" />
        </div>
        <div>
          <label className="label-micro">Specialties (optional)</label>
          <input className="input-field" placeholder="e.g. ICU, Cardiology"
            value={f.specialty_tags.join(", ")}
            onChange={(e) => setF({ ...f, specialty_tags: e.target.value.split(",").map(s => s.trim()).filter(Boolean) })}
            data-testid="cm-builder-tags" />
        </div>
        {err && <div className="text-xs" style={{ color: "var(--critical)" }}>{err}</div>}
        <div className="flex justify-end gap-2">
          <button onClick={onClose} className="btn-secondary">Cancel</button>
          <button onClick={save} disabled={busy || !f.name.trim()}
            className="btn-primary disabled:opacity-50"
            data-testid="cm-builder-save">
            {busy ? "Creating…" : "Create template"}
          </button>
        </div>
        <div className="text-[10px] text-gray-500 italic">
          Manage fields from the Template Manager admin panel.
        </div>
      </div>
    </div>
  );
}

function RecordValueModal({ template, patientId, onClose, onSaved }) {
  const [formData, setFormData] = useState(() => {
    const initial = {};
    template.fields?.forEach(f => {
      if (f.type === 'multiselect') {
        initial[f.field_id] = [];
      } else if (f.type === 'boolean') {
        initial[f.field_id] = false;
      } else {
        initial[f.field_id] = '';
      }
    });
    return initial;
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const save = async () => {
    // Validate required fields
    const missing = template.fields?.filter((f) => {
      if (!f.required) return false;
      const val = formData[f.field_id];
      return (
        val === undefined ||
        val === null ||
        (typeof val === 'string' && val.trim() === '') ||
        (Array.isArray(val) && val.length === 0)
      );
    });
    if (missing?.length > 0) {
      setErr(`Missing required: ${missing.map(f => f.label).join(', ')}`);
      return;
    }
    setBusy(true);
    try {
      await api.post("/dynamic/records", {
        patient_id: patientId,
        template_id: template.id,
        data: formData,
      });
      onSaved();
    } catch (e) {
      setErr(e?.response?.data?.detail || "Failed to save");
    } finally {
      setBusy(false);
    }
  };

  const handleChange = (fieldId, value) => {
    setFormData(prev => ({ ...prev, [fieldId]: value }));
  };

  const renderField = (field) => {
    const value = field.type === 'boolean'
      ? Boolean(formData[field.field_id])
      : formData[field.field_id] ?? '';
    const fKey = `f_${field.field_id}`;

    switch (field.type) {
      case 'number':
        return (
          <div key={fKey}>
            <label className="label-micro">{field.label}{field.required ? ' *' : ''}</label>
            <input type="number" step="0.1" className="input-field"
              value={value} onChange={(e) => handleChange(field.field_id, e.target.value)}
              placeholder={field.label} />
          </div>
        );
      case 'text':
        return (
          <div key={fKey}>
            <label className="label-micro">{field.label}{field.required ? ' *' : ''}</label>
            <input type="text" className="input-field"
              value={value} onChange={(e) => handleChange(field.field_id, e.target.value)}
              placeholder={field.label} />
          </div>
        );
      case 'textarea':
        return (
          <div key={fKey}>
            <label className="label-micro">{field.label}{field.required ? ' *' : ''}</label>
            <textarea className="input-field" rows={2}
              value={value} onChange={(e) => handleChange(field.field_id, e.target.value)}
              placeholder={field.label} />
          </div>
        );
      case 'select':
        return (
          <div key={fKey}>
            <label className="label-micro">{field.label}{field.required ? ' *' : ''}</label>
            <select className="input-field"
              value={value} onChange={(e) => handleChange(field.field_id, e.target.value)}>
              <option value="">— Select —</option>
              {field.options?.map(o => <option key={o} value={o}>{o}</option>)}
            </select>
          </div>
        );
      case 'boolean':
        return (
          <label key={fKey} className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={Boolean(value)}
              onChange={(e) => handleChange(field.field_id, e.target.checked)} />
            {field.label}
          </label>
        );
      default:
        return null;
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" onClick={onClose}>
      <div className="card-flat max-w-sm w-full p-5 space-y-3 max-h-[80vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}
        data-testid="dynamic-record-modal">
        <div className="flex items-center justify-between">
          <div>
            <div className="label-micro">Record</div>
            <div className="text-lg" style={{ fontFamily: "Instrument Serif" }}>{template.name}</div>
          </div>
          <button onClick={onClose} className="btn-ghost p-1"><X size={14} /></button>
        </div>
        <div className="space-y-3">
          {template.fields?.map(renderField)}
        </div>
        {err && <div className="text-xs" style={{ color: "var(--critical)" }}>{err}</div>}
        <div className="flex justify-end gap-2 pt-2">
          <button onClick={onClose} className="btn-secondary">Cancel</button>
          <button onClick={save} disabled={busy} className="btn-primary disabled:opacity-50"
            data-testid="dynamic-record-save">
            {busy ? 'Saving…' : 'Save Record'}
          </button>
        </div>
      </div>
    </div>
  );
}
