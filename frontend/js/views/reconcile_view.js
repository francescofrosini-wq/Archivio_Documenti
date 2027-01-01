/* Vista Riconciliazione DDT <-> Fatture con apertura diretta dei documenti in nuove finestre */

import { apiJson } from "../api.js";
import { copyText, esc, formatEuro, toast } from "../ui_helpers.js";
import { openInNewWindow } from "../window_sync.js";

let lastReconcileReport = null;

export async function renderReconcileView(root, ctx) {
  root.innerHTML = `
    <div class="page-header page-header-single">
      <h1>⚖️ Riconciliazione DDT ↔ Fatture</h1>
      <div class="inline-row nowrap-row">
        <input id="recAnno" name="recAnno" aria-label="Filtra riconciliazione per anno" class="filter-year" type="number" placeholder="Anno" title="Filtra per anno (vuoto = tutti)" />
        <select id="recMese" name="recMese" aria-label="Filtra riconciliazione per mese" class="filter-month" title="Filtra per mese">
          <option value="">Tutti i mesi</option>
          ${Array.from({ length: 12 }, (_, i) => `<option value="${i + 1}">${String(i + 1).padStart(2, "0")}</option>`).join("")}
        </select>
        <button type="button" id="btnRecRun" class="primary sm" title="Calcola riconciliazione">↻ Calcola</button>
        <button type="button" id="btnCopyReconcile" class="sm icon-btn" title="Copia report riconciliazione" aria-label="Copia report riconciliazione">📋</button>
      </div>
    </div>

    <div class="cards-grid">
      <div class="stat-card"><div class="hint">Totale DDT</div><div class="stat-val" id="recDdt">0</div></div>
      <div class="stat-card"><div class="hint">Totale Fatture</div><div class="stat-val" id="recFat">0</div></div>
      <div class="stat-card"><div class="hint">Abbinamenti trovati</div><div class="stat-val" style="color:var(--ok);" id="recMatch">0</div></div>
      <div class="stat-card"><div class="hint">DDT senza fattura</div><div class="stat-val" style="color:var(--warn);" id="recUnmatched">0</div></div>
    </div>

    <div class="panel">
      <h3 style="margin-top:0;">⚠️ DDT senza fattura collegata</h3>
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Fornitore</th><th>Numero DDT</th><th>Data</th><th class="num">Tot. Calc.</th><th>Apri</th></tr></thead>
          <tbody id="recUnmatchedBody"></tbody>
        </table>
      </div>
    </div>

    <div class="panel">
      <h3 style="margin-top:0;">✅ Abbinamenti Fattura ↔ DDT</h3>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Fattura</th><th>Fornitore</th><th>Data</th><th>DDT Collegati</th><th>Apri</th></tr></thead>
          <tbody id="recMatchBody"></tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("btnRecRun")?.addEventListener("click", () => loadReconcile(ctx));
  document.getElementById("btnCopyReconcile")?.addEventListener("click", (e) => {
    const rep = lastReconcileReport || {};
    const lines = [
      "=== REPORT RICONCILIAZIONE DDT <-> FATTURE ===",
      `Totale DDT: ${rep.totale_ddt ?? 0} | Totale Fatture: ${rep.totale_fatture ?? 0} | Abbinamenti: ${(rep.abbinamenti || []).length} | DDT scoperti: ${(rep.ddt_senza_fattura || []).length}`,
      "",
      "--- DDT senza fattura collegata ---",
      ...((rep.ddt_senza_fattura || []).length
        ? rep.ddt_senza_fattura.map((x) => `- #${x.id} | ${x.fornitore} | DDT ${x.numero_ddt} del ${x.data_ddt} | ${formatEuro(x.totale_calcolato)}`)
        : ["Nessun DDT scoperto."]),
      "",
      "--- Abbinamenti Fattura <-> DDT ---",
      ...((rep.abbinamenti || []).length
        ? rep.abbinamenti.map((x) => `- Fattura #${x.fattura_id} (${x.fattura_numero}) | ${x.fornitore} | ${x.data_fattura || ""} | DDT: ${(x.ddt_collegati || []).join(", ")}`)
        : ["Nessun abbinamento registrato."]),
    ];
    copyText(lines.join("\n"), e.currentTarget, "Report riconciliazione copiato negli appunti");
  });
  await loadReconcile(ctx);
}

export async function loadReconcile(ctx) {
  if (!document.getElementById("recUnmatchedBody")) return;
  try {
    const params = new URLSearchParams();
    const anno = document.getElementById("recAnno")?.value?.trim();
    const mese = document.getElementById("recMese")?.value?.trim();
    if (anno) params.set("anno", anno);
    if (mese) params.set("mese", mese);
    const qs = params.toString();
    const d = await apiJson(qs ? `/api/reconcile?${qs}` : "/api/reconcile");
    const rep = d.report || {};
    lastReconcileReport = rep;

    document.getElementById("recDdt").textContent = String(rep.totale_ddt ?? 0);
    document.getElementById("recFat").textContent = String(rep.totale_fatture ?? 0);
    document.getElementById("recMatch").textContent = String((rep.abbinamenti || []).length);
    document.getElementById("recUnmatched").textContent = String((rep.ddt_senza_fattura || []).length);

    const umBody = document.getElementById("recUnmatchedBody");
    umBody.innerHTML = (rep.ddt_senza_fattura || []).map((x) => `
      <tr>
        <td>#${x.id}</td>
        <td>${esc(x.fornitore)}</td>
        <td><strong>${esc(x.numero_ddt)}</strong></td>
        <td>${esc(x.data_ddt)}</td>
        <td class="num">${formatEuro(x.totale_calcolato)}</td>
        <td>
          <a href="/documenti/${x.id}" data-nav="/documenti/${x.id}" class="btn-inline sm">Apri</a>
          <button type="button" class="sm nav-popout" data-pop="${x.id}" title="Apri in nuova finestra">↗</button>
        </td>
      </tr>
    `).join("") || `<tr><td colspan="6" class="hint" style="text-align:center;">Nessun DDT scoperto nel periodo.</td></tr>`;

    const mBody = document.getElementById("recMatchBody");
    mBody.innerHTML = (rep.abbinamenti || []).map((x) => `
      <tr>
        <td><strong>#${x.fattura_id}</strong> (${esc(x.fattura_numero)})</td>
        <td>${esc(x.fornitore)}</td>
        <td>${esc(x.data_fattura || "")}</td>
        <td>${esc((x.ddt_collegati || []).join(", "))}</td>
        <td><button type="button" class="sm nav-popout" data-pop="${x.fattura_id}" title="Apri fattura in nuova finestra">↗</button></td>
      </tr>
    `).join("") || `<tr><td colspan="5" class="hint" style="text-align:center;">Nessun abbinamento registrato.</td></tr>`;

    document.querySelectorAll("[data-pop]").forEach((btn) => {
      btn.addEventListener("click", () => openInNewWindow(`/documenti/${btn.dataset.pop}`));
    });
    if (ctx.bindNavLinks) ctx.bindNavLinks(umBody);
  } catch (err) {
    toast(`Errore riconciliazione: ${err.message}`);
  }
}
