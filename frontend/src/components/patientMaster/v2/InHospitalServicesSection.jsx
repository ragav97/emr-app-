import React, { useCallback, useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Syringe, FirstAidKit, MagnifyingGlass, Bed, Drop, DotsThreeOutline,
  CalendarBlank, X, Plus, PencilSimple, Trash, CheckCircle, Clock,
  XCircle, Stamp,
} from "@phosphor-icons/react";
import { api } from "../../../lib/api";
import { formatStamp } from "../EntryStampFooter";
import { derivePatientLock } from "./lockState";

const SERVICE_TYPES = [
  { id: "ot_surgery",   label: "OT / Surgery",          icon: Syringe,         color: "#dc2626" },
  { id: "intervention", label: "Intervention",          icon: FirstAidKit,     color: "#7c3aed" },
  { id: "diagnostic",   label: "Diagnostic Procedure",  icon: MagnifyingGlass, color: "#2563eb" },
  { id: "icu_transfer", label: "ICU Transfer / Step",   icon: Bed,             color: "#D97706" },
  { id: "transfusion",  label: "Blood Transfusion",     icon: Drop,            color: "#059669" },
  { id: "other",        label: "Other",                 icon: DotsThreeOutline, color: "#6b7280" },
];

const DIAGNOSTIC_PRESETS = [
  "FNAC", "Biopsy", "USG-guided Biopsy", "CT-guided Biopsy",
  "Lumbar Puncture", "Endoscopy", "Colonoscopy", "Bronchoscopy",
  "Bone Marrow Aspirate", "Pleural Tap", "Ascitic Tap",
];

const STATUS_META = {
  scheduled:   { color: "#2563eb", icon: Clock,       label: "Scheduled" },
  in_progress: { color: "#D97706", icon: Clock,       label: "In Progress" },
  completed:   { color: "#059669", icon: CheckCircle, label: "Completed" },
  cancelled:   { color: "#6b7280", icon: XCircle,     label: "Cancelled" },
};

/**
 * <InHospitalServicesSection /> — lives inside Overview tab.
 * Tracks OT appointments, interventions, diagnostic procedures that should
 * appear in the discharge summary's "Important Events" section.
 */
export default function InHospitalServicesSection({ patient, onRefresh }) {
  const lock = derivePatientLock(patient);
  const [services, setServices] = useState([]);
  const [editing, setEditing] = useState(null); // service object or "new"

  const reload = useCallback(async () => {
    try {
      const r = await api.get(`/in-hospital-services/patient/${patient.id}`);
      setServices(r.data || []);
    } catch (e) {
      console.warn("[InHospitalServices] fetch failed:", e);
    }
  }, [patient.id]);
  useEffect(() => { reload(); }, [reload]);

  const onSaved = () => { setEditing(null); reload(); onRefresh && onRefresh(); };

  return (
    <div className="card-flat overflow-hidden" data-testid="in-hospital-services">
      <div className="px-5 py-3 border-b flex items-center justify-between"
        style={{ borderColor: "var(--border)" }}>
        <div className="flex items-center gap-2">
          <FirstAidKit size={18} weight="duotone" style={{ color: "var(--primary)" }} />
          <div>
            <div className="label-micro">In-Hospital Services</div>
            <div className="text-[11px]" style={{ color: "var(--ink-3)" }}>
              OT · Interventions · Diagnostic procedures · ICU transfers — highlighted in discharge summary.
            </div>
          </div>
        </div>
        {lock.canEdit && (
          <button onClick={() => setEditing("new")} className="btn-primary text-xs"
            data-testid="ihs-add-btn">
            <Plus size={12} /> Schedule service
          </button>
        )}
      </div>

      <div className="px-5 py-3">
        {services.length === 0 ? (
          <div className="text-sm italic py-6 text-center" style={{ color: "var(--ink-3)" }}>
            No in-hospital services scheduled yet.
          </div>
        ) : (
          <div className="space-y-2">
            {services.map((s) => (
              <ServiceRow key={s.id} service={s} canEdit={lock.canEdit}
                onEdit={() => setEditing(s)}
                onDelete={async () => {
                  if (!window.confirm(`Delete "${s.title}"?`)) return;
                  await api.delete(`/in-hospital-services/${s.id}`);
                  reload();
                }}
                onQuickStatus={async (status) => {
                  await api.patch(`/in-hospital-services/${s.id}`, { status });
                  reload();
                }} />
            ))}
          </div>
        )}
      </div>

      <AnimatePresence>
        {editing && (
          <ServiceEditorModal
            patient={patient}
            service={editing === "new" ? null : editing}
            onClose={() => setEditing(null)}
            onSaved={onSaved}
          />
        )}
      </AnimatePresence>
    </div>
  );
}

function ServiceRow({ service, canEdit, onEdit, onDelete, onQuickStatus }) {
  const type = SERVICE_TYPES.find((t) => t.id === service.service_type) || SERVICE_TYPES[5];
  const Icon = type.icon;
  const statusMeta = STATUS_META[service.status] || STATUS_META.scheduled;
  const StatusIcon = statusMeta.icon;

  return (
    <div className="flex items-start gap-3 p-3 rounded-md"
      style={{ background: "var(--surface-2)", border: "1px solid var(--border)" }}
      data-testid={`ihs-row-${service.id}`}>
      <div className="w-8 h-8 rounded-md flex items-center justify-center shrink-0"
        style={{ background: `${type.color}18`, color: type.color }}>
        <Icon size={14} weight="fill" />
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <div className="font-medium text-sm">{service.title}</div>
          {service.category && (
            <span className="chip text-[10px]">{service.category}</span>
          )}
          <span className="chip text-[10px]"
            style={{ background: `${statusMeta.color}18`, color: statusMeta.color,
                     border: `1px solid ${statusMeta.color}40` }}>
            <StatusIcon size={9} weight="fill" /> {statusMeta.label}
          </span>
          {service.highlight && (
            <span className="chip text-[10px]"
              style={{ background: "rgba(217,119,6,0.1)", color: "#a16207" }}
              title="Will appear in discharge summary 'Important Events'">
              ★ in summary
            </span>
          )}
        </div>
        <div className="text-[11px] mt-0.5" style={{ color: "var(--ink-3)" }}>
          {service.scheduled_at && (
            <>
              <CalendarBlank size={10} className="inline mr-0.5" />
              {formatStamp(service.scheduled_at)}
            </>
          )}
          {service.location && <> · {service.location}</>}
          {service.doctor_name && <> · {service.doctor_name}</>}
          {service.department && <> · {service.department}</>}
        </div>
        {service.notes && (
          <div className="text-[12px] mt-1" style={{ color: "var(--ink-2)" }}>
            {service.notes}
          </div>
        )}
        {service.result && (
          <div className="mt-1.5 text-[12px] p-1.5 rounded"
            style={{ background: "rgba(5,150,105,0.08)", color: "var(--ink)",
                     border: "1px solid rgba(5,150,105,0.3)" }}>
            <strong>Result:</strong> {service.result}
          </div>
        )}
      </div>
      {canEdit && (
        <div className="flex flex-col items-end gap-1 shrink-0">
          <div className="flex gap-1">
            <button onClick={onEdit} className="btn-ghost p-1" title="Edit"
              data-testid={`ihs-edit-${service.id}`}>
              <PencilSimple size={11} />
            </button>
            <button onClick={onDelete} className="btn-ghost p-1" title="Delete"
              data-testid={`ihs-delete-${service.id}`}>
              <Trash size={11} />
            </button>
          </div>
          {service.status !== "completed" && (
            <button
              onClick={() => onQuickStatus("completed")}
              className="text-[10px] px-2 py-0.5 rounded"
              style={{ background: "rgba(5,150,105,0.12)", color: "#059669" }}
              data-testid={`ihs-complete-${service.id}`}
            >
              Mark completed
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function ServiceEditorModal({ patient, service, onClose, onSaved }) {
  const [f, setF] = useState(() => service ? {
    ...service,
  } : {
    service_type: "diagnostic", title: "", category: "",
    scheduled_at: "", location: "", doctor_name: "", department: "",
    notes: "", highlight: true, status: "scheduled", result: "",
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const isEdit = !!service;

  const save = async () => {
    if (!f.title.trim()) { setErr("Title is required."); return; }
    setBusy(true); setErr("");
    try {
      if (isEdit) {
        const payload = {};
        for (const k of ["status", "result", "notes", "scheduled_at", "highlight", "location"]) {
          if (f[k] !== service[k]) payload[k] = f[k];
        }
        await api.patch(`/in-hospital-services/${service.id}`, payload);
      } else {
        await api.post("/in-hospital-services", {
          patient_id: patient.id,
          service_type: f.service_type,
          title: f.title,
          category: f.category || null,
          scheduled_at: f.scheduled_at || null,
          location: f.location || null,
          doctor_name: f.doctor_name || null,
          department: f.department || null,
          notes: f.notes || "",
          highlight: !!f.highlight,
          status: f.status || "scheduled",
        });
      }
      onSaved();
    } catch (e) {
      setErr(e?.response?.data?.detail || "Save failed");
    } finally { setBusy(false); }
  };

  const showPresets = f.service_type === "diagnostic";

  return (
    <motion.div
      className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4"
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
      onClick={() => !busy && onClose()}
    >
      <motion.div
        className="card-flat max-w-lg w-full p-5 space-y-3 max-h-[92vh] overflow-y-auto"
        initial={{ y: 12, scale: 0.95 }} animate={{ y: 0, scale: 1 }}
        onClick={(e) => e.stopPropagation()}
        data-testid="ihs-editor-modal"
      >
        <div className="flex items-center justify-between">
          <div>
            <div className="label-micro">In-Hospital Service</div>
            <div className="text-lg" style={{ fontFamily: "Instrument Serif" }}>
              {isEdit ? "Edit service" : "Schedule service"}
            </div>
          </div>
          <button onClick={onClose} className="btn-ghost p-1"><X size={14} /></button>
        </div>

        {!isEdit && (
          <div>
            <label className="label-micro">Service Type *</label>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-1.5">
              {SERVICE_TYPES.map((t) => {
                const Icon = t.icon;
                const on = f.service_type === t.id;
                return (
                  <button key={t.id}
                    onClick={() => setF({ ...f, service_type: t.id, category: "" })}
                    data-testid={`ihs-type-${t.id}`}
                    className="px-2 py-2 rounded text-[11px] flex items-center gap-1.5 transition"
                    style={{
                      background: on ? t.color : "transparent",
                      color: on ? "white" : "var(--ink)",
                      border: `1px solid ${on ? t.color : "var(--border)"}`,
                    }}>
                    <Icon size={12} weight={on ? "fill" : "regular"} />
                    {t.label}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <Field label="Title *" value={f.title}
          onChange={(v) => setF({ ...f, title: v })}
          placeholder={showPresets ? "e.g. USG-guided biopsy of neck node" : "e.g. VP shunt insertion"}
          testid="ihs-field-title" />

        {showPresets && (
          <div>
            <label className="label-micro">Quick preset</label>
            <div className="flex flex-wrap gap-1">
              {DIAGNOSTIC_PRESETS.map((p) => (
                <button key={p} onClick={() => setF({ ...f, category: p })}
                  className="chip text-[10px]"
                  style={f.category === p
                    ? { background: "var(--primary)", color: "var(--inverse)", borderColor: "var(--primary)" }
                    : {}}
                  data-testid={`ihs-preset-${p}`}>
                  {p}
                </button>
              ))}
            </div>
          </div>
        )}

        {!showPresets && (
          <Field label="Category / Sub-type" value={f.category || ""}
            onChange={(v) => setF({ ...f, category: v })}
            placeholder="e.g. OT Room 3 · Elective" />
        )}

        <div className="grid grid-cols-2 gap-2">
          <Field label="Scheduled at" type="datetime-local"
            value={(f.scheduled_at || "").slice(0, 16)}
            onChange={(v) => setF({ ...f, scheduled_at: v ? new Date(v).toISOString() : null })}
            testid="ihs-field-sched" />
          <Field label="Location" value={f.location || ""}
            onChange={(v) => setF({ ...f, location: v })}
            placeholder="OT 3 / Radiology" />
        </div>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Doctor" value={f.doctor_name || ""}
            onChange={(v) => setF({ ...f, doctor_name: v })}
            placeholder="Dr. Name" />
          <Field label="Department" value={f.department || ""}
            onChange={(v) => setF({ ...f, department: v })}
            placeholder="Neurosurgery" />
        </div>

        <div>
          <label className="label-micro">Notes</label>
          <textarea rows={2} className="input-field text-sm"
            value={f.notes || ""} onChange={(e) => setF({ ...f, notes: e.target.value })}
            data-testid="ihs-field-notes" />
        </div>

        {isEdit && (
          <>
            <div>
              <label className="label-micro">Status</label>
              <select className="input-field" value={f.status}
                onChange={(e) => setF({ ...f, status: e.target.value })}
                data-testid="ihs-field-status">
                {Object.entries(STATUS_META).map(([k, v]) => (
                  <option key={k} value={k}>{v.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label-micro">Result / Report</label>
              <textarea rows={2} className="input-field text-sm"
                placeholder="Brief outcome or report summary"
                value={f.result || ""}
                onChange={(e) => setF({ ...f, result: e.target.value })}
                data-testid="ihs-field-result" />
            </div>
          </>
        )}

        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={!!f.highlight}
            onChange={(e) => setF({ ...f, highlight: e.target.checked })}
            data-testid="ihs-field-highlight" />
          Include in discharge summary's "Important Events"
        </label>

        {err && <div className="text-xs" style={{ color: "var(--critical)" }}>{err}</div>}

        <div className="flex justify-end gap-2 pt-2">
          <button onClick={onClose} className="btn-secondary">Cancel</button>
          <button onClick={save} disabled={busy || !f.title.trim()}
            className="btn-primary disabled:opacity-50" data-testid="ihs-save">
            <Stamp size={12} weight="fill" /> {busy ? "Saving…" : isEdit ? "Save changes" : "Schedule"}
          </button>
        </div>
      </motion.div>
    </motion.div>
  );
}

function Field({ label, value, onChange, type = "text", placeholder, testid }) {
  return (
    <div>
      <label className="label-micro">{label}</label>
      <input type={type} className="input-field" value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder} data-testid={testid} />
    </div>
  );
}
