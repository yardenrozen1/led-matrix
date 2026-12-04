// Settings and live status shared by the three screens, and the one way to talk to the brain.
import { errorText, t } from "./i18n.js";
import { pref, setPref } from "./prefs.js";

export const store = { settings: null, status: {} };
const listeners = {};
let saveTimer = null;

export const on = (event, fn) => (listeners[event] ||= []).push(fn);
export const emit = (event) => (listeners[event] || []).forEach((fn) => fn());

/** Calls the brain; throws the list of {code, ...} errors it answers with.
 *  When the brain asks for the PIN, asks for it once, remembers it in this browser and tries again. */
export async function api(method, path, body, askedPin = false) {
  let reply;
  try {
    reply = await fetch(path, { method, body: body === undefined ? undefined : JSON.stringify(body),
      headers: { "Content-Type": "application/json", "X-Pin": pref("pin") || "" } });
  } catch {
    throw [{ code: "server" }];
  }
  const data = await reply.json().catch(() => ({}));
  if (reply.status === 401) {
    setPref("pin", "");  // wrong or missing: never keep a PIN the brain refused
    const pin = askedPin ? null : window.prompt(t("pin.ask"));
    if (pin) {
      setPref("pin", pin.trim());
      return api(method, path, body, true);
    }
  }
  if (!reply.ok) throw (data.detail && data.detail.errors) || [{ code: "server" }];
  return data;
}

export async function loadSettings() {
  store.settings = await api("GET", "/api/settings");
  emit("settings");
}

/** Saves the whole settings 400 ms after the last change; a refusal is shown and the saved settings come back. */
export function save() {
  clearTimeout(saveTimer);
  emit("changed");
  saveTimer = setTimeout(sendNow, 400);
}

let inFlight = Promise.resolve();

// One save at a time: each carries the revision the previous one got back, or the next would look stale.
function sendNow() {
  saveTimer = null;
  inFlight = inFlight.then(send);
  return inFlight;
}

async function send() {
  try {
    const reply = await api("PUT", "/api/settings", store.settings);
    store.settings.revision = reply.revision;
    emit("saved");
  } catch (errors) {  // refused, or another phone changed the settings first ("stale"): show why and take the saved ones
    toast(errors.map(errorText).join(" "), true);
    await loadSettings();
  }
}

/** Sends a waiting save now, so an action that changes settings on the server starts from them. */
export async function flush() {
  if (saveTimer) { clearTimeout(saveTimer); await sendNow(); }
}

let toastTimer = null;
export function toast(text, bad = false) {
  const box = document.getElementById("toast");
  box.textContent = text;
  box.classList.toggle("bad", bad);
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidden = true; }, bad ? 6000 : 2500);
}

export const mode = (id) => store.settings.modes.find((m) => m.id === id);
export const boardSize = () => {
  const p = store.settings.panels;
  return { w: p.panel_w * p.cols, h: p.panel_h * p.rows };
};
