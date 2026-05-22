import React, { useCallback, useEffect, useRef, useState } from "react";
import { api, API } from "../lib/api";
import {
  UploadSimple, ImageSquare, FilePdf, Brain, Spinner, Warning,
  FileVideo, Eye,
} from "@phosphor-icons/react";

/**
 * ImagingViewer — drag/drop upload + horizontal thumbnail gallery + per-item
 * Vision-AI analysis with mandatory disclaimer.
 */
export default function ImagingViewer({ patientId, onChange, selectedIds = [], onSelectedChange }) {
  const [items, setItems] = useState([]);
  const [busy, setBusy] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [preview, setPreview] = useState(null);
  const [analyzingId, setAnalyzingId] = useState(null);
  const fileRef = useRef(null);

  const refresh = useCallback(async () => {
    if (!patientId) return;
    const r = await api.get(`/opd/imaging/${patientId}`);
    setItems(r.data || []);
  }, [patientId]);

  useEffect(() => { refresh(); }, [refresh]);

  const upload = async (files) => {
    if (!patientId) return;
    setBusy(true);
    try {
      for (const f of files) {
        const fd = new FormData();
        fd.append("patient_id", patientId);
        fd.append("file", f);
        await fetch(`${API}/opd/imaging/upload`, {
          method: "POST", credentials: "include", body: fd,
        });
      }
      await refresh();
      onChange && onChange();
    } finally { setBusy(false); }
  };

  const onDrop = async (e) => {
    e.preventDefault();
    setDragOver(false);
    const files = Array.from(e.dataTransfer?.files || []);
    if (files.length) await upload(files);
  };

  const analyze = async (id) => {
    setAnalyzingId(id);
    try {
      await api.post(`/opd/imaging/${id}/analyze`, { question: "Structured radiological impression." });
      await refresh();
    } finally { setAnalyzingId(null); }
  };

  const toggleSelected = (id) => {
    if (!onSelectedChange) return;
    onSelectedChange(
      selectedIds.includes(id) ? selectedIds.filter((x) => x !== id) : [...selectedIds, id]
    );
  };

  return (
    <div className="space-y-3" data-testid="imaging-viewer">
      {/* Dropzone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={onDrop}
        onClick={() => fileRef.current?.click()}
        className="border-2 border-dashed rounded-lg p-5 text-center cursor-pointer transition-all"
        style={{
          borderColor: dragOver ? "var(--primary)" : "var(--border)",
          background: dragOver ? "var(--surface-2)" : "transparent",
        }}
        data-testid="imaging-dropzone"
      >
        <input
          ref={fileRef} type="file" multiple hidden
          accept=".jpg,.jpeg,.png,.webp,.mp4,.mov,.webm,.dcm,.dicom,.pdf"
          onChange={(e) => upload(Array.from(e.target.files || []))}
          data-testid="imaging-input"
        />
        <UploadSimple size={22} weight="duotone" style={{ color: "var(--primary)" }} />
        <div className="text-sm mt-1">
          {busy ? "Uploading…" : "Drop files or click to upload"}
        </div>
        <div className="text-[10px]" style={{ color: "var(--ink-3)" }}>
          .jpg · .png · .webp · .mp4 · .dcm (max 50 MB each)
        </div>
      </div>

      {/* Gallery */}
      {items.length === 0 ? (
        <div className="text-xs text-center py-4" style={{ color: "var(--ink-3)" }}>
          No imaging uploaded yet.
        </div>
      ) : (
        <div className="flex gap-3 overflow-x-auto pb-3" data-testid="imaging-gallery">
          {items.map((it) => (
            <ImagingThumbnail
              key={it.id}
              item={it}
              isSelected={selectedIds.includes(it.id)}
              onToggleSelect={() => toggleSelected(it.id)}
              onPreview={() => setPreview(it)}
              onAnalyze={() => analyze(it.id)}
              analyzing={analyzingId === it.id}
            />
          ))}
        </div>
      )}

      {preview && <PreviewModal item={preview} onClose={() => setPreview(null)} />}
    </div>
  );
}

function ImagingThumbnail({ item, isSelected, onToggleSelect, onPreview, onAnalyze, analyzing }) {
  const isImage = (item.mime || "").startsWith("image/");
  const isVideo = (item.mime || "").startsWith("video/");
  const isPdf = item.mime === "application/pdf";
  const isDicom = /dicom|\.dcm/i.test(item.mime + item.original_name);
  const src = `${API}/opd/imaging/file/${item.id}`;
  const vision = item.vision_ai?.result;

  return (
    <div
      className="shrink-0 card-flat p-2 w-[220px] flex flex-col gap-2"
      style={{ borderColor: isSelected ? "var(--primary)" : undefined,
               boxShadow: isSelected ? "0 0 0 2px var(--primary)" : undefined }}
      data-testid={`imaging-thumb-${item.id}`}
    >
      <div
        className="aspect-video rounded-md overflow-hidden cursor-pointer flex items-center justify-center"
        style={{ background: "var(--surface-2)" }}
        onClick={onPreview}
      >
        {isImage ? (
          <img src={src} alt="" className="w-full h-full object-cover" />
        ) : isVideo ? (
          <FileVideo size={28} weight="duotone" style={{ color: "var(--ink-3)" }} />
        ) : isPdf ? (
          <FilePdf size={28} weight="duotone" style={{ color: "var(--ink-3)" }} />
        ) : isDicom ? (
          <div className="text-center">
            <ImageSquare size={28} weight="duotone" style={{ color: "var(--ink-3)" }} />
            <div className="text-[9px] mt-1">DICOM</div>
          </div>
        ) : (
          <ImageSquare size={28} weight="duotone" style={{ color: "var(--ink-3)" }} />
        )}
      </div>
      <div className="text-[11px] truncate" title={item.original_name}>{item.original_name}</div>
      <div className="text-[9px]" style={{ color: "var(--ink-3)" }}>
        {Math.round((item.size_bytes || 0) / 1024)} KB · {new Date(item.uploaded_at).toLocaleString()}
      </div>

      <div className="flex items-center gap-1">
        <button onClick={onPreview} className="btn-ghost text-[10px] flex-1" title="Preview">
          <Eye size={11} /> View
        </button>
        {onToggleSelect && (
          <label className="flex items-center gap-1 text-[10px] cursor-pointer">
            <input type="checkbox" checked={isSelected} onChange={onToggleSelect} data-testid={`imaging-select-${item.id}`} />
            Attach
          </label>
        )}
      </div>

      {/* Vision AI */}
      {vision ? (
        <div className="text-[11px] p-2 rounded-md" style={{ background: "var(--surface-2)" }} data-testid={`vision-result-${item.id}`}>
          <div className="flex items-center gap-1 mb-1 font-semibold">
            <Brain size={11} weight="fill" style={{ color: "var(--primary)" }} /> AI Interpretation
          </div>
          <div className="mb-1">{vision.summary}</div>
          {vision.findings?.length > 0 && (
            <ul className="list-disc ml-4 space-y-0.5 mb-1">
              {vision.findings.slice(0, 4).map((f, i) => <li key={i}>{f}</li>)}
            </ul>
          )}
          <div className="flex items-center gap-1 p-1.5 rounded text-[9px] mt-1" style={{ background: "rgba(220,53,69,0.12)", color: "#c0392b" }}>
            <Warning size={10} weight="fill" /> {vision.disclaimer}
          </div>
        </div>
      ) : (
        <button
          onClick={onAnalyze}
          disabled={analyzing}
          className="w-full px-2 py-1.5 rounded-md text-[11px] font-medium flex items-center justify-center gap-1"
          style={{ background: "var(--primary)", color: "var(--inverse)" }}
          data-testid={`vision-analyze-${item.id}`}
        >
          {analyzing ? <><Spinner size={12} className="animate-spin" /> Analyzing…</> : <><Brain size={12} weight="fill" /> Analyze with Vision AI</>}
        </button>
      )}
    </div>
  );
}

function PreviewModal({ item, onClose }) {
  const isImage = (item.mime || "").startsWith("image/");
  const isVideo = (item.mime || "").startsWith("video/");
  const src = `${API}/opd/imaging/file/${item.id}`;
  return (
    <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-6" onClick={onClose}>
      <div className="bg-white rounded-lg p-4 max-w-[90vw] max-h-[90vh] overflow-auto" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-3">
          <div>
            <div className="font-semibold">{item.original_name}</div>
            <div className="text-xs" style={{ color: "var(--ink-3)" }}>{item.mime} · {Math.round(item.size_bytes / 1024)} KB</div>
          </div>
          <button onClick={onClose} className="btn-ghost text-xs">Close</button>
        </div>
        {isImage ? <img src={src} alt="" className="max-h-[75vh] max-w-full" /> :
         isVideo ? <video controls src={src} className="max-h-[75vh] max-w-full" /> :
         <a href={src} target="_blank" rel="noreferrer" className="btn-primary">Open file</a>}
      </div>
    </div>
  );
}
