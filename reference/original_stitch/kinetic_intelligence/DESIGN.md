---
name: Kinetic Intelligence
colors:
  surface: '#0a122a'
  surface-dim: '#0a122a'
  surface-bright: '#313852'
  surface-container-lowest: '#050d25'
  surface-container-low: '#131a33'
  surface-container: '#171e37'
  surface-container-high: '#212942'
  surface-container-highest: '#2c344d'
  on-surface: '#dbe1ff'
  on-surface-variant: '#bbcabf'
  inverse-surface: '#dbe1ff'
  inverse-on-surface: '#282f49'
  outline: '#86948a'
  outline-variant: '#3c4a42'
  surface-tint: '#4edea3'
  primary: '#4edea3'
  on-primary: '#003824'
  primary-container: '#10b981'
  on-primary-container: '#00422b'
  inverse-primary: '#006c49'
  secondary: '#4cd7f6'
  on-secondary: '#003640'
  secondary-container: '#03b5d3'
  on-secondary-container: '#00424e'
  tertiary: '#00e38b'
  on-tertiary: '#00391f'
  tertiary-container: '#00ba71'
  on-tertiary-container: '#004225'
  error: '#ffb4ab'
  on-error: '#690005'
  error-container: '#93000a'
  on-error-container: '#ffdad6'
  primary-fixed: '#6ffbbe'
  primary-fixed-dim: '#4edea3'
  on-primary-fixed: '#002113'
  on-primary-fixed-variant: '#005236'
  secondary-fixed: '#acedff'
  secondary-fixed-dim: '#4cd7f6'
  on-secondary-fixed: '#001f26'
  on-secondary-fixed-variant: '#004e5c'
  tertiary-fixed: '#56ffa8'
  tertiary-fixed-dim: '#00e38b'
  on-tertiary-fixed: '#002110'
  on-tertiary-fixed-variant: '#00522f'
  background: '#0a122a'
  on-background: '#dbe1ff'
  surface-variant: '#2c344d'
typography:
  display-hero:
    fontFamily: Plus Jakarta Sans
    fontSize: 56px
    fontWeight: '800'
    lineHeight: 64px
    letterSpacing: -0.03em
  headline-xl:
    fontFamily: Plus Jakarta Sans
    fontSize: 40px
    fontWeight: '700'
    lineHeight: 48px
    letterSpacing: -0.025em
  headline-lg:
    fontFamily: Plus Jakarta Sans
    fontSize: 32px
    fontWeight: '700'
    lineHeight: 40px
    letterSpacing: -0.02em
  headline-md:
    fontFamily: Plus Jakarta Sans
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
    letterSpacing: -0.015em
  headline-sm:
    fontFamily: Plus Jakarta Sans
    fontSize: 20px
    fontWeight: '600'
    lineHeight: 28px
    letterSpacing: -0.01em
  metric-val-lg:
    fontFamily: Plus Jakarta Sans
    fontSize: 36px
    fontWeight: '800'
    lineHeight: 40px
    letterSpacing: -0.02em
  metric-val-md:
    fontFamily: Plus Jakarta Sans
    fontSize: 24px
    fontWeight: '700'
    lineHeight: 28px
    letterSpacing: -0.01em
  body-lg:
    fontFamily: Plus Jakarta Sans
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 26px
    letterSpacing: -0.005em
  body-md:
    fontFamily: Plus Jakarta Sans
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 22px
    letterSpacing: 0em
  body-sm:
    fontFamily: Plus Jakarta Sans
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 18px
    letterSpacing: 0.005em
  label-md:
    fontFamily: Plus Jakarta Sans
    fontSize: 13px
    fontWeight: '600'
    lineHeight: 18px
    letterSpacing: 0.02em
  label-sm:
    fontFamily: Plus Jakarta Sans
    fontSize: 11px
    fontWeight: '700'
    lineHeight: 16px
    letterSpacing: 0.06em
rounded:
  sm: 0.125rem
  DEFAULT: 0.25rem
  md: 0.375rem
  lg: 0.5rem
  xl: 0.75rem
  full: 9999px
spacing:
  space-2xs: 0.25rem
  space-xs: 0.5rem
  space-sm: 0.75rem
  space-md: 1rem
  space-lg: 1.5rem
  space-xl: 2rem
  space-2xl: 3rem
  space-3xl: 4rem
  grid-margin: 2rem
  grid-gutter: 1.5rem
  sidebar-width: 17.5rem
  telemetry-panel-width: 24rem
---

## Brand & Style

The design system blends computational precision with athletic performance. Built for an audience of data-driven athletes, software engineers, and fitness technologists, the UI communicates relentless focus, analytical clarity, and kinetic vitality.

The visual style is **High-Tech Athletic Glassmorphism**: deep midnight backdrops paired with luminescent telemetry, crisp translucent card planes, razor-thin borders, and neon kinetic accents. It avoids visual clutter and decorative noise in favor of high-density telemetry, legible performance metrics, and subtle visual cues that signal algorithmic intelligence.

## Colors

The palette establishes a high-contrast dark space where vibrant sport accents guide user intent and analytical insights.

- **Canvas & Surface Base**: `#0B132B` serves as the global canvas substrate, with `#0F172A` providing elevated surface contrast. 
- **Panels & Dividers**: `#1E293B` serves as card background fill with subtle transparency, while `#334155` creates precision hairline structural strokes.
- **Primary Energy (Emerald & Lime Kinetic)**: `#10B981` drives primary interactions, completion statuses, and core highlights. `#14F195` acts as the supercharged peak state for PRs (personal records) and key metrics.
- **AI Telemetry (Cyan)**: `#06B6D4` is reserved exclusively for algorithmic inferences, automated coaching nodes, and real-time computation streams.
- **Typography & Neutral Tokens**: `#F8FAFC` anchors headers and primary numeric data, while `#94A3B8` provides secondary analytical context and dimensional labels.

## Typography

The typography couples geometric cleanliness with high data legibility across dense telemetry dashboards.

- Use uppercase tracking for `label-sm` when designating telemetry headers, training zones, or system flags.
- Metric values employ strict tabular figures (`font-variant-numeric: tabular-nums`) to prevent horizontal jittering during live biometric feedback streams and countdown timers.
- Maintain high contrast between primary numerical data (`#F8FAFC`) and metric category descriptors (`#94A3B8`).

## Layout & Spacing

The architecture operates on an 8pt modular rhythm calibrated for 1440px+ desktop command centers. 

- **Grid Structure**: 12-column desktop fluid grid pinned to a maximum container constraint of 1680px. Columns sit inside a fixed persistent vertical rail (`sidebar-width: 17.5rem`) and an optional right-aligned telemetry drawer (`telemetry-panel-width: 24rem`).
- **Density Tiering**: Interactive workout logs and telemetry tables use tight `0.5rem` to `0.75rem` vertical spacing to maximize situational visibility without pagination.
- **Card Padding**: Primary metric and recommendation modules maintain strict internal paddings of `space-lg` (24px) for desktop viewports, dropping to `space-md` (16px) inside nested dashboards.

## Elevation & Depth

Visual depth is achieved through layered translucent planes, backdrop blur, and localized neon luminescence rather than standard dropped shadows.

- **Base Layer (Canvas)**: Solid `#0B132B` depth backdrop.
- **Level 1 (Structural Panels & Sidebars)**: Solid `#0F172A` with a 1px right/bottom border of `rgba(51, 65, 85, 0.4)`.
- **Level 2 (Telemetry & Workout Cards)**: Frosted surface created via `background: rgba(30, 41, 59, 0.65)`, `backdrop-filter: blur(16px)`, and an encompassing stroke of `1px solid rgba(255, 255, 255, 0.08)`.
- **Level 3 (Modals & Command Palettes)**: `background: rgba(15, 23, 42, 0.85)`, `backdrop-filter: blur(24px)`, bordered with `1px solid rgba(6, 182, 212, 0.3)`.
- **Luminescence & Glows**: Active states, primary CTAs, and peak performance thresholds project an ambient directional aura: `box-shadow: 0 0 20px -4px rgba(16, 185, 129, 0.35)`. AI recommendation triggers project a cool aura: `box-shadow: 0 0 24px -6px rgba(6, 182, 212, 0.3)`.

## Shapes

The design system maintains a refined, technical silhouette using soft radii (`0.25rem` to `0.5rem`). This geometric discipline evokes precision instrumentation and athletic engineering.

- Base inputs, buttons, and telemetry chips: `0.375rem` (6px) or standard `0.25rem` (4px).
- Standard dashboard cards and charts: `0.5rem` (8px).
- Modals, flyout panels, and elevated AI recommendation modules: `0.75rem` (12px).
- Fully circular geometry (`rounded-full`) is reserved strictly for avatar rings, biometric status beacons, and circular progress meters.

## Components

### Buttons
- **Primary Kinetic**: Background `#10B981`, text `#0B132B` (Extra bold), subtle bevel top highlight. Hover triggers `#14F195` with a `0 0 16px rgba(20, 241, 149, 0.4)` bloom.
- **AI Assist / Action**: Background gradient `linear-gradient(135deg, rgba(6, 182, 212, 0.15) 0%, rgba(16, 185, 129, 0.15) 100%)`, 1px border `rgba(6, 182, 212, 0.4)`, text `#F8FAFC`. On hover: border expands to `#06B6D4` with internal glow.
- **Ghost / Neutral**: Transparent with `#94A3B8` text, transitioning to `#F8FAFC` background `rgba(51, 65, 85, 0.3)` on hover.

### AI Intelligence Badges
- Semi-transparent gradient capsules: `background: linear-gradient(90deg, rgba(6, 182, 212, 0.12), rgba(16, 185, 129, 0.12))`.
- Border: `1px solid rgba(6, 182, 212, 0.3)`.
- Icon: Sparks/Neural glyph in `#06B6D4` accompanied by micro-pulse animation on live inferencing. Text formatted via `label-sm` tracking.

### Smart Recommendation Cards
- Multi-layer glass surface: `rgba(30, 41, 59, 0.5)` with an illuminated left accent stripe (`3px solid #06B6D4` or `#10B981` depending on classification).
- Contains: Contextual target tag, confidence score percentage badge, structured rationale breakdown, and direct "Apply to Routine" micro-action.

### Telemetry & Metric Visualizers
- **Stat Blocks**: Large tabular numeric readouts in `#F8FAFC` above concise `#94A3B8` `label-sm` descriptors.
- **Inline Sparklines**: Clean stroke lines (`#10B981` or `#06B6D4`) without solid area fills, utilizing point beacons on hover that trigger floating dark glass tooltips.

### Form Inputs & Adjusters
- Inputs use `background: rgba(15, 23, 42, 0.6)` paired with border `1px solid #334155`. 
- Focus state switches border to `#10B981` with a `0 0 0 1px #10B981` ring. Text renders in `#F8FAFC` with placeholder in `rgba(148, 163, 184, 0.5)`.
- Repetition / Weight incrementers feature tabular monospaced displays and integrated stepper controls with instant haptic/hover feedback.

### Checkboxes & Selection Controls
- Custom square box `16px x 16px`, border `1px solid #334155`, radius `3px`.
- Selected: `#10B981` background with `#0B132B` check icon.