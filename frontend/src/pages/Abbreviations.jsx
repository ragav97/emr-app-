import React, { useEffect, useState } from "react";
import { api } from "../lib/api";
import { Plus, Warning, CheckCircle } from "@phosphor-icons/react";

export default function Abbreviations() {
  const [rows, setRows] = useState([]);
  const [form, setForm] = useState({ abbr: "", full_form: "", approved: true, dangerous: false });
  const load = () => api.get("/abbreviations").then((r) => setRows(r.data));
  useEffect(() => { load(); }, []);

  const add = async () => {
    if (!form.abbr || !form.full_form) return;
    await api.post("/abbreviations", form);
    setForm({ abbr: "", full_form: "", approved: true, dangerous: false });
    load();
  };

  return (
    <div className="space-y-6">
      <div>
        <div className="label-micro mb-1">Clinical Dictionary</div>
        <h1 className="text-4xl" style={{ fontFamily: "Instrument Serif" }}>Abbreviations</h1>
        <p className="text-sm mt-1" style={{ color: "var(--ink-2)" }}>
          The approved list used by the voice-note parser. Add your hospital's terms.
        </p>
      </div>

      <div className="card-flat p-4 grid grid-cols-1 md:grid-cols-[120px,1fr,140px,auto] gap-3 items-end">
        <div>
          <label className="label-micro">Abbr.</label>
          <input className="input-field font-mono" value={form.abbr} onChange={(e) => setForm({ ...form, abbr: e.target.value.toUpperCase() })} data-testid="abbr-input" />
        </div>
        <div>
          <label className="label-micro">Full form / reason</label>
          <input className="input-field" value={form.full_form} onChange={(e) => setForm({ ...form, full_form: e.target.value })} data-testid="abbr-full" />
        </div>
        <div>
          <label className="label-micro">Status</label>
          <select className="input-field" value={form.approved ? "1" : "0"} onChange={(e) => {
              const approved = e.target.value === "1";
              setForm({ ...form, approved, dangerous: !approved });
            }} data-testid="abbr-approved">
            <option value="1">Approved</option>
            <option value="0">Dangerous/Disallowed</option>
          </select>
        </div>
        <button onClick={add} className="btn-primary" data-testid="abbr-add"><Plus size={14} weight="bold" /> Add</button>
      </div>

      <div className="card-flat overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr style={{ borderBottom: "1px solid var(--border)" }}>
                <th className="text-left px-4 py-3 label-micro w-[120px]">Abbr</th>
                <th className="text-left px-4 py-3 label-micro">Full form</th>
                <th className="text-left px-4 py-3 label-micro w-[160px]">Status</th>
              </tr>
            </thead>
            <tbody className="zebra">
              {rows.map((r) => (
                <tr key={r.abbr} className="table-row">
                  <td className="px-4 py-3 font-mono font-semibold">{r.abbr}</td>
                  <td className="px-4 py-3" style={{ color: "var(--ink-2)" }}>{r.full_form}</td>
                  <td className="px-4 py-3">
                    {r.dangerous ? (
                      <span className="chip chip-critical"><Warning size={10} weight="fill" /> Dangerous</span>
                    ) : r.approved ? (
                      <span className="chip chip-safe"><CheckCircle size={10} weight="fill" /> Approved</span>
                    ) : (
                      <span className="chip">Pending</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
