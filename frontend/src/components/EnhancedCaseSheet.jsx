import React, { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import {
  DownloadSimple, Plus, Sparkle, Receipt,
} from "@phosphor-icons/react";
import EvidenceBasedProtocol from "./EvidenceBasedProtocol";
import TimelineSidebar from "./caseSheet/TimelineSidebar";
import DataEntryTab from "./caseSheet/DataEntryTab";
import AiInsightsTab from "./caseSheet/AiInsightsTab";
import OthersTab from "./caseSheet/OthersTab";

const TABS = [
  ["entry", "Data Entry", Plus],
  ["ai", "AI Insights", Sparkle],
  ["others", "Others", Receipt],
];

/**
 * EnhancedCaseSheet — 3-pane clinical case workstation.
 * - Top: sticky patient header with Export (audit-logged)
 * - Left: chronological date-indexed timeline (scroll-sync)
 * - Right: tabbed workspace: Data Entry (+) | AI Insights | Others
 */
export default function EnhancedCaseSheet({ patient, notes, onRefresh }) {
  const { user } = useAuth();
  const [tab, setTab] = useState("entry");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [activeDate, setActiveDate] = useState(null);

  const dateBuckets = useMemo(
    () => buildDateBuckets(notes, patient),
    [notes, patient],
  );

  useEffect(() => {
    if (!activeDate && dateBuckets.length) setActiveDate(dateBuckets[0][0]);
  }, [dateBuckets, activeDate]);

  const exportCase = async () => {
    try {
      await api.post("/audit/log", {
        action_type: "EXPORT",
        resource_type: "CASE_SHEET",
        resource_id: patient.id,
        metadata: { uhid: patient.uhid, format: "json" },
      });
      const payload = {
        patient, notes,
        exported_at: new Date().toISOString(), exported_by: user,
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `case_${patient.uhid}.json`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      // Export is audit-logged; silent failure acceptable, parent can surface.
      console.error("Export failed:", e);
    }
  };

  return (
    <div className="flex flex-col">
      <CaseHeader
        patient={patient} onRefresh={onRefresh} onExport={exportCase}
      />

      <div className="flex gap-4 mt-4 items-stretch">
        <TimelineSidebar
          dateBuckets={dateBuckets}
          activeDate={activeDate}
          setActiveDate={setActiveDate}
          patient={patient}
          sidebarOpen={sidebarOpen}
          setSidebarOpen={setSidebarOpen}
        />

        <div className="flex-1 min-w-0">
          <Tabs tab={tab} setTab={setTab} />

          {tab === "entry" && (
            <DataEntryTab
              patient={patient}
              activeDate={activeDate}
              onRefresh={onRefresh}
              notes={notes}
            />
          )}
          {tab === "ai" && <AiInsightsTab patient={patient} notes={notes} />}
          {tab === "others" && <OthersTab />}
        </div>
      </div>
    </div>
  );
}

function buildDateBuckets(notes, patient) {
  const byDay = new Map();
  [...notes].reverse().forEach((n) => {
    const d = n.created_at?.slice(0, 10);
    if (!byDay.has(d)) byDay.set(d, []);
    byDay.get(d).push(n);
  });
  const admitDay = patient?.admission_date?.slice(0, 10);
  if (admitDay && !byDay.has(admitDay)) byDay.set(admitDay, []);
  return Array.from(byDay.entries()).sort((a, b) => (a[0] < b[0] ? 1 : -1));
}

function CaseHeader({ patient, onRefresh, onExport }) {
  return (
    <header
      className="sticky top-[64px] md:top-[64px] z-20 glass-header -mx-4 md:-mx-8 px-4 md:px-8 py-3 border-b"
      style={{ borderColor: "var(--border)" }}
      data-testid="case-header"
    >
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-baseline gap-3 flex-wrap">
          <h1
            className="text-2xl md:text-3xl"
            style={{ fontFamily: "Instrument Serif", lineHeight: 1 }}
          >
            {patient.name}
          </h1>
          <span className="chip chip-primary font-mono" data-testid="uhid-chip">
            {patient.uhid}
          </span>
          <span className="text-sm" style={{ color: "var(--ink-2)" }}>
            {patient.age} {patient.gender} · Bed{" "}
            <span className="font-mono">{patient.bed}</span>
          </span>
          <span className="text-sm" style={{ color: "var(--ink-3)" }}>
            · {patient.diagnosis_summary}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <EvidenceBasedProtocol patient={patient} onSaved={onRefresh} />
          <button
            onClick={onExport}
            className="btn-secondary text-sm"
            title="Export & audit-log"
            data-testid="export-case"
          >
            <DownloadSimple size={14} weight="bold" /> Export
          </button>
        </div>
      </div>
    </header>
  );
}

function Tabs({ tab, setTab }) {
  return (
    <div className="flex gap-1 mb-4 border-b" style={{ borderColor: "var(--border)" }}>
      {TABS.map(([k, l, Icon]) => (
        <button
          key={k}
          onClick={() => setTab(k)}
          data-testid={`case-tab-${k}`}
          className="px-4 py-2.5 text-sm transition flex items-center gap-2"
          style={{
            borderBottom: tab === k ? "2px solid var(--primary)" : "2px solid transparent",
            color: tab === k ? "var(--primary)" : "var(--ink-2)",
            fontWeight: tab === k ? 600 : 400,
          }}
        >
          <Icon size={14} weight={tab === k ? "fill" : "regular"} />
          {l}
        </button>
      ))}
    </div>
  );
}
