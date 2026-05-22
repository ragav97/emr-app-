import { createContext, useContext, useState, useCallback } from "react";

/**
 * PatientContext — shares a single `aiPrefill` signal between AiChatbox,
 * the active tab, and its sub-modals so an AI intent like "add_drug_order"
 * can open the correct modal pre-filled.
 *
 * Consumers call `consumePrefill(intentName)` to claim the signal — once
 * consumed, it's cleared so the modal doesn't re-open on re-render.
 */
import React from "react";

const Ctx = createContext(null);

export function PatientContextProvider({ children }) {
  const [aiPrefill, setAiPrefill] = useState(null);

  const emitPrefill = useCallback((intent, prefill) => {
    if (!intent) return;
    setAiPrefill({ intent, prefill: prefill || {}, ts: Date.now() });
  }, []);

  const consumePrefill = useCallback((intentName) => {
    if (!aiPrefill || aiPrefill.intent !== intentName) return null;
    const out = aiPrefill.prefill;
    setAiPrefill(null);
    return out;
  }, [aiPrefill]);

  const clear = useCallback(() => setAiPrefill(null), []);

  const value = { aiPrefill, emitPrefill, consumePrefill, clear };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function usePatientContext() {
  const v = useContext(Ctx);
  if (!v) throw new Error("usePatientContext must be used inside PatientContextProvider");
  return v;
}
