import React, { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { api, API } from "../../lib/api";
import {
  X, Stamp, Plus, Trash, FileText, CheckCircle, DownloadSimple,
} from "@phosphor-icons/react";

const EMPTY_MED = { drug: "", dose: "", route: "PO", frequency: "BID", duration: "", notes: "" };

/**
 * Discharge Summary Template Generator.
 * Structured note → POST /api/discharge/generate → PDF + audit logged.
 */
export default function DischargeSummaryGenerator({ patient, onCreated }) {
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({
    final_diagnosis: patient?.diagnosis_summary || "",
    course_of_stay: "",
    condition_at_discharge: "Stable",
    follow_up_plan: "",
    advice: "",
    next_review_date: "",
  });
  const [meds, setMeds] = useState([{ ...EMPTY_MED }]);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(null);
  const [err, setErr] = useState("");

  const submit = async () => {
    if (!f.final_diagnosis.trim() || !f.course_of_stay.trim()) {
      setErr("Final diagnosis and course of stay are required.");
      return;
    }
    setErr(""); setSaving(true);
    try {
      const payload = {
        patient_id: patient.id,
        ...f,
        meds_on_discharge: meds.filter((m) => m.drug.trim()),
      };
      const { data } = await api.post("/discharge/generate", payload);
      setSaved(data);
      onCreated && onCreated(data);
    } catch (e) {
      setErr(e?.response?.data?.detail || "Failed to create discharge summary.");
    } finally { setSaving(false); }
  };

  const reset = () => {
    setSaved(null); setOpen(false);
    setMeds([{ ...EMPTY_MED }]);
    setF({
      final_diagnosis: patient?.diagnosis_summary || "",
      course_of_stay: "",
      condition_at_discharge: "Stable",
      follow_up_plan: "", advice: "", next_review_date: "",
    });
  };

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        className="btn-primary text-sm"
        data-testid="discharge-open-btn"
      >
        <FileText size={14} weight="fill" /> Generate Discharge Summary
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            onClick={() => !saving && reset()}
          >
            <motion.div
              className="card-flat w-full max-w-2xl max-h-[90vh] overflow-hidden flex flex-col"
              initial={{ y: 12, scale: 0.96 }} animate={{ y: 0, scale: 1 }}
              onClick={(e) => e.stopPropagation()}
              data-testid="discharge-modal"
            >
              <div className="px-6 py-4 border-b flex items-center justify-between"
                style={{ borderColor: "var(--border)" }}>
                <div>
                  <div className="label-micro mb-0.5">Discharge Summary Generator</div>
                  <div className="text-lg" style={{ fontFamily: "Instrument Serif" }}>
                    {patient?.name} · <span className="font-mono text-sm">{patient?.uhid}</span>
                  </div>
                </div>
                <button onClick={reset} className="btn-ghost p-1.5" data-testid="discharge-close-btn">
                  <X size={16} />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto p-6 space-y-4">
                {saved ? (
                  <SuccessPanel record={saved} />
                ) : (
                  <>
                    <Field label="Final Diagnosis *">
                      <textarea rows={2} className="input-field"
                        value={f.final_diagnosis}
                        onChange={(e) => setF({ ...f, final_diagnosis: e.target.value })}
                        data-testid="discharge-field-diagnosis" />
                    </Field>

                    <Field label="Course of Stay *">
                      <textarea rows={4} className="input-field"
                        placeholder="Brief chronology of admission, investigations, treatment, response…"
                        value={f.course_of_stay}
                        onChange={(e) => setF({ ...f, course_of_stay: e.target.value })}
                        data-testid="discharge-field-course" />
                    </Field>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <Field label="Condition at Discharge">
                        <select className="input-field"
                          value={f.condition_at_discharge}
                          onChange={(e) => setF({ ...f, condition_at_discharge: e.target.value })}
                          data-testid="discharge-field-condition">
                          {["Stable", "Improved", "Status Quo", "Deteriorated", "LAMA / DAMA", "Expired"].map((o) =>
                            <option key={o}>{o}</option>)}
                        </select>
                      </Field>
                      <Field label="Next Review Date">
                        <input type="date" className="input-field"
                          value={f.next_review_date}
                          onChange={(e) => setF({ ...f, next_review_date: e.target.value })}
                          data-testid="discharge-field-review" />
                      </Field>
                    </div>

                    <MedicationEditor meds={meds} setMeds={setMeds} />

                    <Field label="Follow-up Plan">
                      <textarea rows={3} className="input-field"
                        placeholder="Clinic, investigations to repeat, red-flag symptoms…"
                        value={f.follow_up_plan}
                        onChange={(e) => setF({ ...f, follow_up_plan: e.target.value })}
                        data-testid="discharge-field-followup" />
                    </Field>

                    <Field label="Advice at Discharge">
                      <textarea rows={2} className="input-field"
                        placeholder="Diet, activity, wound care, emergency contacts…"
                        value={f.advice}
                        onChange={(e) => setF({ ...f, advice: e.target.value })}
                        data-testid="discharge-field-advice" />
                    </Field>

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
                       className="btn-primary text-sm"
                       data-testid="discharge-download-pdf">
                      <DownloadSimple size={13} weight="bold" /> Open PDF
                    </a>
                    <button onClick={reset} className="btn-secondary text-sm" data-testid="discharge-done-btn">
                      Done
                    </button>
                  </div>
                ) : (
                  <button
                    onClick={submit} disabled={saving}
                    className="btn-primary text-sm disabled:opacity-50"
                    data-testid="discharge-submit-btn"
                  >
                    <Stamp size={13} weight="fill" />
                    {saving ? "Generating…" : "E-sign & Generate"}
                  </button>
                )}
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}

function Field({ label, children }) {
  return (
    <div>
      <label className="label-micro">{label}</label>
      {children}
    </div>
  );
}

function MedicationEditor({ meds, setMeds }) {
  const update = (i, k, v) => setMeds(meds.map((m, idx) => idx === i ? { ...m, [k]: v } : m));
  const add = () => setMeds([...meds, { ...EMPTY_MED }]);
  const remove = (i) => setMeds(meds.filter((_, idx) => idx !== i));

  return (
    <div>
      <div className="flex items-center justify-between mb-1.5">
        <label className="label-micro">Medications on Discharge</label>
        <button onClick={add} className="btn-ghost text-[11px]" data-testid="discharge-add-med">
          <Plus size={11} /> Add medicine
        </button>
      </div>
      <div className="space-y-2">
        {meds.map((m, i) => (
          <div key={i} className="grid grid-cols-12 gap-2 items-center" data-testid={`discharge-med-${i}`}>
            <input className="input-field col-span-4" placeholder="Drug"
              value={m.drug} onChange={(e) => update(i, "drug", e.target.value)} />
            <input className="input-field col-span-2" placeholder="Dose"
              value={m.dose} onChange={(e) => update(i, "dose", e.target.value)} />
            <input className="input-field col-span-2" placeholder="Route"
              value={m.route} onChange={(e) => update(i, "route", e.target.value)} />
            <input className="input-field col-span-2" placeholder="Freq"
              value={m.frequency} onChange={(e) => update(i, "frequency", e.target.value)} />
            <input className="input-field col-span-1" placeholder="Dur"
              value={m.duration} onChange={(e) => update(i, "duration", e.target.value)} />
            <button onClick={() => remove(i)} className="btn-ghost col-span-1 justify-self-center"
                    title="Remove" disabled={meds.length === 1}>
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
      initial={{ scale: 1.2, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
      className="card-flat p-6 text-center space-y-3"
      style={{ background: "rgba(5,150,105,0.06)", borderColor: "rgba(5,150,105,0.4)" }}
      data-testid="discharge-success-panel"
    >
      <CheckCircle size={40} weight="fill" color="var(--safe)" className="mx-auto" />
      <h3 className="text-xl" style={{ fontFamily: "Instrument Serif" }}>
        Discharge summary created
      </h3>
      <div className="text-sm" style={{ color: "var(--ink-2)" }}>
        e-signed and audit-logged. ID{" "}
        <span className="font-mono text-xs">{record.id?.slice(0, 8)}</span>
      </div>
    </motion.div>
  );
}
