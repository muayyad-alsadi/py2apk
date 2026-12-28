---
name: Py2APK
description: Toyota Yaris GRMN motorsport telemetry design system for Py2APK.
colors:
  crimson-light: "#D60A1C"
  crimson-accent: "#EB0A1E"
  crimson-dark: "#FF2438"
  surface-white: "#FFFFFF"
  surface-light: "#F4F5F7"
  border-light: "#D8DCE2"
  ink-obsidian: "#0C0E12"
  ink-body: "#232730"
  ink-muted: "#525A66"
  carbon-body: "#0B0D11"
  carbon-well: "#0D1016"
  carbon-surface: "#131720"
  border-dark: "#232833"
  ink-dark-primary: "#FFFFFF"
  ink-dark-body: "#D7DCE5"
  ink-dark-muted: "#94A0B4"
typography:
  display:
    fontFamily: "Chakra Petch, sans-serif"
    fontSize: "clamp(2.15rem, 3.8vw, 3.35rem)"
    fontWeight: 700
    lineHeight: 0.98
    letterSpacing: "-0.025em"
  heading:
    fontFamily: "Chakra Petch, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.015em"
  body:
    fontFamily: "Inter, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.62
  mono:
    fontFamily: "JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, monospace"
    fontSize: "0.84rem"
    fontWeight: 400
    lineHeight: 1.62
rounded:
  xs: "0.25rem"
  sm: "0.45rem"
  md: "0.625rem"
  lg: "0.75rem"
spacing:
  xs: "0.5rem"
  sm: "1rem"
  md: "1.5rem"
  lg: "2.5rem"
components:
  button-primary:
    backgroundColor: "{colors.crimson-light}"
    textColor: "{colors.surface-white}"
    rounded: "{rounded.sm}"
    padding: "0.65rem 1.35rem"
  button-primary-dark:
    backgroundColor: "{colors.crimson-dark}"
    textColor: "{colors.surface-white}"
    rounded: "{rounded.sm}"
    padding: "0.65rem 1.35rem"
  install-pill:
    backgroundColor: "{colors.surface-light}"
    textColor: "{colors.ink-obsidian}"
    rounded: "{rounded.sm}"
    padding: "0.45rem 0.72rem"
  install-pill-dark:
    backgroundColor: "{colors.carbon-surface}"
    textColor: "{colors.ink-dark-body}"
    rounded: "{rounded.sm}"
    padding: "0.45rem 0.72rem"
---

# Design System: Py2APK

## Overview

**Creative North Star: "Track-Tuned Telemetry Chassis"**

Py2APK draws from Toyota Yaris GRMN instrument clusters: crisp 1px borders, 45° chamfered corners, diagonal crimson stripes, and obsidian code decks — with full light/dark parity and zero decorative glow.

**Key Characteristics:**
- Dual-theme parity (daylight white/slate + carbon-obsidian dark).
- 45° chamfered geometry with diagonal crimson corner slashes.
- Real code, Jasmin bytecode, and live Android screenshots as primary visuals.
- Restrained motion (`180ms` fade, SVG timer ring, `prefers-reduced-motion`).

## Colors

Monochrome carbon and clean white surfaces punctuated by a single high-contrast crimson accent.

### Primary
- **GRMN Crimson Light** (`#D60A1C`): Light-mode buttons, links, active tabs, and slashes.
- **GRMN Racing Red** (`#EB0A1E`): Diagonal stripe, tachometer needle, chassis corners.
- **GRMN Crimson Dark** (`#FF2438`): Dark-mode primary accent.

### Neutral
- **Light** (`#FFFFFF` body, `#F4F5F7` wells, `#D8DCE2` borders; `#0C0E12` / `#232730` / `#525A66` ink).
- **Dark** (`#0B0D11` body, `#0D1016` wells, `#131720` cards, `#232833` borders; `#FFFFFF` / `#D7DCE5` / `#94A0B4` ink).

**The Single-Accent Rule.** Crimson is reserved for primary actions, active states, telemetry callouts, and corner slashes — never large fills.

## Typography

- **Display / Headings:** `Chakra Petch` (600–700, uppercase, tight tracking). Hero H1 stacks 3 lines with a crimson final line; section H2s stand without eyebrow kickers.
- **Body:** `Inter` (`1rem`, `1.62` line-height, `65–75ch` measure).
- **Code / Telemetry:** `JetBrains Mono` with `tabular-nums` on metrics and tables. Inline pills use `0.87em`, `0.06rem 0.28rem` padding, and `10%`/`18%` crimson tint.

## Layout

Centered container (`section-sm`, `5.5rem` anchor offset), breakpoints `640 / 768 / 1024 / 1280px`. Dotted SVG grid (`.grmn-section-grid`, `36px`) frames `#snippets` and `#pipeline`.

## Elevation & Depth

Flat tonal layering with `1px` borders; subtle downward shadows only on dark code containers (`0 14px 36px -18px rgba(12,14,18,0.45)` and `0 18px 40px -22px rgba(12,14,18,0.55)`). Never zero-offset colored glows.

## Shapes

- **Chamfered (`clip-path: polygon(...)`):** `10–14px` 45° corners on HUD bar, compile chassis, footprint panel, pillar cards, and agent band.
- **Standard Radii:** `0.75rem` wells, `0.45rem` controls, `0.25rem` chips/code pills.

## Components

- **Install Pill (`.grmn-nav-install`):** Copyable `>_ pip install py2apk-compiler` button in desktop header and mobile drawer.
- **Telemetry HUD (`.grmn-hud-bar`):** `repeat(4, max-content)` strip with `-16deg` crimson dividers (`2×2` `< 640px`).
- **Compile Chassis (`.grmn-compile-chassis`):** Split `main_activity.py → MainActivity.j` panes with `py2apk build` tachometer bridge (stacks `< 768px`).
- **Pillar Card (`.grmn-chamfer-card`):** `1px` border + `12px` top-left/bottom-right crimson slashes + `-2px` hover lift.
- **Showcase Slider (`.grmn-showcase-well`):** `38px` circular SVG timer (`6.5s`, pause-on-hover, `ArrowLeft`/`ArrowRight`), emulator phone composites, 5-tab bar (full-width 5th tab on mobile).
- **FAQ (`.py2apk-faq`):** Zero-JS `<details>`/`<summary>` with `+`/`−` crimson indicator and underlined crimson links.

## Do's and Don'ts

### Do:
- **Do** use `Chakra Petch` uppercase for headings, `Inter` for prose, and `JetBrains Mono` strictly for code/commands.
- **Do** apply `tabular-nums` to all metrics, tables, and counters, and verify both light and dark modes.
- **Do** serve raster assets via Hugo `resources.Get` as 2× WebP + PNG fallback.

### Don't:
- **Don't** add eyebrow kickers above headings, emojis as UI icons, gradient text, or neon glow halos.
- **Don't** use equal `1fr` tracks on the HUD bar — keep `max-content` with `justify-content: space-between`.
