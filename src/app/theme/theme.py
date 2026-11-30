"""Theme loader and application service for Lab Mango.

Called from ``MainView._setup()`` so styling is owned by the view layer and the
asset directory comes from ``AppConfig.ASSET_DIR``.

Public API:
    Theme.apply(app, "light", asset_dir)
    Theme.load_qss("login_dark", asset_dir)  # scoped QSS for fullscreen login dialogs
    Theme.list_available(asset_dir)
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

from . import tokens


def _themes_dir(asset_dir: str | Path | None = None) -> Path:
    if asset_dir is not None:
        return Path(asset_dir) / "themes"
    from src.app.model.config.app_config import get_bundle_dir

    return get_bundle_dir() / "assets" / "themes"


def _substitute(template: str, mapping: dict[str, str]) -> str:
    """Replace @token placeholders; keys are ordered longest-first."""
    out = template
    for placeholder, value in mapping.items():
        out = out.replace(placeholder, value)
    return out


class Theme:
    """Stateless namespace for loading and applying Lab Mango themes."""

    DEFAULT = "light"

    @staticmethod
    def list_available(asset_dir: str | Path | None = None) -> list[str]:
        d = _themes_dir(asset_dir)
        if not d.is_dir():
            return []
        return sorted(p.stem for p in d.glob("*.qss"))

    @classmethod
    def load_qss(cls, name: str, asset_dir: str | Path | None = None) -> str:
        """Load and token-substitute a QSS template by name (without applying globally)."""
        themes_dir = _themes_dir(asset_dir)
        qss_path = themes_dir / f"{name}.qss"
        if not qss_path.is_file():
            raise FileNotFoundError(
                f"Theme '{name}' not found at {qss_path}. "
                f"Available: {cls.list_available(asset_dir)}"
            )
        template = qss_path.read_text(encoding="utf-8")
        arrow_root = str(themes_dir / "arrows").replace("\\", "/")
        template = template.replace("@arrow-root", arrow_root)
        return _substitute(template, tokens.QSS_SUBSTITUTIONS)

    @classmethod
    def apply(
        cls,
        app: QApplication | None,
        name: str | None = None,
        asset_dir: str | Path | None = None,
    ) -> None:
        """Apply the named theme to the QApplication (idempotent)."""
        if app is None:
            return
        theme_name = name or cls.DEFAULT
        fusion = QStyleFactory.create("Fusion")
        if fusion is not None:
            app.setStyle(fusion)
        cls._apply_font(app)
        cls._apply_palette(app)
        app.setStyleSheet(cls.load_qss(theme_name, asset_dir))

    @staticmethod
    def _apply_font(app: QApplication) -> None:
        """Set a consistent, crisp default UI font across all windows and native dialogs."""
        family = "Segoe UI" if sys.platform == "win32" else "Inter"
        font = QFont(family, 10)
        font.setStyleHint(QFont.StyleHint.SansSerif)
        font.setHintingPreference(QFont.HintingPreference.PreferDefaultHinting)
        app.setFont(font)

    @staticmethod
    def _apply_palette(app: QApplication) -> None:
        """Override QPalette roles so native/Fusion chrome matches Lab Mango tokens."""
        pal = app.palette()
        accent_soft   = QColor(tokens.ACCENT_SOFT)
        bg_window     = QColor(tokens.BG_WINDOW)
        bg_elevated   = QColor(tokens.BG_ELEVATED)
        bg_chrome     = QColor(tokens.BG_CHROME)
        text          = QColor(tokens.TEXT)
        text_disabled = QColor(tokens.TEXT_DISABLED)
        text_inverse  = QColor(tokens.TEXT_INVERSE)
        border        = QColor(tokens.BORDER_STRONG)
        accent        = QColor(tokens.ACCENT)

        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
            pal.setColor(group, QPalette.ColorRole.Highlight,       accent_soft)
            pal.setColor(group, QPalette.ColorRole.HighlightedText, text_inverse)
            pal.setColor(group, QPalette.ColorRole.Window,          bg_window)
            pal.setColor(group, QPalette.ColorRole.WindowText,      text)
            pal.setColor(group, QPalette.ColorRole.Base,            bg_window)
            pal.setColor(group, QPalette.ColorRole.AlternateBase,   bg_elevated)
            pal.setColor(group, QPalette.ColorRole.Text,            text)
            pal.setColor(group, QPalette.ColorRole.Button,          bg_chrome)
            pal.setColor(group, QPalette.ColorRole.ButtonText,      text)
            pal.setColor(group, QPalette.ColorRole.Link,            accent)
            pal.setColor(group, QPalette.ColorRole.Mid,             border)
            pal.setColor(group, QPalette.ColorRole.Dark,            border)

        dis = QPalette.ColorGroup.Disabled
        pal.setColor(dis, QPalette.ColorRole.Window,          bg_window)
        pal.setColor(dis, QPalette.ColorRole.WindowText,      text_disabled)
        pal.setColor(dis, QPalette.ColorRole.Base,            bg_elevated)
        pal.setColor(dis, QPalette.ColorRole.AlternateBase,   bg_elevated)
        pal.setColor(dis, QPalette.ColorRole.Text,            text_disabled)
        pal.setColor(dis, QPalette.ColorRole.Button,          bg_elevated)
        pal.setColor(dis, QPalette.ColorRole.ButtonText,      text_disabled)
        pal.setColor(dis, QPalette.ColorRole.Mid,             QColor(tokens.BORDER))
        pal.setColor(dis, QPalette.ColorRole.Dark,            QColor(tokens.BORDER))

        app.setPalette(pal)
