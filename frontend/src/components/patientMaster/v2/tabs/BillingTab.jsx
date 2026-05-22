import React, { useCallback, useEffect, useState } from "react";
import { api } from "../../../../lib/api";
import { formatStamp } from "../../EntryStampFooter";
import RoleGuard from "../../../RoleGuard";
import {
  CurrencyInr, Plus, Warning, CheckCircle, Clock, XCircle, Shield, Wallet,
} from "@phosphor-icons/react";

const CLAIM_STATUS = {
  submitted: { color: "#2563eb", icon: Clock },
  approved:  { color: "#059669", icon: CheckCircle },
  pending:   { color: "#D97706", icon: Clock },
  rejected:  { color: "#dc2626", icon: XCircle },
  paid:      { color: "#059669", icon: CheckCircle },
};

/**
 * TAB 6 — Billing (Transaction Ledger). RoleGuard: admin, consultant.
 */
export default function BillingTab({ patientId }) {
  return (
    <RoleGuard allowedRoles={["admin", "consultant"]}
      fallbackMessage="Billing is restricted to admin and consultant roles.">
      <BillingContent patientId={patientId} />
    </RoleGuard>
  );
}

function BillingContent({ patientId }) {
  const [snap, setSnap] = useState(null);
  const [showTxn, setShowTxn] = useState(null); // 'charge' | 'payment' | null
  const [showClaim, setShowClaim] = useState(false);
  const [showInsurance, setShowInsurance] = useState(false);

  const reload = useCallback(async () => {
    try {
      const r = await api.get(`/billing/patient/${patientId}`);
      setSnap(r.data);
    } catch (e) {
      console.warn("[BillingTab] /billing/patient fetch failed:", e);
    }
  }, [patientId]);
  useEffect(() => { reload(); }, [reload]);

  if (!snap) {
    return <div className="card-flat p-8 text-center text-sm" style={{ color: "var(--ink-3)" }}>
      Loading billing…
    </div>;
  }

  const { summary, ledger, claims, insurance } = snap;
  const deductibleProgress = insurance && insurance.deductible
    ? Math.min(100, (insurance.deductible_met / insurance.deductible) * 100) : 0;
  const outstanding = summary?.outstanding || 0;

  return (
    <div className="space-y-4" data-testid="billing-tab">
      {/* Summary cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <SummaryCard label="Total Charges" value={summary.total_charges} icon={CurrencyInr} color="#0B3B40" />
        <SummaryCard label="Payments" value={summary.total_payments} icon={Wallet} color="#059669" />
        <SummaryCard
          label="Outstanding" value={outstanding}
          icon={Warning}
          color={outstanding > 0 ? "#dc2626" : "#6b7280"}
          alert={outstanding > 0}
        />
      </div>

      {/* Insurance card */}
      <div className="card-flat p-4 flex items-start gap-3 flex-wrap" data-testid="billing-insurance-card">
        <Shield size={20} weight="duotone" style={{ color: "#059669" }} />
        <div className="flex-1 min-w-0">
          {insurance ? (
            <>
              <div className="text-sm font-medium">
                {insurance.provider} · <span className="font-mono text-[11px]" style={{ color: "var(--ink-3)" }}>
                  {insurance.policy_number}
                </span>
              </div>
              <div className="text-[11px]" style={{ color: "var(--ink-3)" }}>
                Coverage ₹{insurance.coverage_amount?.toLocaleString() || 0}
                {insurance.valid_until && ` · valid till ${insurance.valid_until}`}
              </div>
              <div className="mt-2">
                <div className="flex items-center justify-between text-[11px] mb-0.5">
                  <span>Deductible met</span>
                  <span className="font-mono">
                    ₹{insurance.deductible_met || 0} / ₹{insurance.deductible || 0}
                  </span>
                </div>
                <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "var(--surface-2)" }}>
                  <div style={{ width: `${deductibleProgress}%`, background: "#059669", height: "100%" }} />
                </div>
              </div>
            </>
          ) : (
            <div className="text-sm" style={{ color: "var(--ink-3)" }}>
              No insurance on file.
            </div>
          )}
        </div>
        <button onClick={() => setShowInsurance(true)} className="btn-secondary text-xs"
          data-testid="billing-edit-insurance">
          {insurance ? "Edit" : "Add"} insurance
        </button>
      </div>

      {/* Ledger */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <div className="label-micro">Transaction Ledger</div>
          <div className="flex gap-2">
            <button onClick={() => setShowTxn("charge")} className="btn-secondary text-xs"
              data-testid="billing-add-charge">
              <Plus size={11} /> Charge
            </button>
            <button onClick={() => setShowTxn("payment")} className="btn-primary text-xs"
              data-testid="billing-add-payment">
              <Plus size={11} /> Payment
            </button>
          </div>
        </div>
        {ledger.length === 0 ? (
          <div className="card-flat p-8 text-center text-sm" style={{ color: "var(--ink-3)" }}>
            No transactions yet.
          </div>
        ) : (
          <div className="card-flat overflow-x-auto">
            <table className="w-full text-sm" data-testid="billing-ledger">
              <thead>
                <tr className="text-left" style={{ color: "var(--ink-3)" }}>
                  <Th>Date</Th><Th>Description</Th><Th>Category</Th>
                  <Th align="right">Debit</Th><Th align="right">Credit</Th><Th align="right">Balance</Th>
                </tr>
              </thead>
              <tbody>
                {ledger.map((t) => (
                  <tr key={t.id} className="border-t" style={{ borderColor: "var(--border)" }}
                    data-testid={`billing-txn-${t.id}`}>
                    <Td><span className="font-mono text-[11px]">{formatStamp(t.created_at)}</span></Td>
                    <Td>{t.description}</Td>
                    <Td><span className="chip text-[10px]">{t.category}</span></Td>
                    <Td align="right">
                      {t.kind === "charge" && (
                        <span className="font-mono" style={{ color: "#dc2626" }}>
                          ₹{t.amount.toLocaleString()}
                        </span>
                      )}
                    </Td>
                    <Td align="right">
                      {t.kind === "payment" && (
                        <span className="font-mono" style={{ color: "#059669" }}>
                          ₹{t.amount.toLocaleString()}
                        </span>
                      )}
                    </Td>
                    <Td align="right">
                      <span className="font-mono font-medium">
                        ₹{t.running_balance?.toLocaleString() || 0}
                      </span>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Claims */}
      <div>
        <div className="flex items-center justify-between mb-2">
          <div className="label-micro">Claims</div>
          <button onClick={() => setShowClaim(true)} className="btn-secondary text-xs"
            data-testid="billing-add-claim">
            <Plus size={11} /> Submit claim
          </button>
        </div>
        {claims.length === 0 ? (
          <div className="text-xs italic" style={{ color: "var(--ink-3)" }}>
            No claims submitted.
          </div>
        ) : (
          <div className="space-y-2">
            {claims.map((c) => {
              const st = CLAIM_STATUS[c.status] || CLAIM_STATUS.pending;
              const Icon = st.icon;
              return (
                <div key={c.id} className="card-flat p-3 flex items-center gap-3 flex-wrap"
                  data-testid={`billing-claim-${c.id}`}>
                  <div className="flex-1 min-w-0">
                    <div className="font-medium truncate">{c.description}</div>
                    <div className="text-[11px]" style={{ color: "var(--ink-3)" }}>
                      ₹{c.amount?.toLocaleString()} · Submitted {formatStamp(c.created_at)} by {c.created_by_name}
                    </div>
                  </div>
                  <span className="chip text-[11px]"
                    style={{ background: `${st.color}15`, color: st.color,
                             border: `1px solid ${st.color}40` }}>
                    <Icon size={10} weight="fill" /> {c.status}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {showTxn && <TxnModal kind={showTxn} patientId={patientId}
        onClose={() => setShowTxn(null)} onSaved={() => { setShowTxn(null); reload(); }} />}
      {showClaim && <ClaimModal patientId={patientId}
        onClose={() => setShowClaim(false)} onSaved={() => { setShowClaim(false); reload(); }} />}
      {showInsurance && <InsuranceModal patientId={patientId} existing={insurance}
        onClose={() => setShowInsurance(false)}
        onSaved={() => { setShowInsurance(false); reload(); }} />}
    </div>
  );
}

function SummaryCard({ label, value, icon: Icon, color, alert }) {
  return (
    <div className="card-flat p-4" data-testid={`billing-summary-${label}`}>
      <div className="flex items-center gap-2">
        <Icon size={14} weight="duotone" style={{ color }} />
        <div className="label-micro">{label}</div>
      </div>
      <div className={`font-mono text-2xl mt-1 ${alert ? "font-bold" : ""}`} style={{ color }}>
        ₹{(value || 0).toLocaleString()}
      </div>
    </div>
  );
}

function Th({ children, align = "left" }) {
  return <th className={`px-3 py-2 text-[11px] uppercase tracking-wider font-medium text-${align}`}>{children}</th>;
}
function Td({ children, align = "left" }) {
  return <td className={`px-3 py-2 text-${align} align-top`}>{children}</td>;
}

function TxnModal({ kind, patientId, onClose, onSaved }) {
  const [f, setF] = useState({ amount: "", description: "", category: "general" });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    if (!f.amount || !f.description) return;
    setBusy(true);
    try {
      await api.post("/billing/transaction", {
        patient_id: patientId, kind,
        amount: Number(f.amount), description: f.description, category: f.category,
      });
      onSaved();
    } finally { setBusy(false); }
  };
  return (
    <ModalShell title={`New ${kind}`} onClose={onClose}>
      <Field label="Amount (₹)" type="number" value={f.amount}
        onChange={(v) => setF({ ...f, amount: v })} testid="txn-amount" />
      <Field label="Description" value={f.description}
        onChange={(v) => setF({ ...f, description: v })} testid="txn-description" />
      <div>
        <label className="label-micro">Category</label>
        <select className="input-field" value={f.category}
          onChange={(e) => setF({ ...f, category: e.target.value })}>
          {["general", "room", "pharmacy", "investigation", "consultation", "payment", "insurance"].map((o) =>
            <option key={o}>{o}</option>)}
        </select>
      </div>
      <Footer onClose={onClose} onSave={save} busy={busy}
        disabled={!f.amount || !f.description} saveLabel={`Record ${kind}`} testid="txn-save" />
    </ModalShell>
  );
}

function ClaimModal({ patientId, onClose, onSaved }) {
  const [f, setF] = useState({ amount: "", description: "", status: "submitted" });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    if (!f.amount || !f.description) return;
    setBusy(true);
    try {
      await api.post("/billing/claims", {
        patient_id: patientId,
        amount: Number(f.amount), description: f.description, status: f.status,
      });
      onSaved();
    } finally { setBusy(false); }
  };
  return (
    <ModalShell title="Submit claim" onClose={onClose}>
      <Field label="Amount (₹)" type="number" value={f.amount}
        onChange={(v) => setF({ ...f, amount: v })} testid="claim-amount" />
      <Field label="Description" value={f.description}
        onChange={(v) => setF({ ...f, description: v })} testid="claim-description" />
      <div>
        <label className="label-micro">Initial status</label>
        <select className="input-field" value={f.status}
          onChange={(e) => setF({ ...f, status: e.target.value })}>
          {["submitted", "pending", "approved", "rejected", "paid"].map((o) =>
            <option key={o}>{o}</option>)}
        </select>
      </div>
      <Footer onClose={onClose} onSave={save} busy={busy}
        disabled={!f.amount || !f.description} saveLabel="Submit" testid="claim-save" />
    </ModalShell>
  );
}

function InsuranceModal({ patientId, existing, onClose, onSaved }) {
  const [f, setF] = useState({
    provider: existing?.provider || "",
    policy_number: existing?.policy_number || "",
    coverage_amount: existing?.coverage_amount || 0,
    deductible: existing?.deductible || 0,
    deductible_met: existing?.deductible_met || 0,
    valid_until: existing?.valid_until || "",
  });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    if (!f.provider || !f.policy_number) return;
    setBusy(true);
    try {
      await api.put(`/billing/patient/${patientId}/insurance`, {
        ...f,
        coverage_amount: Number(f.coverage_amount || 0),
        deductible: Number(f.deductible || 0),
        deductible_met: Number(f.deductible_met || 0),
      });
      onSaved();
    } finally { setBusy(false); }
  };
  return (
    <ModalShell title={existing ? "Edit insurance" : "Add insurance"} onClose={onClose}>
      <Field label="Provider" value={f.provider} onChange={(v) => setF({ ...f, provider: v })} />
      <Field label="Policy number" value={f.policy_number} onChange={(v) => setF({ ...f, policy_number: v })} />
      <div className="grid grid-cols-2 gap-2">
        <Field label="Coverage (₹)" type="number" value={f.coverage_amount}
          onChange={(v) => setF({ ...f, coverage_amount: v })} />
        <Field label="Deductible (₹)" type="number" value={f.deductible}
          onChange={(v) => setF({ ...f, deductible: v })} />
      </div>
      <Field label="Deductible met (₹)" type="number" value={f.deductible_met}
        onChange={(v) => setF({ ...f, deductible_met: v })} />
      <Field label="Valid until" type="date" value={f.valid_until}
        onChange={(v) => setF({ ...f, valid_until: v })} />
      <Footer onClose={onClose} onSave={save} busy={busy}
        disabled={!f.provider || !f.policy_number} saveLabel="Save" />
    </ModalShell>
  );
}

function ModalShell({ title, onClose, children }) {
  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" onClick={onClose}>
      <div className="card-flat max-w-md w-full p-5 space-y-3" onClick={(e) => e.stopPropagation()}>
        <div className="text-lg" style={{ fontFamily: "Instrument Serif" }}>{title}</div>
        {children}
      </div>
    </div>
  );
}
function Field({ label, value, onChange, type = "text", testid }) {
  return (
    <div>
      <label className="label-micro">{label}</label>
      <input type={type} className="input-field" value={value}
        onChange={(e) => onChange(e.target.value)} data-testid={testid} />
    </div>
  );
}
function Footer({ onClose, onSave, busy, disabled, saveLabel, testid }) {
  return (
    <div className="flex justify-end gap-2 pt-2">
      <button onClick={onClose} className="btn-secondary">Cancel</button>
      <button onClick={onSave} disabled={busy || disabled}
        className="btn-primary disabled:opacity-50" data-testid={testid}>
        {busy ? "Saving…" : saveLabel}
      </button>
    </div>
  );
}
