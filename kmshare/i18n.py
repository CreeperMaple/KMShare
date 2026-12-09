"""User-facing text in Traditional Chinese and English. t("key", name=...) looks up
the current language; set_language() switches it."""
import ctypes

LANGUAGES = {"zh": "中文", "en": "English"}   # shown in the picker in their own language

STRINGS = {
    "zh": {
        "title": "鍵鼠共享",
        "status_starting": "啟動中…",
        "status_radio_off": "藍牙未開啟：請到 設定 > 藍牙與裝置 打開",
        "status_advertising": "等待裝置連線",
        "status_connected": "{name} 已連線",
        "status_error": "藍牙發生錯誤，詳見 kmshare.log",
        "controlling": "鍵盤滑鼠正在操作",
        "pc": "電腦",
        "this_pc": "這台電腦",
        "device": "裝置",
        "master": "總開關",
        "edge_switch": "推邊緣切換",
        "return_hotkey": "切回電腦熱鍵",
        "toggle_hotkey": "總開關熱鍵",
        "speed": "裝置游標速度",
        "help": "使用說明",
        "press_keys": "請按下新的組合鍵…",
        "err_no_modifier": "熱鍵至少要包含 Ctrl / Alt / Shift / Win 其中一個，請再設定一次。",
        "err_same_hotkey": "兩個熱鍵不能一樣，請換一個組合。",
        "hint_advertising": "第一次使用：在平板或手機的藍牙設定裡點選「{pc}」配對。\n配對過的裝置會自動連上。",
        "hint_off": "總開關已關閉：鍵盤滑鼠只操作電腦。按 {toggle} 重新開啟。",
        "hint_on_device": "按 Alt+Tab 或 {hotkey} 回到電腦。",
        "hint_connected": "切過去：Alt+Tab 選「{device}」{edge}。\n回到電腦：Alt+Tab 或 {hotkey}。",
        "hint_edge": "，或滑鼠往{edge}推出螢幕",
        "window_caption": "選這個視窗就切過去",
        "ok": "知道了",
        "more_from_author": "作者的其他作品",
        "more_from_author_link": "Cube Arcade · Minecraft 開房連線平台",
    },
    "en": {
        "title": "KM Share",
        "status_starting": "Starting…",
        "status_radio_off": "Bluetooth is off: turn it on in Settings > Bluetooth & devices",
        "status_advertising": "Waiting for a device to connect",
        "status_connected": "{name} connected",
        "status_error": "Bluetooth error, see kmshare.log",
        "controlling": "Keyboard and mouse are controlling",
        "pc": "This PC",
        "this_pc": "this PC",
        "device": "Device",
        "master": "Sharing",
        "edge_switch": "Switch at screen edge",
        "return_hotkey": "Back-to-PC hotkey",
        "toggle_hotkey": "On/off hotkey",
        "speed": "Device cursor speed",
        "help": "Help",
        "press_keys": "Press the new key combination…",
        "err_no_modifier": "A hotkey needs at least one of Ctrl / Alt / Shift / Win. Try again.",
        "err_same_hotkey": "The two hotkeys must be different. Pick another combination.",
        "hint_advertising": "First time: on your tablet or phone, open Bluetooth settings and pick "
                            "\"{pc}\".\nPaired devices reconnect on their own.",
        "hint_off": "Sharing is off: the keyboard and mouse only control this PC. "
                    "Press {toggle} to turn it back on.",
        "hint_on_device": "Press Alt+Tab or {hotkey} to come back to the PC.",
        "hint_connected": "Switch over: Alt+Tab to \"{device}\"{edge}.\n"
                          "Back to the PC: Alt+Tab or {hotkey}.",
        "hint_edge": ", or push the mouse off the {edge} edge",
        "window_caption": "Pick this window to switch over",
        "ok": "Got it",
        "more_from_author": "More from the author",
        "more_from_author_link": "Cube Arcade · Minecraft room hosting",
    },
}

# combobox labels, and the word used inside a sentence
EDGE_LABELS = {
    "zh": {"right": "右", "left": "左", "top": "上", "bottom": "下"},
    "en": {"right": "Right", "left": "Left", "top": "Top", "bottom": "Bottom"},
}
EDGE_WORDS = {
    "zh": EDGE_LABELS["zh"],
    "en": {"right": "right", "left": "left", "top": "top", "bottom": "bottom"},
}

_lang = "zh"


def system_language() -> str:
    """Chinese Windows -> zh, anything else -> en."""
    try:
        return "zh" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x04 else "en"
    except (AttributeError, OSError):
        return "en"


def set_language(lang: str) -> None:
    global _lang
    _lang = lang if lang in STRINGS else "en"


def language() -> str:
    return _lang


def t(key: str, **kw) -> str:
    text = STRINGS[_lang][key]
    return text.format(**kw) if kw else text


def edge_labels() -> dict:
    return EDGE_LABELS[_lang]


def edge_word(edge: str) -> str:
    return EDGE_WORDS[_lang][edge]
