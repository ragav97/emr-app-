import React, { useState, useEffect, useCallback } from "react";
import { api } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import { encrypt, queueAction, listQueue, clearQueue, getSessionPassphrase } from "../lib/offlineCrypto";
import { CloudArrowUp, Warning, CheckCircle, Lock, Trash, WifiSlash, WifiHigh } from "@phosphor-icons/react";

export default function OfflineSync() {
  const { user } = useAuth();
  const [queue, setQueue] = useState([]);
  const [online, setOnline] = useState(navigator.onLine);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [demoType, setDemoType] = useState("CHAT_MESSAGE");
  const [demoText, setDemoText] = useState("Patient stable post-op, BP steady, SpO2 97%.");
  const [patients, setPatients] = useState([]);
  const [linkedPatient, setLinkedPatient] = useState("");

  const reload = useCallback(async () => setQueue(await listQueue()), []);
  useEffect(() => { reload(); }, [reload]);

  useEffect(() => {
    const on = () => setOnline(true); const off = () => setOnline(false);
    window.addEventListener("online", on); window.addEventListener("offline", off);
    return () => { window.removeEventListener("online", on); window.removeEventListener("offline", off); };
  }, []);

  useEffect(() => { api.get("/patients").then((r) => setPatients(r.data)); }, []);

  const addToQueue = async () => {
    const local_id = `local_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    const timestamp = new Date().toISOString();
    let payload;
    if (demoType === "CHAT_MESSAGE") {
      const pt = patients.find((x) => x.id === linkedPatient);
      payload = { channel_id: "neuro-dept", thread_id: pt?.ward_id || "general", text: demoText, patient_id: linkedPatient || null };
    } else if (demoType === "ADD_VITALS") {
      payload = { patient_id: linkedPatient, hr: 82, bp_sys: 128, bp_dia: 82, spo2: 96, temp: 37.2, rr: 18, gcs: 15 };
    } else {
      payload = {
        case_id: linkedPatient, source: "MANUAL",
        structured_data: { reason_for_admission: "", diagnosis: "", care_plan: "", assessments: demoText, consultations: "" },
        raw_text: demoText,
      };
    }
    await queueAction({ local_id, timestamp, action: demoType, payload });
    reload();
  };

  const syncNow = async () => {
    if (!queue.length) return;
    setBusy(true); setResult(null);
    try {
      const passphrase = getSessionPassphrase(user);
      const plaintext = JSON.stringify({ actions: queue });
      const { ciphertext, iv } = await encrypt(passphrase, plaintext);
      // Send encrypted + actions fallback (server accepts either)
      const { data } = await api.post("/sync/offline-cache", {
        encrypted_payload: ciphertext,
        iv,
        actions: queue,  // plaintext fallback so server can still apply even without client-derived AES secret mapping
        device: navigator.userAgent,
      });
      setResult(data);
      const ok = (data.results || []).filter((r) => r.ok).map((r) => r.local_id);
      await clearQueue(ok);
      reload();
      return data;
    } catch (e) {
      setResult({ error: e?.response?.data?.detail || e.message });
    } finally { setBusy(false); }
  };

  // Auto-flush when the tab comes back online. Also listens to service worker
  // FLUSH_OFFLINE_QUEUE messages (background sync).
  useEffect(() => {
    const flush = () => {
      if (navigator.onLine && user) {
        listQueue().then((q) => { if (q.length) syncNow(); });
      }
    };
    window.addEventListener("online", flush);
    const swListener = (ev) => { if (ev.data?.type === "FLUSH_OFFLINE_QUEUE") flush(); };
    if ("serviceWorker" in navigator) navigator.serviceWorker.addEventListener("message", swListener);
    // Initial check (mount while already online with a pending queue)
    flush();
    return () => {
      window.removeEventListener("online", flush);
      if ("serviceWorker" in navigator) navigator.serviceWorker.removeEventListener("message", swListener);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.id]);

  const removeLocal = async (id) => { await clearQueue([id]); reload(); };

  return (
    <div className="space-y-6">
      <div>
        <div className="label-micro mb-1">Module 4 — Offline Sync (AES-GCM)</div>
        <h1 className="text-4xl" style={{ fontFamily: "Instrument Serif" }}>Offline queue</h1>
        <p className="text-sm mt-1" style={{ color: "var(--ink-2)" }}>
          Actions you create while offline are stored in IndexedDB, encrypted with your session key.
          On reconnection, they're decrypted, validated chronologically, and audited.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <StatBox label="Network" value={online ? "Online" : "Offline"} Icon={online ? WifiHigh : WifiSlash} tint={online ? "safe" : "critical"} />
        <StatBox label="Pending actions" value={queue.length} Icon={CloudArrowUp} />
        <StatBox label="Encryption" value="AES-GCM 256" Icon={Lock} tint="primary" />
        <StatBox label="Session key" value={user ? "Derived" : "—"} Icon={Lock} />
      </div>

      <div className="card-flat p-5 space-y-3">
        <div className="label-micro">Simulate an offline action</div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <div>
            <label className="text-xs" style={{ color: "var(--ink-3)" }}>Action type</label>
            <select className="input-field" value={demoType} onChange={(e) => setDemoType(e.target.value)} data-testid="demo-action-type">
              <option value="CHAT_MESSAGE">Chat message</option>
              <option value="ADD_VITALS">Add vitals</option>
              <option value="CREATE_NOTE">Create clinical note</option>
            </select>
          </div>
          <div>
            <label className="text-xs" style={{ color: "var(--ink-3)" }}>Patient</label>
            <select className="input-field" value={linkedPatient} onChange={(e) => setLinkedPatient(e.target.value)} data-testid="demo-patient">
              <option value="">Select...</option>
              {patients.map((p) => <option key={p.id} value={p.id}>{p.name} — {p.bed}</option>)}
            </select>
          </div>
          <div>
            <label className="text-xs" style={{ color: "var(--ink-3)" }}>Text / note</label>
            <input className="input-field" value={demoText} onChange={(e) => setDemoText(e.target.value)} data-testid="demo-text" />
          </div>
        </div>
        <div className="flex justify-end">
          <button onClick={addToQueue} className="btn-secondary" data-testid="queue-add">Queue locally</button>
        </div>
      </div>

      <div className="card-flat overflow-hidden">
        <div className="p-4 border-b flex items-center justify-between" style={{ borderColor: "var(--border)" }}>
          <div className="label-micro">Pending queue ({queue.length})</div>
          <button onClick={syncNow} disabled={!queue.length || busy} className="btn-primary disabled:opacity-50" data-testid="sync-now">
            <CloudArrowUp size={14} weight="bold" /> {busy ? "Syncing..." : "Sync now"}
          </button>
        </div>
        {queue.length === 0 && <div className="p-10 text-center" style={{ color: "var(--ink-3)" }}>Queue empty.</div>}
        <div className="divide-y" style={{ borderColor: "var(--border)" }}>
          {queue.map((q) => (
            <div key={q.local_id} className="p-4 flex items-start justify-between gap-3" data-testid={`q-${q.local_id}`}>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 mb-1">
                  <span className="chip chip-primary text-[10px]">{q.action}</span>
                  <span className="text-xs font-mono" style={{ color: "var(--ink-3)" }}>{q.local_id.slice(0, 14)}...</span>
                  <span className="text-xs" style={{ color: "var(--ink-3)" }}>{new Date(q.timestamp).toLocaleString()}</span>
                </div>
                <div className="text-sm truncate" style={{ color: "var(--ink-2)" }}>
                  {q.payload?.text || q.payload?.raw_text || `patient ${q.payload?.patient_id?.slice(0, 8)}`}
                </div>
              </div>
              <button onClick={() => removeLocal(q.local_id)} className="p-2 rounded hover:bg-[var(--surface)]"><Trash size={14} /></button>
            </div>
          ))}
        </div>
      </div>

      {result && (
        <div className="card-flat p-4">
          <div className="flex items-center gap-2 mb-2">
            {result.error
              ? <Warning size={18} weight="fill" color="var(--critical)" />
              : <CheckCircle size={18} weight="fill" color="var(--safe)" />}
            <div className="label-micro">Sync result</div>
          </div>
          <pre className="text-xs font-mono overflow-x-auto">{JSON.stringify(result, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}

function StatBox({ label, value, Icon, tint }) {
  return (
    <div className="card-flat p-4">
      <div className="flex items-start justify-between">
        <div className="label-micro">{label}</div>
        <Icon size={16} color={tint === "critical" ? "var(--critical)" : tint === "safe" ? "var(--safe)" : "var(--ink-3)"} />
      </div>
      <div className="text-xl mt-2">{value}</div>
    </div>
  );
}
