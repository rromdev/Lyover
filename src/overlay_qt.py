# LyricLay — Overlay Qt (Phase 4-5 — Polished)
"""
Overlay click-through via PyQt6 + Windows API.
Click-through real: WS_EX_TRANSPARENT (NO WA_TransparentForMouseEvents).
Karaoke palabra-por-palabra con 3 modos de animación.
Fade transitions con QGraphicsOpacityEffect.
Multi-monitor con seguimiento de cursor.
Alt+drag para mover libremente.
"""

from __future__ import annotations

import sys
import ctypes
from dataclasses import dataclass
from typing import Optional

from PyQt6.QtWidgets import QApplication, QLabel, QWidget
from PyQt6.QtCore import Qt, QTimer, QPoint, QRect, QEvent, pyqtSignal
from PyQt6.QtGui import (
    QFont, QColor, QPainter, QPen, QBrush,
    QPalette, QCursor, QKeyEvent, QMouseEvent,
    QPainterPath, QTextLayout, QFontMetrics,
)

user32 = ctypes.windll.user32

# ─── Windows API ───────────────────────────────────────────────────────────────
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE  = 0x08000000
WS_EX_LAYERED     = 0x00080000
SWP_NOMOVE        = 0x0002
SWP_NOSIZE        = 0x0001
SWP_NOZORDER      = 0x0004
SWP_FRAMECHANGED  = 0x0020
SWP_NOACTIVATE    = 0x0010


def _set_click_through(hwnd: int) -> bool:
    """Aplica WS_EX_TRANSPARENT para click-through real."""
    try:
        style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongPtrW(
            hwnd, GWL_EXSTYLE,
            style | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_LAYERED
        )
        user32.SetWindowPos(
            hwnd, 0, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOACTIVATE
        )
        return True
    except Exception:
        return False


# ─── OverlayStyle ──────────────────────────────────────────────────────────────
@dataclass
class OverlayStyle:
    font_family: str = "Segoe UI"
    font_size: int = 26
    font_weight: int = 50
    text_color: str = "#FFFFFF"
    outline_color: str = "#000000"
    outline_width: float = 1.0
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
    karaoke_prev_color: str = "#888888"
    karaoke_anim: str = "smooth"
    fade_ms: int = 400


ANCHORS = {
    "top-left":      (Qt.Corner.TopLeftCorner,     0,  0),
    "top-center":    (Qt.Corner.TopLeftCorner,      0.5, 0),
    "top-right":     (Qt.Corner.TopRightCorner,     1,  0),
    "center-left":   (Qt.Corner.TopLeftCorner,      0,  0.5),
    "center":        (Qt.Corner.TopLeftCorner,      0.5, 0.5),
    "center-right":  (Qt.Corner.TopRightCorner,     1,  0.5),
    "bottom-left":   (Qt.Corner.BottomLeftCorner,   0,  1),
    "bottom-center": (Qt.Corner.BottomLeftCorner,   0.5, 1),
    "bottom-right":  (Qt.Corner.BottomRightCorner,  1,  1),
}


# ─── KaraokeLabel ─────────────────────────────────────────────────────────────
class KaraokeLabel(QWidget):
    """
    Widget que renderiza texto con karaoke palabra-por-palabra.
    Usa QTextLayout para renderizado preciso de fuentes.
    """

    def __init__(self, style: OverlayStyle, parent: QWidget = None):
        super().__init__(parent)
        self.style = style
        self.words: list[tuple[str, bool]] = []
        self._anim_progress: float = 0.0
        self._anim_timer = QTimer()
        self._anim_timer.timeout.connect(self._anim_tick)

        # Cached
        self._cached_font: Optional[QFont] = None
        self._cached_fm: Optional[QFontMetrics] = None
        self._bg_color = QColor(style.bg_color)
        self._bg_color.setAlphaF(style.bg_opacity)
        self._text_color = QColor(style.text_color)
        self._text_color.setAlphaF(style.text_opacity)
        self._outline_color = QColor(style.outline_color)
        self._outline_color.setAlphaF(0.85)

    def _build_font(self) -> QFont:
        if self._cached_font is not None:
            return self._cached_font
        weight_map = {25: QFont.Weight.Light, 50: QFont.Weight.Normal, 75: QFont.Weight.Bold, 87: QFont.Weight.Black}
        w = weight_map.get(self.style.font_weight, QFont.Weight.Normal)
        self._cached_font = QFont(self.style.font_family, self.style.font_size, w)
        return self._cached_font

    def invalidate_font(self):
        self._cached_font = None
        self._cached_fm = None

    def set_words(self, words: list[tuple[str, bool]]):
        """Establece palabras con estado. Activa karaoke."""
        self.words = words
        if self.style.karaoke_anim == "smooth" and any(hl for _, hl in words if hl):
            self._anim_progress = 0.0
            self._anim_timer.start(16)
        else:
            self._anim_timer.stop()
            self._anim_progress = 1.0
        self.update()

    def set_text(self, text: str):
        """Texto plano sin karaoke."""
        self._anim_timer.stop()
        self.words = [(text, True)]
        self.update()

    def _anim_tick(self):
        self._anim_progress = min(1.0, self._anim_progress + 0.04)
        if self._anim_progress >= 1.0:
            self._anim_timer.stop()
        self.update()

    def paintEvent(self, event):
        if not self.words:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        font = self._build_font()
        painter.setFont(font)
        fm = QFontMetrics(font)

        # Background
        if self.style.bg_opacity > 0:
            painter.setBrush(QBrush(self._bg_color))
            painter.setPen(Qt.PenStyle.NoPen)
            r = self.style.bg_radius
            painter.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), r, r)

        # Text rendering
        x = self.style.bg_radius + 8
        y_base = self.rect().height() // 2 + self.style.font_size * 0.35 - fm.descent()

        for word, highlighted in self.words:
            is_active = highlighted and self._anim_progress < 1.0
            is_past = highlighted

            # Color
            if self.style.karaoke_enabled:
                if is_active:
                    color = self._text_color
                elif is_past:
                    color = QColor(self.style.karaoke_prev_color)
                    color.setAlphaF(self.style.text_opacity)
                else:
                    color = self._text_color
            else:
                color = self._text_color

            color.setAlphaF(self.style.text_opacity)

            # Outline
            if self.style.outline_width > 0:
                pen = QPen(self._outline_color)
                pen.setWidthF(self.style.outline_width)
                painter.setPen(pen)
                painter.drawText(QPoint(x + self.style.outline_width, int(y_base + self.style.outline_width)), word)

            # Fill
            painter.setPen(color)
            painter.drawText(QPoint(x, int(y_base)), word)

            # Underline mode
            if self.style.karaoke_anim == "underline" and highlighted:
                w = fm.horizontalAdvance(word)
                painter.setPen(QPen(color, max(2, self.style.font_size // 14)))
                painter.drawLine(int(x), int(y_base + 3), int(x + w * self._anim_progress), int(y_base + 3))

            x += fm.horizontalAdvance(word) + fm.horizontalAdvance(" ")


# ─── LyricOverlay ──────────────────────────────────────────────────────────────
class LyricOverlay(QWidget):
    """
    Overlay click-through con lyrics sincronizados.
    """
    visibility_changed = pyqtSignal(bool)
    position_changed = pyqtSignal(str)

    # VK_MENU = Alt key
    _VK_MENU = 0x12

    def __init__(self, style: OverlayStyle):
        super().__init__()
        self.style = style
        self._is_visible = True
        self._is_dragging = False
        self._drag_mode = False
        self._drag_start = QPoint()
        self._drag_offset = QPoint()

        self._setup_window()
        self._setup_ui()
        self._setup_fade()

        # Alt key polling for drag mode (WS_EX_TRANSPARENT blocks mouse events,
        # so we must poll and temporarily remove it when Alt is held)
        self._alt_timer = QTimer()
        self._alt_timer.timeout.connect(self._poll_alt_key)
        self._alt_timer.start(80)

    # ─── Window setup ─────────────────────────────────────────────────────────
    def _setup_window(self):
        screen = QApplication.primaryScreen()
        screen_geo = screen.geometry() if screen else None
        if screen_geo:
            self.setGeometry(screen_geo)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

        self._hwnd = int(self.winId())
        _set_click_through(self._hwnd)
        self._apply_position()

    def _setup_ui(self):
        self.labels: list[KaraokeLabel] = []
        for _ in range(self.style.lines_visible):
            lbl = KaraokeLabel(self.style, self)
            self.labels.append(lbl)
        self._position_widgets()

    def _setup_fade(self):
        from PyQt6.QtWidgets import QGraphicsOpacityEffect
        self._opacity_effect = QGraphicsOpacityEffect(self)
        self._opacity_effect.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity_effect)
        self._fade_timer = QTimer()
        self._fade_timer.timeout.connect(self._fade_step)
        self._fade_opacity: float = 1.0
        self._fade_target: float = 1.0
        self._fade_step_size: float = 0.0

    # ─── Position ──────────────────────────────────────────────────────────────
    def _apply_position(self):
        screen = self._active_screen()
        if not screen:
            return
        geo = screen.geometry()
        anchor_key = self.style.anchor
        ax_frac, ay_frac = 0.5, 1.0  # default: bottom-center

        if anchor_key in ANCHORS:
            ax_frac = ANCHORS[anchor_key][1]
            ay_frac = ANCHORS[anchor_key][2]

        cw = min(1400, geo.width() - self.style.margin_x * 2)
        ch = self._content_height()

        x = int(geo.x() + geo.width() * ax_frac - cw * ax_frac + self.style.margin_x * (1 if ax_frac == 0 else -1 if ax_frac == 1 else 0))
        y = int(geo.y() + geo.height() * ay_frac - ch * ay_frac + self.style.margin_y * (1 if ay_frac == 0 else -1))

        self.setGeometry(x, y, cw, ch)

    def _active_screen(self) -> Optional[QWidget]:
        if self.style.monitor == -1:
            cursor = QCursor.pos()
            for s in QApplication.screens():
                if s.geometry().contains(cursor):
                    return s
            return QApplication.primaryScreen()
        elif self.style.monitor < QApplication.screenCount():
            return QApplication.screens()[self.style.monitor]
        return QApplication.primaryScreen()

    def _content_height(self) -> int:
        n = len(self.labels)
        lh = self.style.font_size + 18
        sp = 6
        return lh * n + sp * (n - 1) + self.style.bg_radius * 2 + 8

    def _content_width(self) -> int:
        return min(1400, self.geometry().width())

    def _position_widgets(self):
        ch = self._content_height()
        lh = self.style.font_size + 18
        sp = 6
        n = len(self.labels)

        anchor_key = self.style.anchor
        if anchor_key.startswith("top"):
            start_y = self.style.bg_radius + 4
        elif anchor_key.startswith("center") and "top" not in anchor_key and "bottom" not in anchor_key:
            start_y = ch // 2 - (lh * n + sp * (n - 1)) // 2
        elif anchor_key.startswith("bottom"):
            start_y = ch - self.style.bg_radius - 4 - lh * n - sp * (n - 1)
        else:
            start_y = ch // 2 - (lh * n + sp * (n - 1)) // 2

        for i, lbl in enumerate(self.labels):
            lbl.setGeometry(0, start_y + i * (lh + sp), self.width(), lh)

    # ─── Fade ─────────────────────────────────────────────────────────────────
    def _fade_step(self):
        if abs(self._fade_opacity - self._fade_target) < 0.01:
            self._fade_opacity = self._fade_target
            self._fade_timer.stop()
            if self._fade_target == 0:
                super().setVisible(False)
        else:
            self._fade_opacity += self._fade_step_size
            self._fade_opacity = max(0.0, min(1.0, self._fade_opacity))

        self._opacity_effect.setOpacity(self._fade_opacity)

    def _start_fade(self, target: float):
        if self.style.fade_ms <= 0:
            self._fade_opacity = target
            self._opacity_effect.setOpacity(target)
            if target == 0:
                super().setVisible(False)
            return

        steps = 60
        interval = max(8, self.style.fade_ms // steps)
        self._fade_target = target
        self._fade_step_size = (target - self._fade_opacity) / steps
        self._fade_timer.start(interval)

    def set_visible(self, visible: bool, fade: bool = True):
        if visible == self._is_visible:
            return
        self._is_visible = visible

        if visible:
            super().setVisible(True)
            self._start_fade(1.0)
        else:
            if fade:
                self._start_fade(0.0)
            else:
                self._fade_opacity = 0.0
                self._opacity_effect.setOpacity(0.0)
                super().setVisible(False)

        self.visibility_changed.emit(visible)

    def toggle(self):
        self.set_visible(not self._is_visible)

    @property
    def is_visible_state(self) -> bool:
        return self._is_visible

    # ─── Text update ─────────────────────────────────────────────────────────
    def set_lines(self, texts: list[str]):
        """Actualiza líneas de texto plano."""
        for i, lbl in enumerate(self.labels):
            text = texts[i] if i < len(texts) else ""
            lbl.set_text(text) if text else lbl.set_text("")
        self._position_widgets()

    def set_karaoke_line(self, line_text: str, words: list[tuple[str, bool]]):
        """Actualiza primera línea con karaoke palabra-por-palabra."""
        if not self.labels:
            return
        self.labels[0].set_words(words) if words else self.labels[0].set_text(line_text)
        self._position_widgets()

    def set_next_line(self, text: str):
        if len(self.labels) > 1:
            self.labels[1].set_text(text)
            self._position_widgets()

    # ─── Style update ────────────────────────────────────────────────────────
    def update_style(self, style: OverlayStyle):
        old_n = len(self.labels)
        self.style = style

        if old_n != style.lines_visible:
            for lbl in self.labels:
                lbl.deleteLater()
            self.labels.clear()
            for _ in range(style.lines_visible):
                lbl = KaraokeLabel(style, self)
                self.labels.append(lbl)

        for lbl in self.labels:
            lbl.update()

        self._apply_position()
        self._position_widgets()

    # ─── Mouse / drag ────────────────────────────────────────────────────────
    def mousePressEvent(self, event: QMouseEvent):
        if event.modifiers() == Qt.KeyboardModifier.AltModifier:
            self._is_dragging = True
            self._drag_start = event.globalPosition().toPoint()
            self._drag_offset = self.pos() - self._drag_start
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._is_dragging:
            self.move(event.globalPosition().toPoint() + self._drag_offset)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._is_dragging:
            self._is_dragging = False
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    # ─── Alt key polling for drag ────────────────────────────────────────────
    def _poll_alt_key(self):
        """Poll Alt key state to enable/disable drag mode (bypasses WS_EX_TRANSPARENT)."""
        try:
            is_alt = bool(user32.GetAsyncKeyState(self._VK_MENU) & 0x8000)
            if is_alt and not self._drag_mode:
                self._enable_drag_mode()
            elif not is_alt and self._drag_mode and not self._is_dragging:
                self._disable_drag_mode()
        except Exception:
            pass

    def _enable_drag_mode(self):
        """Remove WS_EX_TRANSPARENT so mouse events reach the overlay."""
        self._drag_mode = True
        try:
            style = user32.GetWindowLongPtrW(self._hwnd, GWL_EXSTYLE)
            user32.SetWindowLongPtrW(
                self._hwnd, GWL_EXSTYLE,
                style & ~WS_EX_TRANSPARENT
            )
        except Exception:
            pass

    def _disable_drag_mode(self):
        """Re-apply WS_EX_TRANSPARENT after dragging."""
        self._drag_mode = False
        try:
            _set_click_through(self._hwnd)
        except Exception:
            pass

    def resizeEvent(self, event):
        self._position_widgets()
        super().resizeEvent(event)

    def showEvent(self, event):
        try:
            _set_click_through(self._hwnd)
        except Exception:
            pass
        super().showEvent(event)


# ─── Standalone demo ───────────────────────────────────────────────────────────
def run_demo():
    app = QApplication(sys.argv)

    style = OverlayStyle(
        font_size=30, text_color="#FFFFFF",
        bg_color="#0A0A0A", bg_opacity=0.5,
        lines_visible=2, anchor="bottom-center",
        karaoke_enabled=True, karaoke_anim="smooth",
    )

    overlay = LyricOverlay(style)
    overlay.show()

    demo = [
        ("Is this the real life?",
         [("Is ", False), ("this ", False), ("the ", False), ("real ", False), ("life?", True)]),
        ("Is this just fantasy?", None),
    ]
    idx = 0

    def advance():
        nonlocal idx
        line, words = demo[idx % len(demo)]
        overlay.set_karaoke_line(line, words) if words else overlay.set_lines([line, ""])
        idx += 1

    timer = QTimer()
    timer.timeout.connect(advance)
    timer.start(2500)
    advance()

    print("[*] LyricLay Overlay — Alt+drag | Ctrl+Q")
    sys.exit(app.exec())
