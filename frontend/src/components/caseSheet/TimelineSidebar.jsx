import React from "react";
import { motion, AnimatePresence } from "framer-motion";
import { CaretDoubleLeft, CaretDoubleRight } from "@phosphor-icons/react";

/**
 * Left rail — chronological date buckets built from clinical notes.
 * Scroll-synced to the workspace via `activeDate` state owned by the parent.
 */
export default function TimelineSidebar({
  dateBuckets, activeDate, setActiveDate,
  patient, sidebarOpen, setSidebarOpen,
}) {
  return (
    <>
      <AnimatePresence>
        {sidebarOpen && (
          <motion.aside
            initial={{ width: 0, opacity: 0 }}
            animate={{ width: 180, opacity: 1 }}
            exit={{ width: 0, opacity: 0 }}
            className="shrink-0 overflow-hidden"
            data-testid="timeline-sidebar"
          >
            <div className="card-flat p-3 sticky top-[140px]">
              <div className="label-micro mb-3 flex items-center justify-between">
                <span>Date axis</span>
                <button
                  onClick={() => setSidebarOpen(false)}
                  className="p-1 rounded hover:bg-[var(--surface-2)]"
                  data-testid="collapse-sidebar"
                >
                  <CaretDoubleLeft size={12} />
                </button>
              </div>
              <ol className="relative space-y-1">
                <div
                  className="absolute top-0 bottom-0 left-[6px] w-[2px]"
                  style={{ background: "var(--border)" }}
                />
                {dateBuckets.map(([d, items]) => (
                  <TimelineItem
                    key={d}
                    date={d}
                    count={items.length}
                    isActive={activeDate === d}
                    isAdmitDay={d === patient?.admission_date?.slice(0, 10)}
                    onClick={() => setActiveDate(d)}
                  />
                ))}
                {dateBuckets.length === 0 && (
                  <div className="text-xs italic" style={{ color: "var(--ink-3)" }}>
                    No notes yet.
                  </div>
                )}
              </ol>
            </div>
          </motion.aside>
        )}
      </AnimatePresence>

      {!sidebarOpen && (
        <button
          onClick={() => setSidebarOpen(true)}
          className="p-2 rounded-md border self-start hover:bg-[var(--surface-2)]"
          style={{ borderColor: "var(--border)" }}
          data-testid="expand-sidebar"
        >
          <CaretDoubleRight size={14} />
        </button>
      )}
    </>
  );
}

function TimelineItem({ date, count, isActive, isAdmitDay, onClick }) {
  const dt = new Date(date);
  return (
    <li>
      <button
        onClick={onClick}
        data-testid={`date-axis-${date}`}
        className="w-full text-left pl-5 pr-2 py-1.5 rounded-md transition relative hover:bg-[var(--surface-2)]"
        style={{
          background: isActive ? "var(--primary)" : "transparent",
          color: isActive ? "var(--inverse)" : "var(--ink)",
        }}
      >
        <div
          className="absolute left-[3px] top-1/2 -translate-y-1/2 w-2 h-2 rounded-full"
          style={{ background: isActive ? "var(--inverse)" : "var(--primary)" }}
        />
        <div className="text-xs font-mono">
          {dt.toLocaleDateString("en-IN", { day: "2-digit", month: "short" })}
        </div>
        <div className="text-[10px] uppercase tracking-wider opacity-70">
          {dt.toLocaleDateString("en-IN", { weekday: "short" })}
          {count > 0 && ` · ${count}`}
        </div>
        {isAdmitDay && (
          <div
            className="text-[9px] mt-0.5 uppercase tracking-widest"
            style={{ color: isActive ? "var(--inverse)" : "var(--alert)" }}
          >
            Admission
          </div>
        )}
      </button>
    </li>
  );
}
