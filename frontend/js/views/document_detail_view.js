/* Vista Dettaglio Documento: revisione affiancata PDF + righe, navigazione rapida, alias 1-clic, unione orfani e Ctrl+S */

import { apiDelete, apiJson, apiPostJson, apiPutJson } from "../api.js";
import {
  copyText,
  esc,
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
let keyHandlerBound = null;

export async function renderDocumentDetailView(root, docId, ctx) {
  if (keyHandlerBound) {
    window.removeEventListener("keydown", keyHandlerBound);
    keyHandlerBound = null;
  }

  root.innerHTML = `<div class="panel">Caricamento documento #${esc(docId)}...</div>`;
  try {
    const [res, nbRes] = await Promise.all([
      apiJson(`/api/documents/${docId}`),
      apiJson(`/api/documents/${docId}/neighbors`).catch(() => ({})),
    ]);
    activeDoc = res.document;
    activeNeighbors = nbRes || {};
  } catch (err) {
    root.innerHTML = `<div class="panel">Errore apertura documento #${esc(docId)}: ${esc(err.message)}</div>`;
    return;
  }

  const d = activeDoc;
  const nb = activeNeighbors;
  const autoSplit = d.stato === "DA_REVISIONARE" || d.stato === "SQUADRATURA";
  const showAliasBtn =
    Boolean((d.destinatario_nome || "").trim()) &&
    /intestatario|destinatario|p\.?\s*iva|azienda/i.test(String(d.motivo_revisione || ""));
  const remCount = Number(nb.remaining_review_count || 0);
  const saveNextLabel = nb.next_review_id
    ? `✅ Salva e prossimo da revisionare (${remCount}) ▶`
    : "✅ Salva e torna all'elenco";
  document.title = `#${d.id} ${d.fornitore || ""} — Archivio Documenti Pro`;

  root.innerHTML = `
    <div class="page-header">
      <div class="inline-row">
        <a href="/documenti" class="btn-inline sm" data-nav="/documenti">&larr; Elenco</a>
        <button type="button" id="btnNavPrev" class="sm" ${nb.prev_id ? "" : "disabled"} title="Documento precedente">◀ Prec.</button>
        <button type="button" id="btnNavNext" class="sm" ${nb.next_id ? "" : "disabled"} title="Documento successivo">Succ. ▶</button>
        <h1>#${d.id} — ${esc(d.fornitore || "Documento")} ${esc(d.numero_ddt || "")}</h1>
        <span id="detailBadge" class="badge ${statusBadgeClass(d.stato)}">${esc(d.stato)}</span>
      </div>
      <div class="inline-row">
        <button type="button" id="btnOpenPdf" class="sm">📄 Apri PDF</button>
        <button type="button" id="btnTogglePdf" class="sm">◫ Affianca PDF</button>
        <button type="button" id="btnCopyDocCard" class="sm">📋 Copia scheda</button>
        <button type="button" id="btnMergeOrphan" class="sm">🔗 Unisci</button>
        <button type="button" id="btnAnalyzeGaps" class="sm">🔎 Analisi AI</button>
        <button type="button" id="btnProposeTpl" class="sm">🧩 Proponi Template</button>
        <button type="button" id="btnReprocessFlash" class="sm">🔄 Rielabora Flash</button>
        <button type="button" id="btnReprocessPro" class="sm warn">⚡ Rielabora PRO</button>
        <button type="button" id="btnQuickOk" class="sm ok">✅ Segna OK</button>
        <button type="button" id="btnSaveAndNextReview" class="sm ok">${esc(saveNextLabel)}</button>
        <button type="button" id="btnQuickDiscard" class="sm warn">🗑️ Scarta</button>
        <button type="button" id="btnDeleteDoc" class="sm err">💥 Elimina</button>
        <button type="button" id="btnSaveDoc" class="sm primary">💾 Salva (Ctrl+S)</button>
      </div>
    </div>

    <div id="detailSplit" class="detail-split ${autoSplit ? "side-by-side" : ""}">
      <div class="panel">
        <div id="detailMotivo" class="alert-note ${d.motivo_revisione ? (d.stato === "DA_REVISIONARE" ? "critical" : "") : "hidden"}" style="justify-content:space-between;flex-wrap:wrap;gap:8px;">
          <div class="inline-row">
            <span>${d.stato === "DA_REVISIONARE" ? "⛔" : "⚠️"}</span>
            <span>${esc(d.motivo_revisione || "")}</span>
          </div>
          ${showAliasBtn ? `<button type="button" id="btnAddCompanyAlias" class="sm primary">➕ Aggiungi "${esc(d.destinatario_nome)}" agli alias della mia azienda</button>` : ""}
        </div>

        <div id="layoutWarnBox" class="alert-note ${d.template_layout_warning ? "" : "hidden"}" style="justify-content:space-between;flex-wrap:wrap;gap:8px;">
          <span>⚠️ ${esc(d.template_layout_warning || "")}</span>
          <div class="inline-row">
            <button type="button" id="btnReprocessFree" class="sm">🔄 Riprova lettura libera (senza template)</button>
            <button type="button" id="btnUpdateTplVariant" class="sm primary">🧩 Aggiorna / Crea Variante Template</button>
          </div>
        </div>

        <div id="autoCorrectionsBox" class="panel ${(d.auto_corrections || []).length ? "" : "hidden"}" style="border-left:4px solid var(--primary);background:rgba(37,99,235,0.08);margin-bottom:12px;padding:10px 14px;">
          <div style="font-weight:700;margin-bottom:4px;">🔧 Correzioni automatiche applicate (${(d.auto_corrections || []).length})</div>
          <ul style="margin:0;padding-left:18px;font-size:13px;">
            ${(d.auto_corrections || []).map((c) => `<li>${esc(c)}</li>`).join("")}
          </ul>
        </div>

        <div id="templateProposalBox" class="panel hidden" style="border-left:4px solid var(--primary);margin-bottom:12px;"></div>
        <div id="mergeOrphanBox" class="panel hidden" style="border-left:4px solid var(--warn);margin-bottom:12px;"></div>

        <div class="form-grid">
          <div class="field"><label for="dTipo">Tipo Documento</label>
            <select id="dTipo">
              ${["DDT", "FATTURA", "NOTA_CREDITO", "BOLLA_RESO", "CONTO_VISIONE", "OFFERTA", "PREVENTIVO", "LISTINO", "DA_REVISIONARE"]
                .map((t) => `<option value="${t}" ${d.tipo_documento === t ? "selected" : ""}>${t}</option>`).join("")}
            </select>
          </div>
          <div class="field"><label for="dStato">Stato</label>
            <select id="dStato">
              ${["OK", "SQUADRATURA", "DA_REVISIONARE", "DDT CIECO", "SOSPESO", "SCARTATO"]
                .map((s) => `<option value="${s}" ${d.stato === s ? "selected" : ""}>${s}</option>`).join("")}
            </select>
          </div>
          <div class="field"><label for="dFornitore">Fornitore</label><input id="dFornitore" value="${esc(d.fornitore)}" /></div>
          <div class="field"><label for="dNumero">Numero Documento</label><input id="dNumero" value="${esc(d.numero_ddt)}" /></div>
          <div class="field"><label for="dData">Data</label><input id="dData" value="${esc(d.data_ddt)}" /></div>
          <div class="field"><label for="dDestNome">Destinatario</label><input id="dDestNome" value="${esc(d.destinatario_nome)}" /></div>
          <div class="field"><label for="dDestPiva">P.IVA Destinatario</label><input id="dDestPiva" value="${esc(d.destinatario_piva)}" /></div>
          <div class="field"><label for="dImponibile">Imponibile (${esc(d.valuta || "EUR")})</label><input id="dImponibile" type="number" step="0.01" value="${d.imponibile ?? ""}" /></div>
          <div class="field"><label for="dTotDich">Tot. Dichiarato (${esc(d.valuta || "EUR")})</label><input id="dTotDich" type="number" step="0.01" value="${d.totale_dichiarato ?? ""}" /></div>
          <div class="field"><label for="dRifDdt">Riferimenti DDT</label><input id="dRifDdt" value="${esc(d.riferimenti_ddt || "")}" /></div>
          <div class="field"><label for="dValuta">Valuta</label>
            <select id="dValuta">
              ${["EUR", "USD", "GBP", "CHF"].map((v) => `<option value="${v}" ${(d.valuta || "EUR") === v ? "selected" : ""}>${v}</option>`).join("")}
            </select>
          </div>
          <div class="field"><label for="dAreaFiscale">Area Fiscale</label>
            <select id="dAreaFiscale">
              ${["IT", "UE", "EXTRA_UE"].map((a) => `<option value="${a}" ${(d.area_fiscale || "IT") === a ? "selected" : ""}>${a}</option>`).join("")}
            </select>
          </div>
          <div id="fxCambioWrap" class="field ${(d.valuta || "EUR") === "EUR" ? "hidden" : ""}">
            <label for="dTassoCambio">Tasso cambio verso EUR</label>
            <input id="dTassoCambio" type="number" step="0.0001" value="${d.tasso_cambio ?? ""}" placeholder="Es. 0.92" />
          </div>
          <div id="fxEurWrap" class="field ${(d.valuta || "EUR") === "EUR" ? "hidden" : ""}">
            <label for="dControvaloreEur">Controvalore (€)</label>
            <input id="dControvaloreEur" type="number" step="0.01" value="${d.controvalore_eur ?? ""}" />
          </div>
          <div class="field">
            <label for="dNotaMano">Nota a matita / cantiere sul foglio</label>
            <input id="dNotaMano" value="${esc(d.nota_a_mano || "")}" placeholder="Eventuali scritte a mano a margine" />
          </div>
        </div>

        <div class="live-summary">
          <div>Totale righe live: <strong id="liveCalcTotal">0.00 €</strong> | Delta vs riferimento: <strong id="liveDeltaTotal">--</strong></div>
          <div class="inline-row">
            <button type="button" id="btnAddRow" class="sm ok">+ Aggiungi riga</button>
          </div>
        </div>

        <div class="table-wrap" style="max-height:56vh;">
          <table>
            <thead>
              <tr>
                <th>#</th><th>Codice</th><th>Bobina</th><th>Descrizione</th><th>UM</th>
                <th class="num">Q.tà</th><th class="num">Molt.</th><th class="num">Prezzo U.</th>
                <th>Sconti</th><th class="num">Netto</th><th class="num">Importo</th><th></th>
              </tr>
            </thead>
            <tbody id="righeTbody"></tbody>
          </table>
        </div>
      </div>

      <div id="sidePdfPane" class="panel ${autoSplit ? "" : "hidden"}" style="padding:8px;">
        <div class="inline-row" style="justify-content:space-between;margin-bottom:6px;">
          <strong class="hint">Anteprima PDF originale</strong>
          <div class="inline-row">
            <input id="extractPagesInput" placeholder="Pagine es. 1,2" style="width:115px;padding:3px 7px;" />
            <button type="button" id="btnExtractPages" class="sm">✂️ Estrai</button>
          </div>
        </div>
        <iframe id="sidePdfFrame" title="Anteprima PDF" src="${autoSplit ? `/api/documents/${d.id}/pdf` : ""}"></iframe>
      </div>
    </div>
  `;

  if (ctx.bindNavLinks) ctx.bindNavLinks(root);
  renderRows(d.righe || []);
  recalcLive();
  bindDetailEvents(ctx);

  keyHandlerBound = (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      saveCurrentDoc(ctx);
    }
  };
  window.addEventListener("keydown", keyHandlerBound);
}

function rowTemplate(r, idx) {
  const impDich = r.importo_dichiarato != null ? Number(r.importo_dichiarato) : null;
  const ivaVal = r.aliquota_iva != null ? Number(r.aliquota_iva) : null;
  const impCalc = Number(r.importo_calcolato || 0);
  const mismatch = impDich !== null && Math.abs(impDich - impCalc) > 0.05;
  return `
    <tr class="${mismatch ? "row-mismatch" : ""}" data-imp-dich="${impDich ?? ""}" data-iva="${ivaVal ?? ""}">
      <td>${idx}</td>
      <td><input class="row-inp r-cod" value="${esc(r.codice_articolo || "")}" /></td>
      <td><input class="row-inp r-bob" value="${esc(r.codice_bobina || "")}" /></td>
      <td><input class="row-inp r-desc" value="${esc(r.descrizione || "")}" title="${esc(r.note || "")}" /></td>
      <td><input class="row-inp r-um" value="${esc(r.unita_misura || "")}" /></td>
      <td><input class="row-inp num r-qty" type="number" step="0.01" value="${r.quantita ?? 0}" /></td>
      <td><input class="row-inp num r-molt" type="number" step="0.0001" value="${r.moltiplicatore ?? 1}" /></td>
      <td><input class="row-inp num r-pu" type="number" step="0.0001" value="${r.prezzo_unitario ?? 0}" /></td>
      <td><input class="row-inp r-sc" value="${esc(r.sconti ?? "0")}" /></td>
      <td class="num r-net">${Number(r.prezzo_netto || 0).toFixed(2)}</td>
      <td class="num r-imp">${impCalc.toFixed(2)}</td>
      <td><button type="button" class="sm err btn-del-row">✕</button></td>
    </tr>
  `;
}

function renderRows(righe) {
  const tb = document.getElementById("righeTbody");
  if (!tb) return;
  tb.innerHTML = righe.map((r, i) => rowTemplate(r, i + 1)).join("");
  tb.addEventListener("input", recalcLive);
  tb.addEventListener("click", (e) => {
    if (e.target.closest(".btn-del-row")) {
      e.target.closest("tr")?.remove();
      recalcLive();
    }
  });
}

function recalcLive() {
  let tot = 0;
  document.querySelectorAll("#righeTbody tr").forEach((tr) => {
    const q = parseFloat(tr.querySelector(".r-qty")?.value || 0);
    const m = parseFloat(tr.querySelector(".r-molt")?.value || 1);
    const pu = parseFloat(tr.querySelector(".r-pu")?.value || 0);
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
    const imp = +(q * m * net).toFixed(2);
    tot += imp;
    tr.querySelector(".r-net").textContent = net.toFixed(2);
    tr.querySelector(".r-imp").textContent = imp.toFixed(2);
  });
  const totEl = document.getElementById("liveCalcTotal");
  if (totEl) totEl.textContent = `${tot.toFixed(2)} €`;
  const impRef = parseFloat(document.getElementById("dImponibile")?.value);
  const dichRef = parseFloat(document.getElementById("dTotDich")?.value);
  const ref = !Number.isNaN(impRef) ? impRef : (!Number.isNaN(dichRef) ? dichRef : null);
  const deltaEl = document.getElementById("liveDeltaTotal");
  if (deltaEl) deltaEl.textContent = ref === null ? "--" : `${Math.abs(ref - tot).toFixed(2)} €`;
}

function collectRows() {
  return [...document.querySelectorAll("#righeTbody tr")].map((tr) => {
    const rawImp = tr.dataset.impDich;
    const rawIva = tr.dataset.iva;
    const impDich = rawImp !== undefined && rawImp !== "" && !Number.isNaN(Number(rawImp)) ? Number(rawImp) : null;
    const ivaVal = rawIva !== undefined && rawIva !== "" && !Number.isNaN(Number(rawIva)) ? Number(rawIva) : null;
    return {
      codice_articolo: tr.querySelector(".r-cod")?.value || "",
      codice_bobina: tr.querySelector(".r-bob")?.value || "",
      descrizione: tr.querySelector(".r-desc")?.value || "",
      unita_misura: tr.querySelector(".r-um")?.value || "",
      quantita: parseFloat(tr.querySelector(".r-qty")?.value || 0),
      moltiplicatore: parseFloat(tr.querySelector(".r-molt")?.value || 1),
      prezzo_unitario: parseFloat(tr.querySelector(".r-pu")?.value || 0),
      sconti: tr.querySelector(".r-sc")?.value || "0",
      importo_dichiarato: impDich,
      aliquota_iva: ivaVal,
    };
  });
}

async function saveCurrentDoc(ctx, { reload = true, forceOkIfReview = false } = {}) {
  if (!activeDoc) return false;
  let statoVal = document.getElementById("dStato").value;
  if (forceOkIfReview && (statoVal === "DA_REVISIONARE" || statoVal === "SQUADRATURA")) {
    statoVal = "OK";
  }
  const payload = {
    tipo_documento: document.getElementById("dTipo").value,
    stato: statoVal,
    fornitore: document.getElementById("dFornitore").value,
    numero_ddt: document.getElementById("dNumero").value,
    data_ddt: document.getElementById("dData").value,
    destinatario_nome: document.getElementById("dDestNome").value,
    destinatario_piva: document.getElementById("dDestPiva").value,
    imponibile: document.getElementById("dImponibile").value || null,
    totale_dichiarato: document.getElementById("dTotDich").value || null,
    riferimenti_ddt: document.getElementById("dRifDdt").value || null,
    valuta: document.getElementById("dValuta")?.value || "EUR",
    area_fiscale: document.getElementById("dAreaFiscale")?.value || "IT",
    tasso_cambio: document.getElementById("dTassoCambio")?.value || null,
    controvalore_eur: document.getElementById("dControvaloreEur")?.value || null,
    nota_a_mano: document.getElementById("dNotaMano")?.value || "",
    righe: collectRows(),
  };
  const d = await apiPutJson(`/api/documents/${activeDoc.id}`, payload);
  if (d.ok) {
    toast("Documento salvato");
    broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
    if (ctx.refreshStatus) await ctx.refreshStatus();
    if (reload) await renderDocumentDetailView(document.getElementById("viewRoot"), activeDoc.id, ctx);
    return true;
  }
  return false;
}

function bindDetailEvents(ctx) {
  const reloadDetail = () => renderDocumentDetailView(document.getElementById("viewRoot"), activeDoc.id, ctx);

  document.getElementById("btnNavPrev")?.addEventListener("click", () => {
    if (activeNeighbors.prev_id) ctx.navigate(`/documenti/${activeNeighbors.prev_id}`);
  });
  document.getElementById("btnNavNext")?.addEventListener("click", () => {
    if (activeNeighbors.next_id) ctx.navigate(`/documenti/${activeNeighbors.next_id}`);
  });
  document.getElementById("btnSaveAndNextReview")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const saved = await saveCurrentDoc(ctx, { reload: false, forceOkIfReview: true });
    if (!saved) return;
    if (activeNeighbors.next_review_id) ctx.navigate(`/documenti/${activeNeighbors.next_review_id}`);
    else ctx.navigate("/documenti");
  }));
  document.getElementById("btnCopyDocCard")?.addEventListener("click", (e) => {
    if (!activeDoc) return;
    const d = activeDoc;
    const lines = [
      `=== SCHEDA DOCUMENTO #${d.id} ===`,
      `Tipo: ${d.tipo_documento || ""} | Stato: ${d.stato || ""}`,
      `Fornitore: ${d.fornitore || ""} | Numero: ${d.numero_ddt || ""} | Data: ${d.data_ddt || ""}`,
      `Destinatario: ${d.destinatario_nome || ""} (P.IVA: ${d.destinatario_piva || "N/D"})`,
      `Valuta: ${d.valuta || "EUR"} | Area: ${d.area_fiscale || "IT"} | Imponibile: ${d.imponibile ?? "--"} | Dichiarato: ${d.totale_dichiarato ?? "--"} | Calcolato: ${Number(d.totale_calcolato || 0).toFixed(2)}`,
    ];
    if (d.motivo_revisione) lines.push(`Motivo revisione: ${d.motivo_revisione}`);
    if ((d.auto_corrections || []).length) {
      lines.push("Correzioni automatiche:");
      for (const c of d.auto_corrections) lines.push(`  - ${c}`);
    }
    lines.push("", `Righe (${(d.righe || []).length}):`);
    (d.righe || []).forEach((r, idx) => {
      lines.push(
        `${idx + 1}. [${r.codice_articolo || "-"}] ${r.descrizione || ""} | Q=${r.quantita} ${r.unita_misura || ""} | Molt=${r.moltiplicatore} | PU=${r.prezzo_unitario} | Sc=${r.sconti} | Imp=${Number(r.importo_calcolato || 0).toFixed(2)}${r.codice_bobina ? ` | Bobina=${r.codice_bobina}` : ""}`
      );
    });
    copyText(lines.join("\n"), e.currentTarget, `Scheda documento #${d.id} copiata negli appunti`);
  });
  document.getElementById("btnMergeOrphan")?.addEventListener("click", () => openMergeOrphanPanel(activeDoc, ctx));
  document.getElementById("btnAddCompanyAlias")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const alias = (activeDoc.destinatario_nome || "").trim();
    if (!alias) return;
    const res = await apiPostJson("/api/settings/company/add-alias", { alias, doc_id: activeDoc.id });
    const newStato = res.document?.stato || "";
    toast(newStato === "OK" ? `Alias "${alias}" aggiunto — documento promosso a OK!` : (res.message || `Alias "${alias}" aggiunto`));
    broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
    if (ctx.refreshStatus) await ctx.refreshStatus();
    await reloadDetail();
  }));

  document.getElementById("dValuta")?.addEventListener("change", (e) => {
    const isEur = e.target.value === "EUR";
    document.getElementById("fxCambioWrap")?.classList.toggle("hidden", isEur);
    document.getElementById("fxEurWrap")?.classList.toggle("hidden", isEur);
  });
  document.getElementById("dImponibile")?.addEventListener("input", recalcLive);
  document.getElementById("dTotDich")?.addEventListener("input", recalcLive);
  document.getElementById("btnAddRow")?.addEventListener("click", () => {
    const tb = document.getElementById("righeTbody");
    tb?.insertAdjacentHTML("beforeend", rowTemplate({ unita_misura: "PZ", quantita: 1, moltiplicatore: 1, prezzo_unitario: 0, sconti: "0" }, tb.children.length + 1));
    recalcLive();
  });
  document.getElementById("btnOpenPdf")?.addEventListener("click", () => window.open(`/api/documents/${activeDoc.id}/pdf`, "_blank"));
  document.getElementById("btnTogglePdf")?.addEventListener("click", () => {
    const pane = document.getElementById("sidePdfPane");
    const split = document.getElementById("detailSplit");
    const hidden = pane.classList.toggle("hidden");
    split.classList.toggle("side-by-side", !hidden);
    if (!hidden) document.getElementById("sidePdfFrame").src = `/api/documents/${activeDoc.id}/pdf`;
  });
  document.getElementById("btnSaveDoc")?.addEventListener("click", (e) => withBusy(e.currentTarget, () => saveCurrentDoc(ctx)));
  document.getElementById("btnQuickOk")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    document.getElementById("dStato").value = "OK";
    await saveCurrentDoc(ctx);
  }));
  document.getElementById("btnQuickDiscard")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    document.getElementById("dStato").value = "SCARTATO";
    await saveCurrentDoc(ctx);
  }));
  document.getElementById("btnDeleteDoc")?.addEventListener("click", async () => {
    const ok = await showConfirm("Elimina documento", `Eliminare definitivamente il documento #${activeDoc.id}?`);
    if (!ok) return;
    await apiDelete(`/api/documents/${activeDoc.id}`);
    toast("Documento eliminato");
    broadcastEvent("DOC_DELETED", { id: activeDoc.id });
    if (ctx.refreshStatus) await ctx.refreshStatus();
    ctx.navigate("/documenti");
  });
  document.getElementById("btnReprocessFlash")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    updateActivityBanner("AI_FLASH", `Rielaborazione Flash #${activeDoc.id}...`, 45, true);
    const res = await apiPostJson(`/api/documents/${activeDoc.id}/reprocess`, { mode: "flash" });
    updateActivityBanner("COMPLETATO", `Rielaborato con ${res.model || "Flash"}`, 100, true);
    toast("Rielaborazione Flash completata");
    broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
    await reloadDetail();
  }));
  document.getElementById("btnReprocessFree")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    updateActivityBanner("AI_FREE", `Lettura libera senza template #${activeDoc.id}...`, 45, true);
    const res = await apiPostJson(`/api/documents/${activeDoc.id}/reprocess`, { mode: "free" });
    updateActivityBanner("COMPLETATO", `Lettura libera completata (${res.model || "Flash"})`, 100, true);
    toast("Lettura libera senza template completata");
    broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
    await reloadDetail();
  }));
  document.getElementById("btnReprocessPro")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    updateActivityBanner("AI_PRO", `Rielaborazione PRO #${activeDoc.id}...`, 45, true);
    const res = await apiPostJson(`/api/documents/${activeDoc.id}/reprocess-pro`);
    updateActivityBanner("COMPLETATO", `Rielaborato con ${res.model || "PRO"}`, 100, true);
    toast("Rielaborazione PRO completata");
    broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
    await reloadDetail();
  }));
  document.getElementById("btnAnalyzeGaps")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const d = await apiPostJson(`/api/documents/${activeDoc.id}/analyze-gaps`);
    const rep = d.report || {};
    const lines = [
      `Modello: ${d.model || "N/D"}`,
      `Sintesi: ${rep.sintesi || ""}`,
      "",
      "Lacune:", ...(rep.lacune || []).map((x) => `- ${x}`),
      "",
      "Suggerimenti:", ...(rep.suggerimenti || []).map((x) => `- ${x}`),
    ];
    openReportModal(`🔎 Analisi Documento #${activeDoc.id}`, lines.join("\n"));
  }));
  const openProposal = async (defaultVar = "DEFAULT") => {
    const d = await apiPostJson(`/api/documents/${activeDoc.id}/propose-template`);
    renderTemplateProposalEditor(d.proposal || {}, d.model || "AI", activeDoc, ctx, reloadDetail, defaultVar);
  };
  document.getElementById("btnProposeTpl")?.addEventListener("click", (e) => withBusy(e.currentTarget, () => openProposal("DEFAULT")));
  document.getElementById("btnUpdateTplVariant")?.addEventListener("click", (e) => withBusy(e.currentTarget, () => openProposal("V2_NUOVO_LAYOUT")));
  document.getElementById("btnExtractPages")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const pages = (document.getElementById("extractPagesInput").value || "")
      .split(/[,;\s]+/).map((x) => parseInt(x, 10)).filter((n) => !Number.isNaN(n) && n > 0);
    if (!pages.length) return toast("Inserisci numeri di pagina validi (es. 1,2)");
    await apiPostJson(`/api/documents/${activeDoc.id}/extract-pdf-pages`, { pages });
    toast(`Estratte pagine ${pages.join(", ")}`);
    document.getElementById("sidePdfFrame").src = `/api/documents/${activeDoc.id}/pdf?t=${Date.now()}`;
  }));
}
