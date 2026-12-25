/* Vista Ingresso & Coda: caricamento multiplo PDF, riepilogo scrematura locale e coda cronologica live */

import { apiJson, apiPostJson, apiUploadBatch } from "../api.js";
import { esc, statusBadgeClass, toast, updateActivityBanner, withBusy } from "../ui_helpers.js";
import { broadcastEvent, openInNewWindow } from "../window_sync.js";

let lastBatchSummary = null;

export async function renderInboxView(root, ctx) {
  root.innerHTML = `
    <div class="page-header">
      <h1>📥 Ingresso Documenti &amp; Coda Gemini Flash</h1>
      <div class="inline-row">
        <label class="inline-row" style="gap:5px;cursor:pointer;">
          <input type="checkbox" id="chkSplitScanned" checked style="width:auto;" />
          <span>Dividi pagine scansionate</span>
        </label>
        <button type="button" id="btnRetryFailed" class="warn sm">↻ Riprova errori</button>
        <button type="button" id="btnRefreshQueue" class="sm">🔄 Aggiorna coda</button>
      </div>
    </div>

    <div id="inboxDropzone" class="dropzone-card">
      <div style="font-size:30px;">📄</div>
      <div style="font-size:15px;font-weight:700;color:var(--primary);margin:4px 0;">
        Clicca per scegliere uno o più PDF (oppure trascinali qui)
      </div>
      <div class="hint">
        Controllo locale automatico prima dell'invio a Gemini Flash: integrità → deduplicazione SHA-256 → filtro pertinenza (preserva scansioni) → ordinamento cronologico.
      </div>
      <input id="batchUploadInput" type="file" accept="application/pdf" multiple class="hidden" />
    </div>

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
        <span id="workerBadge" class="badge info">IN ATTESA</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>#</th><th>File</th><th>Data locale</th><th>Tipo</th><th>Stato</th><th>Esito / Motivo locale</th><th>Documenti</th>
            </tr>
          </thead>
          <tbody id="queueTbody"></tbody>
        </table>
      </div>
    </div>
  `;

  const input = document.getElementById("batchUploadInput");
  document.getElementById("inboxDropzone")?.addEventListener("click", () => input?.click());
  input?.addEventListener("change", async (e) => {
    const files = Array.from(e.target.files || []);
    if (files.length) await handleBatchUpload(files, ctx);
    e.target.value = "";
  });

  document.getElementById("btnRefreshQueue")?.addEventListener("click", () => refreshInboxQueue(ctx));
  document.getElementById("btnRetryFailed")?.addEventListener("click", (e) =>
    withBusy(e.currentTarget, async () => {
      const res = await apiPostJson("/api/queue/retry-failed");
      toast(res.message || "Retry avviato");
      broadcastEvent("QUEUE_UPDATED");
      await refreshInboxQueue(ctx);
    })
  );

  renderLastBatchBox();
  await refreshInboxQueue(ctx);
}

function renderLastBatchBox() {
  const box = document.getElementById("lastBatchBox");
  if (!box || !lastBatchSummary) return;
  const s = lastBatchSummary.summary || {};
  box.classList.remove("hidden");
  box.innerHTML = `
    <div style="font-weight:700;margin-bottom:6px;">📋 Esito scrematura locale ultimo lotto (${esc(lastBatchSummary.batch_id)})</div>
    <div style="margin-bottom:8px;">${esc(lastBatchSummary.message)}</div>
    <div class="hint">
      Ricevuti: <strong>${s.total_received ?? 0}</strong> |
      Ordinati per Gemini Flash: <strong>${s.ready_for_ai ?? 0}</strong> |
      Duplicati fermati in locale: <strong>${s.duplicates_skipped ?? 0}</strong> |
      Non validi / Non pertinenti: <strong>${(s.invalid_rejected ?? 0) + (s.irrelevant_filtered ?? 0)}</strong>
    </div>
  `;
}

export async function handleBatchUpload(files, ctx) {
  const splitScanned = document.getElementById("chkSplitScanned")?.checked ?? true;
  updateActivityBanner("SCREMATURA_LOCALE", `Analisi locale di ${files.length} PDF in corso...`, 20, true);
  try {
    const res = await apiUploadBatch(files, { splitScanned });
    lastBatchSummary = res;
    renderLastBatchBox();
    toast(res.message || "Lotto accodato");
    broadcastEvent("QUEUE_UPDATED", { batch_id: res.batch_id });
    if (ctx.refreshStatus) await ctx.refreshStatus();
    if (document.getElementById("queueTbody")) await refreshInboxQueue(ctx);
  } catch (err) {
    updateActivityBanner("ERRORE", err.message, 0, true);
    toast(`Errore caricamento: ${err.message}`);
  }
}

export async function refreshInboxQueue(ctx) {
  const tb = document.getElementById("queueTbody");
  if (!tb) return;
  try {
    const d = await apiJson("/api/queue?limit=120");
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
      wb.textContent = d.worker_running ? "WORKER ATTIVO" : "IN ATTESA";
      wb.className = `badge ${d.worker_running ? "info" : "ok"}`;
    }

    const jobs = d.jobs || [];
    tb.innerHTML = jobs.map((j) => {
      const docLinks = (j.result_doc_ids || []).map((id) =>
        `<a href="/documenti/${id}" data-nav="/documenti/${id}">#${id}</a> ` +
        `<button type="button" class="sm nav-popout" data-open-doc="${id}" title="Apri documento #${id} in nuova finestra">↗</button>`
      ).join(" ");
      const reason = j.error_message ? `Errore: ${j.error_message}` : (j.local_reason || "");
      return `
        <tr>
          <td>#${j.id}</td>
          <td><strong>${esc(j.filename)}</strong></td>
          <td>${esc(j.doc_date_local || "--")}</td>
          <td>${j.is_scanned ? "Scansione" : "PDF Testo"}</td>
          <td><span class="badge ${statusBadgeClass(j.status)}">${esc(j.status)}</span></td>
          <td style="max-width:340px;">${esc(reason)}</td>
          <td>${docLinks || "--"}</td>
        </tr>
      `;
    }).join("") || `<tr><td colspan="7" class="hint" style="text-align:center;padding:18px;">Nessun file in coda. Trascina uno o più PDF per iniziare.</td></tr>`;

    tb.querySelectorAll("[data-open-doc]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        openInNewWindow(`/documenti/${btn.dataset.openDoc}`);
      });
    });
    if (ctx.bindNavLinks) ctx.bindNavLinks(tb);
  } catch (err) {
    toast(`Errore coda: ${err.message}`);
  }
}
