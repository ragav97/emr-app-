import React from "react";
import {
  IdentificationCard, Stamp, DownloadSimple, ShieldCheck, Eye,
} from "@phosphor-icons/react";
import { useAuth } from "../../lib/AuthContext";

const ROLE_ACCESS = {
  admin:            { level: "Full Access",       color: "#059669" },
  consultant:       { level: "Full Access",       color: "#059669" },
  senior_resident:  { level: "Clinical Write",    color: "#0B3B40" },
  doctor:           { level: "Clinical Write",    color: "#0B3B40" },
  nurse:            { level: "Nursing Access",    color: "#0d7e7e" },
  intern:           { level: "Read + Limited",    color: "#D97706" },
  allied_health:    { level: "Read Only",         color: "#6b7280" },
};

/**
 * Top sticky header: demographics, UHID, Ward/Bed, RBAC badge,
 * and primary actions (Sign & Approve All + Export PDF).
 */
export default function MasterHeader({
  patient, unapprovedCount, onSignApproveAll, onExportPdf, busySign, busyExport,
}) {
  const { user } = useAuth();
  const access = ROLE_ACCESS[user?.role] || ROLE_ACCESS.allied_health;

  return (
    <header
      className="sticky top-[64px] z-20 glass-header -mx-4 md:-mx-8 px-4 md:px-8 py-3 border-b"
      style={{ borderColor: "var(--border)" }}
      data-testid="master-header"
    >
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div className="flex items-baseline gap-3 flex-wrap min-w-0">
          <h1
            className="text-2xl md:text-3xl truncate"
            style={{ fontFamily: "Instrument Serif", lineHeight: 1 }}
            data-testid="master-patient-name"
          >
            {patient?.name}
          </h1>
          <span className="chip chip-primary font-mono" data-testid="master-uhid">
            <IdentificationCard size={11} className="inline mr-1" />
            {patient?.uhid}
          </span>
          <span className="text-sm" style={{ color: "var(--ink-2)" }}>
            {patient?.age}{patient?.gender ? ` ${patient.gender}` : ""}
          </span>
          <span className="text-sm" style={{ color: "var(--ink-2)" }}>
            · Ward <span className="uppercase font-medium">{patient?.ward_id}</span>
            {" "}· Bed <span className="font-mono">{patient?.bed}</span>
          </span>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <span
            className="px-2.5 py-1 rounded-md text-[11px] font-medium flex items-center gap-1.5"
            style={{
              background: `${access.color}15`,
              color: access.color,
              border: `1px solid ${access.color}40`,
            }}
            title={`Role: ${user?.role}`}
            data-testid="rbac-badge"
          >
            <ShieldCheck size={12} weight="fill" /> {access.level}
          </span>

          <button
            onClick={onSignApproveAll}
            disabled={busySign || !unapprovedCount}
            className="btn-primary text-sm disabled:opacity-50"
            data-testid="sign-approve-all-btn"
            title={
              unapprovedCount
                ? `Sign ${unapprovedCount} unapproved note(s)`
                : "All notes approved"
            }
          >
            <Stamp size={14} weight="fill" />
            {busySign ? "Signing…" : `Sign & Approve All${unapprovedCount ? ` (${unapprovedCount})` : ""}`}
          </button>

          <button
            onClick={onExportPdf}
            disabled={busyExport}
            className="btn-secondary text-sm disabled:opacity-50"
            data-testid="export-pdf-btn"
          >
            <DownloadSimple size={14} weight="bold" />
            {busyExport ? "Exporting…" : "Export PDF"}
          </button>
        </div>
      </div>

      {patient?.diagnosis_summary && (
        <div
          className="mt-2 text-xs flex items-center gap-1.5"
          style={{ color: "var(--ink-3)" }}
        >
          <Eye size={11} /> {patient.diagnosis_summary}
        </div>
      )}
    </header>
  );
}
