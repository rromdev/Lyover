using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Threading;
using Lyover.Models;
using Point         = System.Windows.Point;
using Color         = System.Windows.Media.Color;
using ColorConverter = System.Windows.Media.ColorConverter;
using FontFamily    = System.Windows.Media.FontFamily;

namespace Lyover.Overlay;

public partial class LyricOverlay : Window
{
    // ─── Win32 ───────────────────────────────────────────────────────────────
    private const int GWL_EXSTYLE    = -20;
    private const int WS_EX_TRANSPARENT = 0x00000020;
    private const int WS_EX_LAYERED     = 0x00080000;
    private const int WS_EX_NOACTIVATE  = 0x08000000;

    [DllImport("user32.dll")] static extern int  GetWindowLong(IntPtr hwnd, int idx);
    [DllImport("user32.dll")] static extern int  SetWindowLong(IntPtr hwnd, int idx, int style);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int vk);

    // ─── State ───────────────────────────────────────────────────────────────
    private IntPtr _hwnd;
    private bool   _clickThrough = true;
    private bool   _isDragging   = false;
    private Point  _dragOffset;

    private readonly DispatcherTimer _altTimer;

    public AppSettings Settings { get; private set; }

    // ─── Init ────────────────────────────────────────────────────────────────
    public LyricOverlay(AppSettings settings)
    {
        InitializeComponent();
        Settings = settings;
        ApplySettings(settings);

        _altTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(80) };
        _altTimer.Tick += PollAlt;
        _altTimer.Start();

        Loaded += (_, _) =>
        {
            _hwnd = new WindowInteropHelper(this).Handle;
            SetClickThrough(true);
            PositionOnScreen();
        };
    }

    // ─── Click-through ───────────────────────────────────────────────────────
    private void SetClickThrough(bool enable)
    {
        if (_hwnd == IntPtr.Zero) return;
        _clickThrough = enable;
        var style = GetWindowLong(_hwnd, GWL_EXSTYLE);
        SetWindowLong(_hwnd, GWL_EXSTYLE, enable
            ? style |  WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_NOACTIVATE
            : (style & ~WS_EX_TRANSPARENT) | WS_EX_LAYERED | WS_EX_NOACTIVATE);
    }

    private void PollAlt(object? s, EventArgs e)
    {
        bool alt = (GetAsyncKeyState(0x12) & 0x8000) != 0;
        if (alt  &&  _clickThrough) SetClickThrough(false);
        if (!alt && !_clickThrough && !_isDragging) SetClickThrough(true);
    }

    // ─── Alt+drag ────────────────────────────────────────────────────────────
    protected override void OnMouseLeftButtonDown(System.Windows.Input.MouseButtonEventArgs e)
    {
        if ((GetAsyncKeyState(0x12) & 0x8000) != 0)
        {
            _isDragging = true;
            _dragOffset = e.GetPosition(this);
            CaptureMouse();
        }
        base.OnMouseLeftButtonDown(e);
    }

    protected override void OnMouseMove(System.Windows.Input.MouseEventArgs e)
    {
        if (_isDragging)
        {
            var p = e.GetPosition(null);
            Left = p.X - _dragOffset.X;
            Top  = p.Y - _dragOffset.Y;
        }
        base.OnMouseMove(e);
    }

    protected override void OnMouseLeftButtonUp(System.Windows.Input.MouseButtonEventArgs e)
    {
        if (_isDragging) { _isDragging = false; ReleaseMouseCapture(); SetClickThrough(true); }
        base.OnMouseLeftButtonUp(e);
    }

    // ─── Text ────────────────────────────────────────────────────────────────
    public void SetLines(string current, string? next)
    {
        Dispatcher.Invoke(() =>
        {
            CurrentLine.Text = current;

            bool hasNext = Settings.LinesVisible > 1 && !string.IsNullOrEmpty(next);
            NextLine.Text       = next ?? "";
            NextLine.Visibility = hasNext ? Visibility.Visible : Visibility.Collapsed;
        });
    }

    public void SetVisible(bool visible, bool animate = true)
    {
        Dispatcher.Invoke(() =>
        {
            if (animate && Settings.FadeDurationMs > 0)
            {
                var anim = new DoubleAnimation(visible ? 1.0 : 0.0,
                    TimeSpan.FromMilliseconds(Settings.FadeDurationMs));
                BeginAnimation(OpacityProperty, anim);
            }
            else
            {
                Opacity = visible ? 1.0 : 0.0;
            }
        });
    }

    // ─── Position ────────────────────────────────────────────────────────────
    public void PositionOnScreen()
    {
        var screen = System.Windows.Forms.Screen.AllScreens
            .ElementAtOrDefault(Settings.Monitor) ?? System.Windows.Forms.Screen.PrimaryScreen!;

        var wa = screen.WorkingArea;
        double sw = wa.Width, sh = wa.Height;

        // Force layout update to get real dimensions
        UpdateLayout();
        double w = ActualWidth  > 0 ? ActualWidth  : 900;
        double h = ActualHeight > 0 ? ActualHeight : 80;
        double mx = Settings.MarginX, my = Settings.MarginY;

        (Left, Top) = Settings.Anchor switch
        {
            "top-left"      => (wa.Left + mx,                wa.Top + my),
            "top-center"    => (wa.Left + (sw - w) / 2,      wa.Top + my),
            "top-right"     => (wa.Right - w - mx,           wa.Top + my),
            "center-left"   => (wa.Left + mx,                wa.Top + (sh - h) / 2),
            "center"        => (wa.Left + (sw - w) / 2,      wa.Top + (sh - h) / 2),
            "center-right"  => (wa.Right - w - mx,           wa.Top + (sh - h) / 2),
            "bottom-left"   => (wa.Left + mx,                wa.Bottom - h - my),
            "bottom-right"  => (wa.Right - w - mx,           wa.Bottom - h - my),
            _               => (wa.Left + (sw - w) / 2,      wa.Bottom - h - my), // bottom-center
        };
    }

    // ─── Apply settings ──────────────────────────────────────────────────────
    public void ApplySettings(AppSettings s)
    {
        Settings = s;
        Dispatcher.Invoke(() =>
        {
            var fontFamily = new FontFamily(s.FontFamily);
            var fontWeight = s.FontWeight switch
            {
                "Light" => FontWeights.Light,
                "Bold"  => FontWeights.Bold,
                "Black" => FontWeights.Black,
                _       => FontWeights.Normal,
            };

            // Current line
            CurrentLine.FontFamily  = fontFamily;
            CurrentLine.FontSize    = s.FontSize;
            CurrentLine.FontWeight  = fontWeight;
            CurrentLine.Foreground  = BrushOf(s.TextColor, s.TextOpacity);

            // Next line
            NextLine.FontFamily  = fontFamily;
            NextLine.FontSize    = s.FontSize * 0.76;
            NextLine.FontWeight  = fontWeight;
            NextLine.Foreground  = BrushOf(s.TextColor, s.TextOpacity * 0.55);

            // Background
            var bg = (Color)ColorConverter.ConvertFromString(s.BackgroundColor);
            bg.A = (byte)(s.BackgroundOpacity * 255);
            LyricBorder.Background    = new SolidColorBrush(bg);
            LyricBorder.CornerRadius  = new CornerRadius(s.BackgroundRadius);

            PositionOnScreen();
        });
    }

    private static SolidColorBrush BrushOf(string hex, double opacity)
    {
        var c = (Color)ColorConverter.ConvertFromString(hex);
        c.A = (byte)(opacity * 255);
        return new SolidColorBrush(c);
    }
}
