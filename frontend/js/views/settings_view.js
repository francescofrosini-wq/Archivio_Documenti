/* Vista Impostazioni in 4 sezioni: Aspetto/UI, Comportamento AI & Scansioni, Azienda & Sync 2 PC, Log & Diagnostica (V011-05) */

import { apiDelete, apiJson, apiPostJson } from "../api.js";
import {
  DENSITY_KEY,
  FONT_KEY,
  THEME_KEY,
  applyFontSize,
  applyTableDensity,
  applyTheme,
  copyText,
  esc,
  showConfirm,
  toast,
  withBusy,
} from "../ui_helpers.js";
import { broadcastEvent } from "../window_sync.js";

let currentLogLevel = "";
let currentLogModulo = "";
let currentLogQuery = "";
let lastLoadedLogs = [];

export async function renderSettingsView(root, ctx) {
  const s = ctx.lastStatus || (await apiJson("/api/status"));
  const p = s.company_profile || {};
  const syncSt = s.sync_status || {};
  const curTheme = localStorage.getItem(THEME_KEY) || "dark";
  const curFont = localStorage.getItem(FONT_KEY) || "normal";
  const curDensity = localStorage.getItem(DENSITY_KEY) || "normal";
  const autoProChecked = s.ai_auto_pro_on_squaring ? "checked" : "";
  const discardBlankChecked = s.discard_blank_default !== false ? "checked" : "";

  root.innerHTML = `
    <div class="page-header">
      <h1>⚙️ Impostazioni, Sync 2 PC &amp; Sistema</h1>
      <div class="inline-row">
        <button type="button" id="btnCopyDiagTop" class="sm primary">📋 Copia Diagnostica</button>
        <span class="hint">Dati locali: <code>${esc(s.data_root || "")}</code></span>
      </div>
    </div>

    <div class="panel" id="secAppearance">
      <h3 style="margin-top:0;">1. 🎨 Aspetto &amp; Interfaccia (UI)</h3>
      <div class="hint" style="margin-bottom:8px;">
        Le preferenze di aspetto si sincronizzano in tempo reale su tutte le schede/finestre aperte sullo stesso PC.
      </div>
      <div class="form-grid">
        <div class="field"><label for="sTheme">Tema</label>
          <select id="sTheme">
            <option value="dark" ${curTheme === "dark" ? "selected" : ""}>Scuro</option>
            <option value="light" ${curTheme === "light" ? "selected" : ""}>Chiaro</option>
            <option value="auto" ${curTheme === "auto" ? "selected" : ""}>Automatico (sistema)</option>
          </select>
        </div>
        <div class="field"><label for="sFont">Dimensione carattere</label>
          <select id="sFont">
            <option value="compact" ${curFont === "compact" ? "selected" : ""}>Compatto (12px)</option>
            <option value="normal" ${curFont === "normal" ? "selected" : ""}>Normale (13px)</option>
            <option value="large" ${curFont === "large" ? "selected" : ""}>Grande (14.5px)</option>
            <option value="xlarge" ${curFont === "xlarge" ? "selected" : ""}>Molto grande (16px)</option>
          </select>
        </div>
        <div class="field"><label for="sDensity">Densità tabelle</label>
          <select id="sDensity">
            <option value="compact" ${curDensity === "compact" ? "selected" : ""}>Compatta (più righe visibili)</option>
            <option value="normal" ${curDensity === "normal" ? "selected" : ""}>Normale</option>
            <option value="comfortable" ${curDensity === "comfortable" ? "selected" : ""}>Comoda (più spazio)</option>
          </select>
        </div>
      </div>
    </div>

    <div class="panel" id="secAiBehavior">
      <h3 style="margin-top:0;">2. 🤖 Comportamento AI &amp; Scansioni</h3>
      <div class="alert-note" style="margin-bottom:10px;border-left:4px solid var(--primary);background:rgba(37,99,235,0.08);">
        <span>🔒</span>
        <span>
          <strong>Avviso Privacy Aziendale — Google Gemini API (Pay-As-You-Go):</strong>
          per elaborare DDT e fatture reali utilizza una chiave collegata al <strong>piano a consumo (Pay-As-You-Go)</strong> di Google AI Studio (pochi centesimi al mese) e non il piano gratuito: sul piano a pagamento Google non utilizza i tuoi documenti per addestrare i propri modelli. La chiave viene cifrata localmente con Windows DPAPI e <strong>non viene mai esportata</strong> nella cartella Sync.
        </span>
      </div>
      <div class="inline-row" style="margin-bottom:10px;">
        <input id="sApiKey" type="password" placeholder="Inserisci nuova API Key Gemini (cifrata Windows DPAPI, mai esportata su Sync)" />
        <button type="button" id="btnSaveApiKey" class="primary sm">Salva API Key</button>
        <span id="sApiKeySrc" class="badge info">Sorgente: ${esc(s.api_key_source || "NONE")}</span>
      </div>
      <div class="form-grid">
        <div class="field"><label for="sModelsFlash">Modelli Flash (ordine di priorità)</label><input id="sModelsFlash" value="${esc((s.models_flash || []).join(", "))}" /></div>
        <div class="field"><label for="sModelsPro">Modelli PRO (rielaborazione / analisi)</label><input id="sModelsPro" value="${esc((s.models_pro || []).join(", "))}" /></div>
      </div>
      <div class="inline-row" style="margin-bottom:12px;">
        <button type="button" id="btnDiscoverModels" class="sm">🔍 Rileva modelli da Google</button>
        <button type="button" id="btnSaveModels" class="sm">Salva modelli</button>
        <span id="sModelsOut" class="hint"></span>
      </div>
      <hr style="border:none;border-top:1px solid var(--border);margin:10px 0;" />
      <div style="display:flex;flex-direction:column;gap:8px;margin-bottom:10px;">
        <label class="inline-row" style="gap:8px;cursor:pointer;">
          <input type="checkbox" id="sAutoProSquaring" ${autoProChecked} style="width:auto;" />
          <span><strong>Passa automaticamente a Gemini PRO in caso di SQUADRATURA</strong> <span class="hint">(consigliato se hai quota PRO attiva)</span></span>
        </label>
        <label class="inline-row" style="gap:8px;cursor:pointer;">
          <input type="checkbox" id="sDiscardBlankDefault" ${discardBlankChecked} style="width:auto;" />
          <span><strong>Scarta automaticamente i fogli bianchi (retro vuoto)</strong> durante il precontrollo scansioni</span>
        </label>
      </div>
      <div class="form-grid">
        <div class="field"><label for="sBatchPages">Soglia blocco grande (pagine per sotto-blocco)</label><input id="sBatchPages" type="number" min="5" value="${esc(s.large_batch_max_pages ?? 25)}" /></div>
        <div class="field"><label for="sBatchMb">Soglia blocco grande (MB)</label><input id="sBatchMb" type="number" min="2" step="0.5" value="${esc(s.large_batch_max_mb ?? 15)}" /></div>
      </div>
      <button type="button" id="btnSaveAiPrefs" class="primary sm">💾 Salva preferenze AI &amp; Scansioni</button>
    </div>

    <div class="panel" id="secCompanySync">
      <h3 style="margin-top:0;">3. 🏢 Profilo Azienda, Sync 2 PC &amp; Backup</h3>
      <div class="form-grid">
        <div class="field"><label for="sAzNome">Ragione Sociale</label><input id="sAzNome" value="${esc(p.nome || "")}" /></div>
        <div class="field"><label for="sAzPiva">Partita IVA</label><input id="sAzPiva" value="${esc(p.piva || "")}" /></div>
      </div>
      <div class="field" style="margin-bottom:10px;">
        <label for="sAzAlias">Alias riconosciuti (separati da virgola)</label>
        <div class="inline-row">
          <input id="sAzAlias" value="${esc(p.alias || "")}" />
          <button type="button" id="btnGenAliases" class="sm">✨ Genera alias</button>
          <button type="button" id="btnSaveCompany" class="primary sm">Salva azienda</button>
        </div>
      </div>
      <hr style="border:none;border-top:1px solid var(--border);margin:12px 0;" />
      <div class="hint" style="margin-bottom:6px;">
        <strong>Sync 2 PC su reti diverse (Dropbox / OneDrive / Google Drive):</strong> ogni PC usa il proprio database locale veloce; la cartella Sync scambia snapshot verificati SHA-256 escludendo sempre segreti DPAPI.
      </div>
      <div class="inline-row" style="margin-bottom:8px;">
        <input id="sSyncFolder" value="${esc(s.sync_folder || "")}" placeholder="Es. C:\\Users\\...\\Dropbox\\ArchivioDocumenti_Sync" />
        <button type="button" id="btnSaveSyncFolder" class="sm">Salva percorso</button>
      </div>
      <div class="inline-row" style="margin-bottom:8px;flex-wrap:wrap;">
        <button type="button" id="btnSyncExport" class="ok sm">⬆️ Esporta verso Sync</button>
        <button type="button" id="btnSyncImport" class="warn sm">⬇️ Importa da Sync</button>
        <button type="button" id="btnBackupNow" class="sm">💾 Crea Backup ora</button>
        <button type="button" id="btnDbMaint" class="sm">🧹 Manutenzione VACUUM</button>
        <button type="button" id="btnDbReset" class="err sm">💥 Reset Archivio</button>
        <span id="sLastBackup" class="hint">Ultimo backup: ${esc(s.last_backup_at || "N/D")}</span>
      </div>
      <div id="sSyncMsg" class="hint">${esc(syncSt.message || "")}</div>
    </div>

    <div class="panel" id="secLogsDiag">
      <div class="page-header" style="margin-bottom:8px;">
        <h3 style="margin:0;">4. 📜 Log Applicativi &amp; Diagnostica</h3>
        <div class="inline-row" style="flex-wrap:wrap;">
          <button type="button" id="btnCopyLogs" class="sm">📋 Copia log filtrati</button>
          <button type="button" id="btnCopyDiag" class="sm primary">📋 Copia Diagnostica (zero segreti)</button>
          <button type="button" id="btnClearLogs" class="sm">🗑️ Pulisci log</button>
        </div>
      </div>
      <div class="filters-row" style="margin-bottom:8px;">
        <div class="inline-row" id="logLevelGroup">
          <button type="button" class="sm ${currentLogLevel === "" ? "primary" : ""}" data-log-lvl="">Tutti</button>
          <button type="button" class="sm ${currentLogLevel === "ERROR" ? "err" : ""}" data-log-lvl="ERROR">ERROR</button>
          <button type="button" class="sm ${currentLogLevel === "WARN" ? "warn" : ""}" data-log-lvl="WARN">WARN</button>
          <button type="button" class="sm ${currentLogLevel === "INFO" ? "primary" : ""}" data-log-lvl="INFO">INFO</button>
        </div>
        <input id="logFilterModulo" placeholder="Modulo (es. AI, SYNC, SMART_MERGE)" value="${esc(currentLogModulo)}" style="width:220px;" />
        <input id="logFilterQuery" class="grow" placeholder="Cerca nei messaggi..." value="${esc(currentLogQuery)}" />
        <button type="button" id="btnRefreshLogs" class="sm">🔄 Filtra</button>
      </div>
      <div class="table-wrap" style="max-height:300px;">
        <table>
          <thead><tr><th>Data</th><th>Liv.</th><th>Modulo</th><th>Messaggio</th></tr></thead>
          <tbody id="logsTbody"></tbody>
        </table>
      </div>
    </div>
  `;

  bindSettingsEvents(ctx);
  await loadLogsTable();
}

async function loadLogsTable() {
  const tb = document.getElementById("logsTbody");
  if (!tb) return;
  const qs = new URLSearchParams({ limit: "200" });
  if (currentLogLevel) qs.set("livello", currentLogLevel);
  if (currentLogModulo.trim()) qs.set("modulo", currentLogModulo.trim());
  if (currentLogQuery.trim()) qs.set("q", currentLogQuery.trim());
  const d = await apiJson(`/api/logs?${qs.toString()}`);
  lastLoadedLogs = d.logs || [];
  tb.innerHTML = lastLoadedLogs.map((l) => `
    <tr>
      <td>${esc(l.created_at)}</td>
      <td><span class="badge ${l.livello === "ERROR" ? "err" : (l.livello === "WARN" ? "warn" : "info")}">${esc(l.livello)}</span></td>
      <td>${esc(l.modulo)}</td>
      <td>${esc(l.messaggio)}</td>
    </tr>
  `).join("") || `<tr><td colspan="4" class="hint">Nessun log trovato con i filtri attuali.</td></tr>`;
}

async function copyDiagnosticsReport(btn) {
  const d = await apiJson("/api/diagnostics");
  await copyText(d.text || "", btn, "Diagnostica copiata negli appunti (zero segreti)");
}

function bindSettingsEvents(ctx) {
  // 1. Aspetto & UI
  document.getElementById("sTheme")?.addEventListener("change", (e) => applyTheme(e.target.value, true));
  document.getElementById("sFont")?.addEventListener("change", (e) => applyFontSize(e.target.value, true));
  document.getElementById("sDensity")?.addEventListener("change", (e) => applyTableDensity(e.target.value, true));

  // 2. Comportamento AI & Scansioni
  document.getElementById("btnSaveApiKey")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const res = await apiPostJson("/api/settings/api-key", { api_key: document.getElementById("sApiKey").value });
    document.getElementById("sApiKey").value = "";
    document.getElementById("sApiKeySrc").textContent = `Sorgente: ${res.source || "NONE"}`;
    toast("API Key salvata con cifratura DPAPI");
    if (ctx.refreshStatus) await ctx.refreshStatus();
  }));
  document.getElementById("btnDiscoverModels")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const d = await apiJson("/api/settings/models/discover");
    document.getElementById("sModelsOut").textContent = d.ok ? `Disponibili: ${(d.all || []).join(", ")}` : (d.error || "Errore");
  }));
  document.getElementById("btnSaveModels")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    await apiPostJson("/api/settings/models", {
      models_flash: document.getElementById("sModelsFlash").value.split(","),
      models_pro: document.getElementById("sModelsPro").value.split(","),
    });
    toast("Elenco modelli salvato");
  }));
  document.getElementById("btnSaveAiPrefs")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    await apiPostJson("/api/settings/ai-preferences", {
      ai_auto_pro_on_squaring: Boolean(document.getElementById("sAutoProSquaring")?.checked),
      discard_blank_default: Boolean(document.getElementById("sDiscardBlankDefault")?.checked),
      large_batch_max_pages: parseInt(document.getElementById("sBatchPages")?.value || "25", 10),
      large_batch_max_mb: parseFloat(document.getElementById("sBatchMb")?.value || "15"),
    });
    toast("Preferenze AI & Scansioni salvate");
    if (ctx.refreshStatus) await ctx.refreshStatus();
  }));

  // 3. Azienda & Sync 2 PC
  document.getElementById("btnGenAliases")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const d = await apiPostJson("/api/settings/company/aliases", { azienda_nome: document.getElementById("sAzNome").value });
    document.getElementById("sAzAlias").value = (d.aliases || []).join(", ");
  }));
  document.getElementById("btnSaveCompany")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    await apiPostJson("/api/settings/company", {
      azienda_nome: document.getElementById("sAzNome").value,
      azienda_piva: document.getElementById("sAzPiva").value,
      azienda_alias: document.getElementById("sAzAlias").value,
    });
    toast("Profilo azienda salvato");
  }));
  document.getElementById("btnSaveSyncFolder")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const res = await apiPostJson("/api/settings/sync-folder", { sync_folder: document.getElementById("sSyncFolder").value });
    document.getElementById("sSyncMsg").textContent = res.sync_status?.message || "Cartella Sync salvata";
    toast("Cartella Sync salvata");
    if (ctx.refreshStatus) await ctx.refreshStatus();
  }));
  document.getElementById("btnSyncExport")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const res = await apiPostJson("/api/sync/export", { include_settings: true });
    document.getElementById("sSyncMsg").textContent = res.message || "";
    toast(res.message || "Export completato");
    if (ctx.refreshStatus) await ctx.refreshStatus();
  }));
  document.getElementById("btnSyncImport")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    let res = await apiPostJson("/api/sync/import", { include_settings: true, force_on_conflict: false });
    if (!res.ok && res.conflict) {
      const ok = await showConfirm("Conflitto Sync rilevato", res.message);
      if (!ok) return;
      res = await apiPostJson("/api/sync/import", { include_settings: true, force_on_conflict: true });
    }
    document.getElementById("sSyncMsg").textContent = res.message || "";
    toast(res.message || (res.ok ? "Sync importato" : "Import bloccato"));
    if (res.ok) {
      broadcastEvent("SYNC_COMPLETED");
      if (ctx.refreshStatus) await ctx.refreshStatus();
    }
  }));
  document.getElementById("btnBackupNow")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const d = await apiPostJson("/api/backup");
    toast(`Backup creato: ${d.backup || "OK"}`);
    if (ctx.refreshStatus) await ctx.refreshStatus();
    const st = ctx.lastStatus || (await apiJson("/api/status"));
    const lbl = document.getElementById("sLastBackup");
    if (lbl) lbl.textContent = `Ultimo backup: ${st.last_backup_at || "appena creato"}`;
  }));
  document.getElementById("btnDbMaint")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    await apiPostJson("/api/db/maintenance");
    toast("Manutenzione completata");
    await loadLogsTable();
  }));
  document.getElementById("btnDbReset")?.addEventListener("click", async () => {
    const ok = await showConfirm("Reset Archivio", "Azzerare documenti, coda e log? Verrà creato prima un backup automatico.");
    if (!ok) return;
    const d = await apiPostJson("/api/db/reset", { include_rules: false, include_settings: false });
    toast(d.message || "Reset completato");
    broadcastEvent("SYNC_COMPLETED");
    if (ctx.refreshStatus) await ctx.refreshStatus();
  });

  // 4. Log & Diagnostica
  document.querySelectorAll("[data-log-lvl]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      currentLogLevel = btn.dataset.logLvl || "";
      document.querySelectorAll("[data-log-lvl]").forEach((b) => {
        b.classList.remove("primary", "err", "warn");
        const l = b.dataset.logLvl || "";
        if (l === currentLogLevel) b.classList.add(l === "ERROR" ? "err" : (l === "WARN" ? "warn" : "primary"));
      });
      await loadLogsTable();
    });
  });
  const applyLogFilters = async () => {
    currentLogModulo = document.getElementById("logFilterModulo")?.value || "";
    currentLogQuery = document.getElementById("logFilterQuery")?.value || "";
    await loadLogsTable();
  };
  document.getElementById("btnRefreshLogs")?.addEventListener("click", applyLogFilters);
  document.getElementById("logFilterModulo")?.addEventListener("keydown", (e) => { if (e.key === "Enter") applyLogFilters(); });
  document.getElementById("logFilterQuery")?.addEventListener("keydown", (e) => { if (e.key === "Enter") applyLogFilters(); });
  document.getElementById("btnCopyLogs")?.addEventListener("click", (e) => {
    const header = `=== LOG APPLICATIVI (livello=${currentLogLevel || "TUTTI"}, modulo=${currentLogModulo || "TUTTI"}, righe=${lastLoadedLogs.length}) ===`;
    const body = lastLoadedLogs.map((l) => `[${l.created_at}] [${l.livello}] [${l.modulo}] ${l.messaggio}`).join("\n");
    copyText(`${header}\n${body || "Nessun log."}`, e.currentTarget, "Log filtrati copiati negli appunti");
  });
  document.getElementById("btnCopyDiag")?.addEventListener("click", (e) => withBusy(e.currentTarget, () => copyDiagnosticsReport(e.currentTarget)));
  document.getElementById("btnCopyDiagTop")?.addEventListener("click", (e) => withBusy(e.currentTarget, () => copyDiagnosticsReport(e.currentTarget)));
  document.getElementById("btnClearLogs")?.addEventListener("click", async () => {
    await apiDelete("/api/logs");
    await loadLogsTable();
    toast("Log puliti");
  });
}
