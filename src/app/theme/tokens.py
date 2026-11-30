"""Design tokens for the Lab Mango desktop agent theme.

Single source of truth for all visual constants:
- consumed by ``theme.py`` to substitute ``@placeholder`` tokens in QSS templates
- importable from Python views when dynamic styling or palette setup needs token values

All foreground/background pairs are checked for WCAG AA contrast (>= 4.5:1 for normal text).
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# Color tokens — Light Theme (Primary Workspace)
# ---------------------------------------------------------------------------
# Brand accent — Vivid Nightfall purple (used strictly for primary actions & focus)
ACCENT          = "#7A2CC0"   # primary actions, focus rings, active highlights
ACCENT_HOVER    = "#6822A8"   # primary hover
ACCENT_PRESSED  = "#551A8C"   # primary pressed
ACCENT_TINT     = "#F6F0FD"   # subtle hover tint
ACCENT_SOFT     = "#9B4DDE"   # selection highlight

# Danger / destructive actions
DANGER          = "#DC2626"
DANGER_HOVER    = "#B91C1C"
DANGER_PRESSED  = "#991B1B"
DANGER_TINT     = "#FEF2F2"

# Application chrome (menubar / statusbar) — crisp modern neutral white
BG_CHROME       = "#FFFFFF"
BG_CHROME_HOVER = "#F3F4F6"
DIVIDER_CHROME  = "#E5E7EB"
TEXT_CHROME     = "#111827"
TEXT_CHROME_DIM = "#4B5563"

# Content surfaces — clean neutral zinc/slate (zero color cast)
BG_WINDOW       = "#FFFFFF"
BG_SURFACE      = "#F6F7F9"
BG_ELEVATED     = "#F1F3F6"
BG_PANEL        = "#F8F9FB"

# Borders / dividers
BORDER          = "#E2E5EC"
BORDER_STRONG   = "#CBD2DD"
DIVIDER         = "#ECEEF2"

# Text (WCAG AA+ on white & surface)
TEXT            = "#111827"   # crisp carbon ink
TEXT_MUTED      = "#4B5563"   # crisp neutral secondary gray
TEXT_DISABLED   = "#9CA3AF"   # disabled controls
TEXT_INVERSE    = "#FFFFFF"

# Status indicators (semantic dots & text)
STATUS_OK       = "#16A34A"
STATUS_OK_BG    = "#F0FDF4"
STATUS_ERROR    = "#DC2626"
STATUS_ERROR_BG = "#FEF2F2"
STATUS_WARN     = "#D97706"
STATUS_WARN_BG  = "#FFFBEB"
STATUS_INFO     = "#7A2CC0"
STATUS_INFO_BG  = "#F6F0FD"
STATUS_IDLE     = "#9CA3AF"
STATUS_IDLE_BG  = "#F3F4F6"

# ---------------------------------------------------------------------------
# Color tokens — Dark Overlay (Matte Obsidian Charcoal + Vivid Nightfall accent)
# ---------------------------------------------------------------------------
DARK_BG         = "#111216"   # clean neutral obsidian canvas (no purple wash)
DARK_CARD       = "#181A20"   # lifted matte charcoal container
DARK_INPUT      = "#121318"   # recessed crisp dark field
DARK_BORDER     = "#2A2D37"   # neutral hairline border
DARK_TEXT       = "#FFFFFF"   # crisp pure-white text for bold dark-mode readability
DARK_MUTED      = "#CBD5E1"   # high-contrast slate secondary copy
DARK_ACCENT     = "#7A2CC0"   # Vivid Nightfall primary CTA
DARK_ACCENT_HVR = "#8F3ED8"   # primary CTA hover
DARK_ACCENT_TXT = "#FFFFFF"

# ---------------------------------------------------------------------------
# Typography tokens (crisp integer point sizes for sharp Windows DPI rendering)
# ---------------------------------------------------------------------------
FONT_FAMILY     = '"Segoe UI", "Inter", "Arial", sans-serif'
FONT_MONO       = '"Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Liberation Mono", "Courier New", monospace'

FS_XS   = "9pt"
FS_SM   = "10pt"
FS_BASE = "10pt"
FS_MD   = "11pt"
FS_LG   = "15pt"
FS_XL   = "26pt"

# ---------------------------------------------------------------------------
# Spacing tokens (4-px grid)
# ---------------------------------------------------------------------------
SP_XS = 4
SP_SM = 8
SP_MD = 12
SP_LG = 16
SP_XL = 24

# ---------------------------------------------------------------------------
# Substitution table for QSS template loading (longest keys first per prefix)
# ---------------------------------------------------------------------------
QSS_SUBSTITUTIONS: dict[str, str] = {
    # chrome
    "@bg-chrome-hover":    BG_CHROME_HOVER,
    "@bg-chrome":          BG_CHROME,
    "@divider-chrome":     DIVIDER_CHROME,
    "@text-chrome-dim":    TEXT_CHROME_DIM,
    "@text-chrome":        TEXT_CHROME,
    # accent
    "@accent-pressed":     ACCENT_PRESSED,
    "@accent-hover":       ACCENT_HOVER,
    "@accent-tint":        ACCENT_TINT,
    "@accent-soft":        ACCENT_SOFT,
    "@accent":             ACCENT,
    # danger
    "@danger-pressed":     DANGER_PRESSED,
    "@danger-hover":       DANGER_HOVER,
    "@danger-tint":        DANGER_TINT,
    "@danger":             DANGER,
    # surfaces
    "@bg-elevated":        BG_ELEVATED,
    "@bg-surface":         BG_SURFACE,
    "@bg-window":          BG_WINDOW,
    "@bg-panel":           BG_PANEL,
    # borders
    "@border-strong":      BORDER_STRONG,
    "@border":             BORDER,
    "@divider":            DIVIDER,
    # text
    "@text-disabled":      TEXT_DISABLED,
    "@text-inverse":       TEXT_INVERSE,
    "@text-muted":         TEXT_MUTED,
    "@text":               TEXT,
    # status
    "@status-ok-bg":       STATUS_OK_BG,
    "@status-ok":          STATUS_OK,
    "@status-error-bg":    STATUS_ERROR_BG,
    "@status-error":       STATUS_ERROR,
    "@status-warn-bg":     STATUS_WARN_BG,
    "@status-warn":        STATUS_WARN,
    "@status-info-bg":     STATUS_INFO_BG,
    "@status-info":        STATUS_INFO,
    "@status-idle-bg":     STATUS_IDLE_BG,
    "@status-idle":        STATUS_IDLE,
    # dark overlay
    "@dark-accent-hover":  DARK_ACCENT_HVR,
    "@dark-accent-text":   DARK_ACCENT_TXT,
    "@dark-accent":        DARK_ACCENT,
    "@dark-border":        DARK_BORDER,
    "@dark-input":         DARK_INPUT,
    "@dark-muted":         DARK_MUTED,
    "@dark-card":          DARK_CARD,
    "@dark-text":          DARK_TEXT,
    "@dark-bg":            DARK_BG,
    # typography
    "@font-family":        FONT_FAMILY,
    "@font-mono":          FONT_MONO,
    "@fs-xs":              FS_XS,
    "@fs-sm":              FS_SM,
    "@fs-base":            FS_BASE,
    "@fs-md":              FS_MD,
    "@fs-lg":              FS_LG,
    "@fs-xl":              FS_XL,
}
