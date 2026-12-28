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
      <p class="hint" style="margin-top:0;">
        I documenti eliminati restano qui al sicuro finché non scegli di <strong>ripristinarli</strong> oppure di <strong>svuotare definitivamente</strong> il Cestino.
      </p>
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
  document.getElementById("btnEmptyTrash")?.addEventListener("click", async () => {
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
    toast(`Cestino svuotato (${res.removed_count || 0} documenti rimossi)`);
    broadcastEvent("DOC_DELETED");
    if (ctx.refreshStatus) await ctx.refreshStatus();
    await loadTrashTable(ctx);
  });

  await loadTrashTable(ctx);
}

export async function loadTrashTable(ctx) {
  const tb = document.getElementById("trashTbody");
  if (!tb) return;
  const d = await apiJson("/api/trash");
  const rows = d.documents || [];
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
      await apiPostJson(`/api/trash/${btn.dataset.restoreId}/restore`);
      toast(`Documento #${btn.dataset.restoreId} ripristinato`);
      broadcastEvent("DOC_UPDATED", { id: Number(btn.dataset.restoreId) });
      if (ctx.refreshStatus) await ctx.refreshStatus();
      await loadTrashTable(ctx);
    }));
  });
  tb.querySelectorAll("[data-purge-id]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const ok = await showConfirm(
        "Eliminazione definitiva",
        `Eliminare DEFINITIVAMENTE il documento #${btn.dataset.purgeId}? Non sarà più recuperabile.`
      );
      if (!ok) return;
      await apiDelete(`/api/documents/${btn.dataset.purgeId}?permanent=true`);
      toast(`Documento #${btn.dataset.purgeId} eliminato definitivamente`);
      broadcastEvent("DOC_DELETED", { id: Number(btn.dataset.purgeId) });
      if (ctx.refreshStatus) await ctx.refreshStatus();
      await loadTrashTable(ctx);
    });
  });
}
