/* Utility UI condivise: escaping sicuro, toast, modali conferma/report, tema e banner */

import { broadcastEvent } from "./window_sync.js";

export const THEME_KEY = "archivio_ui_theme";
export const FONT_KEY = "archivio_ui_font_size";
export const FONT_PRESETS = { compact: "12px", normal: "13px", large: "14.5px", xlarge: "16px" };

let confirmResolver = null;

export function esc(v) {
  return String(v ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function formatEuro(val) {
  if (val === null || val === undefined || val === "") return "--";
  const num = Number(val);
  return Number.isNaN(num) ? "--" : `${num.toFixed(2)} €`;
}

export function statusBadgeClass(stato) {
  const s = String(stato || "").toUpperCase();
  if (s === "OK" || s === "COMPLETATO") return "ok";
  if (s === "DA_REVISIONARE" || s === "ERRORE") return "err";
  if (s === "IN_CODA" || s === "IN_ELABORAZIONE" || s === "DDT CIECO") return "info";
  return "warn";
}

export function toast(msg) {
  const container = document.getElementById("toastContainer");
  if (!container) return;
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => el.remove(), 4000);
}

export async function withBusy(btn, fn) {
  if (btn) btn.disabled = true;
  try {
    return await fn();
  } catch (err) {
    toast(`Errore: ${err.message || err}`);
    return null;
  } finally {
    if (btn) btn.disabled = false;
  }
}

export function openModal(id) {
  document.getElementById(id)?.classList.add("open");
}

export function closeModal(id) {
  document.getElementById(id)?.classList.remove("open");
}

export function openReportModal(title, text) {
  document.getElementById("reportModalTitle").textContent = title || "🔎 Report";
  document.getElementById("reportModalText").textContent = text || "";
  openModal("reportModal");
}

export function showConfirm(title, message) {
  document.getElementById("confirmModalTitle").textContent = title || "Conferma";
  document.getElementById("confirmModalMessage").textContent = message || "Procedere?";
  openModal("confirmModal");
  return new Promise((resolve) => {
    confirmResolver = resolve;
  });
}

export function initGlobalModals() {
  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
  });
  const resolveConfirm = (val) => {
    closeModal("confirmModal");
    if (confirmResolver) {
      const fn = confirmResolver;
      confirmResolver = null;
      fn(!!val);
    }
  };
  document.getElementById("confirmCancelBtn")?.addEventListener("click", () => resolveConfirm(false));
  document.getElementById("confirmCloseBtn")?.addEventListener("click", () => resolveConfirm(false));
  document.getElementById("confirmOkBtn")?.addEventListener("click", () => resolveConfirm(true));
  document.getElementById("btnCopyReport")?.addEventListener("click", () => {
    navigator.clipboard?.writeText(document.getElementById("reportModalText").textContent || "");
    toast("Report copiato negli appunti");
  });
  document.getElementById("btnCopyBanner")?.addEventListener("click", () => {
    const txt = `${document.getElementById("bannerPhase").textContent}: ${document.getElementById("bannerMessage").textContent}`;
    navigator.clipboard?.writeText(txt);
    toast("Stato copiato");
  });
}

export function applyTheme(mode, shouldBroadcast = false) {
  const m = mode || "dark";
  const isLight = m === "light" || (m === "auto" && window.matchMedia("(prefers-color-scheme: light)").matches);
  document.body.classList.toggle("theme-light", isLight);
  const btn = document.getElementById("btnThemeToggle");
  if (btn) btn.textContent = isLight ? "☀️" : "🌙";
  localStorage.setItem(THEME_KEY, m);
  if (shouldBroadcast) broadcastEvent("THEME_CHANGED", { mode: m });
}

export function applyFontSize(preset, shouldBroadcast = false) {
  const p = preset || "normal";
  document.documentElement.style.setProperty("--ui-font-size", FONT_PRESETS[p] || "13px");
  localStorage.setItem(FONT_KEY, p);
  if (shouldBroadcast) broadcastEvent("FONT_CHANGED", { preset: p });
}

export function updateActivityBanner(phase, msg, pct, visible = true) {
  const banner = document.getElementById("activityBanner");
  if (!banner) return;
  banner.classList.toggle("hidden", !visible);
  document.getElementById("bannerPhase").textContent = phase || "PRONTO";
  document.getElementById("bannerMessage").textContent = msg || "";
  document.getElementById("bannerBar").style.width = `${Math.max(0, Math.min(100, Number(pct) || 0))}%`;
}
