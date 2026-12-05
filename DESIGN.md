# Design System — SiteGuard

Design system for **SiteGuard – AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring**.

## Physical Scene & Polarity
Designed for daytime site-office and operations-center monitoring under bright ambient light: a crisp light-neutral workspace (`#F6F7F9` ground, `#FFFFFF` surface panels, `#E2E5EB` 1px borders) anchored by a high-contrast dark charcoal navigation rail (`#141923`).

## Color Tokens
- `--bg-canvas`: `#F6F7F9` (workspace ground)
- `--bg-surface`: `#FFFFFF` (primary panels & tables)
- `--bg-subtle`: `#F0F2F5` (secondary strips, table headers, hover fills)
- `--bg-rail`: `#141923` (left navigation rail)
- `--border-hairline`: `#E2E5EB`
- `--text-primary`: `#111827`
- `--text-secondary`: `#4B5563`
- `--text-muted`: `#6B7280`
- `--accent-primary`: `#D97706` / `#B45309` (safety amber for primary actions & active states)
- `--status-safe`: `#15803D` (`#DCFCE7` tint)
- `--status-warn`: `#B45309` (`#FEF3C7` tint)
- `--status-critical`: `#B91C1C` (`#FEE2E2` tint)

## Typography
- Primary UI sans: `'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif`
- Data / coordinates / timestamps: `'JetBrains Mono', ui-monospace, SFMono-Regular, monospace` with `font-variant-numeric: tabular-nums`
- Compact Operate scale: `11px` table headers, `13px` body/controls, `14px` panel titles, `18px` page title, `22px` summary numerals.

## Craft Rules
- Zero glassmorphism, zero gradient text, zero decorative glow shadows, zero Unicode emoji icons (consistent 1.75px stroke SVG icons via Lucide).
- Elevation declared once via crisp `1px solid var(--border-hairline)` borders; dialogs use subtle directional elevation.
- Standard native controls, inline drawers/forms instead of `window.prompt`/`window.confirm`, and `prefers-reduced-motion` respected.
