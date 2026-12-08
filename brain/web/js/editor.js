// Editor: lay out each mode's widgets on a pixel canvas, and set the mode's name, hours and brightness.
import { ICONS } from "./icons.js";
import { t } from "./i18n.js";
import { boardSize, mode, on, save, store } from "./store.js";
import { brightnessControl, el, percentSlider, switchRow } from "./ui.js";

const TYPES = ["clock", "date", "weather", "stock", "cover", "title", "artist", "lyrics", "text", "lights"];
// widget fonts: the board's pixel fonts, or Windows fonts (the brain falls back to the pixel ones where they are missing)
const FONTS = ["pixel", "pixel_tight", "arial", "arial_bold", "tahoma", "tahoma_bold", "gisha_bold", "david_bold"];
const LIGHT_STYLES = ["flash", "colors", "ripple", "chase", "split", "spectrum", "wave", "fire", "sparkles", "rainbow", "pulse"];
const DEFAULT_COLORS = { clock: "#ffffff", date: "#00a0ff", weather: "#ffd250", stock: "#ffffff", title: "#ffffff", artist: "#78b4ff", lyrics: "#ffd250", text: "#ffffff" };
const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
const newId = (prefix) => prefix + "-" + Math.random().toString(36).slice(2, 7);

let root, visible = false, previewBusy = false, current = "normal", selected = null, zoom = 0;
const parts = {};

export function mount(node) {
  root = node;
  parts.tabs = el("div", { className: "seg wrap" });
  parts.stage = el("div", { className: "stage", dir: "ltr" });
  parts.preview = el("img", { className: "stage-img", alt: "" });
  parts.lines = el("div", { className: "stage-layer" });
  parts.boxes = el("div", { className: "stage-layer" });
  parts.stage.append(parts.preview, parts.lines, parts.boxes);
  parts.caption = el("p", { className: "hint stage-caption" });
  parts.zoomOut = el("button", { type: "button", className: "btn step", innerHTML: ICONS.minus, onclick: () => setZoom(zoom - 1) });
  parts.zoomIn = el("button", { type: "button", className: "btn step", innerHTML: ICONS.plus, onclick: () => setZoom(zoom + 1) });
  parts.zoomLabel = el("span", { className: "zoom-label" });
  parts.hint = el("p", { className: "hint" });
  parts.list = el("div", { className: "tray" });  // every widget by name: picks one hidden under another
  parts.tray = el("div", { className: "tray" });
  parts.selected = el("div", { className: "plate" });
  parts.settings = el("div", { className: "plate" });
  parts.modesTitle = el("h2");
  parts.addMenu = el("div", { className: "seg stack", hidden: true });
  parts.addTitle = el("h2");

  root.append(
    el("div", { className: "plate" }, parts.modesTitle, parts.tabs, parts.addMenu),
    el("div", { className: "plate" },
      el("div", { className: "stage-frame" }, parts.stage),
      parts.caption,
      el("div", { className: "row" }, el("div", { className: "zoom" }, parts.zoomOut, parts.zoomLabel, parts.zoomIn), parts.hint),
      parts.list),
    el("div", { className: "plate" }, parts.addTitle, parts.tray),
    parts.selected,
    parts.settings,
  );
  on("settings", render);
  on("status", renderPreviewCaption);
  window.addEventListener("resize", () => { zoom = 0; if (visible) renderStage(); });
}

const currentMode = () => mode(current) || store.settings.modes[0];
const widget = () => currentMode().widgets.find((w) => w.id === selected);

function render() {
  if (!root || !store.settings) return;
  if (!mode(current)) current = store.settings.modes[0].id;
  if (!widget()) selected = null;
  renderTabs();
  renderStage();
  renderTray();
  renderSelected();
  renderSettings();
  renderPreviewCaption();
}

function renderTabs() {
  parts.modesTitle.textContent = t("editor.modes");
  const add = el("button", { type: "button", innerHTML: ICONS.plus, onclick: () => { parts.addMenu.hidden = !parts.addMenu.hidden; } });
  parts.addMenu.replaceChildren(...["empty", "partySong", "partyLights"].map((kind) =>
    el("button", { type: "button", textContent: t("editor.add." + kind), onclick: () => { parts.addMenu.hidden = true; addMode(kind); } })));
  add.setAttribute("aria-label", t("editor.addMode"));
  parts.tabs.replaceChildren(...store.settings.modes.map((m) => {
    const b = el("button", { type: "button" }, el("span", { textContent: m.name }));
    b.setAttribute("aria-pressed", String(m.id === current));
    b.onclick = () => { current = m.id; selected = null; render(); };
    return b;
  }), add);
}

function fitZoom() {
  const width = parts.stage.parentElement.clientWidth - 2;
  return Math.max(1, Math.floor(width / boardSize().w));
}

function setZoom(value) { zoom = clamp(value, 1, 16); renderStage(); }

function renderStage() {
  const { w, h } = boardSize();
  if (!zoom) zoom = fitZoom();
  Object.assign(parts.stage.style, { width: w * zoom + "px", height: h * zoom + "px" });
  parts.zoomLabel.textContent = "×" + zoom;
  parts.zoomOut.setAttribute("aria-label", t("editor.zoomOut"));
  parts.zoomIn.setAttribute("aria-label", t("editor.zoomIn"));
  parts.hint.textContent = t("editor.hint");
  const p = store.settings.panels;
  const line = (cls, prop, at) => { const d = el("div", { className: "panel-line " + cls }); d.style[prop] = at + "px"; return d; };
  parts.lines.replaceChildren(
    ...Array.from({ length: p.cols - 1 }, (_, i) => line("v", "left", (i + 1) * p.panel_w * zoom)),
    ...Array.from({ length: p.rows - 1 }, (_, i) => line("h", "top", (i + 1) * p.panel_h * zoom)));
  parts.boxes.replaceChildren(...currentMode().widgets.map((wd) => {
    const box = el("div", { className: "box" + (wd.id === selected ? " sel" : "") },
      el("span", { className: "box-name", textContent: t("widget." + wd.type) }), el("span", { className: "handle" }));
    Object.assign(box.style, { left: wd.x * zoom + "px", top: wd.y * zoom + "px", width: wd.w * zoom + "px", height: wd.h * zoom + "px" });
    box.addEventListener("pointerdown", (e) => startDrag(e, wd, e.target.classList.contains("handle")));
    return box;
  }));
  parts.list.replaceChildren(...currentMode().widgets.map((wd) => {
    const b = el("button", { type: "button", className: "chip", textContent: t("widget." + wd.type),
      onclick: () => { selected = wd.id; renderStage(); renderSelected(); } });
    b.setAttribute("aria-pressed", String(wd.id === selected));
    return b;
  }));
}

/** at moved so that its start, middle or end lands on the nearest target within near; else at unchanged. */
function snap(at, size, targets, near) {
  let best = null;
  for (const t of targets) for (const edge of [at, at + size / 2, at + size]) if (Math.abs(t - edge) <= near && (best === null || Math.abs(t - edge) < Math.abs(best))) best = t - edge;
  return Math.round(at + (best ?? 0));
}

// Drag moves a widget; dragging its corner resizes it. Whole board pixels, always inside the board.
function startDrag(e, wd, resize) {
  e.preventDefault();
  if (selected !== wd.id) { selected = wd.id; renderStage(); renderSelected(); }
  const start = { x: e.clientX, y: e.clientY, wx: wd.x, wy: wd.y, ww: wd.w, wh: wd.h };
  const { w: bw, h: bh } = boardSize();
  // snap: edges and middles jump to the board's sides and middle, each panel's sides and middle, and the other widgets'
  // edges and middles, when within about 8 screen pixels
  const p = store.settings.panels, others = currentMode().widgets.filter((o) => o !== wd), near = Math.max(1, Math.round(8 / zoom));
  const xs = [0, bw, ...Array.from({ length: p.cols }, (_, i) => [i * p.panel_w, (i + 0.5) * p.panel_w]).flat(), ...others.flatMap((o) => [o.x, o.x + o.w / 2, o.x + o.w])];
  const ys = [0, bh, ...Array.from({ length: p.rows }, (_, i) => [i * p.panel_h, (i + 0.5) * p.panel_h]).flat(), ...others.flatMap((o) => [o.y, o.y + o.h / 2, o.y + o.h])];
  xs.push(bw / 2); ys.push(bh / 2);
  const move = (ev) => {
    const dx = Math.round((ev.clientX - start.x) / zoom), dy = Math.round((ev.clientY - start.y) / zoom);
    if (resize) {
      wd.w = clamp(snap(start.wx + start.ww + dx, 0, xs, near) - wd.x, 4, bw - wd.x);
      wd.h = clamp(snap(start.wy + start.wh + dy, 0, ys, near) - wd.y, 4, bh - wd.y);
    } else {
      wd.x = clamp(snap(start.wx + dx, wd.w, xs, near), 0, bw - wd.w);
      wd.y = clamp(snap(start.wy + dy, wd.h, ys, near), 0, bh - wd.h);
    }
    renderStage();
    renderNumbers();
  };
  const up = () => {
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", up);
    window.removeEventListener("pointercancel", up);
    save();
  };
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", up);
  window.addEventListener("pointercancel", up);
}

function renderTray() {
  parts.addTitle.textContent = t("editor.add");
  parts.tray.replaceChildren(...TYPES.map((type) => {
    const b = el("button", { type: "button", className: "chip", onclick: () => addWidget(type) }, el("span", { innerHTML: ICONS.plus, className: "icon" }), el("span", { textContent: t("widget." + type) }));
    b.title = t("widget." + type + ".note");
    return b;
  }));
}

const numberInputs = {};
function renderNumbers() {
  const wd = widget();
  if (wd) for (const k of ["x", "y", "w", "h"]) if (numberInputs[k] && document.activeElement !== numberInputs[k]) numberInputs[k].value = wd[k];
}

function field(label, input) { return el("label", { className: "field" }, el("span", { textContent: label }), input); }

function renderSelected() {
  const wd = widget();
  parts.selected.hidden = !wd;
  if (!wd) return;
  const { w: bw, h: bh } = boardSize();
  const nums = ["x", "y", "w", "h"].map((k) => {
    const input = el("input", { type: "number", inputMode: "numeric", value: wd[k] });
    input.onchange = () => {
      const v = parseInt(input.value, 10) || 0;
      if (k === "w") wd.w = clamp(v, 4, bw - wd.x);
      if (k === "h") wd.h = clamp(v, 4, bh - wd.y);
      if (k === "x") wd.x = clamp(v, 0, bw - wd.w);
      if (k === "y") wd.y = clamp(v, 0, bh - wd.h);
      input.value = wd[k];
      renderStage();
      save();
    };
    numberInputs[k] = input;
    return field(k === "w" ? "W" : k === "h" ? "H" : k.toUpperCase(), input);
  });
  const options = [];
  const color = (label, key, fallback) => {
    const auto = wd.options[key] === "auto";
    const input = el("input", { type: "color", value: auto ? fallback : wd.options[key] || fallback, disabled: auto });
    input.oninput = () => { wd.options[key] = input.value; save(); };
    options.push(field(label, input));
    if (!["title", "artist", "lyrics"].includes(wd.type)) return;
    const row = switchRow((checked) => {  // the colour comes from the playing song's album cover
      wd.options[key] = checked ? "auto" : input.value;
      input.disabled = checked;
      save();
    });
    row.text.textContent = t("editor.autoColor");
    row.input.checked = auto;
    options.push(row.el);
  };
  const check = (label, key, rerender) => {
    const row = switchRow((checked) => { wd.options[key] = checked; save(); if (rerender) renderSelected(); });
    row.text.textContent = label;
    row.input.checked = !!wd.options[key];
    options.push(row.el);
  };
  if (wd.type in DEFAULT_COLORS) color(t(wd.type === "stock" ? "editor.symbolColor" : wd.type === "title" ? "editor.titleColor" : "editor.color"), "color", DEFAULT_COLORS[wd.type]);
  if (wd.type === "title") check(t("editor.withArtist"), "with_artist", true);
  if (wd.type === "title" && wd.options.with_artist) color(t("editor.artistColor"), "artist_color", DEFAULT_COLORS.artist);
  if (wd.type === "lyrics") {  // how the sung part of the line is shown
    const style = el("select", {}, ...["apple", "karaoke", "plain"].map((s) =>
      el("option", { value: s, textContent: t("lyricStyle." + s), selected: (wd.options.style || "apple") === s })));
    style.onchange = () => { wd.options.style = style.value; save(); renderSelected(); };
    options.push(field(t("editor.lyricStyle"), style));
    if (wd.options.style === "karaoke") color(t("editor.sungColor"), "sung_color", "#50c8ff");
    if (wd.options.style !== "plain") {
      options.push(percentSlider(t("editor.fillSpeed"), wd.options.fill_speed ?? 50, (v) => { wd.options.fill_speed = v; save(); }).el,
        el("p", { className: "hint", textContent: t("editor.fillSpeed.hint") }));
    }
  }
  if (wd.type === "text") {
    const input = el("textarea", { value: wd.options.text || "", dir: "auto", rows: 2, maxLength: 200 });
    input.oninput = () => { wd.options.text = input.value; save(); };
    options.push(field(t("editor.text"), input));
  }
  if (wd.type in DEFAULT_COLORS) {
    const font = el("select", {}, ...FONTS.map((f) => el("option", { value: f, textContent: t("font." + f), selected: (wd.options.font || "pixel") === f })));
    font.onchange = () => { wd.options.font = font.value; save(); };
    options.push(field(t("editor.font"), font));
  }
  if (wd.type === "lights") {
    const select = (label, key, values, fallback, prefix) => {
      const s = el("select", {}, ...values.map((v) => el("option", { value: v, textContent: t(prefix + v), selected: (wd.options[key] || fallback) === v })));
      s.onchange = () => { wd.options[key] = s.value; if (key === "colors" && s.value === "custom") Object.assign(wd.options, { from: wd.options.from || "#ff0080", to: wd.options.to || "#00c8ff" }); save(); renderSelected(); };
      options.push(field(label, s));
    };
    select(t("lights.style"), "style", LIGHT_STYLES, "flash", "lights.style.");
    select(t("lights.colors"), "colors", ["cover", "rainbow", "custom"], "cover", "lights.colors.");
    if (wd.options.colors === "custom") {
      const pick = (label, key) => {
        const input = el("input", { type: "color", value: wd.options[key] });
        input.oninput = () => { wd.options[key] = input.value; save(); };
        return field(label, input);
      };
      options.push(el("div", { className: "grid2" }, pick(t("lights.from"), "from"), pick(t("lights.to"), "to")));
    }
    options.push(percentSlider(t("lights.speed"), wd.options.speed ?? 100, (v) => { wd.options.speed = v; save(); }, 25, 200).el);
    options.push(percentSlider(t("lights.strength"), wd.options.strength ?? 70, (v) => { wd.options.strength = v; save(); }).el);
    check(t("lights.mirror"), "mirror");
  }
  if (wd.type === "clock") check(t("editor.seconds"), "seconds");
  if (wd.type === "stock") {
    const input = el("input", { value: wd.options.symbol || "", dir: "ltr", autocapitalize: "characters", spellcheck: false });
    input.onchange = () => { wd.options.symbol = input.value.trim().toUpperCase(); input.value = wd.options.symbol; save(); };
    options.push(field(t("editor.symbol"), input));
  }
  const del = el("button", { type: "button", className: "btn danger", onclick: () => {
    currentMode().widgets = currentMode().widgets.filter((w) => w.id !== selected);
    selected = null;
    render();
    save();
  } }, el("span", { innerHTML: ICONS.trash, className: "icon" }), el("span", { textContent: t("editor.delete") }));
  parts.selected.replaceChildren(el("h2", { textContent: t("editor.selected") + " · " + t("widget." + wd.type) }),
    el("p", { className: "hint", textContent: t("widget." + wd.type + ".note") }),
    el("div", { className: "grid4" }, ...nums), ...options, el("div", { className: "row" }, del));
}

function renderSettings() {
  const m = currentMode();
  const fixed = m.kind === "normal" || m.kind === "music";
  const name = el("input", { value: m.name, dir: "auto" });
  name.onchange = () => { m.name = name.value.trim() || t("editor.newMode"); renderTabs(); save(); };
  const items = [el("h2", { textContent: t("editor.modeSettings") }), field(t("editor.name"), name)];
  if (fixed) {
    items.push(el("p", { className: "hint", textContent: t("editor.kind") + ": " + t("kind." + m.kind) }));
  } else {
    const kind = el("select", {}, ...["extra", "scheduled"].map((k) => el("option", { value: k, textContent: t("kind." + k), selected: m.kind === k })));
    kind.onchange = () => {
      m.kind = kind.value;
      if (m.kind === "scheduled") Object.assign(m, { start: m.start || "23:00", end: m.end || "07:00", days: m.days || [0, 1, 2, 3, 4, 5, 6] });
      renderSettings();
      save();
    };
    items.push(field(t("editor.kind"), kind));
  }
  if (m.kind === "scheduled") {
    const time = (key) => {
      const input = el("input", { type: "time", value: m[key] });
      input.onchange = () => { m[key] = input.value; save(); };
      return input;
    };
    const days = el("div", { className: "seg days", role: "group" }, ...t("days").map((d, i) => {
      const b = el("button", { type: "button", textContent: d });
      b.setAttribute("aria-pressed", String((m.days || []).includes(i)));
      b.onclick = () => {
        m.days = (m.days || []).includes(i) ? m.days.filter((x) => x !== i) : [...(m.days || []), i].sort();
        renderSettings();
        save();
      };
      return b;
    }));
    days.setAttribute("aria-label", t("editor.days"));
    items.push(el("div", { className: "grid2" }, field(t("editor.from"), time("start")), field(t("editor.to"), time("end"))), days);
  }
  const bright = brightnessControl((value) => { m.brightness = value; save(); });
  bright.set(m.brightness);
  items.push(el("h2", { textContent: t("brightness") }), bright.el);
  if (m.kind !== "music") {
    const sw = switchRow((checked) => { m.music_interrupts = checked; save(); });
    sw.text.textContent = t("board.interrupts");
    sw.hint.textContent = t("board.interrupts.hint", { mode: m.name });
    sw.input.checked = m.music_interrupts !== false;
    items.push(sw.el);
  }
  const partyOn = switchRow((checked) => {
    if (checked) m.party = { flash: 40, pulse: 0, color_cycle: "off", text_beat: false };
    else delete m.party;
    renderSettings();
    save();
  });
  partyOn.text.textContent = t("party.title");
  partyOn.hint.textContent = t("party.hint");
  partyOn.input.checked = !!m.party;
  items.push(partyOn.el);
  if (m.party) {
    const p = m.party;
    items.push(percentSlider(t("party.flash"), p.flash ?? 40, (v) => { p.flash = v; save(); }).el,
      el("p", { className: "hint", textContent: t("party.flash.hint") }));
    const cycle = el("select", {}, ...["off", "slow", "beat"].map((v) => el("option", { value: v, textContent: t("party.cycle." + v), selected: (p.color_cycle || "off") === v })));
    cycle.onchange = () => { p.color_cycle = cycle.value; save(); };
    items.push(field(t("party.cycle"), cycle));
    items.push(percentSlider(t("party.pulse"), p.pulse ?? 0, (v) => { p.pulse = v; save(); }).el);
    const textBeat = switchRow((checked) => { p.text_beat = checked; save(); });
    textBeat.text.textContent = t("party.textBeat");
    textBeat.hint.textContent = t("party.textBeat.hint");
    textBeat.input.checked = !!p.text_beat;
    items.push(textBeat.el);
  }
  if (!fixed) {
    items.push(el("div", { className: "row" }, el("button", { type: "button", className: "btn danger", onclick: () => {
      if (!confirm(t("editor.confirmDelete", { mode: m.name }))) return;
      store.settings.modes = store.settings.modes.filter((x) => x.id !== m.id);
      current = store.settings.modes[0].id;
      render();
      save();
    } }, el("span", { innerHTML: ICONS.trash, className: "icon" }), el("span", { textContent: t("editor.deleteMode") }))));
  }
  parts.settings.replaceChildren(...items);
}

function addWidget(type) {
  const { w, h } = boardSize();
  const wd = { id: newId(type), type, x: 0, y: 0, w: Math.min(type === "cover" ? h : 40, w), h: Math.min(type === "cover" ? h : 16, h), options: {} };
  if (type === "lights") Object.assign(wd, { w, h, options: { style: "flash", colors: "rainbow" } });
  if (type === "stock") wd.options.symbol = "AAPL";
  if (type === "text") Object.assign(wd, { w: Math.min(64, w), options: { text: t("editor.textSample") } });
  currentMode().widgets.push(wd);
  selected = wd.id;
  render();
  save();
  parts.selected.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function addMode(template = "empty") {
  const m = { id: newId("mode"), name: t("editor.newMode"), kind: "extra", brightness: 60, music_interrupts: true, widgets: [] };
  const { w, h } = boardSize();
  if (template === "partySong") {  // the Music layout over a softly pulsing light show
    const music = store.settings.modes.find((x) => x.kind === "music") || { widgets: [] };
    Object.assign(m, { name: t("editor.add.partySong"), music_interrupts: false, party: { flash: 40, pulse: 0, color_cycle: "off", text_beat: true },
      widgets: [{ id: newId("lights"), type: "lights", x: 0, y: 0, w, h, options: { style: "flash", strength: 30, colors: "rainbow" } },
        ...music.widgets.map((x) => ({ ...JSON.parse(JSON.stringify(x)), id: newId(x.type) }))] });
  } else if (template === "partyLights") {
    Object.assign(m, { name: t("editor.add.partyLights"), music_interrupts: false, party: { flash: 30, pulse: 0, color_cycle: "slow", text_beat: false },
      widgets: [{ id: newId("lights"), type: "lights", x: 0, y: 0, w, h, options: { style: "flash", strength: 80, colors: "rainbow" } }] });
  }
  store.settings.modes.push(m);
  current = m.id;
  selected = null;
  render();
  save();
}

/** The live board when this mode is the one showing; otherwise this mode drawn with a sample song. */
const isLive = () => {
  const m = currentMode(), s = store.status;
  return m.id === s.mode && !(m.kind === "music" && !s.song);
};

function renderPreviewCaption() {
  if (!root || !store.settings) return;
  parts.caption.textContent = isLive() ? t("board.preview") : t("board.sample", { mode: currentMode().name });
}

function refreshPreview() {
  if (!visible) return;
  if (!previewBusy && !document.hidden) {
    previewBusy = true;
    const next = new Image();
    next.onload = () => { parts.preview.src = next.src; previewBusy = false; };
    next.onerror = () => { previewBusy = false; };
    next.src = (isLive() ? "/api/preview.png?" : "/api/sample.png?mode=" + encodeURIComponent(currentMode().id) + "&") + "scale=4&t=" + Date.now();
  }
  setTimeout(refreshPreview, 250);
}

export function show() { visible = true; zoom = 0; render(); refreshPreview(); }
export function hide() { visible = false; }
