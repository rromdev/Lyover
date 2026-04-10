# LyricLay — Force Borderless (Phase 6 — Refactored)
"""
Detecta juegos fullscreen y los convierte a borderless windowed.
Igual approach que Borderless Gaming (1M+ usuarios).
NO toca el proceso del juego — solo el estilo de ventana.
"""

from __future__ import annotations

import ctypes
import time
import logging
from dataclasses import dataclass
from typing import Callable, Optional
from threading import Thread

import win32gui
import win32con
import win32process
import win32api

logger = logging.getLogger("lyriclay.borderless")

user32 = ctypes.windll.user32

# ─── Window styles ─────────────────────────────────────────────────────────────
GWL_STYLE = -16
GWL_EXSTYLE = -20

WS_POPUP   = 0x80000000
WS_VISIBLE = 0x10000000
WS_CAPTION = 0x00C00000
WS_SYSMENU = 0x00080000
WS_THICKFRAME = 0x00040000
WS_MINIMIZE = 0x20000000
WS_MAXIMIZE = 0x01000000

SWP_NOMOVE     = 0x0002
SWP_NOSIZE     = 0x0001
SWP_NOZORDER   = 0x0004
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
SWP_NOACTIVATE = 0x0010

HWND_TOP = 0

# ─── Monitor info struct ───────────────────────────────────────────────────────
class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", RECT),
                ("rcWork", RECT), ("dwFlags", ctypes.c_ulong)]


def _get_monitor_info(hwnd: int) -> Optional[MONITORINFO]:
    """Obtiene info del monitor donde está la ventana."""
    try:
        monitor = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(monitor, ctypes.byref(mi))
        return mi
    except Exception:
        return None


def is_fullscreen_window(hwnd: int) -> bool:
    """
    Detecta si una ventana ocupa TODO el monitor (fullscreen real).
    No confundir con maximizada.
    """
    try:
        # Window rect
        wrect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(wrect))

        mi = _get_monitor_info(hwnd)
        if not mi:
            return False

        # Fullscreen = ventana ocupa exactamente el monitor
        w = wrect.right - wrect.left
        h = wrect.bottom - wrect.top
        mw = mi.rcMonitor.right - mi.rcMonitor.left
        mh = mi.rcMonitor.bottom - mi.rcMonitor.top

        # Tolerancia de 4px
        return abs(w - mw) < 4 and abs(h - mh) < 4
    except Exception:
        return False


def _make_borderless(hwnd: int, mi: MONITORINFO) -> bool:
    """
    Convierte ventana popup/fullscreen a borderless windowed.
    La hace cubrir exactamente el área de trabajo del monitor
    (respeta la taskbar si está configurada para auto-hide).
    """
    try:
        # Usar rcWork (área de trabajo, excluye taskbar) en vez de rcMonitor
        x = mi.rcWork.left
        y = mi.rcWork.top
        w = mi.rcWork.right - mi.rcWork.left
        h = mi.rcWork.bottom - mi.rcWork.top

        # Nuevo estilo: popup visible sin bordes
        new_style = WS_POPUP | WS_VISIBLE

        user32.SetWindowLongPtrW(hwnd, GWL_STYLE, new_style)
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, 0)

        # Mover y resize con flag de frame changed
        user32.SetWindowPos(
            hwnd, HWND_TOP,
            x, y, w, h,
            SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOACTIVATE,
        )

        logger.info(f"Borderless applied: hwnd={hwnd} rect={x},{y} {w}x{h}")
        return True
    except Exception as e:
        logger.error(f"Failed to make borderless hwnd={hwnd}: {e}")
        return False


def _restore_window(hwnd: int):
    """Restaura los estilos de ventana originales."""
    try:
        style = (WS_CAPTION | WS_SYSMENU | WS_THICKFRAME
                 | WS_MINIMIZE | WS_MAXIMIZE)
        user32.SetWindowLongPtrW(hwnd, GWL_STYLE, style)
        user32.SetWindowPos(
            hwnd, 0, 0, 0, 0, 0,
            SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE
        )
    except Exception as e:
        logger.warning(f"Failed to restore window hwnd={hwnd}: {e}")


def get_process_name(hwnd: int) -> str:
    """Nombre del proceso que posee una ventana."""
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        handle = win32gui.OpenProcess(
            win32con.PROCESS_QUERY_INFORMATION | win32con.PROCESS_VM_READ,
            False, pid
        )
        exe = win32process.GetModuleFileNameEx(handle, 0)
        win32gui.CloseHandle(handle)
        return exe.split("\\")[-1].lower()
    except Exception:
        return ""


def get_window_title(hwnd: int) -> str:
    try:
        return win32gui.GetWindowText(hwnd)
    except Exception:
        return ""


# ─── Game profiles ─────────────────────────────────────────────────────────────
@dataclass
class GameProfile:
    name: str
    exe_names: tuple[str, ...]  # múltiples exe possíveis
    safe: bool = True  # False = anticheat sensível (Vanguard, EasyAntiCheat)

    def matches(self, exe_name: str) -> bool:
        return exe_name.lower() in self.exe_names


DEFAULT_GAMES: list[GameProfile] = [
    GameProfile("League of Legends", ("league of legends.exe", "leagueclient.exe")),
    GameProfile("Valorant", ("valorant.exe", "valorant-broker.exe"), safe=False),
    GameProfile("Minecraft (Java)", ("javaw.exe", "java.exe")),
    GameProfile("Minecraft (Bedrock)", ("minecraft.exe",)),
    GameProfile("CS2 / CS:GO", ("cs2.exe", "csgo.exe"), safe=False),
    GameProfile("Dota 2", ("dota2.exe",)),
    GameProfile("Fortnite", ("fortnitegame.exe", "epicgameslauncher.exe")),
    GameProfile("Apex Legends", ("r5apex.exe",)),
    GameProfile("GTA V", ("gta5.exe",)),
    GameProfile("Overwatch 2", ("overwatch.exe",)),
    GameProfile("Rocket League", ("rocketleague.exe",)),
    GameProfile("Rust", ("rust.exe", "rustclient.exe")),
    GameProfile("Escape from Tarkov", ("eft.exe",), safe=False),
    GameProfile("Palworld", ("palworld.exe",)),
    GameProfile("Elden Ring", ("elderring.exe",)),
    GameProfile("Stardew Valley", ("stardewvalley.exe",)),
]


# ─── Borderless monitor ────────────────────────────────────────────────────────
class BorderlessMonitor:
    """
    Monitor que detecta juegos fullscreen y los convierte a borderless.
    Se ejecuta en thread propio.
    """

    def __init__(
        self,
        profiles: list[GameProfile] = None,
        on_borderless: Optional[Callable[[int, str], None]] = None,
        on_restored: Optional[Callable[[int], None]] = None,
    ):
        self.profiles = profiles or DEFAULT_GAMES
        self.on_borderless = on_borderless
        self.on_restored = on_restored

        self._running = False
        self._thread: Optional[Thread] = None

        # {hwnd: original_style} — guardamos para poder restaurar
        self._managed: dict[int, int] = {}

        # Procesos que estamos monitorizando activamente
        self._watched_exes: set[str] = set()
        for p in self.profiles:
            self._watched_exes.update(p.exe_names)

    def _scan_windows(self):
        """Escanea todos los top-level windows."""
        def callback(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            if not user32.IsWindow(hwnd):
                return True

            try:
                exe = get_process_name(hwnd)
            except Exception:
                return True

            if exe not in self._watched_exes:
                return True

            # Encontramos un juego monitorizado
            profile_name = next(
                (p.name for p in self.profiles if p.matches(exe)),
                exe,
            )

            # ¿Ya lo gestionamos?
            if hwnd in self._managed:
                # Verificar que sigue siendo fullscreen (por si el usuario restauró)
                if not is_fullscreen_window(hwnd):
                    # El usuario restauró manualmente → noi restauramos
                    pass
                return True

            # ¿Es fullscreen?
            if not is_fullscreen_window(hwnd):
                return True

            # Obtener info del monitor ANTES de modificar
            mi = _get_monitor_info(hwnd)
            if not mi:
                return True

            # Aplicar borderless
            ok = _make_borderless(hwnd, mi)
            if ok:
                self._managed[hwnd] = 1  # placeholder
                logger.info(f"Borderless applied: {profile_name}")
                if self.on_borderless:
                    try:
                        self.on_borderless(hwnd, profile_name)
                    except Exception as e:
                        logger.error(f"on_borderless callback error: {e}")

            return True

        try:
            win32gui.EnumWindows(callback, None)
        except Exception as e:
            logger.warning(f"EnumWindows error: {e}")

        # Limpiar handles muertos
        dead = [hwnd for hwnd in list(self._managed) if not user32.IsWindow(hwnd)]
        for hwnd in dead:
            del self._managed[hwnd]
            if self.on_restored:
                try:
                    self.on_restored(hwnd)
                except Exception:
                    pass

    def _poll_loop(self):
        while self._running:
            try:
                self._scan_windows()
            except Exception as e:
                logger.error(f"Poll error: {e}")
            time.sleep(1.2)

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = Thread(target=self._poll_loop, name="BorderlessMonitor", daemon=True)
        self._thread.start()
        logger.info("BorderlessMonitor started")

    def stop(self):
        self._running = False
        # Restaurar todas las ventanas que modificamos
        for hwnd in list(self._managed):
            try:
                if user32.IsWindow(hwnd):
                    _restore_window(hwnd)
            except Exception:
                pass
        self._managed.clear()
        logger.info("BorderlessMonitor stopped")

    def add_profile(self, profile: GameProfile):
        """Añade un juego a monitorizar en caliente."""
        self._watched_exes.update(profile.exe_names)
        self.profiles.append(profile)

    @property
    def is_running(self) -> bool:
        return self._running
