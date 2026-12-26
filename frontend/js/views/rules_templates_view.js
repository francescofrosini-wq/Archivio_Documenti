/* Viste Fornitori & Template (/fornitori) e Regole di Automazione (/regole) */

import { apiDelete, apiJson, apiPostJson, apiPutJson } from "../api.js";
import { esc, showConfirm, toast, withBusy } from "../ui_helpers.js";
import { broadcastEvent } from "../window_sync.js";

let templatesCache = [];

export async function renderTemplatesView(root) {
  root.innerHTML = `
    <div class="page-header">
      <h1>🧩 Fornitori &amp; Template di Estrazione (35–50+ Multi-Tipo)</h1>
      <input id="tplSearchInput" placeholder="🔎 Cerca fornitore, tipo, variante o area..." style="width:280px;" />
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
      <div class="inline-row">
        <label class="inline-row" style="gap:5px;cursor:pointer;">
          <input type="checkbox" id="tAttivo" checked style="width:auto;" />
          <span>Template attivo</span>
        </label>
        <button type="button" id="btnSaveTpl" class="primary sm">💾 Approva e Salva Template</button>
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
        approvato: true,
      });
      toast("Template salvato");
      broadcastEvent("TEMPLATES_UPDATED");
      await loadTemplatesTable();
    })
  );
  await loadTemplatesTable();
}

export async function loadTemplatesTable() {
  const d = await apiJson("/api/templates");
  templatesCache = d.templates || [];
  renderTemplatesRows();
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
    btn.addEventListener("click", async () => {
      if (!(await showConfirm("Elimina Template", `Eliminare definitivamente il template #${btn.dataset.delTpl}?`))) return;
      await apiDelete(`/api/templates/${btn.dataset.delTpl}`);
      broadcastEvent("TEMPLATES_UPDATED");
      await loadTemplatesTable();
    });
  });
}

export async function renderRulesView(root) {
  root.innerHTML = `
    <div class="page-header"><h1>🛡️ Regole di Automazione Locale</h1></div>
    <div class="panel">
      <h3 style="margin-top:0;">Nuova Regola Dichiarativa (eseguita in locale prima dell'AI)</h3>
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
        <input id="rChatMsg" placeholder="Oppure chiedi all'assistente: es. Se contiene 'PROFORMA' imposta PREVENTIVO" />
        <button type="button" id="btnRuleChat" class="sm">✨ Proponi con AI/Locale</button>
      </div>
    </div>
    <div class="panel">
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Attiva</th><th>Nome</th><th>Pattern</th><th>Azione</th><th>Valore</th><th>Azioni</th></tr></thead>
          <tbody id="rulesTbody"></tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("btnCreateRule")?.addEventListener("click", (e) =>
    withBusy(e.currentTarget, async () => {
      await apiPostJson("/api/rules", {
        nome: document.getElementById("rNome").value || "Regola",
        pattern_match: document.getElementById("rPattern").value,
        azione_tipo: document.getElementById("rAzione").value,
        azione_valore: document.getElementById("rValore").value,
        attiva: true,
      });
      toast("Regola salvata");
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
  const d = await apiJson("/api/rules");
  tb.innerHTML = (d.rules || []).map((r) => `
    <tr>
      <td>#${r.id}</td>
      <td><button type="button" class="sm ${r.attiva ? "ok" : ""}" data-toggle-rule="${r.id}" data-active="${r.attiva ? 1 : 0}">${r.attiva ? "ON" : "OFF"}</button></td>
      <td><strong>${esc(r.nome)}</strong></td>
      <td><code>${esc(r.pattern_match)}</code></td>
      <td>${esc(r.azione_tipo)}</td>
      <td>${esc(r.azione_valore)}</td>
      <td><button type="button" class="sm err" data-del-rule="${r.id}">Elimina</button></td>
    </tr>
  `).join("") || `<tr><td colspan="7" class="hint" style="text-align:center;">Nessuna regola personalizzata attiva.</td></tr>`;

  tb.querySelectorAll("[data-toggle-rule]").forEach((btn) => {
    btn.addEventListener("click", () => withBusy(btn, async () => {
      const next = btn.dataset.active === "1" ? false : true;
      await apiPutJson(`/api/rules/${btn.dataset.toggleRule}`, { attiva: next, motivo: "Toggle da UI" });
      broadcastEvent("RULES_UPDATED");
      await loadRulesTable();
    }));
  });
  tb.querySelectorAll("[data-del-rule]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const ok = await showConfirm("Elimina regola", `Eliminare la regola #${btn.dataset.delRule}?`);
      if (!ok) return;
      await apiDelete(`/api/rules/${btn.dataset.delRule}`);
      broadcastEvent("RULES_UPDATED");
      await loadRulesTable();
    });
  });
}
