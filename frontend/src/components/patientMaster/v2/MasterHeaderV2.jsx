import React from "react";
import { Link } from "react-router-dom";
import {
  Phone, EnvelopeSimple, Warning, VideoCamera, ChatsCircle,
  NotePencil, DownloadSimple, Stamp,
} from "@phosphor-icons/react";
import { useAuth } from "../../../lib/AuthContext";
import { derivePatientLock } from "./lockState";

/**
 * MasterHeaderV2 — clean, roomy patient header inspired by a modern EHR card.
 *
 *  Row 1: [Avatar]  Name  ·IP/OP chip·  Active chip       [Virtual Visit] [Chat] [New Visit]
 *  Row 2:           64 Y / Male  ·  UHID NA…  ·  +91 …  ·  email
 *  Row 3:           Allergies: Penicillin, Sulfa drugs   (red strip)
 *
 * Old action chips (Lock, RBAC, Sign-All, Export) are kept as a slim secondary
 * strip below so power-user workflows don't regress.
 */
export default function MasterHeaderV2({
  patient, unapprovedCount, onSignApproveAll, onExportPdf, busySign, busyExport,
}) {
  const { user } = useAuth();
  const lock = derivePatientLock(patient);

  const initials = (patient?.name || "")
    .split(" ")
    .map((p) => p[0])
    .filter(Boolean)
    .slice(0, 2)
    .join("")
    .toUpperCase();

  const admissionType = patient?.discharge_date ? "OP" : "IP";
  const allergies = patient?.admission_record?.allergies
    || patient?.allergies
    || "";

  return (
    <header
      className="rounded-xl px-5 md:px-7 py-5 mb-4"
      style={{
        background: "var(--surface)",
        border: "1px solid var(--border)",
      }}
      data-testid="master-v2-header"
    >
      {/* Row 1 — identity + primary actions */}
      <div className="flex items-start gap-4">
        <div
          className="w-14 h-14 rounded-full flex items-center justify-center text-lg font-semibold shrink-0"
          style={{
            background: "var(--primary)15",
            color: "var(--primary)",
            border: "1px solid var(--primary)30",
          }}
        >
          {initials || "–"}
        </div>

        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <h1
              className="truncate"
              style={{
                fontFamily: "Instrument Serif",
                fontSize: "32px",
                lineHeight: 1.05,
              }}
              data-testid="master-v2-name"
            >
              {patient?.name || "—"}
            </h1>
            <span
              className="px-1.5 py-0.5 rounded text-[10px] font-medium tracking-wider"
              style={{
                background: "rgba(11,59,64,0.08)",
                color: "var(--primary)",
                border: "1px solid rgba(11,59,64,0.15)",
              }}
              data-testid="master-v2-type"
            >
              {admissionType}
            </span>
            <span
              className="px-2 py-0.5 rounded text-[11px] font-medium"
              style={{
                background: `${lock.color}15`,
                color: lock.color,
                border: `1px solid ${lock.color}40`,
              }}
              title={lock.reason}
              data-testid="lock-state-badge"
            >
              {lock.state === "active" ? "Active" : lock.label}
            </span>
          </div>

          {/* Row 2 — meta strip */}
          <div
            className="mt-2 flex items-center gap-4 text-sm flex-wrap"
            style={{ color: "var(--ink-2)" }}
          >
            <span>
              {patient?.age ?? "—"} Y / {patient?.gender || "—"}
            </span>
            <span className="font-mono text-[13px]">
              <span style={{ color: "var(--ink-3)" }}>UHID:</span>{" "}
              {patient?.uhid || "—"}
            </span>
            {patient?.phone && (
              <span className="flex items-center gap-1 font-mono text-[13px]">
                <Phone size={12} /> {patient.phone}
              </span>
            )}
            {patient?.email && (
              <span className="flex items-center gap-1 text-[13px]">
                <EnvelopeSimple size={12} /> {patient.email}
              </span>
            )}
            <span style={{ color: "var(--ink-3)" }}>
              · Bed <span className="font-mono">{patient?.bed || "—"}</span> ·{" "}
              <span className="uppercase">{patient?.ward_id || "—"}</span>
            </span>
          </div>

          {/* Row 3 — allergies */}
          {allergies && (
            <div
              className="mt-3 flex items-center gap-1.5 text-sm"
              style={{ color: "var(--critical)" }}
              data-testid="master-v2-allergies"
            >
              <Warning size={14} weight="fill" />
              <span className="font-medium">Allergies: </span>
              <span>{allergies}</span>
            </div>
          )}
        </div>

        {/* Primary actions */}
        <div className="flex items-center gap-2 shrink-0">
          <button
            className="btn-secondary text-sm"
            data-testid="master-v2-virtual-visit"
            title="Coming soon"
          >
            <VideoCamera size={14} /> Virtual Visit
          </button>
          <Link
            to={`/chat?patient=${patient?.id || ""}`}
            className="btn-secondary text-sm"
            data-testid="master-v2-chat"
          >
            <ChatsCircle size={14} /> Chat
          </Link>
          <button
            className="btn-primary text-sm"
            data-testid="master-v2-new-visit"
            title="Add a new clinical entry (progress note, vitals, …)"
          >
            <NotePencil size={14} weight="fill" /> New Visit
          </button>
        </div>
      </div>

      {/* Secondary strip — sign-all + export + lock rationale (power users) */}
      {(unapprovedCount > 0 || !lock.canEdit) && (
        <div
          className="mt-4 pt-3 flex items-center justify-between gap-3 flex-wrap"
          style={{ borderTop: "1px dashed var(--border)" }}
        >
          <div className="text-[11px]" style={{ color: lock.color }}>
            {!lock.canEdit ? lock.reason : `${unapprovedCount} unsigned note(s) in this record`}
          </div>
          <div className="flex items-center gap-2">
            {unapprovedCount > 0 && (
              <button
                onClick={onSignApproveAll}
                disabled={busySign || !lock.canEdit}
                className="btn-primary text-xs disabled:opacity-50"
                data-testid="sign-approve-all-v2"
              >
                <Stamp size={12} weight="fill" />
                {busySign ? "Signing…" : `Sign & Approve (${unapprovedCount})`}
              </button>
            )}
            <button
              onClick={onExportPdf}
              disabled={busyExport}
              className="btn-secondary text-xs disabled:opacity-50"
              data-testid="export-pdf-v2"
            >
              <DownloadSimple size={12} weight="bold" />
              {busyExport ? "Exporting…" : "Export PDF"}
            </button>
          </div>
        </div>
      )}
    </header>
  );
}
