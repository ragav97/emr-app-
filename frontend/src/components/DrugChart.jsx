import React, { useState, useEffect } from "react";
import { api } from "../lib/api";
import { motion, AnimatePresence } from "framer-motion";
import { Pill, Plus, X, CheckCircle, Stamp, Warning, ShieldWarning, Clock, Pause, Stop, PencilSimple, DeviceRotate, Printer } from "@phosphor-icons/react";
import { useAuth } from "../lib/AuthContext";

const FREQ_OPTIONS = ["STAT", "OD", "BID", "TID", "QID", "Q4H", "Q6H", "Q8H", "Q12H", "HS", "PRN"];
const ROUTE_OPTIONS = ["IV", "PO", "IM", "SC", "IT", "PR", "NGT", "Topical"];

// Helper to generate daily time slots for the matrix based on frequency
const getDailySlots = (freq) => {
  switch (freq) {
    case "STAT": return ["STAT"];
    case "OD": return ["08:00"];
    case "BID": return ["08:00", "20:00"];
    case "TID": return ["08:00", "14:00", "20:00"];
    case "QID": return ["06:00", "12:00", "18:00", "22:00"];
    case "HS": return ["22:00"];
    case "PRN": return ["PRN"];
    default: return ["08:00"];
  }
};

export default function DrugChart({ patientId }) {
  const { user } = useAuth();
  const [orders, setOrders] = useState([]);
  const [showAdd, setShowAdd] = useState(false);
  const [loading, setLoading] = useState(true);

  const canOrder = ["admin", "consultant", "senior_resident", "doctor"].includes(user?.role);
  const canAdminister = ["admin", "consultant", "senior_resident", "doctor", "nurse"].includes(user?.role);

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get(`/drug-orders/${patientId}`);
      setOrders(data || []);
    } catch (e) {
      console.error("Failed to load MAR", e);
    }
    setLoading(false);
  };

  useEffect(() => { load(); }, [patientId]);

  const administer = async (orderId, status = "given", notes = "") => {
    await api.post(`/drug-orders/${orderId}/administer`, { status, notes });
    load();
  };

  const setStatus = async (orderId, status) => {
    await api.patch(`/drug-orders/${orderId}/status`, { status });
    load();
  };

  const handlePrintIndent = async () => {
    try {
      // Calls the backend PDF generation route and triggers an authenticated download
      const response = await api.get(`/drug-orders/${patientId}/indent/pdf`, { responseType: 'blob' });
      const fileUrl = window.URL.createObjectURL(new Blob([response.data], { type: 'application/pdf' }));
      const link = document.createElement('a');
      link.href = fileUrl;
      link.setAttribute('download', `Pharmacy_Indent_${patientId}.pdf`);
      document.body.appendChild(link);
      link.click();
      link.remove();
    } catch (e) {
      console.error("Failed to generate indent PDF", e);
      alert("Could not generate the requisition document. Ensure the backend endpoint is ready.");
    }
  };

  const activeWardOrders = orders.filter(o => o.status === "active" && o.intent !== "DISCHARGE");
  const dischargeOrders = orders.filter(o => o.intent === "DISCHARGE");

  return (
    <div className="space-y-6">
      {/* Header - Stacks on very small screens */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between border-b pb-4 gap-4" style={{ borderColor: "var(--border)" }}>
        <div>
          <h2 className="text-xl font-medium tracking-tight">Medication Administration Record</h2>
          <div className="text-sm flex gap-3 mt-1" style={{ color: "var(--ink-3)" }}>
            <span className="flex items-center gap-1"><CheckCircle size={14} color="var(--safe)" /> {activeWardOrders.length} Active</span>
            <span className="flex items-center gap-1"><Pill size={14} /> {dischargeOrders.length} Take-Home</span>
          </div>
        </div>
        
        {/* Action Buttons */}
        <div className="flex gap-2 w-full sm:w-auto">
          <button onClick={handlePrintIndent} className="btn-secondary shadow-sm min-h-[44px] flex-1 sm:flex-none justify-center">
            <Printer size={16} /> Print Requisition
          </button>
          {canOrder && (
            <button onClick={() => setShowAdd(true)} className="btn-primary shadow-sm min-h-[44px] flex-1 sm:flex-none justify-center">
              <Plus size={16} weight="bold" /> Order Medication
            </button>
          )}
        </div>
      </div>

      {/* MOBILE PORTRAIT NUDGE */}
      {activeWardOrders.length > 0 && (
        <div className="block md:hidden portrait:flex items-center gap-3 p-3 rounded-lg bg-blue-50 text-blue-900 text-sm border border-blue-100 shadow-sm">
          <DeviceRotate size={24} className="animate-pulse shrink-0" />
          <p><strong>Pro Tip:</strong> Rotate your device to landscape for a better view of the administration grid.</p>
        </div>
      )}

      {loading && <div className="animate-pulse flex gap-2 items-center text-sm" style={{ color: "var(--ink-3)" }}><Pill /> Loading Chart...</div>}
      
      {!loading && orders.length === 0 && (
        <div className="card-flat p-12 flex flex-col items-center justify-center border-dashed text-center" style={{ color: "var(--ink-3)" }}>
          <Pill size={42} weight="duotone" className="mb-3 opacity-50" />
          <p>No active medications charted for this patient.</p>
        </div>
      )}

      {/* MATRIX MAR GRID */}
      {!loading && activeWardOrders.length > 0 && (
        <div className="space-y-4">
          <h3 className="text-sm font-semibold uppercase tracking-wider pl-1" style={{ color: "var(--ink-2)" }}>Ward Administration</h3>
          {activeWardOrders.map((o) => (
            <MatrixRow key={o.id} order={o} canAdminister={canAdminister} canOrder={canOrder} onAdminister={administer} onStatus={setStatus} />
          ))}
        </div>
      )}

      {/* DISCHARGE / TAKE-HOME */}
      {!loading && dischargeOrders.length > 0 && (
        <div className="space-y-3 mt-8">
          <h3 className="text-sm font-semibold uppercase tracking-wider pl-1" style={{ color: "var(--ink-2)" }}>Discharge / Take-Home Prescriptions</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {dischargeOrders.map((o) => (
              <div key={o.id} className="card-flat p-4 border-l-4 border-l-[var(--brand)]">
                <div className="font-semibold text-lg">{o.drug}</div>
                <div className="font-mono text-sm my-1">{o.dose} · {o.route} · {o.frequency}</div>
                <div className="text-xs" style={{ color: "var(--ink-3)" }}>Duration: {o.duration_days} days {o.indication && `(${o.indication})`}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      <AnimatePresence>
        {showAdd && <AddOrderModal patientId={patientId} onClose={() => setShowAdd(false)} onAdded={() => { setShowAdd(false); load(); }} />}
      </AnimatePresence>
    </div>
  );
}

// ──────────────────────────────────────────────────────────────────────────────
// The Matrix Row (Mobile Touch Optimized)
// ──────────────────────────────────────────────────────────────────────────────
function MatrixRow({ order, canAdminister, canOrder, onAdminister, onStatus }) {
  const slots = getDailySlots(order.frequency);
  const totalGiven = order.administrations?.length || 0;
  
  return (
    <div className="card-flat p-0 overflow-hidden flex flex-col md:flex-row shadow-sm">
      {/* Left Column: Drug Details */}
      <div className="p-4 md:w-2/5 lg:w-1/3 border-b md:border-b-0 md:border-r bg-[var(--surface-1)] flex flex-col justify-between" style={{ borderColor: "var(--border)" }}>
        <div>
          <div className="flex flex-wrap gap-2 mb-2 items-center">
            <span className="font-bold text-lg leading-tight">{order.drug}</span>
            {order.is_high_alert && <span className="chip bg-red-100 text-red-800 border-red-200 font-semibold" style={{fontSize: '10px'}}><Warning size={12}/> High Alert</span>}
            {order.lasa_tag && <span className="chip bg-yellow-100 text-yellow-800 border-yellow-200 font-semibold" style={{fontSize: '10px'}}><ShieldWarning size={12}/> LASA</span>}
          </div>
          <div className="font-mono text-sm bg-white border px-2 py-1 rounded inline-block shadow-sm" style={{ color: "var(--ink-1)", borderColor: "var(--border)" }}>
            {order.dose} · {order.route} · {order.frequency}
          </div>
        </div>
        
        <div className="text-xs mt-3 space-y-1" style={{ color: "var(--ink-3)" }}>
          <div className="flex items-center gap-1"><Stamp size={12} /> Dr. {order.ordered_by_name}</div>
          {order.duration_days && <div>Stop after: Day {order.duration_days}</div>}
          {order.indication && <div className="italic leading-snug">"{order.indication}"</div>}
        </div>
      </div>

      {/* Right Column: Time Slots Matrix (Horizontally Scrollable on Mobile) */}
      <div className="flex-1 flex flex-col justify-center min-w-0">
        <div className="p-4 overflow-x-auto touch-pan-x hide-scrollbar">
          <div className="text-xs mb-2 font-semibold tracking-wide" style={{ color: "var(--ink-3)" }}>TODAY'S SCHEDULE</div>
          {/* flex-nowrap prevents the time blocks from breaking onto a new line on narrow phones */}
          <div className="flex flex-nowrap gap-3 min-w-max pb-2">
            {slots.map((time, idx) => (
              <div key={idx} className="flex flex-col items-center">
                <span className="text-xs font-mono mb-1.5 font-medium" style={{ color: "var(--ink-2)" }}>{time}</span>
                <button 
                  disabled={!canAdminister}
                  onClick={() => onAdminister(order.id, "given")}
                  // Min 44px height for fat-finger touch targets
                  className="w-16 h-14 rounded-lg border-2 flex flex-col items-center justify-center hover:bg-[var(--brand-light)] hover:border-[var(--brand)] transition-all active:scale-95"
                  style={{ borderColor: "var(--border)", backgroundColor: "var(--surface-2)" }}
                  title="Sign off dose"
                >
                  <CheckCircle size={20} color="var(--ink-3)" weight="bold" />
                </button>
              </div>
            ))}
          </div>

          {/* Audit Trail */}
          {totalGiven > 0 && (
            <div className="mt-2 pt-2 border-t text-[11px] flex gap-2 flex-wrap" style={{ borderColor: "var(--border)", color: "var(--ink-2)" }}>
              <span className="font-semibold text-[var(--safe)]">{totalGiven} doses given total.</span>
              {order.administrations.slice(-3).map((a, i) => (
                 <span key={i} className="whitespace-nowrap">· {new Date(a.timestamp).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})} ({a.nurse_name})</span>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Controls (Stop / Hold) - Horizontal row on mobile, vertical column on desktop */}
      {canOrder && (
        <div className="p-2 border-t md:border-t-0 md:border-l flex flex-row md:flex-col gap-2 justify-end md:justify-start bg-[var(--surface-2)]" style={{ borderColor: "var(--border)" }}>
           <button onClick={() => onStatus(order.id, "held")} className="flex-1 md:flex-none p-3 md:p-2 rounded flex justify-center hover:bg-yellow-200 text-yellow-700 transition active:scale-95 min-h-[44px]" title="Hold"><Pause size={18} weight="bold" /></button>
           <button onClick={() => onStatus(order.id, "stopped")} className="flex-1 md:flex-none p-3 md:p-2 rounded flex justify-center hover:bg-red-200 text-red-700 transition active:scale-95 min-h-[44px]" title="Stop"><Stop size={18} weight="bold" /></button>
        </div>
      )}
    </div>
  );
}

// ──────────────────────────────────────────────────────────────────────────────
// The Ordering Modal (Mobile Touch Optimized)
// ──────────────────────────────────────────────────────────────────────────────
function AddOrderModal({ patientId, onClose, onAdded }) {
  const [form, setForm] = useState({
    drug: "", dose: "", route: "PO", frequency: "BID", indication: "",
    duration_days: "", notes: "", intent: "WARD", is_high_alert: false, lasa_tag: false
  });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const submit = async () => {
    if (!form.drug || !form.dose) { setErr("Drug and dose are required"); return; }
    setBusy(true); setErr("");
    try {
      await api.post("/drug-orders", {
        patient_id: patientId,
        drug: form.drug, dose: form.dose, route: form.route, frequency: form.frequency,
        duration_days: form.duration_days ? parseInt(form.duration_days) : null,
        indication: form.indication || null, notes: form.notes || null,
        intent: form.intent,
        is_high_alert: form.is_high_alert,
        lasa_tag: form.lasa_tag ? "LASA" : null
      });
      onAdded();
    } catch (e) {
      setErr(e?.response?.data?.detail || "Failed to place order.");
    } finally { setBusy(false); }
  };

  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="fixed inset-0 z-50 bg-black/60 flex items-end sm:items-center justify-center sm:p-4 backdrop-blur-sm" onClick={onClose}>
      <motion.div initial={{ y: "100%" }} animate={{ y: 0 }} transition={{ type: "spring", bounce: 0, duration: 0.3 }} 
        className="card-flat w-full max-w-2xl p-0 overflow-hidden shadow-2xl rounded-b-none sm:rounded-2xl max-h-[90vh] flex flex-col" 
        onClick={(e) => e.stopPropagation()}>
        
        <div className="bg-[var(--surface-2)] p-4 border-b flex justify-between items-center shrink-0" style={{ borderColor: "var(--border)" }}>
          <h2 className="text-lg font-semibold">CPOE Order Entry</h2>
          <button onClick={onClose} className="p-2 rounded-full hover:bg-gray-200 active:scale-95 bg-gray-100"><X size={18} weight="bold" /></button>
        </div>

        <div className="p-5 space-y-5 overflow-y-auto hide-scrollbar">
          {/* Intent Toggle */}
          <div className="flex bg-[var(--surface-2)] p-1.5 rounded-xl">
            <button type="button" onClick={() => setForm({...form, intent: "WARD"})} className={`flex-1 py-2.5 text-sm rounded-lg font-semibold transition-all ${form.intent === "WARD" ? "bg-white shadow-sm text-[var(--brand)]" : "text-[var(--ink-3)]"}`}>
              Ward MAR (IPD)
            </button>
            <button type="button" onClick={() => setForm({...form, intent: "DISCHARGE"})} className={`flex-1 py-2.5 text-sm rounded-lg font-semibold transition-all ${form.intent === "DISCHARGE" ? "bg-white shadow-sm text-[var(--brand)]" : "text-[var(--ink-3)]"}`}>
              Take-Home (OPD)
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="sm:col-span-3">
              <label className="label-micro block mb-1">Drug Name</label>
              <input className="input-field text-lg font-medium py-3" placeholder="e.g. Injection Meropenem" value={form.drug} onChange={(e) => setForm({ ...form, drug: e.target.value })} />
            </div>
            
            <div>
              <label className="label-micro block mb-1">Dose</label>
              <input className="input-field font-mono py-3" placeholder="500 mg" value={form.dose} onChange={(e) => setForm({ ...form, dose: e.target.value })} />
            </div>
            <div>
              <label className="label-micro block mb-1">Route</label>
              <select className="input-field py-3" value={form.route} onChange={(e) => setForm({ ...form, route: e.target.value })}>
                {ROUTE_OPTIONS.map((r) => <option key={r} value={r}>{r}</option>)}
              </select>
            </div>
            <div>
              <label className="label-micro block mb-1">Frequency</label>
              <select className="input-field py-3" value={form.frequency} onChange={(e) => setForm({ ...form, frequency: e.target.value })}>
                {FREQ_OPTIONS.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </div>

            <div className="sm:col-span-1">
              <label className="label-micro block mb-1">Duration (Days)</label>
              <input type="number" className="input-field py-3" placeholder="Blank = continuous" value={form.duration_days} onChange={(e) => setForm({ ...form, duration_days: e.target.value })} />
            </div>
            <div className="sm:col-span-2">
              <label className="label-micro block mb-1">Clinical Indication</label>
              <input className="input-field py-3" placeholder="e.g. Seizure prophylaxis" value={form.indication} onChange={(e) => setForm({ ...form, indication: e.target.value })} />
            </div>

            {/* Safety Toggles */}
            <div className="sm:col-span-3 flex flex-col sm:flex-row gap-3 p-3.5 bg-red-50 rounded-xl border border-red-100 mt-1">
              <label className="flex items-center gap-3 text-sm text-red-900 font-semibold cursor-pointer p-2 hover:bg-red-100 rounded-lg transition-colors flex-1">
                <input type="checkbox" checked={form.is_high_alert} onChange={(e) => setForm({...form, is_high_alert: e.target.checked})} className="w-5 h-5 rounded text-red-600 focus:ring-red-500 border-red-300" />
                High-Alert Drug
              </label>
              <label className="flex items-center gap-3 text-sm text-yellow-900 font-semibold cursor-pointer p-2 hover:bg-yellow-100 rounded-lg transition-colors flex-1">
                <input type="checkbox" checked={form.lasa_tag} onChange={(e) => setForm({...form, lasa_tag: e.target.checked})} className="w-5 h-5 rounded text-yellow-600 focus:ring-yellow-500 border-yellow-300" />
                LASA Classification
              </label>
            </div>
          </div>

          {err && <div className="text-sm font-medium text-red-600 bg-red-50 p-3 rounded-lg border border-red-100">{err}</div>}
        </div>

        <div className="bg-[var(--surface-1)] p-4 border-t flex flex-col sm:flex-row justify-end gap-3 shrink-0 pb-safe" style={{ borderColor: "var(--border)" }}>
          <button onClick={onClose} className="btn-secondary w-full sm:w-auto py-3 sm:py-2">Cancel</button>
          <button onClick={submit} disabled={busy} className="btn-primary flex items-center justify-center gap-2 w-full sm:w-auto py-3 sm:py-2">
            <Stamp size={18} weight="fill" /> {busy ? "Signing..." : "Sign & Lock Order"}
          </button>
        </div>

      </motion.div>
    </motion.div>
  );
}