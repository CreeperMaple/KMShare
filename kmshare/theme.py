"""Dark theme for the settings window (ttk 'clam' recoloured) + Windows dark title bar."""
import ctypes
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# Graphite with a slight blue cast; one calm blue accent for "the iPad has the input".
BG = "#1D2128"        # window
PANEL = "#262B34"     # status block, buttons, fields
BORDER = "#353B46"
TEXT = "#E4E8EE"
MUTED = "#8C95A3"
ACCENT = "#5B9FE3"
GREEN, AMBER, RED = "#4CC38A", "#E3A94B", "#E5636B"

FAMILY = "Microsoft JhengHei UI"


class Theme:
    def __init__(self, root: tk.Tk):
        self.root = root
        # Tk scales point sizes by DPI but not plain pixel distances; px() does that.
        self.factor = float(root.tk.call("tk", "scaling")) * 72 / 96
        self.body = tkfont.Font(root, family=FAMILY, size=11)
        self.small = tkfont.Font(root, family=FAMILY, size=10)
        self.hero = tkfont.Font(root, family=FAMILY, size=22, weight="bold")
        self.heading = tkfont.Font(root, family=FAMILY, size=13, weight="bold")
        self._style()

    def px(self, v: float) -> int:
        return int(round(v * self.factor))

    def _style(self):
        r = self.root
        r.configure(bg=BG)
        s = ttk.Style(r)
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=TEXT, font=self.body,
                    bordercolor=BORDER, lightcolor=BG, darkcolor=BG,
                    troughcolor=PANEL, focuscolor=ACCENT, selectbackground=ACCENT,
                    selectforeground="#FFFFFF", fieldbackground=PANEL, insertcolor=TEXT)
        s.configure("TFrame", background=BG)
        s.configure("Panel.TFrame", background=PANEL)
        s.configure("TLabel", background=BG, foreground=TEXT)
        s.configure("Muted.TLabel", foreground=MUTED, font=self.small)
        s.configure("Heading.TLabel", font=self.heading)
        s.configure("Link.TLabel", foreground=MUTED, font=self.small)
        s.configure("LinkHover.TLabel", foreground=ACCENT, font=self.small)
        s.configure("AccentLink.TLabel", foreground=ACCENT, font=self.small)
        s.configure("AccentLinkHover.TLabel", foreground=TEXT, font=self.small)
        s.configure("Panel.TLabel", background=PANEL)
        s.configure("PanelMuted.TLabel", background=PANEL, foreground=MUTED, font=self.small)
        s.configure("Hero.TLabel", background=PANEL, font=self.hero)
        s.configure("HeroIpad.TLabel", background=PANEL, font=self.hero, foreground=ACCENT)

        s.configure("TButton", background=PANEL, foreground=TEXT, bordercolor=BORDER,
                    lightcolor=PANEL, darkcolor=PANEL, padding=(self.px(10), self.px(4)))
        s.map("TButton", background=[("pressed", BORDER), ("active", "#2E3440")],
              bordercolor=[("focus", ACCENT), ("active", MUTED)])

        s.configure("TCheckbutton", background=BG, foreground=TEXT,
                    indicatorbackground=PANEL, indicatorforeground="#FFFFFF",
                    indicatormargin=(0, 0, self.px(6), 0), indicatorsize=self.px(14),
                    upperbordercolor=BORDER, lowerbordercolor=BORDER)
        s.map("TCheckbutton",
              background=[("active", BG)],
              indicatorbackground=[("selected", ACCENT), ("active", "#2E3440")],
              foreground=[("disabled", MUTED)])

        s.configure("TCombobox", fieldbackground=PANEL, background=PANEL, foreground=TEXT,
                    arrowcolor=TEXT, bordercolor=BORDER, lightcolor=PANEL, darkcolor=PANEL,
                    padding=(self.px(6), self.px(2)))
        s.map("TCombobox",
              fieldbackground=[("readonly", PANEL), ("disabled", BG)],
              foreground=[("disabled", MUTED)], arrowcolor=[("disabled", BORDER)],
              bordercolor=[("focus", ACCENT)],
              selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", TEXT)])
        # the drop-down list is a plain Tk listbox
        r.option_add("*TCombobox*Listbox.background", PANEL)
        r.option_add("*TCombobox*Listbox.foreground", TEXT)
        r.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        r.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")
        r.option_add("*TCombobox*Listbox.font", self.body)

        s.configure("Horizontal.TScale", background=ACCENT, troughcolor=PANEL,
                    bordercolor=BORDER, lightcolor=ACCENT, darkcolor=ACCENT,
                    sliderlength=self.px(16), sliderthickness=self.px(16))
        s.map("Horizontal.TScale", background=[("active", "#7DB4EA")])
        s.configure("TSeparator", background=BORDER)
        s.configure("TEntry", fieldbackground=PANEL, foreground=TEXT, insertcolor=TEXT,
                    bordercolor=BORDER, lightcolor=PANEL, darkcolor=PANEL,
                    padding=(self.px(4), self.px(3)))
        s.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)])

    def dark_title_bar(self, window=None):
        """Windows 10 20H1+/11: DWMWA_USE_IMMERSIVE_DARK_MODE."""
        window = window or self.root
        try:
            window.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
            value = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value),
                                                       ctypes.sizeof(value))
        except (AttributeError, OSError):
            pass
