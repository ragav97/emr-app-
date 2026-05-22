import React, { useMemo } from "react";
import { CaretDoubleLeft, CaretDoubleRight } from "@phosphor-icons/react";
import { motion, AnimatePresence } from "framer-motion";

/**
 * Chronological Anchor (vertical timeline axis).
 * Buckets notes/events by ISO date and lets user click to scroll to entries.
 */
export default function TimelineAxis({
  events, activeDate, onPick, open, onToggle, admissionDate, dischargeDate,
}) {
  const buckets = useMemo(() => {
    const by = new Map();
    (events || []).forEach((e) => {
      const d = (e.at || "").slice(0, 10);
      if (!d) return;
      if (!by.has(d)) by.set(d, []);
      by.get(d).push(e);
    });
    if (admissionDate) {
      const d = admissionDate.slice(0, 10);
      if (!by.has(d)) by.set(d, []);
    }
    if (dischargeDate) {
      const d = dischargeDate.slice(0, 10);
      if (!by.has(d)) by.set(d, []);
    }
    return [...by.entries()].sort((a, b) => (a[0] < b[0] ? 1 : -1));
  }, [events, admissionDate, dischargeDate]);

  return (
    <>
      <AnimatePresence>
        {open && (
          <motion.aside
            initial={{ width: 0, opacity: 0 }}
            animate={{ width: 184, opacity: 1 }}
            exit={{ width: 0, opacity: 0 }}
            className="shrink-0 overflow-hidden"
            data-testid="timeline-axis"
          >
            <div className="card-flat p-3 sticky top-[160px]">
              <div className="label-micro mb-3 flex items-center justify-between">
                <span>Timeline</span>
                <button
                  onClick={onToggle}
                  className="p-1 rounded hover:bg-[var(--surface-2)]"
                  data-testid="timeline-collapse"
                  title="Collapse timeline"
                >
                  <CaretDoubleLeft size={12} />
                </button>
              </div>

              {buckets.length === 0 ? (
                <div className="text-xs italic" style={{ color: "var(--ink-3)" }}>
                  No entries yet.
                </div>
              ) : (
                <ol className="relative space-y-1">
                  <div
                    className="absolute top-0 bottom-0 left-[6px] w-[2px]"
                    style={{ background: "var(--border)" }}
                  />
                  {buckets.map(([d, items]) => {
                    const dt = new Date(d);
                    const active = activeDate === d;
                    const isAdmit = admissionDate && d === admissionDate.slice(0, 10);
                    const isDisch = dischargeDate && d === dischargeDate.slice(0, 10);
                    return (
                      <li key={d}>
                        <button
                          onClick={() => onPick(d)}
                          data-testid={`timeline-node-${d}`}
                          className="w-full text-left pl-5 pr-2 py-1.5 rounded-md transition relative hover:bg-[var(--surface-2)]"
                          style={{
                            background: active ? "var(--primary)" : "transparent",
                            color: active ? "var(--inverse)" : "var(--ink)",
                          }}
                        >
                          <div
                            className="absolute left-[3px] top-1/2 -translate-y-1/2 w-2 h-2 rounded-full"
                            style={{ background: active ? "var(--inverse)" : "var(--primary)" }}
                          />
                          <div className="text-xs font-mono">
                            {dt.toLocaleDateString("en-IN", { day: "2-digit", month: "short" })}
                          </div>
                          <div
                            className="text-[10px] uppercase tracking-wider opacity-70"
                          >
                            {dt.toLocaleDateString("en-IN", { weekday: "short" })}
                            {items.length > 0 && ` · ${items.length}`}
                          </div>
                          {isAdmit && (
                            <div
                              className="text-[9px] mt-0.5 uppercase tracking-widest"
                              style={{ color: active ? "var(--inverse)" : "var(--alert)" }}
                            >
                              Admission
                            </div>
                          )}
                          {isDisch && (
                            <div
                              className="text-[9px] mt-0.5 uppercase tracking-widest"
                              style={{ color: active ? "var(--inverse)" : "var(--safe)" }}
                            >
                              Discharge
                            </div>
                          )}
                        </button>
                      </li>
                    );
                  })}
                </ol>
              )}
            </div>
          </motion.aside>
        )}
      </AnimatePresence>

      {!open && (
        <button
          onClick={onToggle}
          className="p-2 rounded-md border self-start hover:bg-[var(--surface-2)]"
          style={{ borderColor: "var(--border)" }}
          data-testid="timeline-expand"
          title="Expand timeline"
        >
          <CaretDoubleRight size={14} />
        </button>
      )}
    </>
  );
}
