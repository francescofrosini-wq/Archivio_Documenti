/* Viste Fornitori & Template (/fornitori) e Regole di Automazione (/regole) */

import { apiDelete, apiJson, apiPostJson, apiPutJson } from "../api.js";
import { esc, showConfirm, toast, withBusy } from "../ui_helpers.js";
import { broadcastEvent } from "../window_sync.js";

let templatesCache = [];

export async function renderTemplatesView(root) {
  root.innerHTML = `
    <div class="page-header"><h1>🧩 Fornitori &amp; Template di Estrazione</h1></div>
    <div class="panel">
      <h3 style="margin-top:0;">Nuovo / Modifica Template</h3>
      <div class="form-grid">
        <div class="field"><label for="tFornKey">Chiave breve (es. COMOLI)</label><input id="tFornKey" /></div>
        <div class="field"><label for="tFornLabel">Ragione Sociale Fornitore</label><input id="tFornLabel" /></div>
        <div class="field"><label for="tTipoDoc">Tipo Documento</label>
          <select id="tTipoDoc">
            ${["DDT", "FATTURA", "NOTA_CREDITO", "BOLLA_RESO", "OFFERTA", "PREVENTIVO", "LISTINO"]
              .map((t) => `<option value="${t}">${t}</option>`).join("")}
          </select>
        </div>
      </div>
      <div class="field" style="margin-bottom:10px;">
        <label for="tIstruzioniAi">Istruzioni precise colonne / layout per Gemini</label>
        <textarea id="tIstruzioniAi" rows="4"></textarea>
      </div>
      <button type="button" id="btnSaveTpl" class="primary sm">💾 Salva Template</button>
    </div>
    <div class="panel">
      <div class="table-wrap">
        <table>
          <thead><tr><th>ID</th><th>Chiave</th><th>Fornitore</th><th>Tipo</th><th>Stato</th><th>Istruzioni AI</th><th></th></tr></thead>
          <tbody id="templatesTbody"></tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("btnSaveTpl")?.addEventListener("click", (e) =>
    withBusy(e.currentTarget, async () => {
      await apiPostJson("/api/templates", {
        fornitore_key: document.getElementById("tFornKey").value,
        fornitore_label: document.getElementById("tFornLabel").value,
        tipo_documento: document.getElementById("tTipoDoc").value,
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
  const tb = document.getElementById("templatesTbody");
  if (!tb) return;
  const d = await apiJson("/api/templates");
  templatesCache = d.templates || [];
  tb.innerHTML = templatesCache.map((t, idx) => `
    <tr>
      <td>#${t.id}</td>
      <td><strong>${esc(t.fornitore_key)}</strong></td>
      <td>${esc(t.fornitore_label)}</td>
      <td>${esc(t.tipo_documento)}</td>
      <td><span class="badge ${t.approvato ? "ok" : "warn"}">${t.approvato ? "APPROVATO" : "BOZZA"}</span></td>
      <td style="max-width:380px;">${esc(t.istruzioni_ai)}</td>
      <td><button type="button" class="sm" data-edit-tpl="${idx}">✏️ Modifica</button></td>
    </tr>
  `).join("") || `<tr><td colspan="7" class="hint">Nessun template salvato.</td></tr>`;

  tb.querySelectorAll("[data-edit-tpl]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const t = templatesCache[Number(btn.dataset.editTpl)];
      if (!t) return;
      document.getElementById("tFornKey").value = t.fornitore_key || "";
      document.getElementById("tFornLabel").value = t.fornitore_label || "";
      document.getElementById("tTipoDoc").value = t.tipo_documento || "DDT";
      document.getElementById("tIstruzioniAi").value = t.istruzioni_ai || "";
      toast(`Template ${t.fornitore_key} caricato`);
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
