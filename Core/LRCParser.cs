using System.Globalization;
using System.Text.RegularExpressions;

namespace Lyover.Core;

public static partial class LRCParser
{
    [GeneratedRegex(@"\[(\d{1,3}):(\d{2}(?:\.\d{1,3})?)\](.*)")]
    private static partial Regex LineTs();

    [GeneratedRegex(@"<(\d{1,3}):(\d{2}(?:\.\d{1,3})?)>([^<]*)")]
    private static partial Regex WordTs();

    public static IReadOnlyList<LRCLine> Parse(string lrcText)
    {
        var lines = new List<LRCLine>();
        var seen = new HashSet<long>();

        foreach (var raw in lrcText.Split('\n'))
        {
            var trimmed = raw.Trim();
            if (string.IsNullOrEmpty(trimmed)) continue;

            var m = LineTs().Match(trimmed);
            if (!m.Success) continue;

            long tsMs = ToMs(m.Groups[1].Value, m.Groups[2].Value);
            if (!seen.Add(tsMs)) continue;

            string textRaw = m.Groups[3].Value;
            var wordMatches = WordTs().Matches(textRaw);

            if (wordMatches.Count > 0)
            {
                var words = ParseWords(wordMatches);
                var text = string.Join("", words.Select(w => w.Word)).Trim();
                lines.Add(new LRCLine(tsMs, text, words));
            }
            else
            {
                lines.Add(new LRCLine(tsMs, textRaw.Trim(), Array.Empty<WordTiming>()));
            }
        }

        return [.. lines.OrderBy(l => l.TimestampMs)];
    }

    private static IReadOnlyList<WordTiming> ParseWords(MatchCollection matches)
    {
        var words = new List<WordTiming>();
        for (int i = 0; i < matches.Count; i++)
        {
            var m = matches[i];
            long startMs = ToMs(m.Groups[1].Value, m.Groups[2].Value);
            long endMs = i + 1 < matches.Count
                ? ToMs(matches[i + 1].Groups[1].Value, matches[i + 1].Groups[2].Value)
                : startMs + 2000;
            words.Add(new WordTiming(m.Groups[3].Value, startMs, endMs));
        }
        return words;
    }

    public static string Format(IReadOnlyList<LRCLine> lines) =>
        string.Join("\n", lines.Select(l =>
        {
            int mins = (int)(l.TimestampMs / 60_000);
            double secs = (l.TimestampMs % 60_000) / 1000.0;
            return $"[{mins:D2}:{secs:00.00}]{l.Text}";
        }));

    private static long ToMs(string min, string sec) =>
        long.Parse(min) * 60_000 +
        (long)(double.Parse(sec, CultureInfo.InvariantCulture) * 1000);
}
