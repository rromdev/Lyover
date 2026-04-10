# LyricLay — Project Specification
**Versión:** 0.1 — Draft  
**Fecha:** 2026-04-09  
**Autor:** Chota  

---

## ¿Qué es?

Una aplicación de Windows que muestra la letra de cualquier canción que estés escuchando **en tiempo real**, como un overlay transparente encima de cualquier ventana (juegos, trabajo, lo que sea). El usuario puede seguir usando el PC con normalidad — los clicks pasan a través del overlay.

No está limitado a ningún juego ni app. Funciona con cualquier cosa que suene en Windows.

---

## Problema que resuelve

No existe una app que combine las tres cosas:
- Overlay **click-through** real (el mouse pasa al juego/app de debajo)
- Lyrics **sincronizadas por timestamp** (LRC), no solo el texto estático
- Configuración visual **completa** (fuente, tamaño, opacidad, posición, colores)

Las alternativas parciales que existen:
- **Lyricify** — no click-through real, no diseñado para gaming
- **Spicetify + lyrics-plus** — solo dentro de Spotify
- **Discord overlay** — info de canción pero sin lyrics

---

## Fuentes de música compatibles

Usa **Windows SMTC** (System Media Transport Controls) — captura automáticamente cualquier cosa que suene:

- Spotify
- YouTube (Chrome, Edge, Firefox)
- Apple Music, Tidal, Deezer, Amazon Music
- VLC, Windows Media Player
- Cualquier juego con música
- Cualquier app que reporte a Windows SMTC

**El usuario no configura fuentes.** Simplemente suena algo y aparecen los lyrics.

---

## Arquitectura

```
┌─────────────────────────────────────────┐
│              LYRICLAY                   │
│                                         │
│  SMTC Watcher                           │
│  └── detecta canción + posición (ms)    │
│       cada 300ms                        │
│                                         │
│  Title Parser                           │
│  └── limpia títulos de YouTube          │
│       ("feat.", "(Official Video)", ...) │
│                                         │
│  Lyrics Engine                          │
│  └── lrclib.net → Genius (fallback)     │
│       → cache SQLite local              │
│                                         │
│  Sync Engine                            │
│  └── posición ms → línea actual         │
│       + línea siguiente + progreso      │
│                                         │
│  Force Borderless (opcional)            │
│  └── detecta juego fullscreen           │
│       → convierte a borderless          │
│       → el overlay funciona encima      │
│                                         │
│  Overlay Qt (PyQt6)                     │
│  └── ventana transparente click-through │
│       siempre encima                    │
│       WS_EX_TRANSPARENT                 │
│                                         │
│  System Tray + Settings UI              │
│  └── configuración completa             │
│       hotkeys globales                  │
└─────────────────────────────────────────┘
```

---

## Stack técnico

| Componente | Tecnología |
|-----------|------------|
| Lenguaje | Python 3.11+ |
| Overlay | PyQt6 |
| Windows API | winsdk, pywin32, ctypes |
| Lyrics API | lrclib.net (primario), Genius (fallback) |
| Cache | SQLite (local) |
| Empaquetado | PyInstaller → .exe |
| CI/CD | GitHub Actions (build automático en cada release) |
| Distribución | GitHub Releases |

---

## Settings completos

### Display
- **Fuente:** selector (Segoe UI, Arial, cualquier fuente del sistema)
- **Tamaño:** slider 12–72px
- **Peso:** Normal / Bold / Light
- **Color texto:** picker + outline color
- **Opacidad texto:** 30–100%
- **Fondo:** color + opacidad 0–80%
- **Líneas visibles:** 1 / 2 / 3

### Posición
- **Libre:** Alt+drag para mover (no interfiere con el juego)
- **Anclada:** esquina fija (top-left, top-center, top-right, bottom-*)
- **Pantalla:** selector si hay varios monitores

### Sincronización
- **Offset (ms):** ajuste fino si va adelantado/atrasado (-500ms a +500ms)
- **Modo:** Línea completa / Karaoke (highlight palabra por palabra)
- **Velocidad karaoke:** Normal / Lento / Rápido

### Comportamiento
- Auto-hide al pausar: on/off
- Fade al cambiar canción: on/off
- Hotkey ON/OFF: configurable (default F9)
- Modo: mostrar línea actual + siguiente / solo actual

### Fullscreen
- **Auto Force Borderless:** detecta ventanas fullscreen y las convierte automáticamente
- Lista de juegos/apps configurados
- Solo borderless manual (el usuario lo activa cuando quiere)

---

## Cómo funciona Force Borderless

Para juegos en fullscreen exclusivo (donde los overlays normales no funcionan):

1. El app detecta el proceso del juego (lista configurable)
2. Encuentra el handle de su ventana (FindWindow)
3. Modifica el estilo de ventana via Windows API: quita WS_POPUP, ajusta posición para cubrir pantalla completa
4. El juego pasa a correr en "borderless windowed" sin saberlo
5. El overlay ya puede dibujarse encima

**Seguridad:** No toca el proceso del juego, solo la ventana. Mismo approach que Borderless Gaming (app con 1M+ usuarios). Sin riesgo de anti-cheat en LoL/Valorant.

---

## Fases de desarrollo

| Fase | Descripción | Output verificable |
|------|-------------|-------------------|
| 1 | SMTC Watcher | Script consola: imprime canción + posición en tiempo real |
| 2 | Title Parser + Lyrics Engine | Script: dado un título devuelve LRC parseado |
| 3 | Sync Engine | Función: dado posición ms → devuelve línea correcta |
| 4 | Overlay Qt básico | Ventana transparente click-through con texto hardcodeado |
| 5 | Integración | Overlay sincronizado con lo que suena — primera versión funcional |
| 6 | Force Borderless | Funciona en fullscreen exclusivo |
| 7 | System Tray + Settings | Configuración completa, hotkeys |
| 8 | Polish + Instalador | .exe distribuible, GitHub Release |

**Estimado:** ~6 días de trabajo real.

---

## Distribución

- **GitHub público** (open source) — la comunidad de gaming confía más
- GitHub Actions compila el `.exe` automáticamente en cada versión
- El usuario descarga `LyricLay-Setup-v1.0.exe` y lo instala
- Aparece en system tray — listo

---

## Nombre provisional

**LyricLay** — abierto a cambios.

---

## Notas adicionales

- No requiere cuenta ni login
- No sube datos a ningún servidor (cache local)
- Los lyrics se fetchan de APIs públicas (lrclib.net es gratis y sin auth)
- Funciona offline para canciones ya cacheadas
- Primera versión: Windows 10/11 x64
