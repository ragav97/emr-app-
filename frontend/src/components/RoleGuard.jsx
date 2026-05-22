import React from "react";
import { useAuth } from "../lib/AuthContext";
import { Lock } from "@phosphor-icons/react";

/** Role-Based Access Control wrapper. Only renders children if user has allowed role. */
export default function RoleGuard({ allowedRoles = [], children, fallbackMessage }) {
  const { user } = useAuth();
  if (!user) return null;
  if (!allowedRoles.includes(user.role)) {
    return (
      <div className="card-flat p-10 text-center" data-testid="rbac-block">
        <Lock size={28} weight="duotone" color="var(--ink-3)" />
        <div className="text-sm mt-3" style={{ color: "var(--ink-2)" }}>
          {fallbackMessage || (
            <>
              This section is restricted.<br />
              <span style={{ color: "var(--ink-3)" }}>
                Visible to: <strong>{allowedRoles.join(", ")}</strong>.
                Your role: <strong>{user.role}</strong>.
              </span>
            </>
          )}
        </div>
      </div>
    );
  }
  return children;
}
