"""Load/save user settings as JSON next to the program."""
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

EDGES = ("right", "left", "top", "bottom")
SPEED_MIN, SPEED_MAX = 0.05, 3.0
SPEED_STEP = 0.05
DEFAULT_TOGGLE = (["ctrl", "alt"], 0x4B)  # Ctrl+Alt+K

from .paths import SETTINGS_PATH as DEFAULT_PATH


@dataclass
class Settings:
    enabled: bool = True
    edge: str = "right"
    edge_enabled: bool = True
    hotkey_mods: list = field(default_factory=lambda: ["ctrl", "alt"])
    hotkey_vk: int = 0x25  # Left arrow
    speed: float = 1.0
    toggle_mods: list = field(default_factory=lambda: list(DEFAULT_TOGGLE[0]))
    toggle_vk: int = DEFAULT_TOGGLE[1]
    device_name: str = ""   # last connected device, shown before it reconnects
    language: str = ""      # "zh" / "en"; empty = follow the Windows display language

    def sanitized(self) -> "Settings":
        s = Settings(**asdict(self))
        if s.edge not in EDGES:
            s.edge = "right"
        s.speed = max(SPEED_MIN, min(SPEED_MAX, float(s.speed)))
        s.hotkey_mods, s.hotkey_vk = _clean_hotkey(s.hotkey_mods, s.hotkey_vk, (["ctrl", "alt"], 0x25))
        s.toggle_mods, s.toggle_vk = _clean_hotkey(s.toggle_mods, s.toggle_vk, DEFAULT_TOGGLE)
        if (sorted(s.toggle_mods), s.toggle_vk) == (sorted(s.hotkey_mods), s.hotkey_vk):
            s.toggle_mods, s.toggle_vk = list(DEFAULT_TOGGLE[0]), DEFAULT_TOGGLE[1]
        s.enabled = bool(s.enabled)
        s.edge_enabled = bool(s.edge_enabled)
        s.device_name = s.device_name.strip()[:64] if isinstance(s.device_name, str) else ""
        if s.language not in ("zh", "en"):
            s.language = ""
        return s


def _clean_hotkey(mods, vk, default):
    mods = [m for m in mods if m in ("ctrl", "alt", "shift", "win")] if isinstance(mods, list) else []
    if not isinstance(vk, int) or not 0 < vk < 256 or not mods:
        # a bare key as hotkey would be unusable on the iPad
        return list(default[0]), default[1]
    return mods, vk


def load(path: Path = DEFAULT_PATH) -> Settings:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        known = {k: v for k, v in data.items() if k in Settings.__dataclass_fields__}
        return Settings(**known).sanitized()
    except (OSError, ValueError, TypeError):
        return Settings()


def save(settings: Settings, path: Path = DEFAULT_PATH) -> None:
    Path(path).write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2),
                          encoding="utf-8")
