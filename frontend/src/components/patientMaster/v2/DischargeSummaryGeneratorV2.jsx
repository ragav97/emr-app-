import React, { useCallback, useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { api, API } from "../../../lib/api";
import {
  X, Stamp, Plus, Trash, FileText, CheckCircle, DownloadSimple, Star,
  CalendarBlank, ClipboardText, Info,
} from "@phosphor-icons/react";
import { formatStamp } from "../EntryStampFooter";

const EMPTY_MED = () => ({ _k: cid(), drug: "", dose: "", route: "PO", frequency: "BID", duration: "", notes: "" });
const EMPTY_EVENT = () => ({ _k: cid(), at: "", kind: "other", title: "", detail: "" });

function cid() {
  // Stable client-side row key for editable tables (not persisted)
  if (typeof crypto !== "undefined" && crypto.randomUUID) return crypto.randomUUID();
  return "r_" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
}

const EVENT_KINDS = [
  "ot_surgery", "intervention", "diagnostic",
  "icu_transfer", "transfusion", "alert", "procedure", "other",
];

/**
 * v2 DischargeSummaryGenerator — designed to sit inside Overview tab.
 * Auto-fetches `/api/discharge/patient/{id}/events-preview` and pre-populates
 * the "Important In-Hospital Events" section so the clinician only edits.
 */
export default function DischargeSummaryGeneratorV2({ patient, onCreated }) {
  const [open, setOpen] = useState(false);
  const [existing, setExisting] = useState([]);
  const [f, setF] = useState(() => seedForm(patient));
  const [meds, setMeds] = useState([EMPTY_MED()]);
  const [events, setEvents] = useState([]);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(null);
  const [err, setErr] = useState("");
  const [setDischargeDate, setSetDischargeDate] = useState(true);

  const reloadList = useCallback(async () => {
    try {
      const r = await api.get(`/discharge/patient/${patient.id}`);
      setExisting(r.data || []);
    } catch (e) {
      console.warn("[DischargeGenerator] existing list fetch failed:", e);
    }
  }, [patient.id]);
  useEffect(() => { reloadList(); }, [reloadList]);

  const openModal = async () => {
    setErr(""); setSaved(null);
    setF(seedForm(patient));
    setMeds([EMPTY_MED()]);
    try {
      const r = await api.get(`/discharge/patient/${patient.id}/events-preview`);
      setEvents(((r.data?.events || []).length > 0
        ? r.data.events.map((e) => ({ ...e, _k: e._k || cid() }))
        : [EMPTY_EVENT()]));
    } catch (e) {
      setEvents([EMPTY_EVENT()]);
    }
    setOpen(true);
  };

  const submit = async () => {
    if (!f.final_diagnosis.trim() || !f.course_of_stay.trim()) {
      setErr("Final diagnosis and course of stay are required.");
      return;
    }
    setErr(""); setSaving(true);
    try {
      const payload = {
        patient_id: patient.id, ...f,
        meds_on_discharge: meds.filter((m) => m.drug.trim()),
        highlighted_events: events
          .filter((e) => e.title.trim())
          .map((e) => ({ at: e.at, kind: e.kind, title: e.title, detail: e.detail || "" })),
        set_discharge_date: setDischargeDate,
      };
      const { data } = await api.post("/discharge/generate", payload);
      setSaved(data);
      onCreated && onCreated(data);
      reloadList();
    } catch (e) {
      setErr(e?.response?.data?.detail || "Failed to create discharge summary.");
    } finally { setSaving(false); }
  };

  const reset = () => { setOpen(false); setSaved(null); };

  return (
    <div className="card-flat overflow-hidden" data-testid="discharge-card-v2">
      <div className="px-5 py-3 border-b flex items-start justify-between gap-3 flex-wrap"
        style={{ borderColor: "var(--border)" }}>
        <div className="flex items-center gap-2">
          <ClipboardText size={18} weight="duotone" style={{ color: "var(--primary)" }} />
          <div>
            <div className="label-micro">Discharge Summary</div>
            <div className="text-[11px]" style={{ color: "var(--ink-3)" }}>
              Coincides with admission record · auto-collects important events, OT/procedures, critical alerts.
            </div>
          </div>
        </div>
        <button
          onClick={openModal}
          className="btn-primary text-xs"
          data-testid="discharge-v2-open"
          disabled={!!patient.discharge_date}
          title={patient.discharge_date ? "Already discharged" : ""}
        >
          <FileText size={12} weight="fill" />
          {patient.discharge_date ? "Already discharged" : "Generate discharge summary"}
        </button>
      </div>

      <div className="px-5 py-3">
        {existing.length === 0 ? (
          <div className="text-xs italic" style={{ color: "var(--ink-3)" }}>
            No discharge summary created yet.
          </div>
        ) : (
          <div className="space-y-2">
            {existing.map((d) => (
              <div key={d.id}
                className="flex items-center justify-between gap-2 p-2 rounded"
                style={{ background: "var(--surface-2)" }}
                data-testid={`discharge-existing-${d.id}`}>
                <div className="flex-1 min-w-0">
                  <div className="font-medium truncate">{d.final_diagnosis}</div>
                  <div className="text-[11px]" style={{ color: "var(--ink-3)" }}>
                    {d.condition_at_discharge} · {d.meds_on_discharge?.length || 0} meds ·
                    {" "}{d.highlighted_events?.length || 0} events · by {d.author_name} ·
                    {" "}{formatStamp(d.created_at)}
                  </div>
                </div>
                <a href={`${API}/discharge/${d.id}/pdf`} target="_blank" rel="noreferrer"
                  className="btn-secondary text-xs" data-testid={`discharge-pdf-${d.id}`}>
                  <DownloadSimple size={11} weight="bold" /> PDF
                </a>
              </div>
            ))}
          </div>
        )}
      </div>

      <AnimatePresence>
        {open && (
          <motion.div
            className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            onClick={() => !saving && reset()}
          >
            <motion.div
              className="card-flat w-full max-w-3xl max-h-[92vh] overflow-hidden flex flex-col"
              initial={{ y: 12, scale: 0.96 }} animate={{ y: 0, scale: 1 }}
              onClick={(e) => e.stopPropagation()}
              data-testid="discharge-v2-modal"
            >
              <div className="px-6 py-4 border-b flex items-center justify-between"
                style={{ borderColor: "var(--border)" }}>
                <div>
                  <div className="label-micro">Discharge Summary · coincides with admission</div>
                  <div className="text-xl" style={{ fontFamily: "Instrument Serif" }}>
                    {patient.name} · <span className="font-mono text-sm">{patient.uhid}</span>
                  </div>
                </div>
                <button onClick={reset} className="btn-ghost p-1.5" data-testid="discharge-v2-close">
                  <X size={16} />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto p-6 space-y-5">
                {saved ? (
                  <SuccessPanel record={saved} />
                ) : (
                  <>
                    {patient.admission_record && (
                      <AdmissionSnapshot rec={patient.admission_record} />
                    )}

                    <Field label="Final Diagnosis *">
                      <textarea rows={2} className="input-field"
                        value={f.final_diagnosis}
                        onChange={(e) => setF({ ...f, final_diagnosis: e.target.value })}
                        data-testid="discharge-v2-diagnosis" />
                    </Field>

                    <Field label="Course of Stay *">
                      <textarea rows={4} className="input-field"
                        placeholder="Brief chronology of admission, investigations, treatment, response…"
                        value={f.course_of_stay}
                        onChange={(e) => setF({ ...f, course_of_stay: e.target.value })}
                        data-testid="discharge-v2-course" />
                    </Field>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <Field label="Condition at Discharge">
                        <select className="input-field"
                          value={f.condition_at_discharge}
                          onChange={(e) => setF({ ...f, condition_at_discharge: e.target.value })}>
                          {["Stable", "Improved", "Status Quo", "Deteriorated",
                            "LAMA / DAMA", "Expired"].map((o) => <option key={o}>{o}</option>)}
                        </select>
                      </Field>
                      <Field label="Next Review Date">
                        <input type="date" className="input-field"
                          value={f.next_review_date || ""}
                          onChange={(e) => setF({ ...f, next_review_date: e.target.value })} />
                      </Field>
                    </div>

                    <EventsEditor events={events} setEvents={setEvents} />

                    <MedicationEditor meds={meds} setMeds={setMeds} />

                    <Field label="Follow-up Plan">
                      <textarea rows={3} className="input-field"
                        placeholder="Clinic, investigations to repeat, red-flag symptoms…"
                        value={f.follow_up_plan}
                        onChange={(e) => setF({ ...f, follow_up_plan: e.target.value })} />
                    </Field>

                    <Field label="Advice at Discharge">
                      <textarea rows={2} className="input-field"
                        value={f.advice}
                        onChange={(e) => setF({ ...f, advice: e.target.value })} />
                    </Field>

                    <label className="flex items-start gap-2 text-xs p-3 rounded"
                      style={{ background: "rgba(217,119,6,0.06)", border: "1px solid rgba(217,119,6,0.3)" }}>
                      <input type="checkbox" className="mt-0.5"
                        checked={setDischargeDate}
                        onChange={(e) => setSetDischargeDate(e.target.checked)}
                        data-testid="discharge-v2-stamp-date" />
                      <span>
                        <strong>Stamp patient as discharged now</strong> — locks the case sheet
                        permanently and activates the "Discharged · Locked" state across the EHR.
                        Uncheck only if generating an early draft.
                      </span>
                    </label>

                    {err && <div className="text-xs" style={{ color: "var(--critical)" }}>{err}</div>}
                  </>
                )}
              </div>

              <div className="px-6 py-3 border-t flex items-center justify-between flex-wrap gap-2"
                style={{ borderColor: "var(--border)" }}>
                <div className="text-xs" style={{ color: "var(--ink-3)" }}>
                  <Stamp size={11} className="inline mr-1" /> E-signed on save · audit logged
                </div>
                {saved ? (
                  <div className="flex gap-2">
                    <a href={`${API}/discharge/${saved.id}/pdf`} target="_blank" rel="noreferrer"
                       className="btn-primary text-sm" data-testid="discharge-v2-pdf">
                      <DownloadSimple size={13} weight="bold" /> Open PDF
                    </a>
                    <button onClick={reset} className="btn-secondary text-sm"
                      data-testid="discharge-v2-done">
                      Done
                    </button>
                  </div>
                ) : (
                  <button onClick={submit} disabled={saving}
                    className="btn-primary text-sm disabled:opacity-50"
                    data-testid="discharge-v2-submit">
                    <Stamp size={13} weight="fill" />
                    {saving ? "Generating…" : "E-sign & Generate"}
                  </button>
                )}
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function seedForm(patient) {
  const rec = patient?.admission_record || {};
  return {
    final_diagnosis: rec.provisional_diagnosis || patient?.diagnosis_summary || "",
    course_of_stay: "",
    condition_at_discharge: "Stable",
    follow_up_plan: "",
    advice: "",
    next_review_date: "",
  };
}

function Field({ label, children }) {
  return (
    <div>
      <label className="label-micro">{label}</label>
      {children}
    </div>
  );
}

function AdmissionSnapshot({ rec }) {
  const keyFields = [
    ["chief_complaint", "Chief Complaint"],
    ["provisional_diagnosis", "Provisional Diagnosis"],
    ["plan", "Plan"],
  ].filter(([k]) => rec[k]);
  if (keyFields.length === 0) return null;
  return (
    <div className="p-3 rounded-md"
      style={{ background: "rgba(11,59,64,0.05)", border: "1px solid var(--border)" }}>
      <div className="label-micro flex items-center gap-1 mb-1.5">
        <Info size={10} /> From admission record
      </div>
      <div className="space-y-1 text-[12px]">
        {keyFields.map(([k, label]) => (
          <div key={k}>
            <strong>{label}:</strong>{" "}
            <span style={{ color: "var(--ink-2)" }}>{rec[k]}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function EventsEditor({ events, setEvents }) {
  const update = (rowKey, k, v) => setEvents(events.map((e) => e._k === rowKey ? { ...e, [k]: v } : e));
  const add = () => setEvents([...events, EMPTY_EVENT()]);
  const remove = (rowKey) => setEvents(events.filter((e) => e._k !== rowKey));

  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <label className="label-micro flex items-center gap-1">
          <Star size={10} weight="fill" style={{ color: "#D97706" }} />
          Important In-Hospital Events (procedures, ICU, alerts)
        </label>
        <button onClick={add} className="btn-ghost text-[11px]" data-testid="discharge-v2-event-add">
          <Plus size={11} /> Add event
        </button>
      </div>
      <div className="space-y-2">
        {events.length === 0 && (
          <div className="text-xs italic" style={{ color: "var(--ink-3)" }}>
            No events. Add OT procedures, biopsies, ICU transfers, or critical alerts.
          </div>
        )}
        {events.map((e) => (
          <div key={e._k} className="grid grid-cols-12 gap-2 items-start p-2 rounded"
            style={{ background: "var(--surface-2)" }}
            data-testid={`discharge-v2-event-${e._k}`}>
            <input type="datetime-local" className="input-field col-span-3 text-[11px]"
              value={(e.at || "").slice(0, 16)}
              onChange={(v) => update(e._k, "at", v.target.value ? new Date(v.target.value).toISOString() : "")}
              title="Date / time" />
            <select className="input-field col-span-2 text-[11px]"
              value={e.kind} onChange={(v) => update(e._k, "kind", v.target.value)}>
              {EVENT_KINDS.map((k) => <option key={k}>{k}</option>)}
            </select>
            <input className="input-field col-span-3" placeholder="Title"
              value={e.title} onChange={(v) => update(e._k, "title", v.target.value)} />
            <input className="input-field col-span-3" placeholder="Detail (optional)"
              value={e.detail || ""} onChange={(v) => update(e._k, "detail", v.target.value)} />
            <button onClick={() => remove(e._k)} className="btn-ghost col-span-1 justify-self-center"
              title="Remove">
              <Trash size={12} />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

function MedicationEditor({ meds, setMeds }) {
  const update = (rowKey, k, v) => setMeds(meds.map((m) => m._k === rowKey ? { ...m, [k]: v } : m));
  const add = () => setMeds([...meds, EMPTY_MED()]);
  const remove = (rowKey) => setMeds(meds.filter((m) => m._k !== rowKey));
  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <label className="label-micro">Medications on Discharge</label>
        <button onClick={add} className="btn-ghost text-[11px]">
          <Plus size={11} /> Add medicine
        </button>
      </div>
      <div className="space-y-1">
        {meds.map((m) => (
          <div key={m._k} className="grid grid-cols-12 gap-2 items-center">
            <input className="input-field col-span-4" placeholder="Drug"
              value={m.drug} onChange={(ev) => update(m._k, "drug", ev.target.value)} />
            <input className="input-field col-span-2" placeholder="Dose"
              value={m.dose} onChange={(ev) => update(m._k, "dose", ev.target.value)} />
            <input className="input-field col-span-2" placeholder="Route"
              value={m.route} onChange={(ev) => update(m._k, "route", ev.target.value)} />
            <input className="input-field col-span-2" placeholder="Freq"
              value={m.frequency} onChange={(ev) => update(m._k, "frequency", ev.target.value)} />
            <input className="input-field col-span-1" placeholder="Dur"
              value={m.duration} onChange={(ev) => update(m._k, "duration", ev.target.value)} />
            <button onClick={() => remove(m._k)} className="btn-ghost col-span-1 justify-self-center"
              disabled={meds.length === 1}>
              <Trash size={12} />
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

function SuccessPanel({ record }) {
  return (
    <motion.div
      initial={{ scale: 1.05, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
      className="card-flat p-6 text-center space-y-3"
      style={{ background: "rgba(5,150,105,0.06)", borderColor: "rgba(5,150,105,0.4)" }}
      data-testid="discharge-v2-success"
    >
      <CheckCircle size={40} weight="fill" color="var(--safe)" className="mx-auto" />
      <h3 className="text-xl" style={{ fontFamily: "Instrument Serif" }}>
        Discharge summary created
      </h3>
      <div className="text-sm" style={{ color: "var(--ink-2)" }}>
        <strong>{record.highlighted_events?.length || 0}</strong> important event
        {record.highlighted_events?.length === 1 ? "" : "s"} captured ·
        <strong> {record.meds_on_discharge?.length || 0}</strong> medicine
        {record.meds_on_discharge?.length === 1 ? "" : "s"} on discharge
      </div>
      <div className="text-[11px] font-mono" style={{ color: "var(--ink-3)" }}>
        {record.id?.slice(0, 12)}…
      </div>
    </motion.div>
  );
}
