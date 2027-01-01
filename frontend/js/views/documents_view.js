/* Vista Archivio Documenti: filtri indipendenti per finestra, localizzazione e indicatori 🔒/🔧/💳 */

import { apiDelete, apiJson } from "../api.js";
import { applyTextCase, formatLocalDate, formatLocalEuro, formatLocalNumber } from "../formatters.js";
import { getTabState, setTabState } from "../router.js";
import { esc, showConfirm, statusBadgeClass, toast } from "../ui_helpers.js";
import { broadcastEvent, openInNewWindow } from "../window_sync.js";

const NUMERIC_SORT = new Set(["id", "totale_calcolato", "squadratura", "imponibile", "totale_dichiarato"]);

let docsCache = [];
let searchTimer = null;

function getFilters() {
  return getTabState("docs_filters", { q: "", anno: "", mese: "", tipo: "", stato: "", sortField: "id", sortAsc: false });
}

function saveFilters(patch) {
  const next = { ...getFilters(), ...patch };
  setTabState("docs_filters", next);
  return next;
}

export async function renderDocumentsView(root, ctx) {
  const f = getFilters();
  root.innerHTML = `
    <div class="page-header">
      <h1>📄 Archivio Documenti</h1>
      <div class="inline-row">
        <a href="/ingresso" class="btn-inline primary" data-nav="/ingresso">📥 Carica PDF</a>
        <a href="/cestino" class="btn-inline sm" data-nav="/cestino">🗑️ Cestino</a>
        <button type="button" id="btnDocsRefresh" class="sm icon-btn" title="Aggiorna elenco documenti" aria-label="Aggiorna elenco documenti">↻</button>
      </div>
    </div>

    <div class="kpi-bar" id="docsTypeTabs" role="tablist" aria-label="Filtra per tipo documento" style="margin-bottom:8px;">
      ${[
        ["", "Tutti i tipi"],
        ["DDT", "DDT"],
        ["FATTURA", "Fatture"],
        ["NOTA_CREDITO", "Note di credito"],
        ["BOLLA_RESO", "Bolle di reso"],
        ["DA_REVISIONARE", "Da revisionare"],
      ].map(([val, lbl]) =>
        `<button type="button" role="tab" class="kpi-btn ${f.tipo === val ? "active" : ""}" data-type-tab="${val}" aria-selected="${f.tipo === val ? "true" : "false"}">${lbl}</button>`
      ).join("")}
    </div>

    <div class="kpi-bar" id="docsKpiBar">
      <button type="button" class="kpi-btn ${f.stato === "" ? "active" : ""}" data-kpi="">Operativi: <strong id="kTotal">0</strong></button>
      <button type="button" class="kpi-btn ${f.stato === "OK" ? "active" : ""}" data-kpi="OK" style="color:var(--ok);">✅ OK: <strong id="kOk">0</strong></button>
      <button type="button" class="kpi-btn ${f.stato === "SQUADRATURA" ? "active" : ""}" data-kpi="SQUADRATURA" style="color:var(--warn);">⚠️ Squadratura: <strong id="kSquad">0</strong></button>
      <button type="button" class="kpi-btn ${f.stato === "DA_REVISIONARE" ? "active" : ""}" data-kpi="DA_REVISIONARE" style="color:var(--err);">⛔ Da revisionare: <strong id="kRev">0</strong></button>
      <button type="button" class="kpi-btn ${f.stato === "DDT CIECO" ? "active" : ""}" data-kpi="DDT CIECO" style="color:var(--primary);">👁️ DDT Cieco: <strong id="kCieco">0</strong></button>
      <button type="button" class="kpi-btn ${f.stato === "SCARTATO" ? "active" : ""}" data-kpi="SCARTATO" style="color:var(--muted);">🗑️ Scartati: <strong id="kScartati">0</strong></button>
    </div>

    <div class="panel">
      <div class="filters-row">
        <input id="fSearch" name="fSearch" aria-label="Cerca fornitore, numero, destinatario o Partita IVA" class="grow" type="text" placeholder="Cerca fornitore, numero, destinatario, P.IVA..." value="${esc(f.q)}" />
        <select id="fAnno" name="fAnno" aria-label="Filtra per anno"><option value="">Tutti gli anni</option></select>
        <select id="fMese" name="fMese" aria-label="Filtra per mese">
          <option value="">Tutti i mesi</option>
          ${Array.from({ length: 12 }, (_, i) => `<option value="${i + 1}" ${String(f.mese) === String(i + 1) ? "selected" : ""}>${String(i + 1).padStart(2, "0")}</option>`).join("")}
        </select>
        <select id="fTipo" name="fTipo" aria-label="Filtra per tipo documento">
          <option value="">Tutti i tipi</option>
          ${["DDT", "FATTURA", "NOTA_CREDITO", "BOLLA_RESO", "CONTO_VISIONE", "OFFERTA", "PREVENTIVO", "LISTINO", "TRASFERIMENTO_INTERNO", "ALLEGATO_COLLO", "DA_REVISIONARE"]
            .map((t) => `<option value="${t}" ${f.tipo === t ? "selected" : ""}>${t}</option>`).join("")}
        </select>
        <select id="fStato" name="fStato" aria-label="Filtra per stato documento">
          <option value="">Tutti gli stati</option>
          ${["OK", "SQUADRATURA", "DA_REVISIONARE", "DDT CIECO", "SOSPESO", "SCARTATO"]
            .map((s) => `<option value="${s}" ${f.stato === s ? "selected" : ""}>${s}</option>`).join("")}
        </select>
        <button type="button" id="btnClearFilters" class="sm icon-btn" title="Pulisci tutti i filtri" aria-label="Pulisci tutti i filtri">✕</button>
      </div>
      <div class="hint" style="margin-bottom:8px;">I filtri sono indipendenti per ciascuna finestra aperta. Usa <strong>↗</strong> su una riga per aprire quel documento in una finestra separata.</div>

      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th class="sortable" data-sort="id">ID</th>
              <th class="sortable" data-sort="tipo_documento">Tipo</th>
              <th class="sortable" data-sort="fornitore">Fornitore</th>
              <th class="sortable" data-sort="numero_ddt">Numero</th>
              <th class="sortable" data-sort="data_ddt">Data</th>
              <th class="num sortable" data-sort="totale_calcolato">Tot. Calc.</th>
              <th class="num">Imponibile / Rif.</th>
              <th class="num sortable" data-sort="squadratura">Squad.</th>
              <th class="sortable" data-sort="stato">Stato</th>
              <th class="tech-only">AI</th>
              <th></th>
            </tr>
          </thead>
          <tbody id="docsTbody"></tbody>
        </table>
      </div>
      <div class="list-footer-bar">
        <span id="docsFooterCount" class="hint">0 documenti visualizzati</span>
        <div class="inline-row">
          <button type="button" id="btnDocsExportExcel" class="sm" title="Esporta l'archivio documenti in formato Excel">📥 Esporta Excel</button>
        </div>
      </div>
    </div>
  `;

  if (ctx.bindNavLinks) ctx.bindNavLinks(root);
  bindDocumentFilters(ctx);
  updateDocumentsKpi(ctx.lastStatus);
  await loadDocumentsTable(ctx);
}

export function updateDocumentsKpi(statusData) {
  if (!statusData) return;
  const c = statusData.counts || {};
  const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = String(v ?? 0); };
  setTxt("kTotal", c.total);
  setTxt("kOk", c.ok);
  setTxt("kSquad", c.squadratura);
  setTxt("kRev", c.da_revisionare);
  setTxt("kCieco", c.ddt_cieco);
  setTxt("kScartati", c.scartati);

  const sel = document.getElementById("fAnno");
  const tree = statusData.tree || {};
  if (sel) {
    const cur = getFilters().anno;
    const years = Object.keys(tree).filter((y) => y && y !== "0").sort().reverse();
    sel.innerHTML = `<option value="">Tutti gli anni</option>` + years.map((y) => `<option value="${esc(y)}">${esc(y)}</option>`).join("");
    if (years.includes(String(cur))) sel.value = String(cur);
  }
}

function bindDocumentFilters(ctx) {
  document.getElementById("fSearch")?.addEventListener("input", (e) => {
    saveFilters({ q: e.target.value });
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadDocumentsTable(ctx), 220);
  });
  for (const [id, key] of [["fAnno", "anno"], ["fMese", "mese"], ["fTipo", "tipo"], ["fStato", "stato"]]) {
    document.getElementById(id)?.addEventListener("change", (e) => {
      saveFilters({ [key]: e.target.value });
      syncKpiButtons();
      syncTypeTabs();
      loadDocumentsTable(ctx);
    });
  }
  document.querySelectorAll("#docsTypeTabs [data-type-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tp = btn.dataset.typeTab || "";
      saveFilters({ tipo: tp });
      const sel = document.getElementById("fTipo");
      if (sel) sel.value = tp;
      syncTypeTabs();
      loadDocumentsTable(ctx);
    });
  });
  document.querySelectorAll("#docsKpiBar .kpi-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const st = btn.dataset.kpi || "";
      saveFilters({ stato: st });
      const sel = document.getElementById("fStato");
      if (sel) sel.value = st;
      syncKpiButtons();
      loadDocumentsTable(ctx);
    });
  });
  document.getElementById("btnClearFilters")?.addEventListener("click", () => {
    saveFilters({ q: "", anno: "", mese: "", tipo: "", stato: "" });
    ["fSearch", "fAnno", "fMese", "fTipo", "fStato"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.value = "";
    });
    syncKpiButtons();
    syncTypeTabs();
    loadDocumentsTable(ctx);
  });
  document.getElementById("btnDocsRefresh")?.addEventListener("click", () => loadDocumentsTable(ctx));
  document.getElementById("btnDocsExportExcel")?.addEventListener("click", () => {
    window.location.href = "/api/export/excel";
  });
  document.querySelectorAll("thead th.sortable").forEach((th) => {
    th.addEventListener("click", () => {
      const f = getFilters();
      const field = th.dataset.sort;
      saveFilters({ sortField: field, sortAsc: f.sortField === field ? !f.sortAsc : true });
      renderDocsRows(ctx);
    });
  });
}

function syncKpiButtons() {
  const st = getFilters().stato || "";
  document.querySelectorAll("#docsKpiBar .kpi-btn").forEach((btn) => {
    btn.classList.toggle("active", (btn.dataset.kpi || "") === st);
  });
}

function syncTypeTabs() {
  const tp = getFilters().tipo || "";
  document.querySelectorAll("#docsTypeTabs [data-type-tab]").forEach((btn) => {
    const active = (btn.dataset.typeTab || "") === tp;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", active ? "true" : "false");
  });
}

export async function loadDocumentsTable(ctx) {
  if (!document.getElementById("docsTbody")) return;
  try {
    const f = getFilters();
    const params = new URLSearchParams();
    for (const key of ["q", "anno", "mese", "tipo", "stato"]) {
      const val = String(f[key] ?? "").trim();
      if (val) params.set(key, val);
    }
    const qs = params.toString();
    const d = await apiJson(qs ? `/api/documents?${qs}` : "/api/documents");
    docsCache = d.documents || [];
    renderDocsRows(ctx);
  } catch (err) {
    toast(`Errore caricamento documenti: ${err.message}`);
  }
}

function renderDocsRows(ctx) {
  const tb = document.getElementById("docsTbody");
  if (!tb) return;
  const f = getFilters();
  const isNum = NUMERIC_SORT.has(f.sortField);
  const rows = [...docsCache].sort((a, b) => {
    if (isNum) return (Number(a[f.sortField] ?? 0) - Number(b[f.sortField] ?? 0)) * (f.sortAsc ? 1 : -1);
    return String(a[f.sortField] ?? "").localeCompare(String(b[f.sortField] ?? ""), "it") * (f.sortAsc ? 1 : -1);
  });

  tb.innerHTML = rows.map((d) => {
    const lockedTip = d.locked_at ? `Chiuso il ${formatLocalDate(d.locked_at)}` : "";
    return `
    <tr class="clickable" data-doc-id="${d.id}">
      <td><strong>#${d.id}</strong></td>
      <td>${esc(d.tipo_documento)}</td>
      <td>${esc(applyTextCase(d.fornitore))}</td>
      <td>${esc(d.numero_ddt)}</td>
      <td>${esc(formatLocalDate(d.data_ddt))}</td>
      <td class="num">${formatLocalEuro(d.totale_calcolato)}</td>
      <td class="num">${formatLocalEuro(d.imponibile ?? d.totale_dichiarato)}</td>
      <td class="num">${d.squadratura != null ? formatLocalNumber(d.squadratura, 2) : "--"}</td>
      <td>
        <span class="badge ${statusBadgeClass(d.stato)}" title="${esc(lockedTip)}">${d.is_locked ? "🔒 " : ""}${esc(d.stato)}</span>
        ${(d.auto_corrections_count || 0) > 0 ? `<span title="${d.auto_corrections_count} correzioni automatiche applicate" style="margin-left:3px;cursor:help;">🔧</span>` : ""}
        ${Number(d.pagato_al_ritiro || 0) === 1 ? `<span title="Pagato al ritiro" style="margin-left:3px;cursor:help;">💳</span>` : ""}
      </td>
      <td class="hint tech-only">${esc(d.modello_ai || "")}</td>
      <td style="white-space:nowrap;">
        <button type="button" class="sm icon-btn" data-trash-doc="${d.id}" ${d.is_locked ? `disabled title="Documento bloccato: sbloccalo nella scheda per spostarlo nel Cestino"` : `title="Sposta #${d.id} nel Cestino"`} aria-label="Sposta documento #${d.id} nel Cestino">🗑️</button>
        <button type="button" class="sm nav-popout" data-pop-doc="${d.id}" title="Apri #${d.id} in nuova finestra">↗</button>
      </td>
    </tr>
  `;
  }).join("") || `<tr><td colspan="11" class="hint" style="text-align:center;padding:22px;">Nessun documento trovato con i filtri attuali.</td></tr>`;

  const countEl = document.getElementById("docsFooterCount");
  if (countEl) {
    countEl.textContent = `${rows.length} document${rows.length === 1 ? "o" : "i"} visualizzat${rows.length === 1 ? "o" : "i"}`;
  }

  tb.querySelectorAll("tr[data-doc-id]").forEach((tr) => {
    tr.addEventListener("click", () => ctx.navigate(`/documenti/${tr.dataset.docId}`));
  });
  tb.querySelectorAll("[data-trash-doc]").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      const id = btn.dataset.trashDoc;
      const ok = await showConfirm("Sposta nel Cestino", `Spostare il documento #${id} nel Cestino recuperabile?`);
      if (!ok) return;
      try {
        await apiDelete(`/api/documents/${id}`);
        toast(`Documento #${id} spostato nel Cestino 🗑️`);
        broadcastEvent("DOC_DELETED", { id: Number(id) });
        if (ctx.refreshStatus) await ctx.refreshStatus();
        await loadDocumentsTable(ctx);
      } catch (err) {
        toast(`Errore eliminazione: ${err.message}`);
      }
    });
  });
  tb.querySelectorAll("[data-pop-doc]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      openInNewWindow(`/documenti/${btn.dataset.popDoc}`);
    });
  });
}
