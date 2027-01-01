"""Test di accettazione del revisore esterno — Frontend, UI, Accessibilità e Sicurezza client-side.

Autore: RUOLO REVISORE (chat separata, Gemini Helium High), 2027-01-01.
Riferimento: docs/revisioni/ricevuta_frontend_ui_2027-01-01.md
Regola: chi sviluppa implementa finché questi test sono verdi SENZA modificarli; se ritiene un test
errato si ferma e chiede all'utente.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
FRONTEND_DIR = ROOT / "frontend"
JS_DIR = FRONTEND_DIR / "js"
VIEWS_DIR = JS_DIR / "views"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _extract_brace_block(text: str, start_idx: int) -> str:
    """Estrae un blocco delimitato da graffe bilanciate a partire dalla prima '{' >= start_idx."""
    open_idx = text.find("{", start_idx)
    assert open_idx != -1, f"Graffa di apertura non trovata dopo posizione {start_idx}"
    depth = 0
    in_str: str | None = None
    escaped = False
    for idx in range(open_idx, len(text)):
        ch = text[idx]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ("'", '"', "`"):
            in_str = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_idx : idx + 1]
    raise AssertionError(f"Graffa di chiusura non trovata dopo posizione {open_idx}")


def _extract_handler_body(text: str, marker: str) -> str:
    idx = text.find(marker)
    assert idx != -1, f"Marcatore non trovato: {marker}"
    return _extract_brace_block(text, idx)


def _has_error_guard(body: str) -> bool:
    return ("try {" in body and "catch" in body) or ("withBusy(" in body)


def _css_classes_defined() -> set[str]:
    css_text = _read(FRONTEND_DIR / "css" / "theme.css") + "\n" + _read(FRONTEND_DIR / "css" / "layout.css")
    return set(re.findall(r"\.([a-zA-Z_][a-zA-Z0-9_-]*)", css_text))


def test_punto1_modale_versioni_usa_classi_css_esistenti() -> None:
    """openVersionsModal() deve usare solo classi modale realmente definite nei fogli CSS."""
    src = _read(VIEWS_DIR / "document_detail_view.js")
    body = _extract_handler_body(src, "function openVersionsModal(")
    css_classes = _css_classes_defined()

    used_modal_classes = set(re.findall(r'className\s*=\s*["\'](modal-[^"\']+)["\']', body))
    used_modal_classes.update(re.findall(r'class\s*=\s*["\'][^"\']*\b(modal-[a-zA-Z0-9_-]+)', body))

    assert used_modal_classes, "openVersionsModal() deve applicare classi CSS di modale"
    missing = sorted(c for c in used_modal_classes if c not in css_classes)
    assert not missing, f"Classi CSS usate da openVersionsModal() ma assenti in theme.css/layout.css: {missing}"


def test_punto2_draft_store_ripulisce_stringhe_json_e_chiavi_italiane() -> None:
    """saveDraft() deve rimuovere campi sensibili anche se payload è stringa JSON o ha chiavi italiane."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js non disponibile in questo ambiente per testare draft_store.js")

    draft_url = (JS_DIR / "draft_store.js").resolve().as_uri()
    script = f"""
const store = new Map();
globalThis.localStorage = {{
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
}};
const {{ saveDraft, loadDraft }} = await import({json.dumps(draft_url)});

const objPayload = {{
  fornitore: "Rossi SRL",
  api_key: "AIza-fake-123",
  passphrase: "segreta-super-lunga",
  chiave_api: "chiave-ita-123",
  recovery_key: "ABCD-EFGH-1234",
  codice_recupero: "REC-9999",
  nested: {{
    descrizione: "Cavo",
    secret_value: "s3cr3t",
    chiave_privata: "priv",
  }},
}};

saveDraft("test_obj", 1, objPayload, "2027-01-01");
const savedObjRaw = localStorage.getItem("archivio_draft:test_obj:1");

saveDraft("test_str", 2, JSON.stringify(objPayload), "2027-01-01");
const savedStrRaw = localStorage.getItem("archivio_draft:test_str:2");
const loadedStr = loadDraft("test_str", 2);

console.log(JSON.stringify({{ savedObjRaw, savedStrRaw, loadedStr }}));
"""
    proc = subprocess.run([node, "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    result = json.loads(proc.stdout.strip())

    forbidden_values = [
        "AIza-fake-123",
        "segreta-super-lunga",
        "chiave-ita-123",
        "ABCD-EFGH-1234",
        "REC-9999",
        "s3cr3t",
        "priv",
    ]
    for secret in forbidden_values:
        assert secret not in (result["savedObjRaw"] or ""), f"Segreto salvato in bozza oggetto: {secret}"
        assert secret not in (result["savedStrRaw"] or ""), f"Segreto salvato in bozza stringa JSON: {secret}"

    assert "Rossi SRL" in (result["savedObjRaw"] or ""), "I campi non sensibili vanno preservati (oggetto)"
    assert "Rossi SRL" in (result["savedStrRaw"] or ""), "I campi non sensibili vanno preservati (stringa JSON)"
    assert isinstance(result["loadedStr"]["payload"], str), "La bozza salvata come stringa JSON deve restare stringa al caricamento"


def test_punto3_azioni_distruttive_e_caricamenti_gestiscono_errori() -> None:
    """I handler distruttivi e i loader tabella non devono lasciare errori HTTP senza try/catch o withBusy."""
    checks = [
        (VIEWS_DIR / "trash_view.js", 'document.getElementById("btnEmptyTrash")?.addEventListener("click"'),
        (VIEWS_DIR / "trash_view.js", "export async function loadTrashTable("),
        (VIEWS_DIR / "trash_view.js", 'tb.querySelectorAll("[data-purge-id]")'),
        (VIEWS_DIR / "rules_templates_view.js", "export async function loadTemplatesTable("),
        (VIEWS_DIR / "rules_templates_view.js", 'tb.querySelectorAll("[data-del-tpl]")'),
        (VIEWS_DIR / "rules_templates_view.js", "async function openRuleVersionsPanel("),
        (VIEWS_DIR / "rules_templates_view.js", "export async function loadRulesTable("),
        (VIEWS_DIR / "rules_templates_view.js", 'tb.querySelectorAll("[data-del-rule]")'),
        (VIEWS_DIR / "document_detail_view.js", 'overlay.querySelectorAll("[data-snap-restore-id]")'),
        (VIEWS_DIR / "document_detail_view.js", 'document.getElementById("btnRestoreXmlOriginal")?.addEventListener("click"'),
        (VIEWS_DIR / "document_detail_view.js", 'document.getElementById("btnDeleteDoc")?.addEventListener("click"'),
        (VIEWS_DIR / "settings_view.js", "async function loadLogsTable("),
        (JS_DIR / "app.js", 'document.getElementById("btnShutdown")?.addEventListener("click"'),
    ]
    missing = []
    for path, marker in checks:
        body = _extract_handler_body(_read(path), marker)
        if not _has_error_guard(body):
            missing.append(f"{path.relative_to(ROOT)} :: {marker}")
    assert not missing, "Handler o caricamenti privi di try/catch o withBusy:\n" + "\n".join(missing)


def test_punto4_ctrl_enter_coerente_con_blocca_e_help_modal_aggiornato() -> None:
    """Ctrl+Enter deve chiedere conferma se isDirty (come btnSaveAndLock) e helpModal deve rispecchiare il bottone."""
    detail_src = _read(VIEWS_DIR / "document_detail_view.js")
    ctrl_enter_block = _extract_handler_body(detail_src, 'if ((e.ctrlKey || e.metaKey) && e.key === "Enter")')
    uses_same_guard = (
        "btnSaveAndLock" in ctrl_enter_block
        or ("isDirty" in ctrl_enter_block and "showConfirm" in ctrl_enter_block)
    )
    assert uses_same_guard, (
        "Ctrl+Enter deve passare dallo stesso controllo/conferma di btnSaveAndLock quando isDirty è true"
    )

    help_html = _read(FRONTEND_DIR / "index.html")
    assert "Salva e chiudi" not in help_html, (
        "helpModal in frontend/index.html cita ancora 'Salva e chiudi' invece della dicitura attuale 'Blocca'"
    )


def test_punto6_toast_supporta_livello_e_show_confirm_gestisce_sovrapposizione() -> None:
    """toast() deve accettare un 2° parametro di livello e showConfirm() non deve lasciare promise appese."""
    ui_src = _read(JS_DIR / "ui_helpers.js")

    m_toast = re.search(r"export function toast\(([^)]*)\)", ui_src)
    assert m_toast, "Funzione toast() non trovata in ui_helpers.js"
    params = [p.strip() for p in m_toast.group(1).split(",") if p.strip()]
    assert len(params) >= 2, "toast() viene chiamato con un 2° argomento ('warn'/'err') ma accetta solo msg"

    confirm_body = _extract_handler_body(ui_src, "export function showConfirm(")
    assert "confirmResolver(" in confirm_body or "confirmQueue" in confirm_body, (
        "showConfirm() sovrascrive confirmResolver se invocato due volte senza risolvere la chiamata precedente"
    )


def test_punto8_beforeunload_ingresso_non_resta_attivo_su_altre_rotte() -> None:
    """La guardia beforeunload del precontrollo Ingresso non deve scattare se l'utente è su un'altra pagina."""
    inbox_src = _read(VIEWS_DIR / "inbox_view.js")
    unload_body = _extract_handler_body(inbox_src, 'window.addEventListener("beforeunload"')
    checks_route = ("pathname" in unload_body and "/ingresso" in unload_body) or "pendingFiles = []" in inbox_src.split(
        "Precontrollo non inviato"
    )[1][:400]
    assert checks_route, (
        "beforeunload in inbox_view.js deve verificare di essere su /ingresso oppure azzerare il precontrollo uscendo"
    )


def _has_accessible_label(html_src: str, elem_id: str) -> bool:
    if re.search(rf'<label\b[^>]*\bfor\s*=\s*["\']{re.escape(elem_id)}["\']', html_src, re.IGNORECASE):
        return True
    tag_match = re.search(
        rf'<(?:input|select|textarea)\b[^>]*\bid\s*=\s*["\']{re.escape(elem_id)}["\'][^>]*>',
        html_src,
        re.IGNORECASE | re.DOTALL,
    )
    if not tag_match:
        return False
    return bool(re.search(r'\baria-label\s*=\s*["\'][^"\']+["\']', tag_match.group(0), re.IGNORECASE))


def test_punto9_controlli_principali_hanno_label_for_o_aria_label() -> None:
    """I controlli di filtro, modali e chiavi devono avere <label for> o aria-label espliciti."""
    targets = {
        VIEWS_DIR / "documents_view.js": ["fSearch", "fAnno", "fMese", "fTipo", "fStato"],
        VIEWS_DIR / "reconcile_view.js": ["recAnno", "recMese"],
        VIEWS_DIR / "document_detail_panels.js": [
            "ptKey",
            "ptLabel",
            "ptTipo",
            "ptVar",
            "ptArea",
            "ptParole",
            "ptInstr",
            "mergeSearchInput",
        ],
        VIEWS_DIR / "rules_templates_view.js": ["tplSearchInput", "rChatMsg"],
        VIEWS_DIR / "settings_view.js": ["sApiKey", "sSyncFolder", "logFilterModulo", "logFilterQuery"],
        VIEWS_DIR / "sync_encrypted_templates.js": ["encUnlockSecret"],
    }
    missing = []
    for path, ids in targets.items():
        src = _read(path)
        for elem_id in ids:
            if not _has_accessible_label(src, elem_id):
                missing.append(f"{path.relative_to(ROOT)} :: #{elem_id}")
    assert not missing, "Controlli privi di <label for> o aria-label:\n" + "\n".join(missing)
