"""Test automatici v0.1.2 — Blocco V012-01: migrazione m005, Regola 4 scansioni, Collo, Comoli/METEL."""

from pathlib import Path

from backend.domain.validators import (
    ALLOWED_TIPI_DOC,
    enforce_no_blind_ddt_classification,
    extract_collo_note_from_description,
    split_metel_code_from_description,
)
from backend.pipeline.prompts import DocumentoEstratto
from backend.storage.migrations.runner import get_applied_migrations, run_migrations
import sqlite3


def test_allowed_secondary_types_present():
    assert "TRASFERIMENTO_INTERNO" in ALLOWED_TIPI_DOC
    assert "ALLEGATO_COLLO" in ALLOWED_TIPI_DOC


def test_regola4_scan_uses_evidenza_trasporto():
    # Su scansione con testo OCR sporco ma evidenza_trasporto valida -> DDT
    tipo, reason = enforce_no_blind_ddt_classification(
        "DDT",
        extracted_text="ocr sporco illeggibile",
        evidenza_trasporto="D.D.T. - Causale vendita",
        is_scan=True,
    )
    assert tipo == "DDT"
    assert reason is None

    # Senza evidenza ne testo trasporto -> sempre DA_REVISIONARE
    tipo2, reason2 = enforce_no_blind_ddt_classification(
        "DDT",
        extracted_text="preventivo commerciale",
        evidenza_trasporto="",
        is_scan=True,
    )
    assert tipo2 == "DA_REVISIONARE"
    assert reason2 is not None


def test_extract_collo_note():
    desc, note = extract_collo_note_from_description("Cavo FG16OR16 3x2,5 Collo 12345", "")
    assert "Collo" not in desc
    assert "Collo 12345" in note

    desc2, note2 = extract_collo_note_from_description("Interruttore BTicino", "Esistente")
    assert desc2 == "Interruttore BTicino"
    assert note2 == "Esistente"


def test_split_metel_code_comoli():
    cod_art, desc, cod_forn = split_metel_code_from_description(
        codice_articolo="COM12345",
        descrizione="BTIF80RC btdin -contatto aux/scattato 1NO/NC 1mod",
        enable_metel=True,
    )
    assert cod_art == "BTIF80RC"
    assert cod_forn == "COM12345"
    assert desc == "btdin -contatto aux/scattato 1NO/NC 1mod"

    # Parola italiana maiuscola senza cifre NON deve essere estratta come codice METEL
    cod2, desc2, cf2 = split_metel_code_from_description(
        codice_articolo="COM999",
        descrizione="INTERRUTTORE MAGNETOTERMICO 16A",
        enable_metel=True,
    )
    assert cod2 == "COM999"
    assert desc2 == "INTERRUTTORE MAGNETOTERMICO 16A"
    assert cf2 == ""


def test_documento_estratto_has_evidenza_trasporto():
    doc = DocumentoEstratto(fornitore="Comoli", evidenza_trasporto="Documento di trasporto")
    assert doc.evidenza_trasporto == "Documento di trasporto"


def test_migration_m005_adds_v012_columns_and_snapshots(tmp_path: Path):
    db_path = tmp_path / "test_v012.db"
    run_migrations(db_path)
    conn = sqlite3.connect(str(db_path))
    try:
        applied = get_applied_migrations(conn)
        assert 5 in applied
        doc_cols = {r[1] for r in conn.execute("PRAGMA table_info(documenti)").fetchall()}
        righe_cols = {r[1] for r in conn.execute("PRAGMA table_info(righe)").fetchall()}
        tpl_cols = {r[1] for r in conn.execute("PRAGMA table_info(template_fornitore)").fetchall()}
        assert {"locked_at", "pagato_al_ritiro", "deleted_at", "extra_json"}.issubset(doc_cols)
        assert "codice_fornitore" in righe_cols
        assert {"estrai_codice_metel", "arrotondamento_modo", "arrotondamento_decimali"}.issubset(tpl_cols)
        snap = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='document_snapshots'"
        ).fetchone()
        assert snap is not None
    finally:
        conn.close()
