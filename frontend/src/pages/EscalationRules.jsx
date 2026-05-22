import React, { useEffect, useState, useRef } from "react";
import { api } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import { extractDescriptor, loadFaceModels, descriptorStats } from "../lib/faceApi";
import { getPushStatus, subscribeToPush, unsubscribeFromPush, sendTestPush } from "../lib/push";
import { Siren, Plus, Trash, CheckCircle, Warning, Phone, FloppyDisk, TestTube, IdentificationCard, Camera, Fingerprint, BellRinging, BellSlash } from "@phosphor-icons/react";

const METRICS = [
  { key: "hr", label: "Heart rate (bpm)" },
  { key: "bp_sys", label: "Systolic BP (mmHg)" },
  { key: "bp_dia", label: "Diastolic BP (mmHg)" },
  { key: "spo2", label: "SpO₂ (%)" },
  { key: "temp", label: "Temperature (°C)" },
  { key: "rr", label: "Respiratory rate" },
  { key: "gcs", label: "GCS" },
];
const OPS = [
  { value: "<", label: "less than (<)" },
  { value: "<=", label: "≤" },
  { value: ">", label: "greater than (>)" },
  { value: ">=", label: "≥" },
  { value: "==", label: "equals (=)" },
];
const SEVS = [
  { value: "critical", label: "Critical (WhatsApp escalation)" },
  { value: "warn", label: "Warning (ward chat only)" },
];

export default function EscalationRules() {
  const { user, refresh } = useAuth();
  const [rules, setRules] = useState([]);
  const [defaults, setDefaults] = useState([]);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState(null);
  const [wa, setWa] = useState(user?.personal_whatsapp || "");
  const [aadhaar, setAadhaar] = useState("");
  const [allWards, setAllWards] = useState([]);
  const [assignedWards, setAssignedWards] = useState(user?.assigned_wards || []);
  const [faceOpen, setFaceOpen] = useState(false);
  const [faceModelStatus, setFaceModelStatus] = useState("idle");
  const [faceBusy, setFaceBusy] = useState(false);
  const [lastDesc, setLastDesc] = useState(null);
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [testSpo2, setTestSpo2] = useState(82);
  const [testGcs, setTestGcs] = useState(7);
  const [testResult, setTestResult] = useState(null);
  const [pushStatus, setPushStatus] = useState({ supported: false, permission: "default", subscribed: false });
  const [pushBusy, setPushBusy] = useState(false);

  const flash = (msg, kind = "ok") => {
    setToast({ msg, kind });
    setTimeout(() => setToast(null), 3500);
  };

  const load = async () => {
    const r = await api.get("/escalation/rules");
    setRules(r.data.rules || []);
    setDefaults(r.data.defaults || []);
    try {
      const w = await api.get("/wards");
      setAllWards(w.data || []);
    } catch { /* wards endpoint sometimes blocked for role — ignore */ }
  };
  useEffect(() => { load(); }, []);
  useEffect(() => { setAssignedWards(user?.assigned_wards || []); }, [user?.id]);

  // Push status on mount
  useEffect(() => { getPushStatus().then(setPushStatus).catch(() => {}); }, []);

  const enablePush = async () => {
    setPushBusy(true);
    try {
      await subscribeToPush();
      const s = await getPushStatus();
      setPushStatus(s);
      flash("Push notifications enabled");
    } catch (e) {
      flash(e.message || "Failed to subscribe", "err");
    } finally { setPushBusy(false); }
  };
  const disablePush = async () => {
    setPushBusy(true);
    try {
      await unsubscribeFromPush();
      setPushStatus(await getPushStatus());
      flash("Push notifications disabled");
    } catch (e) {
      flash(e.message || "Failed to unsubscribe", "err");
    } finally { setPushBusy(false); }
  };
  const testPush = async () => {
    setPushBusy(true);
    try {
      const r = await sendTestPush();
      flash(r.pushed ? `Test pushed to ${r.pushed} device(s)` : (r.error || "No active subscription"));
    } catch (e) {
      flash(e?.response?.data?.detail || e.message || "Test failed", "err");
    } finally { setPushBusy(false); }
  };

  const addRule = () => setRules((rs) => [...rs, { metric: "spo2", op: "<", value: 90, severity: "critical", label: "" }]);
  const upd = (i, k, v) => setRules((rs) => rs.map((r, idx) => idx === i ? { ...r, [k]: k === "value" ? (isNaN(+v) ? v : +v) : v } : r));
  const rm = (i) => setRules((rs) => rs.filter((_, idx) => idx !== i));
  const resetDefaults = () => setRules(defaults.map((d) => ({ ...d })));

  const save = async () => {
    setBusy(true);
    try {
      // auto-label rules missing one
      const clean = rules.map((r) => ({
        ...r,
        label: r.label?.trim() || `${r.metric} ${r.op} ${r.value}`,
      }));
      await api.put("/escalation/rules", { rules: clean });
      flash(`Saved ${clean.length} rule(s)`);
      load();
    } catch (e) {
      flash(e?.response?.data?.detail || "Save failed", "err");
    } finally { setBusy(false); }
  };

  const saveWa = async () => {
    setBusy(true);
    try {
      const r = await api.post("/users/me/whatsapp", { personal_whatsapp: wa });
      flash(`Saved ${r.data.personal_whatsapp || "(cleared)"}`);
    } catch (e) {
      flash(e?.response?.data?.detail || "Save failed", "err");
    } finally { setBusy(false); }
  };

  const saveAadhaar = async () => {
    setBusy(true);
    try {
      await api.post("/auth/enroll-aadhaar", { aadhaar_last4: aadhaar });
      flash(`Aadhaar last-4 saved`);
      setAadhaar("");
      refresh();
    } catch (e) {
      flash(e?.response?.data?.detail || "Save failed", "err");
    } finally { setBusy(false); }
  };
  const clearAadhaar = async () => {
    setBusy(true);
    try {
      await api.delete("/auth/enroll-aadhaar");
      flash(`Aadhaar last-4 cleared`);
      refresh();
    } catch (e) {
      flash(e?.response?.data?.detail || "Clear failed", "err");
    } finally { setBusy(false); }
  };

  const toggleWard = (wid) => {
    setAssignedWards((arr) => arr.includes(wid) ? arr.filter((w) => w !== wid) : [...arr, wid]);
  };
  const saveAssignedWards = async () => {
    setBusy(true);
    try {
      await api.post("/users/me/assigned-wards", { assigned_wards: assignedWards });
      flash(assignedWards.length ? `Scoped to ${assignedWards.length} ward(s)` : "Scoped to all wards");
      refresh();
    } catch (e) {
      flash(e?.response?.data?.detail || "Save failed", "err");
    } finally { setBusy(false); }
  };

  const openFaceCam = async () => {
    try {
      setFaceOpen(true);
      setFaceModelStatus("loading");
      loadFaceModels().then(() => setFaceModelStatus("ready")).catch(() => setFaceModelStatus("error"));
      const stream = await navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 240 } });
      streamRef.current = stream;
      if (videoRef.current) videoRef.current.srcObject = stream;
    } catch (e) {
      flash("Camera access denied", "err");
      setFaceOpen(false);
    }
  };
  const closeFaceCam = () => {
    if (streamRef.current) { streamRef.current.getTracks().forEach((t) => t.stop()); streamRef.current = null; }
    setFaceOpen(false);
    setLastDesc(null);
  };
  const captureAndEnrol = async () => {
    setFaceBusy(true);
    try {
      const d = await extractDescriptor(videoRef.current);
      if (!d) { flash("No face detected — center your face and retry", "err"); return; }
      setLastDesc(d);
      const r = await api.post("/auth/enroll-face", { face_descriptor: d });
      flash(`Face enrolled (${r.data.descriptor_dim}-d descriptor)`);
      refresh();
      closeFaceCam();
    } catch (e) {
      flash(e?.response?.data?.detail || "Enrolment failed", "err");
    } finally { setFaceBusy(false); }
  };

  const dryRun = async () => {
    try {
      // Need any patient id for the endpoint; fetch one
      const pts = await api.get("/patients");
      const pid = pts.data?.[0]?.id;
      if (!pid) { flash("No patients exist — create one first.", "err"); return; }
      const r = await api.post("/escalation/test", { patient_id: pid, spo2: +testSpo2, gcs: +testGcs });
      setTestResult(r.data);
    } catch (e) {
      flash(e?.response?.data?.detail || "Test failed", "err");
    }
  };

  const isAdmin = user?.role === "admin";
  const canEditRules = isAdmin;

  return (
    <div className="space-y-6" data-testid="escalation-page">
      <div>
        <div className="label-micro mb-1 flex items-center gap-2"><Siren size={14} weight="fill" /> Critical Alerts</div>
        <h1 className="text-4xl" style={{ fontFamily: "Instrument Serif" }}>Escalation Rules</h1>
        <p className="text-sm mt-1" style={{ color: "var(--ink-2)" }}>
          When a vitals entry crosses any rule, a critical alert fires — ward chat + WhatsApp to the consultant's personal line.
        </p>
      </div>

      {/* Personal escalation number (any user) */}
      <div className="card-flat p-4">
        <div className="flex items-center gap-2 mb-2">
          <Phone size={14} weight="fill" />
          <div className="text-sm font-semibold">Your personal escalation WhatsApp</div>
        </div>
        <p className="text-xs mb-3" style={{ color: "var(--ink-3)" }}>
          Consultants & senior residents — when a ward patient crosses a red-line threshold, NeuroAlert pings this number directly so you never miss it in a busy ward group.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-[320px,auto,1fr] gap-2 items-center">
          <input className="input-field font-mono" value={wa} onChange={(e) => setWa(e.target.value)}
                 placeholder="+919876543210" data-testid="personal-wa" />
          <button onClick={saveWa} disabled={busy} className="btn-primary" data-testid="save-personal-wa">
            <FloppyDisk size={14} weight="fill" /> Save
          </button>
          <div className="text-xs" style={{ color: "var(--ink-3)" }}>
            Role <b>{user?.role}</b> — {["consultant","senior_resident"].includes(user?.role) ? "you will receive escalations" : "note: escalations go only to consultant/senior-resident roles"}
          </div>
        </div>
      </div>

      {/* Web Push — on-premise alternative to WhatsApp */}
      <div className="card-flat p-4" data-testid="push-card">
        <div className="flex items-center gap-2 mb-2">
          <BellRinging size={14} weight="fill" />
          <div className="text-sm font-semibold">Browser push notifications</div>
        </div>
        <p className="text-xs mb-3" style={{ color: "var(--ink-3)" }}>
          On-premise alternative to WhatsApp. Critical alerts pop on your OS lock-screen as soon as they fire.
          {" "}{["consultant","senior_resident","admin"].includes(user?.role)
            ? "Full clinical detail shown."
            : "Minimal detail (PHI-safe for shared tablets)."}
        </p>
        {!pushStatus.supported ? (
          <div className="text-xs" style={{ color: "var(--danger, #dc3545)" }}>Push not supported on this browser.</div>
        ) : pushStatus.subscribed ? (
          <div className="flex flex-wrap gap-2 items-center">
            <span className="chip chip-safe text-[10px]">
              <CheckCircle size={10} weight="fill" /> Subscribed · …{pushStatus.endpoint_tail}
            </span>
            <button onClick={testPush} disabled={pushBusy} className="btn-ghost text-xs" data-testid="push-test">
              <TestTube size={12} weight="fill" /> Send test
            </button>
            <button onClick={disablePush} disabled={pushBusy} className="btn-ghost text-xs" data-testid="push-unsub">
              <BellSlash size={12} weight="fill" /> Unsubscribe
            </button>
          </div>
        ) : (
          <button onClick={enablePush} disabled={pushBusy} className="btn-primary text-sm" data-testid="push-sub">
            <BellRinging size={12} weight="fill" /> {pushBusy ? "Requesting…" : "Enable push alerts"}
          </button>
        )}
        <div className="text-[10px] mt-2" style={{ color: "var(--ink-3)" }}>
          Permission: <b>{pushStatus.permission}</b> · runs via service-worker · respects your <i>on-call wards</i> scope.
        </div>
      </div>

      {/* Assigned wards — ward-scoped escalation */}
      {["consultant","senior_resident","admin"].includes(user?.role) && (
        <div className="card-flat p-4">
          <div className="flex items-center gap-2 mb-2">
            <Siren size={14} weight="fill" />
            <div className="text-sm font-semibold">On-call wards</div>
          </div>
          <p className="text-xs mb-3" style={{ color: "var(--ink-3)" }}>
            Select the wards you're on-call for. Critical escalations fire to your personal WhatsApp <b>only</b> if the triggering patient is in one of these wards. Leave all unchecked to receive escalations from every ward.
          </p>
          <div className="flex flex-wrap gap-2 mb-3" data-testid="assigned-wards">
            {allWards.map((w) => {
              const on = assignedWards.includes(w.id);
              return (
                <button
                  key={w.id}
                  onClick={() => toggleWard(w.id)}
                  className="chip"
                  data-testid={`ward-chip-${w.id}`}
                  style={{
                    background: on ? "var(--primary)" : "var(--surface-2)",
                    color: on ? "var(--inverse)" : "var(--ink-2)",
                    cursor: "pointer",
                  }}
                >{on ? "✓ " : ""}{w.name}</button>
              );
            })}
          </div>
          <button onClick={saveAssignedWards} disabled={busy} className="btn-primary text-sm" data-testid="save-assigned-wards">
            <FloppyDisk size={12} weight="fill" /> Save on-call scope ({assignedWards.length || "all"})
          </button>
        </div>
      )}

      {/* Biometric enrolment — Aadhaar last-4 + face-api.js 128-d */}
      <div className="card-flat p-4">
        <div className="flex items-center gap-2 mb-3">
          <Fingerprint size={14} weight="fill" />
          <div className="text-sm font-semibold">Biometric & Aadhaar</div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Aadhaar */}
          <div>
            <div className="label-micro flex items-center gap-1 mb-1">
              <IdentificationCard size={10} weight="fill" /> Aadhaar last 4
            </div>
            <div className="text-xs mb-2" style={{ color: "var(--ink-3)" }}>
              Adds a second factor at login. Status: <b>{user?.aadhaar_enrolled ? `enrolled (${user?.aadhaar_last4_masked})` : "not enrolled"}</b>
            </div>
            <div className="flex gap-2">
              <input
                type="text" inputMode="numeric" pattern="\d{4}" maxLength={4}
                className="input-field font-mono"
                value={aadhaar}
                onChange={(e) => setAadhaar(e.target.value.replace(/\D/g, "").slice(0, 4))}
                placeholder="XXXX"
                data-testid="enrol-aadhaar-input"
              />
              <button disabled={busy || aadhaar.length !== 4} onClick={saveAadhaar} className="btn-primary text-xs" data-testid="enrol-aadhaar-save">
                <FloppyDisk size={12} weight="fill" /> Save
              </button>
              {user?.aadhaar_enrolled && (
                <button disabled={busy} onClick={clearAadhaar} className="btn-ghost text-xs" data-testid="enrol-aadhaar-clear">
                  <Trash size={12} /> Clear
                </button>
              )}
            </div>
          </div>

          {/* Face re-enrol */}
          <div>
            <div className="label-micro flex items-center gap-1 mb-1">
              <Camera size={10} weight="fill" /> Face (face-api.js 128-d)
            </div>
            <div className="text-xs mb-2" style={{ color: "var(--ink-3)" }}>
              Status: <b>{user?.face_enrolled
                ? `enrolled (${user?.face_descriptor_dim}-d)${user?.face_descriptor_dim === 128 ? " ✓ production" : " (legacy — please re-enrol)"}`
                : "not enrolled"}</b>
            </div>
            {!faceOpen ? (
              <button onClick={openFaceCam} className="btn-primary text-xs" data-testid="face-enrol-open">
                <Camera size={12} weight="fill" /> {user?.face_enrolled ? "Re-enrol face" : "Enrol face"}
              </button>
            ) : (
              <div className="space-y-2">
                <video ref={videoRef} autoPlay playsInline muted className="w-full max-w-[240px] rounded-md bg-black" />
                <div className="text-[10px]" style={{ color: "var(--ink-3)" }}>
                  {faceModelStatus === "loading" && "Loading models…"}
                  {faceModelStatus === "ready" && "Models ready · detecting face…"}
                  {faceModelStatus === "error" && <span style={{ color: "var(--danger, #dc3545)" }}>Models failed to load</span>}
                  {lastDesc?.length === 128 && <span className="font-mono"> · 128-d norm {descriptorStats(lastDesc)?.norm}</span>}
                </div>
                <div className="flex gap-2">
                  <button onClick={captureAndEnrol} disabled={faceBusy || faceModelStatus !== "ready"} className="btn-primary text-xs" data-testid="face-enrol-capture">
                    <Fingerprint size={12} weight="fill" /> {faceBusy ? "Capturing…" : "Capture & Save"}
                  </button>
                  <button onClick={closeFaceCam} className="btn-ghost text-xs">Cancel</button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Rule editor */}
      <div className="card-flat p-4">
        <div className="flex items-center justify-between mb-3">
          <div className="text-sm font-semibold">Threshold rules</div>
          <div className="flex items-center gap-2">
            {canEditRules && <button onClick={resetDefaults} className="btn-ghost text-xs" data-testid="reset-defaults">Reset to defaults</button>}
            {canEditRules && <button onClick={addRule} className="btn-ghost text-xs" data-testid="add-rule"><Plus size={12} weight="bold" /> Add rule</button>}
            {canEditRules && <button onClick={save} disabled={busy} className="btn-primary text-xs" data-testid="save-rules"><FloppyDisk size={12} weight="fill" /> Save</button>}
          </div>
        </div>

        <div className="space-y-2">
          {rules.length === 0 && (
            <div className="text-xs p-4 text-center" style={{ color: "var(--ink-3)" }}>No rules configured. Click "Reset to defaults" to load the standard set.</div>
          )}
          {rules.map((r, i) => (
            <div key={i} className="grid grid-cols-1 md:grid-cols-[1fr,100px,100px,1fr,1fr,auto] gap-2 items-center" data-testid={`rule-row-${i}`}>
              <select className="input-field text-sm" value={r.metric} disabled={!canEditRules} onChange={(e) => upd(i, "metric", e.target.value)}>
                {METRICS.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
              </select>
              <select className="input-field text-sm" value={r.op} disabled={!canEditRules} onChange={(e) => upd(i, "op", e.target.value)}>
                {OPS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
              <input className="input-field font-mono text-sm" type="number" step="0.1" value={r.value} disabled={!canEditRules} onChange={(e) => upd(i, "value", e.target.value)} />
              <select className="input-field text-sm" value={r.severity} disabled={!canEditRules} onChange={(e) => upd(i, "severity", e.target.value)}>
                {SEVS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
              </select>
              <input className="input-field text-sm" placeholder="Label (optional)" value={r.label || ""} disabled={!canEditRules} onChange={(e) => upd(i, "label", e.target.value)} />
              {canEditRules && (
                <button onClick={() => rm(i)} className="p-2 rounded-md hover:bg-[var(--surface-2)]" data-testid={`rule-rm-${i}`}>
                  <Trash size={14} />
                </button>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Dry-run */}
      <div className="card-flat p-4">
        <div className="flex items-center gap-2 mb-2"><TestTube size={14} weight="fill" /> <div className="text-sm font-semibold">Dry-run simulator</div></div>
        <p className="text-xs mb-3" style={{ color: "var(--ink-3)" }}>Evaluate test vitals against the saved rules without writing to the database.</p>
        <div className="grid grid-cols-1 md:grid-cols-[140px,140px,auto] gap-2 items-end">
          <div>
            <label className="label-micro">SpO₂</label>
            <input className="input-field font-mono text-sm" type="number" value={testSpo2} onChange={(e) => setTestSpo2(e.target.value)} data-testid="dryrun-spo2" />
          </div>
          <div>
            <label className="label-micro">GCS</label>
            <input className="input-field font-mono text-sm" type="number" value={testGcs} onChange={(e) => setTestGcs(e.target.value)} data-testid="dryrun-gcs" />
          </div>
          <button onClick={dryRun} className="btn-primary text-sm" data-testid="dryrun-btn"><TestTube size={14} weight="fill" /> Run</button>
        </div>
        {testResult && (
          <div className="mt-3 text-sm p-3 rounded-md" style={{ background: testResult.would_fire ? "rgba(220,53,69,0.08)" : "var(--surface-2)" }}>
            {testResult.would_fire ? (
              <>
                <div className="flex items-center gap-2 mb-1 font-semibold" style={{ color: "var(--danger, #dc3545)" }}>
                  <Warning size={14} weight="fill" /> Would fire — {testResult.triggers.length} rule(s)
                </div>
                <ul className="text-xs ml-5 list-disc">
                  {testResult.triggers.map((t, i) => (
                    <li key={i}>{t.label} <span className="font-mono">({t.metric} {t.op} {t.value}, {t.severity})</span></li>
                  ))}
                </ul>
              </>
            ) : (
              <div className="flex items-center gap-2" style={{ color: "var(--ink-2)" }}>
                <CheckCircle size={14} weight="fill" /> No rules would fire for these vitals.
              </div>
            )}
          </div>
        )}
      </div>

      {toast && (
        <div
          className="fixed bottom-6 right-6 px-4 py-3 rounded-md text-sm shadow-lg flex items-center gap-2"
          style={{ background: toast.kind === "ok" ? "var(--primary)" : "var(--danger, #dc3545)", color: "var(--inverse)" }}
          data-testid="escalation-toast"
        >
          {toast.kind === "ok" ? <CheckCircle size={14} weight="fill" /> : <Warning size={14} weight="fill" />}
          {toast.msg}
        </div>
      )}
    </div>
  );
}
