import React, { createContext, useContext, useEffect, useState, useCallback } from "react";
import { api } from "./api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [session, setSession] = useState({ in_geofence: false, can_write_remote: false });
  const [delegation, setDelegation] = useState(null);

  const refresh = useCallback(async () => {
    try {
      const { data } = await api.get("/auth/me");
      setUser(data.user);
      setDelegation(data.active_delegation || null);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const login = async (payload) => {
    const { data } = await api.post("/auth/login", payload);
    setUser(data.user);
    setSession(data.session || {});
    return data;
  };

  const logout = async () => {
    try { await api.post("/auth/logout"); }
    catch (e) { console.warn("[AuthContext] logout API failed:", e?.response?.status || e?.message); }
    setUser(null);
    setSession({});
    setDelegation(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, session, delegation, login, logout, refresh, setSession }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
