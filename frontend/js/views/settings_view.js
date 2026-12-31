/* Vista Impostazioni: Aspetto/Font/Scorciatoie, Localizzazione, Tipi Secondari, AI, Azienda & Sync (con 🔒), Log & Diagnostica */

import { apiDelete, apiJson, apiPostJson } from "../api.js";
import {
  DATE_FORMATS,
  NUMBER_FORMATS,
  formatLocalDate,
  getDateFormat,
  getNumberFormat,
  getTextCaseMode,
  setLocalizationPrefs,
} from "../formatters.js";
import {
  DENSITY_KEY,
  FONT_FAMILY_KEY,
  FONT_KEY,
  PANEL_CONTRAST_KEY,
  SHOW_TECH_KEY,
  SIDEBAR_CLOCK_KEY,
  THEME_KEY,
  applyFontFamily,
  applyFontSize,
  applyPanelContrast,
  applyShortcutProfile,
  applyShowTechnical,
  applySidebarClockVisibility,
  applyTableDensity,
  applyTheme,
  copyText,
  esc,
  getShortcutProfile,
  showConfirm,
  toast,
  withBusy,
} from "../ui_helpers.js";
import { broadcastEvent } from "../window_sync.js";
import { mountEncryptedSyncPanel } from "./sync_encrypted_panel.js";

let currentLogLevel = "";
let currentLogModulo = "";
let currentLogQuery = "";
let lastLoadedLogs = [];
let criticalUnlocked = false;

const SECONDARY_LABELS = {
  CONTO_VISIONE: "Conto Visione",
  OFFERTA: "Offerta",
  PREVENTIVO: "Preventivo",
  LISTINO: "Listino",
  TRASFERIMENTO_INTERNO: "Trasferimento Interno",
  ALLEGATO_COLLO: "Allegato Collo / Packing List",
};

export async function renderSettingsView(root, ctx) {
  const s = ctx.lastStatus || (await apiJson("/api/status"));
  const secRes = await apiJson("/api/settings/secondary-types").catch(() => ({ policies: {} }));
  const policies = secRes.policies || {};
  const p = s.company_profile || {};
  const syncSt = s.sync_status || {};
  const curTheme = localStorage.getItem(THEME_KEY) || "dark";
  const curContrast = localStorage.getItem(PANEL_CONTRAST_KEY) || "standard";
  const curFont = localStorage.getItem(FONT_KEY) || "normal";
  const curFontFamily = localStorage.getItem(FONT_FAMILY_KEY) || s.ui_preferences?.font_family || "modern";
  const curDensity = localStorage.getItem(DENSITY_KEY) || "normal";
  const curShortcuts = getShortcutProfile();
  const showTech = localStorage.getItem(SHOW_TECH_KEY) === "1";
  const showClock = localStorage.getItem(SIDEBAR_CLOCK_KEY) !== "0";
  const curDateFmt = s.localization?.date_format || getDateFormat();
  const curNumFmt = s.localization?.number_format || getNumberFormat();
  const curTextCase = s.localization?.text_case_mode || getTextCaseMode();
  const curFatturaPreviewMode = s.fatturapa_preview?.mode || "STANDARD";
  const hasCustomXsl = Boolean(s.fatturapa_preview?.has_custom_xsl);
  const autoProChecked = s.ai_auto_pro_on_squaring ? "checked" : "";
  const discardBlankChecked = s.discard_blank_default !== false ? "checked" : "";
  const critDis = criticalUnlocked ? "" : "disabled";

  root.innerHTML = `
    <div class="page-header">
      <h1>⚙️ Impostazioni, Sync 2 PC &amp; Sistema</h1>
      <div class="inline-row">
        <button type="button" id="btnCopyDiagTop" class="sm primary">📋 Copia Diagnostica</button>
        <span class="hint tech-only">Dati locali: <code>${esc(s.data_root || "")}</code></span>
      </div>
    </div>

    <div class="panel" id="secAppearance">
      <h3 style="margin-top:0;">1. 🎨 Aspetto, Font, Scorciatoie &amp; Localizzazione</h3>
      <div class="form-grid">
        <div class="field"><label for="sTheme">Tema</label>
          <select id="sTheme" name="sTheme">
            <option value="dark" ${curTheme === "dark" ? "selected" : ""}>Scuro</option>
            <option value="light" ${curTheme === "light" ? "selected" : ""}>Chiaro</option>
            <option value="auto" ${curTheme === "auto" ? "selected" : ""}>Automatico (sistema)</option>
          </select>
        </div>
        <div class="field"><label for="sPanelContrast" title="Regola la separazione visiva tra sfondo, pannelli e bordi nel tema scuro">Contrasto pannelli (Scuro)</label>
          <select id="sPanelContrast" name="sPanelContrast">
            <option value="soft" ${curContrast === "soft" ? "selected" : ""}>Morbido</option>
            <option value="standard" ${curContrast === "standard" ? "selected" : ""}>Standard</option>
            <option value="high" ${curContrast === "high" ? "selected" : ""}>Alto contrasto</option>
          </select>
        </div>
        <div class="field"><label for="sFontFamily" title="Caratteri installati localmente, funzionano anche senza internet">Tipo di carattere</label>
          <select id="sFontFamily">
            <option value="modern" ${curFontFamily === "modern" ? "selected" : ""}>Sistema Moderno (Inter / Segoe UI)</option>
            <option value="classic" ${curFontFamily === "classic" ? "selected" : ""}>Classico Ufficio</option>
            <option value="readable" ${curFontFamily === "readable" ? "selected" : ""}>Alta Leggibilità</option>
            <option value="tech" ${curFontFamily === "tech" ? "selected" : ""}>Tecnico (monospaziato)</option>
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
            <option value="compact" ${curDensity === "compact" ? "selected" : ""}>Compatta</option>
            <option value="normal" ${curDensity === "normal" ? "selected" : ""}>Normale</option>
            <option value="comfortable" ${curDensity === "comfortable" ? "selected" : ""}>Comoda</option>
          </select>
        </div>
        <div class="field"><label for="sShortcutProfile">Profilo scorciatoie sblocco</label>
          <select id="sShortcutProfile">
            <option value="danea" ${curShortcuts === "danea" ? "selected" : ""}>Stile Danea (F2 / Shift+F11)</option>
            <option value="standard" ${curShortcuts === "standard" ? "selected" : ""}>Standard Windows/Web (F2)</option>
          </select>
        </div>
      </div>

      <div class="inline-row" style="gap:16px;margin-bottom:10px;flex-wrap:wrap;">
        <label class="inline-row" style="gap:6px;cursor:pointer;">
          <input type="checkbox" id="sShowClock" ${showClock ? "checked" : ""} />
          <span>Mostra data e ora in sidebar</span>
        </label>
        <label class="inline-row" style="gap:6px;cursor:pointer;">
          <input type="checkbox" id="sShowTech" ${showTech ? "checked" : ""} />
          <span>Mostra dettagli tecnici/diagnostici</span>
        </label>
      </div>

      <hr style="border:none;border-top:1px solid var(--border);margin:10px 0;" />
      <div class="form-grid">
        <div class="field"><label for="sLocaleDate">Formato date (visualizzazione &amp; export)</label>
          <select id="sLocaleDate">
            ${Object.entries(DATE_FORMATS).map(([k, lbl]) => `<option value="${k}" ${curDateFmt === k ? "selected" : ""}>${esc(lbl)}</option>`).join("")}
          </select>
        </div>
        <div class="field"><label for="sLocaleNum">Formato numeri</label>
          <select id="sLocaleNum">
            ${Object.entries(NUMBER_FORMATS).map(([k, lbl]) => `<option value="${k}" ${curNumFmt === k ? "selected" : ""}>${esc(lbl)}</option>`).join("")}
          </select>
        </div>
        <div class="field"><label for="sTextCase">Stile testi estratti</label>
          <select id="sTextCase">
            <option value="original" ${curTextCase === "original" ? "selected" : ""}>Mantieni struttura originale</option>
            <option value="upper" ${curTextCase === "upper" ? "selected" : ""}>TUTTO MAIUSCOLO</option>
          </select>
        </div>
        <div class="field"><label for="sFatturaPreviewMode">Modello anteprima FatturaPA (.xml/.p7m)</label>
          <select id="sFatturaPreviewMode" name="fatturapa_preview_mode">
            <option value="STANDARD" ${curFatturaPreviewMode === "STANDARD" ? "selected" : ""}>Standard Chiaro (Predefinito)</option>
            <option value="MINISTERIALE" ${curFatturaPreviewMode === "MINISTERIALE" ? "selected" : ""}>Ministeriale / AssoSoftware</option>
            <option value="XSL_CUSTOM" ${curFatturaPreviewMode === "XSL_CUSTOM" ? "selected" : ""}>XSL personalizzato</option>
          </select>
        </div>
      </div>
      <div id="customXslRow" class="inline-row ${curFatturaPreviewMode === "XSL_CUSTOM" ? "" : "hidden"}" style="gap:8px;margin-bottom:8px;flex-wrap:wrap;align-items:center;">
        <label for="sFatturaCustomXsl" class="hint">Foglio di stile .xsl:</label>
        <input id="sFatturaCustomXsl" name="fatturapa_custom_xsl" type="file" accept=".xsl,.xslt" />
        <span class="hint" id="customXslStatus">${hasCustomXsl ? "✅ XSL personalizzato salvato" : "Nessun XSL caricato (fallback Ministeriale)"}</span>
        ${hasCustomXsl ? `<button type="button" id="btnClearCustomXsl" class="sm err">Rimuovi XSL</button>` : ""}
      </div>
      <button type="button" id="btnSaveLocale" class="primary sm">💾 Salva localizzazione &amp; aspetto</button>
    </div>

    <div class="panel" id="secSecondaryTypes">
      <h3 style="margin-top:0;">2. 🗂️ Gestione Tipi Documento Secondari</h3>
      <p class="hint" style="margin-top:0;">Scegli come trattare automaticamente i documenti non fiscali principali:</p>
      <div class="table-wrap" style="max-height:none;margin-bottom:8px;">
        <table>
          <thead><tr><th>Tipo Documento</th><th>Comportamento Predefinito</th></tr></thead>
          <tbody>
            ${Object.entries(SECONDARY_LABELS).map(([code, label]) => `
              <tr>
                <td><strong>${esc(label)}</strong> <span class="hint tech-only">(${code})</span></td>
                <td style="width:260px;">
                  <select id="secType_${code}" name="secType_${code}" class="sec-type-sel" data-type-code="${code}" aria-label="${esc(label)}">
                    <option value="DA_REVISIONARE" ${(policies[code] || "ARCHIVIA") === "DA_REVISIONARE" ? "selected" : ""}>⛔ Da revisionare</option>
                    <option value="ARCHIVIA" ${(policies[code] || "ARCHIVIA") === "ARCHIVIA" ? "selected" : ""}>📁 Archivia (senza allarme)</option>
                    <option value="SCARTA" ${(policies[code] || "ARCHIVIA") === "SCARTA" ? "selected" : ""}>🗑️ Scarta automaticamente</option>
                  </select>
                </td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
      <button type="button" id="btnSaveSecondaryTypes" class="primary sm">💾 Salva regole tipi secondari</button>
    </div>

    <div class="panel" id="secAiBehavior">
      <h3 style="margin-top:0;">3. 🤖 Comportamento AI &amp; Scansioni</h3>
      <div class="alert-note" style="margin-bottom:10px;border-left:4px solid var(--primary);background:rgba(37,99,235,0.08);color:var(--text);">
        <span>🔒</span>
        <span>
          <strong>Privacy Google Gemini (Pay-As-You-Go):</strong> usa una chiave a consumo (non il piano gratuito). La chiave viene cifrata localmente con Windows DPAPI e <strong>mai</strong> esportata nella cartella Sync.
        </span>
      </div>
      <form id="apiKeyForm" class="inline-row" style="margin-bottom:10px;" autocomplete="off">
        <input id="sApiKeyUser" name="username" type="text" autocomplete="username" value="gemini-api-key" hidden />
        <input id="sApiKey" name="gemini_api_key" type="password" autocomplete="new-password" placeholder="Inserisci nuova API Key Gemini (cifrata Windows DPAPI)" />
        <button type="submit" id="btnSaveApiKey" class="primary sm">Salva API Key</button>
        <span id="sApiKeySrc" class="badge info">Sorgente: ${esc(s.api_key_source || "NONE")}</span>
      </form>
      <div class="form-grid tech-only">
        <div class="field"><label for="sModelsFlash">Modelli Flash (priorità)</label><input id="sModelsFlash" value="${esc((s.models_flash || []).join(", "))}" /></div>
        <div class="field"><label for="sModelsPro">Modelli PRO (rielaborazione)</label><input id="sModelsPro" value="${esc((s.models_pro || []).join(", "))}" /></div>
      </div>
      <div class="inline-row tech-only" style="margin-bottom:10px;">
        <button type="button" id="btnDiscoverModels" class="sm">🔍 Rileva modelli da Google</button>
        <button type="button" id="btnSaveModels" class="sm">Salva modelli</button>
        <span id="sModelsOut" class="hint"></span>
      </div>
      <div style="display:flex;flex-direction:column;gap:7px;margin-bottom:10px;">
        <label class="inline-row" style="gap:7px;cursor:pointer;">
          <input type="checkbox" id="sAutoProSquaring" ${autoProChecked} />
          <span><strong>Passa automaticamente a Gemini PRO in caso di SQUADRATURA</strong></span>
        </label>
        <label class="inline-row" style="gap:7px;cursor:pointer;">
          <input type="checkbox" id="sDiscardBlankDefault" ${discardBlankChecked} />
          <span><strong>Scarta automaticamente i fogli bianchi (retro vuoto)</strong> durante il precontrollo</span>
        </label>
      </div>
      <div class="form-grid">
        <div class="field"><label for="sBatchPages">Soglia blocco grande (pagine)</label><input id="sBatchPages" type="number" min="5" value="${esc(s.large_batch_max_pages ?? 25)}" /></div>
        <div class="field"><label for="sBatchMb">Soglia blocco grande (MB)</label><input id="sBatchMb" type="number" min="2" step="0.5" value="${esc(s.large_batch_max_mb ?? 15)}" /></div>
      </div>
      <button type="button" id="btnSaveAiPrefs" class="primary sm">💾 Salva preferenze AI &amp; Scansioni</button>
    </div>

    <div class="panel" id="secCompanySync">
      <div class="page-header" style="margin-bottom:8px;">
        <div class="inline-row" style="gap:8px;flex-wrap:wrap;">
          <h3 style="margin:0;">4. Profilo Azienda, Sync 2 PC &amp; Backup</h3>
          <span class="badge ${criticalUnlocked ? "warn" : "ok"}">${criticalUnlocked ? "🔓 Modifiche attive" : "🔒 Protetto"}</span>
        </div>
        <button type="button" id="btnToggleCriticalLock" class="sm ${criticalUnlocked ? "ok" : ""}">
          ${criticalUnlocked ? "Blocca e proteggi" : "Sblocca modifiche"}
        </button>
      </div>
      <div class="hint" style="margin-bottom:8px;">
        ${criticalUnlocked ? "Configurazione e azioni sensibili sbloccate (valgono anche per la sezione 4b). Al termine premi Blocca e proteggi." : "Configurazione e azioni sensibili protette (valgono anche per la sezione 4b). I comandi quotidiani (Invia/Ricevi/Backup) restano sempre attivi."}
      </div>
      <div class="form-grid">
        <div class="field"><label for="sAzNome">Ragione Sociale</label><input id="sAzNome" ${critDis} value="${esc(p.nome || "")}" /></div>
        <div class="field"><label for="sAzPiva">Partita IVA</label><input id="sAzPiva" ${critDis} value="${esc(p.piva || "")}" /></div>
      </div>
      <div class="field" style="margin-bottom:10px;">
        <label for="sAzAlias">Alias riconosciuti (separati da virgola)</label>
        <div class="inline-row">
          <input id="sAzAlias" ${critDis} value="${esc(p.alias || "")}" />
          <button type="button" id="btnGenAliases" class="sm" ${critDis}>✨ Genera alias</button>
          <button type="button" id="btnSaveCompany" class="primary sm" ${critDis}>Salva azienda</button>
        </div>
      </div>
      <hr style="border:none;border-top:1px solid var(--border);margin:10px 0;" />
      <div class="inline-row" style="margin-bottom:8px;">
        <input id="sSyncFolder" ${critDis} value="${esc(s.sync_folder || "")}" placeholder="Es. C:\\Users\\...\\Dropbox\\ArchivioDocumenti_Sync" />
        <button type="button" id="btnSaveSyncFolder" class="sm" ${critDis}>Salva percorso</button>
      </div>
      <div class="inline-row" style="margin-bottom:8px;flex-wrap:wrap;">
        <button type="button" id="btnSyncExport" class="ok sm">⬆️ Esporta verso Sync</button>
        <button type="button" id="btnSyncImport" class="warn sm">⬇️ Importa da Sync</button>
        <button type="button" id="btnBackupNow" class="sm">💾 Crea Backup ora</button>
        <button type="button" id="btnDbMaint" class="sm" ${critDis}>🧹 Manutenzione</button>
        <button type="button" id="btnDbReset" class="err sm" ${critDis}>💥 Reset Archivio</button>
        <span id="sLastBackup" class="hint">Ultimo backup: ${esc(s.last_backup_at ? formatLocalDate(s.last_backup_at) : "N/D")}</span>
      </div>
      <div class="hint" style="margin-bottom:6px;">
        ℹ️ <strong>Reset Archivio:</strong> crea sempre prima un backup automatico; i file PDF archiviati su disco e la cartella Sync condivisa restano intatti.
      </div>
      <div id="sSyncMsg" class="hint">${esc(syncSt.message || "")}</div>
    </div>

    <div id="syncEncryptedHost"></div>

    <div class="panel" id="secLogsDiag">
      <div class="page-header" style="margin-bottom:8px;">
        <h3 style="margin:0;">5. 📜 Log Applicativi &amp; Diagnostica</h3>
        <div class="inline-row" style="flex-wrap:wrap;">
          <button type="button" id="btnCopyLogs" class="sm">📋 Copia log filtrati</button>
          <button type="button" id="btnCopyDiag" class="sm primary">📋 Copia Diagnostica</button>
          <button type="button" id="btnClearLogs" class="sm" ${critDis}>🗑️ Pulisci log</button>
        </div>
      </div>
      <div class="filters-row" style="margin-bottom:8px;">
        <div class="inline-row" id="logLevelGroup">
          <button type="button" class="sm ${currentLogLevel === "" ? "primary" : ""}" data-log-lvl="">Tutti</button>
          <button type="button" class="sm ${currentLogLevel === "ERROR" ? "err" : ""}" data-log-lvl="ERROR">ERROR</button>
          <button type="button" class="sm ${currentLogLevel === "WARN" ? "warn" : ""}" data-log-lvl="WARN">WARN</button>
          <button type="button" class="sm ${currentLogLevel === "INFO" ? "primary" : ""}" data-log-lvl="INFO">INFO</button>
        </div>
        <input id="logFilterModulo" name="logFilterModulo" placeholder="Modulo" value="${esc(currentLogModulo)}" style="width:180px;" />
        <input id="logFilterQuery" name="logFilterQuery" class="grow" placeholder="Cerca nei messaggi..." value="${esc(currentLogQuery)}" />
        <button type="button" id="btnRefreshLogs" class="sm">🔄 Filtra</button>
      </div>
      <div class="table-wrap" style="max-height:280px;">
        <table>
          <thead><tr><th>Data</th><th>Liv.</th><th>Modulo</th><th>Messaggio</th></tr></thead>
          <tbody id="logsTbody"></tbody>
        </table>
      </div>
    </div>
  `;

  bindSettingsEvents(ctx, root);
  await mountEncryptedSyncPanel(document.getElementById("syncEncryptedHost"), ctx, {
    initialStatus: s.sync_enc_status || null,
    configUnlocked: criticalUnlocked,
  });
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
      <td>${esc(formatLocalDate(l.created_at))}</td>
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

function bindSettingsEvents(ctx, root) {
  const persistUiPrefsNow = async () => {
    try {
      await apiPostJson("/api/settings/ui-preferences", {
        font_family: document.getElementById("sFontFamily")?.value || "modern",
        shortcut_profile: document.getElementById("sShortcutProfile")?.value || "danea",
        show_technical: Boolean(document.getElementById("sShowTech")?.checked),
        show_sidebar_clock: Boolean(document.getElementById("sShowClock")?.checked),
        text_case_mode: document.getElementById("sTextCase")?.value || "original",
      });
    } catch (err) {
      toast(`Errore salvataggio preferenza: ${err.message}`);
    }
  };

  let otherSettingsDirty = false;
  root.querySelectorAll("#secAiBehavior input, #secCompanySync input, #secSecondaryTypes select").forEach((el) => {
    if (el.id === "sApiKey") return;
    el.addEventListener("input", () => { otherSettingsDirty = true; });
    el.addEventListener("change", () => { otherSettingsDirty = true; });
  });

  document.getElementById("sTheme")?.addEventListener("change", (e) => applyTheme(e.target.value, true));
  document.getElementById("sPanelContrast")?.addEventListener("change", (e) => applyPanelContrast(e.target.value, true));
  document.getElementById("sFont")?.addEventListener("change", (e) => applyFontSize(e.target.value, true));
  document.getElementById("sFontFamily")?.addEventListener("change", (e) => {
    applyFontFamily(e.target.value, true);
    persistUiPrefsNow();
  });
  document.getElementById("sDensity")?.addEventListener("change", (e) => applyTableDensity(e.target.value, true));
  document.getElementById("sShortcutProfile")?.addEventListener("change", (e) => {
    applyShortcutProfile(e.target.value, true);
    persistUiPrefsNow();
  });
  document.getElementById("sShowClock")?.addEventListener("change", (e) => {
    applySidebarClockVisibility(e.target.checked, true);
    persistUiPrefsNow();
  });
  document.getElementById("sShowTech")?.addEventListener("change", (e) => {
    applyShowTechnical(e.target.checked, true);
    persistUiPrefsNow();
  });

  document.getElementById("btnSaveLocale")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const dateFormat = document.getElementById("sLocaleDate")?.value || "DD/MM/YYYY";
    const numberFormat = document.getElementById("sLocaleNum")?.value || "IT";
    const textCaseMode = document.getElementById("sTextCase")?.value || "original";
    const fontFamily = document.getElementById("sFontFamily")?.value || "modern";
    const shortcutProfile = document.getElementById("sShortcutProfile")?.value || "danea";
    const showTechnical = Boolean(document.getElementById("sShowTech")?.checked);
    const showClock = Boolean(document.getElementById("sShowClock")?.checked);
    const fatturaPreviewMode = document.getElementById("sFatturaPreviewMode")?.value || "STANDARD";
    const xslFile = document.getElementById("sFatturaCustomXsl")?.files?.[0] || null;
    const xslPayload = { mode: fatturaPreviewMode };
    if (xslFile) {
      xslPayload.custom_xsl = await xslFile.text();
    }

    await Promise.all([
      apiPostJson("/api/settings/localization", {
        date_format: dateFormat,
        number_format: numberFormat,
        text_case_mode: textCaseMode,
      }),
      apiPostJson("/api/settings/ui-preferences", {
        font_family: fontFamily,
        shortcut_profile: shortcutProfile,
        show_technical: showTechnical,
        show_sidebar_clock: showClock,
        text_case_mode: textCaseMode,
      }),
      apiPostJson("/api/settings/fatturapa-preview", xslPayload),
    ]);
    setLocalizationPrefs({ dateFormat, numberFormat, textCaseMode });
    broadcastEvent("LOCALIZATION_CHANGED", { dateFormat, numberFormat, textCaseMode });
    if (ctx.refreshStatus) await ctx.refreshStatus();
    toast("Preferenze di aspetto e localizzazione salvate");
  }));

  document.getElementById("sFatturaPreviewMode")?.addEventListener("change", async (e) => {
    const mode = e.target.value || "STANDARD";
    document.getElementById("customXslRow")?.classList.toggle("hidden", mode !== "XSL_CUSTOM");
    if (mode !== "XSL_CUSTOM" || hasCustomXsl) {
      await apiPostJson("/api/settings/fatturapa-preview", { mode });
      if (ctx.refreshStatus) await ctx.refreshStatus();
      toast("Modello anteprima FatturaPA salvato");
    }
  });
  document.getElementById("sFatturaCustomXsl")?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const custom_xsl = await file.text();
    await apiPostJson("/api/settings/fatturapa-preview", { mode: "XSL_CUSTOM", custom_xsl });
    if (ctx.refreshStatus) await ctx.refreshStatus();
    toast("Foglio XSL personalizzato salvato");
    await renderSettingsView(root, ctx);
  });
  document.getElementById("btnClearCustomXsl")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    await apiPostJson("/api/settings/fatturapa-preview", { clear_custom_xsl: true });
    if (ctx.refreshStatus) await ctx.refreshStatus();
    toast("XSL personalizzato rimosso");
    await renderSettingsView(root, ctx);
  }));

  document.getElementById("btnSaveSecondaryTypes")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const policies = {};
    document.querySelectorAll(".sec-type-sel").forEach((sel) => {
      policies[sel.dataset.typeCode] = sel.value;
    });
    await apiPostJson("/api/settings/secondary-types", { policies });
    toast("Regole per i tipi documento secondari salvate");
  }));

  document.getElementById("btnToggleCriticalLock")?.addEventListener("click", async () => {
    criticalUnlocked = !criticalUnlocked;
    await renderSettingsView(root, ctx);
  });

  document.getElementById("apiKeyForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("btnSaveApiKey");
    await withBusy(btn, async () => {
      const val = document.getElementById("sApiKey").value.trim();
      if (!val) {
        const ok = await showConfirm("Rimozione chiave AI", "Il campo è vuoto: vuoi davvero rimuovere la chiave API Gemini salvata su questo PC?");
        if (!ok) return;
      }
      const res = await apiPostJson("/api/settings/api-key", { api_key: val });
      document.getElementById("sApiKey").value = "";
      document.getElementById("sApiKeySrc").textContent = `Sorgente: ${res.source || "NONE"}`;
      toast(val ? "API Key salvata con protezione locale" : "API Key rimossa dall'archivio locale");
      if (ctx.refreshStatus) await ctx.refreshStatus();
      if (val) {
        try {
          const q = await apiJson("/api/queue?limit=200");
          const pendingCnt = Number(q.counts?.in_coda || 0);
          const missingKeyCnt = (q.jobs || []).filter((j) => j.is_missing_key_error).length;
          const totalReady = pendingCnt + missingKeyCnt;
          if (totalReady > 0) {
            const detailParts = [];
            if (pendingCnt > 0) detailParts.push(`${pendingCnt} in coda`);
            if (missingKeyCnt > 0) detailParts.push(`${missingKeyCnt} fermati per chiave mancante`);
            const detailSuffix = detailParts.length ? ` (${detailParts.join(", ")})` : "";
            const go = await showConfirm(
              "Chiave AI salvata",
              `Ci sono ${totalReady} file pronti da elaborare${detailSuffix}.\nVuoi avviare ora la lettura e aprire la coda Ingresso?`
            );
            if (go) {
              const startRes = await apiPostJson("/api/queue/start-ready");
              toast(startRes.message || "Elaborazione avviata");
              broadcastEvent("QUEUE_UPDATED");
              if (ctx.refreshStatus) await ctx.refreshStatus();
              if (ctx.navigate) {
                if (otherSettingsDirty) {
                  const leave = await showConfirm(
                    "Modifiche non salvate",
                    "Hai altre modifiche non salvate nelle Impostazioni. Vuoi comunque aprire subito la pagina Ingresso?"
                  );
                  if (leave) await ctx.navigate("/ingresso", { force: true });
                } else {
                  await ctx.navigate("/ingresso");
                }
              }
            }
          }
        } catch {
          /* non bloccare il salvataggio chiave se la lettura coda fallisce */
        }
      }
    });
  });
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
  }));
  document.getElementById("btnDbMaint")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    await apiPostJson("/api/db/maintenance");
    toast("Manutenzione completata");
    await loadLogsTable();
  }));
  document.getElementById("btnDbReset")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const ok = await showConfirm(
      "Reset Archivio",
      "Azzerare documenti, cronologia versioni, coda e log? Verrà creato prima un backup automatico.\n\nAttenzione: i file PDF già archiviati su disco e la cartella Sync condivisa NON vengono cancellati."
    );
    if (!ok) return;
    try {
      const d = await apiPostJson("/api/db/reset", { include_rules: false, include_settings: false, confirm: true });
      toast(d.message || "Reset completato");
      broadcastEvent("SYNC_COMPLETED");
      await loadLogsTable();
      if (ctx.refreshStatus) await ctx.refreshStatus();
    } catch (err) {
      toast(`Errore reset archivio: ${err.message || err}`);
    }
  }));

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
  document.getElementById("btnCopyLogs")?.addEventListener("click", (e) => {
    const body = lastLoadedLogs.map((l) => `[${l.created_at}] [${l.livello}] [${l.modulo}] ${l.messaggio}`).join("\n");
    copyText(body || "Nessun log.", e.currentTarget, "Log filtrati copiati");
  });
  document.getElementById("btnCopyDiag")?.addEventListener("click", (e) => withBusy(e.currentTarget, () => copyDiagnosticsReport(e.currentTarget)));
  document.getElementById("btnCopyDiagTop")?.addEventListener("click", (e) => withBusy(e.currentTarget, () => copyDiagnosticsReport(e.currentTarget)));
  document.getElementById("btnClearLogs")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const ok = await showConfirm("Pulisci log", "Eliminare definitivamente tutti i log applicativi registrati su questo PC?");
    if (!ok) return;
    await apiDelete("/api/logs");
    await loadLogsTable();
    toast("Log puliti");
  }));
}
