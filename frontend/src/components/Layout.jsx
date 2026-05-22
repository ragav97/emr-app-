import React, { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../lib/AuthContext";
import { useConnectionStatus } from "../lib/useConnectionStatus";
import SidebarLink from "./layout/SidebarLink";
import CalendarPopover from "./layout/CalendarPopover";
import {
  House, Microphone, ClipboardText, CloudArrowUp, ChatsCircle, SignOut,
  ListBullets, Bed, FirstAidKit, Stamp, WhatsappLogo, Siren,
  Storefront,
  Stethoscope, CalendarBlank, ShieldCheck, BookOpenText, Pulse,
  WifiHigh, WifiMedium, WifiSlash,
} from "@phosphor-icons/react";

const NAV = [
  { to: "/", label: "Overview", icon: House, testid: "nav-overview" },
  { to: "/wards", label: "Ward Dashboard", icon: Bed, testid: "nav-wards" },
  { to: "/opd", label: "OPD", icon: Stethoscope, testid: "nav-opd" },
  { to: "/voice", label: "Voice Note", icon: Microphone, testid: "nav-voice" },
  { to: "/handover", label: "Handover", icon: ClipboardText, testid: "nav-handover" },
  { to: "/chat", label: "Ward Chat", icon: ChatsCircle, testid: "nav-chat" },
  { to: "/escalation", label: "Escalation", icon: Siren, testid: "nav-escalation" },
  { to: "/offline", label: "Offline Sync", icon: CloudArrowUp, testid: "nav-offline" },
];

// System Status block — sits at the bottom of the sidebar
const SYSTEM_NAV = [
  { to: "/session", label: "Session Context", icon: Pulse, testid: "nav-session" },
  { to: "/audit", label: "Audit Trail", icon: ShieldCheck, testid: "nav-audit" },
  { to: "/admin/abbreviations", label: "Abbreviation Filter", icon: BookOpenText, testid: "nav-abbr" },
];

const ADMIN_ONLY = new Set(["/admin/abbreviations", "/audit"]);

function wifiStyle(online, quality) {
  if (!online || quality === "offline") return { color: "#c0392b", Icon: WifiSlash };
  if (quality === "poor") return { color: "#d4a017", Icon: WifiMedium };
  return { color: "#0d7e7e", Icon: WifiHigh };
}

export default function Layout({ children }) {
  const { user, logout, session, delegation } = useAuth();
  const { online, connectionQuality } = useConnectionStatus();
  const [open, setOpen] = useState(false);
  const [showCalendar, setShowCalendar] = useState(false);
  const location = useLocation();

  useEffect(() => { setOpen(false); }, [location.pathname]);

  const visibleSystem = SYSTEM_NAV.filter(
    (n) => !ADMIN_ONLY.has(n.to) || user?.role === "admin",
  );

  const { color: wifiColor, Icon: WifiIcon } = wifiStyle(online, connectionQuality);
  const locationDotColor = session?.in_geofence ? "#0d7e7e" : "#d4691f";

  return (
    <div className="min-h-screen" style={{ background: "var(--bg)" }}>
      {open && (
        <div className="fixed inset-0 bg-black/40 z-40 md:hidden" onClick={() => setOpen(false)} />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed top-0 left-0 h-screen w-[260px] z-50 border-r transition-transform md:translate-x-0 flex flex-col
                    ${open ? "translate-x-0" : "-translate-x-full"}`}
        style={{ background: "var(--surface)", borderColor: "var(--border)" }}
        data-testid="app-sidebar"
      >
        {/* Brand */}
        <div className="h-16 flex items-center px-5 border-b shrink-0" style={{ borderColor: "var(--border)" }}>
          <Link to="/" className="flex items-center gap-2">
            <div className="w-9 h-9 rounded-md flex items-center justify-center" style={{ background: "var(--primary)", color: "var(--inverse)" }}>
              <FirstAidKit weight="fill" size={20} />
            </div>
            <div>
              <div style={{ fontFamily: "Instrument Serif", fontSize: "22px", lineHeight: 1 }}>NeuroAlert</div>
              <div className="label-micro" style={{ fontSize: 9 }}>NEURO DEPT.</div>
            </div>
          </Link>
        </div>

        {/* Primary navigation */}
        <nav className="p-3 space-y-1 overflow-y-auto flex-1">
          {NAV.map((n) => (
            <SidebarLink key={n.to} {...n} />
          ))}

          {/* Pharmacy link — only visible to admin or pharmacist */}
          {(["admin", "pharmacist"].includes(user?.role)) && (
            <SidebarLink to="/pharmacy" label="Central Pharmacy" icon={Storefront} testid="nav-pharmacy" />
          )}

          {/* Static Calendar button */}
          <button
            type="button"
            onClick={() => setShowCalendar(true)}
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-md text-sm transition-all hover:bg-[var(--surface-2)]"
            style={{ color: "var(--ink-2)" }}
            data-testid="nav-calendar"
          >
            <CalendarBlank size={18} weight="duotone" />
            <span>Calendar</span>
          </button>

          {/* Admin WhatsApp config (kept under primary for admins) */}
          {user?.role === "admin" && (
            <SidebarLink to="/admin/whatsapp" label="WhatsApp" icon={WhatsappLogo} testid="nav-whatsapp" />
          )}

          {/* System Status block */}
          <div className="pt-4 mt-4 border-t" style={{ borderColor: "var(--border)" }}>
            <div className="label-micro px-3 pb-2" style={{ fontSize: 9, color: "var(--ink-3)" }}>
              System Status
            </div>
            {visibleSystem.map((n) => (
              <SidebarLink key={n.to} {...n} />
            ))}
          </div>
        </nav>

        {/* User footer */}
        <div className="border-t p-3 shrink-0" style={{ borderColor: "var(--border)" }}>
          <div className="flex items-center gap-3 px-2 py-2 rounded-md" style={{ background: "var(--surface-2)" }}>
            <div className="w-9 h-9 rounded-full flex items-center justify-center text-xs font-semibold" style={{ background: "var(--primary)", color: "var(--inverse)" }}>
              {user?.name?.split(" ").map((p) => p[0]).slice(0, 2).join("")}
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-sm truncate">{user?.name}</div>
              <div className="text-[10px] uppercase tracking-wider" style={{ color: "var(--ink-3)" }}>
                {user?.role?.replace("_", " ")}
              </div>
            </div>
            <button onClick={logout} className="p-2 rounded-md hover:bg-[var(--surface)]" data-testid="logout-btn" title="Logout">
              <SignOut size={16} />
            </button>
          </div>
        </div>
      </aside>

      {/* Main */}
      <div className="md:ml-[260px] min-h-screen flex flex-col">
        <header className="sticky top-0 z-30 h-16 glass-header flex items-center justify-between px-4 md:px-8">
          <div className="flex items-center gap-3">
            <button className="md:hidden p-2 rounded-md hover:bg-[var(--surface)]" onClick={() => setOpen(true)} data-testid="menu-btn">
              <ListBullets size={20} />
            </button>
            <div className="text-sm font-mono" style={{ color: "var(--ink-2)" }}>
              {new Date().toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" })}
            </div>
          </div>

          {/* Status indicators — purely visual */}
          <div className="flex items-center gap-3">
            {delegation && (
              <span className="chip chip-primary" data-testid="delegation-chip">
                <Stamp size={12} weight="fill" /> Delegated
              </span>
            )}
            {/* Location: colored circle only */}
            <span
              className="inline-flex items-center justify-center w-7 h-7 rounded-full"
              title={session?.in_geofence ? "Inside hospital" : "Outside hospital zone"}
              data-testid="location-dot"
              data-status={session?.in_geofence ? "inside" : "outside"}
            >
              <span
                className="w-3 h-3 rounded-full"
                style={{ background: locationDotColor, boxShadow: `0 0 0 4px ${locationDotColor}22` }}
              />
            </span>
            {/* Connectivity: signal icon only */}
            <span
              className="inline-flex items-center justify-center w-7 h-7 rounded-full"
              title={
                !online ? "Disconnected" : connectionQuality === "poor" ? "Poor connection" : "Good connection"
              }
              data-testid="connectivity-icon"
              data-status={!online ? "offline" : connectionQuality}
              style={{ color: wifiColor }}
            >
              <WifiIcon size={16} weight="fill" />
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 md:p-8 max-w-[1400px] w-full">{children}</main>
      </div>

      {showCalendar && <CalendarPopover onClose={() => setShowCalendar(false)} />}
    </div>
  );
}
