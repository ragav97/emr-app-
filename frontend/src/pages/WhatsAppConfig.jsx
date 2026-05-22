import React, { useEffect, useState, useCallback } from "react";
import { api } from "../lib/api";
import { WhatsappLogo, Plus, Trash, PaperPlaneRight, Warning, CheckCircle, Info, ArrowCounterClockwise } from "@phosphor-icons/react";

export default function WhatsAppConfig() {
  const [cfg, setCfg] = useState(null);
  const [wards, setWards] = useState([]);
  const [drafts, setDrafts] = useState({}); // ward_id -> { recipients: [], label }
  const [testTo, setTestTo] = useState("");
  const [testText, setTestText] = useState("NeuroAlert WhatsApp sanity check");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState(null);

  const load = useCallback(async () => {
    const [c, w] = await Promise.all([
      api.get("/chat/whatsapp/config"),
      api.get("/wards"),
    ]);
    setCfg(c.data);
    setWards(w.data || []);
    const map = {};
    (c.data.ward_map || []).forEach((m) => {
      map[m.ward_id] = { recipients: [...(m.recipients || [])], label: m.label || "" };
    });
    (w.data || []).forEach((ward) => {
      if (!map[ward.id]) map[ward.id] = { recipients: [], label: ward.name };
    });
    setDrafts(map);
  }, []);

  useEffect(() => { load(); }, [load]);

  const flash = (msg, kind = "ok") => {
    setToast({ msg, kind });
    setTimeout(() => setToast(null), 3500);
  };

  const addRecipient = (wardId) => {
    setDrafts((d) => ({ ...d, [wardId]: { ...d[wardId], recipients: [...(d[wardId]?.recipients || []), ""] } }));
  };
  const updRecipient = (wardId, idx, v) => {
    setDrafts((d) => {
      const arr = [...(d[wardId]?.recipients || [])];
      arr[idx] = v;
      return { ...d, [wardId]: { ...d[wardId], recipients: arr } };
    });
  };
  const rmRecipient = (wardId, idx) => {
    setDrafts((d) => {
      const arr = [...(d[wardId]?.recipients || [])];
      arr.splice(idx, 1);
      return { ...d, [wardId]: { ...d[wardId], recipients: arr } };
    });
  };

  const save = async (wardId) => {
    const d = drafts[wardId] || {};
    const clean = (d.recipients || []).map((r) => r.trim()).filter((r) => r.startsWith("+"));
    setBusy(true);
    try {
      await api.post("/chat/whatsapp/ward-map", { ward_id: wardId, recipients: clean, label: d.label || null });
      flash(`Saved ${clean.length} recipient(s) for ${wardId}`);
      load();
    } catch (e) {
      flash(e?.response?.data?.detail || "Save failed", "err");
    } finally { setBusy(false); }
  };

  const sendTestWard = async (wardId) => {
    setBusy(true);
    try {
      const r = await api.post("/chat/whatsapp/test", { ward_id: wardId, text: `Test to ward ${wardId}` });
      flash(r.data.sent ? `Sent to ${(r.data.to || []).join(", ") || "recipients"}` : `Not sent: ${r.data.error || "unknown"}`, r.data.sent ? "ok" : "err");
    } catch (e) {
      flash(e?.response?.data?.detail || "Test failed", "err");
    } finally { setBusy(false); }
  };

  const sendTestNumber = async () => {
    if (!testTo.startsWith("+")) { flash("Recipient must be E.164 (+countrycode...)", "err"); return; }
    setBusy(true);
    try {
      const r = await api.post("/chat/whatsapp/test", { to: testTo, text: testText });
      flash(`Queued: sid=${r.data.sid} status=${r.data.status}`);
    } catch (e) {
      flash(e?.response?.data?.detail || "Send failed", "err");
    } finally { setBusy(false); }
  };

  if (!cfg) return <div className="p-6 text-sm" style={{ color: "var(--ink-3)" }}>Loading WhatsApp config…</div>;

  return (
    <div className="space-y-6" data-testid="whatsapp-config-page">
      <div>
        <div className="label-micro mb-1 flex items-center gap-2"><WhatsappLogo size={14} weight="fill" /> Ward Messaging</div>
        <h1 className="text-4xl" style={{ fontFamily: "Instrument Serif" }}>WhatsApp Routing</h1>
        <p className="text-sm mt-1" style={{ color: "var(--ink-2)" }}>
          Map each ward to one or more WhatsApp numbers. Ward chat messages auto-fan-out to the mapped numbers.
        </p>
      </div>

      {/* Config status */}
      <div className="card-flat p-4 grid grid-cols-1 md:grid-cols-4 gap-4" data-testid="whatsapp-status">
        <StatRow label="Twilio"     value={cfg.configured ? "Configured" : "Missing"} ok={cfg.configured} />
        <StatRow label="Account SID" value={cfg.account_sid_tail ? `…${cfg.account_sid_tail}` : "—"} ok={!!cfg.account_sid_tail} />
        <StatRow label="From (WhatsApp)" value={cfg.from_number || "—"} ok={!!cfg.from_number} />
        <StatRow label="Global fallback" value={cfg.global_fallback_to?.length ? cfg.global_fallback_to.join(", ") : "not set"} ok={!!cfg.global_fallback_to?.length} />
        {cfg.sandbox_hint && (
          <div className="md:col-span-4 text-xs flex items-start gap-2 p-3 rounded-md" style={{ background: "var(--surface-2)", color: "var(--ink-2)" }}>
            <Info size={14} weight="fill" /> <span>{cfg.sandbox_hint}</span>
          </div>
        )}
        {cfg.inbound_webhook_url && (
          <div className="md:col-span-4 p-3 rounded-md space-y-2" style={{ background: "var(--surface-2)" }}>
            <div className="label-micro flex items-center gap-1.5"><ArrowCounterClockwise size={10} weight="fill" /> Inbound Webhook (two-way)</div>
            <div className="flex items-center gap-2">
              <input
                readOnly
                className="input-field font-mono text-xs flex-1"
                value={cfg.inbound_webhook_url}
                data-testid="inbound-webhook-url"
              />
              <button
                type="button"
                className="btn-ghost text-xs"
                onClick={() => { navigator.clipboard.writeText(cfg.inbound_webhook_url); flash("Copied"); }}
                data-testid="copy-webhook"
              >Copy</button>
            </div>
            <div className="text-xs" style={{ color: "var(--ink-3)" }}>
              {cfg.inbound_hint}
            </div>
          </div>
        )}
      </div>

      {/* Per-ward map */}
      <div className="space-y-3">
        {wards.length === 0 && (
          <div className="card-flat p-6 text-sm text-center" style={{ color: "var(--ink-3)" }}>No wards yet. Create a ward first.</div>
        )}
        {wards.map((w) => {
          const d = drafts[w.id] || { recipients: [] };
          return (
            <div key={w.id} className="card-flat p-4" data-testid={`ward-row-${w.id}`}>
              <div className="flex items-start justify-between gap-3 mb-3">
                <div>
                  <div className="text-sm font-semibold">{w.name}</div>
                  <div className="label-micro" style={{ fontSize: 10 }}>{w.kind || "ward"} · {w.id}</div>
                </div>
                <div className="flex items-center gap-2">
                  <button onClick={() => sendTestWard(w.id)} disabled={busy} className="btn-ghost text-xs" data-testid={`ward-test-${w.id}`}>
                    <PaperPlaneRight size={12} weight="fill" /> Test
                  </button>
                  <button onClick={() => save(w.id)} disabled={busy} className="btn-primary text-xs" data-testid={`ward-save-${w.id}`}>
                    <CheckCircle size={12} weight="fill" /> Save
                  </button>
                </div>
              </div>

              <div className="space-y-2">
                {(d.recipients || []).map((r, i) => (
                  <div key={i} className="flex items-center gap-2">
                    <input
                      className="input-field font-mono text-sm flex-1"
                      placeholder="+919876543210"
                      value={r}
                      onChange={(e) => updRecipient(w.id, i, e.target.value)}
                      data-testid={`ward-${w.id}-num-${i}`}
                    />
                    <button onClick={() => rmRecipient(w.id, i)} className="p-2 rounded-md hover:bg-[var(--surface-2)]" title="Remove">
                      <Trash size={14} />
                    </button>
                  </div>
                ))}
                <button onClick={() => addRecipient(w.id)} className="btn-ghost text-xs" data-testid={`ward-${w.id}-add`}>
                  <Plus size={12} weight="bold" /> Add number
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {/* Single number test */}
      <div className="card-flat p-4">
        <div className="label-micro mb-2">Send to a single number (debug)</div>
        <div className="grid grid-cols-1 md:grid-cols-[240px,1fr,auto] gap-2">
          <input className="input-field font-mono" placeholder="+91..." value={testTo} onChange={(e) => setTestTo(e.target.value)} data-testid="test-to" />
          <input className="input-field" value={testText} onChange={(e) => setTestText(e.target.value)} data-testid="test-text" />
          <button className="btn-primary" onClick={sendTestNumber} disabled={busy} data-testid="test-send">
            <PaperPlaneRight size={14} weight="fill" /> Send
          </button>
        </div>
        <p className="text-xs mt-2" style={{ color: "var(--ink-3)" }}>
          Sandbox only delivers to numbers that have joined via "join &lt;keyword&gt;". Production number: no opt-in required for session starter messages within 24h after user replies.
        </p>
      </div>

      <RecentInbound flash={flash} />
      <ShiftDigestRunner flash={flash} />

      {toast && (
        <div
          className="fixed bottom-6 right-6 px-4 py-3 rounded-md text-sm shadow-lg flex items-center gap-2"
          style={{ background: toast.kind === "ok" ? "var(--primary)" : "var(--danger)", color: "var(--inverse)" }}
          data-testid="whatsapp-toast"
        >
          {toast.kind === "ok" ? <CheckCircle size={14} weight="fill" /> : <Warning size={14} weight="fill" />}
          {toast.msg}
        </div>
      )}
    </div>
  );
}

function StatRow({ label, value, ok }) {
  return (
    <div>
      <div className="label-micro">{label}</div>
      <div className="text-sm font-medium flex items-center gap-2" style={{ color: ok ? "var(--ink)" : "var(--ink-3)" }}>
        {ok ? <CheckCircle size={12} weight="fill" style={{ color: "var(--success)" }} /> : <Warning size={12} weight="fill" />}
        <span className="truncate">{value}</span>
      </div>
    </div>
  );
}

function RecentInbound() {
  const [rows, setRows] = React.useState([]);
  const [loading, setLoading] = React.useState(false);
  const load = async () => {
    setLoading(true);
    try {
      const r = await fetch(`${process.env.REACT_APP_BACKEND_URL}/api/twilio/inbound/recent?limit=30`, { credentials: "include" });
      if (r.ok) setRows(await r.json());
    } finally { setLoading(false); }
  };
  React.useEffect(() => { load(); }, []);
  return (
    <div className="card-flat p-4" data-testid="recent-inbound">
      <div className="flex items-center justify-between mb-2">
        <div className="label-micro">Recent inbound messages</div>
        <button onClick={load} className="btn-ghost text-xs">{loading ? "…" : "Refresh"}</button>
      </div>
      {rows.length === 0 ? (
        <div className="text-xs" style={{ color: "var(--ink-3)" }}>No inbound yet. Reply from your WhatsApp to the NeuroAlert number to see them here.</div>
      ) : (
        <div className="text-xs space-y-1">
          {rows.map((r) => (
            <div key={r.id} className="grid grid-cols-[120px,160px,1fr] gap-3 py-1 border-b" style={{ borderColor: "var(--border)" }}>
              <span className="font-mono" style={{ color: "var(--ink-3)" }}>{new Date(r.timestamp).toLocaleString()}</span>
              <span className="font-mono">{r.from}</span>
              <span style={{ color: "var(--ink-2)" }} className="truncate">{r.body}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}


function ShiftDigestRunner({ flash }) {
  const [busy, setBusy] = React.useState(false);
  const [hours, setHours] = React.useState(12);
  const [last, setLast] = React.useState(null);

  const run = async () => {
    setBusy(true);
    try {
      const r = await fetch(`${process.env.REACT_APP_BACKEND_URL}/api/shift-digest/run-now?hours=${hours}`, {
        method: "POST", credentials: "include",
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const d = await r.json();
      setLast(d);
      flash?.(`Dispatched to ${d.ward_count} ward(s)`);
    } catch (e) {
      flash?.(`Digest failed: ${e.message}`, "err");
    } finally { setBusy(false); }
  };

  return (
    <div className="card-flat p-4" data-testid="shift-digest-runner">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <div>
          <div className="text-sm font-semibold">Shift Handover Digest</div>
          <div className="text-xs" style={{ color: "var(--ink-3)" }}>
            Scheduled at 07:00 & 19:00 IST. Generates a per-ward PDF and WhatsApps a secure link (valid 24h).
          </div>
        </div>
        <div className="flex items-center gap-2">
          <select value={hours} onChange={(e) => setHours(+e.target.value)} className="input-field text-sm" data-testid="shift-digest-hours">
            <option value={12}>Last 12h</option>
            <option value={24}>Last 24h</option>
            <option value={48}>Last 48h</option>
          </select>
          <button onClick={run} disabled={busy} className="btn-primary text-sm" data-testid="shift-digest-run">
            {busy ? "Running…" : "Run now"}
          </button>
        </div>
      </div>
      {last && (
        <div className="mt-2 text-xs space-y-1" data-testid="shift-digest-last">
          <div style={{ color: "var(--ink-3)" }}>Last run {new Date(last.ran_at).toLocaleString()} · {last.ward_count} ward(s)</div>
          {last.results?.map((r) => (
            <div key={r.ward_id || r.digest_id} className="flex items-center gap-2 py-1 border-b" style={{ borderColor: "var(--border)" }}>
              <span className="font-mono" style={{ color: "var(--ink-2)", minWidth: 80 }}>{r.ward_id}</span>
              {r.url ? (
                <a href={r.url} target="_blank" rel="noreferrer" className="text-[11px] underline" style={{ color: "var(--primary)" }}>View PDF</a>
              ) : (
                <span className="text-[11px]" style={{ color: "var(--danger, #dc3545)" }}>{r.error || "no url"}</span>
              )}
              <span className="text-[10px] font-mono" style={{ color: "var(--ink-3)" }}>
                {r.fanout?.sent ? `sent → ${(r.fanout.to || []).join(", ")}` : (r.fanout?.error || "")}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
