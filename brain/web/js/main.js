// Starts the site: language and appearance, the bottom tabs, and the brain's live status.
import { ICONS } from "./icons.js";
import { applyLang, errorText, onLang, t } from "./i18n.js";
import { applyTheme } from "./prefs.js";
import { api, emit, loadSettings, store, toast } from "./store.js";
import * as board from "./board.js";
import * as editor from "./editor.js";
import * as setup from "./setup.js";

const SCREENS = { board, editor, setup };
let current = null;

function route() {
  const name = SCREENS[location.hash.slice(1)] ? location.hash.slice(1) : "board";
  if (name === current) return;
  current = name;
  for (const [key, screen] of Object.entries(SCREENS)) {
    const el = document.getElementById("screen-" + key);
    el.hidden = key !== name;
    key === name ? screen.show() : screen.hide();
  }
  document.querySelectorAll(".tabs a").forEach((a) => {
    if (a.hash === "#" + name) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  window.scrollTo(0, 0);
}

function renderConnection() {
  const ok = store.status.board;
  document.getElementById("conn-lamp").className = "lamp " + (ok ? "on" : ok === false ? "bad" : "");
  document.getElementById("conn-text").textContent = ok === false ? t("conn.lost") : t("conn.ok");
}

async function pollStatus() {
  if (!document.hidden) {
    try { store.status = await api("GET", "/api/status"); }
    catch { store.status = { ...store.status, board: false }; }
    renderConnection();
    emit("status");
  }
  setTimeout(pollStatus, 2000);
}

async function start() {
  applyTheme();
  applyLang();
  document.querySelectorAll(".tabs a").forEach((a) => a.insertAdjacentHTML("afterbegin", ICONS[a.hash.slice(1)]));
  try { await loadSettings(); } catch (errors) { toast(errors.map(errorText).join(" "), true); return; }
  for (const [key, screen] of Object.entries(SCREENS)) screen.mount(document.getElementById("screen-" + key));
  onLang(() => { renderConnection(); emit("settings"); });
  window.addEventListener("hashchange", route);
  route();
  pollStatus();
}

start();
