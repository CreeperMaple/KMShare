"""Where settings and the log live.

Run from source: next to the project, as before. Run as the packaged KMShare.exe:
%APPDATA%\\KMShare, because a one-file exe unpacks itself to a temporary folder that
is deleted on exit, and the exe itself may sit somewhere read-only."""
import os
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)

if FROZEN:
    DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "KMShare"
else:
    DATA_DIR = Path(__file__).resolve().parent.parent

# files shipped with the program (the icon): inside the exe's unpack folder when frozen
ASSET_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "assets"

SETTINGS_PATH = DATA_DIR / "settings.json"
LOG_PATH = DATA_DIR / "kmshare.log"
ICON_PATH = ASSET_DIR / "kmshare.ico"


def ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
