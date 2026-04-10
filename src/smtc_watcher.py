# LyricLay — SMTC Watcher (Phase 1 — Polished + pywin32)
"""
Detecta canción + posición en tiempo real via Windows SMTC.
Usa win32com (pywin32) — más compatible que comtypes.

Requiere: Windows 10 1809+, pywin32
"""

from __future__ import annotations

import time
import logging
import threading
import atexit
from dataclasses import dataclass
from typing import Optional, Callable

logger = logging.getLogger("lyriclay.smtc")

# ─── Data model ────────────────────────────────────────────────────────────────
@dataclass
class NowPlaying:
    title: str
    artist: str
    album: Optional[str]
    position_ms: int
    duration_ms: int
    is_playing: bool
    source_app: str

    def __bool__(self) -> bool:
        return bool(self.title and self.title not in ("Unknown", ""))

    def is_same_song(self, other: "NowPlaying") -> bool:
        return self.title == other.title and self.artist == other.artist


# ─── Thread-local COM init ─────────────────────────────────────────────────────
_COM_THREADS: set[int] = set()
_COM_LOCK = threading.Lock()


def _init_com_thread():
    tid = threading.get_ident()
    if tid in _COM_THREADS:
        return
    with _COM_LOCK:
        if tid not in _COM_THREADS:
            try:
                import pythoncom
                pythoncom.CoInitialize()
                _COM_THREADS.add(tid)
                atexit.register(lambda: _COM_THREADS.discard(tid))
            except Exception:
                pass


# ─── SMTC via pywin32 ─────────────────────────────────────────────────────────
def _get_smtc_manager():
    """
    Obtiene el GlobalSystemMediaTransportControlsSessionManager
    via pywin32 DispatchWithEvent.
    """
    _init_com_thread()

    try:
        import win32com.client
        from win32com.client import Dispatch

        # GUID del GlobalSystemMediaTransportControlsSessionManager
        CLSID = "{3E3D36E0-2D16-4CDF-BF5C-86D76FA0292F}"

        # Intentar como IDispatch (la mayoría de sistemas)
        mgr = Dispatch(CLSID)
        return mgr

    except Exception as e:
        logger.error(f"SMTC Dispatch failed: {e}")
        raise RuntimeError(f"SMTC init failed: {e}")


def _get_active_session(manager) -> Optional[object]:
    """Obtiene la sesión SMTC activa."""
    try:
        session = manager.GetCurrentSession()
        if session:
            return session
    except Exception:
        pass

    try:
        return manager.GetSessionAtIndex(0)
    except Exception:
        return None


def _session_to_nowplaying(session) -> Optional[NowPlaying]:
    """Convierte SMTC session → NowPlaying."""
    if session is None:
        return None

    title = artist = album = "Unknown"
    position_ms = duration_ms = 0
    is_playing = False
    source_app = "unknown"

    # ── Playback info ──────────────────────────────────────────────────────
    try:
        info = session.GetPlaybackInfo()
        status = info.PlaybackStatus  # 0=Stopped, 1=Playing, 2=Paused
        is_playing = (status == 1)
    except Exception:
        pass

    # ── Timeline ─────────────────────────────────────────────────────────
    try:
        timeline = session.GetTimelineProperties()
        if timeline:
            pos = timeline.Position
            end = timeline.EndTime
            # Position y EndTime son objetos con .Duration en 100-ns units
            if hasattr(pos, 'Duration'):
                position_ms = int(pos.Duration / 10_000)
            if hasattr(end, 'Duration'):
                duration_ms = int(end.Duration / 10_000)
    except Exception:
        pass

    # ── Media properties ──────────────────────────────────────────────────
    try:
        # Try async first
        media_props = session.TryGetMediaPropertiesAsync()
        media_props.Wait(2000)
        media = media_props.GetResults()
        title = str(media.Title).strip() if media.Title else "Unknown"
        artist = str(media.Artist).strip() if media.Artist else "Unknown"
        album_raw = media.AlbumTitle
        album = str(album_raw).strip() if album_raw else None
    except Exception:
        pass

    # ── Session ID ─────────────────────────────────────────────────────────
    try:
        source_app = str(session.SessionId)[:32]
    except Exception:
        pass

    np = NowPlaying(
        title=title,
        artist=artist,
        album=album,
        position_ms=max(0, position_ms),
        duration_ms=max(0, duration_ms),
        is_playing=is_playing,
        source_app=source_app,
    )

    return np if np else None


# ─── Polling engine ───────────────────────────────────────────────────────────
class SMTCEPoll:
    """
    Poll SMTC cada `interval_ms` ms.
    """
    POS_NOTIFY_THRESHOLD_MS = 500

    def __init__(
        self,
        interval_ms: int = 300,
        callback: Optional[Callable[[Optional[NowPlaying]], None]] = None,
        music_filter=None,
    ):
        self.interval_ms = interval_ms
        self.callback = callback
        self.music_filter = music_filter
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._last_np: Optional[NowPlaying] = None
        self._last_notified_pos: int = -1

    def _poll_loop(self):
        _init_com_thread()
        manager = None

        while self._running:
            try:
                if manager is None:
                    manager = _get_smtc_manager()

                session = _get_active_session(manager)
                np = _session_to_nowplaying(session)

                # Apply music filter
                if np is not None and self.music_filter is not None:
                    result = self.music_filter.filter(np)
                    if not result.is_accepted:
                        if self._last_np is not None:
                            self._last_np = None
                            if self.callback:
                                self.callback(None)
                        time.sleep(self.interval_ms / 1000)
                        continue

                # Handle stop signal (song ended / nothing playing)
                if np is None:
                    if self._last_np is not None:
                        self._last_np = None
                        self._last_notified_pos = -1
                        if self.callback:
                            self.callback(None)
                    time.sleep(self.interval_ms / 1000)
                    continue

                # Should notify?
                notify = self._should_notify(np)
                if notify is not None:
                    self._last_np = notify
                    self._last_notified_pos = notify.position_ms
                    if self.callback:
                        self.callback(notify)

            except RuntimeError:
                if self._last_np is not None:
                    self._last_np = None
                    if self.callback:
                        self.callback(None)
                manager = None  # Force reinit next loop

            except Exception as e:
                logger.debug(f"Poll error: {e}")

            time.sleep(self.interval_ms / 1000)

    def _should_notify(self, np: Optional[NowPlaying]) -> Optional[NowPlaying]:
        if np is None:
            return None  # already handled in poll loop

        if self._last_np is None:
            return np

        if not np.is_same_song(self._last_np):
            return np

        if abs(np.position_ms - self._last_notified_pos) >= self.POS_NOTIFY_THRESHOLD_MS:
            self._last_notified_pos = np.position_ms
            return np

        return None

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, name="SMTC-Poll", daemon=True)
        self._thread.start()
        logger.info("SMTC poller started")

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
            self._thread = None
        logger.info("SMTC poller stopped")

    @property
    def is_running(self) -> bool:
        return self._running


# ─── CLI demo ─────────────────────────────────────────────────────────────────
def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s"
    )
    print("[*] LyricLay SMTC Watcher\n")

    last_song = ""

    def on_change(np: Optional[NowPlaying]):
        nonlocal last_song

        if np is None:
            print("\n── 🔇 Detenido ──")
            last_song = ""
            return

        if np.title != last_song:
            last_song = np.title
            print(f"\n\n▶ {np.title} — {np.artist}")
            print(f"  Duración: {np.duration_ms // 60000}:{np.duration_ms % 60000 // 1000:02d}")

        p = np.position_ms / 1000
        d = np.duration_ms / 1000
        mins_p, secs_p = int(p // 60), int(p % 60)
        mins_d, secs_d = int(d // 60), int(d % 60)
        bar = "━" * min(int(p / d * 20), 20) if d > 0 else ""
        icon = "▶" if np.is_playing else "⏸"
        print(f"\r  [{mins_p:02d}:{secs_p:02d}/{mins_d:02d}:{secs_d:02d}] {bar:<20} {icon}  ", end="", flush=True)

    poller = SMTCEPoll(interval_ms=300, callback=on_change)
    poller.start()

    try:
        while poller.is_running:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[!] Saliendo...")
        poller.stop()


if __name__ == "__main__":
    main()
