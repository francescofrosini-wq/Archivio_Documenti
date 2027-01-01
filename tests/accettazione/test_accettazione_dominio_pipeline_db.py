"""Test di accettazione del revisore esterno — Dominio, Contabilità, Pipeline AI e DB (punti 1–10).

Autore: RUOLO REVISORE (chat separata, Gemini Helium XHigh), 2027-01-01.
Riferimento: docs/revisioni/ricevuta_dominio_pipeline_db_2027-01-01.md
Regola: chi sviluppa implementa finché questi test sono verdi SENZA modificarli; se ritiene un test
errato si ferma e chiede all'utente.
"""

from __future__ import annotations

import io
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from backend.api import upload_routes
from backend.api.security import LOCAL_SESSION_TOKEN
from backend.config import DataPaths, get_paths, set_paths
from backend.domain import rules_engine
from backend.domain.accounting import (
    _sanitize_discounts,
    normalize_multiplier_candidate,
    recalc_lines_and_total,
)
from backend.domain.reconciliation import reconcile_month
from backend.domain.smart_merge import save_extracted_document
from backend.domain.validators import (
    enforce_no_blind_ddt_classification,
    has_transport_references,
    normalize_tipo_doc,
)
from backend.pipeline.job_queue import (
    JOB_STATUS_FILTERED,
    JOB_STATUS_RUNNING,
    enqueue_screened_batch,
    force_send_filtered_job,
)
from backend.pipeline.local_screening import ScreeningResult
from backend.server import app
from backend.storage import database as db
from backend.storage.file_archive import archive_document_file


def _blank_pdf() -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def _save_doc(tmp_path: Path, name: str, sha_char: str, **overrides: Any) -> tuple[int, str, bool]:
    src = tmp_path / name
    src.write_bytes(_blank_pdf())
    fornitore = overrides.pop("fornitore", "Fornitore Test SRL")
    tipo = overrides.pop("tipo_documento", "DDT")
    numero = overrides.pop("numero_ddt", name)
    pdf_path = str(archive_document_file(src, fornitore=fornitore, numero_doc=numero or "NO_NUM", anno=2026, mese=1, tipo_documento=tipo))
    kwargs: dict[str, Any] = {
        "fornitore": fornitore,
        "destinatario_nome": "",
        "destinatario_piva": "",
        "tipo_documento": tipo,
        "numero_ddt": numero,
        "data_ddt": "2026-01-05",
        "pdf_path": pdf_path,
        "pdf_sha256": sha_char * 64,
        "totale_dichiarato": 100.0,
        "imponibile": 100.0,
        "iva_importo": 22.0,
        "totale_ivato": 122.0,
        "data_scadenza": None,
        "riferimenti_ddt": None,
        "ddt_cieco": False,
        "modello_ai": "MOCK",
        "righe_in": [{"descrizione": "Art", "quantita": 1, "prezzo_unitario": 100.0, "importo_dichiarato": 100.0}],
    }
    kwargs.update(overrides)
    return save_extracted_document(**kwargs)


@pytest.fixture()
def isolated_env(tmp_path: Path):
    orig = get_paths()
    set_paths(DataPaths.from_root(tmp_path / "data"))
    db.init_db()
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    try:
        yield client, tmp_path
    finally:
        set_paths(orig)


def test_punto1_sconti_negativi_e_con_spazio_non_eludono_regola1() -> None:
    """Regola 1: sconti '-100', '-22' o '22 0' non devono azzerare/falsare il totale riga."""
    rows_100, tot_100 = recalc_lines_and_total(
        [{"quantita": 2, "prezzo_unitario": 50.0, "moltiplicatore": 1.0, "sconti": "-100", "prezzo_netto": 0.0, "importo_dichiarato": 100.0, "aliquota_iva": 22.0}]
    )
    assert rows_100[0]["sconti"] == "0"
    assert tot_100 == pytest.approx(100.0, abs=0.01)

    sc_22, _note_22, san_22 = _sanitize_discounts("-22", 10, 1.0, 50.0, 0.0, 500.0, 22.0, "")
    assert sc_22 == "0" and san_22 is True

    rows_sp, tot_sp = recalc_lines_and_total(
        [{"quantita": 10, "prezzo_unitario": 50.0, "moltiplicatore": 1.0, "sconti": "22 0", "prezzo_netto": 0.0, "importo_dichiarato": 500.0, "aliquota_iva": 22.0}]
    )
    assert rows_sp[0]["sconti"] == "0"
    assert tot_sp == pytest.approx(500.0, abs=0.01)


def test_punto2_set_divisore_non_standard_non_moltiplica() -> None:
    """Regola 1: un divisore fuori da 10/100/1000/10000 non deve mai diventare moltiplicatore > 1."""
    assert normalize_multiplier_candidate(50.0) <= 1.0
    res = rules_engine.apply_rules_to_text(
        "FORNITORE TEST SRL",
        rules=[{"id": 1, "nome": "Div50", "pattern_match": "FORNITORE TEST", "is_regex": 0, "azione_tipo": "SET_DIVISORE", "azione_valore": "50"}],
    )
    rows, tot = recalc_lines_and_total(
        [{"quantita": 1, "prezzo_unitario": 10.0, "moltiplicatore": 1.0, "sconti": "0", "prezzo_netto": 0.0}],
        default_divisor=res["divisore"],
    )
    assert rows[0]["moltiplicatore"] <= 1.0 and tot <= 10.0


def test_punto3_reconcile_month_distingue_fornitori_e_barre(isolated_env) -> None:
    """La riconciliazione deve abbinare per fornitore + numero e non spezzare i numeri con '/'."""
    _client, tmp_path = isolated_env
    _save_doc(tmp_path, "a_123.pdf", "a", fornitore="Fornitore A SRL", numero_ddt="123", evidenza_trasporto="Documento di Trasporto")
    doc_b, _, _ = _save_doc(
        tmp_path, "b_123.pdf", "b", fornitore="Fornitore B SRL", numero_ddt="123",
        totale_dichiarato=200.0, imponibile=200.0, iva_importo=44.0, totale_ivato=244.0,
        evidenza_trasporto="Documento di Trasporto",
        righe_in=[{"descrizione": "Art B", "quantita": 1, "prezzo_unitario": 200.0, "importo_dichiarato": 200.0}],
    )
    _save_doc(tmp_path, "f_a.pdf", "c", fornitore="Fornitore A SRL", tipo_documento="FATTURA", numero_ddt="F1", riferimenti_ddt="123")
    doc_c, _, _ = _save_doc(
        tmp_path, "c_2026.pdf", "d", fornitore="Fornitore C SRL", numero_ddt="2026",
        totale_dichiarato=50.0, imponibile=50.0, iva_importo=11.0, totale_ivato=61.0,
        evidenza_trasporto="Documento di Trasporto",
        righe_in=[{"descrizione": "Art C", "quantita": 1, "prezzo_unitario": 50.0, "importo_dichiarato": 50.0}],
    )
    _save_doc(
        tmp_path, "f_c.pdf", "e", fornitore="Fornitore C SRL", tipo_documento="FATTURA", numero_ddt="F2", riferimenti_ddt="123/2026",
        totale_dichiarato=50.0, imponibile=50.0, iva_importo=11.0, totale_ivato=61.0,
        righe_in=[{"descrizione": "Rif C", "quantita": 1, "prezzo_unitario": 50.0, "importo_dichiarato": 50.0}],
    )
    unmatched_ids = {int(x["id"]) for x in reconcile_month(2026, 1)["ddt_senza_fattura"]}
    assert doc_b in unmatched_ids, "Il DDT 123 del Fornitore B non deve risultare abbinato dalla fattura del Fornitore A"
    assert doc_c in unmatched_ids, "Il DDT 2026 non deve essere abbinato dal frammento di '123/2026'"


def test_punto4_replace_existing_rispetta_lucchetto_su_ddt_key(isolated_env) -> None:
    """replace_existing=True senza target_doc_id non deve mai sovrascrivere un documento chiuso con lucchetto."""
    _client, tmp_path = isolated_env
    doc_id, _, _ = _save_doc(
        tmp_path, "lock_99.pdf", "1", fornitore="Fornitore Lock SRL", numero_ddt="99",
        totale_dichiarato=120.0, imponibile=120.0, iva_importo=26.4, totale_ivato=146.4,
        righe_in=[{"descrizione": "Originale", "quantita": 1, "prezzo_unitario": 120.0, "importo_dichiarato": 120.0}],
    )
    with db.get_conn() as conn:
        conn.execute("UPDATE documenti SET locked_at = datetime('now', 'localtime') WHERE id = ?", (doc_id,))

    try:
        _save_doc(
            tmp_path, "lock_99_new.pdf", "2", fornitore="Fornitore Lock SRL", numero_ddt="99",
            totale_dichiarato=999.0, imponibile=999.0, iva_importo=219.78, totale_ivato=1218.78,
            righe_in=[{"descrizione": "Sovrascritta", "quantita": 1, "prezzo_unitario": 999.0, "importo_dichiarato": 999.0}],
            replace_existing=True, target_doc_id=None,
        )
    except ValueError:
        pass

    after = db.get_document_detail(doc_id)
    assert after is not None and after["is_locked"] is True
    assert after["totale_calcolato"] == pytest.approx(120.0, abs=0.01)
    assert after["righe"][0]["descrizione"] == "Originale"


def test_punto5_regola4_classificazione_ddt_e_reso_rigorosa() -> None:
    """Regola 4: nessun falso DDT/BOLLA_RESO e niente match 'ddt' dentro codici."""
    assert normalize_tipo_doc("FATTURA_TRASPORTO") == "FATTURA"
    assert normalize_tipo_doc("RESOCONTO") == "DA_REVISIONARE"
    tipo, _motivo = enforce_no_blind_ddt_classification("DDT", "", "", False)
    assert tipo == "DA_REVISIONARE"
    assert has_transport_references("Codice articolo ADDT99 pezzo") is False


def test_punto6_originale_xml_rileva_unita_misura_e_iva(isolated_env) -> None:
    """Lo snapshot ORIGINALE_XML deve segnalare modifiche a unita_misura e aliquota_iva."""
    _client, tmp_path = isolated_env
    doc_id, _, _ = _save_doc(
        tmp_path, "xml_1.pdf", "3", fornitore="XML Vendor SRL", tipo_documento="FATTURA", numero_ddt="XML-1",
        modello_ai="FATTURAPA_LOCAL",
        righe_in=[{"codice_articolo": "ART1", "descrizione": "Cavo", "unita_misura": "PZ", "quantita": 1, "prezzo_unitario": 100.0, "aliquota_iva": 22.0, "importo_dichiarato": 100.0}],
    )
    db.create_document_snapshot(doc_id, azione="ORIGINALE_XML")
    doc_um = db.get_document_detail(doc_id)
    assert doc_um is not None
    doc_um["righe"][0]["unita_misura"] = "MT"
    assert db.get_original_xml_comparison(doc_id, doc_um)["xml_modified_from_original"] is True

    doc_iva = db.get_document_detail(doc_id)
    assert doc_iva is not None
    doc_iva["righe"][0]["aliquota_iva"] = 10.0
    assert db.get_original_xml_comparison(doc_id, doc_iva)["xml_modified_from_original"] is True


def test_punto7_due_doc_senza_numero_non_si_fondono(isolated_env) -> None:
    """Due documenti diversi dello stesso fornitore senza numero_ddt non devono fondersi."""
    _client, tmp_path = isolated_env
    doc1, _, _ = _save_doc(
        tmp_path, "ign1.pdf", "4", fornitore="Scan Ignoto SRL", tipo_documento="DA_REVISIONARE", numero_ddt="",
        totale_dichiarato=10.0, imponibile=10.0, iva_importo=2.2, totale_ivato=12.2,
        righe_in=[{"descrizione": "Riga 1", "quantita": 1, "prezzo_unitario": 10.0}],
    )
    doc2, _, merged2 = _save_doc(
        tmp_path, "ign2.pdf", "5", fornitore="Scan Ignoto SRL", tipo_documento="DA_REVISIONARE", numero_ddt="",
        data_ddt="2026-01-11", totale_dichiarato=20.0, imponibile=20.0, iva_importo=4.4, totale_ivato=24.4,
        righe_in=[{"descrizione": "Riga 2", "quantita": 1, "prezzo_unitario": 20.0}],
    )
    assert doc1 != doc2 and merged2 is False


def test_punto8a_force_send_solo_su_scartato_locale(isolated_env) -> None:
    """force_send_filtered_job deve rifiutare job che non sono SCARTATO_LOCALE."""
    item = ScreeningResult(
        filename="test.pdf", source_channel="UPLOAD", file_sha256="6" * 64, size_mb=0.01,
        total_pages=1, text_pages=1, is_valid=True, is_duplicate=False, duplicate_doc_id=None,
        duplicate_source="", is_scanned=False, is_relevant=True, needs_ai=True, skip_to_review=False,
        tipo_locale="DA_REVISIONARE", doc_date_local="2026-01-10", date_source="TEXT", reason="Test",
        extracted_text="DDT", pdf_bytes=_blank_pdf(),
    )
    jid = enqueue_screened_batch({"ordered_ready": [item], "duplicates": [], "invalid": [], "irrelevant": []})["queued_job_ids"][0]
    with db.get_conn() as conn:
        conn.execute("UPDATE job_queue SET status = ? WHERE id = ?", (JOB_STATUS_RUNNING, jid))
    try:
        assert force_send_filtered_job(jid) is None
    except ValueError:
        pass
    with db.get_conn() as conn:
        row = conn.execute("SELECT status FROM job_queue WHERE id = ?", (jid,)).fetchone()
    assert row is not None and row["status"] == JOB_STATUS_RUNNING and JOB_STATUS_FILTERED == "SCARTATO_LOCALE"


def test_punto8b_worker_rerun_applica_opzioni_del_nuovo_lotto(monkeypatch) -> None:
    """Se arriva un nuovo lotto con force_pro=True mentre il worker gira, il rerun deve usarlo."""
    calls: list[bool] = []
    first_started = threading.Event()
    release_first = threading.Event()
    pending_count = {"n": 1}

    def fake_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(bool(kwargs.get("force_pro")))
        if len(calls) == 1:
            first_started.set()
            release_first.wait(timeout=2.0)
        else:
            pending_count["n"] = 0
        return {"processed": 1, "failed": 0, "stopped": False, "document_ids": []}

    monkeypatch.setattr(upload_routes, "process_pending_queue_sync", fake_process)
    monkeypatch.setattr(upload_routes, "get_queue_counts", lambda batch_id=None: {"in_coda": pending_count["n"]})

    assert upload_routes.start_queue_worker_if_needed(force_pro=False) is True
    assert first_started.wait(timeout=2.0)
    assert upload_routes.start_queue_worker_if_needed(force_pro=True) is False
    release_first.set()
    deadline = time.time() + 3.0
    while upload_routes.is_queue_worker_running() and time.time() < deadline:
        time.sleep(0.02)
    assert calls == [False, True]


def test_punto9a_put_rules_valida_campi_e_collisione_hash(isolated_env) -> None:
    """PUT /api/rules/{id} deve rifiutare ambiti/azioni/pattern invalidi e collisioni di rule_hash."""
    client, _tmp = isolated_env
    headers = {"X-Local-Token": LOCAL_SESSION_TOKEN}
    r1 = rules_engine.create_rule({"nome": "R1", "pattern_match": "ALFA", "azione_tipo": "SET_TIPO_DOCUMENTO", "azione_valore": "DDT"})
    r2 = rules_engine.create_rule({"nome": "R2", "pattern_match": "BETA", "azione_tipo": "SET_TIPO_DOCUMENTO", "azione_valore": "FATTURA"})

    bad = client.put(f"/api/rules/{r2['id']}", headers=headers, json={"ambito": "INVALIDO", "azione_tipo": "EVAL_CODICE", "pattern_match": ""})
    assert bad.status_code in (400, 422)

    dup = client.put(f"/api/rules/{r2['id']}", headers=headers, json={"pattern_match": r1["pattern_match"], "azione_tipo": r1["azione_tipo"], "azione_valore": r1["azione_valore"]})
    assert dup.status_code in (400, 409)


def test_punto9b_db_reset_bloccato_se_worker_attivo(isolated_env, monkeypatch) -> None:
    """POST /api/db/reset non deve azzerare il DB mentre il worker coda è in esecuzione."""
    client, tmp_path = isolated_env
    doc_id, _, _ = _save_doc(tmp_path, "keep.pdf", "7", fornitore="Keep SRL", numero_ddt="KEEP-1")
    monkeypatch.setattr(upload_routes, "is_queue_worker_running", lambda: True)
    resp = client.post("/api/db/reset", headers={"X-Local-Token": LOCAL_SESSION_TOKEN}, json={"confirm": True})
    assert resp.status_code == 409
    assert db.get_document_detail(doc_id) is not None


def test_punto10_add_company_alias_non_promuove_ddt_cieco_o_vuoto_a_ok(isolated_env) -> None:
    """Aggiungere un alias aziendale non deve promuovere a OK un DDT CIECO o un DDT senza righe."""
    client, tmp_path = isolated_env
    db.set_company_profile("Alfa Costruzioni SRL", "01234567890", "")
    headers = {"X-Local-Token": LOCAL_SESSION_TOKEN}

    blind_id, st_blind, _ = _save_doc(
        tmp_path, "blind.pdf", "8", fornitore="Grossista SRL", destinatario_nome="Filiale Beta",
        numero_ddt="BLIND-1", totale_dichiarato=None, imponibile=None, iva_importo=None, totale_ivato=None,
        ddt_cieco=True, righe_in=[{"descrizione": "Cavo senza prezzo", "quantita": 5, "prezzo_unitario": 0.0}],
    )
    empty_id, st_empty, _ = _save_doc(
        tmp_path, "empty.pdf", "9", fornitore="Grossista SRL", destinatario_nome="Filiale Beta",
        numero_ddt="EMPTY-1", totale_dichiarato=None, imponibile=None, iva_importo=None, totale_ivato=None,
        ddt_cieco=False, righe_in=[],
    )
    assert st_blind == "DA_REVISIONARE" and st_empty == "DA_REVISIONARE"

    r1 = client.post("/api/settings/company/add-alias", headers=headers, json={"alias": "Filiale Beta", "doc_id": blind_id})
    r2 = client.post("/api/settings/company/add-alias", headers=headers, json={"alias": "Filiale Beta", "doc_id": empty_id})
    assert r1.status_code == 200 and r1.json()["document"]["stato"] != "OK"
    assert r2.status_code == 200 and r2.json()["document"]["stato"] == "DA_REVISIONARE"
