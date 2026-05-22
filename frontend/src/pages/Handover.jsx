import React, { useEffect, useState } from "react";
import { api, API } from "../lib/api";
import { ClipboardText, Heartbeat, NoteBlank, User, Clock, DownloadSimple } from "@phosphor-icons/react";

export default function HandoverBoard() {
  const [wardId, setWardId] = useState("icu");
  const [hours, setHours] = useState(12);
  const [wards, setWards] = useState([]);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [pdfBusy, setPdfBusy] = useState(false);

  useEffect(() => { api.get("/wards").then((r) => setWards(r.data)); }, []);

  const load = async () => {
    setLoading(true);
    try { const { data } = await api.get(`/handover/generate/${wardId}?hours=${hours}`); setData(data); }
    finally { setLoading(false); }
  };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [wardId, hours]);

  const downloadPdf = async () => {
    setPdfBusy(true);
    try {
      const res = await fetch(`${API}/handover/generate/${wardId}/pdf?hours=${hours}`, {
        credentials: "include",
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const stamp = new Date().toISOString().slice(0, 10);
      a.download = `handover_${wardId}_${hours}h_${stamp}.pdf`;
      document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      alert(`PDF export failed: ${e.message}`);
    } finally { setPdfBusy(false); }
  };

  return (
    <div className="space-y-6">
      <div>
        <div className="label-micro mb-1">Module 2 — Continuity of Care</div>
        <h1 className="text-4xl" style={{ fontFamily: "Instrument Serif" }}>Handover board</h1>
        <p className="text-sm mt-1" style={{ color: "var(--ink-2)" }}>Chronological timeline. Shift-change ready.</p>
      </div>

      <div className="flex flex-wrap gap-3 items-end">
        <div>
          <label className="label-micro block mb-1">Ward</label>
          <select className="input-field" value={wardId} onChange={(e) => setWardId(e.target.value)} data-testid="handover-ward">
            {wards.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
          </select>
        </div>
        <div>
          <label className="label-micro block mb-1">Window</label>
          <select className="input-field" value={hours} onChange={(e) => setHours(+e.target.value)} data-testid="handover-hours">
            <option value={12}>Last 12h</option>
            <option value={24}>Last 24h</option>
            <option value={48}>Last 48h</option>
          </select>
        </div>
        <div className="ml-auto">
          <button onClick={downloadPdf} disabled={pdfBusy || loading} className="btn-primary" data-testid="handover-pdf-btn">
            <DownloadSimple size={14} weight="fill" />
            {pdfBusy ? "Preparing…" : "Download PDF"}
          </button>
        </div>
      </div>

      {loading && <div style={{ color: "var(--ink-3)" }}>Compiling timeline...</div>}
      {data && (
        <div className="space-y-6">
          <div className="card-flat p-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="label-micro mb-1">Ward</div>
              <div className="text-lg">{wards.find((w) => w.id === data.ward_id)?.name || data.ward_id}</div>
            </div>
            <div className="text-xs text-right" style={{ color: "var(--ink-3)" }}>
              Generated <span className="font-mono">{new Date(data.generated_at).toLocaleString()}</span><br />
              by {data.generated_by?.name} — {data.timeline.length} patients · last {data.window_hours}h
            </div>
          </div>

          {data.timeline.length === 0 && (
            <div className="card-flat p-10 text-center" style={{ color: "var(--ink-3)" }}>No patients in this ward.</div>
          )}

          {data.timeline.map(({ patient, events }) => (
            <div key={patient.id} className="card-flat p-5" data-testid={`handover-patient-${patient.id}`}>
              <div className="flex items-center justify-between mb-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-lg">{patient.name}</span>
                    <span className="chip chip-primary uppercase text-[10px]">bed {patient.bed}</span>
                  </div>
                  <div className="text-xs font-mono mt-0.5" style={{ color: "var(--ink-3)" }}>{patient.uhid}</div>
                </div>
                <div className="text-xs max-w-sm text-right" style={{ color: "var(--ink-2)" }}>{patient.diagnosis_summary}</div>
              </div>

              {events.length === 0 ? (
                <div className="text-xs italic px-2 py-3" style={{ color: "var(--ink-3)" }}>No events in window.</div>
              ) : (
                <ol className="relative space-y-3 pl-6">
                  <div className="absolute left-[9px] top-1 bottom-1 w-[1px]" style={{ background: "var(--border)" }} />
                  {events.map((ev, idx) => (
                    <li key={`${ev.type}-${ev.at}-${ev.data?.id || idx}`} className="relative">
                      <div className="absolute -left-[22px] top-1 w-4 h-4 rounded-full flex items-center justify-center"
                        style={{ background: ev.type === "note" ? "var(--primary)" : "var(--alert)", color: "white" }}>
                        {ev.type === "note" ? <NoteBlank size={10} weight="bold" /> : <Heartbeat size={10} weight="bold" />}
                      </div>
                      <div className="flex items-baseline gap-2 text-xs mb-1" style={{ color: "var(--ink-3)" }}>
                        <Clock size={11} />
                        <span className="font-mono">{new Date(ev.at).toLocaleString()}</span>
                        {ev.type === "note" && <>
                          <span>·</span>
                          <User size={11} />
                          <span>{ev.data.author_name}</span>
                          <span className="chip" style={{ fontSize: 9 }}>{ev.data.source}</span>
                        </>}
                      </div>
                      {ev.type === "note" && (
                        <div className="text-sm">
                          {ev.data.structured_data?.diagnosis && <div><strong>Dx:</strong> <span style={{ color: "var(--ink-2)" }}>{ev.data.structured_data.diagnosis}</span></div>}
                          {ev.data.structured_data?.care_plan && <div><strong>Plan:</strong> <span style={{ color: "var(--ink-2)" }}>{ev.data.structured_data.care_plan}</span></div>}
                          {ev.data.structured_data?.assessments && <div><strong>Assess:</strong> <span style={{ color: "var(--ink-2)" }}>{ev.data.structured_data.assessments}</span></div>}
                        </div>
                      )}
                      {ev.type === "vitals" && (
                        <div className="text-sm font-mono" style={{ color: "var(--ink-2)" }}>
                          HR {ev.data.hr} · BP {ev.data.bp_sys}/{ev.data.bp_dia} · SpO2 {ev.data.spo2}% · Temp {ev.data.temp}°C · GCS {ev.data.gcs}
                        </div>
                      )}
                    </li>
                  ))}
                </ol>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
