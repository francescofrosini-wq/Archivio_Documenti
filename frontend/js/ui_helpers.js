/* Utility UI condivise: escaping, formattazione localizzata, toast, modali, tema, font e banner */

import { formatLocalEuro } from "./formatters.js";
import { broadcastEvent } from "./window_sync.js";

export const THEME_KEY = "archivio_ui_theme";
export const PANEL_CONTRAST_KEY = "archivio_ui_panel_contrast";
export const FONT_KEY = "archivio_ui_font_size";
export const FONT_FAMILY_KEY = "archivio_ui_font_family";
export const DENSITY_KEY = "archivio_ui_table_density";
export const SHOW_TECH_KEY = "archivio_ui_show_technical";
export const SIDEBAR_CLOCK_KEY = "archivio_ui_show_sidebar_clock";
export const SIDEBAR_PIN_KEY = "archivio_ui_sidebar_pinned";
export const SHORTCUT_PROFILE_KEY = "archivio_ui_shortcut_profile";
export const FONT_PRESETS = { compact: "12px", normal: "13px", large: "14.5px", xlarge: "16px" };
export const FONT_FAMILY_PRESETS = ["modern", "classic", "readable", "tech"];
export const PANEL_CONTRAST_PRESETS = ["soft", "standard", "high"];

let confirmResolver = null;

export function esc(v) {
  return String(v ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function formatEuro(val) {
  return formatLocalEuro(val);
}

export function statusBadgeClass(stato) {
  const s = String(stato || "").toUpperCase();
  if (s === "OK" || s === "COMPLETATO") return "ok";
  if (s === "DA_REVISIONARE" || s === "ERRORE") return "err";
  if (s === "IN_CODA" || s === "IN_ELABORAZIONE" || s === "DDT CIECO") return "info";
  return "warn";
}

export function toast(msg, level = "info") {
  const container = document.getElementById("toastContainer");
  if (!container) return;
  const el = document.createElement("div");
  const lvl = ["ok", "warn", "err", "info"].includes(level) ? level : "info";
  el.className = lvl === "info" ? "toast" : `toast toast-${lvl}`;
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => el.remove(), 4000);
}

export async function withBusy(btn, fn) {
  if (btn) btn.disabled = true;
  try {
    return await fn();
  } catch (err) {
    toast(`Errore: ${err.message || err}`, "err");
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
  if (confirmResolver) {
    confirmResolver(false);
    confirmResolver = null;
  }
  document.getElementById("confirmModalTitle").textContent = title || "Conferma";
  document.getElementById("confirmModalMessage").textContent = message || "Procedere?";
  openModal("confirmModal");
  return new Promise((resolve) => {
    confirmResolver = resolve;
  });
}

export async function copyText(text, btn = null, toastMsg = "Copiato negli appunti") {
  const val = String(text ?? "");
  let ok = false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(val);
      ok = true;
    }
  } catch {
    ok = false;
  }
  if (!ok) {
    try {
      const ta = document.createElement("textarea");
      ta.value = val;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.top = "-9999px";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      ok = document.execCommand("copy");
      ta.remove();
    } catch {
      ok = false;
    }
  }
  if (ok) {
    if (btn) {
      const orig = btn.dataset.origLabel || btn.textContent;
      btn.dataset.origLabel = orig;
      btn.textContent = "✅ Copiato!";
      clearTimeout(btn._copyTimer);
      btn._copyTimer = setTimeout(() => {
        btn.textContent = orig;
      }, 1600);
    }
    toast(toastMsg);
  } else {
    toast("Copia automatica non disponibile in questo browser");
  }
  return ok;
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
  document.getElementById("btnCopyReport")?.addEventListener("click", (e) => {
    copyText(document.getElementById("reportModalText")?.textContent || "", e.currentTarget, "Report copiato negli appunti");
  });
  document.getElementById("btnCopyBanner")?.addEventListener("click", (e) => {
    const txt = `${document.getElementById("bannerPhase").textContent}: ${document.getElementById("bannerMessage").textContent}`;
    copyText(txt, e.currentTarget, "Stato copiato");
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

export function applyPanelContrast(preset, shouldBroadcast = false) {
  const p = PANEL_CONTRAST_PRESETS.includes(preset) ? preset : "standard";
  document.body.classList.remove("contrast-soft", "contrast-high");
  if (p === "soft") document.body.classList.add("contrast-soft");
  if (p === "high") document.body.classList.add("contrast-high");
  localStorage.setItem(PANEL_CONTRAST_KEY, p);
  if (shouldBroadcast) broadcastEvent("CONTRAST_CHANGED", { preset: p });
}

export function applyFontSize(preset, shouldBroadcast = false) {
  const p = FONT_PRESETS[preset] ? preset : "normal";
  document.documentElement.style.setProperty("--ui-font-size", FONT_PRESETS[p] || "13px");
  document.body.classList.remove("font-size-compact", "font-size-normal", "font-size-large", "font-size-xlarge");
  document.body.classList.add(`font-size-${p}`);
  localStorage.setItem(FONT_KEY, p);
  if (shouldBroadcast) broadcastEvent("FONT_CHANGED", { preset: p });
}

export function applyFontFamily(family, shouldBroadcast = false) {
  const f = FONT_FAMILY_PRESETS.includes(family) ? family : "modern";
  document.body.classList.remove("font-modern", "font-classic", "font-readable", "font-tech");
  document.body.classList.add(`font-${f}`);
  localStorage.setItem(FONT_FAMILY_KEY, f);
  if (shouldBroadcast) broadcastEvent("FONT_FAMILY_CHANGED", { family: f });
}

export function applyTableDensity(density, shouldBroadcast = false) {
  const d = ["compact", "normal", "comfortable"].includes(density) ? density : "normal";
  document.body.classList.remove("table-compact", "table-comfortable");
  if (d === "compact") document.body.classList.add("table-compact");
  if (d === "comfortable") document.body.classList.add("table-comfortable");
  localStorage.setItem(DENSITY_KEY, d);
  if (shouldBroadcast) broadcastEvent("DENSITY_CHANGED", { density: d });
}

export function applyShowTechnical(show, shouldBroadcast = false) {
  const on = Boolean(show);
  document.body.classList.toggle("show-technical", on);
  localStorage.setItem(SHOW_TECH_KEY, on ? "1" : "0");
  if (shouldBroadcast) broadcastEvent("TECH_CHANGED", { show: on });
}

export function applySidebarClockVisibility(show, shouldBroadcast = false) {
  const on = show !== false;
  document.body.classList.toggle("hide-sidebar-clock", !on);
  localStorage.setItem(SIDEBAR_CLOCK_KEY, on ? "1" : "0");
  if (shouldBroadcast) broadcastEvent("CLOCK_CHANGED", { show: on });
}

export function getShortcutProfile() {
  return localStorage.getItem(SHORTCUT_PROFILE_KEY) || "danea";
}

export function applyShortcutProfile(profile, shouldBroadcast = false) {
  const p = profile === "standard" ? "standard" : "danea";
  localStorage.setItem(SHORTCUT_PROFILE_KEY, p);
  if (shouldBroadcast) broadcastEvent("SHORTCUT_PROFILE_CHANGED", { profile: p });
}

export function updateActivityBanner(phase, msg, pct, visible = true, meta = null) {
  const banner = document.getElementById("activityBanner");
  if (!banner) return;
  banner.classList.toggle("hidden", !visible);
  document.getElementById("bannerPhase").textContent = phase || "PRONTO";
  const pctSafe = Math.max(0, Math.min(100, Number(pct) || 0));
  const parts = [];
  if (msg) parts.push(msg);
  if (visible && meta) {
    const details = [`${Math.round(pctSafe)}%`];
    if (meta.jobLabel) {
      const jp = Number.isFinite(Number(meta.jobProgress)) ? ` (${Math.round(Math.max(0, Math.min(100, Number(meta.jobProgress))))}%)` : "";
      details.push(`${meta.jobLabel}${jp}`);
    }
    const startedAt = Number(meta.jobStartedAt || 0);
    if (startedAt > 0) {
      const elapsedSec = Math.max(0, Math.floor(Date.now() / 1000 - startedAt));
      details.push(`${elapsedSec}s`);
    }
    parts.push(`— ${details.join(" · ")}`);
  }
  document.getElementById("bannerMessage").textContent = parts.join(" ");
  document.getElementById("bannerBar").style.width = `${pctSafe}%`;
}
