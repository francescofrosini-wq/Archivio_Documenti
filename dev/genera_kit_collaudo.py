"""Generatore automatico dei file tecnici sintetici per il Piano di Collaudo Reale.

Crea fuori dalla cartella Git (default: C:\\Collaudo_Archivio_Kit) tutti i file tecnici
ripetibili privi di dati aziendali riservati (corrotti, cifrati, fogli bianchi, scansioni
scure/ruotate, blocchi 30 pagine, documenti spezzati e 35 template finti) e prepara la
sottocartella vuota `reali\\` con la lista dei documenti veri d'ufficio da affiancare.

Uso:
  python dev/genera_kit_collaudo.py
  python dev/genera_kit_collaudo.py --out "D:\\Test\\Kit_Collaudo"
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
from typing import List

from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_KIT_ROOT = Path(r"C:\Collaudo_Archivio_Kit")


def _escape_pdf_text(line: str) -> str:
    return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _make_text_pdf_bytes(lines: List[str], creation_date: str = "", password: str = "") -> bytes:
    """Genera un PDF 1.4 valido con testo reale multi-riga estraibile da pypdf (zero dipendenze extra)."""
    ops = ["BT", "/F1 12 Tf", "50 780 Td"]
    for idx, raw in enumerate(lines):
        if idx > 0:
            ops.append("0 -18 Td")
        ops.append(f"({_escape_pdf_text(raw)}) Tj")
    ops.append("ET")
    stream_bytes = "\n".join(ops).encode("latin-1", errors="ignore")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]
    raw_pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(raw_pdf))
        raw_pdf.extend(obj)
    xref_pos = len(raw_pdf)
    raw_pdf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        raw_pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    raw_pdf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )

    if not creation_date and not password:
        return bytes(raw_pdf)

    reader = PdfReader(io.BytesIO(bytes(raw_pdf)))
    writer = PdfWriter()
    writer.add_page(reader.pages[0])
    if creation_date:
        writer.add_metadata({"/CreationDate": creation_date})
    if password:
        writer.encrypt(password)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _pil_to_pdf_page(im: Image.Image):
    buf = io.BytesIO()
    im.convert("RGB").save(buf, format="PDF")
    return PdfReader(io.BytesIO(buf.getvalue())).pages[0]


def _img_good_scan(label: str = "DDT SCAN", w: int = 900, h: int = 1200) -> Image.Image:
    im = Image.new("RGB", (w, h), (248, 248, 248))
    draw = ImageDraw.Draw(im)
    draw.rectangle([40, 40, w - 40, 120], outline=(30, 30, 30), width=3)
    draw.text((65, 70), label, fill=(10, 10, 10))
    for y in range(170, h - 80, 40):
        draw.rectangle([50, y, w - 50, y + 10], fill=(35, 35, 35))
    return im


def _img_blank_page(w: int = 900, h: int = 1200) -> Image.Image:
    return Image.new("RGB", (w, h), (254, 254, 254))


def _img_dark_lowres(w: int = 420, h: int = 580) -> Image.Image:
    return Image.new("RGB", (w, h), (12, 12, 12))


def _make_scan_pdf(
    images: List[Image.Image],
    creation_date: str = "",
    rotate_indices: dict[int, int] | None = None,
) -> bytes:
    writer = PdfWriter()
    rot_map = rotate_indices or {}
    for idx, im in enumerate(images):
        page = _pil_to_pdf_page(im)
        deg = rot_map.get(idx, 0)
        if deg:
            page.rotate(deg)
        writer.add_page(page)
    if creation_date:
        writer.add_metadata({"/CreationDate": creation_date})
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _build_35_dummy_templates() -> List[dict]:
    """Genera 35 template di prova multi-tipo per testare TC-21 (scala >12 template)."""
    tipi = ["DDT", "FATTURA", "NOTA_CREDITO"]
    aree = ["IT", "IT", "IT", "UE", "EXTRA_UE"]
    templates = []
    for i in range(1, 36):
        tipo = tipi[(i - 1) % len(tipi)]
        area = aree[(i - 1) % len(aree)]
        key = f"FORN_TEST_{i:02d}"
        templates.append(
            {
                "fornitore_key": key,
                "fornitore_label": f"Fornitore Collaudo {i:02d} S.r.l.",
                "tipo_documento": tipo,
                "variante": "DEFAULT" if i <= 30 else "V2_2026",
                "area_fiscale": area,
                "parole_riconoscimento": f"{key}, COLLAUDO {i:02d}, 00000000{i:03d}",
                "attivo": True,
                "approvato": True,
                "istruzioni_ai": (
                    f"Template sintetico #{i:02d} ({tipo}/{area}): "
                    "estrai codice articolo, descrizione, quantita, prezzo unitario, moltiplicatore e imponibile."
                ),
            }
        )
    return templates


def _write_real_folder_guide(real_dir: Path) -> None:
    guide = """CARTELLA DOCUMENTI REALI DI COLLAUDO (PRIVATA — MAI COPIARE IN GIT!)
=====================================================================

Inserisci qui 1 volta sola i tuoi documenti reali d'ufficio (usati solo nell'ambiente
di prova DEV su porta 8766 tramite dev\\avvia_dev.bat):

  R01_plico_scanner_reale.pdf       -> Plico reale da scanner con almeno 1 retro bianco (TC-16)
  R02_ddt_nativo.pdf                -> DDT/Fattura PDF nativo di un tuo fornitore (TC-17, TC-19)
  R03_ddt_scansionato_reale.pdf     -> DDT cartaceo scansionato, meglio se con nota a matita (TC-17, TC-21, TC-23)
  R04_fattura_estera.pdf            -> Fattura UE o Extra-UE (USD/GBP/CHF) (TC-23)
  R05_ddt_cavi_molt1000_bobina.pdf  -> DDT reale con prezzo /1000, sconto in cascata e bobina (TC-25, TC-26, TC-29)
  R06a_ddt_cieco.pdf                -> DDT cieco senza prezzi (TC-24)
  R06b_ddt_multipagina.pdf          -> DDT reale multipagina (TC-24)
  R07_fattura_collegata_a_ddt.pdf   -> Fattura che richiama uno dei DDT sopra (TC-40)
"""
    (real_dir / "LEGGIMI_DOCUMENTI_REALI.txt").write_text(guide, encoding="utf-8")


def generate_kit(kit_root: Path) -> List[Path]:
    """Crea l'intero kit di file sintetici nella cartella indicata e restituisce i percorsi generati."""
    synth_dir = kit_root / "sintetici"
    lotto_dir = synth_dir / "08_lotto_3_date"
    real_dir = kit_root / "reali"

    synth_dir.mkdir(parents=True, exist_ok=True)
    lotto_dir.mkdir(parents=True, exist_ok=True)
    real_dir.mkdir(parents=True, exist_ok=True)

    created: List[Path] = []

    # 01 - PDF corrotto (TC-08)
    p = synth_dir / "01_corrotto.pdf"
    p.write_bytes(b"%PDF-1.4\nQUESTA_NON_E_UNA_STRUTTURA_PDF_VALIDA_CORROTTA")
    created.append(p)

    # 02 - PDF vuoto 0 byte (TC-08)
    p = synth_dir / "02_vuoto.pdf"
    p.write_bytes(b"")
    created.append(p)

    # 03 - PDF cifrato con password (TC-08)
    p = synth_dir / "03_protetto_password.pdf"
    p.write_bytes(
        _make_text_pdf_bytes(
            ["DDT N. 999 del 10/01/2026", "Fornitore Protetto S.r.l.", "Imponibile EUR 100,00"],
            password="collaudo123",
        )
    )
    created.append(p)

    # 04 - Volantino non pertinente (TC-10)
    p = synth_dir / "04_volantino_non_pertinente.pdf"
    p.write_bytes(
        _make_text_pdf_bytes(
            [
                "COMUNICAZIONE GENERICA DI SERVIZIO",
                "Avviso chiusura estiva uffici dal 10 al 20 agosto.",
                "Cordiali saluti dalla segreteria amministrativa.",
            ]
        )
    )
    created.append(p)

    # 05 - Documento per regola SCARTA_IN_LOCALE (TC-10)
    p = synth_dir / "05_regola_scarta_locale.pdf"
    p.write_bytes(
        _make_text_pdf_bytes(
            [
                "CATALOGO_PROMO_TEST - Offerta promozionale mensile",
                "DDT riferimento dimostrativo non contabile",
                "Prezzo indicativo EUR 10,00 - solo materiale pubblicitario",
            ]
        )
    )
    created.append(p)

    # 06 - Scansione pura con /CreationDate recente dello scanner (TC-11)
    p = synth_dir / "06_scansione_pura_con_creationdate.pdf"
    p.write_bytes(
        _make_scan_pdf(
            [_img_good_scan("SCANSIONE PURA DDT TEST")],
            creation_date="D:20261226180000+01'00'",
        )
    )
    created.append(p)

    # 07 - Scansione mista qualita: buona, retro bianco, scura/<700px, ruotata 90 deg (TC-12)
    p = synth_dir / "07_scansione_mista_qualita.pdf"
    p.write_bytes(
        _make_scan_pdf(
            [
                _img_good_scan("PAGINA 1 - SCANSIONE BUONA"),
                _img_blank_page(),
                _img_dark_lowres(),
                _img_good_scan("PAGINA 4 - RUOTATA 90 GRADI"),
            ],
            rotate_indices={3: 90},
        )
    )
    created.append(p)

    # 08 - Lotto 3 PDF nativi con date sparse Marzo / Gennaio / Febbraio (TC-13)
    lotto_specs = [
        ("a_marzo.pdf", "DDT N. 303 del 15/03/2026", "Fornitore Elettrico Alpha S.p.A.", "Imponibile EUR 300,00"),
        ("b_gennaio.pdf", "DDT N. 101 del 12/01/2026", "Fornitore Elettrico Alpha S.p.A.", "Imponibile EUR 100,00"),
        ("c_febbraio.pdf", "DDT N. 202 del 18/02/2026", "Fornitore Elettrico Alpha S.p.A.", "Imponibile EUR 200,00"),
    ]
    for fname, l1, l2, l3 in lotto_specs:
        lp = lotto_dir / fname
        lp.write_bytes(_make_text_pdf_bytes([l1, l2, "Documento di trasporto", l3]))
        created.append(lp)

    # 09 - Plico scansionato grande 30 pagine (TC-14)
    p = synth_dir / "09_plico_grande_30_pagine.pdf"
    base_good = _img_good_scan("PLICO GRANDE 30 PAGINE - TEST BLOCCO")
    p.write_bytes(_make_scan_pdf([base_good for _ in range(30)]))
    created.append(p)

    # 10 - Documento ambiguo senza riferimenti trasporto (TC-28)
    p = synth_dir / "10_doc_ambiguo_senza_trasporto.pdf"
    p.write_bytes(
        _make_text_pdf_bytes(
            [
                "RIEPILOGO GENERICO OPERAZIONE N. 445",
                "Data: 20/04/2026 - Partita IVA 01234567890",
                "Articolo TEST-01 Q.ta 2 Prezzo EUR 50,00 Imponibile EUR 100,00",
                "Nessun riferimento a causale, vettore o consegna.",
            ]
        )
    )
    created.append(p)

    # 11 & 12 - Documento spezzato in 2 file per test Unisci orfano (TC-35)
    p1 = synth_dir / "11_ddt_spezzato_pag1.pdf"
    p1.write_bytes(
        _make_text_pdf_bytes(
            [
                "DOCUMENTO DI TRASPORTO (DDT) N. 777 del 05/05/2026",
                "Fornitore Prova Unione S.r.l. - Pagina 1 di 2 (segue)",
                "Riga 1: Cavo FG16OR16 3G2.5 - Q.ta 100 m - Prezzo 1,20 EUR - Imp. 120,00 EUR",
            ]
        )
    )
    created.append(p1)

    p2 = synth_dir / "12_ddt_spezzato_pag2_orfana.pdf"
    p2.write_bytes(
        _make_text_pdf_bytes(
            [
                "SEGUE DOCUMENTO - PAGINA 2 DI 2",
                "Riga 2: Canalina 40x40 - Q.ta 10 pz - Prezzo 8,00 EUR - Imp. 80,00 EUR",
                "Totale Imponibile EUR 200,00",
            ]
        )
    )
    created.append(p2)

    # 13 - Set 35 template finti per test scala >12 template (TC-21)
    p = synth_dir / "13_set_35_template_finti.json"
    p.write_text(json.dumps(_build_35_dummy_templates(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    created.append(p)

    _write_real_folder_guide(real_dir)
    created.append(real_dir / "LEGGIMI_DOCUMENTI_REALI.txt")
    return created


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Genera il Kit sintetico ripetibile per il Piano di Collaudo Reale (fuori da Git)."
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_KIT_ROOT,
        help=f"Cartella di destinazione fuori da Git (default: {DEFAULT_KIT_ROOT})",
    )
    parser.add_argument(
        "--allow-in-repo",
        action="store_true",
        help="Consente esplicitamente la generazione dentro il repository (sconsigliato).",
    )
    args = parser.parse_args()

    target = args.out.resolve()
    try:
        target.relative_to(PROJECT_ROOT.resolve())
        is_inside_repo = True
    except ValueError:
        is_inside_repo = False

    if is_inside_repo and not args.allow_in_repo:
        print(f"[ERRORE] La cartella {target} e' dentro il repository Git {PROJECT_ROOT}!")
        print("         Usa una cartella esterna (es. C:\\Collaudo_Archivio_Kit) per non sporcare Git.")
        return 1

    files = generate_kit(target)
    print(f"[OK] Kit di Collaudo generato correttamente in: {target}")
    print(f"     File creati: {len(files)} (sintetici in '{target / 'sintetici'}', guida reali in '{target / 'reali'}')")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
