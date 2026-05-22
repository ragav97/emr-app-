import React, { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../../../../lib/api";
import { derivePatientLock } from "../lockState";
import { formatStamp } from "../../EntryStampFooter";
import {
  Pill, CaretLeft, CaretRight, Info, CheckCircle,
} from "@phosphor-icons/react";

const DAY = 24 * 60 * 60 * 1000;

/**
 * TAB 3 — Drug Chart. ICU-style 7-day horizontal grid. Green = administered,
 * white = pending, gray = inactive. Tooltips show exact timestamps.
 */
export default function DrugChartTab({ patientId, patient }) {
  const lock = derivePatientLock(patient);
  const [orders, setOrders] = useState([]);
  const [anchor, setAnchor] = useState(() => {
    const d = new Date(); d.setHours(0, 0, 0, 0);
    d.setDate(d.getDate() - 6);  // 7 days ending today
    return d.getTime();
  });

  const reload = useCallback(async () => {
    try {
      const r = await api.get(`/drug-orders/${patientId}`);
      setOrders((r.data || []).filter((o) => o.included_in_chart !== false));
    } catch (e) {
      console.warn("[DrugChartTab] /drug-orders reload failed:", e);
    }
  }, [patientId]);
  useEffect(() => { reload(); }, [reload]);

  const days = useMemo(
    () => Array.from({ length: 7 }, (_, i) => new Date(anchor + i * DAY)),
    [anchor]
  );

  const administer = async (orderId) => {
    if (!lock.canEdit) return;
    try {
      await api.post(`/drug-orders/${orderId}/administer`, { status: "given" });
      reload();
    } catch (e) {
      console.warn("[DrugChartTab] /drug-orders reload failed:", e);
    }
  };

  return (
    <div className="space-y-4" data-testid="drug-chart-tab">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div className="flex items-center gap-2">
          <Pill size={18} weight="duotone" style={{ color: "var(--primary)" }} />
          <h3 className="text-lg">Drug Chart — 7-day ICU timeline</h3>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setAnchor((a) => a - 7 * DAY)}
            className="btn-secondary text-xs" data-testid="drug-chart-prev"
          >
            <CaretLeft size={12} /> Previous week
          </button>
          <button
            onClick={() => setAnchor((a) => a + 7 * DAY)}
            className="btn-secondary text-xs" data-testid="drug-chart-next"
          >
            Next week <CaretRight size={12} />
          </button>
        </div>
      </div>

      {orders.length === 0 ? (
        <div className="card-flat p-8 text-center text-sm" style={{ color: "var(--ink-3)" }}>
          No active drug orders. Add an order under <strong>Overview → Initial Drug Orders</strong>.
        </div>
      ) : (
        <div className="card-flat overflow-x-auto">
          <table className="w-full text-sm" data-testid="drug-chart-grid">
            <thead>
              <tr style={{ background: "var(--surface-2)" }}>
                <th className="sticky left-0 px-3 py-2 text-left text-[11px] uppercase tracking-wider font-medium min-w-[220px]"
                  style={{ background: "var(--surface-2)" }}>
                  Drug · Dose · Route · Freq
                </th>
                {days.map((d) => (
                  <th key={d.toISOString()} className="px-2 py-2 text-center text-[10px] uppercase font-medium">
                    <div style={{ color: "var(--ink-3)" }}>
                      {d.toLocaleDateString("en-IN", { weekday: "short" })}
                    </div>
                    <div className="font-mono" style={{ color: "var(--ink)" }}>
                      {d.toLocaleDateString("en-IN", { day: "2-digit", month: "short" })}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <DrugRow key={o.id} order={o} days={days}
                  onAdminister={() => administer(o.id)} canEdit={lock.canEdit} />
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="flex items-center gap-4 flex-wrap text-[11px] px-1"
        style={{ color: "var(--ink-3)" }}>
        <Legend color="#059669" label="Administered" />
        <Legend color="#ffffff" border="#cbd5e0" label="Pending (active)" />
        <Legend color="#e5e7eb" label="Not active on this day" />
        <div className="flex items-center gap-1">
          <Info size={11} /> Hover a cell to see exact timestamps.
        </div>
      </div>
    </div>
  );
}

function DrugRow({ order, days, onAdminister, canEdit }) {
  const start = order.start_time ? new Date(order.start_time).getTime() : null;
  const stop  = order.stop_time  ? new Date(order.stop_time).getTime()
               : start && order.duration_days ? start + order.duration_days * DAY : null;

  return (
    <tr className="border-t" style={{ borderColor: "var(--border)" }}>
      <td className="sticky left-0 px-3 py-2 align-top" style={{ background: "var(--bg)" }}>
        <div className="font-medium">{order.drug}</div>
        <div className="text-[11px] font-mono" style={{ color: "var(--ink-3)" }}>
          {order.dose} · {order.route} · {order.frequency}
        </div>
        {order.indication && (
          <div className="text-[10px] mt-0.5" style={{ color: "var(--ink-3)" }}>
            Indication: {order.indication}
          </div>
        )}
      </td>
      {days.map((d) => {
        const dayStart = d.getTime();
        const dayEnd = dayStart + DAY;
        const dayKey = d.toISOString();
        const active = (!start || start < dayEnd) && (!stop || stop >= dayStart) && order.status === "active";
        const given = (order.administrations || []).filter((a) => {
          const t = new Date(a.timestamp).getTime();
          return a.status === "given" && t >= dayStart && t < dayEnd;
        });
        return (
          <td key={dayKey} className="p-1 text-center">
            {active ? (
              given.length > 0 ? (
                <div
                  className="h-7 rounded-md mx-auto flex items-center justify-center cursor-default"
                  style={{ background: "#059669", color: "white", width: 28 }}
                  title={given.map((a) => `✓ ${formatStamp(a.timestamp)} — ${a.nurse_name}`).join("\n")}
                  data-testid={`drug-cell-${order.id}-${dayKey}-given`}
                >
                  <CheckCircle size={13} weight="fill" />
                </div>
              ) : (
                <button
                  onClick={canEdit ? onAdminister : null}
                  disabled={!canEdit}
                  className="h-7 rounded-md border-2 border-dashed mx-auto hover:bg-green-50 disabled:cursor-not-allowed disabled:opacity-50"
                  style={{ width: 28, borderColor: "#cbd5e0", background: "white" }}
                  title={canEdit ? "Click to mark given" : "Locked — cannot edit"}
                  data-testid={`drug-cell-${order.id}-${dayKey}-pending`}
                />
              )
            ) : (
              <div className="h-[3px] rounded mx-auto" style={{ background: "#e5e7eb", width: 28 }}
                title="Not active on this day" />
            )}
          </td>
        );
      })}
    </tr>
  );
}

function Legend({ color, border, label }) {
  return (
    <div className="flex items-center gap-1">
      <span className="w-4 h-4 rounded" style={{ background: color, border: border ? `1px solid ${border}` : undefined }} />
      <span>{label}</span>
    </div>
  );
}
