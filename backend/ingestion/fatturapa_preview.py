"""Generatore HTML sicuro e stampabile per l'anteprima locale di FatturaPA XML / P7M (MIG-21)."""

from __future__ import annotations

import html
import xml.etree.ElementTree as ET
from typing import Any, List

from backend.ingestion.fatturapa_parser import (
    FatturaPAError,
    _FORBIDDEN_XML_DECL_RE,
    _child_text,
    _decode_xml_bytes,
    _extract_party,
    _extract_xml_bytes_if_p7m,
    _find_child,
    _find_children,
)

PREVIEW_CSP_HEADER = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"

_TD_LABELS = {
    "TD01": "Fattura",
    "TD02": "Acconto/Anticipo su fattura",
    "TD03": "Acconto/Anticipo su parcella",
    "TD04": "Nota di credito",
    "TD05": "Nota di debito",
    "TD06": "Parcella",
    "TD17": "Integrazione/autofattura acquisto servizi dall'estero",
    "TD18": "Integrazione acquisto beni intracomunitari",
    "TD19": "Integrazione/autofattura acquisto beni art.17 c.2",
    "TD24": "Fattura differita (art.21 c.4 lett.a)",
    "TD25": "Fattura differita (art.21 c.4 lett.b)",
    "TD26": "Cessione di beni ammortizzabili",
    "TD27": "Autoconsumo / cessioni gratuite",
}


def _e(value: Any) -> str:
    return html.escape(str(value or "").strip(), quote=True)


def _fmt_date(raw: str) -> str:
    s = (raw or "").strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return f"{s[8:10]}/{s[5:7]}/{s[0:4]}"
    return s


def _fmt_num(raw: str, decimals: int = 2) -> str:
    s = (raw or "").strip().replace(",", ".")
    if not s:
        return ""
    try:
        val = float(s)
        formatted = f"{val:,.{decimals}f}"
        return formatted.replace(",", "_").replace(".", ",").replace("_", ".")
    except ValueError:
        return s


def _format_discounts(linea: ET.Element) -> str:
    parts: List[str] = []
    for sc in _find_children(linea, "ScontoMaggiorazione"):
        tipo = _child_text(sc, "Tipo").upper()
        perc = _child_text(sc, "Percentuale")
        imp = _child_text(sc, "Importo")
        sign = "+" if tipo == "MG" else "-"
        if perc:
            parts.append(f"{sign}{_fmt_num(perc)}%")
        elif imp:
            parts.append(f"{sign}{_fmt_num(imp)}")
    return " ".join(parts)


def _format_codes(linea: ET.Element) -> str:
    codes: List[str] = []
    for cod in _find_children(linea, "CodiceArticolo"):
        val = _child_text(cod, "CodiceValore")
        if val:
            codes.append(val)
    return " / ".join(codes)


def _party_block_html(title: str, party_elem: ET.Element | None) -> str:
    if party_elem is None:
        return f'<section class="party"><h3>{_e(title)}</h3><p class="muted">—</p></section>'
    info = _extract_party(party_elem)
    sede = _find_child(party_elem, "Sede")
    addr_lines: List[str] = []
    if sede is not None:
        via = " ".join(p for p in [_child_text(sede, "Indirizzo"), _child_text(sede, "NumeroCivico")] if p)
        city = " ".join(
            p for p in [_child_text(sede, "CAP"), _child_text(sede, "Comune"), _child_text(sede, "Provincia")] if p
        )
        naz = _child_text(sede, "Nazione")
        if via:
            addr_lines.append(via)
        if city:
            addr_lines.append(f"{city} ({naz})" if naz else city)
    ids: List[str] = []
    if info.get("piva"):
        ids.append(f"P.IVA: {info['piva']}")
    if info.get("cf"):
        ids.append(f"C.F.: {info['cf']}")
    addr_html = "<br>".join(_e(line) for line in addr_lines)
    id_html = " · ".join(_e(item) for item in ids)
    return (
        f'<section class="party">'
        f"<h3>{_e(title)}</h3>"
        f'<div class="party-name">{_e(info.get("nome") or "—")}</div>'
        + (f'<div class="party-meta">{id_html}</div>' if id_html else "")
        + (f'<div class="party-meta">{addr_html}</div>' if addr_html else "")
        + "</section>"
    )


def render_fatturapa_preview_html(raw_bytes: bytes, filename: str = "fattura.xml") -> str:
    """Converte byte FatturaPA XML o .p7m in una pagina HTML autonoma, escapata e stampabile."""
    xml_bytes, was_p7m = _extract_xml_bytes_if_p7m(raw_bytes, filename)
    if _FORBIDDEN_XML_DECL_RE.search(xml_bytes[:4096]):
        raise FatturaPAError("Dichiarazione XML DOCTYPE/ENTITY non consentita nell'anteprima.")
    text = _decode_xml_bytes(xml_bytes)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise FatturaPAError(f"XML FatturaPA non valido: {exc}") from exc

    header = _find_child(root, "FatturaElettronicaHeader")
    cedente = _find_child(header, "CedentePrestatore") if header is not None else None
    cessionario = _find_child(header, "CessionarioCommittente") if header is not None else None
    body = _find_child(root, "FatturaElettronicaBody")
    if body is None:
        raise FatturaPAError("Sezione FatturaElettronicaBody mancante.")

    dg = _find_child(body, "DatiGenerali")
    dgd = _find_child(dg, "DatiGeneraliDocumento") if dg is not None else None
    td_code = _child_text(dgd, "TipoDocumento").upper()
    td_label = _TD_LABELS.get(td_code, "Documento elettronico")
    numero = _child_text(dgd, "Numero")
    data = _fmt_date(_child_text(dgd, "Data"))
    divisa = _child_text(dgd, "Divisa") or "EUR"
    tot_doc = _child_text(dgd, "ImportoTotaleDocumento")
    causali = [_e(c.text) for c in _find_children(dgd, "Causale") if (c.text or "").strip()]

    ddt_refs: List[str] = []
    for ddt in _find_children(dg, "DatiDDT"):
        num_d = _child_text(ddt, "NumeroDDT")
        dat_d = _fmt_date(_child_text(ddt, "DataDDT"))
        if num_d:
            ddt_refs.append(f"{num_d} ({dat_d})" if dat_d else num_d)

    ord_refs: List[str] = []
    for ord_el in _find_children(dg, "DatiOrdineAcquisto"):
        id_o = _child_text(ord_el, "IdDocumento")
        dat_o = _fmt_date(_child_text(ord_el, "Data"))
        if id_o:
            ord_refs.append(f"{id_o} ({dat_o})" if dat_o else id_o)

    bs = _find_child(body, "DatiBeniServizi")
    lines_html: List[str] = []
    for idx, linea in enumerate(_find_children(bs, "DettaglioLinee"), start=1):
        n_linea = _child_text(linea, "NumeroLinea") or str(idx)
        cod = _format_codes(linea)
        desc = _child_text(linea, "Descrizione")
        qty = _fmt_num(_child_text(linea, "Quantita"), 2)
        um = _child_text(linea, "UnitaMisura")
        pu = _fmt_num(_child_text(linea, "PrezzoUnitario"), 4)
        sc = _format_discounts(linea)
        iva = _fmt_num(_child_text(linea, "AliquotaIVA"), 0)
        imp = _fmt_num(_child_text(linea, "PrezzoTotale"), 2)
        lines_html.append(
            "<tr>"
            f'<td class="c">{_e(n_linea)}</td>'
            f'<td class="mono">{_e(cod)}</td>'
            f"<td>{_e(desc)}</td>"
            f'<td class="r">{_e(qty)}</td>'
            f'<td class="c">{_e(um)}</td>'
            f'<td class="r">{_e(pu)}</td>'
            f'<td class="c">{_e(sc)}</td>'
            f'<td class="r">{_e(iva + "%" if iva else "")}</td>'
            f'<td class="r strong">{_e(imp)}</td>'
            "</tr>"
        )

    iva_rows: List[str] = []
    for riep in _find_children(bs, "DatiRiepilogo"):
        aliq = _fmt_num(_child_text(riep, "AliquotaIVA"), 2)
        natura = _child_text(riep, "Natura")
        impon = _fmt_num(_child_text(riep, "ImponibileImporto"), 2)
        imposta = _fmt_num(_child_text(riep, "Imposta"), 2)
        rif_norm = _child_text(riep, "RiferimentoNormativo")
        esig = _child_text(riep, "EsigibilitaIVA")
        iva_rows.append(
            "<tr>"
            f"<td>{_e(aliq + '%' if aliq else '')}{' · ' + _e(natura) if natura else ''}</td>"
            f'<td class="r">{_e(impon)}</td>'
            f'<td class="r">{_e(imposta)}</td>'
            f'<td class="c">{_e(esig)}</td>'
            f"<td>{_e(rif_norm)}</td>"
            "</tr>"
        )

    pay_rows: List[str] = []
    for dp in _find_children(body, "DatiPagamento"):
        for det in _find_children(dp, "DettaglioPagamento"):
            mod = _child_text(det, "ModalitaPagamento")
            scad = _fmt_date(_child_text(det, "DataScadenzaPagamento"))
            imp_p = _fmt_num(_child_text(det, "ImportoPagamento"), 2)
            iban = _child_text(det, "IBAN")
            pay_rows.append(
                "<tr>"
                f"<td>{_e(mod)}</td>"
                f"<td>{_e(scad)}</td>"
                f'<td class="r strong">{_e(imp_p)} {_e(divisa)}</td>'
                f'<td class="mono">{_e(iban)}</td>'
                "</tr>"
            )

    p7m_badge = '<span class="pill">Firma P7M verificata strutturalmente</span>' if was_p7m else ""
    meta_rows: List[str] = []
    if ddt_refs:
        meta_rows.append(f"<div><strong>DDT collegati:</strong> {_e(', '.join(ddt_refs))}</div>")
    if ord_refs:
        meta_rows.append(f"<div><strong>Ordini:</strong> {_e(', '.join(ord_refs))}</div>")
    if causali:
        meta_rows.append(f"<div><strong>Causale:</strong> {' · '.join(causali)}</div>")

    css = """
      * { box-sizing: border-box; }
      body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: #182026; background: #f5f7fa; margin: 0; padding: 14px; font-size: 12.5px; line-height: 1.4; }
      .sheet { background: #fff; border: 1px solid #d5dce4; border-radius: 6px; padding: 16px 18px; max-width: 960px; margin: 0 auto; box-shadow: 0 2px 6px rgba(0,0,0,.05); }
      .doc-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; border-bottom: 2px solid #2b6cb0; padding-bottom: 10px; margin-bottom: 12px; }
      .doc-title { font-size: 16px; font-weight: 700; color: #1a365d; margin: 0; }
      .doc-sub { color: #4a5568; font-size: 11.5px; margin-top: 2px; }
      .doc-tot-box { text-align: right; background: #ebf4ff; border: 1px solid #bee3f8; border-radius: 6px; padding: 6px 12px; }
      .doc-tot-lbl { font-size: 10.5px; color: #2c5282; text-transform: uppercase; letter-spacing: .04em; }
      .doc-tot-val { font-size: 17px; font-weight: 700; color: #1a365d; }
      .pill { display: inline-block; margin-top: 4px; padding: 2px 7px; font-size: 10.5px; background: #e6fffa; color: #234e52; border: 1px solid #81e6d9; border-radius: 99px; }
      .parties { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 12px; }
      .party { border: 1px solid #e2e8f0; border-radius: 6px; padding: 8px 10px; background: #fafbfc; }
      .party h3 { margin: 0 0 4px; font-size: 10.5px; text-transform: uppercase; color: #718096; letter-spacing: .04em; }
      .party-name { font-weight: 700; color: #1a202c; }
      .party-meta { font-size: 11.5px; color: #4a5568; margin-top: 2px; }
      .refs { background: #fffaf0; border: 1px solid #fbd38d; border-radius: 6px; padding: 7px 10px; margin-bottom: 12px; font-size: 12px; }
      h2 { font-size: 12.5px; color: #2d3748; margin: 12px 0 5px; text-transform: uppercase; letter-spacing: .03em; }
      table { width: 100%; border-collapse: collapse; margin-bottom: 8px; }
      th, td { border: 1px solid #e2e8f0; padding: 5px 6px; vertical-align: top; }
      th { background: #edf2f7; font-weight: 600; text-align: left; font-size: 11px; color: #2d3748; }
      td.r, th.r { text-align: right; white-space: nowrap; }
      td.c, th.c { text-align: center; white-space: nowrap; }
      td.mono { font-family: ui-monospace, Consolas, monospace; font-size: 11px; }
      td.strong { font-weight: 600; }
      .muted { color: #718096; }
      .footer-note { margin-top: 10px; font-size: 10.5px; color: #718096; border-top: 1px solid #e2e8f0; padding-top: 6px; }
      @media print {
        body { background: #fff; padding: 0; font-size: 11pt; }
        .sheet { border: none; box-shadow: none; max-width: none; padding: 0; }
      }
    """

    return f"""<!DOCTYPE html>
<html lang="it">
<head>
  <meta charset="utf-8" />
  <title>FatturaPA {_e(numero)} — {_e(filename)}</title>
  <style>{css}</style>
</head>
<body>
  <main class="sheet">
    <header class="doc-head">
      <div>
        <h1 class="doc-title">{_e(td_code)} — {_e(td_label)} n. {_e(numero or "—")}</h1>
        <div class="doc-sub">Data: <strong>{_e(data or "—")}</strong> · File: {_e(filename)}</div>
        {p7m_badge}
      </div>
      <div class="doc-tot-box">
        <div class="doc-tot-lbl">Totale Documento</div>
        <div class="doc-tot-val">{_e(_fmt_num(tot_doc) or "—")} {_e(divisa)}</div>
      </div>
    </header>

    <section class="parties">
      {_party_block_html("Fornitore (Cedente/Prestatore)", cedente)}
      {_party_block_html("Destinatario (Cessionario/Committente)", cessionario)}
    </section>

    {('<section class="refs">' + ''.join(meta_rows) + '</section>') if meta_rows else ''}

    <h2>Righe Documento ({len(lines_html)})</h2>
    <table>
      <thead>
        <tr>
          <th class="c">#</th><th>Codice</th><th>Descrizione</th><th class="r">Q.tà</th>
          <th class="c">UM</th><th class="r">Prezzo U.</th><th class="c">Sconti</th>
          <th class="r">IVA</th><th class="r">Importo</th>
        </tr>
      </thead>
      <tbody>{''.join(lines_html) or '<tr><td colspan="9" class="muted">Nessuna riga presente.</td></tr>'}</tbody>
    </table>

    {('<h2>Riepilogo IVA</h2><table><thead><tr><th>Aliquota / Natura</th><th class="r">Imponibile</th><th class="r">Imposta</th><th class="c">Esig.</th><th>Rif. Normativo</th></tr></thead><tbody>' + ''.join(iva_rows) + '</tbody></table>') if iva_rows else ''}

    {('<h2>Dati Pagamento</h2><table><thead><tr><th>Modalità</th><th>Scadenza</th><th class="r">Importo</th><th>IBAN</th></tr></thead><tbody>' + ''.join(pay_rows) + '</tbody></table>') if pay_rows else ''}

    <footer class="footer-note">
      Anteprima generata localmente dal file FatturaPA originale (sola lettura — nessun valore alterato). Usa Ctrl+P per stampare o salvare in PDF.
    </footer>
  </main>
</body>
</html>
"""
