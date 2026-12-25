/* Vista Impostazioni, Sync 2 PC su reti diverse, API/Modelli, Azienda, Backup e Log */

import { apiDelete, apiJson, apiPostJson } from "../api.js";
import {
  FONT_KEY,
  THEME_KEY,
  applyFontSize,
  applyTheme,
  esc,
  showConfirm,
  toast,
  withBusy,
} from "../ui_helpers.js";
import { broadcastEvent } from "../window_sync.js";

export async function renderSettingsView(root, ctx) {
  const s = ctx.lastStatus || (await apiJson("/api/status"));
  const p = s.company_profile || {};
  const syncSt = s.sync_status || {};
  const curTheme = localStorage.getItem(THEME_KEY) || "dark";
  const curFont = localStorage.getItem(FONT_KEY) || "normal";

  root.innerHTML = `
    <div class="page-header">
      <h1>⚙️ Impostazioni, Sync 2 PC &amp; Sistema</h1>
      <span class="hint">Cartella dati locale: <code>${esc(s.data_root || "")}</code></span>
    </div>

    <div class="panel">
      <h3 style="margin-top:0;">🔄 Sincronizzazione tra 2 PC su reti diverse (Cartella Cloud condivisa)</h3>
      <div class="hint" style="margin-bottom:8px;">
        Ogni PC lavora sempre sul proprio database locale veloce; la cartella Sync (Dropbox / OneDrive / Google Drive) scambia snapshot verificati SHA-256 escludendo sempre chiavi API e password cifrate DPAPI.
      </div>
      <div class="inline-row" style="margin-bottom:8px;">
        <input id="sSyncFolder" value="${esc(s.sync_folder || "")}" placeholder="Es. C:\\Users\\...\\Dropbox\\ArchivioDocumenti_Sync" />
        <button type="button" id="btnSaveSyncFolder" class="sm">Salva percorso</button>
      </div>
      <div class="inline-row" style="margin-bottom:8px;">
        <button type="button" id="btnSyncExport" class="ok sm">⬆️ Esporta verso Sync</button>
        <button type="button" id="btnSyncImport" class="warn sm">⬇️ Importa da Sync</button>
      </div>
      <div id="sSyncMsg" class="hint">${esc(syncSt.message || "")}</div>
    </div>

    <div class="panel">
      <h3 style="margin-top:0;">🔑 API Key Gemini (Cifrata Windows DPAPI) &amp; Modelli</h3>
      <div class="inline-row" style="margin-bottom:10px;">
        <input id="sApiKey" type="password" placeholder="Inserisci nuova API Key Gemini (mai esportata su Sync)" />
        <button type="button" id="btnSaveApiKey" class="primary sm">Salva API Key</button>
        <span id="sApiKeySrc" class="badge info">Sorgente: ${esc(s.api_key_source || "NONE")}</span>
      </div>
      <div class="form-grid">
        <div class="field"><label for="sModelsFlash">Modelli Flash (ordine di priorità)</label><input id="sModelsFlash" value="${esc((s.models_flash || []).join(", "))}" /></div>
        <div class="field"><label for="sModelsPro">Modelli PRO (rielaborazione / analisi)</label><input id="sModelsPro" value="${esc((s.models_pro || []).join(", "))}" /></div>
      </div>
      <div class="inline-row">
        <button type="button" id="btnDiscoverModels" class="sm">🔍 Rileva modelli da Google</button>
        <button type="button" id="btnSaveModels" class="primary sm">Salva modelli</button>
      </div>
      <div id="sModelsOut" class="hint" style="margin-top:6px;"></div>
    </div>

    <div class="panel">
      <h3 style="margin-top:0;">🏢 Profilo Azienda Intestataria</h3>
      <div class="form-grid">
        <div class="field"><label for="sAzNome">Ragione Sociale</label><input id="sAzNome" value="${esc(p.nome || "")}" /></div>
        <div class="field"><label for="sAzPiva">Partita IVA</label><input id="sAzPiva" value="${esc(p.piva || "")}" /></div>
      </div>
      <div class="field" style="margin-bottom:8px;">
        <label for="sAzAlias">Alias riconosciuti (separati da virgola)</label>
        <div class="inline-row">
          <input id="sAzAlias" value="${esc(p.alias || "")}" />
          <button type="button" id="btnGenAliases" class="sm">✨ Genera alias</button>
        </div>
      </div>
      <button type="button" id="btnSaveCompany" class="primary sm">Salva profilo azienda</button>
    </div>

    <div class="panel">
      <h3 style="margin-top:0;">🎨 Aspetto (sincronizzato tra tutte le finestre aperte)</h3>
      <div class="form-grid">
        <div class="field"><label for="sTheme">Tema</label>
          <select id="sTheme">
            <option value="dark" ${curTheme === "dark" ? "selected" : ""}>Scuro</option>
            <option value="light" ${curTheme === "light" ? "selected" : ""}>Chiaro</option>
            <option value="auto" ${curTheme === "auto" ? "selected" : ""}>Automatico (sistema)</option>
          </select>
        </div>
        <div class="field"><label for="sFont">Dimensione testo</label>
          <select id="sFont">
            <option value="compact" ${curFont === "compact" ? "selected" : ""}>Compatto (12px)</option>
            <option value="normal" ${curFont === "normal" ? "selected" : ""}>Normale (13px)</option>
            <option value="large" ${curFont === "large" ? "selected" : ""}>Grande (14.5px)</option>
            <option value="xlarge" ${curFont === "xlarge" ? "selected" : ""}>Molto grande (16px)</option>
          </select>
        </div>
      </div>
    </div>

    <div class="panel">
      <h3 style="margin-top:0;">🗄️ Database, Backup &amp; Log Applicativi</h3>
      <div class="inline-row" style="margin-bottom:10px;">
        <button type="button" id="btnBackupNow" class="sm">💾 Crea Backup ora</button>
        <button type="button" id="btnDbMaint" class="sm">🧹 Manutenzione VACUUM</button>
        <button type="button" id="btnDbReset" class="err sm">💥 Reset Archivio</button>
        <button type="button" id="btnClearLogs" class="sm">🗑️ Pulisci log</button>
        <span class="hint">Ultimo backup: ${esc(s.last_backup_at || "N/D")}</span>
      </div>
      <div class="table-wrap" style="max-height:280px;">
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
  const d = await apiJson("/api/logs?limit=120");
  tb.innerHTML = (d.logs || []).map((l) => `
    <tr>
      <td>${esc(l.created_at)}</td>
      <td><span class="badge ${l.livello === "ERROR" ? "err" : (l.livello === "WARN" ? "warn" : "info")}">${esc(l.livello)}</span></td>
      <td>${esc(l.modulo)}</td>
      <td>${esc(l.messaggio)}</td>
    </tr>
  `).join("") || `<tr><td colspan="4" class="hint">Nessun log registrato.</td></tr>`;
}

function bindSettingsEvents(ctx) {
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
  document.getElementById("sTheme")?.addEventListener("change", (e) => applyTheme(e.target.value, true));
  document.getElementById("sFont")?.addEventListener("change", (e) => applyFontSize(e.target.value, true));
  document.getElementById("btnBackupNow")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const d = await apiPostJson("/api/backup");
    toast(`Backup creato: ${d.backup || "OK"}`);
    if (ctx.refreshStatus) await ctx.refreshStatus();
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
  document.getElementById("btnClearLogs")?.addEventListener("click", async () => {
    await apiDelete("/api/logs");
    await loadLogsTable();
    toast("Log puliti");
  });
}
