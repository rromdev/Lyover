namespace Lyover.Core;

public record NowPlaying(
    string Title,
    string Artist,
    string? Album,
    long PositionMs,
    long DurationMs,
    bool IsPlaying,
    string SourceApp
)
{
    public bool IsValid => !string.IsNullOrWhiteSpace(Title) && Title is not ("Unknown" or "");

    public bool IsSameSong(NowPlaying other) =>
        Title == other.Title && Artist == other.Artist;
}
