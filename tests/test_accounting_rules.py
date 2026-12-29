"""Test automatici locali per V01-01 (storage/migrazioni/archivio) e V01-02 (Regole inviolabili 1–4, regole, Smart Merge)."""

import io
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from backend.config import DataPaths, get_paths, set_paths
from backend.domain.accounting import (
    compute_squaring,
    is_within_squaring_tolerance,
    parse_price_and_multiplier,
    parse_sconti_cascata,
    recalc_lines_and_total,
)
from backend.domain.rules_engine import (
    apply_rules_to_text,
    create_rule,
    get_rule_versions,
    rollback_rule,
    update_rule,
)
from backend.domain.smart_merge import save_extracted_document
from backend.domain.validators import (
    enforce_no_blind_ddt_classification,
    normalize_tipo_doc,
    sanitize_codice_bobina,
)
from backend.storage.database import get_conn, get_document_detail, init_db, list_templates
from backend.storage.file_archive import archive_document_file, resolve_archived_path
from backend.storage.migrations.runner import get_applied_migrations
from backend.version import APP_VERSION, SCHEMA_VERSION


def _make_blank_pdf_bytes(num_pages: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class TestV01StorageAndDomain(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_paths = get_paths()
        self._tmp = tempfile.TemporaryDirectory(prefix="archivio_v01_test_")
        self.tmp_root = Path(self._tmp.name)
        set_paths(DataPaths.from_root(self.tmp_root))

    def tearDown(self) -> None:
        set_paths(self._orig_paths)
        self._tmp.cleanup()

    def test_version_and_idempotent_migrations_with_backup(self) -> None:
        self.assertRegex(APP_VERSION, r"^\d+\.\d+\.\d+$")
        self.assertGreaterEqual(SCHEMA_VERSION, 3)

        executed_first = init_db()
        self.assertEqual(
            executed_first,
            [
                "001_initial_schema",
                "002_job_queue",
                "003_v011_schema",
                "004_fix_regole_versioni_fk",
                "005_v012_schema",
                "006_v013_ddt_key_partial_unique",
            ],
        )

        # Seconda esecuzione idempotente
        executed_second = init_db()
        self.assertEqual(executed_second, [])

        with get_conn() as conn:
            ic = conn.execute("PRAGMA integrity_check;").fetchall()
            fk = conn.execute("PRAGMA foreign_key_check;").fetchall()
            jm = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            applied = get_applied_migrations(conn)

        self.assertEqual([tuple(r) for r in ic], [("ok",)])
        self.assertEqual(fk, [])
        self.assertEqual(str(jm).lower(), "wal")
        self.assertEqual(applied, [1, 2, 3, 4, 5, 6])
        self.assertTrue(any(t["fornitore_key"] == "COMOLI" for t in list_templates(only_approved=True)))

        # Simulazione DB esistente con migrazione pendente -> deve creare backup preventivo
        with get_conn() as conn:
            conn.execute("DELETE FROM schema_migrations WHERE version = 2")
        executed_upgrade = init_db()
        self.assertEqual(executed_upgrade, ["002_job_queue"])
        backups = list(get_paths().backup_dir.glob("archivio_documenti_pre_migration_*.db"))
        self.assertGreaterEqual(len(backups), 1)

    def test_file_archive_and_path_traversal_guard(self) -> None:
        init_db()
        src = self.tmp_root / "sample.pdf"
        src.write_bytes(_make_blank_pdf_bytes(1))
        archived = archive_document_file(src, "Comoli Ferrari S.p.A.", "26PR001", 2026, 12, "DDT")
        self.assertTrue(archived.exists())
        self.assertIsNotNone(resolve_archived_path(str(archived)))

        outside = self.tmp_root / "outside_secret.pdf"
        outside.write_bytes(_make_blank_pdf_bytes(1))
        self.assertIsNone(resolve_archived_path(str(outside)))
        self.assertIsNone(resolve_archived_path("../../outside_secret.pdf"))

    def test_regola_1_prezzo_moltiplicatore_e_sconti(self) -> None:
        p, m = parse_price_and_multiplier("2374,2857/1000,0", None)
        self.assertAlmostEqual(p, 2374.2857, places=4)
        self.assertAlmostEqual(m, 0.001, places=6)

        p2, m2 = parse_price_and_multiplier(12.5, 100)
        self.assertAlmostEqual(p2, 12.5)
        self.assertAlmostEqual(m2, 0.01)

        self.assertAlmostEqual(parse_sconti_cascata("20+10"), 0.72, places=6)

        righe, tot = recalc_lines_and_total(
            [
                # Sconto vuoto e trattino -> '0'
                {"codice_articolo": "A1", "quantita": 2, "prezzo_unitario": 10.0, "sconti": "-"},
                # Divisore 1000 finito in sconti -> azzerato a '0'
                {
                    "codice_articolo": "A2",
                    "quantita": 100,
                    "moltiplicatore": 1000,
                    "prezzo_unitario": 500.0,
                    "sconti": "1000",
                    "importo_dichiarato": 50.0,
                },
                # Aliquota IVA 22 finita in sconti senza evidenza di sconto reale -> azzerata a '0'
                {
                    "codice_articolo": "A3",
                    "quantita": 1,
                    "prezzo_unitario": 100.0,
                    "sconti": "22",
                    "aliquota_iva": 22.0,
                    "importo_dichiarato": 100.0,
                },
                # Sconto reale 22% confermato dall'importo dichiarato -> mantenuto!
                {
                    "codice_articolo": "A4",
                    "quantita": 1,
                    "prezzo_unitario": 100.0,
                    "sconti": "22",
                    "aliquota_iva": 22.0,
                    "importo_dichiarato": 78.0,
                },
            ]
        )
        self.assertEqual(righe[0]["sconti"], "0")
        self.assertEqual(righe[1]["sconti"], "0")
        self.assertAlmostEqual(righe[1]["moltiplicatore"], 0.001)
        self.assertEqual(righe[2]["sconti"], "0")
        self.assertEqual(righe[3]["sconti"], "22")
        self.assertAlmostEqual(tot, 248.0, places=2)

    def test_regola_2_codice_bobina_numerico_e_univoco(self) -> None:
        self.assertEqual(sanitize_codice_bobina("123456")[0], "123456")
        self.assertEqual(sanitize_codice_bobina("AB12345")[0], "")
        self.assertEqual(sanitize_codice_bobina("PL-9988")[0], "")
        self.assertEqual(sanitize_codice_bobina("BOB123")[0], "")

        righe, _ = recalc_lines_and_total(
            [
                {"codice_articolo": "C1", "codice_bobina": "987654", "quantita": 10, "prezzo_unitario": 1.0},
                {"codice_articolo": "C2", "codice_bobina": "AB12345", "quantita": 10, "prezzo_unitario": 1.0},
                {"codice_articolo": "C3", "codice_bobina": "987654", "quantita": 5, "prezzo_unitario": 1.0},
            ]
        )
        self.assertEqual(righe[0]["codice_bobina"], "987654")
        self.assertEqual(righe[1]["codice_bobina"], "")
        self.assertIn("Regola 2", righe[1]["note"])
        self.assertEqual(righe[2]["codice_bobina"], "")
        self.assertIn("duplicato", righe[2]["note"])

    def test_regola_3_squadratura_e_precedenza_imponibile(self) -> None:
        ref, squad = compute_squaring(imponibile=100.0, totale_dichiarato=122.0, totale_calcolato=100.04)
        self.assertEqual(ref, 100.0)
        self.assertEqual(squad, 0.04)
        self.assertTrue(is_within_squaring_tolerance(squad))

        _, squad_over = compute_squaring(imponibile=100.0, totale_dichiarato=122.0, totale_calcolato=100.06)
        self.assertEqual(squad_over, 0.06)
        self.assertFalse(is_within_squaring_tolerance(squad_over))

    def test_regola_4_nessun_fallback_automatico_ddt(self) -> None:
        self.assertEqual(normalize_tipo_doc(""), "DA_REVISIONARE")
        self.assertEqual(normalize_tipo_doc(None), "DA_REVISIONARE")
        self.assertEqual(normalize_tipo_doc("DOCUMENTO_GENERICO"), "DA_REVISIONARE")
        self.assertEqual(normalize_tipo_doc("Documento di Trasporto"), "DDT")

        tipo_no_trasp, reason = enforce_no_blind_ddt_classification("DDT", "Preventivo materiale elettrico")
        self.assertEqual(tipo_no_trasp, "DA_REVISIONARE")
        self.assertIsNotNone(reason)

        tipo_ok, reason_ok = enforce_no_blind_ddt_classification("DDT", "Documento di Trasporto n. 55 causale vendita")
        self.assertEqual(tipo_ok, "DDT")
        self.assertIsNone(reason_ok)

        rule_res = apply_rules_to_text("Testo senza regole e senza riferimenti", rules=[])
        self.assertEqual(rule_res["tipo_documento"], "DA_REVISIONARE")

    def test_rules_versioning_rollback_and_smart_merge(self) -> None:
        init_db()
        r1 = create_rule(
            {
                "nome": "Regola Conto Visione",
                "pattern_match": "CONTO VISIONE",
                "azione_tipo": "SET_TIPO_DOCUMENTO",
                "azione_valore": "CONTO_VISIONE",
            },
            motivo="Creazione test",
        )
        r2 = update_rule(r1["id"], {"azione_valore": "OFFERTA"}, motivo="Cambio temporaneo")
        self.assertEqual(r2["azione_valore"], "OFFERTA")
        versions = get_rule_versions(r1["id"])
        self.assertEqual(len(versions), 2)
        oldest_ver_id = versions[-1]["id"]
        restored = rollback_rule(r1["id"], oldest_ver_id)
        self.assertEqual(restored["azione_valore"], "CONTO_VISIONE")

        # Smart Merge su due pagine dello stesso DDT + merge PDF
        src1 = self.tmp_root / "p1.pdf"
        src2 = self.tmp_root / "p2.pdf"
        src1.write_bytes(_make_blank_pdf_bytes(1))
        src2.write_bytes(_make_blank_pdf_bytes(2))
        arch1 = archive_document_file(src1, "FORNITORE TEST", "DDT-10", 2026, 12, "DDT")
        arch2 = archive_document_file(src2, "FORNITORE TEST", "DDT-10", 2026, 12, "DDT")

        doc_id, stato1, merged1 = save_extracted_document(
            fornitore="FORNITORE TEST SRL",
            destinatario_nome="CLIENTE",
            destinatario_piva="",
            tipo_documento="DDT",
            numero_ddt="DDT-10",
            data_ddt="10/12/2026",
            pdf_path=str(arch1),
            pdf_sha256="sha1",
            totale_dichiarato=183.0,
            imponibile=150.0,
            iva_importo=33.0,
            totale_ivato=183.0,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="TEST",
            righe_in=[{"codice_articolo": "A1", "descrizione": "Cavo", "quantita": 10, "prezzo_unitario": 10.0}],
            extracted_text="Documento di Trasporto n. DDT-10",
        )
        self.assertEqual(stato1, "SQUADRATURA")
        self.assertFalse(merged1)

        doc_id2, stato2, merged2 = save_extracted_document(
            fornitore="FORNITORE TEST SRL",
            destinatario_nome="CLIENTE",
            destinatario_piva="",
            tipo_documento="DDT",
            numero_ddt="DDT-10",
            data_ddt="10/12/2026",
            pdf_path=str(arch2),
            pdf_sha256="sha2",
            totale_dichiarato=183.0,
            imponibile=150.0,
            iva_importo=33.0,
            totale_ivato=183.0,
            data_scadenza=None,
            riferimenti_ddt=None,
            ddt_cieco=False,
            modello_ai="TEST",
            righe_in=[
                {"codice_articolo": "A1", "descrizione": "Cavo", "quantita": 10, "prezzo_unitario": 10.0},
                {"codice_articolo": "A2", "descrizione": "Tubo", "quantita": 5, "prezzo_unitario": 10.0},
            ],
            extracted_text="Documento di Trasporto n. DDT-10",
        )
        self.assertEqual(doc_id, doc_id2)
        self.assertTrue(merged2)
        self.assertEqual(stato2, "OK")
        detail = get_document_detail(doc_id)
        self.assertEqual(len(detail["righe"]), 2)
        self.assertAlmostEqual(detail["totale_calcolato"], 150.0, places=2)
        merged_pdf = resolve_archived_path(detail["pdf_path"])
        self.assertIsNotNone(merged_pdf)
        self.assertEqual(len(PdfReader(str(merged_pdf)).pages), 3)

    def test_regressione_reale_moltiplicatore_prescalato_sconti_negativi_e_iva_null(self) -> None:
        # 1) Bug reale #35 Pancani: prezzo_netto gia' diviso per /1000 -> NON sovrascrivere molt a 1.0!
        righe_p, tot_p = recalc_lines_and_total(
            [
                {
                    "descrizione": "Cavo FG16OR16",
                    "quantita": 15.0,
                    "moltiplicatore": 0.001,
                    "prezzo_unitario": 8847.36,
                    "prezzo_netto": 8.84736,
                    "sconti": "0",
                    "importo_dichiarato": 132.71,
                }
            ]
        )
        self.assertAlmostEqual(righe_p[0]["moltiplicatore"], 0.001, places=6)
        self.assertAlmostEqual(tot_p, 132.71, places=2)

        # 2) Bug reale #28 Ferramenta Pistoiese: sconti formato "-30,00 -10,00" e "30/10"
        self.assertAlmostEqual(parse_sconti_cascata("-30,00 -10,00"), 0.63, places=6)
        self.assertAlmostEqual(parse_sconti_cascata("30/10"), 0.63, places=6)
        righe_f, tot_f = recalc_lines_and_total(
            [
                {
                    "descrizione": "Materiale ferramenta",
                    "quantita": 1.0,
                    "moltiplicatore": 1.0,
                    "prezzo_unitario": 75.25,
                    "prezzo_netto": 75.25,
                    "sconti": "-30,00 -10,00",
                    "importo_dichiarato": 47.41,
                }
            ]
        )
        self.assertAlmostEqual(tot_f, 47.41, places=2)

        # 3) Bug reale #57/#58 Comoli: sconti="22,00" (con aliquota_iva=None) e sconti="100,00" (da /100,00)
        righe_c, tot_c = recalc_lines_and_total(
            [
                {
                    "descrizione": "Articolo Comoli IVA in sconti",
                    "quantita": 1.0,
                    "moltiplicatore": 1.0,
                    "prezzo_unitario": 105.21,
                    "prezzo_netto": 105.21,
                    "sconti": "22,00",
                    "aliquota_iva": None,
                    "importo_dichiarato": 105.21,
                },
                {
                    "descrizione": "Articolo Comoli /100,00 in sconti",
                    "quantita": 30.0,
                    "moltiplicatore": 0.01,
                    "prezzo_unitario": 70.6333,
                    "sconti": "100,00",
                    "importo_dichiarato": 21.19,
                },
            ]
        )
        self.assertEqual(righe_c[0]["sconti"], "0")
        self.assertEqual(righe_c[1]["sconti"], "0")
        self.assertAlmostEqual(righe_c[1]["importo_calcolato"], 21.19, places=2)
        self.assertAlmostEqual(tot_c, 126.40, places=2)

    def test_regressione_reale_regola4_ocr_ddt_vs_ambiguo(self) -> None:
        # DDT reali Pancani con spazi OCR o "BOLLA VENDITA" / "PORTO FRANCO" restano DDT
        t1, r1 = enforce_no_blind_ddt_classification("DDT", "PANCANI S.R.L. BOLLA VENDITA 26/08858 PORTO FRANCO")
        self.assertEqual(t1, "DDT")
        self.assertIsNone(r1)
        t2, r2 = enforce_no_blind_ddt_classification("DDT", "D. D. T. n. 26/08858 del 05/10/2026")
        self.assertEqual(t2, "DDT")
        self.assertIsNone(r2)
        # Documento realmente ambiguo senza trasporto DEVE restare DA_REVISIONARE
        t3, r3 = enforce_no_blind_ddt_classification("DDT", "Riepilogo materiali forniti numero 445")
        self.assertEqual(t3, "DA_REVISIONARE")
        self.assertIsNotNone(r3)


if __name__ == "__main__":
    unittest.main()
