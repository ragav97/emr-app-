import React, { useEffect, useRef, useState } from "react";
import { CaretLeft, CaretRight, X } from "@phosphor-icons/react";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function buildWeeks(year, month) {
  const firstDay = new Date(year, month, 1).getDay();
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const weeks = [];
  let row = Array(firstDay).fill(null);
  for (let d = 1; d <= daysInMonth; d++) {
    row.push(d);
    if (row.length === 7) {
      weeks.push(row);
      row = [];
    }
  }
  if (row.length) {
    while (row.length < 7) row.push(null);
    weeks.push(row);
  }
  return weeks;
}

/**
 * Simple month-view static calendar — visual reference only, no events.
 */
export default function CalendarPopover({ onClose }) {
  const [cursor, setCursor] = useState(() => new Date());
  const ref = useRef(null);

  useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  const year = cursor.getFullYear();
  const month = cursor.getMonth();
  const today = new Date();
  const weeks = buildWeeks(year, month);

  return (
    <div
      className="fixed inset-0 z-50 bg-black/40 flex items-start justify-center p-6 md:p-20"
      onClick={onClose}
      data-testid="calendar-popover"
    >
      <div
        ref={ref}
        className="card-flat w-[340px] p-4"
        onClick={(e) => e.stopPropagation()}
        style={{ background: "var(--surface)" }}
      >
        <div className="flex items-center justify-between mb-3">
          <button
            onClick={() => setCursor(new Date(year, month - 1, 1))}
            className="p-1 rounded-md hover:bg-[var(--surface-2)]"
            data-testid="cal-prev"
          >
            <CaretLeft size={16} />
          </button>
          <div
            className="text-sm font-semibold"
            style={{ fontFamily: "Instrument Serif", fontSize: 18 }}
          >
            {cursor.toLocaleDateString("en-IN", { month: "long", year: "numeric" })}
          </div>
          <div className="flex items-center gap-1">
            <button
              onClick={() => setCursor(new Date(year, month + 1, 1))}
              className="p-1 rounded-md hover:bg-[var(--surface-2)]"
              data-testid="cal-next"
            >
              <CaretRight size={16} />
            </button>
            <button
              onClick={onClose}
              className="p-1 rounded-md hover:bg-[var(--surface-2)]"
              data-testid="cal-close"
            >
              <X size={14} />
            </button>
          </div>
        </div>

        <div
          className="grid grid-cols-7 gap-1 text-center text-[10px] uppercase tracking-wider mb-1"
          style={{ color: "var(--ink-3)" }}
        >
          {WEEKDAYS.map((d) => <div key={d}>{d}</div>)}
        </div>
        <div className="grid grid-cols-7 gap-1">
          {weeks.flat().map((d, i) => {
            const isToday =
              d &&
              d === today.getDate() &&
              month === today.getMonth() &&
              year === today.getFullYear();
            return (
              <div
                key={`${year}-${month}-${i}`}
                className="aspect-square flex items-center justify-center text-xs rounded-md"
                style={{
                  background: isToday ? "var(--primary)" : "transparent",
                  color: isToday ? "var(--inverse)" : d ? "var(--ink)" : "transparent",
                  fontWeight: isToday ? 600 : 400,
                }}
                data-testid={isToday ? "cal-today" : undefined}
              >
                {d || ""}
              </div>
            );
          })}
        </div>

        <button
          onClick={() => setCursor(new Date())}
          className="mt-3 w-full btn-ghost text-xs"
          data-testid="cal-jump-today"
        >
          Jump to today
        </button>
      </div>
    </div>
  );
}
