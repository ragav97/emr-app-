import React from "react";
import { CheckCircle, Clock, User, Stamp } from "@phosphor-icons/react";

/**
 * Strict NABH-style footer: `Entered by … on …` + `Approved by … on …`.
 * Shows a yellow "In Progress" badge when `approvedBy` is missing.
 */
export default function EntryStampFooter({
  enteredBy, enteredAt, approvedBy, approvedAt, compact = false, testid,
}) {
  const approved = !!approvedBy;
  const size = compact ? "text-[10px]" : "text-[11px]";

  return (
    <div
      className={`mt-3 pt-2.5 border-t flex items-center justify-between flex-wrap gap-2 ${size}`}
      style={{ borderColor: "var(--border)", color: "var(--ink-3)" }}
      data-testid={testid || "entry-stamp-footer"}
    >
      <div className="flex items-center gap-1.5 flex-wrap">
        <User size={11} />
        <span>
          Entered by <strong style={{ color: "var(--ink-2)" }}>{enteredBy || "—"}</strong>
          {enteredAt && (
            <> on <span className="font-mono">{fmt(enteredAt)}</span></>
          )}
        </span>
      </div>
      <div className="flex items-center gap-1.5 flex-wrap">
        {approved ? (
          <>
            <CheckCircle size={11} weight="fill" color="var(--safe)" />
            <span>
              Approved by{" "}
              <strong style={{ color: "var(--ink-2)" }}>{approvedBy}</strong>
              {approvedAt && <> on <span className="font-mono">{fmt(approvedAt)}</span></>}
            </span>
          </>
        ) : (
          <span
            className="px-2 py-0.5 rounded-md font-medium flex items-center gap-1"
            style={{
              background: "rgba(217,119,6,0.12)",
              color: "#a16207",
              border: "1px solid rgba(217,119,6,0.35)",
            }}
            data-testid="in-progress-badge"
          >
            <Clock size={10} weight="fill" /> In Progress
          </span>
        )}
      </div>
    </div>
  );
}

function fmt(iso) {
  try {
    return new Date(iso).toLocaleString("en-IN", {
      day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

export { fmt as formatStamp };

/** Tiny inline "In Progress" pill for standalone use. */
export function InProgressPill() {
  return (
    <span
      className="chip text-[10px] flex items-center gap-1"
      style={{
        background: "rgba(217,119,6,0.12)",
        color: "#a16207",
        border: "1px solid rgba(217,119,6,0.35)",
      }}
    >
      <Clock size={10} weight="fill" /> In Progress
    </span>
  );
}

/** Small "e-signed" stamp to show within headers. */
export function SignedStamp({ signer }) {
  return (
    <span className="chip chip-safe text-[10px] flex items-center gap-1" title={signer}>
      <Stamp size={10} weight="fill" /> e-signed
    </span>
  );
}
