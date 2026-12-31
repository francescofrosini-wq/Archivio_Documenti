/* Vista Ingresso & Coda: precontrollo scansioni, modalità Singolo/Plico, fogli bianchi, blocchi grandi e Forza invio */

import { apiJson, apiPostJson, apiPrecheckBatch, apiUploadBatch } from "../api.js";
import { copyText, esc, showConfirm, statusBadgeClass, toast, updateActivityBanner, withBusy } from "../ui_helpers.js";
import { broadcastEvent, openInNewWindow } from "../window_sync.js";

let lastBatchSummary = null;
let lastQueueSnapshot = null;
let pendingFiles = [];
let precheckData = null;
let poorPageDecisions = {}; // { "filename::page": "DISCARD" | "SEND" }
let beforeUnloadBound = false;

function hasActivePrecheck() {
  return Boolean(precheckData && pendingFiles.length > 0);
}

function isAiKeyMissing(ctx) {
  const keySrc = String(ctx?.lastStatus?.api_key_source || "NONE").toUpperCase();
  return !keySrc || keySrc === "NONE";
}

function syncPrecheckGuards(ctx) {
  if (!beforeUnloadBound) {
    beforeUnloadBound = true;
    window.addEventListener("beforeunload", (e) => {
      if (hasActivePrecheck()) {
        e.preventDefault();
        e.returnValue = "";
      }
    });
  }
  ctx?.clearBeforeLeaveGuard?.();
}

function pdfKindLabel(raw) {
  const k = String(raw || "").toUpperCase();
  if (k === "FATTURAPA_XML") return "FatturaPA XML";
  if (k === "FATTURAPA_P7M") return "FatturaPA P7M";
  if (k === "METADATI_SDI") return "Metadati SDI";
  if (k === "ARCHIVIO_ZIP") return "Archivio ZIP";
  if (k === "NON_VALIDO") return "Non valido";
  if (k === "PDF_NATIVO" || k === "PDF") return "PDF Nativo";
  if (k === "SCANSIONE") return "PDF Scansione";
  if (k === "MISTO") return "PDF Misto";
  return raw || "File";
}

export async function renderInboxView(root, ctx) {
  const discardBlankInit = ctx.lastStatus?.discard_blank_default !== false;
  root.innerHTML = `
    <div class="page-header">
      <h1>📥 Ingresso Documenti &amp; Coda Gemini Flash</h1>
      <div class="inline-row">
        <button type="button" id="btnCopyQueueSummary" class="sm icon-btn" title="Copia esito lotto e coda" aria-label="Copia esito lotto e coda">📋</button>
        <button type="button" id="btnRetryFailed" class="warn sm icon-btn" title="Riprova file con errore" aria-label="Riprova file con errore">↻</button>
        <button type="button" id="btnRefreshQueue" class="sm icon-btn" title="Aggiorna coda" aria-label="Aggiorna coda">🔄</button>
      </div>
    </div>

    <div id="inboxApiBanner" class="hidden"></div>

    <div class="panel" style="margin-bottom:12px;">
      <div class="inline-row" style="justify-content:space-between;flex-wrap:wrap;gap:12px;">
        <div class="inline-row" style="flex-wrap:wrap;gap:14px;">
          <strong>Modalità di ingresso:</strong>
          <label class="inline-row" style="gap:5px;cursor:pointer;">
            <input type="radio" name="intakeMode" value="SINGOLO" id="modeSingolo" style="width:auto;" />
            <span>📄 Documento singolo (1 file = 1 documento unico)</span>
          </label>
          <label class="inline-row" style="gap:5px;cursor:pointer;">
            <input type="radio" name="intakeMode" value="PLICO" id="modePlico" checked style="width:auto;" />
            <span>📚 Plico scansionato (più documenti nello stesso PDF)</span>
          </label>
        </div>
        <label class="inline-row" style="gap:5px;cursor:pointer;">
          <input type="checkbox" id="chkDiscardBlank" ${discardBlankInit ? "checked" : ""} style="width:auto;" />
          <span>Scarta fogli bianchi (retro vuoto)</span>
        </label>
      </div>
      <div class="hint" style="margin-top:6px;">
        Entrambe le modalità eseguono sempre in locale (a costo zero) il controllo qualità, orientamento, fogli bianchi e divisione automatica dei blocchi grandi.
      </div>
    </div>

    <div id="inboxDropzone" class="dropzone-card" role="button" tabindex="0" aria-label="Carica PDF, XML o P7M">
      <div class="dropzone-compact-main">
        <span class="dropzone-compact-ico">📄</span>
        <div>
          <span class="dropzone-compact-title">Carica uno o più PDF, XML, P7M o ZIP</span>
          <span class="hint"> · Clicca o trascina i file ovunque nella finestra (lettura XML/P7M, ZIP e precontrollo locale gratuiti)</span>
        </div>
      </div>
      <span class="btn-inline sm primary dropzone-compact-cta">Scegli file</span>
      <input id="batchUploadInput" type="file" accept=".pdf,.xml,.p7m,.zip,application/pdf,application/xml,text/xml,application/zip,application/x-zip-compressed" multiple class="hidden" />
    </div>

    <div id="precheckPanel" class="panel ${precheckData ? "" : "hidden"}" style="border-left:4px solid var(--primary);"></div>
    <div id="lastBatchBox" class="panel ${lastBatchSummary ? "" : "hidden"}"></div>

    <div class="cards-grid" id="queueKpiGrid">
      <div class="stat-card"><div class="hint">In coda</div><div class="stat-val" id="qPending">0</div></div>
      <div class="stat-card"><div class="hint">In elaborazione</div><div class="stat-val" id="qRunning">0</div></div>
      <div class="stat-card"><div class="hint">Completati</div><div class="stat-val" style="color:var(--ok);" id="qDone">0</div></div>
      <div class="stat-card"><div class="hint">Duplicati saltati</div><div class="stat-val" style="color:var(--warn);" id="qDup">0</div></div>
      <div class="stat-card"><div class="hint">Filtrati in locale</div><div class="stat-val" style="color:var(--muted);" id="qFiltered">0</div></div>
      <div class="stat-card"><div class="hint">Errori</div><div class="stat-val" style="color:var(--err);" id="qErr">0</div></div>
    </div>

    <div class="panel">
      <div class="page-header" style="margin-bottom:8px;">
        <strong>Coda persistente (ordine cronologico)</strong>
        <div class="inline-row" style="gap:8px;flex-wrap:wrap;">
          <button type="button" id="btnStopQueue" class="warn sm hidden">⏹ Ferma coda</button>
          <span id="workerBadge" class="badge info">IN ATTESA</span>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>#</th><th>Plico</th><th>File</th><th>Data locale</th><th>Tipo file</th><th>Stato</th><th>Esito / Motivo locale</th><th>Azioni / Documenti</th>
            </tr>
          </thead>
          <tbody id="queueTbody"></tbody>
        </table>
      </div>
    </div>
  `;

  const input = document.getElementById("batchUploadInput");
  const dropzone = document.getElementById("inboxDropzone");
  dropzone?.addEventListener("click", () => input?.click());
  dropzone?.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      input?.click();
    }
  });
  input?.addEventListener("change", async (e) => {
    const files = Array.from(e.target.files || []);
    if (files.length) await handleBatchUpload(files, ctx);
    e.target.value = "";
  });

  document.getElementById("chkDiscardBlank")?.addEventListener("change", async () => {
    if (pendingFiles.length) await runPrecheckOnly(pendingFiles, ctx);
  });

  document.getElementById("btnCopyQueueSummary")?.addEventListener("click", (e) => {
    const lines = ["=== ESITO LOTTO & CODA INGRESSO ==="];
    if (lastBatchSummary) {
      const s = lastBatchSummary.summary || {};
      lines.push(
        `Ultimo lotto (${lastBatchSummary.batch_id || "locale"}): ${lastBatchSummary.message || ""}`,
        `Ricevuti=${s.total_received ?? 0} | Pronti AI=${s.ready_for_ai ?? 0} | Duplicati=${s.duplicates_skipped ?? 0} | Scartati=${(s.invalid_rejected ?? 0) + (s.irrelevant_filtered ?? 0)}`,
        ""
      );
    }
    const q = lastQueueSnapshot || {};
    const c = q.counts || {};
    lines.push(
      `Coda: in_coda=${c.in_coda ?? 0} | in_elab=${c.in_elaborazione ?? 0} | completati=${c.completati ?? 0} | duplicati=${c.duplicati ?? 0} | filtrati=${c.scartati_locali ?? 0} | errori=${c.errori ?? 0}`
    );
    for (const j of (q.jobs || []).slice(0, 50)) {
      const reason = j.error_message ? `Errore: ${j.error_message}` : (j.local_reason || "");
      lines.push(`- #${j.id} | ${j.batch_id || "--"} | ${j.filename} | ${j.doc_date_local || "--"} | ${j.status}${reason ? ` | ${reason}` : ""}`);
    }
    copyText(lines.join("\n"), e.currentTarget, "Esito lotto/coda copiato negli appunti");
  });

  document.getElementById("btnRefreshQueue")?.addEventListener("click", () => refreshInboxQueue(ctx));
  document.getElementById("btnStopQueue")?.addEventListener("click", (e) =>
    withBusy(e.currentTarget, async () => {
      const res = await apiPostJson("/api/queue/stop");
      toast(res.message || "Stop richiesto: arresto al termine del file corrente.");
      broadcastEvent("QUEUE_UPDATED");
      await refreshInboxQueue(ctx);
    })
  );
  document.getElementById("btnRetryFailed")?.addEventListener("click", (e) =>
    withBusy(e.currentTarget, async () => {
      const res = await apiPostJson("/api/queue/retry-failed");
      toast(res.message || "Retry avviato");
      broadcastEvent("QUEUE_UPDATED");
      await refreshInboxQueue(ctx);
    })
  );

  renderPrecheckPanel(ctx);
  renderLastBatchBox();
  await refreshInboxQueue(ctx);
}

function getSelectedIntakeMode() {
  const checked = document.querySelector('input[name="intakeMode"]:checked');
  return checked ? checked.value : "PLICO";
}

function buildSkipPagesMap() {
  const map = {};
  for (const [k, decision] of Object.entries(poorPageDecisions)) {
    if (decision !== "DISCARD") continue;
    const sep = k.lastIndexOf("::");
    if (sep <= 0) continue;
    const fname = k.slice(0, sep);
    const pno = Number(k.slice(sep + 2));
    if (!Number.isFinite(pno) || pno <= 0) continue;
    if (!map[fname]) map[fname] = [];
    map[fname].push(pno);
  }
  return map;
}

async function runPrecheckOnly(files, ctx) {
  const discardBlank = document.getElementById("chkDiscardBlank")?.checked ?? true;
  updateActivityBanner("PRECONTROLLO", `Precontrollo qualità locale su ${files.length} PDF...`, 15, true);
  try {
    const res = await apiPrecheckBatch(files, { discardBlank });
    pendingFiles = files;
    precheckData = res;
    poorPageDecisions = {};
    for (const f of res.files || []) {
      for (const pp of f.poor_pages || []) {
        poorPageDecisions[`${f.filename}::${pp.page_number}`] = "SEND";
      }
    }
    const modeRadio = document.getElementById(res.recommended_mode === "SINGOLO" ? "modeSingolo" : "modePlico");
    if (modeRadio) modeRadio.checked = true;

    updateActivityBanner("PRONTO", "Precontrollo locale completato.", 0, false);
    renderPrecheckPanel(ctx);
    return res;
  } catch (err) {
    updateActivityBanner("ERRORE", err.message, 0, true);
    toast(`Errore precontrollo: ${err.message}`);
    return null;
  }
}

function renderPrecheckFileCard(f, skipMap, { allowRemove }) {
  const removeBtn = allowRemove
    ? `<button type="button" class="sm icon-btn" data-remove-file="${esc(f.filename)}" title="Rimuovi ${esc(f.filename)} dal precontrollo" aria-label="Rimuovi ${esc(f.filename)}">✕</button>`
    : "";

  if (!f.ok) {
    const rawErr = String(f.error || "File non valido");
    const prefix = `${f.filename}:`;
    const cleanErr = rawErr.toLowerCase().startsWith(prefix.toLowerCase())
      ? rawErr.slice(prefix.length).trim()
      : rawErr;
    return `<div class="alert-note critical" style="margin:6px 0;justify-content:space-between;"><span>⛔ <strong>${esc(f.filename)}</strong>: ${esc(cleanErr)}</span>${removeBtn}</div>`;
  }
  if (f.ignored_metadata) {
    return `<div class="alert-note" style="margin:6px 0;justify-content:space-between;"><span>ℹ️ <strong>${esc(f.filename)}</strong> <span class="badge info">${esc(pdfKindLabel(f.pdf_kind))}</span> — ${esc(f.info_reason || "Ignorato in locale a 0 €.")}</span>${removeBtn}</div>`;
  }
  const fileSkipped = (skipMap[f.filename] || []).length;
  const fileUseful = Math.max(0, (f.useful_pages || 0) - fileSkipped);
  const largeNotice = f.is_large_batch
    ? `<div class="alert-note" style="margin:6px 0;"><span>⚠️</span><span><strong>Blocco grande</strong> (${f.total_pages} pag., ${f.size_mb} MB): verrà diviso automaticamente in locale in <strong>${(f.suggested_chunks || []).length || 1} sotto-blocchi</strong> (tempo stimato ~${f.estimated_seconds}s).</span></div>`
    : "";
  const dupNotice = f.is_duplicate
    ? `<div class="hint" style="color:var(--warn);">Già presente in archivio come documento #${f.duplicate_doc_id} (verrà saltato).</div>`
    : "";
  const orientNotice = (f.orientation_warnings || []).length
    ? `<div class="hint">Orientamento: ${(f.orientation_warnings || []).map((o) => esc(o.warning)).join(" · ")}</div>`
    : "";

  const poorRows = (f.poor_pages || []).map((pp) => {
    const key = `${f.filename}::${pp.page_number}`;
    const dec = poorPageDecisions[key] || "SEND";
    return `
      <div class="inline-row" style="justify-content:space-between;padding:6px 8px;margin-top:4px;border:1px solid var(--border);border-radius:6px;flex-wrap:wrap;gap:6px;">
        <span>⚠️ <strong>Pag. ${pp.page_number}</strong> — ${esc(pp.warning)}</span>
        <div class="inline-row">
          <button type="button" class="sm ${dec === "DISCARD" ? "err" : ""}" data-poor-key="${esc(key)}" data-poor-act="DISCARD">🗑️ Scarta dal plico</button>
          <button type="button" class="sm ${dec === "SEND" ? "primary" : ""}" data-poor-key="${esc(key)}" data-poor-act="SEND">▶ Invia comunque a Gemini</button>
        </div>
      </div>
    `;
  }).join("");

  return `
    <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;margin:8px 0;">
      <div class="inline-row" style="justify-content:space-between;flex-wrap:wrap;gap:6px;">
        <div class="inline-row" style="gap:6px;flex-wrap:wrap;">
          <strong>${esc(f.filename)}</strong>
          <span class="badge info">${esc(pdfKindLabel(f.pdf_kind))}</span>
        </div>
        <div class="inline-row" style="gap:8px;flex-wrap:wrap;">
          <span class="hint">
            Pagine utili: <strong>${fileUseful}</strong> / ${f.total_pages}
            ${f.blank_count ? ` · Fogli bianchi esclusi: <strong>${f.blank_count}</strong>` : ""}
            ${fileSkipped ? ` · Scartate da te: <strong>${fileSkipped}</strong>` : ""}
            · ${f.size_mb} MB
          </span>
          ${removeBtn}
        </div>
      </div>
      ${dupNotice}
      ${largeNotice}
      ${orientNotice}
      ${poorRows}
    </div>
  `;
}

function renderPrecheckPanel(ctx) {
  const box = document.getElementById("precheckPanel");
  if (!box) return;
  if (!precheckData || !pendingFiles.length) {
    box.classList.add("hidden");
    box.innerHTML = "";
    syncPrecheckGuards(ctx);
    return;
  }
  syncPrecheckGuards(ctx);

  const skipMap = buildSkipPagesMap();
  const discardedManualCount = Object.values(skipMap).reduce((acc, arr) => acc + arr.length, 0);
  const t = precheckData.totals || {};
  const usefulAfterManual = Math.max(0, (t.useful_pages || 0) - discardedManualCount);

  const zipGroups = new Map();
  const standaloneHtml = [];
  for (const f of precheckData.files || []) {
    if (f.zip_source) {
      if (!zipGroups.has(f.zip_source)) zipGroups.set(f.zip_source, []);
      zipGroups.get(f.zip_source).push(f);
    } else {
      standaloneHtml.push(renderPrecheckFileCard(f, skipMap, { allowRemove: !f.ignored_metadata }));
    }
  }
  const zipHtml = Array.from(zipGroups.entries()).map(([zipName, items]) => {
    const inner = items.map((f) => renderPrecheckFileCard(f, skipMap, { allowRemove: false })).join("");
    return `
      <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;margin:8px 0;">
        <div class="inline-row" style="justify-content:space-between;flex-wrap:wrap;gap:6px;margin-bottom:6px;">
          <div class="inline-row" style="gap:6px;flex-wrap:wrap;">
            <strong>📦 Pacchetto: ${esc(zipName)}</strong>
            <span class="badge info">${items.length} file</span>
          </div>
          <button type="button" class="sm icon-btn" data-remove-file="${esc(zipName)}" title="Rimuovi pacchetto ${esc(zipName)} dal precontrollo" aria-label="Rimuovi pacchetto ${esc(zipName)}">✕</button>
        </div>
        ${inner}
      </div>
    `;
  });
  const filesHtml = [...zipHtml, ...standaloneHtml].join("");

  const aiMissing = isAiKeyMissing(ctx);
  const confirmLabel = aiMissing
    ? `📥 Metti in coda in attesa (${usefulAfterManual} pag. utili)`
    : `🚀 Avvia elaborazione (${usefulAfterManual} pag. utili)`;
  const confirmBtnCls = aiMissing ? "warn sm" : "primary sm";
  box.classList.remove("hidden");
  box.innerHTML = `
    <div class="inline-row" style="justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
      <strong>🔍 Precontrollo pronto — in attesa di tua conferma (${t.files || 0} file · Pagine utili: ${usefulAfterManual})</strong>
      <div class="inline-row">
        <button type="button" id="btnCancelPrecheck" class="sm err">Annulla</button>
        <button type="button" id="btnConfirmUpload" class="${confirmBtnCls}">${confirmLabel}</button>
      </div>
    </div>
    ${filesHtml}
  `;

  box.querySelectorAll("[data-poor-key]").forEach((btn) => {
    btn.addEventListener("click", () => {
      poorPageDecisions[btn.dataset.poorKey] = btn.dataset.poorAct;
      renderPrecheckPanel(ctx);
    });
  });

  box.querySelectorAll("[data-remove-file]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const targetName = btn.dataset.removeFile;
      pendingFiles = pendingFiles.filter((pf) => pf.name !== targetName);
      if (!pendingFiles.length) {
        precheckData = null;
        poorPageDecisions = {};
        renderPrecheckPanel(ctx);
        return;
      }
      await runPrecheckOnly(pendingFiles, ctx);
    });
  });

  document.getElementById("btnCancelPrecheck")?.addEventListener("click", () => {
    pendingFiles = [];
    precheckData = null;
    poorPageDecisions = {};
    renderPrecheckPanel(ctx);
  });

  document.getElementById("btnConfirmUpload")?.addEventListener("click", (e) =>
    withBusy(e.currentTarget, async () => {
      await executeConfirmedUpload(pendingFiles, ctx);
    })
  );
}

function renderLastBatchBox() {
  const box = document.getElementById("lastBatchBox");
  if (!box || !lastBatchSummary) return;
  const s = lastBatchSummary.summary || {};
  box.classList.remove("hidden");
  box.innerHTML = `
    <div style="font-weight:700;margin-bottom:6px;">📋 Esito scrematura locale ultimo lotto (${esc(lastBatchSummary.batch_id || "locale")})</div>
    <div style="margin-bottom:8px;">${esc(lastBatchSummary.message)}</div>
    <div class="hint">
      Ricevuti: <strong>${s.total_received ?? 0}</strong> |
      Ordinati per Gemini Flash: <strong>${s.ready_for_ai ?? 0}</strong> |
      Duplicati fermati in locale: <strong>${s.duplicates_skipped ?? 0}</strong> |
      Non validi / Non pertinenti: <strong>${(s.invalid_rejected ?? 0) + (s.irrelevant_filtered ?? 0)}</strong>
    </div>
  `;
}

async function executeConfirmedUpload(files, ctx) {
  const intakeMode = getSelectedIntakeMode();
  const discardBlank = document.getElementById("chkDiscardBlank")?.checked ?? true;
  const skipPagesMap = buildSkipPagesMap();
  updateActivityBanner("SCREMATURA_LOCALE", `Invio e scrematura locale di ${files.length} PDF...`, 25, true);
  try {
    const res = await apiUploadBatch(files, {
      intakeMode,
      splitScanned: intakeMode !== "SINGOLO",
      discardBlank,
      skipPagesMap,
    });
    pendingFiles = [];
    precheckData = null;
    poorPageDecisions = {};
    lastBatchSummary = res;
    syncPrecheckGuards(ctx);
    if ((res.summary?.ready_for_ai ?? 0) === 0) {
      updateActivityBanner("PRONTO", "", 0, false);
    }
    renderPrecheckPanel(ctx);
    renderLastBatchBox();
    toast(res.message || "Lotto accodato");
    broadcastEvent("QUEUE_UPDATED", { batch_id: res.batch_id });
    if (ctx.refreshStatus) await ctx.refreshStatus();
    if (document.getElementById("queueTbody")) await refreshInboxQueue(ctx);
    if (res && res.missing_api_key) {
      updateActivityBanner("IN_ATTESA_API", res.message || "Manca la chiave Gemini AI.", 0, false);
    }
  } catch (err) {
    updateActivityBanner("ERRORE", err.message, 0, true);
    toast(`Errore caricamento: ${err.message}`);
  }
}

export async function handleBatchUpload(files, ctx) {
  let targetFiles = Array.from(files || []);
  const wasIncremental = hasActivePrecheck();
  if (wasIncremental) {
    const merged = [...pendingFiles];
    const seen = new Set(merged.map((f) => `${f.name}::${f.size}`));
    for (const f of targetFiles) {
      const key = `${f.name}::${f.size}`;
      if (!seen.has(key)) {
        seen.add(key);
        merged.push(f);
      }
    }
    targetFiles = merged;
  }
  const pre = await runPrecheckOnly(targetFiles, ctx);
  if (!pre) return;
  // Se non ci sono avvisi (nessun blocco grande, nessun foglio bianco/scarso, nessun file invalido), avvia subito!
  if (!wasIncremental && !pre.has_warnings) {
    await executeConfirmedUpload(targetFiles, ctx);
  } else {
    const actionTxt = isAiKeyMissing(ctx) ? "Metti in coda in attesa" : "Avvia elaborazione";
    toast(wasIncremental ? `Aggiunti file al precontrollo (${targetFiles.length} totali).` : `Controlla gli avvisi del precontrollo locale e premi ${actionTxt}.`);
  }
}

export async function refreshInboxQueue(ctx) {
  const tb = document.getElementById("queueTbody");
  if (!tb) return;
  try {
    const d = await apiJson("/api/queue?limit=120");
    lastQueueSnapshot = d;
    const c = d.counts || {};
    const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = String(v ?? 0); };
    setTxt("qPending", c.in_coda);
    setTxt("qRunning", c.in_elaborazione);
    setTxt("qDone", c.completati);
    setTxt("qDup", c.duplicati);
    setTxt("qFiltered", c.scartati_locali);
    setTxt("qErr", c.errori);

    const wb = document.getElementById("workerBadge");
    if (wb) {
      if (d.worker_running && d.stop_requested) {
        wb.textContent = "ARRESTO DOPO FILE CORRENTE";
        wb.className = "badge warn";
      } else if (d.worker_running) {
        wb.textContent = "WORKER ATTIVO";
        wb.className = "badge info";
      } else {
        wb.textContent = "CODA IN ATTESA";
        wb.className = "badge ok";
      }
    }
    const stopBtn = document.getElementById("btnStopQueue");
    if (stopBtn) {
      stopBtn.classList.toggle("hidden", !d.worker_running);
      stopBtn.disabled = Boolean(d.stop_requested);
      stopBtn.textContent = d.stop_requested ? "⏳ Arresto in corso..." : "⏹ Ferma coda";
    }

    const jobs = d.jobs || [];
    const apiBanner = document.getElementById("inboxApiBanner");
    if (apiBanner) {
      const keySrc = String(ctx.lastStatus?.api_key_source || "NONE").toUpperCase();
      const missingKeyJobs = jobs.filter((j) => j.is_missing_key_error).length;
      const pendingJobs = Number(c.in_coda || 0);
      if (keySrc === "NONE" || !keySrc) {
        apiBanner.className = "alert-note";
        apiBanner.style.marginBottom = "12px";
        apiBanner.innerHTML = `
          <span class="alert-note-ico">⚠️</span>
          <span class="alert-note-text">
            <strong>Chiave Gemini AI non configurata.</strong> I PDF caricati verranno controllati e messi in attesa in coda (nessuna perdita di file). Inserisci la chiave in
            <a href="/impostazioni" data-nav="/impostazioni"><strong>Impostazioni → Comportamento AI</strong></a> per avviare la lettura.
          </span>
        `;
        if (ctx.bindNavLinks) ctx.bindNavLinks(apiBanner);
      } else if (!d.worker_running && (pendingJobs > 0 || missingKeyJobs > 0)) {
        const totReady = pendingJobs + missingKeyJobs;
        apiBanner.className = "alert-note";
        apiBanner.style.marginBottom = "12px";
        apiBanner.style.justifyContent = "space-between";
        apiBanner.style.flexWrap = "wrap";
        apiBanner.innerHTML = `
          <div class="alert-note-msg">
            <span class="alert-note-ico">▶️</span>
            <span class="alert-note-text">
              Ci sono <strong>${totReady} file pronti</strong> da elaborare (${pendingJobs} in coda, ${missingKeyJobs} fermati per chiave mancante). Eventuali altri errori resteranno fermi.
            </span>
          </div>
          <button type="button" id="btnStartReadyQueue" class="sm primary">▶ Avvia elaborazione ora</button>
        `;
        document.getElementById("btnStartReadyQueue")?.addEventListener("click", (e) =>
          withBusy(e.currentTarget, async () => {
            const startRes = await apiPostJson("/api/queue/start-ready");
            toast(startRes.message || "Elaborazione avviata");
            broadcastEvent("QUEUE_UPDATED");
            await refreshInboxQueue(ctx);
          })
        );
      } else {
        apiBanner.className = "hidden";
        apiBanner.innerHTML = "";
      }
    }

    tb.innerHTML = jobs.map((j) => {
      const docLinks = (j.result_doc_ids || []).map((id) =>
        `<a href="/documenti/${id}" data-nav="/documenti/${id}">#${id}</a> ` +
        `<button type="button" class="sm nav-popout" data-open-doc="${id}" title="Apri documento #${id} in nuova finestra">↗</button>`
      ).join(" ");
      const forceBtn = j.can_force_send
        ? `<button type="button" class="sm primary" data-force-job="${j.id}">▶ Forza invio a Gemini</button>`
        : "";
      const canDiscard = j.status === "IN_CODA" || j.status === "ERRORE";
      const discardBtn = canDiscard
        ? `<button type="button" class="sm" data-discard-job="${j.id}" data-discard-name="${esc(j.filename)}" title="Togli questo file dalla coda">🗑️ Togli</button>`
        : "";
      const actionsHtml = [forceBtn, discardBtn, docLinks].filter(Boolean).join(" ") || "--";
      const reason = j.error_message ? `Errore: ${j.error_message}` : (j.local_reason || "");
      const kindTxt = j.source_type && j.source_type !== "PDF"
        ? pdfKindLabel(j.source_type)
        : (j.is_scanned ? "Scansione" : "PDF nativo");
      const batchTxt = j.batch_id ? `<span class="badge info" title="Codice univoco plico">${esc(j.batch_id)}</span>` : "--";
      return `
        <tr>
          <td>#${j.id}</td>
          <td>${batchTxt}</td>
          <td><strong>${esc(j.filename)}</strong></td>
          <td>${esc(j.doc_date_local || "--")}</td>
          <td>${esc(kindTxt)}</td>
          <td><span class="badge ${statusBadgeClass(j.status)}">${esc(j.status)}</span></td>
          <td style="max-width:340px;">${esc(reason)}</td>
          <td>${actionsHtml}</td>
        </tr>
      `;
    }).join("") || `<tr><td colspan="8" class="hint" style="text-align:center;padding:18px;">Nessun file in coda. Trascina uno o più PDF per iniziare.</td></tr>`;

    tb.querySelectorAll("[data-open-doc]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        openInNewWindow(`/documenti/${btn.dataset.openDoc}`);
      });
    });
    tb.querySelectorAll("[data-force-job]").forEach((btn) => {
      btn.addEventListener("click", (e) =>
        withBusy(e.currentTarget, async () => {
          const res = await apiPostJson(`/api/jobs/${btn.dataset.forceJob}/force-send`);
          toast(res.message || "Invio forzato avviato");
          broadcastEvent("QUEUE_UPDATED");
          await refreshInboxQueue(ctx);
        })
      );
    });
    tb.querySelectorAll("[data-discard-job]").forEach((btn) => {
      btn.addEventListener("click", (e) =>
        withBusy(e.currentTarget, async () => {
          const fname = btn.dataset.discardName || `#${btn.dataset.discardJob}`;
          const ok = await showConfirm(
            "Togli file dalla coda",
            `Vuoi togliere "${fname}" dalla coda di elaborazione? Il file verrà segnato come scartato in locale.`
          );
          if (!ok) return;
          const res = await apiPostJson(`/api/jobs/${btn.dataset.discardJob}/discard`);
          toast(res.message || "File tolto dalla coda");
          broadcastEvent("QUEUE_UPDATED");
          await refreshInboxQueue(ctx);
        })
      );
    });
    if (ctx.bindNavLinks) ctx.bindNavLinks(tb);
  } catch (err) {
    toast(`Errore coda: ${err.message}`);
  }
}
