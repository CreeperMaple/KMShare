"""Build dist/KMShare.exe (one file, no console). Needs Python 3.10 with the packages
in requirements.txt plus PyInstaller:  py -3.10 -m pip install pyinstaller
Then:  py -3.10 build_exe.py"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

subprocess.run([
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
    "--onefile", "--windowed",
    "--name", "KMShare",
    "--icon", str(ROOT / "assets" / "kmshare.ico"),
    "--add-data", f"{ROOT / 'assets' / 'kmshare.ico'};assets",
    "--collect-submodules", "winrt",      # WinRT projections are loaded by name
    "--distpath", str(ROOT / "dist"),
    "--workpath", str(ROOT / "build"),
    "--specpath", str(ROOT / "build"),
    str(ROOT / "KMShare.pyw"),
], check=True)
print("\nbuilt", ROOT / "dist" / "KMShare.exe")
