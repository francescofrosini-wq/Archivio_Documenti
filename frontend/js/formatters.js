/* Utility di localizzazione e formattazione (V012-06): date, numeri, tastierino '.' e stile testi */

export const LOCALE_DATE_KEY = "archivio_locale_date_format";
export const LOCALE_NUM_KEY = "archivio_locale_number_format";
export const TEXT_CASE_KEY = "archivio_text_case_mode";

export const DATE_FORMATS = {
  "DD/MM/YYYY": "GG/MM/AAAA (03/12/2026)",
  "DD/MM/YY": "GG/MM/AA (03/12/26)",
  "YYYY-MM-DD": "AAAA-MM-GG (2026-12-03)",
  "MM/DD/YYYY": "MM/GG/AAAA (12/03/2026)",
};

export const NUMBER_FORMATS = {
  IT: "Italia / UE (1.234,56)",
  CH: "Svizzera (1'234.56)",
  US: "UK / USA (1,234.56)",
};

export function getDateFormat() {
  return localStorage.getItem(LOCALE_DATE_KEY) || "DD/MM/YYYY";
}

export function getNumberFormat() {
  return localStorage.getItem(LOCALE_NUM_KEY) || "IT";
}

export function getTextCaseMode() {
  return localStorage.getItem(TEXT_CASE_KEY) || "original";
}

export function setLocalizationPrefs({ dateFormat, numberFormat, textCaseMode } = {}) {
  if (dateFormat && DATE_FORMATS[dateFormat]) localStorage.setItem(LOCALE_DATE_KEY, dateFormat);
  if (numberFormat && NUMBER_FORMATS[numberFormat]) localStorage.setItem(LOCALE_NUM_KEY, numberFormat);
  if (textCaseMode && ["original", "upper"].includes(textCaseMode)) {
    localStorage.setItem(TEXT_CASE_KEY, textCaseMode);
  }
}

export function applyTextCase(val, mode = getTextCaseMode()) {
  const s = String(val ?? "");
  return mode === "upper" ? s.toUpperCase() : s;
}

export function formatLocalDate(isoOrRaw, fmt = getDateFormat()) {
  const raw = String(isoOrRaw || "").trim();
  if (!raw) return "";
  const m = raw.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2}))?/);
  if (!m) return raw;
  const [, yyyy, mm, dd, hh, min] = m;
  const yy = yyyy.slice(2);
  let datePart = `${dd}/${mm}/${yyyy}`;
  if (fmt === "DD/MM/YY") datePart = `${dd}/${mm}/${yy}`;
  else if (fmt === "YYYY-MM-DD") datePart = `${yyyy}-${mm}-${dd}`;
  else if (fmt === "MM/DD/YYYY") datePart = `${mm}/${dd}/${yyyy}`;
  return hh && min ? `${datePart} ${hh}:${min}` : datePart;
}

export function formatLocalDateTimeCompact(dateObj = new Date(), fmt = getDateFormat()) {
  const d = dateObj instanceof Date ? dateObj : new Date(dateObj);
  if (Number.isNaN(d.getTime())) return "";
  const yyyy = String(d.getFullYear());
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  const hh = String(d.getHours()).padStart(2, "0");
  const min = String(d.getMinutes()).padStart(2, "0");
  const datePart = formatLocalDate(`${yyyy}-${mm}-${dd}`, fmt);
  return `${datePart} · ${hh}:${min}`;
}

export function formatLocalNumber(val, decimals = 2, profile = getNumberFormat()) {
  if (val === null || val === undefined || val === "") return "";
  let num = Number(val);
  if (!Number.isFinite(num)) return "";
  if (Object.is(num, -0) || Math.abs(num) < 10 ** -(decimals + 1)) num = 0;
  const fixed = roundHalfUp(num, Math.max(0, decimals)).toFixed(Math.max(0, decimals));
  const [intPart, decPart] = fixed.split(".");
  let thou = ".";
  let decSep = ",";
  if (profile === "CH") {
    thou = "'";
    decSep = ".";
  } else if (profile === "US") {
    thou = ",";
    decSep = ".";
  }
  const intFormatted = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, thou);
  return decPart !== undefined ? `${intFormatted}${decSep}${decPart}` : intFormatted;
}

export function formatLocalEuro(val, profile = getNumberFormat()) {
  if (val === null || val === undefined || val === "") return "--";
  const num = Number(val);
  if (!Number.isFinite(num)) return "--";
  return `${formatLocalNumber(num, 2, profile)} €`;
}

export function parseLocalNumber(raw) {
  if (typeof raw === "number") return Number.isFinite(raw) ? raw : 0;
  let s = String(raw ?? "").trim().replace(/[€\s']/g, "");
  if (!s) return 0;
  if (s.includes(",") && s.includes(".")) {
    if (s.lastIndexOf(",") > s.lastIndexOf(".")) {
      s = s.replace(/\./g, "").replace(",", ".");
    } else {
      s = s.replace(/,/g, "");
    }
  } else if ((s.match(/,/g) || []).length > 1) {
    s = s.replace(/,/g, "");
  } else if ((s.match(/\./g) || []).length > 1) {
    s = s.replace(/\./g, "");
  } else if (s.includes(",")) {
    s = s.replace(",", ".");
  }
  const n = Number(s);
  return Number.isFinite(n) ? n : 0;
}

export function roundHalfUp(val, decimals = 2) {
  const num = Number(val);
  if (!Number.isFinite(num)) return 0;
  const dec = Math.max(0, Math.floor(decimals));
  const sign = num < 0 ? -1 : 1;
  const shifted = Number(`${Math.abs(num)}e${dec}`);
  const rounded = Number.isFinite(shifted) ? Math.floor(shifted + 0.5) : Math.abs(num);
  const res = Number(`${rounded}e-${dec}`);
  return res === 0 ? 0 : sign * res;
}
