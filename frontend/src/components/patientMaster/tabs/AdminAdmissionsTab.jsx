import React, { useEffect, useState } from "react";
import { api, API } from "../../../lib/api";
import RoleGuard from "../../RoleGuard";
import DischargeSummaryGenerator from "../DischargeSummaryGenerator";
import { formatStamp } from "../EntryStampFooter";
import {
  ArrowRight, Bed, DoorOpen, SignOut, DownloadSimple, FileText, Info,
} from "@phosphor-icons/react";

const ICONS = {
  ADMISSION: Bed,
  TRANSFER:  ArrowRight,
  DISCHARGE: DoorOpen,
  DEFAULT:   Info,
};

/**
 * TAB 5 — Admin / Admissions (RoleGuard: admin, consultant only).
 * Shows Admission → Transfer → Discharge events + the Discharge Summary Generator.
 */
export default function AdminAdmissionsTab({ patient, onRefresh }) {
  return (
    <RoleGuard
      allowedRoles={["admin", "consultant"]}
      fallbackMessage="Admission and discharge administration is restricted to admins and consultants."
    >
      <AdminContent patient={patient} onRefresh={onRefresh} />
    </RoleGuard>
  );
}

function AdminContent({ patient, onRefresh }) {
  const [events, setEvents] = useState([]);
  const [discharges, setDischarges] = useState([]);
  const [userMap, setUserMap] = useState({});
  const [forbidden, setForbidden] = useState(false);

  const reload = async () => {
    try {
      const [auditRes, dischRes, usersRes] = await Promise.allSettled([
        api.get("/audit-logs", {
          params: { resource_id: patient.id, limit: 200 },
        }),
        api.get(`/discharge/patient/${patient.id}`),
        api.get("/users").catch(() => ({ data: [] })),
      ]);

      if (usersRes.status === "fulfilled") {
        const m = {};
        (usersRes.value.data || []).forEach((u) => { m[u.id] = u.name; });
        setUserMap(m);
      }

      if (auditRes.status === "fulfilled") {
        setForbidden(false);
        const filtered = (auditRes.value.data || []).filter((e) => {
          // Include lifecycle-relevant events only; drop noisy VIEWs unless they are on a lifecycle resource.
          if (["DISCHARGE_SUMMARY", "ADMISSION", "TRANSFER"].includes(e.resource_type)) return true;
          if (e.resource_type === "PATIENT" && ["CREATE", "EDIT", "SOFT_DELETE"].includes(e.action_type)) return true;
          return false;
        });
        setEvents(filtered);
      } else if (auditRes.reason?.response?.status === 403) {
        setForbidden(true);
      }

      if (dischRes.status === "fulfilled") {
        setDischarges(dischRes.value.data || []);
      }
    } catch (e) { /* noop */ }
  };

  useEffect(() => { reload(); }, [patient.id]); // eslint-disable-line

  const resolveName = (e) =>
    e.user_name || userMap[e.user_id] || (e.user_id ? e.user_id.slice(0, 8) : "System");

  const timelineEvents = [
    ...(patient.admission_date
      ? [{
          id: "admission-seed",
          action_type: "ADMISSION",
          resource_type: "ADMISSION",
          timestamp: patient.admission_date,
          metadata: { ward: patient.ward_id, bed: patient.bed },
          user_name: "Admission desk",
        }]
      : []),
    ...events.map((e) => ({ ...e, user_name: resolveName(e) })),
    ...discharges.map((d) => ({
      id: `disch-${d.id}`,
      action_type: "DISCHARGE",
      resource_type: "DISCHARGE_SUMMARY",
      resource_id: d.id,
      timestamp: d.created_at,
      metadata: { diagnosis: d.final_diagnosis, condition: d.condition_at_discharge },
      user_name: d.author_name,
    })),
  ].sort((a, b) => (a.timestamp < b.timestamp ? 1 : -1));

  return (
    <div className="space-y-6" data-testid="admin-admissions-tab">
      <section className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <h3 className="text-lg flex items-center gap-2">
            <SignOut size={18} weight="duotone" style={{ color: "var(--primary)" }} />
            Admission · Transfer · Discharge
          </h3>
          <div className="text-xs mt-0.5" style={{ color: "var(--ink-3)" }}>
            End-to-end patient lifecycle — all entries immutably audited.
          </div>
        </div>
        <DischargeSummaryGenerator
          patient={patient}
          onCreated={() => { reload(); onRefresh && onRefresh(); }}
        />
      </section>

      <section>
        {forbidden && (
          <div className="card-flat p-3 mb-3 text-xs flex items-start gap-2"
            style={{ background: "rgba(217,119,6,0.06)", borderColor: "rgba(217,119,6,0.3)" }}
            data-testid="admin-audit-forbidden"
          >
            <Info size={13} color="var(--alert)" weight="fill" />
            Your role can view lifecycle events only; admin-only audit-log scope is masked.
          </div>
        )}

        {timelineEvents.length === 0 ? (
          <div className="card-flat p-8 text-center text-sm" style={{ color: "var(--ink-3)" }}>
            No admission or transfer events recorded yet.
          </div>
        ) : (
          <ol className="space-y-2">
            {timelineEvents.map((e) => <LifecycleRow key={e.id} event={e} />)}
          </ol>
        )}
      </section>

      {discharges.length > 0 && (
        <section>
          <h3 className="text-lg mb-2 flex items-center gap-2">
            <FileText size={18} weight="duotone" style={{ color: "var(--primary)" }} />
            Discharge Summaries ({discharges.length})
          </h3>
          <div className="space-y-2">
            {discharges.map((d) => (
              <div key={d.id}
                className="card-flat p-4 flex items-center justify-between gap-3 flex-wrap"
                data-testid={`discharge-row-${d.id}`}
              >
                <div className="flex-1 min-w-0">
                  <div className="font-medium truncate">{d.final_diagnosis}</div>
                  <div className="text-xs" style={{ color: "var(--ink-3)" }}>
                    Condition: <strong style={{ color: "var(--ink-2)" }}>{d.condition_at_discharge}</strong>
                    {" · "}{d.meds_on_discharge?.length || 0} medicine{d.meds_on_discharge?.length === 1 ? "" : "s"}
                    {" · "}by {d.author_name} on {formatStamp(d.created_at)}
                  </div>
                </div>
                <a
                  href={`${API}/discharge/${d.id}/pdf`} target="_blank" rel="noreferrer"
                  className="btn-secondary text-xs"
                  data-testid={`discharge-pdf-${d.id}`}
                >
                  <DownloadSimple size={12} weight="bold" /> PDF
                </a>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function LifecycleRow({ event }) {
  const key = (event.action_type === "DISCHARGE" || event.resource_type === "DISCHARGE_SUMMARY")
    ? "DISCHARGE"
    : event.action_type === "ADMISSION" ? "ADMISSION"
    : event.action_type === "TRANSFER" ? "TRANSFER"
    : "DEFAULT";
  const Icon = ICONS[key];
  const color = key === "DISCHARGE" ? "var(--safe)" : key === "ADMISSION" ? "var(--primary)" : "var(--alert)";

  return (
    <li className="card-flat p-3 flex items-start gap-3" data-testid={`lifecycle-${event.id}`}>
      <div
        className="w-9 h-9 rounded-md flex items-center justify-center shrink-0"
        style={{ background: `${color}18`, color }}
      >
        <Icon size={16} weight="fill" />
      </div>
      <div className="flex-1 min-w-0">
        <div className="text-sm">
          <strong>{key === "DEFAULT" ? event.action_type : key}</strong>
          {event.metadata?.ward && (
            <> · Ward <span className="uppercase">{event.metadata.ward}</span></>
          )}
          {event.metadata?.bed && <> · Bed <span className="font-mono">{event.metadata.bed}</span></>}
          {event.metadata?.diagnosis && <> · {event.metadata.diagnosis}</>}
        </div>
        <div className="text-[11px] mt-0.5" style={{ color: "var(--ink-3)" }}>
          by <strong style={{ color: "var(--ink-2)" }}>{event.user_name || "—"}</strong>
          {" · "}<span className="font-mono">{formatStamp(event.timestamp)}</span>
        </div>
      </div>
    </li>
  );
}
