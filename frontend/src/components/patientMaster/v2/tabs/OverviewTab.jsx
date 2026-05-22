import React, { useCallback, useEffect, useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  CaretDown, CaretUp, Stethoscope, Lock, LockOpen, PlusCircle,
  Pill, CheckCircle, Warning, X, Stamp, FileText,
} from "@phosphor-icons/react";
import { api } from "../../../../lib/api";
import { derivePatientLock } from "../lockState";
import { formatStamp } from "../../EntryStampFooter";
import InHospitalServicesSection from "../InHospitalServicesSection";
import DischargeSummaryGeneratorV2 from "../DischargeSummaryGeneratorV2";
import { usePatientContext } from "../PatientContext";

const ADMISSION_FIELDS = [
  ["chief_complaint",     "Chief Complaint",       3],
  ["hopi",                "History of Present Illness (HOPI)", 4],
  ["pmh",                 "Past Medical History",   2],
  ["psh",                 "Past Surgical History",  2],
  ["personal_history",    "Personal History",       2],
  ["family_history",      "Family History",         2],
  ["comorbidities",       "Comorbidities",          2],
  ["summary",             "Summary",                3],
  ["provisional_diagnosis", "Provisional Diagnosis", 2],
  ["plan",                "Plan",                   3],
];

/**
 * TAB 1 — Overview.
 *  • Admission Record card (collapsible, lock-aware, editable in-place)
 *  • Initial Drug Orders (with persisted include/exclude-from-chart toggle)
 *  • In-Hospital Services section (OT · interventions · diagnostics)
 *  • Discharge Summary generator (coincides with admission, auto-pulls events)
 */
export default function OverviewTab({ patient, onRefresh }) {
  const lock = derivePatientLock(patient);
  const { consumePrefill } = usePatientContext();
  const [collapsed, setCollapsed] = useState(true);
  const [editing, setEditing] = useState(false);
  const [f, setF] = useState({});
  const [orders, setOrders] = useState([]);
  const [saveBusy, setSaveBusy] = useState(false);
  const [newOrderPrefill, setNewOrderPrefill] = useState(null);
  const [visitCount, setVisitCount] = useState(null);

  useEffect(() => {
    api.get(`/clinical-notes/case/${patient.id}`)
      .then((r) => setVisitCount((r.data || []).length))
      .catch(() => setVisitCount(null));
  }, [patient.id]);

  const activeOrders = useMemo(
    () => orders.filter((o) => o.included_in_chart !== false),
    [orders],
  );
  const conditions = useMemo(() => {
    const raw = patient?.admission_record?.comorbidities
      || patient?.diagnosis_summary || "";
    return raw
      .split(/[,•;\n]/)
      .map((s) => s.trim())
      .filter(Boolean);
  }, [patient]);

  useEffect(() => {
    const rec = patient?.admission_record || {};
    setF({
      chief_complaint:       rec.chief_complaint || "",
      hopi:                  rec.hopi || "",
      pmh:                   rec.pmh || "",
      psh:                   rec.psh || "",
      personal_history:      rec.personal_history || "",
      family_history:        rec.family_history || "",
      comorbidities:         rec.comorbidities || "",
      summary:               rec.summary || "",
      provisional_diagnosis: rec.provisional_diagnosis || patient?.diagnosis_summary || "",
      plan:                  rec.plan || "",
    });
  }, [patient]);

  const reloadOrders = useCallback(async () => {
    try {
      const r = await api.get(`/drug-orders/${patient.id}`);
      setOrders(r.data || []);
    } catch (e) {
      console.warn("[OverviewTab] /drug-orders fetch failed:", e);
    }
  }, [patient.id]);
  useEffect(() => { reloadOrders(); }, [reloadOrders]);

  // Consume AI prefill: if an `add_drug_order` intent arrived, open the new-order modal
  useEffect(() => {
    const p = consumePrefill("add_drug_order");
    if (p) setNewOrderPrefill(p);
  }, [consumePrefill]);

  const saveRecord = async () => {
    setSaveBusy(true);
    try {
      await api.patch(`/patients/${patient.id}`, { admission_record: f });
      setEditing(false);
      onRefresh && onRefresh();
    } finally { setSaveBusy(false); }
  };

  const toggleOrderInclude = async (o) => {
    const next = o.included_in_chart === false ? true : false;
    try {
      await api.patch(`/drug-orders/${o.id}/chart-inclusion`, { included_in_chart: next });
      setOrders((prev) => prev.map((x) => x.id === o.id ? { ...x, included_in_chart: next } : x));
    } catch (e) { alert(e?.response?.data?.detail || "Failed to update"); }
  };

  return (
    <div className="space-y-4" data-testid="overview-tab">
      {/* Stat cards — at-a-glance summary (matches Figma) */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <StatCard
          label="Active Medications"
          value={activeOrders.length}
          note={
            activeOrders.length
              ? `${activeOrders.length} order${activeOrders.length > 1 ? "s" : ""} in chart`
              : "No active orders"
          }
          icon={Pill}
          testid="stat-active-meds"
        />
        <StatCard
          label="Active Conditions"
          value={conditions.length}
          note={
            conditions.length
              ? conditions.slice(0, 2).join(" · ")
              : "None recorded"
          }
          icon={Stethoscope}
          testid="stat-active-conditions"
        />
        <StatCard
          label="Recent Visits"
          value={visitCount ?? "—"}
          note={
            patient?.admission_date
              ? `Admitted ${formatStamp(patient.admission_date)}`
              : "No admission on record"
          }
          icon={FileText}
          testid="stat-recent-visits"
        />
      </div>

      {/* Current Medications — flat list matching Figma */}
      <CurrentMedicationsCard
        orders={activeOrders}
        canEdit={lock.canEdit}
        onAddOrder={() => setNewOrderPrefill({})}
        onToggle={(o) => toggleOrderInclude(o)}
      />

      {/* Admission Record */}
      <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}
        className="card-flat overflow-hidden">
        <button
          onClick={() => setCollapsed((v) => !v)}
          className="w-full px-5 py-4 flex items-center justify-between hover:bg-[var(--surface-2)] transition"
          data-testid="admission-card-toggle"
        >
          <div className="flex items-center gap-2">
            <Stethoscope size={18} weight="duotone" style={{ color: "var(--primary)" }} />
            <div className="text-left">
              <div className="label-micro">Admission Record</div>
              <div className="text-lg" style={{ fontFamily: "Instrument Serif" }}>
                {patient.name} · <span className="font-mono text-sm">{patient.uhid}</span>
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <LockBadge lock={lock} />
            {collapsed ? <CaretDown size={14} /> : <CaretUp size={14} />}
          </div>
        </button>

        {!collapsed && (
          <div className="px-5 pb-5 space-y-3">
            <div className="flex justify-between items-center">
              <div className="text-xs" style={{ color: "var(--ink-3)" }}>
                Admitted {patient.admission_date ? formatStamp(patient.admission_date) : "—"}
                {patient.discharge_date && (
                  <> · Discharged {formatStamp(patient.discharge_date)}</>
                )}
              </div>
              {lock.canEdit && !editing && (
                <button onClick={() => setEditing(true)} className="btn-secondary text-xs"
                  data-testid="admission-edit-btn">
                  Edit admission record
                </button>
              )}
              {editing && (
                <div className="flex gap-2">
                  <button onClick={() => setEditing(false)} className="btn-ghost text-xs">Cancel</button>
                  <button onClick={saveRecord} disabled={saveBusy} className="btn-primary text-xs"
                    data-testid="admission-save-btn">
                    {saveBusy ? "Saving…" : "Save"}
                  </button>
                </div>
              )}
            </div>

            {ADMISSION_FIELDS.map(([k, label, rows]) => (
              <div key={k}>
                <div className="label-micro mb-1">{label}</div>
                {editing ? (
                  <textarea rows={rows} className="input-field text-sm"
                    value={f[k] || ""} onChange={(e) => setF({ ...f, [k]: e.target.value })}
                    data-testid={`admission-${k}`} />
                ) : (
                  <div className="text-sm whitespace-pre-line p-2 rounded" style={{
                    color: f[k] ? "var(--ink)" : "var(--ink-3)",
                    background: "var(--surface-2)", minHeight: 32,
                  }} data-testid={`admission-view-${k}`}>
                    {f[k] || <em>Not recorded.</em>}
                  </div>
                )}
              </div>
            ))}

            {/* Initial Drug Orders */}
            <div className="pt-3 mt-3 border-t" style={{ borderColor: "var(--border)" }}>
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center gap-2">
                  <Pill size={14} weight="duotone" style={{ color: "var(--primary)" }} />
                  <div className="label-micro">Initial Drug Orders (under Plan)</div>
                  <span className="text-[10px]" style={{ color: "var(--ink-3)" }}>
                    · toggle each to include/exclude from Drug Chart
                  </span>
                </div>
                {lock.canEdit && (
                  <button onClick={() => setNewOrderPrefill({})}
                    className="btn-ghost text-xs" data-testid="admission-add-order">
                    <PlusCircle size={11} /> Add order
                  </button>
                )}
              </div>
              {orders.length === 0 ? (
                <div className="text-xs italic" style={{ color: "var(--ink-3)" }}>
                  No orders yet — add drug orders to appear in the Drug Chart tab.
                </div>
              ) : (
                <div className="space-y-1.5">
                  {orders.map((o) => (
                    <OrderToggleRow key={o.id} order={o} canEdit={lock.canEdit}
                      onToggle={() => toggleOrderInclude(o)} />
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </motion.div>

      {/* In-Hospital Services */}
      <InHospitalServicesSection patient={patient} onRefresh={onRefresh} />

      {/* Discharge Summary Generator */}
      <DischargeSummaryGeneratorV2 patient={patient}
        onCreated={() => onRefresh && onRefresh()} />

      <AnimatePresence>
        {newOrderPrefill && (
          <NewOrderModal
            patientId={patient.id}
            prefill={newOrderPrefill}
            onClose={() => setNewOrderPrefill(null)}
            onSaved={() => { setNewOrderPrefill(null); reloadOrders(); }}
          />
        )}
      </AnimatePresence>
    </div>
  );
}

function LockBadge({ lock }) {
  const Icon = lock.canEdit ? LockOpen : Lock;
  return (
    <span className="chip text-[10px] flex items-center gap-1"
      style={{
        background: `${lock.color}15`, color: lock.color,
        border: `1px solid ${lock.color}40`,
      }}
      title={lock.reason} data-testid="admission-lock-icon">
      <Icon size={10} weight="fill" /> {lock.label}
    </span>
  );
}

function StatCard({ label, value, note, icon: Icon, testid }) {
  return (
    <div
      className="rounded-xl p-5"
      style={{
        background: "var(--surface)",
        border: "1px solid var(--border)",
      }}
      data-testid={testid}
    >
      <div className="flex items-start justify-between mb-2">
        <div className="label-micro" style={{ fontSize: 12, letterSpacing: "0.02em" }}>
          {label}
        </div>
        <Icon size={16} weight="duotone" style={{ color: "var(--primary)" }} />
      </div>
      <div
        className="font-mono"
        style={{ fontSize: 36, lineHeight: 1, color: "var(--ink)" }}
      >
        {value}
      </div>
      <div className="mt-2 text-[12px]" style={{ color: "var(--ink-3)" }}>
        {note}
      </div>
    </div>
  );
}

function CurrentMedicationsCard({ orders, canEdit, onAddOrder, onToggle }) {
  return (
    <div
      className="rounded-xl"
      style={{
        background: "var(--surface)",
        border: "1px solid var(--border)",
      }}
      data-testid="current-meds-card"
    >
      <div
        className="flex items-center justify-between px-5 py-4 border-b"
        style={{ borderColor: "var(--border)" }}
      >
        <div className="flex items-center gap-2">
          <Pill size={16} weight="duotone" style={{ color: "var(--primary)" }} />
          <div className="text-[15px] font-medium">Current Medications</div>
          <span
            className="px-1.5 py-0.5 rounded text-[10px]"
            style={{ background: "var(--surface-2)", color: "var(--ink-2)" }}
          >
            {orders.length} active
          </span>
        </div>
        {canEdit && (
          <button
            onClick={onAddOrder}
            className="btn-ghost text-xs"
            data-testid="current-meds-add"
          >
            <PlusCircle size={12} /> Add
          </button>
        )}
      </div>
      <div className="p-3 space-y-2">
        {orders.length === 0 ? (
          <div
            className="py-8 text-center text-sm"
            style={{ color: "var(--ink-3)" }}
          >
            No active medications. Add an order via the Drug Chart tab or the AI assistant.
          </div>
        ) : (
          orders.map((o) => (
            <MedicationRow key={o.id} order={o} canEdit={canEdit} onToggle={onToggle} />
          ))
        )}
      </div>
    </div>
  );
}

function MedicationRow({ order, canEdit, onToggle }) {
  const frequency = order.frequency || "";
  const duration = order.duration_days
    ? `Due in ${order.duration_days} days`
    : order.indication || "";
  return (
    <div
      className="flex items-start justify-between px-3 py-3 rounded-lg"
      style={{
        background: "var(--surface-2)",
        border: "1px solid var(--border)",
      }}
      data-testid={`current-med-${order.id}`}
    >
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium">
            {order.drug} {order.dose}
          </span>
          <span
            className="px-1.5 py-0.5 rounded text-[10px] font-medium"
            style={{
              background: "rgba(5,150,105,0.12)",
              color: "#059669",
            }}
          >
            Active
          </span>
        </div>
        <div className="text-[12px] mt-0.5" style={{ color: "var(--ink-2)" }}>
          {frequency}
          {order.route ? ` · ${order.route}` : ""}
        </div>
        {duration && (
          <div className="text-[11px] mt-0.5" style={{ color: "var(--ink-3)" }}>
            {duration}
          </div>
        )}
      </div>
      {canEdit && (
        <button
          onClick={() => onToggle(order)}
          className="text-xs"
          style={{ color: "var(--primary)" }}
          data-testid={`current-med-edit-${order.id}`}
        >
          Edit
        </button>
      )}
    </div>
  );
}

function OrderToggleRow({ order, canEdit, onToggle }) {
  const included = order.included_in_chart !== false;
  return (
    <div className="flex items-center justify-between px-3 py-2 rounded-md"
      style={{
        background: included ? "var(--surface-2)" : "rgba(107,114,128,0.05)",
        border: `1px solid ${included ? "var(--border)" : "rgba(107,114,128,0.2)"}`,
        opacity: included ? 1 : 0.65,
      }}
      data-testid={`initial-order-${order.id}`}>
      <div className="flex-1 min-w-0">
        <div className="text-sm font-medium">{order.drug}</div>
        <div className="text-[11px] font-mono" style={{ color: "var(--ink-3)" }}>
          {order.dose} · {order.route} · {order.frequency}
          {order.duration_days ? ` · ${order.duration_days}d` : ""}
        </div>
      </div>
      <button
        onClick={canEdit ? onToggle : null} disabled={!canEdit}
        className="flex items-center gap-1 text-[11px] px-2 py-1 rounded disabled:opacity-60"
        style={{
          background: included ? "rgba(5,150,105,0.12)" : "rgba(107,114,128,0.12)",
          color: included ? "#059669" : "#6b7280",
        }}
        data-testid={`order-toggle-${order.id}`}
        title={canEdit ? "Toggle inclusion in Drug Chart" : "Locked"}
      >
        {included ? <CheckCircle size={11} weight="fill" /> : <Warning size={11} weight="fill" />}
        {included ? "In chart" : "Excluded"}
      </button>
    </div>
  );
}

function NewOrderModal({ patientId, prefill, onClose, onSaved }) {
  const [f, setF] = useState({
    drug:           prefill?.drug || "",
    dose:           prefill?.dose || "",
    route:          prefill?.route || "PO",
    frequency:      prefill?.frequency || "BID",
    duration_days:  Number(prefill?.duration_days) || 5,
    indication:     prefill?.indication || "",
    notes:          prefill?.notes || "",
  });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    if (!f.drug || !f.dose) return;
    setBusy(true);
    try {
      await api.post("/drug-orders", { patient_id: patientId, ...f });
      onSaved();
    } finally { setBusy(false); }
  };
  return (
    <motion.div
      className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4"
      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
      onClick={onClose}
    >
      <motion.div
        className="card-flat max-w-md w-full p-5 space-y-3"
        initial={{ y: 8 }} animate={{ y: 0 }}
        onClick={(e) => e.stopPropagation()}
        data-testid="new-order-modal"
      >
        <div className="flex items-center justify-between">
          <div>
            {prefill?.drug && (
              <div className="label-micro" style={{ color: "#7c3aed" }}>AI pre-filled</div>
            )}
            <div className="text-lg" style={{ fontFamily: "Instrument Serif" }}>New drug order</div>
          </div>
          <button onClick={onClose} className="btn-ghost p-1"><X size={14} /></button>
        </div>
        {[
          ["drug", "Drug", "text"], ["dose", "Dose", "text"], ["route", "Route", "text"],
          ["frequency", "Frequency", "text"], ["duration_days", "Duration (days)", "number"],
          ["indication", "Indication", "text"], ["notes", "Notes", "text"],
        ].map(([k, label, type]) => (
          <div key={k}>
            <label className="label-micro">{label}</label>
            <input type={type} className="input-field"
              value={f[k]}
              onChange={(e) => setF({ ...f, [k]: type === "number" ? +e.target.value : e.target.value })}
              data-testid={`order-field-${k}`} />
          </div>
        ))}
        <div className="flex justify-end gap-2 pt-2">
          <button onClick={onClose} className="btn-secondary">Cancel</button>
          <button onClick={save} disabled={busy || !f.drug || !f.dose}
            className="btn-primary disabled:opacity-50" data-testid="order-save">
            <Stamp size={12} weight="fill" /> {busy ? "Saving…" : "Order"}
          </button>
        </div>
      </motion.div>
    </motion.div>
  );
}
