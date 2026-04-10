using System.IO;
using System.Text.Json;

namespace Lyover.Models;

public record AppSettings
{
    // ── Display ──────────────────────────────────────────────────────────────
    public string  FontFamily        { get; set; } = "Segoe UI";
    public double  FontSize          { get; set; } = 28;
    public string  FontWeight        { get; set; } = "Normal";
    public string  TextColor         { get; set; } = "#FFFFFF";
    public double  TextOpacity       { get; set; } = 1.0;
    public string  OutlineColor      { get; set; } = "#000000";
    public double  OutlineWidth      { get; set; } = 1.5;
    public string  BackgroundColor   { get; set; } = "#000000";
    public double  BackgroundOpacity { get; set; } = 0.50;
    public double  BackgroundRadius  { get; set; } = 10;
    public int     LinesVisible      { get; set; } = 2;

    // ── Position ─────────────────────────────────────────────────────────────
    public string  Anchor   { get; set; } = "bottom-center";
    public double  MarginX  { get; set; } = 0;
    public double  MarginY  { get; set; } = 28;
    public int     Monitor  { get; set; } = 0;

    // ── Sync ─────────────────────────────────────────────────────────────────
    public int     OffsetMs { get; set; } = 0;

    // ── Behavior ─────────────────────────────────────────────────────────────
    public bool    AutoHideWhenPaused  { get; set; } = true;
    public bool    FadeOnSongChange    { get; set; } = true;
    public int     FadeDurationMs      { get; set; } = 400;
    public string  HotkeyToggle        { get; set; } = "F9";
    public string  HotkeyOffsetUp      { get; set; } = "F10";
    public string  HotkeyOffsetDown    { get; set; } = "F11";

    // ── System ───────────────────────────────────────────────────────────────
    public bool    StartWithWindows { get; set; } = false;
    public bool    StartMinimized   { get; set; } = false;

    // ── Persistence ──────────────────────────────────────────────────────────
    private static readonly string Path = System.IO.Path.Combine(  // explicit to avoid conflict
        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
        "Lyover", "settings.json");

    public static AppSettings Load()
    {
        try
        {
            if (System.IO.File.Exists(Path))
                return JsonSerializer.Deserialize<AppSettings>(System.IO.File.ReadAllText(Path)) ?? new();
        }
        catch { }
        return new();
    }

    public void Save()
    {
        try
        {
            System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(Path)!);
            System.IO.File.WriteAllText(Path, JsonSerializer.Serialize(this,
                new JsonSerializerOptions { WriteIndented = true }));
        }
        catch { }
    }
}
