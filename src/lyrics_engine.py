# LyricLay — Lyrics Engine (Phase 2 — Polished)
"""
Title Parser: limpia títulos de YouTube/etc ("feat.", "(Official Video)", etc.)
Lyrics Engine: fetch desde lrclib.net + fallback.
Cache SQLite local con deduplicación.
Retry con backoff exponencial.
"""

from __future__ import annotations

import re
import asyncio
import sqlite3
import time
import hashlib
import logging
from pathlib import Path
from dataclasses import dataclass
from typing import Optional, Literal

import httpx

logger = logging.getLogger("lyriclay.lyrics")

# ─── Config ───────────────────────────────────────────────────────────────────
CACHE_DB = Path.home() / ".lyriclay" / "cache.db"
LRCLIB_NET = "https://lrclib.net"
USER_AGENT = "LyricLay/1.0"

# ─── Data models ───────────────────────────────────────────────────────────────
@dataclass
class WordTiming:
    word: str
    start_ms: int
    end_ms: int  # 0 = unknown

    def is_active(self, pos_ms: int) -> bool:
        return self.start_ms <= pos_ms < (self.end_ms or self.start_ms + 2000)

    def is_past(self, pos_ms: int) -> bool:
        return pos_ms >= self.start_ms


@dataclass
class LRCLine:
    timestamp_ms: int
    text: str
    words: list[WordTiming] = None

    def __post_init__(self):
        if self.words is None:
            self.words = []

    @property
    def has_word_timing(self) -> bool:
        return len(self.words) > 0


@dataclass
class SongLyrics:
    title: str
    artist: str
    album: Optional[str]
    lines: list[LRCLine]
    source: Literal["lrclib", "genius", "cache"]  # noqa: F821
    duration_ms: int
    synced_by: Optional[str] = None

    @property
    def instrumental(self) -> bool:
        return all(l.text.strip() in ("", "♪", "♫", "🎵") for l in self.lines)


# ─── Title Parser ─────────────────────────────────────────────────────────────
_YT_CLEAN_RULES: list[tuple[re.Pattern, str]] = [
    # YouTube quality tags
    (re.compile(r'\b(?:HD|HQ|SQ|4K|1080[pP]|720[pP]|480[pP]|360[pP]|240[pP])\b', re.I), ""),
    # YouTube video type tags
    (re.compile(r'\b(?:MV|Official\s*Video|Music\s*Video|Official\s*Audio|Lyric\s*Video|Lyrics?\s*Video|Visualizer|Audio\s+Only)\b', re.I), ""),
    # Spanish/espanol tags
    (re.compile(r'\b(?:Video\s*Oficial|Vídeo\s*Oficial|Audio\s*Oficial|Letra(?:s)?(?:\s*Oficial)?)\b', re.I), ""),
    # Collaboration / producer tags
    (re.compile(r'\b(?:ft?|feat(?:uring)?|with|vs\.?|versus|prod\.?(?:by)?)\s*\S.*?(?=\s*[-(–—]|\s*$)', re.I), ""),
    # Remix/edit variants
    (re.compile(r'\b(?:Remix|Edit|Version|Demo|Acoustic|Live|Cover|Switch)\b', re.I), ""),
    # Parenthetical with bad content
    (re.compile(r'\([^)]*\b(?:Official|Video|Audio|Lyric|HQ|HD|SQ|MV)\b[^)]*\)', re.I), ""),
    (re.compile(r'\[[^\]]*\b(?:Official|Video|Audio|Lyric|HQ|HD|SQ|MV)\b[^\]]*\]', re.I), ""),
    # Empty parens/brackets
    (re.compile(r'\(\s*\)'), ""),
    (re.compile(r'\[\s*\]'), ""),
    # Trailing separators
    (re.compile(r'\s*[-–——|]\s*.+?$'), ""),
    # Whitespace collapse
    (re.compile(r'\s{2,}'), " "),
]


def clean_title(raw: str) -> str:
    """
    Limpia títulos de YouTube / Spotify / SoundCloud.
    Ejemplo:
    "Bohemian Rhapsody (Official Video Remastered) - Queen" → "Bohemian Rhapsody - Queen"
    """
    if not raw:
        return ""

    result = raw.strip()

    for pattern, replacement in _YT_CLEAN_RULES:
        result = pattern.sub(replacement, result)

    # Limpiar residuos de separadores al final
    result = re.sub(r'\s*[-–——|]\s*$', "", result).strip()

    return result if result else raw.strip()


# ─── LRC Parser ───────────────────────────────────────────────────────────────
_LINE_TS_RE = re.compile(r'\[(\d{1,3}):(\d{2}(?:\.\d{1,3})?)\](.*)')
_WORD_TS_RE = re.compile(r'<(\d{1,3}):(\d{2}(?:\.\d{1,3})?)>')


def _ms(m: re.Match) -> int:
    return int(m.group(1)) * 60_000 + int(float(m.group(2)) * 1000)


def _parse_word_timing(text: str) -> tuple[str, list[WordTiming]]:
    """
    Parsea <mm:ss.xx>word-timing inline.
    Retorna (texto_limpio, [WordTiming, ...]).
    """
    parts: list[str] = []
    words: list[WordTiming] = []
    last_end_ms = 0

    for chunk in re.split(r'(<[^>]+>)', text):
        wm = re.match(r'<(\d{1,3}):(\d{2}(?:\.\d{1,3})?)>(.*)', chunk)
        if wm:
            start_ms = int(wm.group(1)) * 60_000 + int(float(wm.group(2)) * 1000)
            word_text = wm.group(3)
            words.append(WordTiming(word=word_text, start_ms=start_ms, end_ms=0))
            parts.append(word_text)
        else:
            parts.append(chunk)

    if not words:
        return text, []

    # Asignar end_ms
    for i, w in enumerate(words):
        if i + 1 < len(words):
            w.end_ms = words[i + 1].start_ms
        else:
            w.end_ms = w.start_ms + 2000  # fallback: 2s

    return "".join(parts).strip(), words


def parse_lrc(lrc_text: str) -> list[LRCLine]:
    """
    Parsea texto LRC completo.
    Soporta timestamps de línea y word-timing inline.
    Deduplica timestamps idénticos.
    """
    lines: list[LRCLine] = []
    seen_times: set[int] = set()

    for raw in lrc_text.splitlines():
        raw = raw.strip()
        if not raw:
            continue

        m = _LINE_TS_RE.match(raw)
        if not m:
            continue

        ts_ms = _ms(m)
        if ts_ms in seen_times:
            continue
        seen_times.add(ts_ms)

        text_raw = m.group(3)

        if _WORD_TS_RE.search(text_raw):
            text_clean, words = _parse_word_timing(text_raw)
            lines.append(LRCLine(timestamp_ms=ts_ms, text=text_clean, words=words))
        else:
            lines.append(LRCLine(timestamp_ms=ts_ms, text=text_raw.strip(), words=[]))

    return sorted(lines, key=lambda l: l.timestamp_ms)


def format_lrc(lines: list[LRCLine]) -> str:
    """Serializa LRCLine list → texto LRC."""
    parts = []
    for ln in lines:
        mins = ln.timestamp_ms // 60_000
        secs = (ln.timestamp_ms % 60_000) / 1000
        parts.append(f"[{mins:02d}:{secs:05.2f}]{ln.text}")
    return "\n".join(parts)


# ─── HTTP client factory ───────────────────────────────────────────────────────
_http_clients: dict[str, httpx.AsyncClient] = {}


def _get_http_client(timeout: float = 10.0) -> httpx.AsyncClient:
    """Reutiliza AsyncClient para connection pooling."""
    key = f"{timeout}"
    if key not in _http_clients:
        _http_clients[key] = httpx.AsyncClient(
            timeout=timeout,
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
            limits=httpx.Limits(max_keepalive_connections=5, max_connections=10),
        )
    return _http_clients[key]


# ─── Lrclib API ───────────────────────────────────────────────────────────────
async def _fetch_lrclib_search(
    client: httpx.AsyncClient,
    title: str,
    artist: str,
    duration_ms: int = 0,
) -> Optional[dict]:
    """Busca en lrclib y devuelve el mejor match."""
    search_title = clean_title(title)
    params = {"artist": artist, "title": search_title}
    if duration_ms > 0:
        params["duration"] = round(duration_ms / 1000, 2)

    try:
        r = await client.get(f"{LRCLIB_NET}/api/search", params=params)
        r.raise_for_status()
        results: list = r.json()
        if not results:
            return None

        # Mejor match: menor diferencia de duración
        def score(item):
            if duration_ms <= 0:
                return 0
            d = (item.get("duration") or 0) * 1000
            return abs(d - duration_ms)

        return min(results, key=score)

    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return None
        logger.warning(f"lrclib search HTTP {e.response.status_code}")
        return None
    except Exception as e:
        logger.warning(f"lrclib search failed: {e}")
        return None


async def _fetch_lrclib_detail(
    client: httpx.AsyncClient,
    song_id: int,
) -> Optional[dict]:
    """Obtiene detalle de un song por ID."""
    try:
        r = await client.get(f"{LRCLIB_NET}/api/get", params={"id": song_id})
        r.raise_for_status()
        return r.json()
    except Exception as e:
        logger.warning(f"lrclib detail failed: {e}")
        return None


async def fetch_lrclib(
    title: str,
    artist: str,
    duration_ms: int = 0,
) -> Optional[SongLyrics]:
    """
    Fetch lyrics desde lrclib.net con retry.
    1. Search → best match
    2. Detail → full lyrics
    """
    if not title or not artist:
        return None

    client = _get_http_client(timeout=10.0)

    # Retry loop: hasta 2 retries con backoff
    for attempt in range(3):
        try:
            best = await _fetch_lrclib_search(client, title, artist, duration_ms)
            if not best:
                if attempt < 2:
                    await asyncio.sleep(0.5 * (2 ** attempt))
                    continue
                return None

            data = await _fetch_lrclib_detail(client, best["id"])
            if not data:
                if attempt < 2:
                    await asyncio.sleep(0.5 * (2 ** attempt))
                    continue
                return None

            lrc_text = data.get("syncedLyrics") or data.get("plainLyrics") or ""
            if not lrc_text:
                return None

            lines = parse_lrc(lrc_text)
            if not lines:
                return None

            return SongLyrics(
                title=data.get("songName", title),
                artist=data.get("artistName", artist),
                album=data.get("albumName"),
                lines=lines,
                source="lrclib",
                duration_ms=duration_ms,
                synced_by=data.get("syncedBy"),
            )

        except httpx.TimeoutException:
            if attempt < 2:
                await asyncio.sleep(1.0 * (2 ** attempt))
                continue
            return None
        except Exception as e:
            logger.warning(f"lrclib attempt {attempt+1} error: {e}")
            if attempt < 2:
                await asyncio.sleep(0.5 * (2 ** attempt))
                continue
            return None

    return None


# ─── Cache SQLite ─────────────────────────────────────────────────────────────
def _init_cache() -> sqlite3.Connection:
    CACHE_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(CACHE_DB, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=-64000")  # 64MB cache
    conn.execute("""
        CREATE TABLE IF NOT EXISTS lyrics_cache (
            key          TEXT PRIMARY KEY,
            title        TEXT NOT NULL,
            artist       TEXT NOT NULL,
            album        TEXT,
            cached_at    INTEGER NOT NULL,
            source       TEXT NOT NULL,
            duration_ms  INTEGER DEFAULT 0,
            synced_by    TEXT,
            lrc_text     TEXT NOT NULL
        )
    """)
    # Migration: add album column if upgrading from older schema
    try:
        conn.execute("ALTER TABLE lyrics_cache ADD COLUMN album TEXT")
        conn.commit()
    except Exception:
        pass  # column already exists
    conn.execute("""
        CREATE TABLE IF NOT EXISTS stats (
            key          TEXT PRIMARY KEY,
            hits         INTEGER DEFAULT 0,
            last_access  INTEGER NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cached_at ON lyrics_cache(cached_at)")
    conn.commit()
    return conn


def _cache_key(title: str, artist: str, duration_ms: int = 0) -> str:
    """
    Clave determinista incluyendo duration_ms para evitar colisiones.
    Si duration_ms > 0 se incluye, si no se omite (backwards compatible).
    """
    base = f"{artist}|{title}"
    if duration_ms > 0:
        base += f"|{round(duration_ms / 1000)}"  # rounded to seconds
    return hashlib.md5(base.encode()).hexdigest()


def cache_get(title: str, artist: str, duration_ms: int = 0) -> Optional[SongLyrics]:
    """Lee desde SQLite cache. Devuelve SongLyrics o None."""
    try:
        conn = _init_cache()
        key = _cache_key(title, artist, duration_ms)
        row = conn.execute(
            """
            SELECT lrc_text, source, duration_ms, title, artist, album, synced_by
            FROM lyrics_cache WHERE key = ?
            """,
            (key,),
        ).fetchone()

        if row:
            now = int(time.time())
            conn.execute(
                "INSERT INTO stats (key, hits, last_access) VALUES (?, 1, ?)"
                " ON CONFLICT(key) DO UPDATE SET hits = hits + 1, last_access = ?",
                (key, now, now),
            )
            conn.commit()
            conn.close()

            lrc_text, source, duration_ms_r, title_r, artist_r, album_r, synced_by = row
            lines = parse_lrc(lrc_text)
            return SongLyrics(
                title=title_r, artist=artist_r, album=album_r,
                lines=lines, source=f"cache ({source})",
                duration_ms=duration_ms_r or 0, synced_by=synced_by,
            )

        conn.close()
        return None

    except Exception as e:
        logger.warning(f"Cache read error: {e}")
        return None


def cache_set(title: str, artist: str, lyrics: SongLyrics):
    """Guarda lyrics en SQLite cache."""
    try:
        conn = _init_cache()
        key = _cache_key(title, artist, lyrics.duration_ms)
        lrc_text = format_lrc(lyrics.lines)

        conn.execute(
            """
            INSERT OR REPLACE INTO lyrics_cache
            (key, title, artist, album, cached_at, source, duration_ms, synced_by, lrc_text)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (key, lyrics.title, lyrics.artist, lyrics.album, int(time.time()),
             lyrics.source, lyrics.duration_ms, lyrics.synced_by, lrc_text),
        )
        conn.commit()
        conn.close()

    except Exception as e:
        logger.warning(f"Cache write error: {e}")


# ─── Public API ───────────────────────────────────────────────────────────────
async def get_lyrics(
    title: str,
    artist: str,
    duration_ms: int = 0,
    use_cache: bool = True,
) -> Optional[SongLyrics]:
    """
    Flujo:
    1. use_cache → cache_get
    2. lrclib con retry (3 intentos, backoff exponencial)
    3. Guardar en cache
    """
    if use_cache:
        cached = cache_get(title, artist, duration_ms)
        if cached:
            logger.debug(f"Cache hit: {title} — {artist}")
            return cached

    lyrics = await fetch_lrclib(title, artist, duration_ms)

    if lyrics and use_cache:
        cache_set(title, artist, lyrics)
        logger.info(f"Cached: {title} — {artist} ({len(lyrics.lines)} lines)")

    return lyrics


# ─── Sync Engine ───────────────────────────────────────────────────────────────
def get_current_line(
    lyrics: SongLyrics,
    position_ms: int,
) -> tuple[Optional[LRCLine], Optional[LRCLine]]:
    """
    Dados lyrics y posición en ms, devuelve (línea_actual, línea_siguiente).
    """
    lines = lyrics.lines
    if not lines:
        return None, None

    current = None
    next_line = None

    for i, line in enumerate(lines):
        if line.timestamp_ms <= position_ms:
            current = line
            next_line = lines[i + 1] if i + 1 < len(lines) else None
        else:
            break

    return current, next_line


def get_active_words(
    line: LRCLine,
    position_ms: int,
) -> list[tuple[str, bool]]:
    """
    Karaoke: devuelve [(palabra, is_highlighted), ...]
    para la línea y posición dadas.
    """
    if not line.has_word_timing:
        return []

    return [
        (w.word, w.is_active(position_ms))
        for w in line.words
    ]


# ─── CLI demo ─────────────────────────────────────────────────────────────────
async def demo():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    print("[*] LyricLay — Lyrics Engine Demo\n")

    tests = [
        ("Bohemian Rhapsody", "Queen", 354000),
        ("Blinding Lights", "The Weeknd", 200000),
        ("Take on Me", "a-ha", 225000),
        ("Nothing Else Matters", "Metallica", 120000),
    ]

    for title, artist, pos_ms in tests:
        print(f"Buscando: {title} — {artist}")
        lyrics = await get_lyrics(title, artist, pos_ms)
        if lyrics:
            curr, nxt = get_current_line(lyrics, pos_ms)
            print(f"  ✓ {len(lyrics.lines)} líneas | src: {lyrics.source}")
            if curr:
                if curr.has_word_timing:
                    words = get_active_words(curr, pos_ms)
                    highlighted = "".join(f"**{w}**" if hl else w for w, hl in words)
                    print(f"  → AHORA: {highlighted}")
                else:
                    print(f"  → AHORA: {curr.text}")
            if nxt:
                print(f"  → SIG:  {nxt.text}")
        else:
            print(f"  ✗ No encontrado")
        print()


if __name__ == "__main__":
    import asyncio
    asyncio.run(demo())
