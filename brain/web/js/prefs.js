// Per-browser preferences (language, appearance). Storage can be blocked: the site works without it.
export function pref(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

export function setPref(key, value) {
  try { localStorage.setItem(key, value); } catch { /* private window: keep it for this visit only */ }
}

export function applyTheme(theme = pref("theme") || "auto") {
  if (theme === "auto") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = theme;
}
