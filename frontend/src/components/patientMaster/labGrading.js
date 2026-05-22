/**
 * Clinical grade thresholds → badge hints.
 * Used by <InvestigationsTab /> to grade vital/lab-like values.
 */
export const LAB_METRICS = {
  hr:     { label: "Heart Rate",       unit: "bpm",   low: 60,  high: 100 },
  bp_sys: { label: "BP Systolic",      unit: "mmHg",  low: 90,  high: 140 },
  bp_dia: { label: "BP Diastolic",     unit: "mmHg",  low: 60,  high: 90 },
  spo2:   { label: "SpO₂",             unit: "%",     low: 95,  high: 100, critLow: 90 },
  temp:   { label: "Temperature",      unit: "°C",    low: 36,  high: 37.5 },
  rr:     { label: "Respiratory Rate", unit: "/min",  low: 12,  high: 20 },
  gcs:    { label: "GCS",              unit: "/15",   low: 13,  high: 15, critLow: 9 },
};

export function gradeMetric(metric, value) {
  const def = LAB_METRICS[metric];
  if (!def || value == null || isNaN(value)) {
    return { label: "—", tone: "muted", color: "#6b7280" };
  }
  if (def.critLow != null && value < def.critLow) {
    return { label: "Critical", tone: "critical", color: "#dc2626" };
  }
  if (value < def.low) return { label: "Low", tone: "low", color: "#dc2626" };
  if (value > def.high) return { label: "High", tone: "high", color: "#D97706" };
  return { label: "Normal", tone: "normal", color: "#059669" };
}

export function gradeBg(tone) {
  switch (tone) {
    case "critical": return "rgba(220,38,38,0.12)";
    case "low":      return "rgba(220,38,38,0.10)";
    case "high":     return "rgba(217,119,6,0.12)";
    case "normal":   return "rgba(5,150,105,0.10)";
    default:         return "rgba(107,114,128,0.10)";
  }
}
