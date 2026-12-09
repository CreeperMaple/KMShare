"""The "使用說明" window: setup steps, daily use and troubleshooting, written with the
user's actual computer name, device name and hotkeys."""
import tkinter as tk
import webbrowser
from tkinter import ttk

from . import i18n, keymap, theme
from .i18n import t

MORE_FROM_AUTHOR_URL = "https://cubearcade.net"


def guide_sections(*, pc: str, device: str, hotkey: str, toggle: str,
                   edge_enabled: bool, edge: str, lang: str = "zh"):
    """[(heading, numbered, [paragraphs])]. Pure, so it can be tested.
    device is "" when nothing has ever connected; edge is the word for the edge."""
    return (_sections_en if lang == "en" else _sections_zh)(
        pc=pc, device=device, hotkey=hotkey, toggle=toggle, edge_enabled=edge_enabled, edge=edge)


def _sections_zh(*, pc, device, hotkey, toggle, edge_enabled, edge):
    dev = device or "平板或手機"
    switch_ways = f"Alt+Tab 選「{device or '裝置'}」" + (f"，或把滑鼠往{edge}推出螢幕" if edge_enabled else "")
    return [
        ("第一次設定", True, [
            "打開電腦的藍牙：設定 > 藍牙與裝置。",
            f"在{dev}的藍牙設定裡，點選「{pc}」配對。兩邊跳出配對確認時都按同意。",
            "上方顯示綠燈「已連線」就完成了。之後只要開著這個程式，配對過的裝置會自動連上。",
            "iPhone 要先到 設定 > 輔助使用 > 觸控 > 輔助觸控 開啟，才會出現滑鼠游標。",
        ]),
        ("日常使用", False, [
            f"切到{dev}：{switch_ways}。",
            f"回到電腦：在{dev}上按 Alt+Tab（接著就是平常的 Alt+Tab），或按 {hotkey}。",
            f"總開關：{toggle} 可以隨時暫停或恢復。關掉時鍵盤滑鼠只操作電腦。",
            "游標太快或太慢：調整「裝置游標速度」，可以拖動、點兩側微調，或直接輸入數字。"
            "iPad 也可以在 設定 > 輔助使用 > 指標控制 調整追蹤速度。",
            "按鍵對應：Win 鍵 = iPad 的 Cmd，Alt = Option。iPad 切換 App 用 Win+Tab。",
            "關掉這個視窗就會結束程式，裝置也會斷線。",
        ]),
        ("常見問題", False, [
            f"連不上：確認電腦藍牙已開啟。還是不行的話，在{dev}的藍牙設定裡把「{pc}」"
            "忘記此裝置，再重新配對一次。",
            f"游標不動：先按 {hotkey} 回到電腦，確認上方是「已連線」，再切過去試試。"
            "如果當時最前面是以系統管理員身分執行的視窗，可能會影響滑鼠。",
            "Ctrl+Alt+Del 這類系統按鍵一定會由電腦處理，無法轉給裝置。",
            "不支援在電腦和裝置之間複製貼上或拖放檔案。",
        ]),
    ]


def _sections_en(*, pc, device, hotkey, toggle, edge_enabled, edge):
    dev = device or "your tablet or phone"
    switch_ways = (f"Alt+Tab to \"{device or 'Device'}\""
                   + (f", or push the mouse off the {edge} edge of the screen" if edge_enabled else ""))
    return [
        ("First-time setup", True, [
            "Turn on Bluetooth on this PC: Settings > Bluetooth & devices.",
            f"On {dev}, open Bluetooth settings and pick \"{pc}\". "
            "Accept the pairing prompt on both sides.",
            "When the green \"connected\" light shows at the top, you're done. From then on, "
            "paired devices reconnect whenever this program is open.",
            "iPhone: first turn on Settings > Accessibility > Touch > AssistiveTouch, "
            "or no pointer will appear.",
        ]),
        ("Everyday use", False, [
            f"Switch to {dev}: {switch_ways}.",
            f"Back to the PC: press Alt+Tab on {dev} (it carries on as a normal Alt+Tab), "
            f"or press {hotkey}.",
            f"Sharing on/off: {toggle} pauses or resumes at any time. "
            "When off, the keyboard and mouse only control this PC.",
            "Cursor too fast or slow: change \"Device cursor speed\" by dragging, clicking either "
            "side for small steps, or typing a number. On iPad you can also set "
            "Settings > Accessibility > Pointer Control > Tracking Speed.",
            "Keys: Win = Cmd on iPad, Alt = Option. Win+Tab switches apps on iPad.",
            "Closing this window ends the program and disconnects the device.",
        ]),
        ("Troubleshooting", False, [
            f"Won't connect: check that Bluetooth on this PC is on. If it still fails, "
            f"on {dev} choose \"Forget This Device\" for \"{pc}\" and pair again.",
            f"Pointer doesn't move: press {hotkey} to come back, check that the top says "
            "connected, then switch over again. A window running as administrator in front "
            "can interfere with the mouse.",
            "System keys such as Ctrl+Alt+Del are always handled by the PC and can't be sent "
            "to the device.",
            "Copy-paste and drag-and-drop between the PC and the device are not supported.",
        ]),
    ]


class GuideWindow:
    def __init__(self, app):
        self.app = app
        self.win = None

    def close(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.destroy()
        self.win = None

    def show(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            return
        app, th = self.app, self.app.theme
        px = th.px
        cfg = app.cfg
        sections = guide_sections(
            pc=app.pc_name, device=app.known_device_name, lang=i18n.language(),
            hotkey=keymap.hotkey_label(cfg.hotkey_mods, cfg.hotkey_vk),
            toggle=keymap.hotkey_label(cfg.toggle_mods, cfg.toggle_vk),
            edge_enabled=cfg.edge_enabled, edge=i18n.edge_word(cfg.edge))

        self.win = w = tk.Toplevel(app.root)
        w.title(t("help"))
        w.configure(bg=theme.BG)
        w.resizable(False, False)
        w.transient(app.root)
        f = ttk.Frame(w, padding=px(24))
        f.pack(fill="both", expand=True)
        wrap = px(460)
        for i, (heading, numbered, paragraphs) in enumerate(sections):
            ttk.Label(f, text=heading, style="Heading.TLabel").pack(
                anchor="w", pady=(px(20) if i else 0, px(6)))
            for n, text in enumerate(paragraphs, 1):
                row = ttk.Frame(f)
                row.pack(anchor="w", fill="x", pady=(px(4), 0))
                mark = f"{n}." if numbered else "•"
                ttk.Label(row, text=mark, width=2, style="Muted.TLabel").pack(side="left", anchor="n")
                # Tk breaks lines at spaces first, which leaves ragged gaps in Chinese
                # text; non-breaking spaces let it wrap between characters instead.
                if i18n.language() == "zh":   # English must keep wrapping at spaces
                    text = text.replace(" ", "\u00a0")
                ttk.Label(row, text=text, wraplength=wrap,
                          justify="left").pack(side="left", anchor="w")
        ttk.Separator(f).pack(fill="x", pady=(px(22), px(14)))
        footer = ttk.Frame(f)
        footer.pack(fill="x")
        more = ttk.Frame(footer)
        more.pack(side="left", anchor="w")
        ttk.Label(more, text=t("more_from_author"), style="Muted.TLabel").pack(anchor="w")
        link = ttk.Label(more, text=t("more_from_author_link"), style="AccentLink.TLabel", cursor="hand2")
        link.pack(anchor="w")
        link.bind("<Button-1>", lambda e: webbrowser.open(MORE_FROM_AUTHOR_URL))
        link.bind("<Enter>", lambda e: link.config(style="AccentLinkHover.TLabel"))
        link.bind("<Leave>", lambda e: link.config(style="AccentLink.TLabel"))
        ttk.Button(footer, text=t("ok"), command=w.destroy).pack(side="right", padx=(px(16), 0))
        w.bind("<Escape>", lambda e: w.destroy())
        th.dark_title_bar(w)
        # open next to the main window
        app.root.update_idletasks()
        w.geometry(f"+{app.root.winfo_rootx() + px(30)}+{app.root.winfo_rooty() + px(30)}")
        w.focus_force()
