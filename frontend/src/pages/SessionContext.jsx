import React from "react";
import { useAuth } from "../lib/AuthContext";
import { Pulse, MapPin, ShieldCheck, Fingerprint, Stamp, IdentificationCard, BellRinging } from "@phosphor-icons/react";

export default function SessionContext() {
  const { user, session, delegation } = useAuth();

  const rows = [
    { label: "Location", value: session?.in_geofence ? "Inside hospital" : "Outside geofence", icon: MapPin, tone: session?.in_geofence ? "ok" : "warn" },
    { label: "Remote write", value: session?.can_write_remote ? "Allowed" : "Requires delegation", icon: ShieldCheck, tone: session?.can_write_remote ? "ok" : "warn" },
    { label: "Face enrolled", value: user?.face_enrolled ? `Yes (${user?.face_descriptor_dim}-d)` : "Not enrolled", icon: Fingerprint, tone: user?.face_enrolled ? "ok" : "warn" },
    { label: "Aadhaar factor", value: user?.aadhaar_enrolled ? user?.aadhaar_last4_masked : "Not enrolled", icon: IdentificationCard, tone: user?.aadhaar_enrolled ? "ok" : "warn" },
    { label: "Active delegation", value: delegation ? "Active" : "None", icon: Stamp, tone: delegation ? "ok" : "muted" },
    { label: "Push notifications", value: "Check /escalation to enable", icon: BellRinging, tone: "muted" },
  ];

  return (
    <div className="space-y-6" data-testid="session-context-page">
      <div>
        <div className="label-micro mb-1 flex items-center gap-2"><Pulse size={12} weight="fill" /> Your session</div>
        <h1 className="text-4xl" style={{ fontFamily: "Instrument Serif" }}>Session Context</h1>
        <p className="text-sm mt-1" style={{ color: "var(--ink-2)" }}>
          Who you are, where you are, and what you can do right now.
        </p>
      </div>

      <div className="card-flat p-5">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {rows.map((r) => (
            <div key={r.label} className="flex items-start gap-3 py-2" data-testid={`ctx-${r.label.toLowerCase().replace(/\s+/g, "-")}`}>
              <div
                className="w-9 h-9 rounded-md flex items-center justify-center shrink-0"
                style={{
                  background: r.tone === "ok" ? "rgba(13,126,126,0.12)" : r.tone === "warn" ? "rgba(212,105,31,0.12)" : "var(--surface-2)",
                  color: r.tone === "ok" ? "#0d7e7e" : r.tone === "warn" ? "#d4691f" : "var(--ink-3)",
                }}
              >
                <r.icon size={16} weight="fill" />
              </div>
              <div>
                <div className="label-micro">{r.label}</div>
                <div className="text-sm">{r.value}</div>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="card-flat p-5">
        <div className="label-micro mb-2">Account</div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
          <div>
            <div className="text-xs" style={{ color: "var(--ink-3)" }}>Name</div>
            <div>{user?.name}</div>
          </div>
          <div>
            <div className="text-xs" style={{ color: "var(--ink-3)" }}>Email</div>
            <div className="font-mono text-xs">{user?.email}</div>
          </div>
          <div>
            <div className="text-xs" style={{ color: "var(--ink-3)" }}>Role</div>
            <div className="capitalize">{user?.role?.replace("_", " ")}</div>
          </div>
          <div>
            <div className="text-xs" style={{ color: "var(--ink-3)" }}>Employee ID</div>
            <div className="font-mono text-xs">{user?.employee_id || "—"}</div>
          </div>
          <div>
            <div className="text-xs" style={{ color: "var(--ink-3)" }}>Department</div>
            <div>{user?.department || "—"}</div>
          </div>
          <div>
            <div className="text-xs" style={{ color: "var(--ink-3)" }}>On-call wards</div>
            <div className="text-xs font-mono">
              {(user?.assigned_wards || []).length ? user.assigned_wards.join(", ") : "all wards"}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
