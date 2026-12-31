/* Pannello UI autonomo per Sync 2 PC Cifrato (Zero-Knowledge) — coesiste con il Sync legacy */

import { apiJson, apiPostJson } from "../api.js";
import { formatLocalDate } from "../formatters.js";
import { copyText, esc, showConfirm, toast, withBusy } from "../ui_helpers.js";
import { broadcastEvent } from "../window_sync.js";
import {
  describeEncryptedSyncState,
  downloadLocalRecoverySheet,
  renderMaintenanceSection,
  renderPersistentWarning,
  renderRecoveryRevealCard,
  renderRotateSection,
  renderUnlockSection,
  renderWizardSection,
} from "./sync_encrypted_templates.js";

export { describeEncryptedSyncState };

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

function resetPanelTransientState({ clearRecovery = false, clearWarning = false, resetWizard = false } = {}) {
  showRotateBox = false;
  showMaintenanceBox = false;
  lastGcPreview = null;
  lastGcSummary = "";
  loadedHistoryItems = [];
  if (resetWizard) wizardMode = "init";
  if (clearRecovery) pendingRecoveryKeyInfo = null;
  if (clearWarning) lastPersistentWarning = "";
}

function normalizeRecoveryForCompare(raw) {
  return String(raw || "").trim().replace(/\s+/g, "").toUpperCase();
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
      st = { configured: false, folder: "", state: "ERRORE_RETE", message: err?.message || String(err) };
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

      ${renderPersistentWarning(lastPersistentWarning)}
      ${renderRecoveryRevealCard(pendingRecoveryKeyInfo)}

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

      ${canShowWizard ? renderWizardSection(st, wizardMode, cfgDis) : ""}
      ${canShowUnlock ? renderUnlockSection(st) : ""}
      ${isUnlocked && cfgUnlocked ? renderRotateSection(st, showRotateBox) : ""}
      ${isUnlocked && cfgUnlocked ? renderMaintenanceSection({ showMaintenanceBox, loadedHistoryItems, lastGcPreview, lastGcSummary }) : ""}
    </div>
  `;

  const reloadPanel = async (deep = false) => {
    try {
      const fresh = await apiJson(`/api/sync-enc/status?deep=${deep ? "true" : "false"}`);
      if (lastPersistentWarning.startsWith("Impossibile verificare lo stato del Sync cifrato:")) {
        lastPersistentWarning = "";
      }
      if (ctx.refreshStatus) await ctx.refreshStatus().catch(() => {});
      await mountEncryptedSyncPanel(container, ctx, { initialStatus: fresh });
      return true;
    } catch (err) {
      const msg = err?.message || String(err);
      lastPersistentWarning = `Impossibile verificare lo stato del Sync cifrato: ${msg}`;
      await mountEncryptedSyncPanel(container, ctx, {
        initialStatus: {
          configured: Boolean(st.configured),
          folder: st.folder || "",
          env,
          vault_present: Boolean(st.vault_present),
          vault_id: st.vault_id || "",
          kdf_mode: st.kdf_mode || "",
          remote_revision: st.remote_revision ?? null,
          remote_created_at_utc: st.remote_created_at_utc || "",
          unlocked: Boolean(st.unlocked),
          state: "ERRORE_RETE",
          message: lastPersistentWarning,
        },
      });
      return false;
    }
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
      if (!currentSaved && st.state === "ERRORE_RETE") {
        toast("Impossibile scollegare mentre lo stato Sync non è verificato. Premi prima 'Verifica ora'.");
        return;
      }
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
    resetPanelTransientState({ clearRecovery: false, clearWarning: true, resetWizard: true });
    toast(cleanVal ? "Cartella Sync cifrata salvata" : "Cartella Sync cifrata scollegata");
    if (ctx.refreshStatus) await ctx.refreshStatus();
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: res.status });
  }));

  container.querySelector("#btnEncCheckDeep")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    const ok = await reloadPanel(true);
    toast(ok ? "Stato Sync cifrato verificato" : "Verifica stato Sync cifrato non riuscita");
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
      resetPanelTransientState({ clearRecovery: false, clearWarning: true, resetWizard: true });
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
      resetPanelTransientState({ clearRecovery: false, clearWarning: true, resetWizard: true });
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
    const res = await apiPostJson("/api/sync-enc/gc", { dry_run: false, confirm_delete: true, min_age_seconds: 86400 });
    const removed = res.deleted?.length || 0;
    lastGcPreview = null;
    lastGcSummary = `Ultima pulizia completata: ${removed} blob orfani rimossi (${res.referenced_blobs ?? "?"} referenziati mantenuti).`;
    toast(`Pulizia completata: ${removed} blob rimossi`);
    await mountEncryptedSyncPanel(container, ctx, { initialStatus: st });
  }));
}
