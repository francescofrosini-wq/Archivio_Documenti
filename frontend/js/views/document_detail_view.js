/* Vista Dettaglio Documento — Variante 4 + Barra Compatta/Lucchetto Variante 3, PDF.js e Undo Liv. 1/2 (V012-03..06) */

import { apiDelete, apiJson, apiPostJson, apiPutJson } from "../api.js";
import {
  clearDraft,
  createDraftDebouncer,
  formatDraftTime,
  isDraftStale,
  loadDraft,
  saveDraft,
} from "../draft_store.js";
import {
  applyTextCase,
  formatLocalDate,
  formatLocalEuro,
  formatLocalNumber,
  parseLocalNumber,
  roundHalfUp,
} from "../formatters.js";
import { mountPdfViewer, reloadPdfViewer, unmountPdfViewer } from "../pdf_viewer.js";
import { getTabState, setTabState } from "../router.js";
import {
  copyText,
  esc,
  getShortcutProfile,
  openReportModal,
  showConfirm,
  statusBadgeClass,
  toast,
  updateActivityBanner,
  withBusy,
} from "../ui_helpers.js";
import { broadcastEvent } from "../window_sync.js";
import { openMergeOrphanPanel, renderTemplateProposalEditor } from "./document_detail_panels.js";

let activeDoc = null;
let activeNeighbors = {};
let activeSnapshots = [];
let keyHandlerBound = null;
let clickOutsideBound = null;
let beforeUnloadBound = null;
let isLocked = false;
let isEditingUnlocked = false;
let isDirty = false;
let showBobinaCol = false;
let baselineFormState = null;

const MAX_UNDO_STEPS = 200;
const UNDO_DEBOUNCE_MS = 500;
let undoStack = [];
let redoStack = [];
let lastCommittedFormState = null;
let undoDebounceTimer = null;

const docDraftDebouncer = createDraftDebouncer(() => {
  if (!activeDoc || isReadOnlyMode() || !isDirty) return;
  saveDraft("doc", activeDoc.id, snapshotCurrentForm(), activeDoc.updated_at || "");
}, 2000);

function friendlySnapshotAction(azione) {
  const up = String(azione || "").toUpperCase();
  if (up === "ORIGINALE_XML") return "Originale XML importato";
  if (up === "SALVA") return "Prima del salvataggio";
  if (up === "PRE_UNISCI") return "Prima dell'unione";
  if (up === "PRE_RIELABORA") return "Prima della rielaborazione";
  return up || "Versione salvata";
}

function isXmlDocModified(doc, snapshots) {
  if (!isFatturaPaDoc(doc)) return false;
  if (doc?.has_original_xml_snapshot && typeof doc.xml_modified_from_original === "boolean") {
    return doc.xml_modified_from_original;
  }
  return (snapshots || []).some((s) => String(s.azione || "").toUpperCase() === "SALVA");
}

function syncXmlBannerVisibility() {
  const banner = document.getElementById("xmlModifiedBanner");
  if (!banner) return;
  banner.classList.toggle("hidden", !isXmlDocModified(activeDoc, activeSnapshots));
}

function openVersionsModal(docId, reloadDetail) {
  document.getElementById("versionsModalOverlay")?.remove();
  const overlay = document.createElement("div");
  overlay.id = "versionsModalOverlay";
  overlay.className = "modal-overlay";
  const rowsHtml = (activeSnapshots || []).map((s) => {
    const isOrig = String(s.azione || "").toUpperCase() === "ORIGINALE_XML";
    const dt = s.created_at ? formatLocalDate(s.created_at) : "";
    const label = friendlySnapshotAction(s.azione);
    return `
      <div class="inline-row" style="justify-content:space-between;padding:8px 10px;border:1px solid var(--border);border-radius:6px;margin-bottom:6px;gap:8px;flex-wrap:wrap;">
        <div>
          <strong>${isOrig ? "🧾 " : "↩ "}${esc(label)}</strong>
          ${dt ? `<div class="hint">${esc(dt)}</div>` : ""}
        </div>
        <button type="button" class="sm ${isOrig ? "primary" : ""}" data-snap-restore-id="${s.id}" ${isReadOnlyMode() ? "disabled" : ""}>Ripristina</button>
      </div>
    `;
  }).join("") || `<p class="hint">Nessuna versione salvata disponibile.</p>`;

  overlay.innerHTML = `
    <div class="modal-card" style="max-width:480px;width:92%;">
      <div class="inline-row" style="justify-content:space-between;margin-bottom:10px;">
        <h3 style="margin:0;">↩ Versioni salvate (#${esc(docId)})</h3>
        <button type="button" class="sm icon-btn" id="btnCloseVersionsModal" aria-label="Chiudi">✕</button>
      </div>
      <div style="max-height:320px;overflow-y:auto;">${rowsHtml}</div>
      ${isReadOnlyMode() ? `<p class="hint" style="margin:8px 0 0;">Documento bloccato: sbloccalo prima di ripristinare una versione.</p>` : ""}
    </div>
  `;
  document.body.appendChild(overlay);
  const close = () => overlay.remove();
  overlay.querySelector("#btnCloseVersionsModal")?.addEventListener("click", close);
  overlay.addEventListener("click", (e) => {
    if (e.target === overlay) close();
  });
  overlay.querySelectorAll("[data-snap-restore-id]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const snapId = Number(btn.dataset.snapRestoreId);
      const ok = await showConfirm("Ripristina versione", "Ripristinare questa versione salvata? I campi attuali non salvati verranno sostituiti.");
      if (!ok) return;
      await apiPostJson(`/api/documents/${docId}/restore-snapshot`, { snapshot_id: snapId });
      if (activeDoc) clearDraft("doc", activeDoc.id);
      close();
      toast("Versione ripristinata ↩");
      broadcastEvent("DOC_UPDATED", { id: docId });
      await reloadDetail();
    });
  });
}
let isApplyingSnapshot = false;

const SVG_UNDO_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/></svg>`;
const SVG_REDO_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/></svg>`;

function clearUndoDebounce() {
  if (undoDebounceTimer) {
    clearTimeout(undoDebounceTimer);
    undoDebounceTimer = null;
  }
}

function resetUndoHistory(initialState) {
  clearUndoDebounce();
  undoStack = [];
  redoStack = [];
  lastCommittedFormState = initialState;
  updateUndoButtons();
}

function updateUndoButtons() {
  const undoBtn = document.getElementById("btnUndoLocal");
  const redoBtn = document.getElementById("btnRedoLocal");
  const ro = isReadOnlyMode();
  const hasPendingDiff = Boolean(
    !ro && lastCommittedFormState && snapshotCurrentForm() !== lastCommittedFormState
  );
  const undoCount = undoStack.length + (hasPendingDiff ? 1 : 0);
  if (undoBtn) {
    undoBtn.disabled = ro || undoCount === 0;
    undoBtn.title = undoCount > 0
      ? `Annulla ultima modifica (Ctrl+Z) · ${undoCount}/${MAX_UNDO_STEPS}`
      : "Annulla ultima modifica (Ctrl+Z)";
  }
  if (redoBtn) {
    redoBtn.disabled = ro || redoStack.length === 0;
    redoBtn.title = redoStack.length > 0
      ? `Ripristina modifica (Ctrl+Y) · ${redoStack.length}`
      : "Ripristina modifica (Ctrl+Y)";
  }
}

function commitUndoState(immediate = false) {
  if (isApplyingSnapshot || isReadOnlyMode() || !lastCommittedFormState) return;
  const doCommit = () => {
    undoDebounceTimer = null;
    if (isApplyingSnapshot || isReadOnlyMode() || !lastCommittedFormState) return;
    const current = snapshotCurrentForm();
    if (current === lastCommittedFormState) {
      updateUndoButtons();
      return;
    }
    undoStack.push(lastCommittedFormState);
    if (undoStack.length > MAX_UNDO_STEPS) undoStack.shift();
    redoStack = [];
    lastCommittedFormState = current;
    updateUndoButtons();
  };
  clearUndoDebounce();
  if (immediate) doCommit();
  else undoDebounceTimer = setTimeout(doCommit, UNDO_DEBOUNCE_MS);
}

function applyFormSnapshot(snapJson) {
  if (!snapJson) return;
  let data;
  try {
    data = JSON.parse(snapJson);
  } catch {
    return;
  }
  isApplyingSnapshot = true;
  clearUndoDebounce();
  const setVal = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.value = val ?? "";
  };
  setVal("dTipo", data.tipo);
  setVal("dStato", data.stato);
  setVal("dFornitore", data.fornitore);
  setVal("dNumero", data.numero);
  setVal("dData", data.data);
  setVal("dDestNome", data.destNome);
  setVal("dDestPiva", data.destPiva);
  setVal("dImponibile", data.imp);
  setVal("dTotDich", data.dich);
  setVal("dRifDdt", data.rif);
  setVal("dValuta", data.valuta);
  setVal("dAreaFiscale", data.area);
  setVal("dTassoCambio", data.cambio);
  setVal("dControvaloreEur", data.eur);
  setVal("dNotaMano", data.notaMano);
  const pr = document.getElementById("dPagatoRitiro");
  if (pr) pr.checked = Boolean(data.pagatoRitiro);
  const isEur = (data.valuta || "EUR") === "EUR";
  document.getElementById("fxCambioWrap")?.classList.toggle("hidden", isEur);
  document.getElementById("fxEurWrap")?.classList.toggle("hidden", isEur);
  renderRows(Array.isArray(data.righe) ? data.righe : []);
  recalcLive();
  autoResizeNoteTextarea();
  lastCommittedFormState = snapJson;
  isApplyingSnapshot = false;
  updateDirtyIndicator();
}

function performUndo() {
  if (isReadOnlyMode() || !lastCommittedFormState) return;
  clearUndoDebounce();
  const current = snapshotCurrentForm();
  if (current !== lastCommittedFormState) {
    undoStack.push(lastCommittedFormState);
    if (undoStack.length > MAX_UNDO_STEPS) undoStack.shift();
    lastCommittedFormState = current;
  }
  if (!undoStack.length) {
    updateUndoButtons();
    return;
  }
  const prev = undoStack.pop();
  redoStack.push(lastCommittedFormState);
  if (redoStack.length > MAX_UNDO_STEPS) redoStack.shift();
  applyFormSnapshot(prev);
}

function performRedo() {
  if (isReadOnlyMode() || !redoStack.length) return;
  clearUndoDebounce();
  const next = redoStack.pop();
  undoStack.push(lastCommittedFormState);
  if (undoStack.length > MAX_UNDO_STEPS) undoStack.shift();
  applyFormSnapshot(next);
}

function isReadOnlyMode() {
  return isLocked && !isEditingUnlocked;
}

function getPdfPrefs() {
  return getTabState("detail_pdf_prefs", { open: null, pdfLeft: false });
}

function savePdfPrefs(patch) {
  const next = { ...getPdfPrefs(), ...patch };
  setTabState("detail_pdf_prefs", next);
  return next;
}

function snapshotCurrentForm() {
  const elVal = (id) => document.getElementById(id)?.value ?? "";
  return JSON.stringify({
    tipo: elVal("dTipo"),
    stato: elVal("dStato"),
    fornitore: elVal("dFornitore"),
    numero: elVal("dNumero"),
    data: elVal("dData"),
    destNome: elVal("dDestNome"),
    destPiva: elVal("dDestPiva"),
    imp: elVal("dImponibile"),
    dich: elVal("dTotDich"),
    rif: elVal("dRifDdt"),
    valuta: elVal("dValuta"),
    area: elVal("dAreaFiscale"),
    cambio: elVal("dTassoCambio"),
    eur: elVal("dControvaloreEur"),
    notaMano: elVal("dNotaMano"),
    pagatoRitiro: Boolean(document.getElementById("dPagatoRitiro")?.checked),
    righe: collectRows(),
  });
}

function isFatturaPaDoc(doc) {
  if (!doc) return false;
  const src = String(doc.source_type || "").toUpperCase();
  if (src === "FATTURAPA_XML" || src === "FATTURAPA_P7M") return true;
  const p = String(doc.pdf_path || "").toLowerCase();
  return p.endsWith(".xml") || p.endsWith(".p7m");
}

function updateDirtyIndicator() {
  if (!baselineFormState || isReadOnlyMode()) {
    isDirty = false;
  } else {
    isDirty = snapshotCurrentForm() !== baselineFormState;
  }
  const strip = document.getElementById("detailSummaryStrip");
  const modeLbl = document.getElementById("detailModeLabel");
  const dirtyBadge = document.getElementById("dirtyBadge");
  const saveBtn = document.getElementById("btnSaveDoc");
  const lockBtn = document.getElementById("btnSaveAndLock");
  if (dirtyBadge) dirtyBadge.classList.toggle("hidden", !isDirty);
  if (saveBtn) saveBtn.disabled = !isDirty || isReadOnlyMode();
  updateUndoButtons();
  if (lockBtn) {
    lockBtn.textContent = "🔒 Blocca";
    lockBtn.title = isDirty
      ? "Ci sono modifiche non salvate: chiedi se salvare e bloccare (Ctrl+Enter)"
      : "Blocca il documento in sola lettura (Ctrl+Enter)";
  }
  if (activeDoc && !isReadOnlyMode()) {
    if (isDirty) docDraftDebouncer.schedule();
    else {
      docDraftDebouncer.cancel();
      clearDraft("doc", activeDoc.id);
    }
  }
  if (strip) {
    strip.classList.toggle("editing", isDirty && !isReadOnlyMode());
    strip.classList.toggle("locked", isReadOnlyMode());
  }
  if (modeLbl) {
    const isXmlDoc = isFatturaPaDoc(activeDoc);
    if (isReadOnlyMode()) modeLbl.textContent = isXmlDoc ? "🔒 Originale XML bloccato in sola lettura" : "🔒 Sola lettura";
    else if (isDirty) modeLbl.textContent = "✏️ Modifiche non salvate";
    else modeLbl.textContent = "✅ Sbloccato (nessuna modifica)";
  }
}

function switchTab(tabName) {
  document.querySelectorAll(".detail-tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabName);
  });
  document.querySelectorAll(".detail-tab-pane").forEach((p) => {
    p.classList.toggle("hidden", p.dataset.tabPane !== tabName);
  });
}

export function cleanupDocumentDetailView() {
  clearUndoDebounce();
  docDraftDebouncer.cancel();
  document.querySelector(".workspace")?.classList.remove("workspace-fill");
  if (keyHandlerBound) {
    window.removeEventListener("keydown", keyHandlerBound);
    keyHandlerBound = null;
  }
  if (clickOutsideBound) {
    document.removeEventListener("click", clickOutsideBound);
    clickOutsideBound = null;
  }
  if (beforeUnloadBound) {
    window.removeEventListener("beforeunload", beforeUnloadBound);
    beforeUnloadBound = null;
  }
  unmountPdfViewer();
}

export async function renderDocumentDetailView(root, docId, ctx) {
  cleanupDocumentDetailView();
  root.innerHTML = `<div class="panel">Caricamento documento #${esc(docId)}...</div>`;
  try {
    const [res, nbRes, snapRes] = await Promise.all([
      apiJson(`/api/documents/${docId}`),
      apiJson(`/api/documents/${docId}/neighbors`).catch(() => ({})),
      apiJson(`/api/documents/${docId}/snapshots`).catch(() => ({ snapshots: [] })),
    ]);
    activeDoc = res.document;
    activeNeighbors = nbRes || {};
    activeSnapshots = snapRes.snapshots || [];
  } catch (err) {
    root.innerHTML = `<div class="panel">Errore apertura documento #${esc(docId)}: ${esc(err.message)}</div>`;
    return;
  }

  const d = activeDoc;
  const nb = activeNeighbors;
  isLocked = Boolean(d.is_locked || (d.locked_at && String(d.locked_at).trim()));
  isEditingUnlocked = !isLocked;
  isDirty = false;

  const pdfPrefs = getPdfPrefs();
  const autoSplit = d.stato === "DA_REVISIONARE" || d.stato === "SQUADRATURA";
  const pdfOpen = pdfPrefs.open === null ? autoSplit : Boolean(pdfPrefs.open);
  const pdfLeft = Boolean(pdfPrefs.pdfLeft);

  // Poka-Yoke Bug #27: nascondi SEMPRE il bottone alias se il motivo riguarda una P.IVA diversa!
  const motivoStr = String(d.motivo_revisione || "");
  const isPivaMismatch = /p\.?\s*iva.*divers|altra azienda|non corrisponde.*p\.?\s*iva/i.test(motivoStr);
  const showAliasBtn =
    !isPivaMismatch &&
    Boolean((d.destinatario_nome || "").trim()) &&
    /intestatario|destinatario|azienda/i.test(motivoStr);

  const remCount = Number(nb.remaining_review_count || 0);
  const saveNextLabel = nb.next_review_id
    ? `✅ Salva e prossimo (${remCount}) ▶`
    : "✅ Salva e torna";
  const autoCorrs = d.auto_corrections || [];
  const noteCount = (motivoStr ? 1 : 0) + (d.template_layout_warning ? 1 : 0) + autoCorrs.length;
  const readOnlyAttr = isReadOnlyMode() ? "disabled" : "";
  const roInputAttr = isReadOnlyMode() ? "readonly" : "";
  const mismatchRowsCount = (d.righe || []).filter(
    (r) => r.importo_dichiarato != null && Math.abs(Number(r.importo_dichiarato) - Number(r.importo_calcolato || 0)) > 0.05
  ).length;
  const lockedLabel = d.locked_at ? `Chiuso il ${formatLocalDate(d.locked_at)}` : "";
  showBobinaCol = (d.righe || []).some((r) => String(r.codice_bobina || "").trim().length > 0);
  const showBobinaBtn = showBobinaCol || !["FATTURA", "NOTA_CREDITO"].includes(String(d.tipo_documento || "").toUpperCase());
  const isXmlDoc = isFatturaPaDoc(d);
  const xmlWasModified = isXmlDocModified(d, activeSnapshots);
  const pendingDraft = !isReadOnlyMode() ? loadDraft("doc", d.id) : null;
  const draftStale = pendingDraft ? isDraftStale(pendingDraft, d.updated_at) : false;
  const draftTime = pendingDraft ? formatDraftTime(pendingDraft.savedAt) : "";

  document.title = `#${d.id} ${applyTextCase(d.fornitore || "")} — Archivio Documenti Pro`;

  const hasCriticalBanner = d.stato === "DA_REVISIONARE" || d.stato === "SQUADRATURA";
  const defaultTab = "righe";
  document.querySelector(".workspace")?.classList.add("workspace-fill");

  root.innerHTML = `
  <div class="detail-shell">
    <div class="detail-topbar">
      <div class="detail-topbar-group detail-topbar-main">
        <a href="/documenti" class="btn-inline sm" data-nav="/documenti" title="Torna all'elenco">&larr; Elenco</a>
        <span class="nav-sep"></span>
        <button type="button" id="btnNavPrev" class="sm" ${nb.prev_id ? "" : "disabled"} title="${nb.prev_id ? `Documento precedente #${nb.prev_id} (Alt+←)` : "Nessun documento precedente"}">◀ Prec.</button>
        <button type="button" id="btnNavNext" class="sm" ${nb.next_id ? "" : "disabled"} title="${nb.next_id ? `Documento successivo #${nb.next_id} (Alt+→)` : "Nessun documento successivo"}">Succ. ▶</button>
        <span class="detail-title" title="#${d.id} — ${esc(applyTextCase(d.fornitore || "Documento"))} ${esc(d.numero_ddt || "")}">#${d.id} ${esc(applyTextCase(d.fornitore || "Documento"))} ${esc(d.numero_ddt || "")}</span>
        <span id="detailBadge" class="badge ${statusBadgeClass(d.stato)}" title="${esc(lockedLabel)}">${isLocked ? "🔒 " : ""}${esc(d.stato)}</span>
        <span id="dirtyBadge" class="badge warn hidden">Modifiche non salvate</span>
      </div>
      <div class="detail-topbar-group detail-topbar-tools">
        <button type="button" id="btnInvertPdf" class="sm icon-btn ${pdfOpen ? "" : "hidden"}" title="Inverti posizione PDF (sinistra / destra)" aria-label="Inverti posizione PDF">⇄</button>
        <button type="button" id="btnTogglePdf" class="sm icon-btn ${pdfOpen ? "active-toggle" : ""}" title="Mostra/nascondi PDF affiancato (Alt+P)" aria-label="Mostra o nascondi PDF">◫</button>
        <div class="dropdown-wrap">
          <button type="button" id="btnActionsMenu" class="sm">Azioni ▾</button>
          <div id="actionsDropdown" class="dropdown-menu hidden">
            <button type="button" id="btnOpenPdf">${isXmlDoc ? "🧾 Apri / Stampa fattura XML" : "📄 Apri PDF in nuova scheda"}</button>
            <button type="button" id="btnCopyDocCard">📋 Copia scheda</button>
            <button type="button" id="btnMergeOrphan" ${isReadOnlyMode() ? "disabled" : ""}>🔗 Unisci a un altro documento</button>
            <button type="button" id="btnAnalyzeGaps">🔎 Analisi AI lacune</button>
            <button type="button" id="btnProposeTpl">🧩 Proponi Template</button>
            <button type="button" id="btnReprocessFlash" ${isReadOnlyMode() ? "disabled" : ""}>🔄 Rielabora Flash</button>
            <button type="button" id="btnReprocessPro" ${isReadOnlyMode() ? "disabled" : ""}>⚡ Rielabora PRO</button>
            <button type="button" id="btnRestoreSnapshot" ${activeSnapshots.length ? "" : "disabled"}>↩ Versioni (${activeSnapshots.length})</button>
            <hr style="border:none;border-top:1px solid var(--border);margin:3px 0;" />
            <button type="button" id="btnQuickDiscard" class="warn" ${isReadOnlyMode() ? "disabled" : ""}>🗑️ Segna Scartato</button>
            <button type="button" id="btnDeleteDoc" class="err" ${isReadOnlyMode() ? "disabled" : ""}>💥 Sposta nel Cestino</button>
          </div>
        </div>
      </div>
    </div>

    <div id="detailSplit" class="detail-split ${pdfOpen ? "side-by-side" : ""} ${pdfLeft ? "pdf-left" : ""}">
      <div class="panel detail-main-pane">
        <div id="detailSummaryStrip" class="detail-summary-strip ${isReadOnlyMode() ? "locked" : ""}">
          <div class="inline-row" style="gap:10px;flex-wrap:wrap;">
            <span><strong id="detailModeLabel">${isReadOnlyMode() ? (isXmlDoc ? "🔒 Originale XML bloccato in sola lettura" : "🔒 Sola lettura") : "✅ Sbloccato (nessuna modifica)"}</strong>${lockedLabel ? ` · <span class="hint">${esc(lockedLabel)}</span>` : ""}${isReadOnlyMode() && isXmlDoc ? ` · <span class="hint">Per rettifiche commerciali usa Nota di Credito, oppure premi 🔓 Sblocca per note interne.</span>` : ""}</span>
            <span class="hint">Tipo: <strong>${esc(d.tipo_documento)}</strong></span>
            <span class="hint">Data: <strong>${esc(formatLocalDate(d.data_ddt) || "—")}</strong></span>
            ${Number(d.pagato_al_ritiro || 0) === 1 ? `<span class="badge info">💳 Pagato al ritiro</span>` : ""}
          </div>
          <div class="inline-row" style="gap:8px;">
            <span class="hint">Tot. righe: <strong id="stripCalcTotal">0,00 €</strong></span>
            <span class="hint">Delta: <strong id="stripDeltaTotal">--</strong></span>
          </div>
        </div>

        ${pendingDraft ? `
          <div id="draftRestoreBanner" class="alert-note no-print" style="justify-content:space-between;flex-wrap:wrap;margin-bottom:8px;">
            <div class="alert-note-msg">
              <span class="alert-note-ico">📝</span>
              <span class="alert-note-text"><strong>Trovata bozza non salvata</strong>${draftTime ? ` delle ${esc(draftTime)}` : ""}${draftStale ? ` — attenzione: nel frattempo questo documento è stato aggiornato` : ""}.</span>
            </div>
            <div class="inline-row" style="gap:6px;">
              <button type="button" id="btnRestoreDraft" class="sm primary">↩ Ripristina bozza</button>
              <button type="button" id="btnDiscardDraft" class="sm">Scarta</button>
            </div>
          </div>
        ` : ""}

        <div id="xmlModifiedBanner" class="alert-note no-print ${xmlWasModified ? "" : "hidden"}" style="justify-content:space-between;flex-wrap:wrap;margin-bottom:8px;">
          <div class="alert-note-msg">
            <span class="alert-note-ico">⚠️</span>
            <span class="alert-note-text"><strong>Scheda modificata rispetto all'XML originale</strong> — il file FatturaPA originale SDI è conservato intatto.</span>
          </div>
          ${!isReadOnlyMode() && (d.original_xml_snapshot_id || activeSnapshots.length) ? `<button type="button" id="btnRestoreXmlOriginal" class="sm">↺ ${d.original_xml_snapshot_id ? "Torna all'XML originale" : "Versioni"}</button>` : ""}
        </div>

        ${hasCriticalBanner && motivoStr ? `
          <div id="detailMotivo" class="alert-note ${d.stato === "DA_REVISIONARE" ? "critical" : ""}" style="justify-content:space-between;flex-wrap:wrap;">
            <div class="alert-note-msg">
              <span class="alert-note-ico">${d.stato === "DA_REVISIONARE" ? "⛔" : "⚠️"}</span>
              <span class="alert-note-text">${isPivaMismatch ? "Documento intestato a un'altra azienda — " : ""}${esc(motivoStr)}</span>
            </div>
            <div class="inline-row" style="flex:0 0 auto;">
              ${showAliasBtn ? `<button type="button" id="btnAddCompanyAlias" class="sm primary" ${isReadOnlyMode() ? "disabled" : ""}>➕ Aggiungi "${esc(d.destinatario_nome)}" agli alias</button>` : ""}
              ${isPivaMismatch ? `<button type="button" id="btnQuickDiscardInline" class="sm warn" ${isReadOnlyMode() ? "disabled" : ""}>🗑️ Scarta</button>` : ""}
            </div>
          </div>
        ` : ""}

        <div id="templateProposalBox" class="panel hidden" style="border-left:4px solid var(--primary);margin-bottom:8px;"></div>
        <div id="mergeOrphanBox" class="panel hidden" style="border-left:4px solid var(--warn);margin-bottom:8px;"></div>

        <div class="detail-tabs">
          <button type="button" class="detail-tab-btn ${defaultTab === "righe" ? "active" : ""}" data-tab="righe">📋 Righe (${(d.righe || []).length})</button>
          <button type="button" class="detail-tab-btn" data-tab="testata">🧾 Testata &amp; Fiscale</button>
          <button type="button" class="detail-tab-btn" data-tab="note">🔧 Note &amp; Correzioni (${noteCount})</button>
          <div class="tab-actions-right">
            <button type="button" id="btnToggleBobina" class="sm ${showBobinaCol ? "active-toggle" : ""} ${showBobinaBtn ? "" : "hidden"}" title="Mostra o nascondi la colonna Bobina">🧵 Bobina</button>
            <button type="button" id="btnAddRow" class="sm ok" ${isReadOnlyMode() ? "disabled" : ""} title="Aggiungi una nuova riga articolo">+ Aggiungi riga</button>
          </div>
        </div>

        <div class="detail-tab-content">
          <div class="detail-tab-pane" data-tab-pane="righe" style="display:flex;flex-direction:column;height:100%;min-height:0;">
            <div class="table-wrap detail-rows-wrap">
              <table id="detailRowsTable" class="detail-rows-table ${showBobinaCol ? "" : "hide-bobina"}">
                <thead>
                  <tr>
                    <th class="col-idx">#</th>
                    <th class="col-cod">Codice</th>
                    <th class="col-cf" title="Codice articolo fornitore">Cod. Forn.</th>
                    <th class="col-bob">Bobina</th>
                    <th class="col-desc">Descrizione</th>
                    <th class="col-um">UM</th>
                    <th class="num col-qty">Q.tà</th>
                    <th class="num col-molt" title="Moltiplicatore (es. 0.01 per /100)">Molt.</th>
                    <th class="num col-pu">Prezzo U.</th>
                    <th class="col-sc">Sconti</th>
                    <th class="num col-net">Netto</th>
                    <th class="num col-imp">Importo</th>
                    <th class="col-act"></th>
                  </tr>
                </thead>
                <tbody id="righeTbody"></tbody>
              </table>
            </div>
          </div>

          <div class="detail-tab-pane hidden" data-tab-pane="testata">
            <div class="form-grid">
              <div class="field"><label for="dTipo">Tipo Documento</label>
                <select id="dTipo" ${readOnlyAttr}>
                  ${["DDT", "FATTURA", "NOTA_CREDITO", "BOLLA_RESO", "CONTO_VISIONE", "OFFERTA", "PREVENTIVO", "LISTINO", "TRASFERIMENTO_INTERNO", "ALLEGATO_COLLO", "DA_REVISIONARE"]
                    .map((t) => `<option value="${t}" ${d.tipo_documento === t ? "selected" : ""}>${t}</option>`).join("")}
                </select>
              </div>
              <div class="field"><label for="dStato">Stato</label>
                <select id="dStato" ${readOnlyAttr}>
                  ${["OK", "SQUADRATURA", "DA_REVISIONARE", "DDT CIECO", "SOSPESO", "SCARTATO"]
                    .map((s) => `<option value="${s}" ${d.stato === s ? "selected" : ""}>${s}</option>`).join("")}
                </select>
              </div>
              <div class="field"><label for="dFornitore">Fornitore</label><input id="dFornitore" ${roInputAttr} style="${applyTextCase("x") === "X" ? "text-transform:uppercase;" : ""}" value="${esc(d.fornitore || "")}" /></div>
              <div class="field"><label for="dNumero">Numero Documento</label><input id="dNumero" ${roInputAttr} value="${esc(d.numero_ddt)}" /></div>
              <div class="field"><label for="dData">Data (ISO in archivio)</label><input id="dData" ${roInputAttr} value="${esc(d.data_ddt)}" /></div>
              <div class="field"><label for="dDestNome">Destinatario</label><input id="dDestNome" ${roInputAttr} style="${applyTextCase("x") === "X" ? "text-transform:uppercase;" : ""}" value="${esc(d.destinatario_nome || "")}" /></div>
              <div class="field"><label for="dDestPiva">P.IVA Destinatario</label><input id="dDestPiva" ${roInputAttr} value="${esc(d.destinatario_piva)}" /></div>
              <div class="field"><label for="dImponibile">Imponibile (${esc(d.valuta || "EUR")})</label><input id="dImponibile" ${roInputAttr} type="text" inputmode="decimal" value="${d.imponibile ?? ""}" /></div>
              <div class="field"><label for="dTotDich">Tot. Dichiarato (${esc(d.valuta || "EUR")})</label><input id="dTotDich" ${roInputAttr} type="text" inputmode="decimal" value="${d.totale_dichiarato ?? ""}" /></div>
              <div class="field"><label for="dRifDdt">Riferimenti DDT</label><input id="dRifDdt" ${roInputAttr} value="${esc(d.riferimenti_ddt || "")}" /></div>
              <div class="field"><label for="dValuta">Valuta</label>
                <select id="dValuta" ${readOnlyAttr}>
                  ${["EUR", "USD", "GBP", "CHF"].map((v) => `<option value="${v}" ${(d.valuta || "EUR") === v ? "selected" : ""}>${v}</option>`).join("")}
                </select>
              </div>
              <div class="field"><label for="dAreaFiscale">Area Fiscale</label>
                <select id="dAreaFiscale" ${readOnlyAttr}>
                  ${["IT", "UE", "EXTRA_UE"].map((a) => `<option value="${a}" ${(d.area_fiscale || "IT") === a ? "selected" : ""}>${a}</option>`).join("")}
                </select>
              </div>
              <div id="fxCambioWrap" class="field ${(d.valuta || "EUR") === "EUR" ? "hidden" : ""}">
                <label for="dTassoCambio">Tasso cambio verso EUR</label>
                <input id="dTassoCambio" ${roInputAttr} type="text" inputmode="decimal" value="${d.tasso_cambio ?? ""}" />
              </div>
              <div id="fxEurWrap" class="field ${(d.valuta || "EUR") === "EUR" ? "hidden" : ""}">
                <label for="dControvaloreEur">Controvalore (€)</label>
                <input id="dControvaloreEur" ${roInputAttr} type="text" inputmode="decimal" value="${d.controvalore_eur ?? ""}" />
              </div>
              <div class="field" style="justify-content:end;">
                <label class="inline-row" style="cursor:pointer;gap:7px;">
                  <input type="checkbox" id="dPagatoRitiro" ${Number(d.pagato_al_ritiro || 0) === 1 ? "checked" : ""} ${readOnlyAttr} />
                  <span><strong>💳 Pagato al ritiro</strong></span>
                </label>
              </div>
              <div class="field" style="grid-column: 1 / -1;">
                <label for="dNotaMano">Nota a matita / cantiere</label>
                <textarea id="dNotaMano" class="note-auto-textarea" rows="2" ${roInputAttr} placeholder="Eventuali scritte a mano a margine o appunti cantiere (mantiene maiuscole/minuscole originali)">${esc(d.nota_a_mano || "")}</textarea>
              </div>
            </div>
            ${d.destinatario_originale ? `<div class="hint tech-only">Destinatario originale letto dal foglio: <code>${esc(d.destinatario_originale)}</code></div>` : ""}
          </div>

          <div class="detail-tab-pane hidden" data-tab-pane="note">
            ${lockedLabel ? `<div class="panel" style="margin-bottom:8px;"><strong>🔒 Stato chiusura:</strong> ${esc(lockedLabel)}</div>` : ""}
            ${motivoStr ? `<div class="alert-note ${d.stato === "DA_REVISIONARE" ? "critical" : ""}"><span>${d.stato === "DA_REVISIONARE" ? "⛔" : "⚠️"}</span><span>${esc(motivoStr)}</span></div>` : ""}
            ${d.template_layout_warning ? `
              <div class="alert-note" style="justify-content:space-between;flex-wrap:wrap;">
                <div class="alert-note-msg">
                  <span class="alert-note-ico">⚠️</span>
                  <span class="alert-note-text">${esc(d.template_layout_warning)}</span>
                </div>
                <div class="inline-row" style="flex:0 0 auto;">
                  <button type="button" id="btnReprocessFree" class="sm" ${isReadOnlyMode() ? "disabled" : ""}>🔄 Lettura libera</button>
                  <button type="button" id="btnUpdateTplVariant" class="sm primary">🧩 Aggiorna Template</button>
                </div>
              </div>` : ""}
            <div class="panel" style="margin-bottom:8px;border-left:4px solid var(--primary);">
              <strong>🔧 Correzioni automatiche applicate (${autoCorrs.length})</strong>
              ${autoCorrs.length
                ? `<ul style="margin:6px 0 0;padding-left:18px;">${autoCorrs.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>`
                : `<div class="hint" style="margin-top:4px;">Nessuna correzione automatica applicata a questo documento.</div>`}
            </div>
            <div class="panel" style="margin-bottom:8px;">
              <strong>↩ Versioni salvate (Undo Liv. 2 — ultime 10)</strong>
              <div class="hint" style="margin-top:4px;">
                ${activeSnapshots.length
                  ? activeSnapshots.map((s) => `<div>• ${esc(formatLocalDate(s.created_at))} — ${esc(s.azione)}</div>`).join("")
                  : "Nessuna versione precedente registrata."}
              </div>
            </div>
            <div class="panel tech-only">
              <strong>Dettagli tecnici</strong>
              <div class="hint" style="margin-top:4px;">
                Plico: <code>${esc(d.batch_id || "N/D")}</code> · Modello AI: <code>${esc(d.modello_ai || "N/D")}</code> · UUID: <code>${esc(d.record_uuid || "N/D")}</code> · Device: <code>${esc(d.updated_by_device || "N/D")}</code>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div id="sidePdfPane" class="panel ${pdfOpen ? "" : "hidden"}" style="padding:7px;"></div>
    </div>

    <div class="detail-footer-bar">
      <div class="detail-footer-metrics">
        <span>Totale righe: <strong id="liveCalcTotal">0,00 €</strong></span>
        <span>Delta vs rif.: <strong id="liveDeltaTotal">--</strong></span>
        <span class="hint">Tolleranza: 0,05 €</span>
        ${mismatchRowsCount > 0 ? `<span class="badge warn" title="Passa il mouse sulle righe gialle per leggere il confronto esatto">🟡 ${mismatchRowsCount} rig${mismatchRowsCount === 1 ? "a" : "he"} con scarto</span>` : ""}
      </div>
      <div class="detail-footer-actions">
        ${isReadOnlyMode()
          ? `<button type="button" id="btnUnlockDoc" class="sm warn" title="Sblocca per modifica (${getShortcutProfile() === "danea" ? "F2 / Shift+F11" : "F2"})">🔓 Sblocca</button>`
          : `<button type="button" id="btnUndoLocal" class="sm icon-btn undo-redo-btn" disabled title="Annulla ultima modifica (Ctrl+Z)" aria-label="Annulla ultima modifica">${SVG_UNDO_ICON}</button>
             <button type="button" id="btnRedoLocal" class="sm icon-btn undo-redo-btn" disabled title="Ripristina modifica (Ctrl+Y)" aria-label="Ripristina modifica">${SVG_REDO_ICON}</button>
             <button type="button" id="btnSaveDoc" class="sm primary" disabled title="Salva senza bloccare (Ctrl+S)">💾 Salva</button>
             <button type="button" id="btnSaveAndLock" class="sm ok" title="Blocca subito in sola lettura senza salvare modifiche (Ctrl+Enter)">🔒 Blocca</button>`
        }
        <span class="nav-sep"></span>
        <button type="button" id="btnFooterPrev" class="sm icon-btn" ${nb.prev_id ? "" : "disabled"} title="${nb.prev_id ? `Documento precedente #${nb.prev_id} (Alt+←)` : "Nessun documento precedente"}" aria-label="Documento precedente">◀</button>
        <button type="button" id="btnFooterNext" class="sm icon-btn" ${nb.next_id ? "" : "disabled"} title="${nb.next_id ? `Documento successivo #${nb.next_id} (Alt+→)` : "Nessun documento successivo"}" aria-label="Documento successivo">▶</button>
      </div>
    </div>
  </div>
  `;

  if (ctx.bindNavLinks) ctx.bindNavLinks(root);
  renderRows(d.righe || []);
  recalcLive();
  baselineFormState = snapshotCurrentForm();
  resetUndoHistory(baselineFormState);
  updateDirtyIndicator();

  if (pdfOpen) {
    await initPdfPane(ctx);
  }

  ctx.setBeforeLeaveGuard(async () => {
    if (!isDirty || isReadOnlyMode()) return true;
    return await showConfirm(
      "Modifiche non salvate",
      "Ci sono modifiche non ancora salvate in questo documento. Uscire comunque e perderle?"
    );
  });

  bindDetailEvents(ctx);
}

function rowTemplate(r, idx) {
  const impDich = r.importo_dichiarato != null ? Number(r.importo_dichiarato) : null;
  const ivaVal = r.aliquota_iva != null ? Number(r.aliquota_iva) : null;
  const impCalc = Number(r.importo_calcolato || 0);
  const mismatch = impDich !== null && Math.abs(impDich - impCalc) > 0.05;
  const mismatchTip = mismatch
    ? `Calcolato ${formatLocalEuro(impCalc)} vs foglio ${formatLocalEuro(impDich)}`
    : (r.note || "");
  const ro = isReadOnlyMode() ? "readonly" : "";
  const dis = isReadOnlyMode() ? "disabled" : "";
  const ucStyle = applyTextCase("x") === "X" ? 'style="text-transform:uppercase;"' : "";
  return `
    <tr class="${mismatch ? "row-mismatch" : ""}" data-imp-dich="${impDich ?? ""}" data-iva="${ivaVal ?? ""}" data-note="${esc(r.note || "")}" title="${esc(mismatchTip)}">
      <td class="col-idx">${idx}</td>
      <td class="col-cod"><input name="riga_${idx}_codice_articolo" aria-label="Codice articolo riga ${idx}" class="row-inp r-cod" ${ro} ${ucStyle} value="${esc(r.codice_articolo || "")}" /></td>
      <td class="col-cf"><input name="riga_${idx}_codice_fornitore" aria-label="Codice fornitore riga ${idx}" class="row-inp r-cf" ${ro} ${ucStyle} value="${esc(r.codice_fornitore || "")}" /></td>
      <td class="col-bob"><input name="riga_${idx}_codice_bobina" aria-label="Codice bobina riga ${idx}" class="row-inp r-bob" ${ro} value="${esc(r.codice_bobina || "")}" /></td>
      <td class="col-desc"><input name="riga_${idx}_descrizione" aria-label="Descrizione riga ${idx}" class="row-inp r-desc" ${ro} ${ucStyle} value="${esc(r.descrizione || "")}" title="${esc(r.note || "")}" /></td>
      <td class="col-um"><input name="riga_${idx}_unita_misura" aria-label="Unità di misura riga ${idx}" class="row-inp r-um" ${ro} ${ucStyle} value="${esc(r.unita_misura || "")}" /></td>
      <td class="col-qty"><input name="riga_${idx}_quantita" aria-label="Quantità riga ${idx}" class="row-inp num r-qty" ${ro} type="text" inputmode="decimal" value="${r.quantita ?? 0}" /></td>
      <td class="col-molt"><input name="riga_${idx}_moltiplicatore" aria-label="Moltiplicatore riga ${idx}" class="row-inp num r-molt" ${ro} type="text" inputmode="decimal" value="${r.moltiplicatore ?? 1}" /></td>
      <td class="col-pu"><input name="riga_${idx}_prezzo_unitario" aria-label="Prezzo unitario riga ${idx}" class="row-inp num r-pu" ${ro} type="text" inputmode="decimal" value="${r.prezzo_unitario ?? 0}" /></td>
      <td class="col-sc"><input name="riga_${idx}_sconti" aria-label="Sconti riga ${idx}" class="row-inp r-sc" ${ro} value="${esc(r.sconti ?? "0")}" /></td>
      <td class="num col-net r-net">${formatLocalNumber(r.prezzo_netto || 0, 2)}</td>
      <td class="num col-imp r-imp">${formatLocalNumber(impCalc, 2)}</td>
      <td class="col-act"><button type="button" class="sm err icon-btn btn-del-row" ${dis} title="Rimuovi riga" aria-label="Rimuovi riga">✕</button></td>
    </tr>
  `;
}

function renderRows(righe) {
  const tb = document.getElementById("righeTbody");
  if (!tb) return;
  tb.innerHTML = righe.map((r, i) => rowTemplate(r, i + 1)).join("");
}

function recalcLive() {
  let tot = 0;
  document.querySelectorAll("#righeTbody tr").forEach((tr) => {
    const q = parseLocalNumber(tr.querySelector(".r-qty")?.value || 0);
    const m = parseLocalNumber(tr.querySelector(".r-molt")?.value || 1) || 1;
    const pu = parseLocalNumber(tr.querySelector(".r-pu")?.value || 0);
    const scRaw = String(tr.querySelector(".r-sc")?.value || "0").trim();
    let factor = 1.0;
    if (scRaw && scRaw !== "0" && scRaw !== "-" && scRaw !== "--") {
      for (let tok of scRaw.split(/[\+\s;/]+|(?<=\d)-/)) {
        tok = tok.trim().replace("%", "").replace(",", ".");
        if (tok.startsWith("-") && tok.length > 1) tok = tok.slice(1);
        if (!tok || tok === "-") continue;
        const pct = parseFloat(tok);
        if (!Number.isNaN(pct) && pct >= 0 && pct <= 100) factor *= 1 - pct / 100;
      }
    }
    const net = pu * factor;
    const imp = roundHalfUp(q * m * net, 2);
    tot = roundHalfUp(tot + imp, 2);
    tr.querySelector(".r-net").textContent = formatLocalNumber(net, 2);
    tr.querySelector(".r-imp").textContent = formatLocalNumber(imp, 2);
  });
  const totFormatted = formatLocalEuro(tot);
  document.getElementById("liveCalcTotal") && (document.getElementById("liveCalcTotal").textContent = totFormatted);
  document.getElementById("stripCalcTotal") && (document.getElementById("stripCalcTotal").textContent = totFormatted);

  const rawImp = document.getElementById("dImponibile")?.value;
  const rawDich = document.getElementById("dTotDich")?.value;
  const ref = rawImp && rawImp.trim() !== ""
    ? parseLocalNumber(rawImp)
    : (rawDich && rawDich.trim() !== "" ? parseLocalNumber(rawDich) : null);
  const deltaTxt = ref === null ? "--" : formatLocalEuro(Math.abs(ref - tot));
  document.getElementById("liveDeltaTotal") && (document.getElementById("liveDeltaTotal").textContent = deltaTxt);
  document.getElementById("stripDeltaTotal") && (document.getElementById("stripDeltaTotal").textContent = deltaTxt);
}

function collectRows() {
  return [...document.querySelectorAll("#righeTbody tr")].map((tr) => {
    const rawImp = tr.dataset.impDich;
    const rawIva = tr.dataset.iva;
    const impDich = rawImp !== undefined && rawImp !== "" && !Number.isNaN(Number(rawImp)) ? Number(rawImp) : null;
    const ivaVal = rawIva !== undefined && rawIva !== "" && !Number.isNaN(Number(rawIva)) ? Number(rawIva) : null;
    return {
      codice_articolo: tr.querySelector(".r-cod")?.value || "",
      codice_fornitore: tr.querySelector(".r-cf")?.value || "",
      codice_bobina: tr.querySelector(".r-bob")?.value || "",
      descrizione: tr.querySelector(".r-desc")?.value || "",
      unita_misura: tr.querySelector(".r-um")?.value || "",
      quantita: parseLocalNumber(tr.querySelector(".r-qty")?.value || 0),
      moltiplicatore: parseLocalNumber(tr.querySelector(".r-molt")?.value || 1) || 1,
      prezzo_unitario: parseLocalNumber(tr.querySelector(".r-pu")?.value || 0),
      sconti: tr.querySelector(".r-sc")?.value || "0",
      importo_dichiarato: impDich,
      aliquota_iva: ivaVal,
      note: tr.dataset.note || "",
    };
  });
}

async function initPdfPane(ctx) {
  const pane = document.getElementById("sidePdfPane");
  if (!pane || !activeDoc) return;
  if (isFatturaPaDoc(activeDoc)) {
    const previewUrl = `/api/documents/${activeDoc.id}/preview`;
    pane.innerHTML = `
      <div class="inline-row" style="justify-content:space-between;padding:4px 6px 8px;border-bottom:1px solid var(--border);margin-bottom:6px;gap:6px;flex-wrap:wrap;">
        <strong>🧾 Anteprima FatturaPA (XML/P7M)</strong>
        <div class="inline-row" style="gap:6px;">
          <button type="button" id="btnPrintPreviewPane" class="sm primary" title="Stampa direttamente l'anteprima FatturaPA">🖨️ Stampa</button>
          <button type="button" id="btnOpenPreviewTab" class="sm icon-btn" title="Apri anteprima in una nuova scheda" aria-label="Apri anteprima in nuova scheda">↗</button>
          <button type="button" id="btnClosePreviewPane" class="sm icon-btn" title="Chiudi anteprima" aria-label="Chiudi anteprima">✕</button>
        </div>
      </div>
      <iframe id="fatturapaPreviewFrame" src="${previewUrl}" title="Anteprima FatturaPA #${activeDoc.id}" sandbox="allow-same-origin allow-modals" style="width:100%;height:calc(100% - 44px);min-height:420px;border:1px solid var(--border);border-radius:6px;background:#fff;"></iframe>
    `;
    pane.querySelector("#btnPrintPreviewPane")?.addEventListener("click", () => {
      const printWin = window.open(previewUrl, "_blank");
      if (!printWin) {
        toast("Consenti l'apertura di nuove schede per stampare l'anteprima");
        return;
      }
      const triggerPrint = () => {
        try {
          printWin.focus();
          printWin.print();
        } catch {
          // L'utente può sempre stampare con Ctrl+P dalla scheda aperta
        }
      };
      try {
        printWin.addEventListener("load", triggerPrint, { once: true });
      } catch {
        setTimeout(triggerPrint, 350);
      }
    });
    pane.querySelector("#btnOpenPreviewTab")?.addEventListener("click", () => window.open(previewUrl, "_blank"));
    pane.querySelector("#btnClosePreviewPane")?.addEventListener("click", () => togglePdfPane(ctx, false));
    return;
  }
  await mountPdfViewer(pane, `/api/documents/${activeDoc.id}/pdf`, {
    onClose: () => togglePdfPane(ctx, false),
    onExtractPages: async () => {
      const inp = document.getElementById("extractPagesInput");
      const pages = (inp?.value || "")
        .split(/[,;\s]+/).map((x) => parseInt(x, 10)).filter((n) => !Number.isNaN(n) && n > 0);
      if (!pages.length) return toast("Inserisci numeri di pagina validi (es. 1,2)");
      await apiPostJson(`/api/documents/${activeDoc.id}/extract-pdf-pages`, { pages });
      toast(`Estratte pagine ${pages.join(", ")}`);
      await reloadPdfViewer(pane, `/api/documents/${activeDoc.id}/pdf`);
    },
  });
}

async function togglePdfPane(ctx, forceState = null) {
  const pane = document.getElementById("sidePdfPane");
  const split = document.getElementById("detailSplit");
  const btn = document.getElementById("btnTogglePdf");
  const invBtn = document.getElementById("btnInvertPdf");
  if (!pane || !split) return;
  const shouldOpen = forceState === null ? pane.classList.contains("hidden") : Boolean(forceState);
  pane.classList.toggle("hidden", !shouldOpen);
  split.classList.toggle("side-by-side", shouldOpen);
  btn?.classList.toggle("active-toggle", shouldOpen);
  invBtn?.classList.toggle("hidden", !shouldOpen);
  savePdfPrefs({ open: shouldOpen });
  if (shouldOpen && !pane.innerHTML.trim()) {
    await initPdfPane(ctx);
  }
}

function getLockWarningReasons(doc) {
  if (!doc) return [];
  const reasons = [];
  const stato = String(doc.stato || "").toUpperCase();
  if (["DA_REVISIONARE", "SQUADRATURA", "DDT CIECO"].includes(stato)) {
    reasons.push(`Stato attuale: ${stato}`);
  }
  const motivo = String(doc.motivo_revisione || "").trim();
  const isLegacyFpaInfo = /^FatturaPA\s+\S+\s+letta in locale a costo AI zero\.?$/i.test(motivo);
  if (motivo && !isLegacyFpaInfo) reasons.push(`Motivo revisione: ${motivo}`);
  const tplWarn = String(doc.template_layout_warning || "").trim();
  if (tplWarn) reasons.push(`Avviso layout template: ${tplWarn}`);
  const autoCorrs = Array.isArray(doc.auto_corrections) ? doc.auto_corrections : [];
  if (autoCorrs.length) {
    reasons.push(`Correzioni automatiche salvate (${autoCorrs.length}) nella scheda "Note & Correzioni"`);
  }
  return reasons;
}

async function lockDocWithConfirm(doc) {
  const reasons = getLockWarningReasons(doc);
  let ack = reasons.length === 0;
  if (reasons.length > 0) {
    const details = reasons.map((r) => `• ${r}`).join("\n");
    ack = await showConfirm(
      "Conferma chiusura con note/avvisi",
      `Prima di chiudere il lucchetto 🔒, verifica questi elementi salvati sul documento:\n\n${details}\n\nConfermi di averne preso visione e vuoi chiudere comunque?`
    );
    if (!ack) return false;
  }
  await apiPostJson(`/api/documents/${doc.id}/lock`, { acknowledge_notes: ack });
  return true;
}

async function saveCurrentDoc(ctx, { reload = true, forceOkIfReview = false, lockAfter = false } = {}) {
  if (!activeDoc || isReadOnlyMode()) return false;
  let statoVal = document.getElementById("dStato").value;
  if (forceOkIfReview && (statoVal === "DA_REVISIONARE" || statoVal === "SQUADRATURA")) {
    statoVal = "OK";
  }
  const impStr = document.getElementById("dImponibile")?.value || "";
  const dichStr = document.getElementById("dTotDich")?.value || "";
  const payload = {
    tipo_documento: document.getElementById("dTipo").value,
    stato: statoVal,
    fornitore: document.getElementById("dFornitore").value,
    numero_ddt: document.getElementById("dNumero").value,
    data_ddt: document.getElementById("dData").value,
    destinatario_nome: document.getElementById("dDestNome").value,
    destinatario_piva: document.getElementById("dDestPiva").value,
    imponibile: impStr.trim() ? parseLocalNumber(impStr) : null,
    totale_dichiarato: dichStr.trim() ? parseLocalNumber(dichStr) : null,
    riferimenti_ddt: document.getElementById("dRifDdt").value || null,
    valuta: document.getElementById("dValuta")?.value || "EUR",
    area_fiscale: document.getElementById("dAreaFiscale")?.value || "IT",
    tasso_cambio: document.getElementById("dTassoCambio")?.value ? parseLocalNumber(document.getElementById("dTassoCambio").value) : null,
    controvalore_eur: document.getElementById("dControvaloreEur")?.value ? parseLocalNumber(document.getElementById("dControvaloreEur").value) : null,
    nota_a_mano: document.getElementById("dNotaMano")?.value || "",
    pagato_al_ritiro: Boolean(document.getElementById("dPagatoRitiro")?.checked),
    righe: collectRows(),
  };
  const d = await apiPutJson(`/api/documents/${activeDoc.id}`, payload);
  if (!d.ok) return false;
  activeDoc = d.document;

  if (lockAfter) {
    const lockedOk = await lockDocWithConfirm(activeDoc);
    if (!lockedOk) {
      toast("Documento salvato (lucchetto lasciato aperto)");
      broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
      if (reload) await renderDocumentDetailView(document.getElementById("viewRoot"), activeDoc.id, ctx);
      return true;
    }
    toast("Documento salvato e chiuso con lucchetto 🔒");
  } else {
    toast("Documento salvato");
  }

  isDirty = false;
  clearDraft("doc", activeDoc.id);
  docDraftDebouncer.cancel();
  broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
  if (ctx.refreshStatus) await ctx.refreshStatus();
  if (reload) {
    if (lockAfter) {
      await renderDocumentDetailView(document.getElementById("viewRoot"), activeDoc.id, ctx);
    } else {
      // Mantieni intatta la cronologia Undo/Redo (↺/↻) anche dopo un Salva senza blocco
      clearUndoDebounce();
      const savedSnap = snapshotCurrentForm();
      if (lastCommittedFormState && savedSnap !== lastCommittedFormState) {
        undoStack.push(lastCommittedFormState);
        if (undoStack.length > MAX_UNDO_STEPS) undoStack.shift();
        redoStack = [];
      }
      baselineFormState = savedSnap;
      lastCommittedFormState = savedSnap;
      const badge = document.getElementById("detailBadge");
      if (badge) {
        badge.className = `badge ${statusBadgeClass(activeDoc.stato)}`;
        badge.textContent = `${isLocked ? "🔒 " : ""}${activeDoc.stato}`;
      }
      try {
        const snapRes = await apiJson(`/api/documents/${activeDoc.id}/snapshots`);
        activeSnapshots = snapRes.snapshots || [];
        const snapBtn = document.getElementById("btnRestoreSnapshot");
        if (snapBtn) {
          snapBtn.textContent = `↩ Versioni (${activeSnapshots.length})`;
          snapBtn.disabled = !activeSnapshots.length;
        }
      } catch {
        // Non bloccante
      }
      syncXmlBannerVisibility();
      updateDirtyIndicator();
    }
  }
  return true;
}

async function unlockCurrentDoc(ctx) {
  if (!activeDoc) return;
  await apiPostJson(`/api/documents/${activeDoc.id}/unlock`);
  toast("Documento sbloccato per modifica 🔓");
  broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
  await renderDocumentDetailView(document.getElementById("viewRoot"), activeDoc.id, ctx);
}

function autoResizeNoteTextarea() {
  const ta = document.getElementById("dNotaMano");
  if (!ta) return;
  ta.style.height = "auto";
  const maxH = 132;
  ta.style.height = `${Math.min(maxH, Math.max(48, ta.scrollHeight))}px`;
}

function bindDetailEvents(ctx) {
  const reloadDetail = () => renderDocumentDetailView(document.getElementById("viewRoot"), activeDoc.id, ctx);

  document.querySelectorAll(".detail-tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchTab(btn.dataset.tab);
      if (btn.dataset.tab === "testata") autoResizeNoteTextarea();
    });
  });

  document.getElementById("dNotaMano")?.addEventListener("input", autoResizeNoteTextarea);

  // Listener tabella righe agganciati una sola volta (riuso pulito da Undo/Redo)
  const tb = document.getElementById("righeTbody");
  if (tb) {
    tb.addEventListener("input", () => {
      if (isApplyingSnapshot) return;
      recalcLive();
      updateDirtyIndicator();
      commitUndoState(false);
    });
    tb.addEventListener("change", () => {
      if (isApplyingSnapshot) return;
      recalcLive();
      updateDirtyIndicator();
      commitUndoState(true);
    });
    tb.addEventListener("focusout", () => {
      if (isApplyingSnapshot) return;
      commitUndoState(true);
    });
    tb.addEventListener("click", (e) => {
      if (isReadOnlyMode()) return;
      if (e.target.closest(".btn-del-row")) {
        e.target.closest("tr")?.remove();
        recalcLive();
        commitUndoState(true);
        updateDirtyIndicator();
      }
    });
  }

  // Tracciamento modifiche non salvate e Undo/Redo (campi testata)
  document.querySelectorAll(".detail-main-pane input, .detail-main-pane select, .detail-main-pane textarea").forEach((el) => {
    if (el.closest("#righeTbody")) return;
    const isDiscrete = el.tagName === "SELECT" || el.type === "checkbox";
    el.addEventListener("input", () => {
      if (isApplyingSnapshot) return;
      updateDirtyIndicator();
      commitUndoState(isDiscrete);
    });
    el.addEventListener("change", () => {
      if (isApplyingSnapshot) return;
      updateDirtyIndicator();
      commitUndoState(true);
    });
    if (!isDiscrete) {
      el.addEventListener("blur", () => {
        if (isApplyingSnapshot) return;
        commitUndoState(true);
      });
    }
  });

  // Menu Azioni dropdown
  const menuBtn = document.getElementById("btnActionsMenu");
  const menuEl = document.getElementById("actionsDropdown");
  menuBtn?.addEventListener("click", (e) => {
    e.stopPropagation();
    menuEl?.classList.toggle("hidden");
  });
  clickOutsideBound = () => menuEl?.classList.add("hidden");
  document.addEventListener("click", clickOutsideBound);

  // Undo / Redo puntuale Liv. 1 (fino a 200 passi in memoria)
  document.getElementById("btnUndoLocal")?.addEventListener("click", () => performUndo());
  document.getElementById("btnRedoLocal")?.addEventListener("click", () => performRedo());

  document.getElementById("btnNavPrev")?.addEventListener("click", () => {
    if (activeNeighbors.prev_id) ctx.navigate(`/documenti/${activeNeighbors.prev_id}`);
  });
  document.getElementById("btnNavNext")?.addEventListener("click", () => {
    if (activeNeighbors.next_id) ctx.navigate(`/documenti/${activeNeighbors.next_id}`);
  });
  document.getElementById("btnFooterPrev")?.addEventListener("click", () => {
    if (activeNeighbors.prev_id) ctx.navigate(`/documenti/${activeNeighbors.prev_id}`);
  });
  document.getElementById("btnFooterNext")?.addEventListener("click", () => {
    if (activeNeighbors.next_id) ctx.navigate(`/documenti/${activeNeighbors.next_id}`);
  });
  document.getElementById("btnInvertPdf")?.addEventListener("click", () => {
    const split = document.getElementById("detailSplit");
    const nextLeft = !split?.classList.contains("pdf-left");
    split?.classList.toggle("pdf-left", nextLeft);
    savePdfPrefs({ pdfLeft: nextLeft });
  });
  document.getElementById("btnTogglePdf")?.addEventListener("click", () => togglePdfPane(ctx));
  document.getElementById("btnSaveDoc")?.addEventListener("click", (e) => withBusy(e.currentTarget, () => saveCurrentDoc(ctx)));
  document.getElementById("btnSaveAndLock")?.addEventListener("click", (e) =>
    withBusy(e.currentTarget, async () => {
      if (isDirty) {
        const confirmSave = await showConfirm(
          "Modifiche non salvate",
          "Hai modifiche non ancora salvate su questo documento. Vuoi salvarle e bloccare il documento in sola lettura?"
        );
        if (!confirmSave) return;
        await saveCurrentDoc(ctx, { lockAfter: true });
        return;
      }
      const lockedOk = await lockDocWithConfirm(activeDoc);
      if (!lockedOk) {
        toast("Chiusura lucchetto annullata");
        return;
      }
      toast("Documento bloccato in sola lettura 🔒");
      broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
      await reloadDetail();
    })
  );
  document.getElementById("btnUnlockDoc")?.addEventListener("click", (e) => withBusy(e.currentTarget, () => unlockCurrentDoc(ctx)));

  document.getElementById("btnToggleBobina")?.addEventListener("click", (e) => {
    showBobinaCol = !showBobinaCol;
    e.currentTarget.classList.toggle("active-toggle", showBobinaCol);
    document.getElementById("detailRowsTable")?.classList.toggle("hide-bobina", !showBobinaCol);
  });

  document.getElementById("btnAddRow")?.addEventListener("click", () => {
    switchTab("righe");
    const tb = document.getElementById("righeTbody");
    tb?.insertAdjacentHTML("beforeend", rowTemplate({ unita_misura: "PZ", quantita: 1, moltiplicatore: 1, prezzo_unitario: 0, sconti: "0" }, tb.children.length + 1));
    recalcLive();
    commitUndoState(true);
    updateDirtyIndicator();
    tb?.lastElementChild?.querySelector(".r-cod")?.focus();
  });

  document.getElementById("dValuta")?.addEventListener("change", (e) => {
    const isEur = e.target.value === "EUR";
    document.getElementById("fxCambioWrap")?.classList.toggle("hidden", isEur);
    document.getElementById("fxEurWrap")?.classList.toggle("hidden", isEur);
  });
  document.getElementById("dImponibile")?.addEventListener("input", recalcLive);
  document.getElementById("dTotDich")?.addEventListener("input", recalcLive);

  document.getElementById("btnOpenPdf")?.addEventListener("click", () => {
    const target = isFatturaPaDoc(activeDoc) ? `/api/documents/${activeDoc.id}/preview` : `/api/documents/${activeDoc.id}/pdf`;
    window.open(target, "_blank");
  });
  document.getElementById("btnCopyDocCard")?.addEventListener("click", (e) => {
    if (!activeDoc) return;
    const d = activeDoc;
    const lines = [
      `=== SCHEDA DOCUMENTO #${d.id} ===`,
      `Tipo: ${d.tipo_documento || ""} | Stato: ${d.stato || ""}${d.locked_at ? ` | Chiuso il: ${formatLocalDate(d.locked_at)}` : ""}`,
      `Fornitore: ${d.fornitore || ""} | Numero: ${d.numero_ddt || ""} | Data: ${formatLocalDate(d.data_ddt)}`,
      `Destinatario: ${d.destinatario_nome || ""} (P.IVA: ${d.destinatario_piva || "N/D"})`,
      `Valuta: ${d.valuta || "EUR"} | Imponibile: ${d.imponibile ?? "--"} | Dichiarato: ${d.totale_dichiarato ?? "--"} | Calcolato: ${formatLocalNumber(d.totale_calcolato || 0, 2)}`,
      "",
      `Righe (${(d.righe || []).length}):`,
    ];
    (d.righe || []).forEach((r, idx) => {
      lines.push(`${idx + 1}. [${r.codice_articolo || "-"}] ${r.descrizione || ""} | Q=${r.quantita} ${r.unita_misura || ""} | PU=${r.prezzo_unitario} | Sc=${r.sconti} | Imp=${formatLocalNumber(r.importo_calcolato || 0, 2)}`);
    });
    copyText(lines.join("\n"), e.currentTarget, `Scheda documento #${d.id} copiata`);
  });

  document.getElementById("btnMergeOrphan")?.addEventListener("click", () => openMergeOrphanPanel(activeDoc, ctx));
  document.getElementById("btnRestoreDraft")?.addEventListener("click", () => {
    const draft = loadDraft("doc", activeDoc.id);
    if (draft && typeof draft.payload === "string") {
      applyFormSnapshot(draft.payload);
      toast("Bozza ripristinata (ricordati di salvare)");
    }
    document.getElementById("draftRestoreBanner")?.remove();
  });
  document.getElementById("btnDiscardDraft")?.addEventListener("click", () => {
    clearDraft("doc", activeDoc.id);
    document.getElementById("draftRestoreBanner")?.remove();
    toast("Bozza scartata");
  });

  document.getElementById("btnRestoreSnapshot")?.addEventListener("click", () => {
    openVersionsModal(activeDoc.id, reloadDetail);
  });
  document.getElementById("btnRestoreXmlOriginal")?.addEventListener("click", async () => {
    const origId = activeDoc?.original_xml_snapshot_id;
    if (!origId) {
      openVersionsModal(activeDoc.id, reloadDetail);
      return;
    }
    const ok = await showConfirm("Torna all'XML originale", "Ripristinare esattamente i dati letti dall'XML originale FatturaPA?");
    if (!ok) return;
    await apiPostJson(`/api/documents/${activeDoc.id}/restore-snapshot`, { snapshot_id: origId });
    clearDraft("doc", activeDoc.id);
    toast("Dati ripristinati dall'XML originale ↺");
    broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
    await reloadDetail();
  });

  const discardDoc = async () => {
    document.getElementById("dStato").value = "SCARTATO";
    await saveCurrentDoc(ctx);
  };
  document.getElementById("btnQuickDiscard")?.addEventListener("click", (e) => withBusy(e.currentTarget, discardDoc));
  document.getElementById("btnQuickDiscardInline")?.addEventListener("click", (e) => withBusy(e.currentTarget, discardDoc));

  document.getElementById("btnDeleteDoc")?.addEventListener("click", async () => {
    const ok = await showConfirm("Sposta nel Cestino", `Spostare il documento #${activeDoc.id} nel Cestino recuperabile?`);
    if (!ok) return;
    await apiDelete(`/api/documents/${activeDoc.id}`);
    toast("Documento spostato nel Cestino 🗑️");
    broadcastEvent("DOC_DELETED", { id: activeDoc.id });
    if (ctx.refreshStatus) await ctx.refreshStatus();
    ctx.navigate("/documenti", { force: true });
  });

  document.getElementById("btnAddCompanyAlias")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const alias = (activeDoc.destinatario_nome || "").trim();
    if (!alias) return;
    const res = await apiPostJson("/api/settings/company/add-alias", { alias, doc_id: activeDoc.id });
    toast(res.message || `Alias "${alias}" aggiunto`);
    broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
    if (ctx.refreshStatus) await ctx.refreshStatus();
    await reloadDetail();
  }));

  document.getElementById("btnReprocessFlash")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    updateActivityBanner("AI_FLASH", `Rielaborazione Flash #${activeDoc.id}...`, 45, true);
    const res = await apiPostJson(`/api/documents/${activeDoc.id}/reprocess`, { mode: "flash" });
    updateActivityBanner("COMPLETATO", `Rielaborato con ${res.model || "Flash"}`, 100, true);
    toast("Rielaborazione Flash completata");
    broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
    await reloadDetail();
  }));
  document.getElementById("btnReprocessFree")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    updateActivityBanner("AI_FREE", `Lettura libera #${activeDoc.id}...`, 45, true);
    const res = await apiPostJson(`/api/documents/${activeDoc.id}/reprocess`, { mode: "free" });
    updateActivityBanner("COMPLETATO", `Lettura libera completata (${res.model || "Flash"})`, 100, true);
    broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
    await reloadDetail();
  }));
  document.getElementById("btnReprocessPro")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    updateActivityBanner("AI_PRO", `Rielaborazione PRO #${activeDoc.id}...`, 45, true);
    const res = await apiPostJson(`/api/documents/${activeDoc.id}/reprocess-pro`);
    updateActivityBanner("COMPLETATO", `Rielaborato con ${res.model || "PRO"}`, 100, true);
    broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
    await reloadDetail();
  }));
  document.getElementById("btnAnalyzeGaps")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const d = await apiPostJson(`/api/documents/${activeDoc.id}/analyze-gaps`);
    const rep = d.report || {};
    openReportModal(
      `🔎 Analisi Documento #${activeDoc.id}`,
      [`Modello: ${d.model || "N/D"}`, `Sintesi: ${rep.sintesi || ""}`, "", "Lacune:", ...(rep.lacune || []).map((x) => `- ${x}`), "", "Suggerimenti:", ...(rep.suggerimenti || []).map((x) => `- ${x}`)].join("\n")
    );
  }));
  const openProposal = async (defaultVar = "DEFAULT") => {
    const d = await apiPostJson(`/api/documents/${activeDoc.id}/propose-template`);
    renderTemplateProposalEditor(d.proposal || {}, d.model || "AI", activeDoc, ctx, reloadDetail, defaultVar);
  };
  document.getElementById("btnProposeTpl")?.addEventListener("click", (e) => withBusy(e.currentTarget, () => openProposal("DEFAULT")));
  document.getElementById("btnUpdateTplVariant")?.addEventListener("click", (e) => withBusy(e.currentTarget, () => openProposal("V2_NUOVO_LAYOUT")));

  // Scorciatoie tastiera coerenti col profilo (Standard / Danea)
  keyHandlerBound = (e) => {
    const tag = String(e.target?.tagName || "").toUpperCase();
    const inInput = ["INPUT", "TEXTAREA", "SELECT"].includes(tag);
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      if (!isReadOnlyMode()) saveCurrentDoc(ctx);
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      if (!isReadOnlyMode()) saveCurrentDoc(ctx, { lockAfter: true });
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !inInput) {
      e.preventDefault();
      if (e.shiftKey) performRedo();
      else performUndo();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y" && !inInput) {
      e.preventDefault();
      performRedo();
      return;
    }
    if (e.key === "F2" || (e.shiftKey && e.key === "F11")) {
      e.preventDefault();
      if (isReadOnlyMode()) unlockCurrentDoc(ctx);
      return;
    }
    if (e.altKey && e.key === "ArrowLeft" && activeNeighbors.prev_id) {
      e.preventDefault();
      ctx.navigate(`/documenti/${activeNeighbors.prev_id}`);
      return;
    }
    if (e.altKey && e.key === "ArrowRight" && activeNeighbors.next_id) {
      e.preventDefault();
      ctx.navigate(`/documenti/${activeNeighbors.next_id}`);
      return;
    }
    if (e.altKey && e.key.toLowerCase() === "p") {
      e.preventDefault();
      togglePdfPane(ctx);
    }
  };
  window.addEventListener("keydown", keyHandlerBound);
  beforeUnloadBound = (e) => {
    if (isDirty && !isReadOnlyMode()) {
      e.preventDefault();
      e.returnValue = "";
    }
  };
  window.addEventListener("beforeunload", beforeUnloadBound);
}
