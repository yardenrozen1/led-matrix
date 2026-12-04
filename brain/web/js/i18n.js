import { STRINGS } from "./strings.js";
import { pref, setPref } from "./prefs.js";

let lang = STRINGS[pref("lang")] ? pref("lang") : "en";
const listeners = [];

export const getLang = () => lang;

/** The text for key in the chosen language, with {name} filled from params. */
export function t(key, params = {}) {
  const text = STRINGS[lang][key] ?? STRINGS.en[key] ?? key;
  return typeof text === "string" ? text.replace(/\{(\w+)\}/g, (_, k) => params[k] ?? "") : text;
}

/** A server error {code, ...details} as a sentence in the chosen language. */
export function errorText(err) {
  const details = { ...(err || {}) };
  if (details.reason) {  // the board's own reason: translated when it is a known one, shown as is otherwise
    const known = t("reason." + details.reason);
    if (!known.startsWith("reason.")) details.reason = known;
  }
  return t("err." + (err && err.code ? err.code : "server"), details);
}

export function applyLang() {
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "he" ? "rtl" : "ltr";
  document.title = t("app");
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-label]").forEach((el) => el.setAttribute("aria-label", t(el.dataset.i18nLabel)));
}

export function setLang(code) {
  lang = STRINGS[code] ? code : "en";
  setPref("lang", lang);
  applyLang();
  listeners.forEach((fn) => fn());
}

export const onLang = (fn) => listeners.push(fn);
