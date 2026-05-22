import React, { useState } from "react";
import { useAuth } from "../../lib/AuthContext";
import {
  NoteBlank, Pulse, UserCircle, Skull, ShieldSlash, CheckCircle, Warning,
  FirstAidKit,
} from "@phosphor-icons/react";
import DrugChart from "../DrugChart";
import {
  SoapForm, VitalsEntry, TypedNoteForm, ClassifiedForm,
} from "./entryForms";

const ENTRY_TYPES = [
  { id: "soap", label: "SOAP Note", icon: NoteBlank },
  { id: "vitals", label: "Vitals", icon: Pulse },
  { id: "consult", label: "Consultation", icon: UserCircle },
  { id: "death", label: "Death Summary", icon: Skull },
  { id: "classified", label: "Classified", icon: ShieldSlash },
];

export default function DataEntryTab({ patient, activeDate, onRefresh, notes }) {
  const { user } = useAuth();
  const [entryType, setEntryType] = useState("soap");
  const canWrite = !["allied_health"].includes(user?.role);

  const dateNotes = notes.filter(
    (n) => n.created_at?.slice(0, 10) === activeDate,
  );

  return (
    <div className="space-y-5">
      {/* Quick-action buttons */}
      <div className="flex flex-wrap gap-2">
        {ENTRY_TYPES.map((t) => (
          <EntryTypeButton
            key={t.id}
            type={t}
            active={entryType === t.id}
            onClick={() => setEntryType(t.id)}
          />
        ))}
        <DrugsButton
          active={entryType === "drugs"}
          onClick={() => setEntryType("drugs")}
        />
      </div>

      {/* Same-day notes preview */}
      {dateNotes.length > 0 && entryType !== "drugs" && (
        <SameDayPreview date={activeDate} dateNotes={dateNotes} />
      )}

      {!canWrite && entryType !== "drugs" && (
        <div
          className="card-flat p-4 text-sm flex items-start gap-2"
          style={{ background: "rgba(217,119,6,0.08)", borderColor: "rgba(217,119,6,0.3)" }}
        >
          <Warning size={16} color="var(--alert)" weight="fill" />
          <div>Your role ({user?.role}) has read-only access to clinical writes.</div>
        </div>
      )}

      {entryType === "soap" && <SoapForm patient={patient} onRefresh={onRefresh} />}
      {entryType === "vitals" && <VitalsEntry patient={patient} onRefresh={onRefresh} />}
      {entryType === "consult" && (
        <TypedNoteForm
          patient={patient} onRefresh={onRefresh}
          fieldKey="consultations" label="Consultation / Opinion"
        />
      )}
      {entryType === "death" && (
        <TypedNoteForm
          patient={patient} onRefresh={onRefresh}
          fieldKey="assessments" label="Death Summary"
        />
      )}
      {entryType === "classified" && (
        <ClassifiedForm patient={patient} onRefresh={onRefresh} />
      )}
      {entryType === "drugs" && <DrugChart patientId={patient.id} />}
    </div>
  );
}

function EntryTypeButton({ type, active, onClick }) {
  const Icon = type.icon;
  return (
    <button
      onClick={onClick}
      data-testid={`entry-type-${type.id}`}
      className="px-3 py-2 rounded-md text-sm border flex items-center gap-2 transition"
      style={{
        background: active ? "var(--primary)" : "transparent",
        color: active ? "var(--inverse)" : "var(--ink)",
        borderColor: active ? "var(--primary)" : "var(--border-strong)",
      }}
    >
      <Icon size={14} weight={active ? "fill" : "regular"} />
      {type.label}
    </button>
  );
}

function DrugsButton({ active, onClick }) {
  return (
    <button
      onClick={onClick}
      data-testid="entry-type-drugs"
      className="px-3 py-2 rounded-md text-sm border flex items-center gap-2 transition ml-auto"
      style={{
        background: active ? "var(--primary)" : "transparent",
        color: active ? "var(--inverse)" : "var(--ink)",
        borderColor: active ? "var(--primary)" : "var(--border-strong)",
      }}
    >
      <FirstAidKit size={14} weight={active ? "fill" : "regular"} />
      Drug Chart
    </button>
  );
}

function SameDayPreview({ date, dateNotes }) {
  return (
    <div className="card-flat p-4 space-y-2" style={{ background: "var(--surface-2)" }}>
      <div className="label-micro">
        Entries on {new Date(date).toLocaleDateString("en-IN", { dateStyle: "medium" })}
      </div>
      {dateNotes.map((n) => (
        <div
          key={n.id}
          className="text-xs flex items-baseline gap-2 pb-2 border-b last:border-0"
          style={{ borderColor: "var(--border)" }}
        >
          <span className="font-mono text-[11px]" style={{ color: "var(--ink-3)" }}>
            {new Date(n.created_at).toLocaleTimeString("en-IN", {
              hour: "2-digit", minute: "2-digit",
            })}
          </span>
          <span style={{ color: "var(--ink-2)" }}>{n.author_name}</span>
          <span className="chip" style={{ fontSize: 9 }}>{n.source}</span>
          {n.is_signed && <CheckCircle size={10} weight="fill" color="var(--safe)" />}
        </div>
      ))}
    </div>
  );
}
