"""Generazione anteprima HTML leggibile e stampabile per FatturaPA XML/P7M (MIG-21)."""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List

from backend.ingestion.fatturapa_parser import (
    FatturaPAError,
    extract_xml_from_p7m,
    parse_fatturapa_bytes,
)

VALID_PREVIEW_MODES = ("STANDARD", "MINISTERIALE", "XSL_CUSTOM")
MAX_CUSTOM_XSL_BYTES = 512 * 1024
_FORBIDDEN_XML_RE = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)\b", flags=re.IGNORECASE)


def validate_custom_xsl(xsl_text: str) -> str:
    """Valida un foglio di stile XSL personalizzato contro XXE e XML malformato."""
    raw = (xsl_text or "").strip()
    if not raw:
        raise ValueError("Il file XSL personalizzato è vuoto.")
    raw_bytes = raw.encode("utf-8", errors="replace")
    if len(raw_bytes) > MAX_CUSTOM_XSL_BYTES:
        raise ValueError("Il file XSL supera il limite massimo di 512 KB.")
    if _FORBIDDEN_XML_RE.search(raw_bytes):
        raise ValueError("XSL rifiutato per sicurezza (dichiarazioni DOCTYPE/ENTITY non consentite).")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError(f"XSL non valido: {exc}") from exc
    tag_local = root.tag.split("}", 1)[-1] if "}" in root.tag else root.tag
    if tag_local not in ("stylesheet", "transform"):
        raise ValueError("Il file caricato non sembra un foglio di stile XSLT valido (stylesheet/transform).")
    return raw


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _fmt_eur(val: Any) -> str:
    try:
        num = float(val or 0.0)
    except (TypeError, ValueError):
        return _esc(val)
    return f"{num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_qty(val: Any) -> str:
    try:
        num = float(val or 0.0)
    except (TypeError, ValueError):
        return _esc(val)
    if abs(num - round(num)) < 1e-6:
        return str(int(round(num)))
    return f"{num:.4f}".rstrip("0").rstrip(".").replace(".", ",")


def _extract_ddt_and_summary(xml_bytes: bytes) -> Dict[str, Any]:
    """Estrae riferimenti DDT, riepiloghi IVA e scadenze pagamento per l'anteprima."""
    try:
        root = ET.fromstring(xml_bytes.decode("utf-8-sig", errors="replace"))
    except ET.ParseError:
        return {"ddt_refs": [], "iva_summary": [], "payments": []}

    def _ltag(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    def _txt(el: ET.Element | None, name: str) -> str:
        if el is None:
            return ""
        for ch in el:
            if _ltag(ch.tag) == name and ch.text:
                return ch.text.strip()
        return ""

    ddt_refs: List[str] = []
    iva_summary: List[Dict[str, str]] = []
    payments: List[Dict[str, str]] = []
    for el in root.iter():
        lt = _ltag(el.tag)
        if lt == "DatiDDT":
            num = _txt(el, "NumeroDDT")
            dt = _txt(el, "DataDDT")
            if num:
                ddt_refs.append(f"DDT {num}" + (f" del {dt}" if dt else ""))
        elif lt == "DatiRiepilogo":
            iva_summary.append(
                {
                    "aliquota": _txt(el, "AliquotaIVA") or "0",
                    "natura": _txt(el, "Natura"),
                    "imponibile": _txt(el, "ImponibileImporto") or "0",
                    "imposta": _txt(el, "Imposta") or "0",
                }
            )
        elif lt == "DettaglioPagamento":
            payments.append(
                {
                    "modalita": _txt(el, "ModalitaPagamento"),
                    "scadenza": _txt(el, "DataScadenzaPagamento"),
                    "importo": _txt(el, "ImportoPagamento"),
                }
            )
    return {"ddt_refs": ddt_refs, "iva_summary": iva_summary, "payments": payments}


def render_fatturapa_preview_html(
    file_bytes: bytes,
    *,
    filename: str = "fattura.xml",
    mode: str = "STANDARD",
    theme: str = "light",
) -> str:
    """Genera una pagina HTML autonoma (schermo + stampa sempre su sfondo bianco) per FatturaPA."""
    mode_norm = (mode or "STANDARD").strip().upper()
    if mode_norm not in ("STANDARD", "MINISTERIALE"):
        mode_norm = "STANDARD"

    parsed = parse_fatturapa_bytes(file_bytes, filename=filename)
    xml_bytes = parsed.get("xml_bytes") or (
        extract_xml_from_p7m(file_bytes, filename=filename) if filename.lower().endswith(".p7m") else file_bytes
    )
    extra = _extract_ddt_and_summary(xml_bytes)

    is_ministeriale = mode_norm == "MINISTERIALE"
    is_dark_screen = (not is_ministeriale) and (theme or "").strip().lower() == "dark"

    bg = "#0f172a" if is_dark_screen else ("#ffffff" if is_ministeriale else "#f8fafc")
    card_bg = "#1e293b" if is_dark_screen else "#ffffff"
    fg = "#e2e8f0" if is_dark_screen else "#0f172a"
    muted = "#94a3b8" if is_dark_screen else "#475569"
    border = "#334155" if is_dark_screen else ("#333333" if is_ministeriale else "#cbd5e1")
    th_bg = "#0b1220" if is_dark_screen else ("#e2e8f0" if is_ministeriale else "#f1f5f9")
    accent = "#38bdf8" if is_dark_screen else "#1d4ed8"

    rows_html = "\n".join(
        f"""
        <tr>
          <td class="num">{idx}</td>
          <td>{_esc(r.get("codice_articolo") or "")}</td>
          <td>{_esc(r.get("descrizione") or "")}</td>
          <td class="num">{_fmt_qty(r.get("quantita"))}</td>
          <td>{_esc(r.get("unita_misura") or "")}</td>
          <td class="num">{_fmt_eur(r.get("prezzo_unitario"))} €</td>
          <td class="num">{_esc(r.get("sconti") or "0")}</td>
          <td class="num"><strong>{_fmt_eur(r.get("prezzo_totale"))} €</strong></td>
          <td class="num">{_esc(r.get("aliquota_iva") or "")}%</td>
        </tr>
        """
        for idx, r in enumerate(parsed.get("righe") or [], start=1)
    )

    iva_html = "\n".join(
        f"""
        <tr>
          <td class="num">{_esc(iv["aliquota"])}%</td>
          <td>{_esc(iv["natura"] or "—")}</td>
          <td class="num">{_fmt_eur(iv["imponibile"])} €</td>
          <td class="num">{_fmt_eur(iv["imposta"])} €</td>
        </tr>
        """
        for iv in extra["iva_summary"]
    )

    ddt_block = (
        f'<div class="meta-line"><strong>Riferimenti DDT:</strong> {_esc(" · ".join(extra["ddt_refs"]))}</div>'
        if extra["ddt_refs"]
        else ""
    )
    pay_block = (
        "<div class=\"meta-line\"><strong>Pagamenti:</strong> "
        + _esc(
            " · ".join(
                f"{p['modalita'] or 'Pag.'} {(_fmt_eur(p['importo']) + ' €') if p['importo'] else ''}"
                + (f" (scad. {p['scadenza']})" if p["scadenza"] else "")
                for p in extra["payments"]
            )
        )
        + "</div>"
        if extra["payments"]
        else ""
    )

    title_label = "FATTURA ELETTRONICA (Modello Ministeriale)" if is_ministeriale else "Anteprima FatturaPA"
    return f"""<!DOCTYPE html>
<html lang="it">
<head>
  <meta charset="utf-8" />
  <title>{_esc(title_label)} — {_esc(parsed.get("numero_ddt") or filename)}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; padding: 14px; font-family: "Segoe UI", Arial, sans-serif;
      font-size: 12px; line-height: 1.45; background: {bg}; color: {fg};
    }}
    .sheet {{
      background: {card_bg}; border: 1px solid {border}; border-radius: {"0" if is_ministeriale else "8px"};
      padding: 16px; max-width: 980px; margin: 0 auto;
    }}
    .hdr {{
      display: flex; justify-content: space-between; align-items: flex-start; gap: 12px;
      border-bottom: 2px solid {border}; padding-bottom: 10px; margin-bottom: 12px; flex-wrap: wrap;
    }}
    .hdr h1 {{ margin: 0 0 4px 0; font-size: 16px; color: {accent}; }}
    .muted {{ color: {muted}; font-size: 11px; }}
    .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px; margin-bottom: 12px; }}
    .box {{ border: 1px solid {border}; border-radius: {"0" if is_ministeriale else "6px"}; padding: 8px 10px; }}
    .box-title {{ font-weight: 700; font-size: 11px; text-transform: uppercase; color: {muted}; margin-bottom: 4px; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 11.5px; }}
    th, td {{ border: 1px solid {border}; padding: 5px 6px; text-align: left; vertical-align: top; }}
    th {{ background: {th_bg}; font-weight: 700; }}
    td.num, th.num {{ text-align: right; white-space: nowrap; }}
    .totals {{ display: flex; justify-content: flex-end; gap: 18px; margin-top: 12px; flex-wrap: wrap; }}
    .tot-card {{ border: 1px solid {border}; padding: 8px 12px; border-radius: {"0" if is_ministeriale else "6px"}; min-width: 140px; text-align: right; }}
    .meta-line {{ margin-top: 8px; font-size: 11.5px; }}
    @media print {{
      body {{ background: #ffffff !important; color: #111111 !important; padding: 0 !important; }}
      .sheet {{ background: #ffffff !important; border-color: #333333 !important; box-shadow: none !important; }}
      th {{ background: #e5e7eb !important; color: #111111 !important; }}
      td, th, .box, .tot-card {{ border-color: #333333 !important; color: #111111 !important; }}
      .hdr h1 {{ color: #111111 !important; }}
      .muted {{ color: #333333 !important; }}
    }}
  </style>
</head>
<body>
  <div class="sheet">
    <div class="hdr">
      <div>
        <h1>{_esc(title_label)}</h1>
        <div class="muted">File: {_esc(filename)} · Formato: {_esc(parsed.get("source_format") or "FATTURAPA")}</div>
      </div>
      <div style="text-align:right;">
        <div><strong>{_esc(parsed.get("tipo_documento") or "FATTURA")} N. {_esc(parsed.get("numero_ddt") or "N/D")}</strong></div>
        <div class="muted">Data: {_esc(parsed.get("data_ddt") or "N/D")} · Valuta: {_esc(parsed.get("valuta") or "EUR")}</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="box">
        <div class="box-title">Cedente / Prestatore (Fornitore)</div>
        <div><strong>{_esc(parsed.get("fornitore") or "N/D")}</strong></div>
        <div class="muted">P.IVA: {_esc(parsed.get("fornitore_piva") or "N/D")}</div>
      </div>
      <div class="box">
        <div class="box-title">Cessionario / Committente (Destinatario)</div>
        <div><strong>{_esc(parsed.get("destinatario_nome") or "N/D")}</strong></div>
        <div class="muted">P.IVA: {_esc(parsed.get("destinatario_piva") or "N/D")}</div>
      </div>
    </div>

    {ddt_block}
    {pay_block}

    <table>
      <thead>
        <tr>
          <th class="num">#</th>
          <th>Codice</th>
          <th>Descrizione</th>
          <th class="num">Q.tà</th>
          <th>UM</th>
          <th class="num">Prezzo Unit.</th>
          <th class="num">Sconti</th>
          <th class="num">Totale</th>
          <th class="num">IVA</th>
        </tr>
      </thead>
      <tbody>{rows_html}</tbody>
    </table>

    {f'<table><thead><tr><th class="num">Aliquota</th><th>Natura</th><th class="num">Imponibile</th><th class="num">Imposta</th></tr></thead><tbody>{iva_html}</tbody></table>' if extra["iva_summary"] else ""}

    <div class="totals">
      <div class="tot-card"><div class="muted">Imponibile</div><strong>{_fmt_eur(parsed.get("imponibile"))} €</strong></div>
      <div class="tot-card"><div class="muted">IVA</div><strong>{_fmt_eur(parsed.get("iva_totale"))} €</strong></div>
      <div class="tot-card"><div class="muted">Totale Documento</div><strong>{_fmt_eur(parsed.get("totale_dichiarato"))} €</strong></div>
    </div>
  </div>
</body>
</html>"""


def extract_clean_xml_text(file_bytes: bytes, *, filename: str = "fattura.xml") -> str:
    """Estrae XML UTF-8 pulito da .xml o .p7m (per eventuale trasformazione XSL)."""
    if filename.lower().endswith(".p7m"):
        xml_bytes = extract_xml_from_p7m(file_bytes, filename=filename)
    else:
        xml_bytes = file_bytes
    if not xml_bytes:
        raise FatturaPAError(f"{filename}: contenuto XML vuoto.")
    return xml_bytes.decode("utf-8-sig", errors="replace")
