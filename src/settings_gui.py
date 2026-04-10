# LyricLay — Settings Window (Phase 7 — Complete)
"""
Ventana de configuración completa con todos los ajustes posibles.
Diseñada para dar flexibilidad sin precedentes.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Literal

from PyQt6.QtWidgets import (
    QWidget, QLabel, QPushButton, QSlider, QComboBox, QCheckBox,
    QSpinBox, QDoubleSpinBox, QLineEdit, QTextEdit,
    QGroupBox, QFormLayout, QGridLayout, QVBoxLayout, QHBoxLayout,
    QScrollArea, QTabWidget, QFontComboBox, QDialog, QDialogButtonBox,
    QMessageBox, QListWidget, QListWidgetItem, QRadioButton,
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QColor, QPalette

logger = logging.getLogger("lyriclay.settings")

# ─── Shared style dataclasses ─────────────────────────────────────────────────
@dataclass
class OverlayStyle:
    font_family: str = "Segoe UI"
    font_size: int = 26
    font_weight: int = 50
    text_color: str = "#FFFFFF"
    outline_color: str = "#000000"
    outline_width: int = 1
    text_opacity: float = 1.0
    bg_color: str = "#000000"
    bg_opacity: float = 0.45
    bg_radius: int = 6
    lines_visible: int = 2
    offset_ms: int = 0
    anchor: str = "bottom-center"
    margin_x: int = 0
    margin_y: int = 24
    monitor: int = 0
    karaoke_enabled: bool = True
    karaoke_previous_color: str = "#888888"
    karaoke_animation: str = "smooth"
    fade_duration_ms: int = 400


@dataclass
class AppSettings:
    display_font_family: str = "Segoe UI"
    display_font_size: int = 26
    display_font_weight: int = 50
    display_text_color: str = "#FFFFFF"
    display_outline_color: str = "#000000"
    display_outline_width: int = 1
    display_text_opacity: float = 1.0
    display_bg_color: str = "#000000"
    display_bg_opacity: float = 0.45
    display_bg_radius: int = 6
    display_lines_visible: int = 2

    sync_offset_ms: int = 0

    position_anchor: str = "bottom-center"
    position_margin_x: int = 0
    position_margin_y: int = 24
    position_monitor: int = 0

    karaoke_enabled: bool = True
    karaoke_previous_color: str = "#888888"
    karaoke_animation: str = "smooth"

    fade_duration_ms: int = 400

    behavior_auto_hide_paused: bool = True
    behavior_fade_on_song_change: bool = True
    behavior_hotkey_toggle: str = "F9"
    behavior_hotkey_offset_up: str = "F10"
    behavior_hotkey_offset_down: str = "F11"
    behavior_always_on_top: bool = True

    fullscreen_auto_borderless: bool = False
    fullscreen_games: list = field(default_factory=list)

    system_start_minimized: bool = False
    system_auto_start: bool = False
    system_check_updates: bool = True

    def to_overlay_style(self) -> OverlayStyle:
        return OverlayStyle(
            font_family=self.display_font_family,
            font_size=self.display_font_size,
            font_weight=self.display_font_weight,
            text_color=self.display_text_color,
            outline_color=self.display_outline_color,
            outline_width=self.display_outline_width,
            text_opacity=self.display_text_opacity,
            bg_color=self.display_bg_color,
            bg_opacity=self.display_bg_opacity,
            bg_radius=self.display_bg_radius,
            lines_visible=self.display_lines_visible,
            offset_ms=self.sync_offset_ms,
            anchor=self.position_anchor,
            margin_x=self.position_margin_x,
            margin_y=self.position_margin_y,
            monitor=self.position_monitor,
            karaoke_enabled=self.karaoke_enabled,
            karaoke_prev_color=self.karaoke_previous_color,
            karaoke_anim=self.karaoke_animation,
            fade_ms=self.fade_duration_ms,
        )

    def to_dict(self):
        d = asdict(self)
        # Fix: correct field name
        d["display_bg_opacity"] = d.pop("display_display_bg_opacity", d.get("display_bg_opacity", 0.45))
        return d

    @classmethod
    def from_dict(cls, d):
        # Fix: remove bad key if present
        d = {k: v for k, v in d.items() if k != "display_display_bg_opacity"}
        return cls(**d)


SETTINGS_FILE = Path.home() / ".lyriclay" / "settings.json"


def load_settings() -> AppSettings:
    try:
        if SETTINGS_FILE.exists():
            with open(SETTINGS_FILE) as f:
                return AppSettings.from_dict(json.load(f))
    except Exception as e:
        logger.warning(f"Settings load error: {e}")
    return AppSettings()


def save_settings(settings: AppSettings):
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(SETTINGS_FILE, "w") as f:
            json.dump(settings.to_dict(), f, indent=2)
    except Exception as e:
        logger.error(f"Settings save error: {e}")


# ─── Color button ─────────────────────────────────────────────────────────────
class ColorButton(QPushButton):
    """Botón que abre un diálogo de color y muestra el color actual."""
    color_changed = pyqtSignal(str)  # hex color

    def __init__(self, color: str = "#FFFFFF", parent=None):
        super().__init__(parent)
        self._color = color
        self.setFixedSize(60, 28)
        self.setColor(color)
        self.clicked.connect(self._open_picker)

    def setColor(self, color: str):
        self._color = color
        qss = f"""
        QPushButton {{
            background-color: {color};
            border: 1px solid #555;
            border-radius: 4px;
        }}
        QPushButton:hover {{ border: 1px solid #AAA; }}
        """
        self.setStyleSheet(qss)

    def _open_picker(self):
        from PyQt6.QtWidgets import QColorDialog
        color = QColorDialog.getColor(QColor(self._color), self, "Selecciona color")
        if color.isValid():
            hex_color = color.name(QColor.NameFormat.HexArgb)
            self.setColor(hex_color)
            self.color_changed.emit(hex_color)


# ─── Color picker row ──────────────────────────────────────────────────────────
class ColorRow(QWidget):
    """Fila label + color button."""
    def __init__(self, label: str, color: str, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lbl = QLabel(label)
        lbl.setMinimumWidth(140)
        self.btn = ColorButton(color)
        lay.addWidget(lbl)
        lay.addWidget(self.btn)
        lay.addStretch()


# ─── Anchor selector visual ────────────────────────────────────────────────────
class AnchorSelector(QWidget):
    """Selector visual de posición (3x3 grid)."""
    anchors = [
        ("top-left", "top-center", "top-right"),
        ("center-left", "center", "center-right"),
        ("bottom-left", "bottom-center", "bottom-right"),
    ]

    def __init__(self, current: str = "bottom-center", parent=None):
        super().__init__(parent)
        self._current = current
        self._btns: dict[str, QPushButton] = {}

        grid = QGridLayout(self)
        grid.setSpacing(4)
        for r, row in enumerate(self.anchors):
            for c, anchor in enumerate(row):
                btn = QPushButton(anchor.replace("-", "\n"))
                btn.setFixedSize(70, 50)
                btn.setCheckable(True)
                btn.setChecked(anchor == current)
                btn.clicked.connect(lambda _, a=anchor: self._select(a))
                grid.addWidget(btn, r, c)
                self._btns[anchor] = btn

        self.setStyleSheet("""
        QPushButton { background: #2a2a2a; border: 1px solid #444; border-radius: 4px; color: #ccc; font-size: 11px; }
        QPushButton:checked { background: #4A90D9; border-color: #6AAEE0; color: white; font-weight: bold; }
        QPushButton:hover:not(:checked) { border-color: #666; }
        """)

    def _select(self, anchor: str):
        self._current = anchor
        for a, btn in self._btns.items():
            btn.setChecked(a == anchor)
        self.anchor_changed.emit(anchor)

    anchor_changed = pyqtSignal(str)

    @property
    def current(self) -> str:
        return self._current


# ─── Font preview ─────────────────────────────────────────────────────────────
class FontPreview(QLabel):
    """Preview de la fuente con el estilo actual."""
    def __init__(self, style: AppSettings, parent=None):
        super().__init__("The quick brown fox\näöü 中文 日本語", parent)
        self.style = style
        self.update_font()

    def update_font(self):
        weight_map = {25: QFont.Weight.Light, 50: QFont.Weight.Normal, 75: QFont.Weight.Bold}
        weight = weight_map.get(self.style.display_font_weight, QFont.Weight.Normal)
        font = QFont(self.style.display_font_family, self.style.display_font_size, weight)
        self.setFont(font)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

        bg = QColor(self.style.display_bg_color)
        bg.setAlphaF(self.style.display_bg_opacity)
        fg = QColor(self.style.display_text_color)
        fg.setAlphaF(self.style.display_text_opacity)

        self.setStyleSheet(f"""
        QLabel {{
            color: {fg.name(QColor.NameFormat.HexArgb)};
            background-color: {bg.name(QColor.NameFormat.HexArgb)};
            border-radius: {self.style.display_bg_radius}px;
            padding: 12px;
        }}
        """)


# ─── Main settings window ──────────────────────────────────────────────────────
class SettingsWindow(QDialog):
    """
    Ventana de configuración completa.
    6 pestañas: Display, Position, Sync, Behavior, Games, System.
    """
    settings_changed = pyqtSignal(AppSettings)

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.preview: FontPreview = None

        self.setWindowTitle("LyricLay — Configuración")
        self.setMinimumSize(700, 580)
        self.setModal(True)

        self._build_ui()
        self._load_from_settings()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # ── Tabs ─────────────────────────────────────────────────────────────
        tabs = QTabWidget()
        tabs.addTab(self._build_display_tab(), "🎨 Display")
        tabs.addTab(self._build_position_tab(), "📐 Position")
        tabs.addTab(self._build_sync_tab(), "⏱ Sync")
        tabs.addTab(self._build_behavior_tab(), "⚙ Behavior")
        tabs.addTab(self._build_games_tab(), "🎮 Games")
        tabs.addTab(self._build_system_tab(), "💻 System")
        layout.addWidget(tabs)

        # ── Preview ───────────────────────────────────────────────────────────
        preview_box = QGroupBox("Preview")
        preview_lay = QVBoxLayout(preview_box)
        self.preview = FontPreview(self.settings)
        preview_lay.addWidget(self.preview)

        # Offset quick adjuster
        offset_row = QHBoxLayout()
        offset_row.addWidget(QLabel("Offset:"))
        self.offset_spin = QSpinBox()
        self.offset_spin.setRange(-3000, 3000)
        self.offset_spin.setSuffix(" ms")
        self.offset_spin.valueChanged.connect(self._on_offset_change)
        offset_row.addWidget(self.offset_spin)
        offset_row.addStretch()
        preview_lay.addLayout(offset_row)
        layout.addWidget(preview_box)

        # ── Buttons ───────────────────────────────────────────────────────────
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        QBtn = QDialogButtonBox.StandardButton
        self.buttons = QDialogButtonBox(QBtn.Ok | QBtn.Cancel | QBtn.Apply | QBtn.Reset)
        self.buttons.accepted.connect(self._on_accept)
        self.buttons.rejected.connect(self.reject)
        self.buttons.button(QBtn.Apply).clicked.connect(self._on_apply)
        self.buttons.button(QBtn.Reset).clicked.connect(self._on_reset)
        btn_row.addWidget(self.buttons)
        layout.addLayout(btn_row)

    # ─── Display tab ───────────────────────────────────────────────────────────
    def _build_display_tab(self):
        scroll = QScrollArea()
        w = QWidget()
        lay = QFormLayout(w)

        # Font
        self.font_combo = QFontComboBox()
        self.font_combo.setEditable(False)
        self.font_combo.currentFontChanged.connect(self._on_setting_change)
        lay.addRow("Fuente:", self.font_combo)

        size_row = QHBoxLayout()
        self.font_size = QSpinBox()
        self.font_size.setRange(12, 96)
        self.font_size.valueChanged.connect(self._on_setting_change)
        size_row.addWidget(self.font_size)
        size_row.addWidget(QLabel("px"))
        size_row.addStretch()
        lay.addRow("Tamaño:", size_row)

        weight_row = QHBoxLayout()
        self.font_weight_slider = QSlider(Qt.Orientation.Horizontal)
        self.font_weight_slider.setRange(15, 95)
        self.font_weight_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.font_weight_labels = {25: "Light", 50: "Normal", 75: "Bold", 95: "Black"}
        self.font_weight_slider.setTickInterval(25)
        self.font_weight_slider.valueChanged.connect(self._on_setting_change)
        weight_row.addWidget(self.font_weight_slider)
        self.font_weight_lbl = QLabel("Normal")
        weight_row.addWidget(self.font_weight_lbl)
        lay.addRow("Peso:", weight_row)

        lay.addRow(QWidget())  # spacer

        # Colors
        self.color_text = ColorRow("Texto:", self.settings.display_text_color)
        self.color_text.btn.color_changed.connect(lambda c: self._update_setting("display_text_color", c))
        lay.addRow("Color texto:", self.color_text)

        self.color_outline = ColorRow("Outline:", self.settings.display_outline_color)
        self.color_outline.btn.color_changed.connect(lambda c: self._update_setting("display_outline_color", c))
        lay.addRow("Outline:", self.color_outline)

        outline_row = QHBoxLayout()
        self.outline_width = QSpinBox()
        self.outline_width.setRange(0, 4)
        self.outline_width.valueChanged.connect(self._on_setting_change)
        outline_row.addWidget(self.outline_width)
        outline_row.addWidget(QLabel("px"))
        outline_row.addStretch()
        lay.addRow("Outline width:", outline_row)

        opacity_row = QHBoxLayout()
        self.text_opacity = QSlider(Qt.Orientation.Horizontal)
        self.text_opacity.setRange(10, 100)
        self.text_opacity.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.opacity_lbl = QLabel("100%")
        self.text_opacity.valueChanged.connect(
            lambda v: (self._on_setting_change(), self.opacity_lbl.setText(f"{v}%"))
        )
        opacity_row.addWidget(self.text_opacity)
        opacity_row.addWidget(self.opacity_lbl)
        lay.addRow("Opacidad texto:", opacity_row)

        lay.addRow(QWidget())

        self.color_bg = ColorRow("Fondo:", self.settings.display_bg_color)
        self.color_bg.btn.color_changed.connect(lambda c: self._update_setting("display_bg_color", c))
        lay.addRow("Color fondo:", self.color_bg)

        bg_opacity_row = QHBoxLayout()
        self.bg_opacity = QSlider(Qt.Orientation.Horizontal)
        self.bg_opacity.setRange(0, 90)
        self.bg_opacity.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.bg_opacity_lbl = QLabel("45%")
        self.bg_opacity.valueChanged.connect(
            lambda v: (self._on_setting_change(), self.bg_opacity_lbl.setText(f"{v}%"))
        )
        bg_opacity_row.addWidget(self.bg_opacity)
        bg_opacity_row.addWidget(self.bg_opacity_lbl)
        lay.addRow("Opacidad fondo:", bg_opacity_row)

        radius_row = QHBoxLayout()
        self.bg_radius = QSpinBox()
        self.bg_radius.setRange(0, 32)
        self.bg_radius.valueChanged.connect(self._on_setting_change)
        radius_row.addWidget(self.bg_radius)
        radius_row.addWidget(QLabel("px"))
        radius_row.addStretch()
        lay.addRow("Border radius:", radius_row)

        lay.addRow(QWidget())

        # Lines
        lines_row = QHBoxLayout()
        self.lines_visible = QComboBox()
        self.lines_visible.addItems(["1 — Solo actual", "2 — Actual + siguiente", "3 — Triple"])
        lines_row.addWidget(self.lines_visible)
        lines_row.addStretch()
        lay.addRow("Líneas visibles:", lines_row)

        scroll.setWidget(w)
        scroll.setWidgetResizable(True)
        scroll.setMinimumHeight(420)
        return scroll

    # ─── Position tab ──────────────────────────────────────────────────────────
    def _build_position_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)

        lay.addWidget(QLabel("Posición del overlay:"))
        self.anchor_sel = AnchorSelector(self.settings.position_anchor)
        self.anchor_sel.anchor_changed.connect(self._on_setting_change)
        lay.addWidget(self.anchor_sel)

        form = QFormLayout()
        margin_x = QHBoxLayout()
        self.margin_x = QSpinBox()
        self.margin_x.setRange(0, 200)
        self.margin_x.valueChanged.connect(self._on_setting_change)
        margin_x.addWidget(self.margin_x)
        margin_x.addWidget(QLabel("px"))
        margin_x.addStretch()
        form.addRow("Margen X:", margin_x)

        margin_y = QHBoxLayout()
        self.margin_y = QSpinBox()
        self.margin_y.setRange(0, 200)
        self.margin_y.valueChanged.connect(self._on_setting_change)
        margin_y.addWidget(self.margin_y)
        margin_y.addWidget(QLabel("px"))
        margin_y.addStretch()
        form.addRow("Margen Y:", margin_y)
        lay.addLayout(form)

        # Monitor selector
        monitor_row = QHBoxLayout()
        monitor_row.addWidget(QLabel("Pantalla:"))
        self.monitor_combo = QComboBox()
        self._update_monitor_combo()
        self.monitor_combo.currentIndexChanged.connect(self._on_setting_change)
        monitor_row.addWidget(self.monitor_combo)
        monitor_row.addStretch()
        lay.addLayout(monitor_row)

        lay.addWidget(QLabel(
            "<i>Usa Alt+drag sobre el overlay para moverlo libremente.<br>"
            "La posición se guarda automáticamente.</i>"
        ))

        lay.addStretch()
        return w

    # ─── Sync tab ─────────────────────────────────────────────────────────────
    def _build_sync_tab(self):
        w = QWidget()
        lay = QFormLayout(w)

        offset_row = QHBoxLayout()
        self.sync_offset = QSpinBox()
        self.sync_offset.setRange(-3000, 3000)
        self.sync_offset.setSuffix(" ms")
        self.sync_offset.valueChanged.connect(self._on_setting_change)
        offset_row.addWidget(self.sync_offset)
        offset_row.addStretch()
        lay.addRow("Offset lyrics:", offset_row)
        lay.addWidget(QLabel(
            "Ajusta si las lyrics van adelantadas o atrasadas respecto al audio.<n>"
            "Negativo = lyrics antes, Positivo = lyrics después."
        ))

        lay.addRow(QWidget())

        # Karaoke settings
        karaoke_box = QGroupBox("Karaoke")
        karaoke_lay = QFormLayout(karaoke_box)

        self.karaoke_enabled = QCheckBox("Activar karaoke palabra-por-palabra")
        self.karaoke_enabled.toggled.connect(self._on_setting_change)
        karaoke_lay.addRow("Karaoke:", self.karaoke_enabled)

        anim_row = QHBoxLayout()
        self.karaoke_anim = QComboBox()
        self.karaoke_anim.addItems(["instant", "smooth", "underline"])
        self.karaoke_anim.setToolTip(
            "instant: palabra completa de golpe\n"
            "smooth: transición suave\n"
            "underline: subraya la palabra activa"
        )
        self.karaoke_anim.currentTextChanged.connect(self._on_setting_change)
        anim_row.addWidget(self.karaoke_anim)
        anim_row.addStretch()
        karaoke_lay.addRow("Animación:", anim_row)

        prev_row = QHBoxLayout()
        self.karaoke_prev_color = ColorRow("Ya cantadas:", self.settings.karaoke_previous_color)
        self.karaoke_prev_color.btn.color_changed.connect(
            lambda c: self._update_setting("karaoke_previous_color", c)
        )
        karaoke_lay.addRow(self.karaoke_prev_color)

        lay.addWidget(karaoke_box)
        return w

    # ─── Behavior tab ─────────────────────────────────────────────────────────
    def _build_behavior_tab(self):
        w = QWidget()
        lay = QFormLayout(w)

        self.auto_hide = QCheckBox("Ocultar cuando se pause la música")
        self.fade_songs = QCheckBox("Fade entre canciones")
        self.always_on_top = QCheckBox("Siempre visible sobre otras ventanas")
        self.fade_duration = QSlider(Qt.Orientation.Horizontal)
        self.fade_duration.setRange(0, 1500)
        fade_lbl = QLabel("400ms")
        self.fade_duration.valueChanged.connect(
            lambda v: (self._on_setting_change(), fade_lbl.setText(f"{v}ms"))
        )

        lay.addRow("Comportamiento:", QWidget())
        lay.addRow(self.auto_hide)
        lay.addRow(self.fade_songs)
        lay.addRow(self.always_on_top)

        fade_row = QHBoxLayout()
        fade_row.addWidget(self.fade_duration)
        fade_row.addWidget(fade_lbl)
        lay.addRow("Duración fade:", fade_row)

        lay.addRow(QWidget())
        hotkey_box = QGroupBox("Hotkeys globales")
        hotkey_lay = QFormLayout(hotkey_box)

        toggle_row = QHBoxLayout()
        self.hotkey_toggle = QLineEdit("F9")
        self.hotkey_toggle.setFixedWidth(80)
        self.hotkey_toggle.setReadOnly(True)
        toggle_row.addWidget(self.hotkey_toggle)
        toggle_row.addWidget(QLabel("Mostrar/Ocultar"))
        toggle_row.addStretch()
        hotkey_lay.addRow("Toggle:", toggle_row)

        offset_up_row = QHBoxLayout()
        self.hotkey_up = QLineEdit("F10")
        self.hotkey_up.setFixedWidth(80)
        self.hotkey_up.setReadOnly(True)
        offset_up_row.addWidget(self.hotkey_up)
        offset_up_row.addWidget(QLabel("Offset +100ms"))
        offset_up_row.addStretch()
        hotkey_lay.addRow("Offset +:", offset_up_row)

        offset_dn_row = QHBoxLayout()
        self.hotkey_dn = QLineEdit("F11")
        self.hotkey_dn.setFixedWidth(80)
        self.hotkey_dn.setReadOnly(True)
        offset_dn_row.addWidget(self.hotkey_dn)
        offset_dn_row.addWidget(QLabel("Offset -100ms"))
        offset_dn_row.addStretch()
        hotkey_lay.addRow("Offset -:", offset_dn_row)

        lay.addWidget(hotkey_box)
        return w

    # ─── Games tab ─────────────────────────────────────────────────────────────
    def _build_games_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)

        self.borderless_enabled = QCheckBox("Activar Force Borderless para juegos fullscreen")
        lay.addWidget(self.borderless_enabled)

        lay.addWidget(QLabel("Juegos monitorizados:"))
        self.games_list = QListWidget()
        self.games_list.setMaximumHeight(200)
        lay.addWidget(self.games_list)

        add_remove = QHBoxLayout()
        add_btn = QPushButton("+ Añadir")
        rem_btn = QPushButton("− Quitar")
        add_btn.clicked.connect(self._add_game)
        rem_btn.clicked.connect(lambda: self.games_list.takeItem(self.games_list.currentRow()))
        add_remove.addWidget(add_btn)
        add_remove.addWidget(rem_btn)
        add_remove.addStretch()
        lay.addLayout(add_remove)

        lay.addWidget(QLabel(
            "<i>Force Borderless convierte juegos fullscreen a windowed para que "
            "el overlay funcione. Usa el mismo método que Borderless Gaming.<br>"
            "<b>Nota:</b> Algunos juegos con anti-cheat (Valorant/Vanguard) pueden "
            "detectar cambios de ventana. Usa con precaución.</i>"
        ))

        lay.addStretch()
        return w

    # ─── System tab ───────────────────────────────────────────────────────────
    def _build_system_tab(self):
        w = QWidget()
        lay = QFormLayout(w)

        self.start_minimized = QCheckBox("Iniciar minimizado en system tray")
        self.auto_start = QCheckBox("Iniciar con Windows")
        self.check_updates = QCheckBox("Buscar actualizaciones al iniciar")

        lay.addRow("Inicio:", QWidget())
        lay.addRow(self.start_minimized)
        lay.addRow(self.auto_start)
        lay.addRow(self.check_updates)

        lay.addRow(QWidget())

        cache_row = QHBoxLayout()
        clear_cache = QPushButton("Limpiar cache")
        clear_cache.clicked.connect(self._clear_cache)
        cache_row.addWidget(clear_cache)
        cache_row.addWidget(QLabel("(lyrics guardados localmente)"))
        cache_row.addStretch()
        lay.addRow("Cache:", cache_row)

        lay.addRow(QWidget())

        about = QLabel(
            "<b>LyricLay</b> v1.0<br>"
            "Overlay de letras sincronizadas para Windows<br>"
            "<a href='https://github.com/lyriclay/lyriclay'>github.com/lyriclay/lyriclay</a>"
        )
        about.setOpenExternalLinks(True)
        lay.addRow("Acerca de:", about)

        return w

    # ─── Helpers ────────────────────────────────────────────────────────────────
    def _update_monitor_combo(self):
        self.monitor_combo.clear()
        self.monitor_combo.addItem("Primario")
        for i in range(1, 10):
            self.monitor_combo.addItem(f"Monitor {i}")
        # Add "Cursor monitor" option
        self.monitor_combo.addItem("Donde esté el cursor")

    def _on_setting_change(self):
        self._apply_to_settings()
        if self.preview:
            self.preview.update_font()

    def _update_setting(self, key: str, value):
        setattr(self.settings, key, value)
        self._on_setting_change()

    def _load_from_settings(self):
        s = self.settings
        # Display
        idx = self.font_combo.findText(s.display_font_family)
        if idx >= 0:
            self.font_combo.setCurrentIndex(idx)
        self.font_size.setValue(s.display_font_size)
        self.font_weight_slider.setValue(s.display_font_weight)
        self.text_opacity.setValue(int(s.display_text_opacity * 100))
        self.bg_opacity.setValue(int(s.display_bg_opacity * 100))
        self.bg_radius.setValue(s.display_bg_radius)
        self.outline_width.setValue(s.display_outline_width)
        self.lines_visible.setCurrentIndex(s.display_lines_visible - 1)
        self.color_text.btn.setColor(s.display_text_color)
        self.color_bg.btn.setColor(s.display_bg_color)
        self.color_outline.btn.setColor(s.display_outline_color)
        # Sync
        self.sync_offset.setValue(s.sync_offset_ms)
        self.offset_spin.setValue(s.sync_offset_ms)
        # Position
        self.margin_x.setValue(s.position_margin_x)
        self.margin_y.setValue(s.position_margin_y)
        self.monitor_combo.setCurrentIndex(s.position_monitor + 1)  # +1 because first is "Primario"
        # Karaoke
        self.karaoke_enabled.setChecked(s.karaoke_enabled)
        idx = self.karaoke_anim.findText(s.karaoke_animation)
        if idx >= 0:
            self.karaoke_anim.setCurrentIndex(idx)
        self.karaoke_prev_color.btn.setColor(s.karaoke_previous_color)
        # Behavior
        self.auto_hide.setChecked(s.behavior_auto_hide_paused)
        self.fade_songs.setChecked(s.behavior_fade_on_song_change)
        self.always_on_top.setChecked(s.behavior_always_on_top)
        self.fade_duration.setValue(s.fade_duration_ms)
        self.hotkey_toggle.setText(s.behavior_hotkey_toggle)
        self.hotkey_up.setText(s.behavior_hotkey_offset_up)
        self.hotkey_dn.setText(s.behavior_hotkey_offset_down)
        # Games
        self.borderless_enabled.setChecked(s.fullscreen_auto_borderless)
        self.games_list.clear()
        for g in s.fullscreen_games:
            self.games_list.addItem(g)
        # System
        self.start_minimized.setChecked(s.system_start_minimized)
        self.auto_start.setChecked(s.system_auto_start)
        self.check_updates.setChecked(s.system_check_updates)

    def _apply_to_settings(self):
        s = self.settings
        # Display
        s.display_font_family = self.font_combo.currentFont().family()
        s.display_font_size = self.font_size.value()
        s.display_font_weight = self.font_weight_slider.value()
        s.display_text_opacity = self.text_opacity.value() / 100
        s.display_bg_opacity = self.bg_opacity.value() / 100
        s.display_bg_radius = self.bg_radius.value()
        s.display_outline_width = self.outline_width.value()
        s.display_lines_visible = self.lines_visible.currentIndex() + 1
        s.display_text_color = self.color_text.btn._color
        s.display_bg_color = self.color_bg.btn._color
        s.display_outline_color = self.color_outline.btn._color
        # Sync
        s.sync_offset_ms = self.sync_offset.value()
        # Position
        s.position_margin_x = self.margin_x.value()
        s.position_margin_y = self.margin_y.value()
        monitor_idx = self.monitor_combo.currentIndex()
        s.position_monitor = monitor_idx - 1 if monitor_idx > 0 else 0
        # Karaoke
        s.karaoke_enabled = self.karaoke_enabled.isChecked()
        s.karaoke_animation = self.karaoke_anim.currentText()
        s.karaoke_previous_color = self.karaoke_prev_color.btn._color
        # Behavior
        s.behavior_auto_hide_paused = self.auto_hide.isChecked()
        s.behavior_fade_on_song_change = self.fade_songs.isChecked()
        s.behavior_always_on_top = self.always_on_top.isChecked()
        s.fade_duration_ms = self.fade_duration.value()
        # Games
        s.fullscreen_auto_borderless = self.borderless_enabled.isChecked()
        s.fullscreen_games = [
            self.games_list.item(i).text()
            for i in range(self.games_list.count())
        ]
        # System
        s.system_start_minimized = self.start_minimized.isChecked()
        s.system_auto_start = self.auto_start.isChecked()
        s.system_check_updates = self.check_updates.isChecked()

        if self.preview:
            self.preview.style = s
            self.preview.update_font()

    def _on_offset_change(self):
        val = self.offset_spin.value()
        self.sync_offset.setValue(val)

    def _on_accept(self):
        self._apply_to_settings()
        save_settings(self.settings)
        self.settings_changed.emit(self.settings)
        self.accept()

    def _on_apply(self):
        self._apply_to_settings()
        save_settings(self.settings)
        self.settings_changed.emit(self.settings)

    def _on_reset(self):
        self.settings = AppSettings()
        self._load_from_settings()
        self._on_setting_change()

    def _add_game(self):
        from PyQt6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, "Añadir juego", "Nombre del ejecutable (ej: LeagueClient.exe):")
        if ok and name.strip():
            self.games_list.addItem(name.strip())

    def _clear_cache(self):
        from PyQt6.QtWidgets import QMessageBox
        reply = QMessageBox.question(
            self, "Limpiar cache",
            "¿Eliminar todos los lyrics cacheados?\nEsta acción no se puede deshacer.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            try:
                cache_file = Path.home() / ".lyriclay" / "cache.db"
                if cache_file.exists():
                    cache_file.unlink()
                QMessageBox.information(self, "Cache", "Cache limpiado correctamente.")
            except Exception as e:
                QMessageBox.warning(self, "Error", f"No se pudo limpiar el cache: {e}")
