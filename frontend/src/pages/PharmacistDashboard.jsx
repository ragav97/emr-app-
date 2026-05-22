import React, { useState, useEffect } from "react";
import { api } from "../lib/api";
import { Pill, Package, ShoppingCart, CheckCircle, Warning, ShieldWarning, HandPointing, ArrowsClockwise, MagnifyingGlass } from "@phosphor-icons/react";
import { useAuth } from "../lib/AuthContext";
import { motion, AnimatePresence } from "framer-motion";

export default function PharmacistDashboard() {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState("queue"); // queue, inventory, b2b
  const [queue, setQueue] = useState([]);
  const [inventory, setInventory] = useState([]);
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    setLoading(true);
    try {
      if (activeTab === "queue") {
        const { data } = await api.get("/pharmacy/queue");
        setQueue(data || []);
      } else {
        const { data } = await api.get("/pharmacy/inventory");
        setInventory(data || []);
      }
    } catch (e) {
      console.error("Failed to load pharmacy data", e);
    }
    setLoading(false);
  };

  useEffect(() => {
    loadData();
  }, [activeTab]);

  return (
    <div className="max-w-6xl mx-auto space-y-6 p-4 md:p-6 pb-24">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-end justify-between border-b pb-4 gap-4" style={{ borderColor: "var(--border)" }}>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Central Pharmacy</h1>
          <p className="text-sm mt-1" style={{ color: "var(--ink-3)" }}>
            Welcome back, {user?.name}. Manage ward indents and distributor procurement.
          </p>
        </div>
        <button onClick={loadData} className="btn-secondary text-sm h-10">
          <ArrowsClockwise size={16} className={loading ? "animate-spin" : ""} /> Refresh
        </button>
      </div>

      {/* Tabs */}
      <div className="flex bg-[var(--surface-2)] p-1.5 rounded-xl w-full md:w-fit overflow-x-auto hide-scrollbar">
        <TabButton active={activeTab === "queue"} onClick={() => setActiveTab("queue")} icon={<HandPointing size={18} />} label="Dispense Queue" count={queue.length} />
        <TabButton active={activeTab === "inventory"} onClick={() => setActiveTab("inventory")} icon={<Package size={18} />} label="Live Inventory" />
        <TabButton active={activeTab === "b2b"} onClick={() => setActiveTab("b2b")} icon={<ShoppingCart size={18} />} label="B2B Procurement" alert={inventory.some(i => i.quantity < 50)} />
      </div>

      {/* Content Area */}
      <div className="min-h-[50vh]">
        {loading ? (
          <div className="flex items-center justify-center h-40 animate-pulse text-[var(--ink-3)]">
            Loading data...
          </div>
        ) : (
          <AnimatePresence mode="wait">
            <motion.div key={activeTab} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} transition={{ duration: 0.2 }}>
              {activeTab === "queue" && <DispenseQueue queue={queue} onReload={loadData} />}
              {activeTab === "inventory" && <InventoryTable inventory={inventory} onReload={loadData} />}
              {activeTab === "b2b" && <B2BProcurement inventory={inventory} />}
            </motion.div>
          </AnimatePresence>
        )}
      </div>
    </div>
  );
}

// ──────────────────────────────────────────────────────────────────────────────
// Tab 1: Dispense Queue
// ──────────────────────────────────────────────────────────────────────────────
function DispenseQueue({ queue, onReload }) {
  const [dispenseModal, setDispenseModal] = useState(null); // holds the order object
  
  if (queue.length === 0) {
    return (
      <div className="card-flat p-12 text-center text-[var(--ink-3)]">
        <CheckCircle size={48} weight="duotone" className="mx-auto mb-4 opacity-50 text-[var(--safe)]" />
        <h3 className="text-lg font-medium text-[var(--ink-1)]">All caught up!</h3>
        <p>No active orders waiting for dispensing.</p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="relative mb-4">
        <MagnifyingGlass size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--ink-3)]" />
        <input type="text" placeholder="Search drug or patient ID..." className="input-field pl-9 w-full md:w-1/3" />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {queue.map((order) => (
          <div key={order.id} className="card-flat p-4 border-l-4" style={{ borderLeftColor: order.is_high_alert ? "var(--critical)" : "var(--brand)" }}>
            <div className="flex justify-between items-start mb-2">
              <div className="font-semibold text-lg">{order.drug}</div>
              <span className="chip bg-blue-50 text-blue-800 border-blue-200 font-mono text-[10px]">
                {order.intent === "WARD" ? "WARD MAR" : "TAKE-HOME"}
              </span>
            </div>
            
            <div className="font-mono text-sm mb-3 text-[var(--ink-2)]">
              {order.dose} · {order.route} · {order.frequency}
            </div>

            <div className="flex gap-2 mb-4">
              {order.is_high_alert && <span className="chip bg-red-100 text-red-800 border-red-200 text-[10px]"><Warning size={12}/> High Alert</span>}
              {order.lasa_tag && <span className="chip bg-yellow-100 text-yellow-800 border-yellow-200 text-[10px]"><ShieldWarning size={12}/> LASA</span>}
            </div>

            <div className="flex items-center justify-between mt-4 pt-3 border-t border-[var(--border)]">
              <div className="text-xs text-[var(--ink-3)]">
                Ordered by Dr. {order.ordered_by_name} <br/>
                Patient ID: <span className="font-mono">{order.patient_id.substring(0, 8)}</span>
              </div>
              <button onClick={() => setDispenseModal(order)} className="btn-primary py-1.5 px-3 text-sm">
                Dispense
              </button>
            </div>
          </div>
        ))}
      </div>

      {dispenseModal && (
        <DispenseModal order={dispenseModal} onClose={() => setDispenseModal(null)} onSuccess={() => { setDispenseModal(null); onReload(); }} />
      )}
    </div>
  );
}

// ──────────────────────────────────────────────────────────────────────────────
// Tab 2: Inventory Table
// ──────────────────────────────────────────────────────────────────────────────
function InventoryTable({ inventory, onReload }) {
  if (inventory.length === 0) {
    return <div className="text-center p-12 text-[var(--ink-3)]">No inventory loaded yet.</div>;
  }

  return (
    <div className="card-flat overflow-x-auto">
      <table className="w-full text-sm text-left">
        <thead className="bg-[var(--surface-2)] text-[var(--ink-2)] uppercase text-xs">
          <tr>
            <th className="px-4 py-3 font-semibold">Drug Name</th>
            <th className="px-4 py-3 font-semibold">Batch No.</th>
            <th className="px-4 py-3 font-semibold">Distributor</th>
            <th className="px-4 py-3 font-semibold">Expiry</th>
            <th className="px-4 py-3 font-semibold text-right">Quantity on Hand</th>
          </tr>
        </thead>
        <tbody className="divide-y" style={{ borderColor: "var(--border)" }}>
          {inventory.map((item) => (
            <tr key={item.id} className="hover:bg-[var(--surface-1)] transition-colors">
              <td className="px-4 py-3 font-medium">{item.drug_name}</td>
              <td className="px-4 py-3 font-mono text-[var(--ink-2)]">{item.batch_number}</td>
              <td className="px-4 py-3">{item.distributor_name}</td>
              <td className="px-4 py-3 font-mono">{item.expiry_date}</td>
              <td className="px-4 py-3 text-right">
                <span className={`font-mono font-semibold ${item.quantity < 50 ? 'text-[var(--critical)]' : 'text-[var(--safe)]'}`}>
                  {item.quantity}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ──────────────────────────────────────────────────────────────────────────────
// Tab 3: B2B Procurement (The PCD Trojan Horse)
// ──────────────────────────────────────────────────────────────────────────────
function B2BProcurement({ inventory }) {
  const lowStockItems = inventory.filter(i => i.quantity < 50);

  return (
    <div className="space-y-6">
      <div className="card-flat p-6 border-l-4 border-l-blue-500 bg-blue-50/30">
        <h3 className="text-lg font-semibold text-blue-900 flex items-center gap-2">
          <ShoppingCart weight="duotone" /> Smart Procurement
        </h3>
        <p className="text-sm text-blue-800 mt-2 max-w-3xl">
          The system analyzes average daily consumption against your active ward orders. 
          When stock drops below the safety threshold, 1-Click POs are generated for your preferred PCD network.
        </p>
      </div>

      <h4 className="font-semibold text-[var(--ink-1)]">Recommended Actions</h4>
      
      {lowStockItems.length === 0 ? (
        <div className="p-8 text-center text-[var(--ink-3)] border border-dashed rounded-xl">
          Inventory levels are optimal. No purchase orders required today.
        </div>
      ) : (
        <div className="space-y-3">
          {lowStockItems.map(item => (
            <div key={item.id} className="card-flat p-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div>
                <div className="font-semibold text-lg">{item.drug_name}</div>
                <div className="text-sm text-red-600 font-medium mt-1">
                  CRITICAL STOCK: Only {item.quantity} units remaining (Batch: {item.batch_number})
                </div>
                <div className="text-xs text-[var(--ink-3)] mt-1">Previous Supplier: {item.distributor_name}</div>
              </div>
              
              <div className="flex gap-2">
                <button className="btn-secondary text-sm">Download PDF PO</button>
                <button className="btn-primary text-sm bg-blue-600 hover:bg-blue-700 border-none shadow-md">
                  Send to PCD Network
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ──────────────────────────────────────────────────────────────────────────────
// Subcomponents & Helpers
// ──────────────────────────────────────────────────────────────────────────────
function TabButton({ active, onClick, icon, label, count, alert }) {
  return (
    <button
      onClick={onClick}
      className={`flex items-center gap-2 px-4 py-2.5 rounded-lg text-sm font-medium transition-all whitespace-nowrap
        ${active ? "bg-white shadow-sm text-[var(--brand)]" : "text-[var(--ink-3)] hover:text-[var(--ink-1)]"}`}
    >
      {icon} {label}
      {count !== undefined && count > 0 && (
        <span className="bg-[var(--brand)] text-white text-[10px] px-1.5 py-0.5 rounded-full min-w-[20px] text-center">
          {count}
        </span>
      )}
      {alert && <div className="w-2 h-2 rounded-full bg-[var(--critical)]" />}
    </button>
  );
}

// Dispense Modal (For deducting stock)
function DispenseModal({ order, onClose, onSuccess }) {
  const [form, setForm] = useState({ batch_number: "", quantity_dispensed: 1 });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const submit = async () => {
    if (!form.batch_number || !form.quantity_dispensed) { setErr("Batch and quantity required."); return; }
    setBusy(true); setErr("");
    try {
      await api.post("/pharmacy/dispense", {
        order_id: order.id,
        batch_number: form.batch_number,
        quantity_dispensed: parseInt(form.quantity_dispensed),
      });
      onSuccess();
    } catch (e) {
      setErr(e?.response?.data?.detail || "Failed to dispense. Check batch number and stock.");
    } finally { setBusy(false); }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4 backdrop-blur-sm">
      <div className="card-flat w-full max-w-md p-6 space-y-4">
        <h2 className="text-lg font-semibold border-b pb-3">Dispense Medication</h2>
        
        <div className="p-3 bg-[var(--surface-2)] rounded-lg">
          <div className="font-semibold">{order.drug}</div>
          <div className="text-sm font-mono mt-1">{order.dose} · {order.route} · {order.frequency}</div>
        </div>

        <div className="space-y-3">
          <div>
            <label className="label-micro">Batch Number</label>
            <input className="input-field" placeholder="Scan or type batch..." value={form.batch_number} onChange={e => setForm({...form, batch_number: e.target.value})} />
          </div>
          <div>
            <label className="label-micro">Quantity to Dispense (Units/Vials)</label>
            <input type="number" className="input-field" value={form.quantity_dispensed} onChange={e => setForm({...form, quantity_dispensed: e.target.value})} />
          </div>
        </div>

        {err && <div className="text-sm text-red-600 bg-red-50 p-2 rounded">{err}</div>}

        <div className="flex justify-end gap-2 pt-4 border-t">
          <button onClick={onClose} className="btn-secondary">Cancel</button>
          <button onClick={submit} disabled={busy} className="btn-primary">
            {busy ? "Processing..." : "Deduct Stock & Dispense"}
          </button>
        </div>
      </div>
    </div>
  );
}import React, { useState, useEffect } from "react";
import { api } from "../lib/api";
import { Pill, Package, ShoppingCart, CheckCircle, Warning, ShieldWarning, HandPointing, ArrowsClockwise, MagnifyingGlass } from "@phosphor-icons/react";
import { useAuth } from "../lib/AuthContext";
import { motion, AnimatePresence } from "framer-motion";

export default function PharmacistDashboard() {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState("queue"); // queue, inventory, b2b
  const [queue, setQueue] = useState([]);
  const [inventory, setInventory] = useState([]);
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    setLoading(true);
    try {
      if (activeTab === "queue") {
        const { data } = await api.get("/pharmacy/queue");
        setQueue(data || []);
      } else {
        const { data } = await api.get("/pharmacy/inventory");
        setInventory(data || []);
      }
    } catch (e) {
      console.error("Failed to load pharmacy data", e);
    }
    setLoading(false);
  };

  useEffect(() => {
    loadData();
  }, [activeTab]);

  return (
    <div className="max-w-6xl mx-auto space-y-6 p-4 md:p-6 pb-24">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-end justify-between border-b pb-4 gap-4" style={{ borderColor: "var(--border)" }}>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Central Pharmacy</h1>
          <p className="text-sm mt-1" style={{ color: "var(--ink-3)" }}>
            Welcome back, {user?.name}. Manage ward indents and distributor procurement.
          </p>
        </div>
        <button onClick={loadData} className="btn-secondary text-sm h-10">
          <ArrowsClockwise size={16} className={loading ? "animate-spin" : ""} /> Refresh
        </button>
      </div>

      {/* Tabs */}
      <div className="flex bg-[var(--surface-2)] p-1.5 rounded-xl w-full md:w-fit overflow-x-auto hide-scrollbar">
        <TabButton active={activeTab === "queue"} onClick={() => setActiveTab("queue")} icon={<HandPointing size={18} />} label="Dispense Queue" count={queue.length} />
        <TabButton active={activeTab === "inventory"} onClick={() => setActiveTab("inventory")} icon={<Package size={18} />} label="Live Inventory" />
        <TabButton active={activeTab === "b2b"} onClick={() => setActiveTab("b2b")} icon={<ShoppingCart size={18} />} label="B2B Procurement" alert={inventory.some(i => i.quantity < 50)} />
      </div>

      {/* Content Area */}
      <div className="min-h-[50vh]">
        {loading ? (
          <div className="flex items-center justify-center h-40 animate-pulse text-[var(--ink-3)]">
            Loading data...
          </div>
        ) : (
          <AnimatePresence mode="wait">
            <motion.div key={activeTab} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }} transition={{ duration: 0.2 }}>
              {activeTab === "queue" && <DispenseQueue queue={queue} onReload={loadData} />}
              {activeTab === "inventory" && <InventoryTable inventory={inventory} onReload={loadData} />}
              {activeTab === "b2b" && <B2BProcurement inventory={inventory} />}
            </motion.div>
          </AnimatePresence>
        )}
      </div>
    </div>
  );
}

// ──────────────────────────────────────────────────────────────────────────────
// Tab 1: Dispense Queue
// ──────────────────────────────────────────────────────────────────────────────
function DispenseQueue({ queue, onReload }) {
  const [dispenseModal, setDispenseModal] = useState(null); // holds the order object
  
  if (queue.length === 0) {
    return (
      <div className="card-flat p-12 text-center text-[var(--ink-3)]">
        <CheckCircle size={48} weight="duotone" className="mx-auto mb-4 opacity-50 text-[var(--safe)]" />
        <h3 className="text-lg font-medium text-[var(--ink-1)]">All caught up!</h3>
        <p>No active orders waiting for dispensing.</p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="relative mb-4">
        <MagnifyingGlass size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--ink-3)]" />
        <input type="text" placeholder="Search drug or patient ID..." className="input-field pl-9 w-full md:w-1/3" />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {queue.map((order) => (
          <div key={order.id} className="card-flat p-4 border-l-4" style={{ borderLeftColor: order.is_high_alert ? "var(--critical)" : "var(--brand)" }}>
            <div className="flex justify-between items-start mb-2">
              <div className="font-semibold text-lg">{order.drug}</div>
              <span className="chip bg-blue-50 text-blue-800 border-blue-200 font-mono text-[10px]">
                {order.intent === "WARD" ? "WARD MAR" : "TAKE-HOME"}
              </span>
            </div>
            
            <div className="font-mono text-sm mb-3 text-[var(--ink-2)]">
              {order.dose} · {order.route} · {order.frequency}
            </div>

            <div className="flex gap-2 mb-4">
              {order.is_high_alert && <span className="chip bg-red-100 text-red-800 border-red-200 text-[10px]"><Warning size={12}/> High Alert</span>}
              {order.lasa_tag && <span className="chip bg-yellow-100 text-yellow-800 border-yellow-200 text-[10px]"><ShieldWarning size={12}/> LASA</span>}
            </div>

            <div className="flex items-center justify-between mt-4 pt-3 border-t border-[var(--border)]">
              <div className="text-xs text-[var(--ink-3)]">
                Ordered by Dr. {order.ordered_by_name} <br/>
                Patient ID: <span className="font-mono">{order.patient_id.substring(0, 8)}</span>
              </div>
              <button onClick={() => setDispenseModal(order)} className="btn-primary py-1.5 px-3 text-sm">
                Dispense
              </button>
            </div>
          </div>
        ))}
      </div>

      {dispenseModal && (
        <DispenseModal order={dispenseModal} onClose={() => setDispenseModal(null)} onSuccess={() => { setDispenseModal(null); onReload(); }} />
      )}
    </div>
  );
}

// ──────────────────────────────────────────────────────────────────────────────
// Tab 2: Inventory Table
// ──────────────────────────────────────────────────────────────────────────────
function InventoryTable({ inventory, onReload }) {
  if (inventory.length === 0) {
    return <div className="text-center p-12 text-[var(--ink-3)]">No inventory loaded yet.</div>;
  }

  return (
    <div className="card-flat overflow-x-auto">
      <table className="w-full text-sm text-left">
        <thead className="bg-[var(--surface-2)] text-[var(--ink-2)] uppercase text-xs">
          <tr>
            <th className="px-4 py-3 font-semibold">Drug Name</th>
            <th className="px-4 py-3 font-semibold">Batch No.</th>
            <th className="px-4 py-3 font-semibold">Distributor</th>
            <th className="px-4 py-3 font-semibold">Expiry</th>
            <th className="px-4 py-3 font-semibold text-right">Quantity on Hand</th>
          </tr>
        </thead>
        <tbody className="divide-y" style={{ borderColor: "var(--border)" }}>
          {inventory.map((item) => (
            <tr key={item.id} className="hover:bg-[var(--surface-1)] transition-colors">
              <td className="px-4 py-3 font-medium">{item.drug_name}</td>
              <td className="px-4 py-3 font-mono text-[var(--ink-2)]">{item.batch_number}</td>
              <td className="px-4 py-3">{item.distributor_name}</td>
              <td className="px-4 py-3 font-mono">{item.expiry_date}</td>
              <td className="px-4 py-3 text-right">
                <span className={`font-mono font-semibold ${item.quantity < 50 ? 'text-[var(--critical)]' : 'text-[var(--safe)]'}`}>
                  {item.quantity}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ──────────────────────────────────────────────────────────────────────────────
// Tab 3: B2B Procurement (The PCD Trojan Horse)
// ──────────────────────────────────────────────────────────────────────────────
function B2BProcurement({ inventory }) {
  const lowStockItems = inventory.filter(i => i.quantity < 50);

  return (
    <div className="space-y-6">
      <div className="card-flat p-6 border-l-4 border-l-blue-500 bg-blue-50/30">
        <h3 className="text-lg font-semibold text-blue-900 flex items-center gap-2">
          <ShoppingCart weight="duotone" /> Smart Procurement
        </h3>
        <p className="text-sm text-blue-800 mt-2 max-w-3xl">
          The system analyzes average daily consumption against your active ward orders. 
          When stock drops below the safety threshold, 1-Click POs are generated for your preferred PCD network.
        </p>
      </div>

      <h4 className="font-semibold text-[var(--ink-1)]">Recommended Actions</h4>
      
      {lowStockItems.length === 0 ? (
        <div className="p-8 text-center text-[var(--ink-3)] border border-dashed rounded-xl">
          Inventory levels are optimal. No purchase orders required today.
        </div>
      ) : (
        <div className="space-y-3">
          {lowStockItems.map(item => (
            <div key={item.id} className="card-flat p-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div>
                <div className="font-semibold text-lg">{item.drug_name}</div>
                <div className="text-sm text-red-600 font-medium mt-1">
                  CRITICAL STOCK: Only {item.quantity} units remaining (Batch: {item.batch_number})
                </div>
                <div className="text-xs text-[var(--ink-3)] mt-1">Previous Supplier: {item.distributor_name}</div>
              </div>
              
              <div className="flex gap-2">
                <button className="btn-secondary text-sm">Download PDF PO</button>
                <button className="btn-primary text-sm bg-blue-600 hover:bg-blue-700 border-none shadow-md">
                  Send to PCD Network
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ──────────────────────────────────────────────────────────────────────────────
// Subcomponents & Helpers
// ──────────────────────────────────────────────────────────────────────────────
function TabButton({ active, onClick, icon, label, count, alert }) {
  return (
    <button
      onClick={onClick}
      className={`flex items-center gap-2 px-4 py-2.5 rounded-lg text-sm font-medium transition-all whitespace-nowrap
        ${active ? "bg-white shadow-sm text-[var(--brand)]" : "text-[var(--ink-3)] hover:text-[var(--ink-1)]"}`}
    >
      {icon} {label}
      {count !== undefined && count > 0 && (
        <span className="bg-[var(--brand)] text-white text-[10px] px-1.5 py-0.5 rounded-full min-w-[20px] text-center">
          {count}
        </span>
      )}
      {alert && <div className="w-2 h-2 rounded-full bg-[var(--critical)]" />}
    </button>
  );
}

// Dispense Modal (For deducting stock)
function DispenseModal({ order, onClose, onSuccess }) {
  const [form, setForm] = useState({ batch_number: "", quantity_dispensed: 1 });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const submit = async () => {
    if (!form.batch_number || !form.quantity_dispensed) { setErr("Batch and quantity required."); return; }
    setBusy(true); setErr("");
    try {
      await api.post("/pharmacy/dispense", {
        order_id: order.id,
        batch_number: form.batch_number,
        quantity_dispensed: parseInt(form.quantity_dispensed),
      });
      onSuccess();
    } catch (e) {
      setErr(e?.response?.data?.detail || "Failed to dispense. Check batch number and stock.");
    } finally { setBusy(false); }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4 backdrop-blur-sm">
      <div className="card-flat w-full max-w-md p-6 space-y-4">
        <h2 className="text-lg font-semibold border-b pb-3">Dispense Medication</h2>
        
        <div className="p-3 bg-[var(--surface-2)] rounded-lg">
          <div className="font-semibold">{order.drug}</div>
          <div className="text-sm font-mono mt-1">{order.dose} · {order.route} · {order.frequency}</div>
        </div>

        <div className="space-y-3">
          <div>
            <label className="label-micro">Batch Number</label>
            <input className="input-field" placeholder="Scan or type batch..." value={form.batch_number} onChange={e => setForm({...form, batch_number: e.target.value})} />
          </div>
          <div>
            <label className="label-micro">Quantity to Dispense (Units/Vials)</label>
            <input type="number" className="input-field" value={form.quantity_dispensed} onChange={e => setForm({...form, quantity_dispensed: e.target.value})} />
          </div>
        </div>

        {err && <div className="text-sm text-red-600 bg-red-50 p-2 rounded">{err}</div>}

        <div className="flex justify-end gap-2 pt-4 border-t">
          <button onClick={onClose} className="btn-secondary">Cancel</button>
          <button onClick={submit} disabled={busy} className="btn-primary">
            {busy ? "Processing..." : "Deduct Stock & Dispense"}
          </button>
        </div>
      </div>
    </div>
  );
}