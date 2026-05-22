import React from "react";
import RoleGuard from "../RoleGuard";
import { Receipt, Shield, FirstAidKit } from "@phosphor-icons/react";

/**
 * OthersTab — RBAC-guarded access to billing, insurance and nurses' chart
 * summaries (kept behind admin/consultant to preserve clinical focus).
 */
export default function OthersTab() {
  return (
    <RoleGuard
      allowedRoles={["admin", "consultant"]}
      fallbackMessage="Billing, insurance & nurses' chart summaries are restricted to admin/consultant to preserve clinical focus."
    >
      <div className="space-y-3">
        <OtherRow
          icon={Receipt} title="Billing"
          subtitle="IP bill, investigations, pharmacy, consultancy"
          statusLabel="3 items pending" testid="others-billing"
        />
        <OtherRow
          icon={Shield} title="Insurance"
          subtitle="Pre-auth, cashless approval, TPA"
          statusLabel="Pre-auth approved" testid="others-insurance"
        />
        <OtherRow
          icon={FirstAidKit} title="Nurses' Chart"
          subtitle="Shift summaries, I/O chart, turning log"
          statusLabel="Up to date" testid="others-nurses"
        />
      </div>
    </RoleGuard>
  );
}

function OtherRow({ icon: Icon, title, subtitle, statusLabel, testid }) {
  return (
    <div
      className="card-flat p-4 flex items-center gap-4 hover:-translate-y-[1px] transition-transform cursor-pointer"
      data-testid={testid}
    >
      <div
        className="w-11 h-11 rounded-md flex items-center justify-center shrink-0"
        style={{ background: "var(--primary)", color: "var(--inverse)" }}
      >
        <Icon size={20} weight="duotone" />
      </div>
      <div className="flex-1 min-w-0">
        <div className="font-medium">{title}</div>
        <div className="text-xs" style={{ color: "var(--ink-3)" }}>{subtitle}</div>
      </div>
      <span className="chip text-[11px]">{statusLabel}</span>
    </div>
  );
}
