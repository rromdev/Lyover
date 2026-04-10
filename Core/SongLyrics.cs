namespace Lyover.Core;

public record WordTiming(string Word, long StartMs, long EndMs)
{
    public bool IsActive(long posMs) =>
        posMs >= StartMs && posMs < (EndMs > 0 ? EndMs : StartMs + 2000);
}

public record LRCLine(long TimestampMs, string Text, IReadOnlyList<WordTiming> Words)
{
    public bool HasWordTiming => Words.Count > 0;
}

public record SongLyrics(
    string Title,
    string Artist,
    string? Album,
    IReadOnlyList<LRCLine> Lines,
    string Source,
    long DurationMs
)
{
    public (LRCLine? Current, LRCLine? Next) GetCurrentLine(long positionMs)
    {
        LRCLine? current = null;
        LRCLine? next = null;

        for (int i = 0; i < Lines.Count; i++)
        {
            if (Lines[i].TimestampMs <= positionMs)
            {
                current = Lines[i];
                next = i + 1 < Lines.Count ? Lines[i + 1] : null;
            }
            else break;
        }

        return (current, next);
    }
}
