# LyricLay

**Overlay de letras sincronizadas para Windows — siempre encima, click-through, configurable sin límites.**

> La app que muestra lyrics de cualquier canción mientras juegas o trabajas.
> Sin configuración. Sin cuenta. Sin coste.

---

## ✨ Features

### Core
- **Click-through real** — WS_EX_TRANSPARENT via Windows API. Los clicks pasan a través del overlay.
- **SMTC polling** — detecta automáticamente cualquier fuente de audio (Spotify, YouTube, Chrome, VLC, juegos...).
- **Filtro de música inteligente** — rechaza videos de YouTube que no sean música. Solo muestra lyrics si hay metadata de canción real (artist + título limpio + duración consistente).
- **Lyrics sincronizados** — lrclib.net con cache SQLite local.
- **Palabra por palabra** — karaoke highlighting real con timing de cada palabra.

### Visual — Flexibilidad sin precedentes
- **Fuente**: cualquier fuente del sistema (FontComboBox completo)
- **Tamaño**: 12–96px
- **Peso**: Light / Normal / Bold / Black (slider)
- **Color texto**: picker de color completo + opacidad 10–100%
- **Outline**: color + ancho 0–4px (text-shadow real)
- **Fondo**: color + opacidad 0–90% + border-radius 0–32px
- **Líneas visibles**: 1, 2 o 3
- **9 posiciones de anclaje** + margen libre + Alt+drag
- **Multi-monitor**: primario, secundario, o seguir el cursor
- **Fade in/out**: 0–1500ms entre canciones
- **Preview en tiempo real** en la ventana de settings

### Karaoke
- **3 modos de animación**: instant / smooth / underline
- **Color diferenciado** para palabras ya cantadas
- **Word timing** desde lrclib (cuando está disponible)

### Gaming
- **Force Borderless** para juegos fullscreen — convierte a windowed sin tocar el proceso
- **17 juegos pre-configurados** (League, Valorant, CS2, Minecraft, GTA, etc.)
- **Lista extensible** — añade cualquier exe desde settings
- **Restore automático** al cerrar LyricLay

### Controles
- **Hotkeys globales**: F9 toggle / F10 +100ms offset / F11 -100ms
- **Alt+drag** para mover el overlay libremente en tiempo real
- **System tray** con menú: mostrar/ocultar, settings, limpiar cache, salir
- **Settings GUI completa** — 6 pestañas con todos los ajustes

---

## 📁 Estructura

```
lyriclay/
├── SPEC.md
├── README.md
├── requirements.txt
├── lyriclay.py          ← entry point
└── src/
    ├── __init__.py      ← integración + hotkeys + app principal
    ├── smtc_watcher.py ← SMTC polling 300ms
    ├── music_filter.py  ← filtro inteligente de fuentes musicales
    ├── lyrics_engine.py← parser LRC + word-timing + lrclib + cache
    ├── overlay_qt.py    ← overlay Qt click-through + karaoke + fade
    ├── borderless.py    ← force borderless + 17 games profiles
    └── settings_gui.py  ← ventana settings completa (6 pestañas)
```

---

## 🛠 Setup

```bash
# En Windows (PowerShell o CMD):
git clone https://github.com/lyriclay/lyriclay.git
cd lyriclay
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt

# Ejecutar:
python lyriclay.py
```

### Dependencias
```
PyQt6>=6.6.0      # GUI, overlay, system tray
pywin32>=306       # Windows API
comtypes>=1.4.0    # COM interfaces (SMTC)
httpx>=0.27.0      # HTTP client para lrclib
```

---

## ⌨️ Controles

| Acción | Tecla / Acción |
|--------|---------------|
| Mostrar/Ocultar overlay | `F9` |
| Offset lyrics +100ms | `F10` |
| Offset lyrics -100ms | `F11` |
| Mover overlay | `Alt + drag` |
| Toggle desde tray | Click en icono tray |
| Abrir settings | Menú tray → Configuración |
| Salir | Menú tray → Salir |

---

## 🎮 Compatibilidad Gaming

| Juego | Force Borderless | Anti-Cheat |
|-------|-----------------|------------|
| League of Legends | ✅ Seguro | ❌ N/A |
| Valorant | ⚠️ Usar con cuidado | Vanguard sensível |
| CS2 / CS:GO | ⚠️小心 | VAC |
| Minecraft (Java) | ✅ Seguro | ❌ N/A |
| Fortnite | ✅ Seguro | EasyAntiCheat |
| GTA V | ✅ Seguro | ❌ N/A |
| Overwatch 2 | ✅ Seguro | ❌ N/A |

Force Borderless funciona con el mismo método que Borderless Gaming (1M+ usuarios).
**Nunca toca el proceso del juego** — solo el estilo de ventana.

---

## 🌐 APIs y Datos

- **SMTC** — Windows Media Control API (Windows 10 1809+)
- **Lyrics** — [lrclib.net](https://lrclib.net) (gratuito, sin auth)
- **Cache** — SQLite en `~/.lyriclay/cache.db`
- **Settings** — JSON en `~/.lyriclay/settings.json`
- **Logs** — `~/.lyriclay/lyriclay.log`

---

## 🎯 Filtro de Música Inteligente

LyricLay **no muestra lyrics de cualquier cosa**. Solo acepta contenido que parece música real:

**Acepta siempre:**
- Spotify, Apple Music, Tidal, Deezer, Amazon Music, SoundCloud, YouTube Music, VLC, Firefox...

**Evalúa para navegadores (YouTube, etc.):**
- ❌ Streams en vivo (`live`, `stream`)
- ❌ Videos de gaming, vlogs, tutoriales, compilations, reaction videos
- ❌ Títulos sin artist metadata
- ❌ Artist que parece un canal de YouTube (`ChannelName 2024`, `Topic`, `VEVO`)
- ❌ Títulos >120 caracteres (video explicativo, no canción)
- ❌ Duración >15min o <20s (anuncio o stream largo)
- ✅ Título + artist separados, artist no parece canal, duración de canción

Esto significa que un video random de YouTube (un documental, un vlog, un gameplay) **no mostrará lyrics**, pero la misma canción en Spotify o YouTube Music **sí lo hará**.

---

## 📋 Fases completadas

| Fase | Descripción | Estado |
|------|-------------|--------|
| 1 | SMTC Watcher | ✅ |
| 2 | Title Parser + Lyrics Engine | ✅ |
| 3 | Sync Engine | ✅ |
| 4 | Overlay Qt click-through | ✅ |
| 5 | Integración + hotkeys + tray | ✅ |
| 6 | Force Borderless | ✅ |
| 7 | Settings GUI completa | ✅ |
| 8 | PyInstaller → .exe | 🔜 |

---

## 📝 Notas técnicas

- Requiere **Windows 10 1809+** (para SMTC API)
- SMTC polling a **300ms** — suficiente para sync preciso
- Sync timer a **50ms** — smoothness en el overlay
- Cache SQLite con **WAL mode** — rápido, sin locking
- LRC word-timing: formato `<mm:ss.xx>palabra` parseado si lrclib lo provee

---

_LyricLay — porque las letras importan._
