import React, { useEffect, useState } from "react";
import { api } from "../lib/api";
import { ShieldCheck, CheckCircle, Warning, MagnifyingGlass } from "@phosphor-icons/react";

export default function AuditTrail() {
  const [rows, setRows] = useState([]);
  const [users, setUsers] = useState([]);
  const [filters, setFilters] = useState({ user_id: "", resource_type: "", action_type: "" });
  const [chainOk, setChainOk] = useState(null);

  const load = async () => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([k, v]) => { if (v) params.append(k, v); });
    const [r, u] = await Promise.all([api.get(`/audit-logs?${params}`), api.get("/users")]);
    setRows(r.data); setUsers(u.data);
  };

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [filters]);

  const verify = async () => {
    const { data } = await api.get("/audit-logs/verify");
    setChainOk(data);
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <div className="label-micro mb-1">Module 3 — Security & Audit</div>
          <h1 className="text-4xl" style={{ fontFamily: "Instrument Serif" }}>Audit trail</h1>
          <p className="text-sm mt-1" style={{ color: "var(--ink-2)" }}>
            Immutable, hash-chained log of every action. Inspector-ready.
          </p>
        </div>
        <button onClick={verify} className="btn-secondary" data-testid="verify-chain">
          <ShieldCheck size={14} /> Verify chain integrity
        </button>
      </div>

      {chainOk && (
        <div className="card-flat p-4 flex items-center gap-3"
          style={{ borderColor: chainOk.integrity_ok ? "var(--safe)" : "var(--critical)" }}>
          {chainOk.integrity_ok
            ? <CheckCircle size={20} weight="fill" color="var(--safe)" />
            : <Warning size={20} weight="fill" color="var(--critical)" />}
          <div>
            <div className="text-sm font-medium">
              {chainOk.integrity_ok ? "Chain verified · cryptographic hashes intact" : "Integrity broken"}
            </div>
            <div className="text-xs font-mono" style={{ color: "var(--ink-3)" }}>
              {chainOk.total} entries · {chainOk.broken_count} broken
            </div>
          </div>
        </div>
      )}

      <div className="card-flat p-4 grid grid-cols-1 md:grid-cols-4 gap-3">
        <div>
          <label className="label-micro">User</label>
          <select className="input-field" value={filters.user_id} onChange={(e) => setFilters({ ...filters, user_id: e.target.value })} data-testid="audit-user-filter">
            <option value="">All users</option>
            {users.map((u) => <option key={u.id} value={u.id}>{u.name} ({u.role})</option>)}
          </select>
        </div>
        <div>
          <label className="label-micro">Resource</label>
          <select className="input-field" value={filters.resource_type} onChange={(e) => setFilters({ ...filters, resource_type: e.target.value })} data-testid="audit-resource-filter">
            <option value="">All resources</option>
            {["PATIENT", "CASE_SHEET", "VOICE_NOTE", "VITALS", "WHATSAPP_ALERT", "USER", "DELEGATION", "OFFLINE_BATCH", "ABBREVIATION"].map((r) =>
              <option key={r} value={r}>{r}</option>)}
          </select>
        </div>
        <div>
          <label className="label-micro">Action</label>
          <select className="input-field" value={filters.action_type} onChange={(e) => setFilters({ ...filters, action_type: e.target.value })} data-testid="audit-action-filter">
            <option value="">All actions</option>
            {["VIEW", "CREATE", "EDIT", "SIGN", "EXPORT", "SOFT_DELETE", "SYNC", "LOGIN", "LOGOUT", "DELEGATE", "REVOKE"].map((a) =>
              <option key={a} value={a}>{a}</option>)}
          </select>
        </div>
        <div className="flex items-end">
          <button onClick={() => setFilters({ user_id: "", resource_type: "", action_type: "" })} className="btn-secondary w-full" data-testid="audit-reset">Reset</button>
        </div>
      </div>

      <div className="card-flat overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr style={{ borderBottom: "1px solid var(--border)" }}>
                <th className="text-left px-4 py-3 label-micro">Timestamp</th>
                <th className="text-left px-4 py-3 label-micro">User</th>
                <th className="text-left px-4 py-3 label-micro">Action</th>
                <th className="text-left px-4 py-3 label-micro">Resource</th>
                <th className="text-left px-4 py-3 label-micro">Resource ID</th>
                <th className="text-left px-4 py-3 label-micro">Device / IP</th>
                <th className="text-left px-4 py-3 label-micro">Hash</th>
              </tr>
            </thead>
            <tbody className="zebra">
              {rows.map((r) => {
                const u = users.find((x) => x.id === r.user_id);
                return (
                  <tr key={r.id} className="table-row" data-testid={`audit-${r.id}`}>
                    <td className="px-4 py-3 font-mono text-xs whitespace-nowrap">{new Date(r.timestamp).toLocaleString()}</td>
                    <td className="px-4 py-3 text-xs">{u?.name || r.user_id?.slice(0, 8) || "system"}</td>
                    <td className="px-4 py-3"><span className="chip chip-primary text-[10px]">{r.action_type}</span></td>
                    <td className="px-4 py-3 text-xs">{r.resource_type}</td>
                    <td className="px-4 py-3 font-mono text-xs" style={{ color: "var(--ink-3)" }}>{r.resource_id?.slice(0, 12)}…</td>
                    <td className="px-4 py-3 text-xs truncate max-w-[180px]" style={{ color: "var(--ink-3)" }}>{r.ip_address_or_device}</td>
                    <td className="px-4 py-3 font-mono text-[10px]" style={{ color: "var(--ink-3)" }}>{r.cryptographic_hash?.slice(0, 10)}…</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {rows.length === 0 && <div className="p-10 text-center" style={{ color: "var(--ink-3)" }}>No audit entries match filter.</div>}
      </div>
    </div>
  );
}
