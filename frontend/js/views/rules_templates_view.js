/* Viste Fornitori & Template (/fornitori) e Regole di Automazione (/regole) */

import { apiDelete, apiJson, apiPostJson, apiPutJson } from "../api.js";
import { esc, showConfirm, toast, withBusy } from "../ui_helpers.js";
import { broadcastEvent } from "../window_sync.js";

let templatesCache = [];
let rulesCache = [];
let editingRuleId = null;

function clearTemplateForm() {
  document.getElementById("tFornKey").value = "";
  document.getElementById("tFornLabel").value = "";
  document.getElementById("tTipoDoc").value = "DDT";
  document.getElementById("tVariante").value = "DEFAULT";
  document.getElementById("tAreaFiscale").value = "IT";
  document.getElementById("tParole").value = "";
  document.getElementById("tIstruzioniAi").value = "";
  const chk = document.getElementById("tAttivo"); if (chk) chk.checked = true;
  const metel = document.getElementById("tMetel"); if (metel) metel.checked = false;
  const arrModo = document.getElementById("tArrModo"); if (arrModo) arrModo.value = "TOTALE_RIGA";
  const arrDec = document.getElementById("tArrDec"); if (arrDec) arrDec.value = "4";
}

export async function renderTemplatesView(root) {
  root.innerHTML = `
    <div class="page-header">
      <h1>🧩 Fornitori &amp; Template di Estrazione (35–50+ Multi-Tipo)</h1>
      <div class="inline-row">
        <button type="button" id="btnReapplyMetel" class="sm" title="Riapplica estrazione codice produttore METEL in locale senza costi AI">⚡ Riapplica METEL (locale)</button>
        <input id="tplSearchInput" name="tplSearchInput" aria-label="Cerca fornitore, tipo, variante o area template" placeholder="🔎 Cerca fornitore, tipo, variante o area..." style="width:260px;" />
      </div>
    </div>
    <div class="panel">
      <h3 style="margin-top:0;">Nuovo / Modifica Template Fornitore</h3>
      <div class="form-grid">
        <div class="field"><label for="tFornKey">Chiave breve (es. COMOLI)</label><input id="tFornKey" /></div>
        <div class="field"><label for="tFornLabel">Ragione Sociale Fornitore</label><input id="tFornLabel" /></div>
        <div class="field"><label for="tTipoDoc">Tipo Documento</label>
          <select id="tTipoDoc">
            ${["DDT", "FATTURA", "NOTA_CREDITO", "BOLLA_RESO", "CONTO_VISIONE", "OFFERTA", "PREVENTIVO", "LISTINO"]
              .map((t) => `<option value="${t}">${t}</option>`).join("")}
          </select>
        </div>
        <div class="field"><label for="tVariante">Variante (es. DEFAULT, V2_2026)</label><input id="tVariante" value="DEFAULT" /></div>
        <div class="field"><label for="tAreaFiscale">Area Fiscale</label>
          <select id="tAreaFiscale">
            <option value="IT">IT — Italia</option>
            <option value="UE">UE — Unione Europea</option>
            <option value="EXTRA_UE">EXTRA_UE — Extra-UE</option>
          </select>
        </div>
        <div class="field"><label for="tParole">Parole riconoscimento (nome, P.IVA, VAT)</label><input id="tParole" placeholder="Es. COMOLI, FERRARI, 00123456789" /></div>
      </div>
      <div class="field" style="margin-bottom:10px;">
        <label for="tIstruzioniAi">Istruzioni precise colonne / layout per Gemini</label>
        <textarea id="tIstruzioniAi" rows="4"></textarea>
      </div>
      <div class="form-grid">
        <div class="field"><label for="tArrModo">Arrotondamento riga</label>
          <select id="tArrModo">
            <option value="TOTALE_RIGA">Solo sul totale di riga</option>
            <option value="NETTO_UNITARIO">Prima sul netto unitario</option>
          </select>
        </div>
        <div class="field"><label for="tArrDec">Decimali netto unitario</label>
          <select id="tArrDec">
            <option value="2">2 decimali</option>
            <option value="3">3 decimali</option>
            <option value="4" selected>4 decimali</option>
          </select>
        </div>
        <div class="field" style="justify-content:end;">
          <label class="inline-row" style="gap:6px;cursor:pointer;">
            <input type="checkbox" id="tMetel" />
            <span><strong>Codice METEL (AAABBBBBBBB) in testa descrizione</strong></span>
          </label>
        </div>
      </div>
      <div class="inline-row">
        <label class="inline-row" style="gap:5px;cursor:pointer;">
          <input type="checkbox" id="tAttivo" checked style="width:auto;" />
          <span>Template attivo</span>
        </label>
        <button type="button" id="btnSaveTpl" class="primary sm">💾 Approva e Salva Template</button>
        <button type="button" id="btnResetTpl" class="sm">↺ Pulisci</button>
      </div>
    </div>
    <div class="panel">
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Fornitore</th><th>Tipo / Variante</th><th>Area</th><th>Salute / Stato</th><th>Parole chiave &amp; Istruzioni</th><th>Azioni</th></tr></thead>
          <tbody id="templatesTbody"></tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("tplSearchInput")?.addEventListener("input", () => renderTemplatesRows());
  document.getElementById("btnReapplyMetel")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const ok = await showConfirm("Riapplica regola METEL", "Riapplicare la separazione codice produttore METEL in locale ai documenti non bloccati? Verrà creato prima un backup automatico.");
    if (!ok) return;
    const res = await apiPostJson("/api/documents/reapply-metel");
    toast(res.message || "Regola METEL riapplicata");
    broadcastEvent("DOC_UPDATED");
  }));
  document.getElementById("btnSaveTpl")?.addEventListener("click", (e) =>
    withBusy(e.currentTarget, async () => {
      await apiPostJson("/api/templates", {
        fornitore_key: document.getElementById("tFornKey").value,
        fornitore_label: document.getElementById("tFornLabel").value,
        tipo_documento: document.getElementById("tTipoDoc").value,
        variante: document.getElementById("tVariante").value || "DEFAULT",
        area_fiscale: document.getElementById("tAreaFiscale").value || "IT",
        parole_riconoscimento: document.getElementById("tParole").value || "",
        attivo: document.getElementById("tAttivo").checked,
        istruzioni_ai: document.getElementById("tIstruzioniAi").value,
        estrai_codice_metel: Boolean(document.getElementById("tMetel")?.checked),
        arrotondamento_modo: document.getElementById("tArrModo")?.value || "TOTALE_RIGA",
        arrotondamento_decimali: parseInt(document.getElementById("tArrDec")?.value || "4", 10),
        approvato: true,
      });
      toast("Template salvato");
      clearTemplateForm();
      broadcastEvent("TEMPLATES_UPDATED");
      await loadTemplatesTable();
    })
  );
  document.getElementById("btnResetTpl")?.addEventListener("click", clearTemplateForm);
  await loadTemplatesTable();
}

export async function loadTemplatesTable() {
  try { const d = await apiJson("/api/templates"); templatesCache = d.templates || []; renderTemplatesRows(); }
  catch (err) { toast(`Errore caricamento template: ${err.message || err}`, "err"); }
}

function renderTemplatesRows() {
  const tb = document.getElementById("templatesTbody");
  if (!tb) return;
  const q = (document.getElementById("tplSearchInput")?.value || "").trim().toLowerCase();
  const filtered = templatesCache.filter((t) => {
    if (!q) return true;
    const hay = `${t.fornitore_key} ${t.fornitore_label} ${t.tipo_documento} ${t.variante} ${t.area_fiscale} ${t.parole_riconoscimento}`.toLowerCase();
    return hay.includes(q);
  });

  tb.innerHTML = filtered.map((t) => {
    const idx = templatesCache.indexOf(t);
    const isAct = Number(t.attivo ?? 1) === 1;
    const warnBadge = Number(t.layout_warning || 0) === 1
      ? `<span class="badge warn" title="Fallimenti consecutivi recenti: il fornitore potrebbe aver cambiato grafica">⚠️ Layout forse cambiato</span>`
      : "";
    return `
      <tr>
        <td>#${t.id}</td>
        <td><strong>${esc(t.fornitore_label || t.fornitore_key)}</strong><div class="hint">${esc(t.fornitore_key)} · usi: ${t.utilizzo_count || 0}</div></td>
        <td><span class="badge info">${esc(t.tipo_documento)}</span><div class="hint">${esc(t.variante || "DEFAULT")}</div></td>
        <td>${esc(t.area_fiscale || "IT")}</td>
        <td>
          <span class="badge ${isAct ? "ok" : "err"}">${isAct ? "ATTIVO" : "DISATTIVO"}</span>
          ${warnBadge}
        </td>
        <td style="max-width:340px;">
          <div class="hint" style="margin-bottom:4px;">🔑 ${esc(t.parole_riconoscimento || "--")}</div>
          <div>${esc(t.istruzioni_ai)}</div>
        </td>
        <td>
          <div class="inline-row">
            <button type="button" class="sm" data-edit-tpl="${idx}">✏️ Modifica</button>
            <button type="button" class="sm" data-toggle-tpl="${t.id}">${isAct ? "⏸" : "▶"}</button>
            <button type="button" class="sm err" data-del-tpl="${t.id}">✕</button>
          </div>
        </td>
      </tr>
    `;
  }).join("") || `<tr><td colspan="7" class="hint">Nessun template trovato.</td></tr>`;

  tb.querySelectorAll("[data-edit-tpl]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const t = templatesCache[Number(btn.dataset.editTpl)];
      if (!t) return;
      document.getElementById("tFornKey").value = t.fornitore_key || "";
      document.getElementById("tFornLabel").value = t.fornitore_label || "";
      document.getElementById("tTipoDoc").value = t.tipo_documento || "DDT";
      document.getElementById("tVariante").value = t.variante || "DEFAULT";
      document.getElementById("tAreaFiscale").value = t.area_fiscale || "IT";
      document.getElementById("tParole").value = t.parole_riconoscimento || "";
      document.getElementById("tAttivo").checked = Number(t.attivo ?? 1) === 1;
      document.getElementById("tIstruzioniAi").value = t.istruzioni_ai || "";
      if (document.getElementById("tMetel")) document.getElementById("tMetel").checked = Number(t.estrai_codice_metel || 0) === 1;
      if (document.getElementById("tArrModo")) document.getElementById("tArrModo").value = t.arrotondamento_modo || "TOTALE_RIGA";
      if (document.getElementById("tArrDec")) document.getElementById("tArrDec").value = String(t.arrotondamento_decimali || 4);
      toast(`Template ${t.fornitore_key} (${t.tipo_documento}) caricato`);
    });
  });
  tb.querySelectorAll("[data-toggle-tpl]").forEach((btn) => {
    btn.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
      await apiPostJson(`/api/templates/${btn.dataset.toggleTpl}/toggle`);
      broadcastEvent("TEMPLATES_UPDATED");
      await loadTemplatesTable();
    }));
  });
  tb.querySelectorAll("[data-del-tpl]").forEach((btn) => {
    btn.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
      if (!(await showConfirm("Elimina Template", `Eliminare definitivamente il template #${btn.dataset.delTpl}?`))) return;
      await apiDelete(`/api/templates/${btn.dataset.delTpl}`);
      broadcastEvent("TEMPLATES_UPDATED");
      await loadTemplatesTable();
    }));
  });
}

function resetRuleForm() {
  editingRuleId = null;
  const title = document.getElementById("ruleFormTitle");
  if (title) title.textContent = "Nuova Regola Dichiarativa (eseguita in locale e post-Gemini)";
  const btn = document.getElementById("btnCreateRule");
  if (btn) btn.textContent = "➕ Salva Regola";
  document.getElementById("btnCancelEditRule")?.classList.add("hidden");
  document.getElementById("rNome").value = ""; document.getElementById("rPattern").value = "";
  document.getElementById("rAzione").value = "SET_TIPO_DOCUMENTO"; document.getElementById("rValore").value = "";
}

async function openRuleVersionsPanel(ruleId) {
  const box = document.getElementById("ruleVersionsBox");
  if (!box) return;
  box.classList.remove("hidden");
  box.innerHTML = `<div class="hint">Caricamento cronologia regola #${esc(ruleId)}...</div>`;
  let d;
  try { d = await apiJson(`/api/rules/${ruleId}/versions`); }
  catch (err) { box.innerHTML = `<div class="alert-note critical">Errore cronologia regola #${esc(ruleId)}: ${esc(err.message || err)}</div>`; return; }
  const versions = d.versions || [];
  const rowsHtml = versions.map((v) => {
    let snap = {};
    try { snap = JSON.parse(v.snapshot_json || "{}"); } catch { snap = {}; }
    return `
      <tr>
        <td><strong>v${esc(v.versione)}</strong></td>
        <td>${esc(v.created_at || "")}</td>
        <td>${esc(v.motivo || "")}</td>
        <td><strong>${esc(snap.nome || "")}</strong> · <code>${esc(snap.pattern_match || "")}</code> → ${esc(snap.azione_tipo || "")} (${esc(snap.azione_valore || "")})</td>
        <td><button type="button" class="sm primary" data-rollback-rule="${ruleId}" data-rollback-ver="${v.id}">↩ Ripristina</button></td>
      </tr>
    `;
  }).join("") || `<tr><td colspan="5" class="hint">Nessuna versione registrata.</td></tr>`;

  box.innerHTML = `
    <div class="page-header" style="margin-bottom:8px;">
      <h3 style="margin:0;">🕒 Cronologia Versioni — Regola #${esc(ruleId)}</h3>
      <button type="button" id="btnCloseRuleVersions" class="sm">✕ Chiudi</button>
    </div>
    <div class="table-wrap" style="max-height:240px;">
      <table>
        <thead><tr><th>Ver.</th><th>Data</th><th>Motivo</th><th>Contenuto salvato</th><th>Azione</th></tr></thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>
  `;

  document.getElementById("btnCloseRuleVersions")?.addEventListener("click", () => box.classList.add("hidden"));
  box.querySelectorAll("[data-rollback-ver]").forEach((btn) => {
    btn.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
      const rid = btn.dataset.rollbackRule;
      const vid = btn.dataset.rollbackVer;
      await apiPostJson(`/api/rules/${rid}/rollback/${vid}`);
      toast(`Regola #${rid} ripristinata`);
      broadcastEvent("RULES_UPDATED");
      await loadRulesTable();
      await openRuleVersionsPanel(rid);
    }));
  });
}

export async function renderRulesView(root) {
  editingRuleId = null;
  root.innerHTML = `
    <div class="page-header"><h1>🛡️ Regole di Automazione Locale</h1></div>
    <div class="panel">
      <h3 id="ruleFormTitle" style="margin-top:0;">Nuova Regola Dichiarativa (eseguita in locale e post-Gemini)</h3>
      <div class="form-grid">
        <div class="field"><label for="rNome">Nome regola</label><input id="rNome" placeholder="Es. Conto Visione" /></div>
        <div class="field"><label for="rPattern">Testo da intercettare</label><input id="rPattern" placeholder="Es. CONTO VISIONE" /></div>
        <div class="field"><label for="rAzione">Azione</label>
          <select id="rAzione">
            <option value="SET_TIPO_DOCUMENTO">Imposta Tipo Documento</option>
            <option value="SKIP_TO_REVIEW">Ferma in locale (DA_REVISIONARE senza AI)</option>
            <option value="SCARTA_IN_LOCALE">Scarta in locale (blocca prima di Gemini)</option>
            <option value="CHECK_AZIENDA_ETICHETTA">Etichetta controllo azienda</option>
            <option value="SET_DIVISORE">Imposta divisore prezzo (/10, /100, /1000)</option>
          </select>
        </div>
        <div class="field"><label for="rValore">Valore azione</label><input id="rValore" placeholder="Es. CONTO_VISIONE / FATTURA" /></div>
      </div>
      <div class="inline-row">
        <button type="button" id="btnCreateRule" class="primary sm">➕ Salva Regola</button>
        <button type="button" id="btnCancelEditRule" class="sm hidden">✕ Annulla modifica</button>
        <input id="rChatMsg" name="rChatMsg" aria-label="Richiesta in linguaggio naturale per proporre una regola" placeholder="Oppure chiedi all'assistente: es. Se contiene 'PROFORMA' imposta PREVENTIVO" />
        <button type="button" id="btnRuleChat" class="sm">✨ Proponi con AI/Locale</button>
      </div>
    </div>
    <div id="ruleVersionsBox" class="panel hidden" style="border-left:4px solid var(--primary);"></div>
    <div class="panel">
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Attiva</th><th>Nome</th><th>Pattern</th><th>Azione</th><th>Valore</th><th>Azioni</th></tr></thead>
          <tbody id="rulesTbody"></tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("btnCancelEditRule")?.addEventListener("click", resetRuleForm);
  document.getElementById("btnCreateRule")?.addEventListener("click", (e) =>
    withBusy(e.currentTarget, async () => {
      const payload = {
        nome: document.getElementById("rNome").value || "Regola",
        pattern_match: document.getElementById("rPattern").value,
        azione_tipo: document.getElementById("rAzione").value,
        azione_valore: document.getElementById("rValore").value,
      };
      if (editingRuleId) {
        await apiPutJson(`/api/rules/${editingRuleId}`, { ...payload, motivo: "Modifica da UI" });
        toast(`Regola #${editingRuleId} aggiornata`);
      } else {
        await apiPostJson("/api/rules", { ...payload, attiva: true });
        toast("Regola salvata");
      }
      resetRuleForm();
      broadcastEvent("RULES_UPDATED");
      await loadRulesTable();
    })
  );

  document.getElementById("btnRuleChat")?.addEventListener("click", (e) =>
    withBusy(e.currentTarget, async () => {
      const msg = document.getElementById("rChatMsg").value.trim();
      if (!msg) return toast("Scrivi una richiesta per proporre una regola");
      const d = await apiPostJson("/api/rules/chat-propose", { message: msg });
      toast(d.reply || "Bozza pronta");
      if (d.proposed_rule) {
        document.getElementById("rNome").value = d.proposed_rule.nome || "";
        document.getElementById("rPattern").value = d.proposed_rule.pattern_match || "";
        document.getElementById("rAzione").value = d.proposed_rule.azione_tipo || "SET_TIPO_DOCUMENTO";
        document.getElementById("rValore").value = d.proposed_rule.azione_valore || "";
      }
    })
  );

  await loadRulesTable();
}

export async function loadRulesTable() {
  const tb = document.getElementById("rulesTbody");
  if (!tb) return;
  let d;
  try { d = await apiJson("/api/rules"); }
  catch (err) { toast(`Errore caricamento regole: ${err.message || err}`, "err"); return; }
  rulesCache = d.rules || [];
  tb.innerHTML = rulesCache.map((r, idx) => `
    <tr>
      <td>#${r.id}</td>
      <td><button type="button" class="sm ${r.attiva ? "ok" : ""}" data-toggle-rule="${r.id}" data-active="${r.attiva ? 1 : 0}">${r.attiva ? "ON" : "OFF"}</button></td>
      <td><strong>${esc(r.nome)}</strong></td>
      <td><code>${esc(r.pattern_match)}</code></td>
      <td>${esc(r.azione_tipo)}</td>
      <td>${esc(r.azione_valore)}</td>
      <td>
        <div class="inline-row">
          <button type="button" class="sm" data-edit-rule="${idx}">✏️ Modifica</button>
          <button type="button" class="sm" data-versions-rule="${r.id}">🕒 Versioni</button>
          <button type="button" class="sm err" data-del-rule="${r.id}">Elimina</button>
        </div>
      </td>
    </tr>
  `).join("") || `<tr><td colspan="7" class="hint" style="text-align:center;">Nessuna regola personalizzata attiva.</td></tr>`;

  tb.querySelectorAll("[data-edit-rule]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const r = rulesCache[Number(btn.dataset.editRule)];
      if (!r) return;
      editingRuleId = r.id;
      const title = document.getElementById("ruleFormTitle");
      if (title) title.textContent = `Modifica Regola #${r.id} (salva nuova versione in cronologia)`;
      const saveBtn = document.getElementById("btnCreateRule");
      if (saveBtn) saveBtn.textContent = "💾 Aggiorna Regola";
      document.getElementById("btnCancelEditRule")?.classList.remove("hidden");
      document.getElementById("rNome").value = r.nome || "";
      document.getElementById("rPattern").value = r.pattern_match || "";
      document.getElementById("rAzione").value = r.azione_tipo || "SET_TIPO_DOCUMENTO";
      document.getElementById("rValore").value = r.azione_valore || "";
      toast(`Regola #${r.id} caricata per modifica`);
    });
  });
  tb.querySelectorAll("[data-versions-rule]").forEach((btn) => {
    btn.addEventListener("click", () => openRuleVersionsPanel(btn.dataset.versionsRule));
  });
  tb.querySelectorAll("[data-toggle-rule]").forEach((btn) => {
    btn.addEventListener("click", () => withBusy(btn, async () => {
      const next = btn.dataset.active === "1" ? false : true;
      await apiPutJson(`/api/rules/${btn.dataset.toggleRule}`, { attiva: next, motivo: "Toggle da UI" });
      broadcastEvent("RULES_UPDATED");
      await loadRulesTable();
    }));
  });
  tb.querySelectorAll("[data-del-rule]").forEach((btn) => {
    btn.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
      const ok = await showConfirm("Elimina regola", `Eliminare la regola #${btn.dataset.delRule}?`);
      if (!ok) return;
      await apiDelete(`/api/rules/${btn.dataset.delRule}`);
      if (String(editingRuleId) === String(btn.dataset.delRule)) resetRuleForm();
      broadcastEvent("RULES_UPDATED");
      await loadRulesTable();
    }));
  });
}
