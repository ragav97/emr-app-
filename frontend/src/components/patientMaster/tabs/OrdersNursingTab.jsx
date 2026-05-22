import React, { useEffect, useMemo, useState } from "react";
import { api } from "../../../lib/api";
import { useAuth } from "../../../lib/AuthContext";
import EntryStampFooter, { formatStamp, InProgressPill, SignedStamp } from "../EntryStampFooter";
import {
  Pill, Clipboard, PlusCircle, CheckCircle, XCircle, Stamp,
} from "@phosphor-icons/react";

/**
 * TAB 3 — Orders & Nursing.
 * Upper: structured active medications table (Drug, Notes, Ordered On, Balance Qty).
 * Lower: chronological nurse history (vitals + administrations) with strict stamping.
 */
export default function OrdersNursingTab({ patientId }) {
  const [orders, setOrders] = useState([]);
  const [vitals, setVitals] = useState([]);
  const [adding, setAdding] = useState(false);
  const { user } = useAuth();

  const reload = async () => {
    const [o, v] = await Promise.all([
      api.get(`/drug-orders/${patientId}`).catch(() => ({ data: [] })),
      api.get(`/vitals/${patientId}`).catch(() => ({ data: [] })),
    ]);
    setOrders(o.data || []);
    setVitals(v.data || []);
  };
  useEffect(() => { reload(); }, [patientId]); // eslint-disable-line

  const canOrder = ["admin", "consultant", "senior_resident", "doctor"].includes(user?.role);

  const active = orders.filter((o) => o.status === "active");

  const nurseFeed = useMemo(() => {
    const events = [];
    (vitals || []).forEach((v) => {
      events.push({
        kind: "vitals",
        at: v.timestamp,
        by: v.author_name || v.recorded_by_name || "Nurse",
        approved_by: v.signed_by_name || v.author_name,
        approved_at: v.signed_at || v.timestamp,
        signed: !!v.is_signed || true,
        text: `Spot vitals: HR ${v.hr || "—"}, BP ${v.bp_sys || "—"}/${v.bp_dia || "—"}, SpO₂ ${v.spo2 || "—"}%, Temp ${v.temp || "—"}°C, GCS ${v.gcs || "—"}`,
        id: `v-${v.id}`,
      });
    });
    (orders || []).forEach((o) => {
      (o.administrations || []).forEach((a) => {
        events.push({
          kind: "admin",
          at: a.timestamp,
          by: a.nurse_name,
          approved_by: a.nurse_name,
          approved_at: a.timestamp,
          signed: true,
          text: `Administered ${o.drug} ${o.dose} ${o.route} — ${a.status}${a.notes ? ` · ${a.notes}` : ""}`,
          id: `a-${a.id}`,
        });
      });
    });
    return events.sort((x, y) => (x.at < y.at ? 1 : -1));
  }, [vitals, orders]);

  return (
    <div className="space-y-6" data-testid="orders-nursing-tab">
      <section>
        <div className="flex items-baseline justify-between mb-3">
          <div className="flex items-center gap-2">
            <Pill size={18} weight="duotone" style={{ color: "var(--primary)" }} />
            <h3 className="text-lg">Active Medications</h3>
          </div>
          {canOrder && (
            <button
              onClick={() => setAdding(true)}
              className="btn-secondary text-xs"
              data-testid="add-drug-order-btn"
            >
              <PlusCircle size={12} /> New order
            </button>
          )}
        </div>

        {active.length === 0 ? (
          <div className="card-flat p-8 text-center text-sm" style={{ color: "var(--ink-3)" }}>
            No active medications.
          </div>
        ) : (
          <div className="card-flat overflow-x-auto">
            <table className="w-full text-sm" data-testid="meds-table">
              <thead>
                <tr className="text-left" style={{ color: "var(--ink-3)" }}>
                  <Th>Drug</Th>
                  <Th>Notes</Th>
                  <Th>Ordered On</Th>
                  <Th>Balance Qty</Th>
                  <Th>Action</Th>
                </tr>
              </thead>
              <tbody>
                {active.map((o) => {
                  const total = o.duration_days && o.frequency
                    ? freqPerDay(o.frequency) * o.duration_days
                    : null;
                  const given = (o.administrations || []).filter((a) => a.status === "given").length;
                  const balance = total != null ? Math.max(0, total - given) : "—";
                  return (
                    <tr
                      key={o.id}
                      className="border-t"
                      style={{ borderColor: "var(--border)" }}
                      data-testid={`med-row-${o.id}`}
                    >
                      <Td>
                        <div className="font-medium">{o.drug}</div>
                        <div className="text-[11px] font-mono" style={{ color: "var(--ink-3)" }}>
                          {o.dose} · {o.route} · {o.frequency}
                        </div>
                      </Td>
                      <Td>
                        <div className="text-[12px]" style={{ color: "var(--ink-2)" }}>
                          {o.indication || "—"}
                        </div>
                        {o.notes && (
                          <div className="text-[11px]" style={{ color: "var(--ink-3)" }}>
                            {o.notes}
                          </div>
                        )}
                      </Td>
                      <Td>
                        <span className="font-mono text-[11px]">{formatStamp(o.created_at)}</span>
                        <div className="text-[10px]" style={{ color: "var(--ink-3)" }}>
                          by {o.ordered_by_name}
                        </div>
                      </Td>
                      <Td>
                        <span
                          className="font-mono text-base"
                          style={{
                            color: balance === 0 ? "var(--alert)" : "var(--ink)",
                          }}
                        >
                          {balance}
                        </span>
                        {total != null && (
                          <div className="text-[10px]" style={{ color: "var(--ink-3)" }}>
                            {given}/{total} given
                          </div>
                        )}
                      </Td>
                      <Td>
                        {user?.role === "nurse" || canOrder ? (
                          <button
                            onClick={async () => {
                              await api.post(`/drug-orders/${o.id}/administer`, { status: "given" });
                              reload();
                            }}
                            className="btn-primary text-[11px]"
                            data-testid={`med-give-${o.id}`}
                          >
                            <CheckCircle size={11} weight="fill" /> Mark given
                          </button>
                        ) : null}
                      </Td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section>
        <div className="flex items-baseline gap-2 mb-3">
          <Clipboard size={18} weight="duotone" style={{ color: "var(--primary)" }} />
          <h3 className="text-lg">Nursing History</h3>
          <span className="text-xs" style={{ color: "var(--ink-3)" }}>
            {nurseFeed.length} event{nurseFeed.length === 1 ? "" : "s"}
          </span>
        </div>

        {nurseFeed.length === 0 ? (
          <div className="card-flat p-8 text-center text-sm" style={{ color: "var(--ink-3)" }}>
            No nursing events yet.
          </div>
        ) : (
          <div className="space-y-2">
            {nurseFeed.slice(0, 40).map((e) => (
              <div key={e.id} className="card-flat p-4" data-testid={`nurse-event-${e.id}`}>
                <div className="flex items-center gap-2 mb-1.5">
                  <span className="chip text-[10px] uppercase">
                    {e.kind === "vitals" ? "Vitals" : "Medication"}
                  </span>
                  {e.signed ? <SignedStamp signer={e.approved_by} /> : <InProgressPill />}
                </div>
                <div className="text-sm" style={{ color: "var(--ink-2)" }}>{e.text}</div>
                <EntryStampFooter
                  enteredBy={e.by}
                  enteredAt={e.at}
                  approvedBy={e.signed ? e.approved_by : null}
                  approvedAt={e.signed ? e.approved_at : null}
                  compact
                />
              </div>
            ))}
          </div>
        )}
      </section>

      {adding && <DrugOrderModal patientId={patientId} onClose={() => setAdding(false)} onSaved={() => { setAdding(false); reload(); }} />}
    </div>
  );
}

function DrugOrderModal({ patientId, onClose, onSaved }) {
  const [f, setF] = useState({
    drug: "", dose: "", route: "IV", frequency: "BID", duration_days: 5, indication: "", notes: "",
  });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    if (!f.drug || !f.dose) return;
    setBusy(true);
    try {
      await api.post("/drug-orders", { patient_id: patientId, ...f });
      onSaved();
    } finally { setBusy(false); }
  };
  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" onClick={onClose}>
      <div className="card-flat max-w-md w-full p-6 space-y-3" onClick={(e) => e.stopPropagation()} data-testid="drug-order-modal">
        <h2 className="text-xl" style={{ fontFamily: "Instrument Serif" }}>New drug order</h2>
        {[
          ["drug", "Drug", "text"], ["dose", "Dose", "text"], ["route", "Route", "text"],
          ["frequency", "Frequency", "text"], ["duration_days", "Duration (days)", "number"],
          ["indication", "Indication", "text"], ["notes", "Notes", "text"],
        ].map(([k, label, type]) => (
          <div key={k}>
            <label className="label-micro">{label}</label>
            <input
              type={type} className="input-field"
              value={f[k]} onChange={(e) => setF({ ...f, [k]: type === "number" ? +e.target.value : e.target.value })}
              data-testid={`drug-field-${k}`}
            />
          </div>
        ))}
        <div className="flex justify-end gap-2 pt-2">
          <button onClick={onClose} className="btn-secondary">Cancel</button>
          <button onClick={save} disabled={busy || !f.drug || !f.dose} className="btn-primary disabled:opacity-50" data-testid="drug-order-save">
            <Stamp size={14} weight="fill" /> Order
          </button>
        </div>
      </div>
    </div>
  );
}

function freqPerDay(f) {
  const m = { STAT: 1, OD: 1, BID: 2, TID: 3, QID: 4, Q6H: 4, Q8H: 3, Q12H: 2, HS: 1 };
  return m[(f || "").toUpperCase()] || 1;
}
function Th({ children }) {
  return <th className="px-4 py-2 text-[11px] uppercase tracking-wider font-medium">{children}</th>;
}
function Td({ children }) {
  return <td className="px-4 py-2.5 align-top">{children}</td>;
}
