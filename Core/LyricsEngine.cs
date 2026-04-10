using System.IO;
using System.Net.Http;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;
using Microsoft.Data.Sqlite;

namespace Lyover.Core;

public sealed class LyricsEngine : IDisposable
{
    private static readonly HttpClient Http = new()
    {
        BaseAddress = new Uri("https://lrclib.net"),
        DefaultRequestHeaders = { { "User-Agent", "Lyover/1.0" } },
        Timeout = TimeSpan.FromSeconds(10),
    };

    private readonly SqliteConnection _db;

    public LyricsEngine(string dataDir)
    {
        Directory.CreateDirectory(dataDir);
        _db = new SqliteConnection($"Data Source={Path.Combine(dataDir, "cache.db")}");
        _db.Open();
        InitDb();
    }

    private void InitDb()
    {
        Exec("""
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=NORMAL;
            CREATE TABLE IF NOT EXISTS cache (
                key        TEXT PRIMARY KEY,
                title      TEXT NOT NULL,
                artist     TEXT NOT NULL,
                album      TEXT,
                duration   INTEGER DEFAULT 0,
                source     TEXT NOT NULL,
                lrc        TEXT NOT NULL,
                saved_at   INTEGER NOT NULL
            );
            """);
    }

    // ─── Public API ───────────────────────────────────────────────────────────
    public async Task<SongLyrics?> GetLyricsAsync(NowPlaying track)
    {
        var cached = LoadFromCache(track.Title, track.Artist);
        if (cached != null) return cached;

        var lyrics = await FetchAsync(track.Title, track.Artist, track.DurationMs);
        if (lyrics != null) SaveToCache(lyrics);

        return lyrics;
    }

    public void ClearCache()
    {
        Exec("DELETE FROM cache");
    }

    // ─── Cache ────────────────────────────────────────────────────────────────
    private SongLyrics? LoadFromCache(string title, string artist)
    {
        try
        {
            using var cmd = _db.CreateCommand();
            cmd.CommandText = "SELECT lrc, source, duration, title, artist, album FROM cache WHERE key = @k";
            cmd.Parameters.AddWithValue("@k", Key(title, artist));
            using var r = cmd.ExecuteReader();
            if (!r.Read()) return null;

            var lines = LRCParser.Parse(r.GetString(0));
            return new SongLyrics(
                r.GetString(3), r.GetString(4),
                r.IsDBNull(5) ? null : r.GetString(5),
                lines, $"cache ({r.GetString(1)})", r.GetInt64(2));
        }
        catch { return null; }
    }

    private void SaveToCache(SongLyrics s)
    {
        try
        {
            using var cmd = _db.CreateCommand();
            cmd.CommandText = """
                INSERT OR REPLACE INTO cache (key,title,artist,album,duration,source,lrc,saved_at)
                VALUES (@k,@t,@a,@al,@d,@s,@l,@n)
                """;
            cmd.Parameters.AddWithValue("@k", Key(s.Title, s.Artist));
            cmd.Parameters.AddWithValue("@t", s.Title);
            cmd.Parameters.AddWithValue("@a", s.Artist);
            cmd.Parameters.AddWithValue("@al", (object?)s.Album ?? DBNull.Value);
            cmd.Parameters.AddWithValue("@d", s.DurationMs);
            cmd.Parameters.AddWithValue("@s", s.Source);
            cmd.Parameters.AddWithValue("@l", LRCParser.Format(s.Lines));
            cmd.Parameters.AddWithValue("@n", DateTimeOffset.UtcNow.ToUnixTimeSeconds());
            cmd.ExecuteNonQuery();
        }
        catch { }
    }

    // ─── Fetch from lrclib ───────────────────────────────────────────────────
    private async Task<SongLyrics?> FetchAsync(string title, string artist, long durationMs)
    {
        try
        {
            var clean = CleanTitle(title);
            var url = $"/api/search?artist={Uri.EscapeDataString(artist)}&title={Uri.EscapeDataString(clean)}";
            if (durationMs > 0) url += $"&duration={(durationMs / 1000.0):F1}";

            var results = await Http.GetFromJsonAsync<LrclibItem[]>(url);
            if (results is not { Length: > 0 }) return null;

            var best = durationMs > 0
                ? results.MinBy(r => Math.Abs(r.Duration * 1000 - durationMs))
                : results[0];
            if (best == null) return null;

            var detail = await Http.GetFromJsonAsync<LrclibItem>($"/api/get?id={best.Id}");
            if (detail == null) return null;

            var lrc = detail.SyncedLyrics ?? detail.PlainLyrics ?? "";
            if (string.IsNullOrWhiteSpace(lrc)) return null;

            var lines = LRCParser.Parse(lrc);
            if (lines.Count == 0) return null;

            return new SongLyrics(
                detail.SongName ?? title,
                detail.ArtistName ?? artist,
                detail.AlbumName,
                lines, "lrclib", durationMs);
        }
        catch { return null; }
    }

    // ─── Title cleaner ────────────────────────────────────────────────────────
    private static readonly (Regex, string)[] CleanRules =
    [
        (new Regex(@"\b(?:HD|HQ|4K|1080p|720p)\b", RegexOptions.IgnoreCase), ""),
        (new Regex(@"\b(?:Official\s*(?:Video|Audio|Music\s*Video)|Lyric\s*Video|Visualizer)\b", RegexOptions.IgnoreCase), ""),
        (new Regex(@"\b(?:ft\.|feat\.?|featuring)\s*[^()\[\]-]+", RegexOptions.IgnoreCase), ""),
        (new Regex(@"\([^)]*\b(?:Official|Video|Audio|Lyric|HD|HQ)\b[^)]*\)", RegexOptions.IgnoreCase), ""),
        (new Regex(@"\s*[-–]\s*.+$"), ""),
        (new Regex(@"\s{2,}"), " "),
    ];

    private static string CleanTitle(string raw)
    {
        var result = raw.Trim();
        foreach (var (pattern, replacement) in CleanRules)
            result = pattern.Replace(result, replacement).Trim();
        return string.IsNullOrWhiteSpace(result) ? raw : result;
    }

    // ─── Helpers ─────────────────────────────────────────────────────────────
    private static string Key(string title, string artist)
    {
        var bytes = MD5.HashData(Encoding.UTF8.GetBytes($"{artist}|{title}"));
        return Convert.ToHexString(bytes).ToLowerInvariant();
    }

    private void Exec(string sql)
    {
        using var cmd = _db.CreateCommand();
        cmd.CommandText = sql;
        cmd.ExecuteNonQuery();
    }

    public void Dispose() => _db.Dispose();

    private sealed class LrclibItem
    {
        [JsonPropertyName("id")]           public int    Id           { get; set; }
        [JsonPropertyName("songName")]     public string? SongName    { get; set; }
        [JsonPropertyName("artistName")]   public string? ArtistName  { get; set; }
        [JsonPropertyName("albumName")]    public string? AlbumName   { get; set; }
        [JsonPropertyName("duration")]     public double  Duration    { get; set; }
        [JsonPropertyName("syncedLyrics")] public string? SyncedLyrics { get; set; }
        [JsonPropertyName("plainLyrics")]  public string? PlainLyrics  { get; set; }
    }
}
