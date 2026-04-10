using Windows.Media.Control;

namespace Lyover.Core;

/// <summary>
/// Watches Windows System Media Transport Controls.
/// Event-based (no polling for track changes), 300ms timer for position.
/// </summary>
public sealed class SMTCWatcher : IAsyncDisposable
{
    private GlobalSystemMediaTransportControlsSessionManager? _manager;
    private GlobalSystemMediaTransportControlsSession? _session;
    private readonly PeriodicTimer _posTimer = new(TimeSpan.FromMilliseconds(300));
    private Task? _posTask;
    private NowPlaying? _last;

    public event Action<NowPlaying?>? TrackChanged;
    public event Action<long>? PositionChanged;

    public async Task StartAsync()
    {
        _manager = await GlobalSystemMediaTransportControlsSessionManager.RequestAsync();
        _manager.CurrentSessionChanged += OnSessionChanged;
        await AttachSessionAsync(_manager.GetCurrentSession());
        _posTask = PollPositionAsync();
    }

    private async void OnSessionChanged(
        GlobalSystemMediaTransportControlsSessionManager sender,
        CurrentSessionChangedEventArgs _) =>
        await AttachSessionAsync(sender.GetCurrentSession());

    private async Task AttachSessionAsync(GlobalSystemMediaTransportControlsSession? session)
    {
        if (_session != null)
        {
            _session.MediaPropertiesChanged -= OnMediaChanged;
            _session.PlaybackInfoChanged -= OnPlaybackChanged;
        }

        _session = session;

        if (session == null)
        {
            _last = null;
            TrackChanged?.Invoke(null);
            return;
        }

        session.MediaPropertiesChanged += OnMediaChanged;
        session.PlaybackInfoChanged += OnPlaybackChanged;
        await NotifyTrackAsync(session);
    }

    private async void OnMediaChanged(
        GlobalSystemMediaTransportControlsSession s, MediaPropertiesChangedEventArgs _) =>
        await NotifyTrackAsync(s);

    private async void OnPlaybackChanged(
        GlobalSystemMediaTransportControlsSession s, PlaybackInfoChangedEventArgs _) =>
        await NotifyTrackAsync(s);

    private async Task NotifyTrackAsync(GlobalSystemMediaTransportControlsSession session)
    {
        try
        {
            var props = await session.TryGetMediaPropertiesAsync();
            var playback = session.GetPlaybackInfo();
            var timeline = session.GetTimelineProperties();

            var np = new NowPlaying(
                Title:      props?.Title ?? "Unknown",
                Artist:     props?.Artist ?? "Unknown",
                Album:      props?.AlbumTitle,
                PositionMs: (long)(timeline?.Position.TotalMilliseconds ?? 0),
                DurationMs: (long)(timeline?.EndTime.TotalMilliseconds ?? 0),
                IsPlaying:  playback?.PlaybackStatus ==
                            GlobalSystemMediaTransportControlsSessionPlaybackStatus.Playing,
                SourceApp:  session.SourceAppUserModelId ?? "unknown"
            );

            if (!np.IsValid) return;

            bool songChanged = _last == null || !np.IsSameSong(_last);
            bool pauseChanged = _last != null && _last.IsPlaying != np.IsPlaying;
            _last = np;

            if (songChanged || pauseChanged)
                TrackChanged?.Invoke(np);
        }
        catch { /* session died, next CurrentSessionChanged will handle it */ }
    }

    private async Task PollPositionAsync()
    {
        while (await _posTimer.WaitForNextTickAsync())
        {
            if (_session == null) continue;
            try
            {
                var tl = _session.GetTimelineProperties();
                if (tl != null)
                    PositionChanged?.Invoke((long)tl.Position.TotalMilliseconds);
            }
            catch { }
        }
    }

    public async ValueTask DisposeAsync()
    {
        _posTimer.Dispose();
        if (_posTask != null)
            await _posTask.ConfigureAwait(false);
        if (_manager != null)
            _manager.CurrentSessionChanged -= OnSessionChanged;
    }
}
