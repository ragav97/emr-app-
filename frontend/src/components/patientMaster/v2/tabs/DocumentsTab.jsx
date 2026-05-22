import React, { useCallback, useEffect, useRef, useState } from "react";
import { api, API } from "../../../../lib/api";
import { derivePatientLock } from "../lockState";
import { formatStamp } from "../../EntryStampFooter";
import {
  FileText, UploadSimple, Stamp, CheckCircle, Warning, Eye, Scroll,
  Shield, Folder,
} from "@phosphor-icons/react";

const CATEGORIES = [
  { id: "consent",        label: "Consent Forms",     icon: Scroll,     color: "#2563eb" },
  { id: "legal",          label: "Legal Documents",   icon: FileText,   color: "#7c3aed" },
  { id: "insurance",      label: "Insurance",         icon: Shield,     color: "#059669" },
  { id: "administrative", label: "Administrative",    icon: Folder,     color: "#D97706" },
];

/**
 * TAB 5 — Documents. Categorised uploads, signed/verified status, uploader name.
 */
export default function DocumentsTab({ patientId, patient }) {
  const lock = derivePatientLock(patient);
  const [cat, setCat] = useState("consent");
  const [docs, setDocs] = useState([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [drag, setDrag] = useState(false);
  const fileRef = useRef(null);

  const reload = useCallback(async () => {
    try {
      const r = await api.get(`/documents/patient/${patientId}`);
      setDocs(r.data || []);
    } catch (e) {
      console.warn("[DocumentsTab] /documents/patient fetch failed:", e);
    }
  }, [patientId]);
  useEffect(() => { reload(); }, [reload]);

  const upload = async (files) => {
    if (!files?.length) return;
    setBusy(true); setErr("");
    try {
      for (const f of files) {
        const fd = new FormData();
        fd.append("patient_id", patientId);
        fd.append("category", cat);
        fd.append("file", f);
        const res = await fetch(`${API}/documents/upload`, {
          method: "POST", credentials: "include", body: fd,
        });
        if (!res.ok) { const j = await res.json().catch(() => ({})); throw new Error(j.detail || `${res.status}`); }
      }
      await reload();
    } catch (e) { setErr(e.message || "Upload failed"); }
    finally { setBusy(false); }
  };

  const sign = async (id) => {
    try { await api.post(`/documents/${id}/sign`); reload(); }
    catch (e) { alert(e?.response?.data?.detail || "Sign failed"); }
  };

  const filtered = docs.filter((d) => d.category === cat);

  return (
    <div className="space-y-4" data-testid="documents-tab">
      <div className="flex flex-wrap gap-1">
        {CATEGORIES.map((c) => {
          const Icon = c.icon;
          const on = cat === c.id;
          return (
            <button key={c.id} onClick={() => setCat(c.id)}
              data-testid={`docs-cat-${c.id}`}
              className="px-3 py-1.5 rounded-md text-sm flex items-center gap-1.5 transition"
              style={{
                background: on ? c.color : "transparent",
                color: on ? "white" : "var(--ink-2)",
                border: `1px solid ${on ? c.color : "var(--border)"}`,
              }}>
              <Icon size={13} weight={on ? "fill" : "regular"} />
              {c.label}
            </button>
          );
        })}
      </div>

      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault(); setDrag(false);
          upload(Array.from(e.dataTransfer.files || []));
        }}
        onClick={() => lock.canEdit && fileRef.current?.click()}
        className="border-2 border-dashed rounded-lg p-6 text-center cursor-pointer transition"
        style={{
          borderColor: drag ? "var(--primary)" : "var(--border)",
          background: drag ? "var(--surface-2)" : "transparent",
          opacity: lock.canEdit ? 1 : 0.6, cursor: lock.canEdit ? "pointer" : "not-allowed",
        }}
        data-testid="docs-dropzone"
      >
        <input ref={fileRef} type="file" multiple hidden
          accept=".pdf,.jpg,.jpeg,.png,.webp,.doc,.docx,.txt"
          onChange={(e) => upload(Array.from(e.target.files || []))} />
        <UploadSimple size={22} weight="duotone" style={{ color: "var(--primary)" }} />
        <div className="text-sm mt-1">
          {busy ? "Uploading…" : lock.canEdit ? `Drop a file or click to upload (${cat})` : "Locked — cannot upload"}
        </div>
        <div className="text-[11px]" style={{ color: "var(--ink-3)" }}>
          PDF · JPG · PNG · DOC · DOCX · TXT (max 25 MB)
        </div>
        {err && <div className="mt-2 text-xs" style={{ color: "var(--critical)" }}>{err}</div>}
      </div>

      {filtered.length === 0 ? (
        <div className="card-flat p-8 text-center text-sm" style={{ color: "var(--ink-3)" }}>
          No documents in this category yet.
        </div>
      ) : (
        <div className="space-y-2">
          {filtered.map((d) => (
            <div key={d.id}
              className="card-flat p-3 flex items-center gap-3 flex-wrap"
              data-testid={`doc-row-${d.id}`}>
              <FileText size={18} weight="duotone" style={{ color: "var(--ink-3)" }} />
              <div className="flex-1 min-w-0">
                <div className="font-medium truncate">{d.title || d.original_name}</div>
                <div className="text-[11px]" style={{ color: "var(--ink-3)" }}>
                  Uploaded by {d.uploaded_by_name} · {formatStamp(d.uploaded_at)} ·
                  {" "}{Math.round((d.size_bytes || 0) / 1024)} KB
                </div>
              </div>
              {d.signed_at ? (
                <span className="chip chip-safe text-[11px]"
                  title={`Signed on ${formatStamp(d.signed_at)}`}>
                  <CheckCircle size={11} weight="fill" /> Verified · {d.signed_by_name}
                </span>
              ) : (
                <span className="chip text-[11px]"
                  style={{ background: "rgba(217,119,6,0.1)", color: "#a16207",
                           border: "1px solid rgba(217,119,6,0.35)" }}>
                  <Warning size={11} weight="fill" /> Unsigned
                </span>
              )}
              <a href={`${API}/documents/file/${d.id}`} target="_blank" rel="noreferrer"
                className="btn-ghost text-xs" data-testid={`doc-view-${d.id}`}>
                <Eye size={11} /> View
              </a>
              {!d.signed_at && lock.canEdit && (
                <button onClick={() => sign(d.id)} className="btn-primary text-xs"
                  data-testid={`doc-sign-${d.id}`}>
                  <Stamp size={11} weight="fill" /> Sign
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
