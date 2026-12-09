[中文](README.md) | **English**

# KMShare

Use the keyboard and mouse plugged into your Windows PC to control an iPad as well. No extra hardware: the program makes Windows act as a Bluetooth keyboard + mouse for the iPad.

<h2 align="center">
  <a href="https://github.com/CreeperMaple/KMShare/releases/latest/download/KMShare.exe">⬇ Download KMShare.exe</a>
</h2>
<p align="center">Windows 10 / 11 · double-click to run, no Python needed · <a href="https://github.com/CreeperMaple/KMShare/releases">all releases</a></p>

> The exe is not code-signed. If Windows shows "Windows protected your PC" the first time, choose "More info → Run anyway".

## How to use

1. Turn on Bluetooth on the PC.
2. Double-click the downloaded `KMShare.exe`. You can also run `KMShare.pyw` from source (needs Python 3.10 and the packages in `requirements.txt`).
3. First time: on the iPad, open Settings > Bluetooth and pick this PC's name to pair. After that it reconnects whenever the program is open.
4. Switch to the iPad: `Alt+Tab` to the "iPad" window (just like switching to any other window; it is on the taskbar too),
   or push the mouse off the chosen screen edge (right by default).
5. Back to the PC: press `Alt+Tab` on the iPad (it carries on as Windows' normal Alt+Tab; release Alt to land on the previous window),
   or press the hotkey (`Ctrl+Alt+←` by default).
6. On/off hotkey (`Ctrl+Alt+K` by default) turns the whole thing on or off at any time (turning it off while on the iPad brings you straight back to the PC).
7. Closing the window ends the program.

In the window you can set: sharing on/off, switching at the screen edge (off entirely, or which edge), the back-to-PC hotkey, the on/off hotkey (click the button, then press the new combination) and the device cursor speed (0.05–3.0). Settings are stored in `settings.json`: in `%APPDATA%\KMShare\` when running the exe (the `kmshare.log` log file is there too), or in the project folder when running from source.

### Device cursor speed
While on the device, the program reads the mouse's raw movement, so Windows' "pointer speed" and "Enhance pointer precision" have no effect;
the movement only goes through the iPad's own acceleration, once (the same as a mouse connected to the iPad directly). Speed 1.0 = a mouse connected straight to the iPad.
You can also adjust it on the iPad under Settings > Accessibility > Pointer Control > Tracking Speed.

## Key mapping and limitations

- The interface is in Chinese and English. Switch with the English / 中文 link under "Help" at the bottom right; it applies immediately. The first launch follows the Windows display language.
- "Help" at the bottom right has pairing steps, everyday use and troubleshooting (filled in with your actual computer name and hotkeys). It opens on its own at startup until a device has connected once.
- The interface and Alt+Tab show the connected device's Bluetooth name (e.g. "John's iPad"), remembered in settings.json.
- Win key = Cmd on the iPad, Alt = Option. App switching on the iPad is `Win+Tab` (= Cmd+Tab).
- The "iPad" window is transparent and can't be clicked; it only appears in Alt+Tab and on the taskbar, and only while the iPad is connected and sharing is on.
- If the iPad disconnects, sharing is turned off or the program closes, control always returns to the PC.
- System-reserved combinations such as `Ctrl+Alt+Del` can't be sent to the iPad.
- Input may not be captured while the foreground window is running as administrator (a Windows permission limit).
- No shared clipboard and no drag-and-drop of files.
- Pointing devices that report absolute positions, such as drawing tablets or Remote Desktop, can't move the iPad pointer (only ordinary mice/touchpads with relative movement are supported).
- Error log: `kmshare.log`.

## Development

### Building the exe

```
py -3.10 -m pip install pyinstaller
py -3.10 build_exe.py
```

This produces `dist\KMShare.exe` (one file, no console window). The program icon `assets\kmshare.ico` is drawn by `assets\make_icon.py`.

```
python -m pip install -r requirements.txt   # use Python 3.10 (KMShare.pyw asks for 3.10)
python -m pytest tests
```

- `kmshare/switcher.py`: the switching state machine (pure logic, tested)
- `kmshare/winhook.py`: Windows low-level hooks, screen geometry
- `kmshare/ble_hid.py`: the BLE HID peripheral and report sending
- `kmshare/ipad_window.py`: the "iPad" window in Alt+Tab, focus hand-off
- `kmshare/app.py`: the tkinter window
- `kmshare/i18n.py`: interface text in Chinese and English
- `spikes/`: early feasibility tests (can be deleted)
- Design document (Chinese): `docs/specs/2026-12-09-pc-ipad-input-sharing-design.md`
