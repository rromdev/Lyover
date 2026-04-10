# Lyover

**Lyrics overlay that stays on top of everything.**

> Windows overlay that floats your lyrics above any app or game — click-through, karaoke-synced, fully customizable. No account. No limits. Always on top, never in the way. Built for gamers, made for everyone.

---

## Features

- **Click-through** — lyrics float above games, work, anything. Mouse clicks pass straight through.
- **Auto-detect** — picks up whatever is playing via Windows SMTC (Spotify, YouTube, Chrome, VLC...)
- **Karaoke sync** — word-by-word timing when available
- **Fully customizable** — font, size, color, opacity, position, margins, fade speed
- **No account. No login. No telemetry.** Lyrics cached locally.

---

## Quick start

Requires: **Windows 10 1809+**, **.NET 8 SDK**

```powershell
git clone https://github.com/rromdev/Lyover.git
cd Lyover
dotnet run
```

A tray icon appears. Play something. Lyrics show up.

---

## Controls

| Action | Key |
|--------|-----|
| Toggle overlay | `F9` |
| Offset +100ms | `F10` |
| Offset -100ms | `F11` |
| Move overlay | `Alt + drag` |
| Settings | Right-click tray icon |

---

## Build single .exe

```powershell
dotnet publish -c Release -r win-x64 --self-contained -p:PublishSingleFile=true -o ./publish
```

Outputs `publish/Lyover.exe` — one file, no dependencies, runs anywhere.

---

## Stack

- C# .NET 8 + WPF
- Windows.Media.Control (WinRT — SMTC)
- SQLite (local lyrics cache)
- [lrclib.net](https://lrclib.net) (free, no auth)

---

MIT License — [github.com/rromdev/Lyover](https://github.com/rromdev/Lyover)
