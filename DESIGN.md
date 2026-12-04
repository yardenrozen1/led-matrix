---
name: LED Matrix
description: Phone control site for a DIY HUB75 LED matrix, built as the faceplate of a home hi-fi receiver.
colors:
  lamp: "#d9531e"
  lamp-ink: "#ffffff"
  lamp-soft: "#f6dccf"
  ground: "#d3d6d9"
  plate: "#e6e8ea"
  plate-hi: "#f3f4f5"
  rule: "#bfc3c7"
  ink: "#16181a"
  ink-2: "#4d5257"
  window: "#0b0c0d"
  grille: "#a9aeb3"
  ok: "#1f7a46"
  bad: "#b3261e"
  lamp-dark: "#e8642c"
  lamp-ink-dark: "#160a04"
  lamp-soft-dark: "#3a2218"
  ground-dark: "#17191b"
  plate-dark: "#222528"
  plate-hi-dark: "#2c3034"
  rule-dark: "#34383c"
  ink-dark: "#eceef0"
  ink-2-dark: "#aab0b6"
  window-dark: "#050606"
  grille-dark: "#3d4247"
  ok-dark: "#5cc28a"
  bad-dark: "#ff8a80"
typography:
  display:
    fontFamily: "Hanken Grotesk, Heebo, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif"
    fontSize: "56px"
    fontWeight: 700
    lineHeight: 1
    fontFeature: "tnum"
  headline:
    fontFamily: "Hanken Grotesk, Heebo, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif"
    fontSize: "28px"
    fontWeight: 600
    lineHeight: 1.2
    fontFeature: "tnum"
  title:
    fontFamily: "Hanken Grotesk, Heebo, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif"
    fontSize: "20px"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Hanken Grotesk, Heebo, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.45
    fontFeature: "tnum"
  label:
    fontFamily: "Hanken Grotesk, Heebo, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif"
    fontSize: "14px"
    fontWeight: 600
    lineHeight: 1.45
  caption:
    fontFamily: "Hanken Grotesk, Heebo, system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif"
    fontSize: "12px"
    fontWeight: 600
    letterSpacing: "0.02em"
rounded:
  inset: "3px"
  window: "4px"
  plate: "6px"
  pill: "15px"
spacing:
  sp-1: "4px"
  sp-2: "8px"
  sp-3: "12px"
  sp-4: "16px"
  sp-5: "24px"
  sp-6: "32px"
  tap: "48px"
components:
  button:
    backgroundColor: "{colors.plate-hi}"
    textColor: "{colors.ink}"
    rounded: "{rounded.plate}"
    padding: "0 16px"
    height: "48px"
  button-primary:
    backgroundColor: "{colors.lamp}"
    textColor: "{colors.lamp-ink}"
    rounded: "{rounded.plate}"
    padding: "0 16px"
    height: "48px"
  button-danger:
    backgroundColor: "transparent"
    textColor: "{colors.bad}"
    rounded: "{rounded.plate}"
    height: "48px"
  plate:
    backgroundColor: "{colors.plate}"
    rounded: "{rounded.plate}"
    padding: "16px"
  segment-track:
    backgroundColor: "{colors.ground}"
    rounded: "{rounded.plate}"
    padding: "3px"
  segment-active:
    backgroundColor: "{colors.plate-hi}"
    textColor: "{colors.ink}"
    rounded: "{rounded.window}"
    height: "44px"
  chip:
    backgroundColor: "{colors.plate-hi}"
    textColor: "{colors.ink}"
    rounded: "{rounded.plate}"
    padding: "0 12px 0 8px"
    height: "44px"
  field:
    backgroundColor: "{colors.plate-hi}"
    textColor: "{colors.ink}"
    rounded: "{rounded.plate}"
    padding: "0 12px"
    height: "48px"
  display-window:
    backgroundColor: "{colors.window}"
    rounded: "{rounded.window}"
    padding: "8px"
  tab-bar:
    backgroundColor: "{colors.plate}"
    textColor: "{colors.ink-2}"
    height: "64px"
  toast:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.ground}"
    rounded: "{rounded.plate}"
    padding: "12px 16px"
---

# Design System: LED Matrix

## Overview

**Creative North Star: "The Hi-Fi Faceplate"**

The site is the front panel of a home hi-fi receiver. The live board sits in the receiver's black display window, framed by a speaker-grille dot field whose pitch echoes the LED dots. Everything else is calm machined aluminium: flat plates stacked on a brushed ground, each with a 1px lit top edge. One orange lamp lights only for what is live: the active mode, the connection, the fill of the brightness fader, the switched-on toggle, the primary action.

Density is phone-first and one-handed. A single 720px column of plates, 12px apart, with a fixed tab bar at the bottom. Nothing competes with the display window; the board is the hero and the faceplate serves it. Dark mode is anodised graphite with the same structure and a slightly brighter lamp.

The world refuses the smart-home default (white cards with blue chips) and the three directions the owner rejected as "looks AI": the dark neon control-room dashboard, colourful glassmorphism gradients, and the retro neon terminal.

**Key Characteristics:**
- Cool brushed-aluminium greys, near-black ink, one orange lamp.
- One type family (Hanken Grotesk, Heebo for Hebrew), tabular numerals everywhere.
- Flat plates with a 1px inset top highlight and a 1-2px contact shadow; no glow, no glass.
- Square-ish corners: 6px outer, 4px nested, 3px innermost.
- Signature: the 7px speaker-grille dot field around the display window.
- Full RTL: every directional detail (switch thumb, fader fill, entrance clip) mirrors.

## Colors

Cool, low-chroma aluminium with exactly one warm hue reserved for live state.

### Primary
- **Receiver Lamp Orange** (`lamp`): the only colour with chroma. Active mode dot, connection lamp, selected widget outline and resize handle, fader fill, checked switch, primary button, text selection, focus underline on the brightness number. Dark mode lifts it to `lamp-dark` and inverts its ink to near-black (`lamp-ink-dark`).
- **Lamp Wash** (`lamp-soft`): a tinted plate for live-state notes printed over the grille (the "song is playing over this mode" tag). Never a large fill.

### Neutral
- **Brushed Ground** (`ground`): the page, and the recessed track of segmented controls and the fader.
- **Machined Plate** (`plate`): every container surface, the tab bar, the now-playing card.
- **Lit Edge** (`plate-hi`): the plate's top-edge highlight, and the raised face of buttons, chips, fields and the active segment.
- **Rule** (`rule`): 1px borders on controls, the tab bar's top rule, the unlit lamp and the switch track at rest.
- **Ink** (`ink`) and **Engraved Ink** (`ink-2`): primary text; secondary text, plate titles, hints, inactive tabs (7:1 on plate).
- **Display Window** (`window`): the black glass behind the live board and editor stage; also the empty cover tile.
- **Grille** (`grille`): the speaker-grille dots only.

### Status
- **Signal Green** (`ok`) and **Fault Red** (`bad`): status text, the disconnected lamp, error toasts, the danger button outline.

### Named Rules
**The One Lamp Rule.** Orange means "live" or "do it". If an element is neither the current state nor the primary action on its screen, it is not orange. Inactive mode dots use `rule` grey.

**The Window Is Black Rule.** Board imagery (preview, cover art, editor stage) always sits on `window`, never on a plate, so LED colours read as light on glass.

## Typography

**Display Font:** Hanken Grotesk (Heebo for Hebrew glyphs, then system-ui)
**Body Font:** the same stack
**Label/Mono Font:** none; numerals use `tabular-nums` from the same family.

**Open item:** both faces (weights 400-700) currently load from Google Fonts; self-hosting them under `brain/web/` is pending, so the site still depends on a third-party request on a home-network product.

**Character:** a single engineered grotesk, like the screened legend on audio gear. Hierarchy comes from size and weight, never from a second family.

### Hierarchy
- **Display** (700, 56px, 1): the brightness readout number only.
- **Headline** (600, 28px): the unit beside a display number (the "%"), in `ink-2`.
- **Title** (700, 20px, -0.01em): the product name in the top bar; 600 at 20px for the Setup address.
- **Body** (400, 16px, 1.45): running text, field values, now-playing title (700).
- **Label** (600, 14px): plate titles in `ink-2`, sentence case; also hints and artist lines at 400.
- **Caption** (600, 12px, 0.02em): tab bar labels only.

### Named Rules
**The Tabular Rule.** Numerals are tabular on every surface (set on `body`) so percents, times and zoom levels never jitter as they change.

**The Sentence Case Rule.** Plate titles are short sentence-case nouns ("Mode", "Brightness") in `ink-2`; no uppercase tracking labels above them.

## Layout

A single centred column, max 720px, 16px side padding; screens are a grid of plates with 12px gaps. Inside a plate, children stack at 12px. The spacing scale is 4 / 8 / 12 / 16 / 24 / 32px. Every interactive row is at least 48px (`tap`); segments and chips are 44px. Two- and four-column grids (12px / 8px gaps) hold paired fields and day pickers. The bottom tab bar is fixed, 64px tall plus the safe-area inset, and the body reserves 72px for it; toasts float 80px above the bottom. The brightness row is a three-column grid: 48px minus button, centred readout, 48px plus button, fader beneath. Desktop keeps the same column; nothing reflows into a dashboard grid.

## Elevation & Depth

Flat, machined. Depth is one plate step: a 1px inset top highlight in `plate-hi` plus a 1-2px contact shadow, the same token everywhere a surface is raised. The display window is the one recess: an inset shadow and a lit lower lip. Small physical parts (switch thumb, fader thumb) carry a tight 1-2px drop. The toast is the only floating layer.

### Shadow Vocabulary
- **Plate** (`box-shadow: 0 1px 0 var(--plate-hi) inset, 0 1px 2px rgba(20, 24, 28, .12)`; dark: `rgba(0, 0, 0, .4)`): plates, the faceplate, the active segment.
- **Window recess** (`box-shadow: 0 1px 0 var(--plate-hi), inset 0 2px 4px rgba(0, 0, 0, .6)`): the display window.
- **Part** (`box-shadow: 0 1px 2px rgba(0, 0, 0, .3)`): switch and fader thumbs.
- **Track recess** (`box-shadow: inset 0 1px 2px rgba(0, 0, 0, .25)`): the fader track.

### Named Rules
**The No Glow Rule.** Light never spreads. The lamp is a flat colour; nothing gets a coloured blur, bloom or backdrop-filter.

## Shapes

Square-ish, nested inward: 6px on plates, buttons, chips, fields and toasts; 4px on anything set inside a plate (display window, now-playing card, segment buttons, live-state tag); 3px on the innermost parts (cover art, fader thumb and track). Fully round only for lamps, the switch track (15px) and its thumb, and the resize handle. Borders are 1px `rule`, darkening to `ink-2` on hover. The grille is a 7px dot lattice (1.3px dots) painted on the faceplate.

## Components

### Buttons
Engraved, physical, quiet until pressed.
- **Shape:** 6px corners, 48px minimum height, 1px `rule` border.
- **Default:** `plate-hi` face, `ink` text at 600.
- **Primary:** lamp face, lamp-ink text; one per screen.
- **Danger:** transparent with a `bad` outline and text.
- **Hover / Active / Focus:** border goes to `ink-2`; press nudges down 1px; focus is a 2px `focus` outline at 2px offset. Disabled is 50% opacity.
- **Step:** square 48px variant holding a 22px drawn SVG glyph (minus, plus).

### Segmented control
The mode selector and every one-of-many choice. A `ground` track with 3px padding; segments are 44px, `ink-2` at 500. The pressed segment is raised (`plate-hi`, plate shadow, `ink` at 700) and its 8px lamp dot lights orange; unpressed dots stay `rule`. Scrolls horizontally rather than wrapping; a stacked variant left-aligns options vertically.

### Switch
52 x 30px pill. `rule` track at rest, lamp when checked; `plate-hi` thumb slides 22px (mirrored in RTL) over 150ms.

### Brightness fader
A 6px recessed track filled with lamp up to the value, and a 28 x 20px machined thumb with an engraved centre line. The fill direction follows reading direction.

### Chips (widget tray)
44px, 6px corners, `plate-hi` with a 1px `rule` border, a 18px `ink-2` SVG icon and a 600 name. Hover darkens the border.

### Cards / Containers (plates)
- **Corner Style:** 6px.
- **Background:** `plate`.
- **Shadow Strategy:** the Plate shadow.
- **Border:** none.
- **Internal Padding:** 16px; title in Label style, 12px above content.

### Inputs / Fields
48px, 6px corners, `plate-hi` fill, 1px `rule` border, 16px text; the label sits above at 14px `ink-2`. Focus uses the global 2px outline. The brightness number is a borderless 56px input whose focus is a 2px lamp underline.

### Navigation
Top bar: product name (Title) left, connection lamp and status (Label, `ink-2`) right. Bottom tab bar: `plate` with a 1px top rule, three equal tabs of 24px drawn SVG icon over a 12px caption; inactive `ink-2`, current `ink` with a 24 x 2px ink indicator just inside the bar's top edge.

### Display window (signature)
The faceplate plate carries the grille dot field; inside it, the black window holds the live preview at the board's native aspect with pixelated rendering. Below it the now-playing card sits on a solid `plate` patch over the grille: 48px cover (ringed by a 2px lamp line while live), title in 700, artist in `ink-2`. A new song arrives with a 450ms rise and clip wipe (`cubic-bezier(.16, 1, .3, 1)`), mirrored in RTL, removed under reduced motion.

### Editor stage
The same black window as a canvas. Widgets are 1px dashed white boxes; the selected one becomes a 2px lamp outline with a 14% lamp wash and a 24px round lamp resize handle. Panel seams are 2px lamp lines at 80%. Name plates are 11px white on 70% black in the box's corner.

## Do's and Don'ts

### Do:
- **Do** reserve `lamp` for live state and the single primary action per screen (The One Lamp Rule).
- **Do** put any board imagery on `window` black, with pixelated rendering.
- **Do** build every container as a `plate` with the Plate shadow and 6px corners; nest inner parts at 4px and 3px.
- **Do** keep tap targets at 48px (44px for segments and chips) and mirror every directional detail in RTL.
- **Do** use drawn inline SVG icons in `currentColor`.
- **Do** keep numerals tabular and hierarchy within the one family.

### Don't:
- **Don't** add a second accent hue, blue chips or white cards on white.
- **Don't** add glow, neon, colour-gradient surface fills, glassmorphism or backdrop blur (the rejected directions). Gradients are allowed only as mechanism: the grille dot lattice and the fader fill.
- **Don't** light a lamp dot on an inactive option.
- **Don't** add uppercase tracked labels above plate titles.
- **Don't** round plates beyond 6px or make controls pill-shaped other than the switch.
