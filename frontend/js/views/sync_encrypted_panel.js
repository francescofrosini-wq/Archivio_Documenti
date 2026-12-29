/* Pannello UI autonomo per Sync 2 PC Cifrato (Zero-Knowledge) — coesiste con il Sync legacy */

import { apiJson, apiPostJson } from "../api.js";
import { formatLocalDate } from "../formatters.js";
import { copyText, esc, showConfirm, toast, withBusy } from "../ui_helpers.js";
import { broadcastEvent } from "../window_sync.js";

let wizardMode = "init"; // "init" | "link"
let showRotateBox = false;
let showMaintenanceBox = false;
let pendingRecoveryKeyInfo = null; // { key, env, vaultId, source, verified }
let lastGcPreview = null;
let lastGcSummary = "";
let loadedHistoryItems = [];
let lastPersistentWarning = "";
let lastConfigUnlocked = true;
let pendingFolderDraft = null;

export function hasPendingRecoveryKey() {
  return Boolean(pendingRecoveryKeyInfo?.key);
}

function resetPanelTransientState({ clearRecovery = false, clearWarning = false } = {}) {
  showRotateBox = false;
  showMaintenanceBox = false;
  lastGcPreview = null;
  lastGcSummary = "";
  loadedHistoryItems = [];
  if (clearRecovery) pendingRecoveryKeyInfo = null;
  if (clearWarning) lastPersistentWarning = "";
}

function normalizeRecoveryForCompare(raw) {
  return String(raw || "").trim().replace(/\s+/g, "").toUpperCase();
}

export function describeEncryptedSyncState(st = {}) {
  const s = String(st?.state || "NON_CONFIGURATO").toUpperCase();
  if (s === "ALLINEATO") return { label: "🟢 ALLINEATO", short: "Sync: OK", badge: "ok", dot: "ok" };
  if (s === "DA_INVIARE") return { label: "🔵 DA INVIARE", short: "Sync: Invia", badge: "info", dot: "info" };
  if (s === "AGGIORNAMENTO_DISPONIBILE") return { label: "🟡 AGGIORNAMENTO DISPONIBILE", short: "Sync: Nuovo", badge: "warn", dot: "warn" };
  if (s === "CONFLITTO_REALE") return { label: "🔴 CONFLITTO REALE", short: "Sync: Conflitto", badge: "err", dot: "err" };
  if (s === "INCOMPATIBILE") return { label: "⛔ INCOMPATIBILE / NON VALIDO", short: "Sync: ⚠️", badge: "err", dot: "err" };
  if (s === "BLOCCATO") return { label: "🔒 BLOCCATO", short: "Sync: 🔒", badge: "warn", dot: "warn" };
  if (s === "DA_INIZIALIZZARE") return { label: "🆕 DA INIZIALIZZARE", short: "Sync: Setup", badge: "info", dot: "info" };
  return { label: "⚪ NON CONFIGURATO", short: "Sync: OFF", badge: "info", dot: "" };
}

function downloadLocalRecoverySheet({ key, env, vaultId }) {
  const nowStr = new Date().toISOString();
  const safeKey = esc(key);
  const safeEnv = esc(env || "N/D");
  const safeVault = esc(vaultId || "N/D");
  const html = `<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="UTF-8" />
<title>Scheda Recovery Key — Archivio Documenti Pro (${safeEnv})</title>
<style>
  body { font-family: "Segoe UI", Arial, sans-serif; max-width: 680px; margin: 32px auto; padding: 24px; color: #111827; border: 2px solid #1f2937; border-radius: 10px; }
  h1 { margin-top: 0; font-size: 20px; }
  .warn { background: #fef3c7; border-left: 5px solid #d97706; padding: 12px 14px; margin: 16px 0; font-size: 14px; }
  .key-box { font-family: Consolas, monospace; font-size: 20px; font-weight: 700; letter-spacing: 1px; background: #f3f4f6; padding: 16px; border: 1px dashed #374151; border-radius: 8px; word-break: break-all; text-align: center; }
  .meta { font-size: 13px; color: #4b5563; margin-top: 16px; }
  @media print { body { border: none; margin: 0; } }
</style>
</head>
<body>
  <h1>Archivio Documenti Pro — Scheda Recovery Key (${safeEnv})</h1>
  <div class="warn"><strong>ATTENZIONE (Zero-Knowledge):</strong> conserva questa scheda in un luogo sicuro fuori dal computer e <strong>MAI</strong> dentro la cartella cloud Sync. Il produttore non conserva copie e non può recuperare o aprire i dati cifrati se perdi questa chiave.</div>
  <div class="key-box">${safeKey}</div>
  <div class="meta">
    <p><strong>Ambiente:</strong> ${safeEnv}<br /><strong>Vault ID:</strong> ${safeVault}<br /><strong>Generata (UTC):</strong> ${esc(nowStr)}</p>
  </div>
</body>
</html>`;
  const blob = new Blob([html], { type: "text/html;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `recovery_key_archivio_${String(env || "vault").toLowerCase().replace(/[^a-z0-9_-]/g, "")}.html`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast("Scheda locale scaricata (conservala fuori dalla cartella Sync)");
}

function renderRecoveryRevealCard() {
  if (!pendingRecoveryKeyInfo) return "";
  const { key, env, vaultId, source, verified } = pendingRecoveryKeyInfo;
  return `
    <div id="encRecoveryBox" class="panel" style="border:2px solid var(--warn);background:rgba(245,158,11,0.12);margin:10px 0;">
      <div class="page-header" style="margin-bottom:6px;">
        <strong>🔑 Salva subito questa Recovery Key (${esc(source === "rotate" ? "dopo rotazione" : "nuovo vault")})</strong>
        <button type="button" id="btnEncDismissRecovery" class="sm ${verified ? "ok" : ""}" ${verified ? "" : "disabled"}>Ho salvato la chiave (chiudi)</button>
      </div>
      <div class="hint" style="margin-bottom:8px;">
        Questa chiave viene mostrata una sola volta. Copiala o scarica la scheda locale e poi <strong>reinseriscila qui sotto per verificare</strong> di averla trascritta correttamente.
      </div>
      <div style="font-family:Consolas,monospace;font-size:15px;font-weight:700;padding:10px;border:1px dashed var(--warn);border-radius:8px;background:var(--input-bg);word-break:break-all;margin-bottom:8px;">
        ${esc(key)}
      </div>
      <div class="inline-row" style="flex-wrap:wrap;margin-bottom:8px;">
        <button type="button" id="btnEncCopyRecovery" class="sm primary">📋 Copia Recovery Key</button>
        <button type="button" id="btnEncDownloadRecovery" class="sm ok">🖨️ Scarica scheda stampabile (.html locale)</button>
        <span class="hint">Ambiente: <strong>${esc(env || "N/D")}</strong> · Vault: <code>${esc(String(vaultId || "").slice(0, 8))}</code></span>
      </div>
      <div class="inline-row" style="flex-wrap:wrap;gap:6px;">
        <label for="encVerifyRecoveryInput" class="hint">Verifica trascrizione:</label>
        <input id="encVerifyRecoveryInput" name="encVerifyRecoveryInput" type="text" autocomplete="off" spellcheck="false" placeholder="Incolla o ridigita la Recovery Key per sbloccare la chiusura" style="min-width:260px;" ${verified ? "disabled" : ""} />
        <button type="button" id="btnEncVerifyRecovery" class="sm" ${verified ? "disabled" : ""}>${verified ? "✅ Verificata" : "Verifica chiave"}</button>
      </div>
      <div id="encVerifyRecoveryMsg" class="hint" style="margin-top:4px;">${verified ? "✅ Chiave verificata: ora puoi chiudere questo riquadro in sicurezza." : ""}</div>
    </div>
  `;
}

function renderPersistentWarning() {
  if (!lastPersistentWarning) return "";
  return `
    <div id="encPersistWarnBox" class="sync-alert" style="margin:8px 0;">
      <span>⚠️ ${esc(lastPersistentWarning)}</span>
      <button type="button" id="btnEncDismissWarn" class="sm">Chiudi avviso</button>
    </div>
  `;
}

function renderWizardSection(st, cfgDis = "") {
  const isInit = wizardMode === "init";
  const env = st.env || "N/D";
  return `
    <div style="border:1px solid var(--border);border-radius:10px;padding:10px;margin-top:10px;background:var(--input-bg);">
      <div class="inline-row" style="justify-content:space-between;margin-bottom:8px;flex-wrap:wrap;">
        <strong>Passo 2 → 3: ${isInit ? "Crea nuovo vault cifrato" : "Collega questo PC a un vault esistente"}</strong>
        <div class="inline-row" style="gap:4px;">
          <button type="button" id="btnEncModeInit" class="sm ${isInit ? "primary" : ""}" ${cfgDis}>🆕 Crea nuovo vault</button>
          <button type="button" id="btnEncModeLink" class="sm ${!isInit ? "primary" : ""}" ${cfgDis}>🔗 Collega PC esistente</button>
        </div>
      </div>

      ${cfgDis ? `<div class="hint" style="margin-bottom:8px;">🔒 Configurazione protetta: premi <strong>Sblocca modifiche</strong> nella sezione 4 per creare o collegare un vault.</div>` : ""}

      ${isInit ? `
        <form id="encInitForm" autocomplete="off">
          <input id="encInitUser" name="username" type="text" autocomplete="username" value="archivio-sync-vault-${esc(env)}" hidden />
          <div class="form-grid" style="margin-bottom:8px;">
            <div class="field">
              <label for="encInitKdfMode">Metodo di protezione</label>
              <select id="encInitKdfMode" name="encInitKdfMode" ${cfgDis}>
                <option value="RECOVERY_KEY_256">Recovery Key 256-bit (consigliata, generata offline)</option>
                <option value="ARGON2ID_V1">Passphrase lunga (min. 20 caratteri, Argon2id)</option>
              </select>
            </div>
            <div class="field">
              <label for="encInitSecret" id="lblEncInitSecret">Recovery Key manuale (opzionale: lascia vuoto per generarla)</label>
              <input id="encInitSecret" name="encInitSecret" type="password" autocomplete="new-password" placeholder="Vuoto = genera automaticamente" ${cfgDis} />
            </div>
            <div class="field">
              <label for="encInitConfirm" id="lblEncInitConfirm">Conferma chiave / passphrase</label>
              <input id="encInitConfirm" name="encInitConfirm" type="password" autocomplete="new-password" placeholder="Ripeti solo se inserita manualmente" ${cfgDis} />
            </div>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px;">
            <label class="inline-row" style="gap:6px;cursor:pointer;">
              <input type="checkbox" id="encInitRemember" name="encInitRemember" checked ${cfgDis} />
              <span>Ricorda su questo PC con protezione <strong>Windows DPAPI</strong> (mai esportata nel cloud)</span>
            </label>
            <label class="inline-row" style="gap:6px;cursor:pointer;">
              <input type="checkbox" id="encInitAckLoss" name="encInitAckLoss" ${cfgDis} />
              <span><strong>Ho salvato o salverò la chiave al sicuro.</strong> So che il produttore non può aprire o recuperare i backup se la perdo.</span>
            </label>
            <label class="inline-row" style="gap:6px;cursor:pointer;">
              <input type="checkbox" id="encInitResetLink" name="encInitResetLink" ${cfgDis} />
              <span class="hint">Ricollega esplicitamente questo PC a un nuovo vault (reset collegamento locale)</span>
            </label>
          </div>
          <button type="submit" id="btnEncInitSubmit" class="primary sm" ${cfgDis}>🔐 Crea vault cifrato</button>
        </form>
      ` : `
        <form id="encLinkForm" autocomplete="off">
          <input id="encLinkUser" name="username" type="text" autocomplete="username" value="archivio-sync-vault-${esc(env)}" hidden />
          <div class="field" style="margin-bottom:8px;">
            <label for="encLinkSecret">Recovery Key o Passphrase del vault esistente</label>
            <input id="encLinkSecret" name="encLinkSecret" type="password" autocomplete="current-password" placeholder="Inserisci la chiave usata sull'altro PC" ${cfgDis} />
          </div>
          <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px;">
            <label class="inline-row" style="gap:6px;cursor:pointer;">
              <input type="checkbox" id="encLinkRemember" name="encLinkRemember" checked ${cfgDis} />
              <span>Ricorda su questo PC con protezione <strong>Windows DPAPI</strong> (mai esportata nel cloud)</span>
            </label>
            <label class="inline-row" style="gap:6px;cursor:pointer;">
              <input type="checkbox" id="encLinkAckLoss" name="encLinkAckLoss" ${cfgDis} />
              <span><strong>Confermo di avere copia sicura della chiave.</strong> So che senza di essa non potrò aprire i dati cifrati.</span>
            </label>
            <label class="inline-row" style="gap:6px;cursor:pointer;">
              <input type="checkbox" id="encLinkResetLink" name="encLinkResetLink" ${cfgDis} />
              <span class="hint">Ricollega esplicitamente questo PC a questo vault (reset collegamento locale)</span>
            </label>
          </div>
          <button type="submit" id="btnEncLinkSubmit" class="primary sm" ${cfgDis}>🔗 Verifica chiave e collega PC</button>
        </form>
      `}
    </div>
  `;
}

function renderUnlockSection(st) {
  const env = st.env || "N/D";
  return `
    <form id="encUnlockForm" autocomplete="off" style="border:1px solid var(--warn);border-radius:10px;padding:10px;margin-top:10px;background:rgba(245,158,11,0.08);">
      <input id="encUnlockUser" name="username" type="text" autocomplete="username" value="archivio-sync-vault-${esc(env)}" hidden />
      <div class="hint" style="margin-bottom:6px;">
        🔒 <strong>Vault presente ma bloccato</strong> (${esc(st.kdf_mode || "N/D")}). Inserisci la chiave per sbloccarlo su questo PC:
      </div>
      <div class="inline-row" style="margin-bottom:8px;flex-wrap:wrap;">
        <input id="encUnlockSecret" name="encUnlockSecret" type="password" autocomplete="current-password" placeholder="Recovery Key o Passphrase" />
        <button type="submit" id="btnEncUnlockSubmit" class="primary sm">🔓 Sblocca vault</button>
      </div>
      <label class="inline-row" style="gap:6px;cursor:pointer;">
        <input type="checkbox" id="encUnlockRemember" name="encUnlockRemember" checked />
        <span class="hint">Ricorda su questo PC con protezione Windows DPAPI</span>
      </label>
    </form>
  `;
}

function renderRotateSection(st) {
  if (!showRotateBox) return "";
  const env = st.env || "N/D";
  return `
    <form id="encRotateForm" autocomplete="off" style="border:1px solid var(--border);border-radius:10px;padding:10px;margin-top:10px;background:var(--input-bg);">
      <input id="encRotateUser" name="username" type="text" autocomplete="username" value="archivio-sync-vault-${esc(env)}" hidden />
      <div class="hint" style="margin-bottom:8px;">
        Cambia la chiave del vault ricifrando solo <code>sync_vault.json</code> (senza ricifrare gli allegati in <code>blobs/</code>).
      </div>
      <div class="form-grid" style="margin-bottom:8px;">
        <div class="field">
          <label for="encRotMode">Nuovo metodo</label>
          <select id="encRotMode" name="encRotMode">
            <option value="ARGON2ID_V1">Passphrase lunga (min. 20 caratteri, Argon2id)</option>
            <option value="RECOVERY_KEY_256">Nuova Recovery Key 256-bit</option>
          </select>
        </div>
        <div class="field">
          <label for="encRotSecret">Nuova chiave / passphrase (vuoto = genera Recovery Key)</label>
          <input id="encRotSecret" name="encRotSecret" type="password" autocomplete="new-password" />
        </div>
        <div class="field">
          <label for="encRotConfirm">Conferma nuova chiave / passphrase</label>
          <input id="encRotConfirm" name="encRotConfirm" type="password" autocomplete="new-password" />
        </div>
      </div>
      <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:8px;">
        <label class="inline-row" style="gap:6px;cursor:pointer;">
          <input type="checkbox" id="encRotRemember" name="encRotRemember" checked />
          <span class="hint">Aggiorna salvataggio locale Windows DPAPI</span>
        </label>
        <label class="inline-row" style="gap:6px;cursor:pointer;">
          <input type="checkbox" id="encRotAckLoss" name="encRotAckLoss" />
          <span><strong>Ho salvato la nuova chiave.</strong> So che il produttore non può recuperarla.</span>
        </label>
      </div>
      <div class="inline-row">
        <button type="submit" id="btnEncRotSubmit" class="warn sm">🔁 Applica nuova chiave</button>
        <button type="button" id="btnEncRotCancel" class="sm">Annulla</button>
      </div>
    </form>
  `;
}

function renderMaintenanceSection() {
  if (!showMaintenanceBox) return "";
  const histRows = loadedHistoryItems.length
    ? loadedHistoryItems.map((it) => `
      <option value="${esc(it.history_id)}">
        rev #${esc(it.revision ?? "?")} — ${esc(it.history_id)}
      </option>
    `).join("")
    : `<option value="">Nessuno snapshot storico disponibile</option>`;
  const gcText = lastGcPreview
    ? `Blob totali: ${lastGcPreview.total_blobs} · Referenziati: ${lastGcPreview.referenced_blobs} · Orfani eliminabili: ${lastGcPreview.orphans.length} · Recenti protetti: ${lastGcPreview.skipped_recent.length}`
    : (lastGcSummary || "Esegui prima l'anteprima (dry-run) per verificare eventuali blob orfani.");
  return `
    <div style="border:1px solid var(--border);border-radius:10px;padding:10px;margin-top:10px;background:var(--input-bg);">
      <div class="inline-row" style="justify-content:space-between;margin-bottom:8px;">
        <strong>🛠️ Storico Snapshot (<code>history/</code>) &amp; Pulizia Blob Orfani (GC)</strong>
        <button type="button" id="btnEncCloseMaint" class="sm">Chiudi</button>
      </div>
      <div class="inline-row" style="margin-bottom:8px;flex-wrap:wrap;">
        <label for="encHistorySelect" class="hint">Snapshot:</label>
        <select id="encHistorySelect" name="encHistorySelect" style="min-width:240px;">${histRows}</select>
        <label class="inline-row" style="gap:5px;cursor:pointer;">
          <input type="checkbox" id="encConfirmRollback" name="encConfirmRollback" />
          <span class="hint">Confermo rollback locale</span>
        </label>
        <button type="button" id="btnEncRestoreHistory" class="warn sm" ${loadedHistoryItems.length ? "" : "disabled"}>↩ Ripristina snapshot</button>
      </div>
      <hr style="border:none;border-top:1px solid var(--border);margin:8px 0;" />
      <div class="inline-row" style="flex-wrap:wrap;">
        <button type="button" id="btnEncGcPreview" class="sm">🔎 Anteprima GC (dry-run)</button>
        <button type="button" id="btnEncGcRun" class="err sm" ${lastGcPreview && lastGcPreview.orphans.length ? "" : "disabled"}>🗑️ Elimina orfani rilevati</button>
        <span id="encGcResult" class="hint">${esc(gcText)}</span>
      </div>
    </div>
  `;
}

export async function mountEncryptedSyncPanel(container, ctx, { initialStatus = null, configUnlocked = undefined } = {}) {
  if (!container) return;
  if (configUnlocked !== undefined) lastConfigUnlocked = Boolean(configUnlocked);
  const cfgUnlocked = lastConfigUnlocked;
  const cfgDis = cfgUnlocked ? "" : "disabled";
  if (!cfgUnlocked) {
    showRotateBox = false;
    showMaintenanceBox = false;
  }
  let st = initialStatus;
  if (!st) {
    try {
      st = await apiJson("/api/sync-enc/status?deep=false");
    } catch (err) {
      st = { configured: false, state: "NON_CONFIGURATO", message: err.message || String(err) };
    }
  }
  const desc = describeEncryptedSyncState(st);
  const env = st.env || "N/D";
  const lastRemote = st.remote_created_at_utc ? formatLocalDate(st.remote_created_at_utc) : "";
  const canShowWizard = st.configured && !st.vault_present;
  const canShowUnlock = st.configured && st.vault_present && !st.unlocked;
  const isUnlocked = Boolean(st.configured && st.vault_present && st.unlocked);
  const displayedFolder = pendingFolderDraft !== null ? pendingFolderDraft : (st.folder || "");
  const folderDirty = pendingFolderDraft !== null && pendingFolderDraft.trim() !== String(st.folder || "").trim();

  container.innerHTML = `
    <div class="panel" id="secSyncEncrypted">
      <div class="page-header" style="margin-bottom:8px;">
        <h3 style="margin:0;">4b. 🔐 Sync 2 PC Cifrato (Zero-Knowledge · <code>${esc(env)}</code>)</h3>
        <span id="encStateBadge" class="badge ${esc(desc.badge)}">${esc(desc.label)}</span>
      </div>
      <div class="hint" style="margin-bottom:8px;">
        <strong>Coesiste col Sync legacy:</strong> usa una cartella dedicata separata (es. <code>Dropbox\\SyncApps\\ArchivioDocumentiPro\\${esc(env)}</code>). Nessun dato in chiaro esce da questo PC.
      </div>

      ${renderPersistentWarning()}
      ${renderRecoveryRevealCard()}

      <div class="inline-row" style="margin-bottom:8px;flex-wrap:wrap;">
        <label for="encFolderInput" class="hint" style="min-width:110px;">Passo 1 — Cartella:</label>
        <input id="encFolderInput" name="encFolderInput" ${cfgDis} value="${esc(displayedFolder)}" placeholder="Es. C:\\Users\\...\\Dropbox\\SyncApps\\ArchivioDocumentiPro\\${esc(env)}" />
        <button type="button" id="btnEncPickFolder" class="sm" ${cfgDis}>📁 Sfoglia...</button>
        <button type="button" id="btnEncSaveFolder" class="sm ${folderDirty ? "primary" : ""}" ${cfgDis}>Salva cartella</button>
        <button type="button" id="btnEncCheckDeep" class="sm">🔄 Verifica ora</button>
      </div>
      <div id="encFolderDirtyHint" class="hint ${folderDirty ? "" : "hidden"}" style="margin-bottom:6px;color:var(--warn);">
        ⚠️ Percorso selezionato non ancora salvato: premi <strong>Salva cartella</strong> per confermarlo.
      </div>

      <div id="encStatusMsg" class="hint" style="margin-bottom:8px;">
        ${esc(st.message || "")}
        ${st.remote_revision ? ` · Ultima revisione remota: <strong>#${esc(st.remote_revision)}</strong>${lastRemote ? ` (${esc(lastRemote)})` : ""}` : ""}
      </div>

      ${!cfgUnlocked ? `<div class="hint" style="margin-bottom:8px;">🔒 Configurazione e azioni sensibili protette: premi <strong>Sblocca modifiche</strong> nella sezione 4 per cambiarle.</div>` : ""}

      ${isUnlocked ? `
        <div class="inline-row" style="flex-wrap:wrap;gap:6px;">
          <button type="button" id="btnEncExport" class="ok sm">⬆️ Invia modifiche</button>
          <button type="button" id="btnEncImport" class="primary sm">⬇️ Ricevi aggiornamenti</button>
          <button type="button" id="btnEncLock" class="sm">🔒 Blocca RAM</button>
          <button type="button" id="btnEncForgetKey" class="sm warn" ${cfgDis}>🧹 Dimentica chiave locale</button>
          <button type="button" id="btnEncToggleRotate" class="sm" ${cfgDis}>🔁 Cambia chiave</button>
          <button type="button" id="btnEncToggleMaint" class="sm" ${cfgDis}>🛠️ Storico &amp; GC</button>
          <span class="hint tech-only">Vault: <code>${esc(String(st.vault_id || "").slice(0, 8))}</code> · ${esc(st.kdf_mode || "")}</span>
        </div>
      ` : ""}

      ${canShowWizard ? renderWizardSection(st, cfgDis) : ""}
      ${canShowUnlock ? renderUnlockSection(st) : ""}
      ${isUnlocked && cfgUnlocked ? renderRotateSection(st) : ""}
      ${isUnlocked && cfgUnlocked ? renderMaintenanceSection() : ""}
    </div>
  `;

  const reloadPanel = async (deep = false) => {
    const fresh = await apiJson(`/api/sync-enc/status?deep=${deep ? "true" : "false"}`).catch(() => null);
    if (ctx.refreshStatus) await ctx.refreshStatus();
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: fresh || ctx.lastStatus?.sync_enc_status });
  };

  container.querySelector("#btnEncDismissWarn")?.addEventListener("click", async () => {
    lastPersistentWarning = "";
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: st });
  });
  container.querySelector("#btnEncCopyRecovery")?.addEventListener("click", (e) => {
    if (pendingRecoveryKeyInfo?.key) copyText(pendingRecoveryKeyInfo.key, e.currentTarget, "Recovery Key copiata");
  });
  container.querySelector("#btnEncDownloadRecovery")?.addEventListener("click", () => {
    if (pendingRecoveryKeyInfo) downloadLocalRecoverySheet(pendingRecoveryKeyInfo);
  });
  container.querySelector("#encVerifyRecoveryInput")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      container.querySelector("#btnEncVerifyRecovery")?.click();
    }
  });
  container.querySelector("#btnEncVerifyRecovery")?.addEventListener("click", async () => {
    if (!pendingRecoveryKeyInfo?.key) return;
    const typed = normalizeRecoveryForCompare(container.querySelector("#encVerifyRecoveryInput")?.value || "");
    const expected = normalizeRecoveryForCompare(pendingRecoveryKeyInfo.key);
    const msgEl = container.querySelector("#encVerifyRecoveryMsg");
    if (!typed || typed !== expected) {
      if (msgEl) msgEl.textContent = "⛔ La chiave inserita non coincide con quella mostrata sopra. Ricontrolla ogni gruppo.";
      toast("La verifica della Recovery Key non coincide");
      return;
    }
    pendingRecoveryKeyInfo = { ...pendingRecoveryKeyInfo, verified: true };
    toast("Recovery Key verificata");
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: st });
  });
  container.querySelector("#btnEncDismissRecovery")?.addEventListener("click", async () => {
    if (!pendingRecoveryKeyInfo?.verified) {
      toast("Verifica prima la Recovery Key reinserendola nel campo sottostante.");
      return;
    }
    pendingRecoveryKeyInfo = null;
    await reloadPanel(false);
  });

  const syncDirtyHint = () => {
    const val = container.querySelector("#encFolderInput")?.value ?? "";
    const isDirty = pendingFolderDraft !== null && val.trim() !== String(st.folder || "").trim();
    container.querySelector("#encFolderDirtyHint")?.classList.toggle("hidden", !isDirty);
    container.querySelector("#btnEncSaveFolder")?.classList.toggle("primary", isDirty);
  };
  container.querySelector("#encFolderInput")?.addEventListener("input", (e) => {
    pendingFolderDraft = e.target.value;
    syncDirtyHint();
  });

  container.querySelector("#btnEncPickFolder")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const inp = container.querySelector("#encFolderInput");
    const res = await apiPostJson("/api/sync-enc/pick-folder", { initial_dir: inp?.value || "" });
    if (res.path && inp) {
      pendingFolderDraft = res.path;
      inp.value = res.path;
      syncDirtyHint();
      toast("Cartella selezionata: premi 'Salva cartella' per confermare.");
    }
  }));

  container.querySelector("#btnEncSaveFolder")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const val = String(container.querySelector("#encFolderInput")?.value ?? "");
    const cleanVal = val.trim();
    const currentSaved = String(st.folder || "").trim();
    if (!cleanVal) {
      if (!currentSaved) {
        toast("Seleziona o incolla prima il percorso della cartella Sync cifrata.");
        return;
      }
      const unlinkOk = await showConfirm(
        "Scollega cartella Sync",
        "Vuoi davvero scollegare la cartella Sync cifrata da questo PC?\n(I file cifrati sul cloud NON vengono eliminati.)"
      );
      if (!unlinkOk) return;
    }
    if (pendingRecoveryKeyInfo?.key) {
      const proceed = await showConfirm(
        "Recovery Key non ancora verificata",
        "Hai una Recovery Key appena generata non ancora verificata. Cambiare cartella ora non elimina il vault già creato. Vuoi comunque cambiare cartella?"
      );
      if (!proceed) return;
    }
    const res = await apiPostJson("/api/sync-enc/folder", { sync_enc_folder: cleanVal });
    pendingFolderDraft = null;
    resetPanelTransientState({ clearRecovery: false, clearWarning: true });
    toast(cleanVal ? "Cartella Sync cifrata salvata" : "Cartella Sync cifrata scollegata");
    if (ctx.refreshStatus) await ctx.refreshStatus();
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: res.status });
  }));

  container.querySelector("#btnEncCheckDeep")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    await reloadPanel(true);
    toast("Stato Sync cifrato verificato");
  }));

  container.querySelector("#btnEncModeInit")?.addEventListener("click", async () => {
    wizardMode = "init";
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: st });
  });
  container.querySelector("#btnEncModeLink")?.addEventListener("click", async () => {
    wizardMode = "link";
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: st });
  });

  container.querySelector("#encInitKdfMode")?.addEventListener("change", (e) => {
    const isArgon = e.target.value === "ARGON2ID_V1";
    const lbl = container.querySelector("#lblEncInitSecret");
    const inp = container.querySelector("#encInitSecret");
    const cnf = container.querySelector("#encInitConfirm");
    if (lbl) lbl.textContent = isArgon ? "Passphrase lunga (min. 20 caratteri)" : "Recovery Key manuale (opzionale: lascia vuoto per generarla)";
    if (inp) {
      inp.value = "";
      inp.placeholder = isArgon ? "Minimo 20 caratteri (es. 5 parole casuali)" : "Vuoto = genera automaticamente";
    }
    if (cnf) {
      cnf.value = "";
      cnf.placeholder = isArgon ? "Ripeti la passphrase" : "Ripeti solo se inserita manualmente";
    }
  });

  container.querySelector("#encInitForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = container.querySelector("#btnEncInitSubmit");
    await withBusy(btn, async () => {
      const kdfMode = container.querySelector("#encInitKdfMode")?.value || "RECOVERY_KEY_256";
      const res = await apiPostJson("/api/sync-enc/init", {
        kdf_mode: kdfMode,
        secret_value: container.querySelector("#encInitSecret")?.value || "",
        confirm_secret: container.querySelector("#encInitConfirm")?.value || "",
        acknowledge_loss: Boolean(container.querySelector("#encInitAckLoss")?.checked),
        remember_local: Boolean(container.querySelector("#encInitRemember")?.checked),
        reset_local_link: Boolean(container.querySelector("#encInitResetLink")?.checked),
      });
      resetPanelTransientState({ clearRecovery: false, clearWarning: true });
      if (res.recovery_key) {
        pendingRecoveryKeyInfo = { key: res.recovery_key, env: res.env, vaultId: res.vault_id, source: "init", verified: false };
      }
      if (res.warning) {
        lastPersistentWarning = res.warning;
        toast(res.warning);
      } else {
        toast("Vault cifrato creato correttamente");
      }
      if (ctx.refreshStatus) await ctx.refreshStatus();
      await mountEncryptedSyncPanel(container, ctx, { initialStatus: res.status });
    });
  });

  container.querySelector("#encLinkForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = container.querySelector("#btnEncLinkSubmit");
    await withBusy(btn, async () => {
      const res = await apiPostJson("/api/sync-enc/link", {
        secret_value: container.querySelector("#encLinkSecret")?.value || "",
        acknowledge_loss: Boolean(container.querySelector("#encLinkAckLoss")?.checked),
        remember_local: Boolean(container.querySelector("#encLinkRemember")?.checked),
        reset_local_link: Boolean(container.querySelector("#encLinkResetLink")?.checked),
      });
      resetPanelTransientState({ clearRecovery: false, clearWarning: true });
      if (res.warning) {
        lastPersistentWarning = res.warning;
        toast(res.warning);
      } else {
        toast("PC collegato al vault cifrato");
      }
      if (ctx.refreshStatus) await ctx.refreshStatus();
      await mountEncryptedSyncPanel(container, ctx, { initialStatus: res.status });
    });
  });

  container.querySelector("#encUnlockForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = container.querySelector("#btnEncUnlockSubmit");
    await withBusy(btn, async () => {
      const res = await apiPostJson("/api/sync-enc/unlock", {
        secret_value: container.querySelector("#encUnlockSecret")?.value || "",
        remember_local: Boolean(container.querySelector("#encUnlockRemember")?.checked),
      });
      if (res.warning) {
        lastPersistentWarning = res.warning;
        toast(res.warning);
      } else {
        lastPersistentWarning = "";
        toast("Vault sbloccato");
      }
      if (ctx.refreshStatus) await ctx.refreshStatus();
      await mountEncryptedSyncPanel(container, ctx, { initialStatus: res.status });
    });
  });

  container.querySelector("#btnEncExport")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    let res = await apiPostJson("/api/sync-enc/export", { force_on_conflict: false, keep_history: 10 });
    if (!res.ok && res.state === "CONFLITTO_REALE") {
      const ok = await showConfirm("Conflitto reale rilevato", `${res.message}\n\nVuoi sovrascrivere il remoto con la versione locale? (backup preventivo automatico)`);
      if (!ok) return;
      res = await apiPostJson("/api/sync-enc/export", { force_on_conflict: true, keep_history: 10 });
    }
    toast(res.message || (res.ok ? "Snapshot cifrato inviato" : "Invio bloccato"));
    if (res.ok) {
      lastGcPreview = null;
      lastGcSummary = "";
      if (showMaintenanceBox) {
        const hist = await apiJson("/api/sync-enc/history").catch(() => ({ items: [] }));
        loadedHistoryItems = hist.items || [];
      }
    }
    await reloadPanel(false);
  }));

  container.querySelector("#btnEncImport")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    let res = await apiPostJson("/api/sync-enc/import", { force_on_conflict: false, allow_rollback: false });
    if (!res.ok && res.state === "CONFLITTO_REALE") {
      const ok = await showConfirm("Conflitto reale rilevato", `${res.message}\n\nVuoi applicare comunque la versione remota? (backup preventivo automatico)`);
      if (!ok) return;
      res = await apiPostJson("/api/sync-enc/import", { force_on_conflict: true, allow_rollback: false });
    }
    toast(res.message || (res.ok ? "Aggiornamento cifrato ricevuto" : "Import bloccato"));
    if (res.ok) broadcastEvent("SYNC_COMPLETED");
    await reloadPanel(false);
  }));

  container.querySelector("#btnEncLock")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const res = await apiPostJson("/api/sync-enc/lock", { forget_local: false });
    resetPanelTransientState({ clearRecovery: false, clearWarning: false });
    toast("Vault bloccato in RAM (chiave DPAPI locale invariata)");
    if (ctx.refreshStatus) await ctx.refreshStatus();
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: res.status });
  }));

  container.querySelector("#btnEncForgetKey")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const ok = await showConfirm(
      "Dimentica chiave locale",
      "Rimuovere la chiave del vault salvata in Windows DPAPI su questo PC e bloccare il vault?\n(I file cifrati sul cloud restano intatti; dovrai reinserire la chiave per sbloccarlo.)"
    );
    if (!ok) return;
    const res = await apiPostJson("/api/sync-enc/lock", { forget_local: true });
    resetPanelTransientState({ clearRecovery: false, clearWarning: false });
    toast("Vault bloccato e chiave rimossa da Windows DPAPI");
    if (ctx.refreshStatus) await ctx.refreshStatus();
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: res.status });
  }));

  container.querySelector("#btnEncToggleRotate")?.addEventListener("click", async () => {
    showRotateBox = !showRotateBox;
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: st });
  });
  container.querySelector("#btnEncRotCancel")?.addEventListener("click", async () => {
    showRotateBox = false;
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: st });
  });
  container.querySelector("#encRotMode")?.addEventListener("change", () => {
    const inp = container.querySelector("#encRotSecret");
    const cnf = container.querySelector("#encRotConfirm");
    if (inp) inp.value = "";
    if (cnf) cnf.value = "";
  });
  container.querySelector("#encRotateForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = container.querySelector("#btnEncRotSubmit");
    await withBusy(btn, async () => {
      const res = await apiPostJson("/api/sync-enc/rotate", {
        new_kdf_mode: container.querySelector("#encRotMode")?.value || "ARGON2ID_V1",
        new_secret_value: container.querySelector("#encRotSecret")?.value || "",
        confirm_secret: container.querySelector("#encRotConfirm")?.value || "",
        acknowledge_loss: Boolean(container.querySelector("#encRotAckLoss")?.checked),
        remember_local: Boolean(container.querySelector("#encRotRemember")?.checked),
      });
      showRotateBox = false;
      if (res.recovery_key) {
        pendingRecoveryKeyInfo = { key: res.recovery_key, env, vaultId: st.vault_id, source: "rotate", verified: false };
      }
      if (res.warning) {
        lastPersistentWarning = res.warning;
        toast(res.warning);
      } else {
        lastPersistentWarning = "";
        toast("Chiave del vault ruotata senza ricifrare gli allegati");
      }
      if (ctx.refreshStatus) await ctx.refreshStatus();
      await mountEncryptedSyncPanel(container, ctx, { initialStatus: res.status });
    });
  });

  container.querySelector("#btnEncToggleMaint")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    showMaintenanceBox = !showMaintenanceBox;
    if (showMaintenanceBox) {
      const hist = await apiJson("/api/sync-enc/history").catch(() => ({ items: [] }));
      loadedHistoryItems = hist.items || [];
    }
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: st });
  }));
  container.querySelector("#btnEncCloseMaint")?.addEventListener("click", async () => {
    showMaintenanceBox = false;
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: st });
  });

  container.querySelector("#btnEncRestoreHistory")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const historyId = container.querySelector("#encHistorySelect")?.value || "";
    const confirmRollback = Boolean(container.querySelector("#encConfirmRollback")?.checked);
    const res = await apiPostJson("/api/sync-enc/history/restore", { history_id: historyId, confirm_rollback: confirmRollback });
    toast(res.message || (res.ok ? "Rollback locale completato" : "Rollback bloccato"));
    if (res.ok) {
      lastGcPreview = null;
      lastGcSummary = "";
      if (showMaintenanceBox) {
        const hist = await apiJson("/api/sync-enc/history").catch(() => ({ items: [] }));
        loadedHistoryItems = hist.items || [];
      }
      broadcastEvent("SYNC_COMPLETED");
    }
    await reloadPanel(false);
  }));

  container.querySelector("#btnEncGcPreview")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    lastGcPreview = await apiPostJson("/api/sync-enc/gc", { dry_run: true, min_age_seconds: 86400 });
    lastGcSummary = "";
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: st });
  }));
  container.querySelector("#btnEncGcRun")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const n = lastGcPreview?.orphans?.length || 0;
    if (!n) return;
    const ok = await showConfirm("Conferma pulizia blob", `Eliminare definitivamente ${n} blob orfani non più usati né dallo snapshot corrente né da history/?`);
    if (!ok) return;
    const res = await apiPostJson("/api/sync-enc/gc", { dry_run: false, min_age_seconds: 86400 });
    const removed = res.deleted?.length || 0;
    lastGcPreview = null;
    lastGcSummary = `Ultima pulizia completata: ${removed} blob orfani rimossi (${res.referenced_blobs ?? "?"} referenziati mantenuti).`;
    toast(`Pulizia completata: ${removed} blob rimossi`);
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: st });
  }));
}
