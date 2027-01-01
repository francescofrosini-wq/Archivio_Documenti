/* Pannelli interattivi del dettaglio documento: proposta template leggibile e fusione guidata documenti orfani (V011-04) */

import { apiJson, apiPostJson } from "../api.js";
import { esc, showConfirm, statusBadgeClass, toast, withBusy } from "../ui_helpers.js";
import { broadcastEvent } from "../window_sync.js";

export function renderTemplateProposalEditor(proposal, modelName, activeDoc, ctx, reloadDetail, defaultVariant = "DEFAULT") {
  const box = document.getElementById("templateProposalBox");
  if (!box) return;
  const p = proposal || {};
  const colsText = Array.isArray(p.schema_colonne)
    ? p.schema_colonne.map((c) => `- ${c.colonna || ""} -> ${c.campo || ""}${c.nota ? ` (${c.nota})` : ""}`).join("\n")
    : "";
  box.classList.remove("hidden");
  box.innerHTML = `
    <div class="inline-row" style="justify-content:space-between;margin-bottom:8px;">
      <strong>🧩 Scheda Template Proposta (${esc(modelName || "AI")}) — verifica e salva in 1 clic</strong>
      <button type="button" id="btnCloseTplBox" class="sm icon-btn" title="Chiudi proposta template" aria-label="Chiudi proposta template">✕</button>
    </div>
    <div class="form-grid">
      <div class="field"><label for="ptKey">Chiave Fornitore</label><input id="ptKey" name="ptKey" value="${esc(p.fornitore_key || activeDoc.fornitore || "")}" /></div>
      <div class="field"><label for="ptLabel">Ragione Sociale</label><input id="ptLabel" name="ptLabel" value="${esc(p.fornitore_label || activeDoc.fornitore || "")}" /></div>
      <div class="field"><label for="ptTipo">Tipo Documento</label>
        <select id="ptTipo" name="ptTipo">
          ${["DDT", "FATTURA", "NOTA_CREDITO", "BOLLA_RESO", "CONTO_VISIONE", "OFFERTA", "PREVENTIVO", "LISTINO"]
            .map((t) => `<option value="${t}" ${(p.tipo_documento || activeDoc.tipo_documento || "DDT") === t ? "selected" : ""}>${t}</option>`).join("")}
        </select>
      </div>
      <div class="field"><label for="ptVar">Variante</label><input id="ptVar" name="ptVar" value="${esc(p.variante || defaultVariant)}" /></div>
      <div class="field"><label for="ptArea">Area Fiscale</label>
        <select id="ptArea" name="ptArea">
          ${["IT", "UE", "EXTRA_UE"].map((a) => `<option value="${a}" ${(p.area_fiscale || activeDoc.area_fiscale || "IT") === a ? "selected" : ""}>${a}</option>`).join("")}
        </select>
      </div>
      <div class="field"><label for="ptParole">Parole di riconoscimento</label><input id="ptParole" name="ptParole" value="${esc(p.parole_riconoscimento || activeDoc.fornitore || "")}" /></div>
    </div>
    <div class="field" style="margin-bottom:8px;">
      <label for="ptInstr">Istruzioni leggibili per Gemini</label>
      <textarea id="ptInstr" name="ptInstr" rows="4">${esc(p.istruzioni_ai || colsText)}</textarea>
    </div>
    <div class="inline-row">
      <button type="button" id="btnApproveSaveTpl" class="primary sm">💾 Approva e Salva Template</button>
      <button type="button" id="btnApproveAndReprocess" class="ok sm">💾 Salva e Rielabora con Flash</button>
    </div>
  `;

  document.getElementById("btnCloseTplBox")?.addEventListener("click", () => box.classList.add("hidden"));
  const saveTpl = async () => {
    const res = await apiPostJson("/api/templates", {
      fornitore_key: document.getElementById("ptKey").value,
      fornitore_label: document.getElementById("ptLabel").value,
      tipo_documento: document.getElementById("ptTipo").value,
      variante: document.getElementById("ptVar").value || "DEFAULT",
      area_fiscale: document.getElementById("ptArea").value || "IT",
      parole_riconoscimento: document.getElementById("ptParole").value || "",
      istruzioni_ai: document.getElementById("ptInstr").value || "",
      schema_colonne: Array.isArray(p.schema_colonne) ? p.schema_colonne : [],
      attivo: true,
      approvato: true,
    });
    broadcastEvent("TEMPLATES_UPDATED");
    return res.template;
  };
  document.getElementById("btnApproveSaveTpl")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    await saveTpl();
    toast("Template approvato e salvato");
    box.classList.add("hidden");
  }));
  document.getElementById("btnApproveAndReprocess")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const tpl = await saveTpl();
    toast("Template salvato — avvio rielaborazione con Flash...");
    const rep = await apiPostJson(`/api/documents/${activeDoc.id}/reprocess`, { mode: "flash", template_id: tpl?.id || null });
    toast(`Rielaborato con ${rep.model || "Flash"}`);
    broadcastEvent("DOC_UPDATED", { id: activeDoc.id });
    await reloadDetail();
  }));
}

export async function openMergeOrphanPanel(activeDoc, ctx) {
  const box = document.getElementById("mergeOrphanBox");
  if (!box || !activeDoc) return;
  box.classList.remove("hidden");
  box.innerHTML = `<div class="hint">Ricerca documenti madre compatibili per #${esc(activeDoc.id)}...</div>`;

  let candidates = [];
  try {
    const res = await apiJson(`/api/documents/${activeDoc.id}/merge-candidates`);
    candidates = res.candidates || [];
  } catch (err) {
    box.innerHTML = `<div class="alert-note critical">Errore ricerca candidati: ${esc(err.message)}</div>`;
    return;
  }

  if (!candidates.length) {
    box.innerHTML = `
      <div class="inline-row" style="justify-content:space-between;">
        <strong>🔗 Unisci a un altro documento</strong>
        <button type="button" id="btnCloseMergeBox" class="sm icon-btn" title="Chiudi pannello unione" aria-label="Chiudi pannello unione">✕</button>
      </div>
      <p class="hint" style="margin:8px 0 0;">Nessun altro documento disponibile in archivio in cui unire #${esc(activeDoc.id)}.</p>
    `;
    document.getElementById("btnCloseMergeBox")?.addEventListener("click", () => box.classList.add("hidden"));
    return;
  }

  const renderRowsHtml = (filterText = "") => {
    const q = filterText.trim().toLowerCase();
    const filtered = q
      ? candidates.filter((c) => `${c.id} ${c.fornitore} ${c.tipo_documento} ${c.numero_ddt} ${c.data_ddt} ${c.stato}`.toLowerCase().includes(q))
      : candidates;
    if (!filtered.length) return `<tr><td colspan="7" class="hint">Nessun documento corrisponde al filtro.</td></tr>`;
    return filtered.slice(0, 20).map((c) => `
      <tr>
        <td><strong>#${c.id}</strong></td>
        <td>${esc(c.fornitore || "—")}</td>
        <td>${esc(c.tipo_documento || "")} ${esc(c.numero_ddt || "")}</td>
        <td>${esc(c.data_ddt || "")}</td>
        <td class="num">${Number(c.totale_calcolato || 0).toFixed(2)} €</td>
        <td><span class="badge ${statusBadgeClass(c.stato)}">${esc(c.stato)}</span></td>
        <td><button type="button" class="sm primary btn-do-merge" data-target-id="${c.id}" data-target-label="${esc(`#${c.id} ${c.fornitore} ${c.numero_ddt}`)}">🔗 Unisci qui</button></td>
      </tr>
    `).join("");
  };

  box.innerHTML = `
    <div class="inline-row" style="justify-content:space-between;margin-bottom:8px;">
      <strong>🔗 Unisci documento orfano #${esc(activeDoc.id)} dentro un documento madre</strong>
      <button type="button" id="btnCloseMergeBox" class="sm icon-btn" title="Chiudi pannello unione" aria-label="Chiudi pannello unione">✕</button>
    </div>
    <p class="hint" style="margin:0 0 8px;">
      I documenti dello stesso fornitore e data sono in cima. Le righe e il PDF di <strong>#${esc(activeDoc.id)}</strong> verranno accodati al documento scelto, e l'orfano #${esc(activeDoc.id)} verrà eliminato.
    </p>
    <div class="inline-row" style="margin-bottom:8px;">
      <input id="mergeSearchInput" name="mergeSearchInput" aria-label="Filtra documenti madre per fornitore, numero o data" placeholder="Filtra per fornitore, numero o data..." style="max-width:340px;" />
    </div>
    <div class="table-wrap" style="max-height:220px;">
      <table>
        <thead>
          <tr><th>ID</th><th>Fornitore</th><th>Documento</th><th>Data</th><th class="num">Totale</th><th>Stato</th><th>Azione</th></tr>
        </thead>
        <tbody id="mergeCandidatesTbody">${renderRowsHtml("")}</tbody>
      </table>
    </div>
  `;

  document.getElementById("btnCloseMergeBox")?.addEventListener("click", () => box.classList.add("hidden"));
  document.getElementById("mergeSearchInput")?.addEventListener("input", (e) => {
    const tb = document.getElementById("mergeCandidatesTbody");
    if (tb) tb.innerHTML = renderRowsHtml(e.target.value);
  });
  box.addEventListener("click", async (e) => {
    const btn = e.target.closest(".btn-do-merge");
    if (!btn) return;
    const targetId = Number(btn.dataset.targetId);
    const targetLabel = btn.dataset.targetLabel || `#${targetId}`;
    const ok = await showConfirm(
      "Conferma unione documento",
      `Unire righe e PDF del documento #${activeDoc.id} dentro ${targetLabel} ed eliminare definitivamente #${activeDoc.id}?`
    );
    if (!ok) return;
    await withBusy(btn, async () => {
      const res = await apiPostJson(`/api/documents/${activeDoc.id}/merge-into`, { target_doc_id: targetId });
      toast(res.message || `Documento #${activeDoc.id} unito in #${targetId}`);
      broadcastEvent("DOC_UPDATED", { id: targetId });
      broadcastEvent("DOC_DELETED", { id: activeDoc.id });
      if (ctx.refreshStatus) await ctx.refreshStatus();
      ctx.navigate(`/documenti/${targetId}`);
    });
  });
}
