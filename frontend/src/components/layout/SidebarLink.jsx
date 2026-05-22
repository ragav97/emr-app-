import React from "react";
import { NavLink } from "react-router-dom";

/**
 * Sidebar nav link — active state uses primary colour background,
 * inactive rows pick up hover surface via Tailwind.
 */
export default function SidebarLink({ to, label, icon: Icon, testid }) {
  return (
    <NavLink
      to={to}
      end={to === "/"}
      data-testid={testid}
      className={({ isActive }) =>
        `flex items-center gap-3 px-3 py-2.5 rounded-md text-sm transition-all ${
          isActive ? "font-medium" : "hover:bg-[var(--surface-2)]"
        }`
      }
      style={({ isActive }) =>
        isActive
          ? { background: "var(--primary)", color: "var(--inverse)" }
          : { color: "var(--ink-2)" }
      }
    >
      <Icon size={18} weight="duotone" />
      <span>{label}</span>
    </NavLink>
  );
}
