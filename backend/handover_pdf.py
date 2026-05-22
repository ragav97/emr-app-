"""Handover PDF generator — inspector-ready continuity-of-care document.

Embeds:
  • Hospital header + UHID format
  • Per-patient chronological timeline (notes + vitals)
  • Vitals trend PNG (HR / SpO2 / GCS) rendered via matplotlib
  • Footer with generator e-signature and SHA-256 short-hash of payload
"""
from __future__ import annotations

import hashlib
import io
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

import matplotlib
import numpy as np

matplotlib.use("Agg")  # headless
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402

from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.platypus import (  # noqa: E402
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image as RLImage, KeepTogether,
)
from reportlab.pdfgen import canvas  # noqa: E402


HOSPITAL_NAME = os.environ.get("HOSPITAL_NAME", "NeuroAlert Partner Hospital")
HOSPITAL_LINE = os.environ.get("HOSPITAL_ADDRESS", "Neuro Department · NABH-Accredited")


def _trend_png(vitals: List[Dict[str, Any]]) -> Optional[bytes]:
    """Render HR / SpO2 / GCS trend as a compact PNG. Returns raw bytes or None."""
    if not vitals:
        return None
    ts = [v.get("timestamp", "") for v in vitals]
    if not ts:
        return None

    def series(key):
        return [v.get(key) if isinstance(v.get(key), (int, float)) else None for v in vitals]

    hr = np.array(series("hr"), dtype=float)
    spo2 = np.array(series("spo2"), dtype=float)
    gcs = np.array(series("gcs"), dtype=float)
    x = list(range(len(vitals)))

    fig, ax1 = plt.subplots(figsize=(6.5, 2.2), dpi=120)
    ax1.set_facecolor("#fafaf8")
    fig.patch.set_facecolor("white")

    if np.isfinite(hr).any():
        ax1.plot(x, hr, color="#c0392b", marker="o", markersize=3, linewidth=1.5, label="HR")
    if np.isfinite(spo2).any():
        ax1.plot(x, spo2, color="#0d7e7e", marker="s", markersize=3, linewidth=1.5, label="SpO₂")
    ax1.set_ylabel("HR / SpO₂", fontsize=8)
    ax1.tick_params(axis="both", labelsize=7)
    ax1.grid(True, linestyle=":", linewidth=0.4, alpha=0.6)
    ax1.xaxis.set_major_locator(MaxNLocator(min(len(x), 6), integer=True))

    if np.isfinite(gcs).any():
        ax2 = ax1.twinx()
        ax2.plot(x, gcs, color="#2c3e50", marker="^", markersize=3, linewidth=1.3, linestyle="--", label="GCS")
        ax2.set_ylabel("GCS", fontsize=8, color="#2c3e50")
        ax2.set_ylim(3, 15)
        ax2.tick_params(axis="y", labelsize=7, colors="#2c3e50")

    ax1.set_title("Vitals trend (chronological)", fontsize=9, loc="left")
    h1, l1 = ax1.get_legend_handles_labels()
    if h1:
        ax1.legend(h1, l1, loc="upper left", fontsize=7, frameon=False)
    plt.tight_layout(pad=0.4)
    buf = io.BytesIO()
    plt.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def _fmt_ts(iso: str) -> str:
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt.strftime("%d-%b %H:%M")
    except Exception:
        return iso[:16]


def _short_hash(obj: Any) -> str:
    import json as _json
    return hashlib.sha256(_json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


class _FooterCanvas(canvas.Canvas):
    """Stamp a footer on every page with hospital + auto page numbering."""

    def __init__(self, *args, footer_left: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        self._footer_left = footer_left
        self._saved_pages: List[Dict[str, Any]] = []
        self._pageNumber: int = 1

    def showPage(self):
        self._saved_pages.append(dict(self.__dict__))
        self._startPage()  # type: ignore[attr-defined]

    def save(self):
        total = len(self._saved_pages) + 1
        for state in self._saved_pages:
            self.__dict__.update(state)
            self._draw_footer(total)
            super().showPage()
        self._draw_footer(total)
        super().save()

    def _draw_footer(self, total: int):
        self.setFont("Helvetica", 7)
        self.setFillGray(0.4)
        self.drawString(15 * mm, 10 * mm, self._footer_left)
        self.drawRightString(
            A4[0] - 15 * mm, 10 * mm,
            f"Page {self._pageNumber} of {total} · NABH continuity-of-care",
        )


def build_handover_pdf(
    *, ward_name: str, ward_id: str, window_hours: int,
    timeline: List[Dict[str, Any]], generated_by: Dict[str, Any], generated_at: str,
    e_signature_token: str,
) -> bytes:
    """Assemble the PDF and return bytes."""
    buf = io.BytesIO()
    payload_hash = _short_hash({"ward_id": ward_id, "window_hours": window_hours,
                                 "count": len(timeline), "at": generated_at})
    footer_left = (
        f"{HOSPITAL_NAME} · {HOSPITAL_LINE} · Ward {ward_name} "
        f"· Generated {_fmt_ts(generated_at)} by {generated_by.get('name','—')} "
        f"· e-sig {e_signature_token[:12]}… · SHA {payload_hash}"
    )

    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm,
        topMargin=15 * mm, bottomMargin=18 * mm,
        title=f"Handover · {ward_name} · {window_hours}h",
        author=generated_by.get("name", "NeuroAlert"),
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="HospitalTitle", parent=styles["Title"],
                               fontSize=16, leading=18, spaceAfter=2, textColor=colors.HexColor("#0d3b3b")))
    styles.add(ParagraphStyle(name="SubHead", parent=styles["Heading3"],
                               fontSize=10, leading=12, spaceBefore=10, spaceAfter=3,
                               textColor=colors.HexColor("#0d7e7e")))
    styles.add(ParagraphStyle(name="Micro", parent=styles["Normal"],
                               fontSize=7.5, leading=9, textColor=colors.HexColor("#666")))
    styles.add(ParagraphStyle(name="Body8", parent=styles["Normal"], fontSize=8.5, leading=11))
    styles.add(ParagraphStyle(name="PatientHeader", parent=styles["Heading2"],
                               fontSize=11.5, leading=13, spaceBefore=8, spaceAfter=2,
                               textColor=colors.HexColor("#0d3b3b")))

    story: List[Any] = []
    story.append(Paragraph(HOSPITAL_NAME, styles["HospitalTitle"]))
    story.append(Paragraph(HOSPITAL_LINE, styles["Micro"]))
    story.append(Spacer(1, 6))

    header_tbl = Table(
        [[
            Paragraph(f"<b>Handover Board</b> — Ward: <b>{ward_name}</b>", styles["Body8"]),
            Paragraph(f"Window: last <b>{window_hours}h</b> · Patients: <b>{len(timeline)}</b>", styles["Body8"]),
            Paragraph(f"Generated: <b>{_fmt_ts(generated_at)}</b><br/>By: <b>{generated_by.get('name','—')}</b> ({generated_by.get('role','—')})", styles["Body8"]),
        ]],
        colWidths=[70 * mm, 45 * mm, 65 * mm],
    )
    header_tbl.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cfcfcf")),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e6e6e6")),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f6f6f2")),
    ]))
    story.append(header_tbl)
    story.append(Spacer(1, 8))

    if not timeline:
        story.append(Paragraph("<i>No patients in this ward.</i>", styles["Body8"]))
    else:
        for idx, row in enumerate(timeline):
            p = row["patient"]
            events = row.get("events", [])
            patient_block: List[Any] = []
            patient_block.append(Paragraph(
                f"{p.get('name','—')} &nbsp; · &nbsp; Bed <b>{p.get('bed','—')}</b> "
                f"&nbsp; · &nbsp; UHID <font face='Courier'>{p.get('uhid','')}</font>",
                styles["PatientHeader"],
            ))
            meta = (
                f"{p.get('age','—')}{p.get('gender','')} · "
                f"Admitted {(p.get('admission_date') or '')[:10]} · "
                f"Dx: {p.get('diagnosis_summary','—')}"
            )
            patient_block.append(Paragraph(meta, styles["Micro"]))

            # Vitals chart
            vitals_events = [e["data"] for e in events if e.get("type") == "vitals"]
            png = _trend_png(vitals_events)
            if png:
                img = RLImage(io.BytesIO(png), width=165 * mm, height=48 * mm)
                patient_block.append(Spacer(1, 4))
                patient_block.append(img)

            if events:
                rows: List[List[Any]] = [[
                    Paragraph("<b>Time</b>", styles["Body8"]),
                    Paragraph("<b>Type</b>", styles["Body8"]),
                    Paragraph("<b>Author</b>", styles["Body8"]),
                    Paragraph("<b>Entry</b>", styles["Body8"]),
                ]]
                for ev in events:
                    data = ev.get("data", {})
                    if ev["type"] == "note":
                        sd = data.get("structured_data") or {}
                        bits = []
                        for key, label in (("diagnosis", "Dx"), ("care_plan", "Plan"),
                                           ("assessments", "Assess"), ("consultations", "Consult"),
                                           ("reason_for_admission", "Reason")):
                            if sd.get(key):
                                bits.append(f"<b>{label}:</b> {sd[key]}")
                        raw = data.get("raw_text") or ""
                        if not bits and raw:
                            bits.append(raw[:260])
                        body = "<br/>".join(bits) or "—"
                        rows.append([
                            Paragraph(_fmt_ts(ev["at"]), styles["Body8"]),
                            Paragraph(f"Note<br/><font size=6 color='#888'>{data.get('source','')}</font>", styles["Body8"]),
                            Paragraph(f"{data.get('author_name','—')}<br/><font size=6 color='#888'>{data.get('author_role','')}</font>", styles["Body8"]),
                            Paragraph(body, styles["Body8"]),
                        ])
                    else:  # vitals
                        body = (
                            f"HR <b>{data.get('hr','—')}</b> · "
                            f"BP <b>{data.get('bp_sys','—')}/{data.get('bp_dia','—')}</b> · "
                            f"SpO₂ <b>{data.get('spo2','—')}%</b> · "
                            f"Temp <b>{data.get('temp','—')}°C</b> · "
                            f"RR <b>{data.get('rr','—')}</b> · "
                            f"GCS <b>{data.get('gcs','—')}</b>"
                        )
                        rows.append([
                            Paragraph(_fmt_ts(ev["at"]), styles["Body8"]),
                            Paragraph("Vitals", styles["Body8"]),
                            Paragraph("—", styles["Body8"]),
                            Paragraph(body, styles["Body8"]),
                        ])
                tbl = Table(rows, colWidths=[22 * mm, 22 * mm, 30 * mm, 106 * mm], repeatRows=1)
                tbl.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef5f4")),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d0d0d0")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]))
                patient_block.append(Spacer(1, 3))
                patient_block.append(tbl)
            else:
                patient_block.append(Paragraph("<i>No events in this window.</i>", styles["Micro"]))

            story.append(KeepTogether(patient_block))
            story.append(Spacer(1, 10))
            if idx < len(timeline) - 1 and (idx + 1) % 2 == 0:
                story.append(PageBreak())

    def _canvas_maker(*args, **kwargs):
        return _FooterCanvas(*args, footer_left=footer_left, **kwargs)

    doc.build(story, canvasmaker=_canvas_maker)
    return buf.getvalue()
