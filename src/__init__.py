# LyricLay — Main Application (Phase 5 — Polished)
"""
Integración completa: SMTC → lyrics fetch → sync → overlay → tray → settings.
Hotkey global via RegisterHotKey + message-only window (robusto).
"""

from __future__ import annotations

import sys
import os
import asyncio
import threading
import logging
import atexit
import ctypes
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QMessageBox, QWidget
from PyQt6.QtCore import QTimer, Qt, QObject, QEvent, pyqtSignal, QMetaObject, Q_ARG
from PyQt6.QtGui import QKeySequence, QCloseEvent

from .smtc_watcher import SMTCEPoll, NowPlaying
from .lyrics_engine import get_lyrics, SongLyrics, get_current_line, get_active_words
from .overlay_qt import LyricOverlay, OverlayStyle
from .borderless import BorderlessMonitor
from .music_filter import MusicFilter
from .settings_gui import SettingsWindow, AppSettings, load_settings, save_settings

logger = logging.getLogger("lyriclay")


# ─── Global hotkey manager via Win32 ───────────────────────────────────────────
class GlobalHotkeyManager(QObject):
    """
    Gestiona hotkeys globales usando RegisterHotKey de win32api.
    Se integra con el message loop de Qt via QAbstractEventDispatcher.
    """
    hotkey_toggle = pyqtSignal()
    hotkey_offset_up = pyqtSignal()
    hotkey_offset_down = pyqtSignal()

    MOD_NONE = 0
    MOD_ALT = 0x0001
    MOD_CTRL = 0x0002
    MOD_SHIFT = 0x0004
    MOD_NOREPEAT = 0x4000

    HOTKEYS = [
        (1, MOD_NONE, 0x78),   # F9  → toggle
        (2, MOD_NONE, 0x79),   # F10 → offset up
        (3, MOD_NONE, 0x7A),   # F11 → offset down
    ]

    WM_HOTKEY = 0x0312

    def __init__(self, parent: QWidget = None):
        super().__init__(parent)
        self._widget = parent or QWidget()
        self._registered: dict[int, int] = {}  # id → vk
        self._native_event_filter_installed = False

        # Install Qt native event filter (works for all widgets in the app)
        if parent:
            parent.installEventFilter(self)
            self._native_event_filter_installed = True

        self._register_hotkeys()

    def _register_hotkeys(self):
        """Registra todos los hotkeys via win32api.RegisterHotKey."""
        try:
            import win32api
            import win32con
            for hid, mod, vk in self.HOTKEYS:
                try:
                    win32api.RegisterHotKey(
                        int(self._widget.winId()) if self._widget else 0,
                        hid,
                        mod | win32con.MOD_NOREPEAT,
                        vk,
                    )
                    self._registered[hid] = vk
                    logger.info(f"Hotkey registered: id={hid} vk={vk}")
                except Exception as e:
                    logger.warning(f"Failed to register hotkey id={hid} vk={vk}: {e}")
        except ImportError:
            logger.warning("win32api not available — hotkeys disabled")

    def _unregister_hotkeys(self):
        """Desregistra todos los hotkeys."""
        try:
            import win32api
            for hid in self._registered:
                try:
                    win32api.UnregisterHotKey(
                        int(self._widget.winId()) if self._widget else 0, hid
                    )
                except Exception:
                    pass
        except ImportError:
            pass
        self._registered.clear()

    def eventFilter(self, obj, event: QEvent) -> bool:
        """Intercepta eventos de teclado para detectar hotkeys globales."""
        if event.type() == QEvent.Type.KeyPress:
            # F9/F10/F11 con Alt (Alt+drag es para mover overlay)
            key = event.key()
            modifiers = event.modifiers()
            if modifiers == Qt.KeyboardModifier.NoModifier:
                if key == Qt.Key.Key_F9:
                    self.hotkey_toggle.emit()
                    return True
                elif key == Qt.Key.Key_F10:
                    self.hotkey_offset_up.emit()
                    return True
                elif key == Qt.Key.Key_F11:
                    self.hotkey_offset_down.emit()
                    return True
        return super().eventFilter(obj, event)

    def __del__(self):
        self._unregister_hotkeys()


# ─── LyricLayApp ──────────────────────────────────────────────────────────────
class LyricLayApp(QObject):
    """
    Aplicación principal.
    Orchestrates: SMTC → lyrics fetch → sync → overlay → tray → settings.
    """
    # Signal emitted from SMTC background thread → processed in main thread
    _smtc_update = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.settings = load_settings()

        # ── QApplication ────────────────────────────────────────────────────
        self.app = QApplication(sys.argv)
        self.app.setApplicationName("LyricLay")
        self.app.setApplicationDisplayName("LyricLay")
        self.app.setApplicationVersion("1.0.0")
        self.app.setQuitOnLastWindowClosed(False)
        self.app.setAttribute(Qt.ApplicationAttribute.AA_UseHighDpiPixmaps)

        # ── Overlay (must be created before hotkey manager) ────────────────
        self.overlay_style = self._settings_to_overlay_style()
        self.overlay = LyricOverlay(self.overlay_style)
        self.overlay.show()

        # ── Hotkey manager ────────────────────────────────────────────────
        self.hotkeys = GlobalHotkeyManager(parent=self.overlay)
        self.hotkeys.hotkey_toggle.connect(self._on_toggle)
        self.hotkeys.hotkey_offset_up.connect(self._on_offset_up)
        self.hotkeys.hotkey_offset_down.connect(self._on_offset_down)

        # ── SMTC + Music Filter ──────────────────────────────────────────
        self.music_filter = MusicFilter()
        self.smct_poll = SMTCEPoll(
            interval_ms=300,
            callback=self._on_smtc,  # called from bg thread — emits signal only
            music_filter=self.music_filter,
        )
        # Process SMTC updates in the main thread (Qt thread-safe)
        self._smtc_update.connect(self._process_smtc, Qt.ConnectionType.QueuedConnection)

        # ── Borderless ────────────────────────────────────────────────────
        self.borderless: BorderlessMonitor | None = None
        if self.settings.fullscreen_auto_borderless:
            self._start_borderless()

        # ── Tray ─────────────────────────────────────────────────────────
        self.tray = self._build_tray()

        # ── State ─────────────────────────────────────────────────────────
        self.current_lyrics: SongLyrics | None = None
        self.current_np: NowPlaying | None = None
        self.last_song_key: str = ""
        self.is_fetching: bool = False
        self._temp_offset: int = 0  # offset temporal (F10/F11)
        self._temp_offset_saved: bool = True  # si el offset temporal diff del setting

        # ── Sync timer ────────────────────────────────────────────────────
        self._sync_timer = QTimer()
        self._sync_timer.timeout.connect(self._sync_overlay)

        # ── Cleanup on exit ────────────────────────────────────────────────
        self.app.aboutToQuit.connect(self._cleanup)
        atexit.register(self._cleanup)

        logger.info("LyricLay ready")

    # ─── Settings → OverlayStyle ────────────────────────────────────────────
    def _settings_to_overlay_style(self) -> OverlayStyle:
        s = self.settings
        return OverlayStyle(
            font_family=s.display_font_family,
            font_size=s.display_font_size,
            font_weight=s.display_font_weight,
            text_color=s.display_text_color,
            outline_color=s.display_outline_color,
            outline_width=float(s.display_outline_width),
            text_opacity=s.display_text_opacity,
            bg_color=s.display_bg_color,
            bg_opacity=s.display_bg_opacity,
            bg_radius=s.display_bg_radius,
            lines_visible=s.display_lines_visible,
            offset_ms=s.sync_offset_ms,
            anchor=s.position_anchor,
            margin_x=s.position_margin_x,
            margin_y=s.position_margin_y,
            monitor=s.position_monitor,
            karaoke_enabled=s.karaoke_enabled,
            karaoke_prev_color=s.karaoke_previous_color,
            karaoke_anim=s.karaoke_animation,
            fade_ms=s.fade_duration_ms,
        )

    # ─── Tray ──────────────────────────────────────────────────────────────
    def _build_tray(self):
        from PyQt6.QtWidgets import QSystemTrayIcon, QMenu, QAction
        from PyQt6.QtGui import QIcon, QPainter, QColor, QFont, QPixmap

        # Generate icon
        size = 32
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor("#4A90D9"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(2, 2, 28, 28)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        p.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "L")
        p.end()

        icon = QIcon(pixmap)
        tray = QSystemTrayIcon(icon, self.app)

        menu = QMenu()

        def add_action(text, slot, shortcut=None):
            a = QAction(text, menu)
            if shortcut:
                a.setShortcut(QKeySequence(shortcut))
            a.triggered.connect(slot)
            menu.addAction(a)
            return a

        add_action("Mostrar / Ocultar", self._on_toggle, "F9")
        add_action("Configuración...", self._on_settings)
        menu.addSeparator()
        add_action("Limpiar cache lyrics", self._clear_cache)
        menu.addSeparator()
        add_action("Salir", self._on_quit, "Ctrl+Q")

        tray.setContextMenu(menu)
        tray.setToolTip("LyricLay")
        tray.setVisible(True)

        return tray

    # ─── SMTC callback (background thread) ────────────────────────────────
    def _on_smtc(self, np: NowPlaying | None):
        """Called from SMTC background thread. Only emits signal — no Qt calls here."""
        self._smtc_update.emit(np)

    # ─── SMTC processing (main thread via QueuedConnection) ───────────────
    def _process_smtc(self, np: NowPlaying | None):
        """Processes SMTC updates in the main Qt thread."""
        if np is None:
            self.overlay.set_visible(False, fade=True)
            self._sync_timer.stop()
            return

        self.current_np = np
        song_key = f"{np.title}|{np.artist}"

        if song_key != self.last_song_key:
            self.last_song_key = song_key
            self._fetch_lyrics(np.title, np.artist, np.duration_ms)
        else:
            if np.is_playing and self.current_lyrics:
                self.overlay.set_visible(True, fade=False)
                if not self._sync_timer.isActive():
                    self._sync_timer.start(50)
            elif not np.is_playing:
                if self.settings.behavior_auto_hide_paused:
                    self.overlay.set_visible(False, fade=True)
                self._sync_timer.stop()

    def _fetch_lyrics(self, title: str, artist: str, duration_ms: int):
        if self.is_fetching:
            return
        self.is_fetching = True

        def do():
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                lyrics = loop.run_until_complete(
                    get_lyrics(title, artist, duration_ms, use_cache=True)
                )
                loop.close()

                if lyrics:
                    self.current_lyrics = lyrics
                    logger.info(f"Lyrics: {title} — {artist} ({len(lyrics.lines)} lines, {lyrics.source})")
                    pos = self.current_np.position_ms if self.current_np else 0
                    # Schedule UI update on main thread
                    self._smtc_update.emit(self.current_np)
                    # Start sync timer (will be started by _process_smtc on next emit)
                else:
                    logger.info(f"No lyrics: {title} — {artist}")
                    self.overlay.set_visible(False)

            except Exception as e:
                logger.error(f"Lyrics fetch error: {e}")
            finally:
                self.is_fetching = False

        threading.Thread(target=do, name="LyricsFetch", daemon=True).start()

    def _update_overlay(self, lyrics: SongLyrics, pos: int, fade: bool = False):
        """Single method to update overlay text. Used by both initial show and sync timer."""
        eff_offset = self.settings.sync_offset_ms + self._temp_offset
        curr, nxt = get_current_line(lyrics, pos + eff_offset)

        if not curr:
            return

        if self.settings.karaoke_enabled and curr.has_word_timing:
            words = get_active_words(curr, pos + eff_offset)
            self.overlay.set_karaoke_line(curr.text, words)
        else:
            self.overlay.set_lines([curr.text, nxt.text if nxt else ""])

        if nxt:
            self.overlay.set_next_line(nxt.text)

        if fade:
            self.overlay.set_visible(True, fade=True)

    def _sync_overlay(self):
        """Sync timer tick — called every 50ms in main thread."""
        if not self.current_np or not self.current_lyrics:
            return
        self._update_overlay(self.current_lyrics, self.current_np.position_ms)

    # ─── Hotkey handlers ───────────────────────────────────────────────────
    def _on_toggle(self):
        self.overlay.toggle()
        logger.debug(f"Toggle: visible={self.overlay.is_visible_state}")

    def _on_offset_up(self):
        self._temp_offset += 100
        logger.info(f"Offset +100ms → total={self.settings.sync_offset_ms + self._temp_offset}ms")

    def _on_offset_down(self):
        self._temp_offset -= 100
        logger.info(f"Offset -100ms → total={self.settings.sync_offset_ms + self._temp_offset}ms")

    # ─── Tray handlers ─────────────────────────────────────────────────────
    def _on_settings(self):
        win = SettingsWindow(self.settings, self.overlay)
        win.settings_changed.connect(self._on_settings_changed)
        win.exec()

    def _on_settings_changed(self, new_settings: AppSettings):
        self.settings = new_settings
        new_style = self._settings_to_overlay_style()
        self.overlay.update_style(new_style)
        self.overlay_style = new_style

        if new_settings.fullscreen_auto_borderless:
            if not self.borderless:
                self._start_borderless()
        else:
            if self.borderless:
                self.borderless.stop()
                self.borderless = None

        logger.info("Settings applied")

    def _on_quit(self):
        self._cleanup()
        self.app.quit()

    def _clear_cache(self):
        try:
            cache_file = Path.home() / ".lyriclay" / "cache.db"
            if cache_file.exists():
                cache_file.unlink()
            QMessageBox.information(
                self.overlay, "LyricLay",
                "Cache de lyrics limpiado."
            )
            logger.info("Cache cleared")
        except Exception as e:
            QMessageBox.warning(self.overlay, "LyricLay", f"Error: {e}")

    # ─── Borderless ────────────────────────────────────────────────────────
    def _start_borderless(self):
        self.borderless = BorderlessMonitor(
            on_borderless=lambda hwnd, name: logger.info(f"Borderless: {name}"),
        )
        self.borderless.start()
        logger.info("Borderless monitor started")

    # ─── Cleanup ───────────────────────────────────────────────────────────
    def _cleanup(self):
        logger.info("Cleanup...")
        self._sync_timer.stop()
        self.smct_poll.stop()
        if self.borderless:
            self.borderless.stop()
        save_settings(self.settings)
        logger.info("Cleanup done")

    # ─── Run ───────────────────────────────────────────────────────────────
    def run(self):
        self.smct_poll.start()
        logger.info("LyricLay running — F9: toggle | F10/F11: offset | Alt+drag: move")
        return self.app.exec()


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(Path.home() / ".lyriclay" / "lyriclay.log", mode="a"),
            logging.StreamHandler(),
        ],
    )

    # Suppress Qt platform plugin warnings
    os.environ.setdefault("QT_LOGGING_RULES", "*.debug=false")

    try:
        app = LyricLayApp()
        sys.exit(app.run())
    except Exception as e:
        logger.error(f"Fatal: {e}", exc_info=True)
        input("Press Enter to exit...")
        sys.exit(1)
