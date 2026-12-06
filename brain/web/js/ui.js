// Small building blocks shared by the screens.
import { ICONS } from "./icons.js";
import { t } from "./i18n.js";

export const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  for (const child of children) if (child != null) node.append(child);
  return node;
};

export const toPct = (v255) => Math.round(v255 / 2.55);
export const fromPct = (pct) => Math.max(0, Math.min(255, Math.round(pct * 2.55)));

/** Brightness: a large typed percentage between − and + (1% steps), with a slider under it.
 *  onChange(value0to255) is called on every change; set(value0to255) shows a value without calling it. */
export function brightnessControl(onChange) {
  const minus = el("button", { type: "button", className: "btn step", innerHTML: ICONS.minus });
  const plus = el("button", { type: "button", className: "btn step", innerHTML: ICONS.plus });
  const number = el("input", { type: "number", min: 0, max: 100, step: 1, inputMode: "numeric", className: "bright-num" });
  const range = el("input", { type: "range", min: 0, max: 100, step: 1 });
  const readout = el("label", { className: "bright-readout", dir: "ltr" }, number, el("span", { textContent: "%" }));
  const root = el("div", { className: "bright" }, el("div", { className: "bright-row" }, minus, readout, plus), range);
  let pct = 0;

  const show = (value) => {
    pct = value; number.value = value; range.value = value;
    number.style.width = String(value).length + 0.15 + "ch";  // the % sits right after the digits
    range.style.setProperty("--fill", value + "%");
  };
  const commit = (value) => {
    const next = Math.max(0, Math.min(100, Math.round(Number(value) || 0)));
    show(next);
    onChange(fromPct(next));
  };
  minus.onclick = () => commit(pct - 1);
  plus.onclick = () => commit(pct + 1);
  range.oninput = () => commit(range.value);
  number.onchange = () => commit(number.value);
  number.onkeydown = (e) => { if (e.key === "Enter") number.blur(); };

  const label = () => {
    minus.setAttribute("aria-label", t("brightness.down"));
    plus.setAttribute("aria-label", t("brightness.up"));
    number.setAttribute("aria-label", t("brightness"));
    range.setAttribute("aria-label", t("brightness"));
  };
  label();
  return {
    el: root,
    set: (v255) => { if (!root.contains(document.activeElement) || document.activeElement === range) show(toPct(v255)); },
    relabel: label,
  };
}

/** An on/off switch with its label. */
export function switchRow(onChange) {
  const input = el("input", { type: "checkbox", role: "switch" });
  const text = el("span", { className: "switch-text" });
  const hint = el("p", { className: "hint" });
  input.onchange = () => onChange(input.checked);
  const row = el("label", { className: "row switch-row" }, el("span", {}, text, hint), el("span", { className: "switch" }, input, el("span")));
  return { el: row, input, text, hint };
}

/** A labelled slider with its number, for percentages (party strength, speed, flash). onChange gets the number. */
export function percentSlider(label, value, onChange, min = 0, max = 100) {
  const out = el("output", { className: "pct-out", dir: "ltr", textContent: value + "%" });
  const range = el("input", { type: "range", min, max, step: 1, value });
  range.setAttribute("aria-label", label);
  range.oninput = () => { out.textContent = range.value + "%"; onChange(Number(range.value)); };
  const root = el("label", { className: "field" }, el("span", { className: "pct-head" }, el("span", { textContent: label }), out), range);
  return { el: root, set: (v) => { if (document.activeElement !== range) { range.value = v; out.textContent = v + "%"; } } };
}
