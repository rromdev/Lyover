using System.IO;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Forms;
using System.Windows.Interop;
using System.Windows.Threading;
using Lyover.Core;
using Lyover.Models;
using Lyover.Overlay;
using Lyover.UI;

namespace Lyover;

public partial class App : System.Windows.Application
{
    // ─── Win32 hotkeys ───────────────────────────────────────────────────────
    [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr hwnd, int id, uint mod, uint vk);
    [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr hwnd, int id);
    private const int WM_HOTKEY = 0x0312;

    // ─── Components ──────────────────────────────────────────────────────────
    private AppSettings    _settings    = null!;
    private SMTCWatcher    _smtc        = null!;
    private LyricsEngine   _lyrics      = null!;
    private LyricOverlay   _overlay     = null!;
    private NotifyIcon     _tray        = null!;

    // ─── State ───────────────────────────────────────────────────────────────
    private NowPlaying?  _currentTrack;
    private SongLyrics?  _currentLyrics;
    private bool         _isFetching;
    private int          _tempOffset;

    private readonly DispatcherTimer _syncTimer;

    public App()
    {
        _syncTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(50) };
        _syncTimer.Tick += SyncOverlay;
    }

    // ─── Startup ─────────────────────────────────────────────────────────────
    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);

        var dataDir = System.IO.Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Lyover");

        _settings = AppSettings.Load();
        _lyrics   = new LyricsEngine(dataDir);
        _overlay  = new LyricOverlay(_settings);

        // Expose cache clear to SettingsWindow
        LyricsCache.ClearAction = _lyrics.ClearCache;

        if (!_settings.StartMinimized)
            _overlay.Show();

        BuildTray();
        RegisterHotkeys();

        _smtc = new SMTCWatcher();
        _smtc.TrackChanged    += OnTrackChanged;
        _smtc.PositionChanged += OnPositionChanged;
        await _smtc.StartAsync();
    }

    // ─── SMTC ────────────────────────────────────────────────────────────────
    private void OnTrackChanged(NowPlaying? np)
    {
        // InvokeAsync handles async lambdas correctly (Invoke does not await them)
        Dispatcher.InvokeAsync(async () =>
        {
            if (np == null || !np.IsPlaying)
            {
                if (_settings.AutoHideWhenPaused || np == null)
                {
                    _syncTimer.Stop();
                    _overlay.SetVisible(false);
                }
                return;
            }

            bool newSong = _currentTrack == null || !np.IsSameSong(_currentTrack);
            _currentTrack = np;

            if (newSong)
            {
                _currentLyrics = null;
                _syncTimer.Stop();
                await FetchLyricsAsync(np);
            }
            else if (_currentLyrics != null)
            {
                _overlay.SetVisible(true, animate: false);
                _syncTimer.Start();
            }
        });
    }

    private void OnPositionChanged(long posMs)
    {
        if (_currentTrack == null) return;
        _currentTrack = _currentTrack with { PositionMs = posMs };
    }

    private async Task FetchLyricsAsync(NowPlaying track)
    {
        if (_isFetching) return;
        _isFetching = true;

        try
        {
            var lyrics = await _lyrics.GetLyricsAsync(track);
            _currentLyrics = lyrics;

            if (lyrics != null)
            {
                _overlay.Show();
                _overlay.SetVisible(true, animate: _settings.FadeOnSongChange);
                _syncTimer.Start();
            }
            else
            {
                _overlay.SetVisible(false);
                _syncTimer.Stop();
            }
        }
        finally { _isFetching = false; }
    }

    // ─── Sync ────────────────────────────────────────────────────────────────
    private void SyncOverlay(object? s, EventArgs e)
    {
        if (_currentTrack == null || _currentLyrics == null) return;

        long pos = _currentTrack.PositionMs + _settings.OffsetMs + _tempOffset;
        var (current, next) = _currentLyrics.GetCurrentLine(pos);

        if (current == null) return;
        _overlay.SetLines(current.Text, next?.Text);
    }

    // ─── Hotkeys ─────────────────────────────────────────────────────────────
    private void RegisterHotkeys()
    {
        var hwnd = new WindowInteropHelper(_overlay).Handle;

        RegisterHotKey(hwnd, 1, 0, 0x78); // F9  — toggle
        RegisterHotKey(hwnd, 2, 0, 0x79); // F10 — offset +
        RegisterHotKey(hwnd, 3, 0, 0x7A); // F11 — offset -

        ComponentDispatcher.ThreadPreprocessMessage += (ref MSG msg, ref bool handled) =>
        {
            if (msg.message != WM_HOTKEY) return;
            switch ((int)msg.wParam)
            {
                case 1:
                    bool visible = _overlay.Opacity > 0.5;
                    _overlay.SetVisible(!visible, animate: true);
                    handled = true; break;
                case 2:
                    _tempOffset += 100; handled = true; break;
                case 3:
                    _tempOffset -= 100; handled = true; break;
            }
        };
    }

    // ─── Tray ────────────────────────────────────────────────────────────────
    private void BuildTray()
    {
        _tray = new NotifyIcon
        {
            Text    = "Lyover",
            Visible = true,
            Icon    = System.Drawing.SystemIcons.Application,
        };

        var menu = new ContextMenuStrip();
        menu.Items.Add("Show / Hide",   null, (_, _) =>
        {
            bool vis = _overlay.Opacity > 0.5;
            _overlay.SetVisible(!vis, animate: true);
        });
        menu.Items.Add("Settings",      null, (_, _) => OpenSettings());
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Clear cache",   null, (_, _) => _lyrics.ClearCache());
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Exit",          null, (_, _) => Quit());

        _tray.ContextMenuStrip = menu;
        _tray.DoubleClick += (_, _) => OpenSettings();
    }

    private void OpenSettings()
    {
        var win = new SettingsWindow(_settings);
        win.SettingsApplied += s =>
        {
            _settings = s;
            s.Save();
            _overlay.ApplySettings(s);
        };
        win.ShowDialog();
    }

    private void Quit()
    {
        _tray.Visible = false;
        _tray.Dispose();
        _settings.Save();
        _smtc.DisposeAsync().AsTask().Wait(2000);
        _lyrics.Dispose();
        Shutdown();
    }

    // ─── Exit ────────────────────────────────────────────────────────────────
    protected override void OnExit(ExitEventArgs e)
    {
        _settings?.Save();
        base.OnExit(e);
    }
}
