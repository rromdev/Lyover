# LyricLay — Music Filter (Polished)
"""
Filtro inteligente de fuentes musicales.
Decide si lo que está sonando es música de verdad o un video de YouTube random.

Lógica:
1. Apps de música conocidas → SIEMPRE aceptar
2. Apps de navegador → aplicar heurísticas
3. Videos de YouTube que no son música → RECHAZAR

Heurísticas para navegador:
- ¿Tiene artist? (no solo título)
- ¿El artist parece un canal de YouTube o un artista real?
- ¿La duración es consistente con música?
- ¿El título tiene indicadores de no-música?
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Literal
from enum import Enum

from .smtc_watcher import NowPlaying


# ─── Resultado del filtro ──────────────────────────────────────────────────────
class MusicDecision(Enum):
    ACCEPT = "accept"      # Es música, mostrar lyrics
    REJECT = "reject"      # No es música, ignorar
    UNKNOWN = "unknown"    # No estamos seguros, esperar más datos


@dataclass
class FilterResult:
    decision: MusicDecision
    reason: str
    confidence: float  # 0.0–1.0
    source_type: Literal["music_app", "browser", "game", "other", "unknown"]

    @property
    def is_accepted(self) -> bool:
        return self.decision == MusicDecision.ACCEPT


# ─── Fuentes conocidas ─────────────────────────────────────────────────────────
KNOWN_MUSIC_APPS: set[str] = {
    # Spotify
    "spotify", "spotify.exe",
    # Apple Music
    "apple music", "music", "itunes",
    # Amazon Music
    "amazon music", "amazonmusic",
    # Tidal
    "tidal", "tidal.exe",
    # Deezer
    "deezer", "deezer.exe",
    # YouTube Music (la app, no el website)
    "youtube music", "youtubemusic",
    # SoundCloud
    "soundcloud",
    # Pandora
    "pandora",
    # Qobuz
    "qobuz",
    # Bandcamp
    "bandcamp",
    # Discord (música compartida)
    "discord",
    # Mozilla Firefox
    "firefox", "firefox.exe",
    # VLC
    "vlc", "vlc.exe",
    # GPM / YouTube Music website (contenedor)
    "chrome", "chrome.exe",
    "msedge", "msedge.exe",
    "opera", "opera.exe",
    "brave", "brave.exe",
}

KNOWN_MUSIC_APPS_LOWER = {s.lower() for s in KNOWN_MUSIC_APPS}


# ─── Patrones de YouTube no-música ────────────────────────────────────────────
# Títulos que claramente NO son música
REJECT_TITLE_PATTERNS: list[tuple[re.Pattern, str]] = [
    # Streams en vivo
    (re.compile(r'\b(live|stream|livestream|live stream)\b', re.I), "Es un stream en vivo"),
    # Videos genéricos de YouTube
    (re.compile(r'\b(minecraft|gaming|gameplay|walkthrough|lets play)\b', re.I), "Video de gaming"),
    (re.compile(r'\b(vlog|vlog |daily vlog)\b', re.I), "Vlog"),
    (re.compile(r'\b(tutorial|how to|guide|explanation)\b', re.I), "Tutorial o guía"),
    (re.compile(r'\b(news|breaking|report|interview)\b', re.I), "Noticias"),
    (re.compile(r'\b(compilation|best of|top 10|moments)\b', re.I), "Compilación"),
    (re.compile(r'\b(reaction|react|watching)\b', re.I), "Reaction video"),
    (re.compile(r'\b(music video|live performance|official video)\b', re.I), "",),  # these are music
    # Números de visualización raros para música
    (re.compile(r'\b\d{1,3}[Kk]?\s*(views?|reproducciones)\b', re.I), "Contiene view count"),
    # Duración sospechosa
    (re.compile(r'\b\d{1,2}:\d{2}:\d{2}\b'), "Duración excesiva (película/episodio)"),
    # Podcast / talk
    (re.compile(r'\b(podcast|episode|s1e\d|season \d)\b', re.I), "Podcast o serie"),
    # Shorts
    (re.compile(r'#shorts', re.I), "Es un Short"),
    # ASMR
    (re.compile(r'\basmr\b', re.I), "ASMR"),
    # Kids content
    (re.compile(r'\b(babies|kids|children|nursery)\b', re.I), "Contenido infantil"),
    # News / documentary
    (re.compile(r'\bdocumentary|documental\b', re.I), "Documental"),
]

# Patrones que SÍ indican música
ACCEPT_TITLE_INDICATORS: list[re.Pattern] = [
    # Símbolos comunes en títulos de canciones
    re.compile(r'[\u266B\u266A\u266C]', re.I),  # ♪ ♫ ♬
    re.compile(r'\b(ft\.|feat\.|feat|with)\b', re.I),
    re.compile(r'\b(prod\.|prod by)\b', re.I),
    re.compile(r'\b(remix|cover|acoustic|live version)\b', re.I),
    re.compile(r'\b(\([A-Z]{2}\)|\([0-2][0-9]\)|official audio)\b', re.I),
    # Títulos cortos (menos de 60 chars) con palabras clave de canciones
    re.compile(r'\b(official|remastered|mono|stereo)\b', re.I),
]

# Patrones para detectar si el "artist" parece un canal de YouTube
CHANNEL_NAME_INDICATORS: list[re.Pattern] = [
    re.compile(r'\b(vlogs?|channel|official|music|tv|entertainment)\b', re.I),
    re.compile(r'\b(TV|Canal|Television)\b', re.I),
    # Canales con números al final (ej: "ChannelName 2024")
    re.compile(r'\s+\d{4}\s*$'),  # "ArtistName 2024" → channel not artist
    # Nombres todos en mayúscula con más de 3 palabras → probable canal
    re.compile(r'^([A-Z][a-z]+\s*){4,}'),  # 4+ words capitalized
    # Nombres que terminan en "Topic" (YouTube music topics)
    re.compile(r'\bTopic\s*$', re.I),
    # "VEVO" / "Official" suffix
    re.compile(r'\b(VEVO|OFFICIAL|MUSIC|HD)\s*$', re.I),
]

# Duración: música típica entre 30s y 15min
REASONABLE_MUSIC_DURATION_MIN_MS = 30_000
REASONABLE_MUSIC_DURATION_MAX_MS = 15 * 60_000


# ─── MusicFilter ───────────────────────────────────────────────────────────────
class MusicFilter:
    """
    Filtra NowPlaying entrantes y decide si son música de verdad.
    Usa una máquina de estados para mayor precisión.
    """

    def __init__(self):
        # Para tracking de confianza
        self._last_result: Optional[FilterResult] = None
        # Contador de rechazos consecutivos para una fuente
        self._reject_count: dict[str, int] = {}
        # Mínimo de rechazos antes de silenciar una fuente
        self._silence_threshold = 3

    def reset(self):
        """Resetea el estado del filtro."""
        self._reject_count.clear()
        self._last_result = None

    def filter(self, np: NowPlaying) -> FilterResult:
        """
        Evalúa un NowPlaying y decide si es música.
        Mantiene estado entre llamadas para mayor precisión.
        """
        source_key = np.source_app[:20]  # agrupar por fuente

        # ── Paso 1: ¿Fuente conocida de música? ───────────────────────────
        app_lower = np.source_app.lower()
        if any(app in app_lower for app in KNOWN_MUSIC_APPS_LOWER):
            # Apps conocidas → aplicar filtro de duración
            if np.duration_ms > 0:
                if np.duration_ms < 20_000:
                    # Muy corto para ser canción
                    return self._reject(np, f"Duración muy corta ({np.duration_ms//1000}s) — probable anuncio o clip", 0.9, "music_app")
                if np.duration_ms > REASONABLE_MUSIC_DURATION_MAX_MS:
                    return self._reject(np, f"Duración muy larga ({np.duration_ms//60000:.0f}min) — probable stream o película", 0.8, "music_app")

            return self._accept(np, "App de música conocida", 0.95, "music_app")

        # ── Paso 2: ¿Fuente de navegador? ──────────────────────────────────
        is_browser = any(
            browser in app_lower
            for browser in ("chrome", "msedge", "firefox", "opera", "brave", "vivaldi")
        )

        if is_browser:
            return self._filter_browser(np)

        # ── Paso 3: ¿Fuente de juego? ─────────────────────────────────────
        game_indicators = ("game", "steam", "epic", "playstation", "xbox", "nintendo")
        if any(g in app_lower for g in game_indicators):
            return self._reject(np, "Fuente: juego (probable música de fondo de game)", 0.7, "game")

        # ── Paso 4: Caso desconocido ───────────────────────────────────────
        # Si tiene tanto título como artist con duración razonable, aceptar por defecto
        if np.title and np.artist and np.duration_ms > 0:
            if 30_000 <= np.duration_ms <= REASONABLE_MUSIC_DURATION_MAX_MS:
                return self._accept(np, "Metadatos consistentes con música", 0.6, "other")

        return self._reject(np, f"Fuente desconocida ({np.source_app}) y sin metadatos claros", 0.5, "unknown")

    def _filter_browser(self, np: NowPlaying) -> FilterResult:
        """
        Filtro específico para contenido de navegador.
        YouTube y otros pueden mandar cualquier cosa.
        """
        # ── Check 1: ¿Tiene artist separados del título? ──────────────────
        has_real_artist = (
            np.artist
            and np.artist not in ("Unknown", "")
            and np.artist != np.title
            and len(np.artist) > 1
            and len(np.artist) < 100
        )

        # ── Check 2: ¿El artist parece un canal de YouTube? ─────────────
        artist_is_channel = False
        if np.artist:
            artist_is_channel = any(
                pattern.search(np.artist) for pattern in CHANNEL_NAME_INDICATORS
            )

        # ── Check 3: ¿El título tiene indicadores de no-música? ──────────
        title_rejected = False
        rejection_reason = ""
        for pattern, reason in REJECT_TITLE_PATTERNS:
            if pattern.search(np.title or ""):
                title_rejected = True
                # Las de reason="" sonneutrales (ej: "official video" puede ser música)
                if reason:
                    rejection_reason = reason
                    break

        # ── Check 4: ¿Duración? ─────────────────────────────────────────
        if np.duration_ms > 0:
            if np.duration_ms > 3 * 60 * 60 * 1000:  # >3h → stream
                return self._reject(np, "Duración >3h — probable stream largo", 0.98, "browser")
            if 20_000 < np.duration_ms < 30_000:
                return self._reject(np, "Duración 20-30s — probable anuncio", 0.85, "browser")
            if np.duration_ms > REASONABLE_MUSIC_DURATION_MAX_MS and np.duration_ms < 3 * 3600_000:
                # 15min - 3h: podría ser mix/podcast
                pass  # seguir evaluando

        # ── Decisión ─────────────────────────────────────────────────────
        # Caso claro: tiene artist real Y título sin rechazo
        if has_real_artist and not artist_is_channel and not title_rejected:
            # Verificar que el título no es demasiado largo (los de YouTube son largos)
            if len(np.title) < 120:
                # adicional: verificar que el artist no es igual al título
                if np.artist.strip().lower() != np.title.strip().lower()[:len(np.artist)+5]:
                    return self._accept(np, "Metadatos de navegador con artist y título limpios", 0.75, "browser")

        # Caso: tiene artist que parece canal → rechazar
        if artist_is_channel:
            return self._reject(np, f"Artist parece canal de YouTube ({np.artist})", 0.8, "browser")

        # Caso: título rechazado explícitamente
        if title_rejected and rejection_reason:
            return self._reject(np, f"Título rechazado: {rejection_reason}", 0.85, "browser")

        # Caso: no tiene artist → rechazar
        if not np.artist or np.artist in ("Unknown", ""):
            return self._reject(np, "Navegador sin metadata de artist — probable video genérico", 0.7, "browser")

        # Caso: título muy largo (más de 120 chars) → video explicativo
        if len(np.title) > 120:
            return self._reject(np, "Título demasiado largo (>120 chars) — probable video, no canción", 0.8, "browser")

        # No estamos seguros pero tiene duración de canción
        if np.duration_ms > 0 and 45_000 <= np.duration_ms <= REASONABLE_MUSIC_DURATION_MAX_MS:
            if has_real_artist:
                return self._accept(np, "Duración de canción con artist presente (aceptado con duda)", 0.5, "browser")

        return self._reject(np, "Navegador sin criterios claros de música", 0.6, "browser")

    def _accept(
        self,
        np: NowPlaying,
        reason: str,
        confidence: float,
        source_type: str,
    ) -> FilterResult:
        result = FilterResult(
            decision=MusicDecision.ACCEPT,
            reason=reason,
            confidence=confidence,
            source_type=source_type,
        )
        self._last_result = result
        # Reset reject counter on acceptance
        key = np.source_app[:20]
        self._reject_count[key] = 0
        logger.debug(f"MusicFilter ACCEPT ({source_type}): {np.title} — {np.artist} | {reason}")
        return result

    def _reject(
        self,
        np: NowPlaying,
        reason: str,
        confidence: float,
        source_type: str,
    ) -> FilterResult:
        key = np.source_app[:20]
        self._reject_count[key] = self._reject_count.get(key, 0) + 1
        result = FilterResult(
            decision=MusicDecision.REJECT,
            reason=reason,
            confidence=confidence,
            source_type=source_type,
        )
        self._last_result = result
        logger.debug(f"MusicFilter REJECT ({source_type}): {np.title} — {np.artist} | {reason}")
        return result

    @property
    def last_result(self) -> Optional[FilterResult]:
        return self._last_result
