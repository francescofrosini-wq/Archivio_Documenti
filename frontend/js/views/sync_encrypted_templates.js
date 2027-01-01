/* Template HTML e helper puri per il pannello Sync 2 PC Cifrato (Zero-Knowledge) */

import { esc, toast } from "../ui_helpers.js";

export function describeEncryptedSyncState(st = {}) {
  const s = String(st?.state || "NON_CONFIGURATO").toUpperCase();
  if (s === "ALLINEATO") return { label: "🟢 ALLINEATO", short: "Sync: OK", badge: "ok", dot: "ok" };
  if (s === "DA_INVIARE") return { label: "🔵 DA INVIARE", short: "Sync: Invia", badge: "info", dot: "info" };
  if (s === "AGGIORNAMENTO_DISPONIBILE") return { label: "🟡 AGGIORNAMENTO DISPONIBILE", short: "Sync: Nuovo", badge: "warn", dot: "warn" };
  if (s === "CONFLITTO_REALE") return { label: "🔴 CONFLITTO REALE", short: "Sync: Conflitto", badge: "err", dot: "err" };
  if (s === "INCOMPATIBILE") return { label: "⛔ INCOMPATIBILE / NON VALIDO", short: "Sync: ⚠️", badge: "err", dot: "err" };
  if (s === "ERRORE_RETE") return { label: "⚠️ ERRORE DI RETE / STATO", short: "Sync: Rete", badge: "err", dot: "err" };
  if (s === "BLOCCATO") return { label: "🔒 BLOCCATO", short: "Sync: 🔒", badge: "warn", dot: "warn" };
  if (s === "DA_INIZIALIZZARE") return { label: "🆕 DA INIZIALIZZARE", short: "Sync: Setup", badge: "info", dot: "info" };
  return { label: "⚪ NON CONFIGURATO", short: "Sync: OFF", badge: "info", dot: "" };
}

export function downloadLocalRecoverySheet({ key, env, vaultId }) {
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

export function renderRecoveryRevealCard(pendingRecoveryKeyInfo) {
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

export function renderPersistentWarning(lastPersistentWarning) {
  if (!lastPersistentWarning) return "";
  return `
    <div id="encPersistWarnBox" class="sync-alert" style="margin:8px 0;">
      <span>⚠️ ${esc(lastPersistentWarning)}</span>
      <button type="button" id="btnEncDismissWarn" class="sm">Chiudi avviso</button>
    </div>
  `;
}

export function renderWizardSection(st, wizardMode, cfgDis = "") {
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
              <input type="checkbox" id="encInitRemember" name="encInitRemember" ${cfgDis} />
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
              <input type="checkbox" id="encLinkRemember" name="encLinkRemember" ${cfgDis} />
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

export function renderUnlockSection(st) {
  const env = st.env || "N/D";
  return `
    <form id="encUnlockForm" autocomplete="off" style="border:1px solid var(--warn);border-radius:10px;padding:10px;margin-top:10px;background:rgba(245,158,11,0.08);">
      <input id="encUnlockUser" name="username" type="text" autocomplete="username" value="archivio-sync-vault-${esc(env)}" hidden />
      <div class="hint" style="margin-bottom:6px;">
        🔒 <strong>Vault presente ma bloccato</strong> (${esc(st.kdf_mode || "N/D")}). Inserisci la chiave per sbloccarlo su questo PC:
      </div>
      <div class="inline-row" style="margin-bottom:8px;flex-wrap:wrap;">
        <input id="encUnlockSecret" name="encUnlockSecret" type="password" autocomplete="current-password" aria-label="Recovery Key o Passphrase per sbloccare il vault" placeholder="Recovery Key o Passphrase" />
        <button type="submit" id="btnEncUnlockSubmit" class="primary sm">🔓 Sblocca vault</button>
      </div>
      <label class="inline-row" style="gap:6px;cursor:pointer;">
        <input type="checkbox" id="encUnlockRemember" name="encUnlockRemember" />
        <span class="hint">Ricorda su questo PC con protezione Windows DPAPI</span>
      </label>
    </form>
  `;
}

export function renderRotateSection(st, showRotateBox) {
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
          <input type="checkbox" id="encRotRemember" name="encRotRemember" />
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

export function renderMaintenanceSection({ showMaintenanceBox, loadedHistoryItems, lastGcPreview, lastGcSummary }) {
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
