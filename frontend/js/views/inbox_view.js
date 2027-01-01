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
      if (window.location.pathname === "/ingresso" && hasActivePrecheck()) { e.preventDefault(); e.returnValue = ""; }
    });
  }
  if (!ctx?.setBeforeLeaveGuard || !ctx?.clearBeforeLeaveGuard) return;
  if (!hasActivePrecheck()) { ctx.clearBeforeLeaveGuard(); return; }
  ctx.setBeforeLeaveGuard(async () => {
    const leave = await showConfirm("Precontrollo non inviato", "Hai file controllati che non hai ancora messo in coda. Se esci o ricarichi dovrai selezionarli di nuovo. Vuoi uscire comunque?");
    if (leave) { pendingFiles = []; precheckData = null; poorPageDecisions = {}; }
    return leave;
  });
}

function fileFingerprint(f) {
  return `${String(f?.name || "")}::${Number(f?.size || 0)}::${Number(f?.lastModified || 0)}`;
}

function mergePendingFiles(existing, incoming) {
  const seen = new Set((existing || []).map(fileFingerprint));
  const merged = [...(existing || [])];
  let added = 0;
  let skipped = 0;
  for (const f of incoming || []) {
    const fp = fileFingerprint(f);
    if (seen.has(fp)) {
      skipped += 1;
      continue;
    }
    seen.add(fp);
    merged.push(f);
    added += 1;
  }
  return { merged, added, skipped };
}

function pdfKindLabel(raw) {
  const k = String(raw || "").toUpperCase();
  if (k === "FATTURAPA_XML") return "FatturaPA XML";
  if (k === "FATTURAPA_P7M") return "FatturaPA P7M";
  if (k === "METADATI_SDI") return "Metadati SDI";
  if (k === "NON_VALIDO") return "Non valido";
  if (k === "PDF_NATIVO" || k === "PDF") return "PDF nativo";
  if (k === "SCANSIONE") return "Scansione";
  if (k === "MISTO") return "Misto";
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

    <div id="inboxDropzone" class="dropzone-card" role="button" tabindex="0" aria-label="Carica PDF, XML, P7M o ZIP">
      <div class="dropzone-compact-main">
        <span class="dropzone-compact-ico">📄</span>
        <div>
          <span class="dropzone-compact-title">Carica uno o più PDF, XML, P7M o ZIP</span>
          <span class="hint"> · Clicca o trascina i file ovunque nella finestra (lettura XML/P7M, estrazione ZIP e precontrollo locale gratuiti)</span>
        </div>
      </div>
      <span class="btn-inline sm primary dropzone-compact-cta">Scegli file</span>
      <input id="batchUploadInput" type="file" accept=".pdf,.xml,.p7m,.zip,application/pdf,application/xml,text/xml,application/zip" multiple class="hidden" />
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
          <span id="deferredCountBadge" class="badge warn hidden">0 posticipati</span>
          <span id="workerBadge" class="badge info">IN ATTESA</span>
        </div>
      </div>
      <div id="queueActivityNotice" class="alert-note hidden" style="margin-bottom:8px;"></div>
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
  renderLastBatchBox(ctx);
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

  const pendingByName = new Set(pendingFiles.map((pf) => pf.name));
  const noticesHtml = (precheckData.notices || []).map((n) => (
    `<div class="alert-note" style="margin:4px 0;"><span>ℹ️</span><span>${esc(n)}</span></div>`
  )).join("");

  const filesHtml = (precheckData.files || []).map((f) => {
    const canRemove = pendingByName.has(f.filename);
    const removeBtn = canRemove
      ? `<button type="button" class="sm icon-btn" data-remove-file="${esc(f.filename)}" title="Togli ${esc(f.filename)} dal precontrollo" aria-label="Togli ${esc(f.filename)}">✕</button>`
      : "";
    if (f.ignored_info) {
      return `<div class="alert-note" style="margin:6px 0;justify-content:space-between;align-items:center;"><span>ℹ️ <strong>${esc(f.filename)}</strong> <span class="badge info">${esc(pdfKindLabel(f.pdf_kind))}</span> — ${esc(f.info_message || "File informativo ignorato automaticamente.")}</span>${removeBtn}</div>`;
    }
    if (!f.ok) {
      const rawErr = String(f.error || "File non valido");
      const prefix = `${f.filename}:`;
      const cleanErr = rawErr.toLowerCase().startsWith(prefix.toLowerCase())
        ? rawErr.slice(prefix.length).trim()
        : rawErr;
      return `<div class="alert-note critical" style="margin:6px 0;justify-content:space-between;align-items:center;"><span>⛔ <strong>${esc(f.filename)}</strong>: ${esc(cleanErr)}</span>${removeBtn}</div>`;
    }
    const fileSkipped = (skipMap[f.filename] || []).length;
    const fileUseful = Math.max(0, (f.useful_pages || 0) - fileSkipped);
    const largeNotice = f.is_large_batch
      ? `<div class="alert-note" style="margin:6px 0;"><span>⚠️</span><span><strong>Blocco grande</strong> (${f.total_pages} pag., ${f.size_mb} MB): verrà diviso automaticamente in locale in <strong>${(f.suggested_chunks || []).length || 1} sotto-blocchi</strong> (tempo stimato ~${f.estimated_seconds}s).</span></div>`
      : "";
    const dupNotice = f.is_duplicate
      ? `<div class="hint" style="color:var(--warn);">Già presente in archivio come documento #${f.duplicate_doc_id} (verrà saltato).</div>`
      : f.in_trash
        ? `<div class="alert-note" style="margin:6px 0;justify-content:space-between;flex-wrap:wrap;">
             <span class="alert-note-msg"><span class="alert-note-ico">🗑️</span><span class="alert-note-text">File identico già presente nel <strong>Cestino</strong> (#${f.trashed_doc_id}). Vuoi ripristinarlo invece di caricarne un'altra copia?</span></span>
             <button type="button" class="sm ok" data-restore-trash-id="${f.trashed_doc_id}">↩ Ripristina dal Cestino</button>
           </div>`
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
          <div>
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
  }).join("");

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
    ${noticesHtml}
    ${filesHtml}
  `;

  box.querySelectorAll("[data-restore-trash-id]").forEach((btn) => {
    btn.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
      const tid = btn.dataset.restoreTrashId;
      try {
        await apiPostJson(`/api/trash/${tid}/restore`);
        toast(`Documento #${tid} ripristinato dal Cestino`);
        broadcastEvent("DOC_UPDATED", { id: Number(tid) });
        if (ctx.refreshStatus) await ctx.refreshStatus();
        await runPrecheckOnly(pendingFiles, ctx);
      } catch (err) {
        toast(err?.message || "Ripristino dal Cestino non riuscito", "warn");
      }
    }));
  });

  box.querySelectorAll("[data-remove-file]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const targetName = btn.dataset.removeFile;
      pendingFiles = pendingFiles.filter((pf) => pf.name !== targetName);
      for (const k of Object.keys(poorPageDecisions)) {
        if (k.startsWith(`${targetName}::`)) delete poorPageDecisions[k];
      }
      if (!pendingFiles.length) {
        precheckData = null;
        poorPageDecisions = {};
        renderPrecheckPanel(ctx);
      } else {
        await runPrecheckOnly(pendingFiles, ctx);
      }
    });
  });

  box.querySelectorAll("[data-poor-key]").forEach((btn) => {
    btn.addEventListener("click", () => {
      poorPageDecisions[btn.dataset.poorKey] = btn.dataset.poorAct;
      renderPrecheckPanel(ctx);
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

function renderLastBatchBox(ctx) {
  const box = document.getElementById("lastBatchBox");
  if (!box || !lastBatchSummary) return;
  const s = lastBatchSummary.summary || {};
  const batchId = String(lastBatchSummary.batch_id || "");
  const createdIds = [];
  if (batchId && lastQueueSnapshot?.jobs) {
    for (const j of lastQueueSnapshot.jobs) {
      if (String(j.batch_id || "") !== batchId) continue;
      for (const did of j.result_doc_ids || []) {
        if (!createdIds.includes(did)) createdIds.push(did);
      }
    }
  }
  const doneLocalOnly = (s.ready_for_ai ?? 0) === 0 && (createdIds.length > 0 || (s.duplicates_skipped ?? 0) < (s.total_received ?? 0));
  const titleTxt = doneLocalOnly
    ? `✅ Elaborato subito in locale — costo AI zero (${esc(batchId || "locale")})`
    : `📋 Esito scrematura locale ultimo lotto (${esc(batchId || "locale")})`;
  box.style.borderLeft = doneLocalOnly ? "4px solid var(--ok)" : "";
  const docLinksHtml = createdIds.length
    ? `<div class="inline-row" style="gap:8px;flex-wrap:wrap;margin:8px 0;"><strong>Documenti pronti in archivio:</strong> ${createdIds.map((id) => `<a href="/documenti/${id}" data-nav="/documenti/${id}" class="btn-inline sm primary">Apri #${id} →</a>`).join(" ")}</div>`
    : "";
  box.classList.remove("hidden");
  box.innerHTML = `
    <div style="font-weight:700;margin-bottom:6px;">${titleTxt}</div>
    <div style="margin-bottom:6px;">${esc(lastBatchSummary.message)}</div>
    ${docLinksHtml}
    <div class="hint">
      Ricevuti: <strong>${s.total_received ?? 0}</strong> |
      In coda per AI: <strong>${s.ready_for_ai ?? 0}</strong> |
      Duplicati fermati in locale: <strong>${s.duplicates_skipped ?? 0}</strong> |
      Metadati / scartati: <strong>${(s.invalid_rejected ?? 0) + (s.irrelevant_filtered ?? 0)}</strong>
    </div>
  `;
  if (ctx?.bindNavLinks) ctx.bindNavLinks(box);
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
    broadcastEvent("QUEUE_UPDATED", { batch_id: res.batch_id });
    if (ctx.refreshStatus) await ctx.refreshStatus();
    if (document.getElementById("queueTbody")) await refreshInboxQueue(ctx);
    renderLastBatchBox(ctx);
    const createdNow = [];
    for (const j of lastQueueSnapshot?.jobs || []) {
      if (String(j.batch_id || "") !== String(res.batch_id || "")) continue;
      for (const did of j.result_doc_ids || []) {
        if (!createdNow.includes(did)) createdNow.push(did);
      }
    }
    if ((res.summary?.ready_for_ai ?? 0) === 0 && createdNow.length) {
      toast(`✅ Elaborato subito in locale! Creati: ${createdNow.map((id) => `#${id}`).join(", ")} (vedi Archivio Documenti).`);
    } else {
      toast(res.message || "Lotto accodato");
    }
    if (res && res.missing_api_key) {
      updateActivityBanner("IN_ATTESA_API", res.message || "Manca la chiave Gemini AI.", 0, false);
    }
  } catch (err) {
    updateActivityBanner("ERRORE", err.message, 0, true);
    toast(`Errore caricamento: ${err.message}`);
  }
}

export async function handleBatchUpload(files, ctx) {
  let targetFiles = files;
  if (hasActivePrecheck()) {
    const { merged, added, skipped } = mergePendingFiles(pendingFiles, files);
    targetFiles = merged;
    if (added > 0) {
      toast(`Aggiunti ${added} file al precontrollo${skipped ? ` (${skipped} già presenti saltati)` : ""}.`);
    } else if (skipped > 0) {
      toast("File già presenti nel precontrollo.");
      return;
    }
  }
  const pre = await runPrecheckOnly(targetFiles, ctx);
  if (!pre) return;
  // Se non ci sono avvisi (nessun blocco grande, nessun foglio bianco/scarso, nessun file invalido, nessuna nota zip), avvia subito!
  if (!pre.has_warnings && !(pre.notices || []).length) {
    await executeConfirmedUpload(targetFiles, ctx);
  } else {
    const actionTxt = isAiKeyMissing(ctx) ? "Metti in coda in attesa" : "Avvia elaborazione";
    toast(`Controlla gli avvisi del precontrollo locale e premi ${actionTxt}.`);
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
    const deferredBadge = document.getElementById("deferredCountBadge");
    if (deferredBadge) {
      const defCnt = Number(c.posticipati || 0);
      deferredBadge.classList.toggle("hidden", defCnt <= 0);
      deferredBadge.textContent = `${defCnt} posticipat${defCnt === 1 ? "o" : "i"}`;
    }

    const qNotice = document.getElementById("queueActivityNotice");
    if (qNotice) {
      const act = d.activity || {};
      const phase = String(act.phase || "").toUpperCase();
      const msg = String(act.message || "").trim();
      const showLast = !act.active && msg && ["COMPLETATO", "FERMATA", "ERRORE"].includes(phase);
      if (showLast) {
        const ico = phase === "ERRORE" ? "⛔" : (phase === "FERMATA" ? "⏹" : "✅");
        qNotice.className = phase === "ERRORE" ? "alert-note critical" : "alert-note";
        qNotice.style.marginBottom = "8px";
        qNotice.innerHTML = `<span class="alert-note-ico">${ico}</span><span class="alert-note-text"><strong>Ultimo esito coda (${esc(phase)}):</strong> ${esc(msg)}</span>`;
      } else {
        qNotice.className = "alert-note hidden";
        qNotice.innerHTML = "";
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
      const deferBtn = j.status === "IN_CODA"
        ? `<button type="button" class="sm" data-defer-job="${j.id}" title="Posticipa questo file senza toglierlo dalla coda">⏭ Posticipa</button>`
        : "";
      const resumeBtn = j.status === "POSTICIPATO"
        ? `<button type="button" class="sm primary" data-resume-job="${j.id}" title="Rimetti questo file in coda">▶ Rimetti in coda</button>`
        : "";
      const canDiscard = j.status === "IN_CODA" || j.status === "POSTICIPATO" || j.status === "ERRORE";
      const discardBtn = canDiscard
        ? `<button type="button" class="sm" data-discard-job="${j.id}" data-discard-name="${esc(j.filename)}" title="Togli questo file dalla coda">🗑️ Togli</button>`
        : "";
      const actionsHtml = [forceBtn, deferBtn, resumeBtn, discardBtn, docLinks].filter(Boolean).join(" ") || "--";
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
    tb.querySelectorAll("[data-defer-job]").forEach((btn) => {
      btn.addEventListener("click", (e) =>
        withBusy(e.currentTarget, async () => {
          const res = await apiPostJson(`/api/jobs/${btn.dataset.deferJob}/defer`);
          toast(res.message || "File posticipato");
          broadcastEvent("QUEUE_UPDATED");
          await refreshInboxQueue(ctx);
        })
      );
    });
    tb.querySelectorAll("[data-resume-job]").forEach((btn) => {
      btn.addEventListener("click", (e) =>
        withBusy(e.currentTarget, async () => {
          const res = await apiPostJson(`/api/jobs/${btn.dataset.resumeJob}/resume`);
          toast(res.message || "File rimesso in coda");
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
