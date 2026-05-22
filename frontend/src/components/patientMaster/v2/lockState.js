/**
 * Lock-state derivation for a patient record.
 *   pre-admission → admitted-in-future (rare; read-only)
 *   active        → admission_date ≤ now AND no discharge_date (editable)
 *   discharged    → discharge_date set (permanently locked)
 *
 * Returns { state, label, color, canEdit, reason }
 */
export function derivePatientLock(patient) {
  if (!patient) return { state: "unknown", label: "Unknown", color: "#6b7280", canEdit: false, reason: "" };
  const now = Date.now();
  const admit = patient.admission_date ? new Date(patient.admission_date).getTime() : null;
  const disch = patient.discharge_date ? new Date(patient.discharge_date).getTime() : null;

  if (disch && disch <= now) {
    return {
      state: "discharged",
      label: "Discharged · Locked",
      color: "#6b7280",
      canEdit: false,
      reason: `Record locked on ${new Date(disch).toLocaleDateString("en-IN")} — read-only after discharge.`,
    };
  }
  if (admit && admit > now) {
    return {
      state: "pre_admission",
      label: "Pre-admission · Locked",
      color: "#D97706",
      canEdit: false,
      reason: `Admission scheduled for ${new Date(admit).toLocaleString("en-IN")} — editable once admitted.`,
    };
  }
  if (admit) {
    return {
      state: "active",
      label: "Active · Editable",
      color: "#059669",
      canEdit: true,
      reason: `Admitted on ${new Date(admit).toLocaleDateString("en-IN")} — edits accepted.`,
    };
  }
  return {
    state: "unknown", label: "No admission data",
    color: "#6b7280", canEdit: false, reason: "",
  };
}
