import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import { motion } from "framer-motion";
import { Bed, Users, Heartbeat, Microphone, ClipboardText, ShieldCheck, ArrowUpRight } from "@phosphor-icons/react";

export default function Overview() {
  const { user, session, delegation } = useAuth();
  const [wards, setWards] = useState([]);
  const [patients, setPatients] = useState([]);

  useEffect(() => {
    (async () => {
      try {
        const [w, p] = await Promise.all([
          api.get("/wards"),
          api.get("/patients?include_deleted=false"),
        ]);
        setWards(w?.data || []);
        setPatients(p?.data || []);
      } catch (e) {
        console.warn("[Overview] load failed:", e?.response?.status || e?.message);
      }
    })();
  }, []);

  const totalActive = patients.length;
  const criticalCount = patients.filter((p) => (p.diagnosis_summary || "").match(/SAH|EDH|SDH|ICH|CVA/i)).length;

  return (
    <div className="space-y-8">
      <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }}>
        <div className="label-micro mb-2">Overview</div>
        <h1 style={{ fontSize: "44px", lineHeight: 1.05, fontFamily: "Instrument Serif" }}>
          {user?.name?.split(" ")[0]}, <span style={{ fontStyle: "italic" }}>department snapshot.</span>
        </h1>
      </motion.div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard label="Active Patients" value={totalActive} icon={Users} testid="stat-patients" />
        <StatCard label="Critical Cases" value={criticalCount} icon={Heartbeat} tint="alert" testid="stat-critical" />
        <StatCard label="Wards Active" value={wards.filter(w => w.active_patient_count > 0).length} icon={Bed} testid="stat-wards" />
        <StatCard label="Your Role" value={user?.role?.replace("_", " ")} icon={ShieldCheck} mono={false} testid="stat-role" />
      </div>

      <div>
        <div className="label-micro mb-3">Quick Actions</div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <ActionLink to="/voice" title="Voice Note" subtitle="Dictate → 5 structured cards → e-sign" icon={Microphone} testid="action-voice" />
          <ActionLink to="/handover" title="Handover Board" subtitle="Structured shift-change timeline" icon={ClipboardText} testid="action-handover" />
          <ActionLink to="/wards" title="Ward Dashboard" subtitle="ICU · ER · General · OPD · Opinions" icon={Bed} testid="action-wards" />
        </div>
      </div>

      <div>
        <div className="flex items-baseline justify-between mb-3">
          <h2 className="text-2xl">Ward snapshot</h2>
          <Link to="/wards" className="text-xs uppercase tracking-[0.2em] flex items-center gap-1" style={{ color: "var(--primary)" }} data-testid="view-all-wards">
            Open all <ArrowUpRight size={12} />
          </Link>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
          {wards.map((w) => (
            <Link key={w.id} to={`/wards/${w.id}`} className="card-flat p-4 hover:-translate-y-[1px] transition-transform block" data-testid={`ward-tile-${w.id}`}>
              <div className="label-micro mb-1" style={{ color: "var(--ink-3)" }}>{w.kind}</div>
              <div className="text-lg leading-tight">{w.name}</div>
              <div className="mt-3 flex items-baseline justify-between">
                <span className="font-mono text-2xl" style={{ color: "var(--primary)" }}>{w.active_patient_count}</span>
                <span className="text-xs" style={{ color: "var(--ink-3)" }}>/{w.capacity}</span>
              </div>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}

function StatCard({ label, value, icon: Icon, tint, testid }) {
  return (
    <div className="card-flat p-5" data-testid={testid}>
      <div className="flex items-start justify-between">
        <div className="label-micro">{label}</div>
        <Icon size={18} weight="duotone" color={tint === "alert" ? "var(--alert)" : "var(--ink-3)"} />
      </div>
      <div className="mt-3 text-3xl font-mono tracking-tight capitalize">{value}</div>
    </div>
  );
}

function ActionLink({ to, title, subtitle, icon: Icon, testid }) {
  return (
    <Link to={to} className="card-flat p-5 flex items-center gap-4 hover:-translate-y-[1px] transition-transform" data-testid={testid}>
      <div className="w-11 h-11 rounded-md flex items-center justify-center shrink-0" style={{ background: "var(--primary)", color: "var(--inverse)" }}>
        <Icon size={20} weight="duotone" />
      </div>
      <div className="flex-1">
        <div className="font-medium">{title}</div>
        <div className="text-xs" style={{ color: "var(--ink-3)" }}>{subtitle}</div>
      </div>
      <ArrowUpRight size={16} />
    </Link>
  );
}
