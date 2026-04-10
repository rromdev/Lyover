using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Lyover.Models;
using Button         = System.Windows.Controls.Button;
using Color          = System.Windows.Media.Color;
using ColorConverter = System.Windows.Media.ColorConverter;
using FontFamily     = System.Windows.Media.FontFamily;
using Brushes        = System.Windows.Media.Brushes;
using MessageBox     = System.Windows.MessageBox;

namespace Lyover.UI;

public partial class SettingsWindow : Window
{
    private AppSettings _settings;
    private string _textColor;
    private string _bgColor;

    public event Action<AppSettings>? SettingsApplied;

    // Anchor buttons
    private readonly Dictionary<string, Button> _anchorBtns = [];
    private string _selectedAnchor;

    public SettingsWindow(AppSettings settings)
    {
        InitializeComponent();
        _settings = settings with { };  // record copy
        _textColor = settings.TextColor;
        _bgColor   = settings.BackgroundColor;
        _selectedAnchor = settings.Anchor;

        Loaded += (_, _) =>
        {
            PopulateFontFamilies();
            BuildAnchorGrid();
            LoadFromSettings();
        };
    }

    // ─── Font families ───────────────────────────────────────────────────────
    private void PopulateFontFamilies()
    {
        foreach (var f in Fonts.SystemFontFamilies.OrderBy(f => f.Source))
            FontFamilyBox.Items.Add(f.Source);
        FontFamilyBox.Text = _settings.FontFamily;
        FontFamilyBox.SelectionChanged += (_, _) => UpdatePreview();
    }

    // ─── Anchor grid ─────────────────────────────────────────────────────────
    private void BuildAnchorGrid()
    {
        string[] anchors =
        [
            "top-left",    "top-center",    "top-right",
            "center-left", "center",        "center-right",
            "bottom-left", "bottom-center", "bottom-right",
        ];

        for (int i = 0; i < 3; i++)
        {
            AnchorGrid.RowDefinitions.Add(new RowDefinition { Height = new GridLength(44) });
            AnchorGrid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(80) });
        }

        for (int i = 0; i < anchors.Length; i++)
        {
            var anchor = anchors[i];
            var btn = new Button
            {
                Content = anchor.Replace("-", "\n"),
                FontSize = 10,
                Margin = new Thickness(2),
                Tag = anchor,
            };
            btn.Click += (_, _) => SelectAnchor(anchor);
            Grid.SetRow(btn, i / 3);
            Grid.SetColumn(btn, i % 3);
            AnchorGrid.Children.Add(btn);
            _anchorBtns[anchor] = btn;
        }

        SelectAnchor(_selectedAnchor);
    }

    private void SelectAnchor(string anchor)
    {
        _selectedAnchor = anchor;
        foreach (var (key, btn) in _anchorBtns)
            btn.Background = key == anchor
                ? new SolidColorBrush(Color.FromRgb(58, 123, 213))
                : new SolidColorBrush(Color.FromRgb(58, 58, 58));
    }

    // ─── Load ────────────────────────────────────────────────────────────────
    private void LoadFromSettings()
    {
        var s = _settings;
        FontFamilyBox.Text    = s.FontFamily;
        FontSizeBox.Text      = s.FontSize.ToString();
        FontWeightBox.Text    = s.FontWeight;
        TextOpacitySlider.Value = s.TextOpacity;
        BgOpacitySlider.Value   = s.BackgroundOpacity;
        BgRadiusBox.Text        = s.BackgroundRadius.ToString();
        LinesBox.SelectedIndex  = s.LinesVisible - 1;
        MarginXSlider.Value     = s.MarginX;
        MarginYSlider.Value     = s.MarginY;
        OffsetSlider.Value      = s.OffsetMs;
        AutoHideBox.IsChecked   = s.AutoHideWhenPaused;
        FadeSongsBox.IsChecked  = s.FadeOnSongChange;
        FadeSlider.Value        = s.FadeDurationMs;
        StartWithWindowsBox.IsChecked = s.StartWithWindows;
        StartMinimizedBox.IsChecked   = s.StartMinimized;

        TextColorBtn.Background = BrushOf(s.TextColor);
        BgColorBtn.Background   = BrushOf(s.BackgroundColor, s.BackgroundOpacity);
        SelectAnchor(s.Anchor);
        UpdatePreview();
    }

    // ─── Collect ─────────────────────────────────────────────────────────────
    private AppSettings CollectSettings()
    {
        _settings.FontFamily        = FontFamilyBox.Text;
        _settings.FontSize          = double.TryParse(FontSizeBox.Text, out var fs) ? fs : 28;
        _settings.FontWeight        = (FontWeightBox.SelectedItem as ComboBoxItem)?.Content?.ToString() ?? "Normal";
        _settings.TextColor         = _textColor;
        _settings.TextOpacity       = TextOpacitySlider.Value;
        _settings.BackgroundColor   = _bgColor;
        _settings.BackgroundOpacity = BgOpacitySlider.Value;
        _settings.BackgroundRadius  = double.TryParse(BgRadiusBox.Text, out var br) ? br : 10;
        _settings.LinesVisible      = LinesBox.SelectedIndex + 1;
        _settings.Anchor            = _selectedAnchor;
        _settings.MarginX           = MarginXSlider.Value;
        _settings.MarginY           = MarginYSlider.Value;
        _settings.OffsetMs          = (int)OffsetSlider.Value;
        _settings.AutoHideWhenPaused  = AutoHideBox.IsChecked == true;
        _settings.FadeOnSongChange    = FadeSongsBox.IsChecked == true;
        _settings.FadeDurationMs      = (int)FadeSlider.Value;
        _settings.StartWithWindows    = StartWithWindowsBox.IsChecked == true;
        _settings.StartMinimized      = StartMinimizedBox.IsChecked == true;
        return _settings;
    }

    // ─── Event handlers ──────────────────────────────────────────────────────
    private void OnSettingChanged(object s, RoutedPropertyChangedEventArgs<double> e) => UpdatePreview();

    private void UpdatePreview()
    {
        try
        {
            var family = FontFamilyBox.Text;
            var size   = double.TryParse(FontSizeBox.Text, out var fs) ? fs : 28;
            PreviewText.FontFamily = new FontFamily(family);
            PreviewText.FontSize   = size;
            var opacity = TextOpacitySlider.Value;
            var c = (Color)ColorConverter.ConvertFromString(_textColor);
            c.A = (byte)(opacity * 255);
            PreviewText.Foreground = new SolidColorBrush(c);

            var bg = (Color)ColorConverter.ConvertFromString(_bgColor);
            bg.A = (byte)(BgOpacitySlider.Value * 255);
            (PreviewText.Parent as Border ?? PreviewText.Parent as FrameworkElement)!
                .SetValue(Border.BackgroundProperty, new SolidColorBrush(bg));

            TextOpacityLbl.Content = $"{(int)(TextOpacitySlider.Value * 100)}%";
            BgOpacityLbl.Content   = $"{(int)(BgOpacitySlider.Value * 100)}%";
            MarginXLbl.Content     = $"{(int)MarginXSlider.Value}px";
            MarginYLbl.Content     = $"{(int)MarginYSlider.Value}px";
            OffsetBox.Text         = $"{(int)OffsetSlider.Value} ms";
            FadeLbl.Content        = $"{(int)FadeSlider.Value}ms";
        }
        catch { }
    }

    private void PickTextColor(object s, RoutedEventArgs e)
    {
        var dlg = new System.Windows.Forms.ColorDialog();
        if (dlg.ShowDialog() == System.Windows.Forms.DialogResult.OK)
        {
            _textColor = $"#{dlg.Color.R:X2}{dlg.Color.G:X2}{dlg.Color.B:X2}";
            TextColorBtn.Background = BrushOf(_textColor);
            UpdatePreview();
        }
    }

    private void PickBgColor(object s, RoutedEventArgs e)
    {
        var dlg = new System.Windows.Forms.ColorDialog();
        if (dlg.ShowDialog() == System.Windows.Forms.DialogResult.OK)
        {
            _bgColor = $"#{dlg.Color.R:X2}{dlg.Color.G:X2}{dlg.Color.B:X2}";
            BgColorBtn.Background = BrushOf(_bgColor, BgOpacitySlider.Value);
            UpdatePreview();
        }
    }

    private void OnApply(object s, RoutedEventArgs e)
    {
        SettingsApplied?.Invoke(CollectSettings());
    }

    private void OnOk(object s, RoutedEventArgs e)
    {
        SettingsApplied?.Invoke(CollectSettings());
        Close();
    }

    private void OnReset(object s, RoutedEventArgs e)
    {
        _settings     = new AppSettings();
        _textColor    = _settings.TextColor;
        _bgColor      = _settings.BackgroundColor;
        LoadFromSettings();
    }

    private void ClearCache(object s, RoutedEventArgs e)
    {
        var result = MessageBox.Show(
            "Delete all cached lyrics?", "Lyover",
            MessageBoxButton.YesNo, MessageBoxImage.Question);
        if (result == MessageBoxResult.Yes)
            LyricsCache.Clear();
    }

    // ─── Helpers ─────────────────────────────────────────────────────────────
    private static SolidColorBrush BrushOf(string hex, double opacity = 1.0)
    {
        try
        {
            var c = (Color)ColorConverter.ConvertFromString(hex);
            c.A = (byte)(opacity * 255);
            return new SolidColorBrush(c);
        }
        catch { return Brushes.Gray; }
    }
}

/// <summary>Static helper so SettingsWindow can clear cache without a direct engine reference.</summary>
public static class LyricsCache
{
    public static Action? ClearAction { get; set; }
    public static void Clear() => ClearAction?.Invoke();
}
