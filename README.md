# GameNow

A fullscreen Windows 11 front end that starts at sign-in and shows tiles for
**Steam Big Picture** and any games you add. It stays out of the way while a game runs.

## What it does

- **Launches at Windows startup** (toggle on the "Start with Windows" tile; uses the per-user `Run` key, no admin rights).
- **Steam Big Picture tile**, which opens Steam's own Big Picture mode.
- **Add game**: a Steam game (by App ID or Steam link) or any `.exe` on the PC.
- **Icons**: Big Picture uses `steam.exe`'s icon, Steam games use Steam's library artwork, and programs use their `.exe` icon. Icons are cached in `%APPDATA%\GameNow\icons`.
- **Controller**: D-pad, left stick, A = launch, Y = remove. Works with any XInput pad, including a Steam Controller running through Steam Input.
- **Stays out of the way**: when you launch something, GameNow hides completely (no taskbar entry, no window). It comes back when the game exits. If the game never appears, it returns after a timeout, so it can't get stuck hidden.

## Setup

1. Install **Python 3.10+** from python.org. In the installer, keep **tcl/tk and IDLE** ticked (the default).
2. Clone this repo somewhere permanent (the startup entry points at this folder).
3. Run `GameNow.pyw` by double-clicking it (it uses `pythonw.exe`, so no console window).
4. Select **Start with Windows: Off** to turn it on. It will now launch at each sign-in.

No third-party packages are required. Tests (Linux or Windows): `python -m unittest discover -s tests`.

## Build a standalone .exe

If you'd rather not install Python on the mini PC, build a single `GameNow.exe`:

1. On your Windows PC, install Python 3.10+ (python.org, tcl/tk included) and clone this repo.
2. Double-click `build.bat` (or run it from a terminal in the repo folder).
3. The result is `dist\GameNow.exe`. Copy it to the mini PC, e.g. `C:\GameNow\GameNow.exe`.
4. Run it once, then turn on **Start with Windows**. The startup entry points at the exe's current
   location, so toggle it off and on again if you move the file.

Notes:
- The build uses PyInstaller, which bundles Python. Build on Windows (not Linux) so it produces a Windows exe.
- The exe is unsigned, so Windows SmartScreen may warn on first run ("More info" → "Run anyway").
- Your settings and icons still live in `%APPDATA%\GameNow`, so they survive rebuilding the exe.

## Steam Controller

GameNow reads controllers through **XInput**. Steam Input presents a Steam Controller to Windows as
an XInput pad, so:

1. Keep Steam running (it's usually started at sign-in too).
2. In Steam: **Settings → Controller → General Controller Settings**, make sure the Xbox/XInput
   support for Steam Controller is on.
3. For full Steam Input mapping (your own button layout) on this launcher, add `GameNow.pyw` as a
   **Non-Steam Game** (*Games → Add a Non-Steam Game*) and set its controller config in Steam. Steam
   Input then applies to GameNow the same way it does to your games.

## Limitations and things to check on your PC

This was written on Linux, where the Windows-specific parts can't be run. The pure logic (config,
navigation, launch watching) is covered by tests, but please verify these on Windows:

- **Big Picture detection** looks for a visible window titled exactly `Steam Big Picture Mode`
  (`gamenow/win.py`). If your Steam shows a different title, change `BIG_PICTURE_TITLE`. Until it's
  detected, GameNow restores itself after 60 seconds.
- **Steam game detection** reads `HKCU\Software\Valve\Steam\RunningAppID`, which Steam sets while a
  game runs.
- **Programs** are tracked by process. A launcher that starts the game and then exits (some
  store/launcher stubs) will bring GameNow back immediately. If that happens, add the game's real
  `.exe` instead of the stub, or add it as a Steam game.
- **Keyboard and mouse** work fully. Adding and removing games uses standard Windows dialogs, so
  those steps need keyboard or mouse.
- There is **no global hotkey** to bring GameNow back while a game is running. It returns when the
  game exits.
- The icon step runs PowerShell (built into Windows) once per tile.

## Files

| Path | Purpose |
|---|---|
| `GameNow.pyw` | Entry point |
| `build.bat` | Builds `dist\\GameNow.exe` with PyInstaller |
| `gamenow/ui.py` | Fullscreen Tkinter UI, controller and keyboard input, hide/restore |
| `gamenow/launcher.py` | Starts tiles and watches for them to finish |
| `gamenow/win.py` | Windows APIs: XInput, Steam registry, Big Picture window, startup key |
| `gamenow/config.py` | Tile storage in `%APPDATA%\GameNow\config.json` |
| `gamenow/icons.py`, `make_icon.ps1` | Icon extraction and PNG conversion |
| `gamenow/nav.py` | Grid navigation |
| `tests/test_core.py` | Unit tests |
