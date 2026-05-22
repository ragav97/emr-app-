import React, { useState } from "react";
import { motion } from "framer-motion";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/AuthContext";
import RoleGuard from "../RoleGuard";
import { CheckCircle, Stamp } from "@phosphor-icons/react";

/**
 * SoapForm — full S/O/A/P fields, signs the note immediately on save.
 */
export function SoapForm({ patient, onRefresh }) {
  const { user } = useAuth();
  const [soap, setSoap] = useState({ S: "", O: "", A: "", P: "" });
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(null);
  const [err, setErr] = useState("");

  const submit = async () => {
    if (!Object.values(soap).some((v) => v.trim())) {
      setErr("At least one SOAP field must be filled.");
      return;
    }
    setBusy(true); setErr("");
    try {
      const { data } = await api.post("/clinical-notes", {
        case_id: patient.id, source: "MANUAL",
        structured_data: {
          reason_for_admission: soap.S,
          assessments: soap.O,
          diagnosis: soap.A,
          care_plan: soap.P,
          consultations: "",
        },
        raw_text: `S: ${soap.S}\nO: ${soap.O}\nA: ${soap.A}\nP: ${soap.P}`,
      });
      await api.post(`/clinical-notes/${data.id}/sign`);
      setSaved(data);
      setSoap({ S: "", O: "", A: "", P: "" });
      setTimeout(() => setSaved(null), 3000);
      onRefresh && onRefresh();
    } catch (e) {
      setErr(e?.response?.data?.detail || "Failed to save");
    } finally {
      setBusy(false);
    }
  };

  const rows = [
    ["S", "Subjective", "Patient complaints, symptoms, history as stated"],
    ["O", "Objective", "Examination findings, vitals, lab values, imaging"],
    ["A", "Assessment", "Working diagnosis, differentials, clinical reasoning"],
    ["P", "Plan", "Investigations ordered, treatment, follow-up"],
  ];

  return (
    <div className="card-flat p-6 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <div className="label-micro">SOAP Note</div>
          <div className="text-sm" style={{ color: "var(--ink-3)" }}>
            Author: {user?.name} · {user?.role}
          </div>
        </div>
        {saved && (
          <motion.div
            initial={{ scale: 1.2, rotate: -4, opacity: 0 }}
            animate={{ scale: 1, rotate: -2, opacity: 1 }}
            className="flex items-center gap-2 px-3 py-1.5 rounded-md ink-stamp"
            style={{
              background: "rgba(5,150,105,0.15)",
              color: "var(--safe)",
              border: "1.5px solid var(--safe)",
            }}
            data-testid="soap-saved-stamp"
          >
            <CheckCircle size={14} weight="fill" /> Signed &amp; saved
          </motion.div>
        )}
      </div>

      {rows.map(([letter, label, hint]) => (
        <div key={letter}>
          <label className="flex items-center gap-2 mb-1.5">
            <span
              className="w-6 h-6 rounded-md flex items-center justify-center text-xs font-bold font-mono"
              style={{ background: "var(--primary)", color: "var(--inverse)" }}
            >
              {letter}
            </span>
            <span className="label-micro">{label}</span>
            <span className="text-[10px]" style={{ color: "var(--ink-3)" }}>— {hint}</span>
          </label>
          <textarea
            rows={letter === "P" || letter === "O" ? 3 : 2}
            className="input-field text-[14px]"
            value={soap[letter]}
            onChange={(e) => setSoap({ ...soap, [letter]: e.target.value })}
            data-testid={`soap-${letter}`}
          />
        </div>
      ))}

      {err && <div className="text-xs" style={{ color: "var(--critical)" }}>{err}</div>}

      <div className="flex items-center justify-between pt-2 border-t" style={{ borderColor: "var(--border)" }}>
        <div className="text-xs" style={{ color: "var(--ink-3)" }}>
          <Stamp size={12} className="inline mr-1" />
          Will append your e-signature token + server timestamp
        </div>
        <button
          onClick={submit}
          disabled={busy}
          className="btn-primary"
          data-testid="sign-save-soap"
        >
          <Stamp size={14} weight="fill" /> {busy ? "Signing…" : "Sign & Save"}
        </button>
      </div>
    </div>
  );
}

/**
 * VitalsEntry — spot vitals for the current patient.
 */
export function VitalsEntry({ patient, onRefresh }) {
  const blank = { hr: "", bp_sys: "", bp_dia: "", spo2: "", temp: "", rr: "", gcs: "" };
  const [v, setV] = useState(blank);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  const submit = async () => {
    setBusy(true);
    const payload = { patient_id: patient.id };
    Object.entries(v).forEach(([k, val]) => { if (val) payload[k] = +val; });
    await api.post("/vitals", payload);
    setSaved(true);
    setTimeout(() => setSaved(false), 2200);
    setV(blank);
    setBusy(false);
    onRefresh && onRefresh();
  };

  const fields = [
    ["hr", "HR"], ["bp_sys", "BP Sys"], ["bp_dia", "BP Dia"], ["spo2", "SpO2"],
    ["temp", "Temp"], ["rr", "RR"], ["gcs", "GCS"],
  ];

  return (
    <div className="card-flat p-6">
      <div className="label-micro mb-3">Spot vitals</div>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {fields.map(([k, l]) => (
          <div key={k}>
            <label className="label-micro">{l}</label>
            <input
              type="number"
              step={k === "temp" ? 0.1 : 1}
              className="input-field"
              data-testid={`vital-in-${k}`}
              value={v[k]}
              onChange={(e) => setV({ ...v, [k]: e.target.value })}
            />
          </div>
        ))}
      </div>
      <div className="flex justify-end gap-2 mt-4">
        {saved && (
          <span className="chip chip-safe">
            <CheckCircle size={11} weight="fill" /> Saved
          </span>
        )}
        <button
          onClick={submit}
          disabled={busy}
          className="btn-primary"
          data-testid="vitals-quick-save"
        >
          <Stamp size={14} /> {busy ? "Saving…" : "Sign & Save"}
        </button>
      </div>
    </div>
  );
}

/**
 * TypedNoteForm — generic free-text note bound to a single structured field.
 */
export function TypedNoteForm({ patient, onRefresh, fieldKey, label }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  const submit = async () => {
    if (!text.trim()) return;
    setBusy(true);
    const structured = {
      reason_for_admission: "", assessments: "", diagnosis: "",
      care_plan: "", consultations: "",
    };
    structured[fieldKey] = text;
    const { data } = await api.post("/clinical-notes", {
      case_id: patient.id, source: "MANUAL",
      structured_data: structured, raw_text: text,
    });
    await api.post(`/clinical-notes/${data.id}/sign`);
    setText("");
    setSaved(true);
    setTimeout(() => setSaved(false), 2200);
    setBusy(false);
    onRefresh && onRefresh();
  };

  return (
    <div className="card-flat p-6">
      <div className="label-micro mb-2">{label}</div>
      <textarea
        rows={7}
        className="input-field"
        value={text}
        onChange={(e) => setText(e.target.value)}
        data-testid={`typed-${fieldKey}`}
        placeholder="Type the content..."
      />
      <div className="flex justify-end gap-2 mt-4">
        {saved && (
          <span className="chip chip-safe">
            <CheckCircle size={11} weight="fill" /> Signed
          </span>
        )}
        <button
          onClick={submit}
          disabled={busy || !text.trim()}
          className="btn-primary"
          data-testid={`save-${fieldKey}`}
        >
          <Stamp size={14} /> Sign & Save
        </button>
      </div>
    </div>
  );
}

/**
 * ClassifiedForm — consultant-and-above gate around a TypedNoteForm.
 */
export function ClassifiedForm({ patient, onRefresh }) {
  return (
    <RoleGuard
      allowedRoles={["admin", "consultant", "senior_resident"]}
      fallbackMessage="Classified notes are restricted to consultants & above."
    >
      <TypedNoteForm
        patient={patient}
        onRefresh={onRefresh}
        fieldKey="assessments"
        label="Classified note"
      />
    </RoleGuard>
  );
}
