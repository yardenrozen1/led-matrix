// Setup: panels (with undo), city, language, appearance, opening from another phone, and the advanced settings.
import { errorText, getLang, setLang, t } from "./i18n.js";
import { pref, setPref, applyTheme } from "./prefs.js";
import { api, flush, loadSettings, on, save, store, toast } from "./store.js";
import { TIMEZONES } from "./timezones.js";
import { el } from "./ui.js";

const PANEL_SIZES = [16, 32, 64, 128];
let root, undoVisible = false, advancedOpen = false;

export function mount(node) {
  root = node;
  on("settings", render);
  on("status", () => {  // the address arrives with the first status
    const line = root.querySelector(".address");
    if (line && store.status.address) line.textContent = store.status.address;
    const noKey = root.querySelector(".no-key");
    if (noKey) noKey.hidden = store.status.audd_key !== false;
  });
  on("changed", () => { undoVisible = false; const b = root.querySelector(".undo"); if (b) b.hidden = true; });
  render();
}

const field = (label, input) => el("label", { className: "field" }, el("span", { textContent: label }), input);

function choice(name, options, value, onPick) {
  const group = el("div", { className: "seg", role: "radiogroup" });
  group.setAttribute("aria-label", name);
  for (const [key, label] of options) {
    const b = el("button", { type: "button", textContent: label });
    b.setAttribute("aria-pressed", String(key === value));
    b.onclick = () => { onPick(key); group.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); };
    group.append(b);
  }
  return group;
}

function render() {
  if (!root || !store.settings) return;
  const s = store.settings;

  // panels
  const select = (value) => el("select", {}, ...PANEL_SIZES.map((n) => el("option", { value: n, textContent: n, selected: n === value })));
  const pw = select(s.panels.panel_w), ph = select(s.panels.panel_h);
  const count = (value) => el("input", { type: "number", min: 1, max: 16, value, inputMode: "numeric" });
  const cols = count(s.panels.cols), rows = count(s.panels.rows);
  const undo = el("button", { type: "button", className: "btn undo", textContent: t("setup.undo"), hidden: !undoVisible });
  const apply = el("button", { type: "button", className: "btn primary", textContent: t("setup.savePanels") });
  apply.onclick = async () => {
    await flush();
    try {
      await api("POST", "/api/panels", { panel_w: +pw.value, panel_h: +ph.value, cols: +cols.value, rows: +rows.value });
      await loadSettings();
      undoVisible = true;
      root.querySelector(".undo").hidden = false;
      toast(t("setup.panelsSaved"));
    } catch (errors) { toast(errors.map(errorText).join(" "), true); }
  };
  undo.onclick = async () => {
    await flush();
    try {
      await api("POST", "/api/undo");
      undoVisible = false;
      await loadSettings();
      toast(t("setup.undone"));
    } catch (errors) { toast(errors.map(errorText).join(" "), true); }
  };
  const panels = el("div", { className: "plate" }, el("h2", { textContent: t("setup.panels") }),
    el("p", { className: "hint", textContent: t("setup.panels.hint") }),
    el("div", { className: "grid2" }, field(t("setup.panelW"), pw), field(t("setup.panelH"), ph), field(t("setup.cols"), cols), field(t("setup.rows"), rows)),
    el("div", { className: "row" }, apply, undo));

  // city: search by name, pick a result
  const current = el("p", { className: s.city.name ? "current" : "hint", dir: "auto", textContent: s.city.name || t("setup.noCity") });
  const query = el("input", { type: "search", dir: "auto", placeholder: t("setup.citySearch.placeholder"), enterKeyHint: "search" });
  const results = el("div", { className: "results" });
  const search = el("button", { type: "button", className: "btn", textContent: t("setup.citySearch") });
  search.onclick = async () => {
    if (!query.value.trim()) return;
    search.disabled = true;
    try {
      const found = await api("GET", "/api/geocode?q=" + encodeURIComponent(query.value.trim()));
      results.replaceChildren(...(found.length ? found.map((c) => el("button", { type: "button", className: "chip", dir: "auto",
        textContent: [c.name, c.region, c.country].filter(Boolean).join(", "), onclick: () => {
          s.city = { name: c.name, lat: c.lat, lon: c.lon };
          save();
          toast(t("setup.citySaved"));
          render();
        } })) : [el("p", { className: "hint", textContent: t("setup.noCityFound") })]));
    } catch (errors) { toast(errors.map(errorText).join(" "), true); }
    search.disabled = false;
  };
  query.onkeydown = (e) => { if (e.key === "Enter") search.click(); };
  const city = el("div", { className: "plate" }, el("h2", { textContent: t("setup.city") }), current,
    el("div", { className: "search-row" }, query, search), results);

  // time zone of the board's own backup clock
  const known = TIMEZONES.find(([name, posix]) => name === s.timezone.name && posix === s.timezone.posix);
  const zone = el("select", {}, ...TIMEZONES.map(([name]) => el("option", { value: name, textContent: name.replace(/_/g, " ") })),
    el("option", { value: "", textContent: t("setup.tzCustom") }));
  zone.value = known ? known[0] : "";
  const custom = el("input", { dir: "ltr", value: s.timezone.posix, spellcheck: false });
  const customField = field(t("setup.tzPosix"), custom);
  customField.hidden = !!known;
  zone.onchange = () => {
    const picked = TIMEZONES.find(([name]) => name === zone.value);
    customField.hidden = !!picked;
    if (picked) { s.timezone = { name: picked[0], posix: picked[1] }; custom.value = picked[1]; save(); }
    else custom.focus();  // "Other": the zone in use stays until a new one is typed
  };
  custom.onchange = () => { s.timezone = { name: "custom", posix: custom.value.trim() }; save(); };
  const tz = el("div", { className: "plate" }, el("h2", { textContent: t("setup.tz") }),
    el("p", { className: "hint", textContent: t("setup.tz.hint") }), field(t("setup.tz"), zone), customField);

  // language and appearance (this browser only)
  const look = el("div", { className: "plate" },
    el("h2", { textContent: t("setup.language") }),
    choice(t("setup.language"), [["en", "English"], ["he", "עברית"]], getLang(), (code) => setLang(code)),
    el("h2", { textContent: t("setup.theme") }),
    choice(t("setup.theme"), [["auto", t("theme.auto")], ["light", t("theme.light")], ["dark", t("theme.dark")]], pref("theme") || "auto",
      (theme) => { setPref("theme", theme); applyTheme(theme); }));

  // another phone
  const address = el("p", { className: "address", dir: "ltr", textContent: store.status.address || "" });
  const qr = el("img", { className: "qr", src: "/api/qr.svg", width: 180, height: 180, alt: store.status.address || "QR" });
  const open = el("div", { className: "plate" }, el("h2", { textContent: t("setup.open") }), address, qr);

  // advanced
  const after = choice(t("setup.afterMusic"), [["previous", t("afterMusic.previous")], ["auto", t("afterMusic.auto")]], s.after_music,
    (value) => { s.after_music = value; save(); });
  after.classList.add("stack");
  const recognition = choice(t("setup.recognition"), [["shazam_audd", t("recognition.shazam_audd")], ["shazam", t("recognition.shazam")],
    ["audd", t("recognition.audd")]], s.recognition, (value) => { s.recognition = value; save(); });
  recognition.classList.add("stack");
  const noKey = el("p", { className: "hint no-key", textContent: t("recognition.noKey"), hidden: store.status.audd_key !== false });
  const lat = el("input", { type: "number", step: "0.0001", value: s.city.lat, inputMode: "decimal" });
  const lon = el("input", { type: "number", step: "0.0001", value: s.city.lon, inputMode: "decimal" });
  const saveCoords = el("button", { type: "button", className: "btn", textContent: t("setup.saveCity"), onclick: () => {
    s.city = { name: s.city.name || "Custom", lat: parseFloat(lat.value), lon: parseFloat(lon.value) };
    save();
    toast(t("setup.citySaved"));
  } });
  const pinInput = el("input", { type: "password", inputMode: "numeric", autocomplete: "new-password", maxLength: 8, dir: "ltr" });
  const changePin = async (value) => {
    await flush();  // a waiting save goes first, or it would carry the revision from before the PIN change
    try {
      const reply = await api("POST", "/api/pin", { pin: value });
      store.settings.revision = reply.revision;
      setPref("pin", value || "");
      toast(t(value ? "pin.saved" : "pin.removed"));
      store.status.pin = !!value;
      render();
    } catch (errors) { toast(errors.map(errorText).join(" "), true); }
  };
  const setPin = el("button", { type: "button", className: "btn", textContent: store.status.pin ? t("pin.change") : t("pin.set"),
    onclick: () => changePin(pinInput.value) });
  const removePin = el("button", { type: "button", className: "btn danger", textContent: t("pin.remove"), hidden: !store.status.pin,
    onclick: () => changePin(null) });
  const advanced = el("details", { className: "plate", open: advancedOpen, ontoggle: () => { advancedOpen = advanced.open; } },
    el("summary", { textContent: t("setup.advanced") }),
    el("p", { className: "label", textContent: t("setup.afterMusic") }), after,
    el("h2", { textContent: t("setup.recognition") }), el("p", { className: "hint", textContent: t("recognition.hint") }), recognition, noKey,
    el("h2", { textContent: t("pin.title") }), el("p", { className: "hint", textContent: t("pin.hint") }),
    field(t("pin.label"), pinInput), el("div", { className: "row" }, setPin, removePin),
    el("h2", { textContent: t("setup.coords") }),
    el("div", { className: "grid2" }, field(t("setup.lat"), lat), field(t("setup.lon"), lon)), el("div", { className: "row" }, saveCoords));

  root.replaceChildren(panels, city, tz, look, open, advanced);
}

export function show() { render(); }
export function hide() {}
