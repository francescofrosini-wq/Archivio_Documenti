/* Vista Cestino Recuperabile (Undo Livello 3 - V012-03/V012-04) */

import { apiDelete, apiJson, apiPostJson } from "../api.js";
import { formatLocalDate, formatLocalEuro } from "../formatters.js";
import { esc, showConfirm, statusBadgeClass, toast, withBusy } from "../ui_helpers.js";
import { broadcastEvent } from "../window_sync.js";

export async function renderTrashView(root, ctx) {
  root.innerHTML = `
    <div class="page-header">
      <div class="inline-row">
        <a href="/documenti" class="btn-inline sm" data-nav="/documenti">&larr; Archivio</a>
        <h1>🗑️ Cestino Recuperabile</h1>
      </div>
      <div class="inline-row">
        <button type="button" id="btnTrashRefresh" class="sm icon-btn" title="Aggiorna cestino" aria-label="Aggiorna cestino">↻</button>
        <button type="button" id="btnEmptyTrash" class="sm err">💥 Svuota Cestino</button>
      </div>
    </div>
    <div class="panel">
      <div class="inline-row" style="justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
        <p class="hint" style="margin:0;">
          I documenti eliminati restano qui finché non scegli di <strong>ripristinarli</strong> oppure di <strong>svuotare definitivamente</strong> il Cestino.
        </p>
        <span id="trashStatsLabel" class="hint"></span>
      </div>
      <div id="trashOldBanner" class="alert-note hidden" style="margin-bottom:10px;">
        <span class="alert-note-ico">⚠️</span>
        <span id="trashOldBannerText" class="alert-note-text"></span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Tipo</th>
              <th>Fornitore</th>
              <th>Numero</th>
              <th>Data doc.</th>
              <th class="num">Totale</th>
              <th>Stato</th>
              <th>Eliminato il</th>
              <th>Azioni</th>
            </tr>
          </thead>
          <tbody id="trashTbody"></tbody>
        </table>
      </div>
    </div>
  `;

  if (ctx.bindNavLinks) ctx.bindNavLinks(root);
  document.getElementById("btnTrashRefresh")?.addEventListener("click", () => loadTrashTable(ctx));
  document.getElementById("btnEmptyTrash")?.addEventListener("click", async (e) => {
    await withBusy(e.currentTarget, async () => {
      const ok1 = await showConfirm(
        "Svuota Cestino (1/2)",
        "Vuoi eliminare DEFINITIVAMENTE tutti i documenti presenti nel Cestino? Questa operazione non è reversibile."
      );
      if (!ok1) return;
      const ok2 = await showConfirm(
        "Conferma definitiva (2/2)",
        "Sei davvero sicuro? I documenti eliminati dal Cestino non potranno più essere ripristinati."
      );
      if (!ok2) return;
      const res = await apiDelete("/api/trash");
      const freedMb = ((res.freed_bytes || 0) / (1024 * 1024)).toFixed(2);
      const filesInfo = res.removed_files_count ? `, ${res.removed_files_count} file (~${freedMb} MB) liberati` : "";
      toast(`Cestino svuotato (${res.removed_count || 0} documenti rimossi${filesInfo})`);
      broadcastEvent("DOC_DELETED");
      if (ctx.refreshStatus) await ctx.refreshStatus();
      await loadTrashTable(ctx);
    });
  });

  await loadTrashTable(ctx);
}

export async function loadTrashTable(ctx) {
  const tb = document.getElementById("trashTbody");
  if (!tb) return;
  let d;
  try {
    d = await apiJson("/api/trash");
  } catch (err) {
    toast(`Errore caricamento cestino: ${err.message || err}`, "err");
    return;
  }
  const rows = d.documents || [];
  const stats = d.stats || {};
  const statsLbl = document.getElementById("trashStatsLabel");
  if (statsLbl) {
    const cnt = stats.count ?? rows.length;
    const mb = Number(stats.total_mb || 0).toFixed(2);
    const word = cnt === 1 ? "documento" : "documenti";
    statsLbl.textContent = cnt ? `${cnt} ${word} · ~${mb} MB su disco` : "0 documenti";
  }
  const oldBanner = document.getElementById("trashOldBanner");
  const oldBannerText = document.getElementById("trashOldBannerText");
  const oldCount = Number(stats.old_count || 0);
  if (oldBanner && oldBannerText) {
    if (oldCount > 0) {
      const days = Number(stats.old_days_threshold || 30);
      oldBannerText.textContent = `Ci sono ${oldCount} documenti nel Cestino da oltre ${days} giorni (~${Number(stats.total_mb || 0).toFixed(2)} MB). Il Cestino non ha funzione di conservazione fiscale: svuotalo quando non ti servono più.`;
      oldBanner.classList.remove("hidden");
    } else {
      oldBanner.classList.add("hidden");
    }
  }
  tb.innerHTML = rows.map((doc) => `
    <tr>
      <td><strong>#${doc.id}</strong></td>
      <td>${esc(doc.tipo_documento)}</td>
      <td>${esc(doc.fornitore)}</td>
      <td>${esc(doc.numero_ddt)}</td>
      <td>${esc(formatLocalDate(doc.data_ddt))}</td>
      <td class="num">${formatLocalEuro(doc.totale_calcolato)}</td>
      <td><span class="badge ${statusBadgeClass(doc.stato)}">${esc(doc.stato)}</span></td>
      <td class="hint">${esc(formatLocalDate(doc.deleted_at))}</td>
      <td>
        <div class="inline-row">
          <button type="button" class="sm ok" data-restore-id="${doc.id}">↩ Ripristina</button>
          <button type="button" class="sm err" data-purge-id="${doc.id}">Elimina def.</button>
        </div>
      </td>
    </tr>
  `).join("") || `<tr><td colspan="9" class="hint" style="text-align:center;padding:22px;">Il Cestino è vuoto.</td></tr>`;

  tb.querySelectorAll("[data-restore-id]").forEach((btn) => {
    btn.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
      const id = btn.dataset.restoreId;
      try {
        await apiPostJson(`/api/trash/${id}/restore`);
        toast(`Documento #${id} ripristinato`);
        broadcastEvent("DOC_UPDATED", { id: Number(id) });
        if (ctx.refreshStatus) await ctx.refreshStatus();
        await loadTrashTable(ctx);
      } catch (err) {
        const msg = String(err?.message || "");
        if (msg.includes("Esiste già un documento identico")) {
          const ok = await showConfirm(
            "Documento già presente in archivio",
            `${msg}\n\nVuoi comunque ripristinare una seconda copia?`
          );
          if (!ok) return;
          await apiPostJson(`/api/trash/${id}/restore?force_duplicate=true`);
          toast(`Copia #${id} ripristinata dal Cestino`, "warn");
          broadcastEvent("DOC_UPDATED", { id: Number(id) });
          if (ctx.refreshStatus) await ctx.refreshStatus();
          await loadTrashTable(ctx);
        } else {
          toast(`Ripristino non riuscito: ${msg || err}`, "err");
        }
      }
    }));
  });
  tb.querySelectorAll("[data-purge-id]").forEach((btn) => {
    btn.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
      const ok = await showConfirm(
        "Eliminazione definitiva",
        `Eliminare DEFINITIVAMENTE il documento #${btn.dataset.purgeId}? Non sarà più recuperabile.`
      );
      if (!ok) return;
      const res = await apiDelete(`/api/documents/${btn.dataset.purgeId}?permanent=true`);
      const freedMb = ((res.freed_bytes || 0) / (1024 * 1024)).toFixed(2);
      const filesInfo = res.removed_files_count ? ` (file liberato: ~${freedMb} MB)` : "";
      toast(`Documento #${btn.dataset.purgeId} eliminato definitivamente${filesInfo}`);
      broadcastEvent("DOC_DELETED", { id: Number(btn.dataset.purgeId) });
      if (ctx.refreshStatus) await ctx.refreshStatus();
      await loadTrashTable(ctx);
    }));
  });
}
