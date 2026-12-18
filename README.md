# GameNow

A fullscreen Windows 11 front end that starts at sign-in and shows tiles for
**Steam Big Picture** and any games you add. It stays out of the way while a game runs.

## What it does

- **Windows 98 look**: teal desktop, grey beveled window, navy title bar and classic selected-item highlight.
- **Launches at Windows startup**: toggle on the "Start with Windows" tile (per-user `Run` key, no admin rights).
- **Steam Big Picture tile** opens Steam's own Big Picture mode.
- **Import Steam games**: reads your installed Steam games from every library folder. Already-added games are skipped.
- **Add game**: a Steam game (App ID or Steam link) or any `.exe` on the PC.
- **Sections across the top**: Home, Games (Steam games and Big Picture), Apps (programs, websites and media apps), Utilities (import games, add a game, play time, captures, storage) and Settings. Switch with LB/RB or Tab; Up from the first row reaches the tabs, where left/right also switch.
- **Look (GameNow Obsidian)**: a dark, cinematic design: the selected game's artwork and colour fill the background, cards show edge-to-edge art, and the bottom bar lists only the buttons that do something here. **Settings → Theme** offers Obsidian and Light palettes; **Settings → Dynamic background** turns the moving background off. Settings are grouped rows with a description of the selected one on the right.
- **Layouts**: Settings → Layout picks how Home looks. **Classic** is the tabs and rows. **Obsidian Orbit** puts every game on one round field, the most recently played in the middle: move a lens with the left stick, change the filter (Most played, A to Z, Favourites, Colour) with LT and RT, switch tabs with LB and RB, press Start for the Control Centre and hold it for two seconds for a menu dial. Design notes: [docs/design/orbit.md](docs/design/orbit.md).
- **Organise**: press X on a tile for its options: favourite, shelf, controller mode, Move (then left/right) and Remove. Switch tile size in Settings.
- **Icons**: Big Picture uses `steam.exe`'s icon, Steam games use Steam's library artwork, and programs use their `.exe` icon. Icons are cached in `%APPDATA%\GameNow\icons`.
- **Wi-Fi** (Settings): nearby networks with signal strength; pick one and type its password with the on-screen keyboard. GameNow adds it the way Windows' own Wi-Fi menu does (Windows stores the password encrypted), so it reconnects by itself later. Saved and open networks connect straight away. Networks with a company sign-in (Enterprise) still need Windows' settings. GameNow never writes network names or passwords to its log.
- **Bluetooth** (Settings): your paired controllers, headsets and other devices, and which are connected. **Pair a new device** opens Windows' own Bluetooth page with the controller working as a mouse; close it and GameNow comes back. (Pairing itself stays in Windows: it needs Windows Runtime APIs and sometimes a PIN prompt.)
- **Captures** (Utilities): screenshots and Game Bar clips (Pictures > Screenshots, Videos > Captures), newest first. Pick one to view it in Windows' viewer, with the controller as a mouse; the quick menu brings you back.
- **Storage** (Utilities): free space on each drive (drives under 10% free are flagged), your biggest Steam games, and what Steam is downloading, updating or has paused, with progress. The Storage card shows how many Steam downloads are running.
- **Plex on Home** (Settings → Plex, linked with a code on your phone): **Continue Watching**, your **Watchlist** and **Recently Added on Plex** (the newest films, episodes and seasons on your server) as Home shelves with posters. Pick one to play it in Plex's web player, signed in. If the server stops answering, the last lists stay.
- **Profiles** (Settings → Profile): one GameNow per person on a shared PC, up to 8. Each profile has its own games, favourites, play time, settings and Plex link (so Continue Watching is each person's own); artwork, the SteamGridDB key, the phone remote pairing and website sign-ins are shared. Switching restarts GameNow. Removing a profile keeps its files (`%APPDATA%\GameNow\profiles\<id>`). The first profile is the existing `config.json`, so nothing moves. Update rollback restores the first profile's settings only; other profiles keep their own `config.bak.json`.
- **Spines** (Settings → Layout): Home as one shelf of spines, in sections Playing, Recent, A to Z, Apps, Utilities and Settings. Left and right move along it, LB and RB jump a section, Y jumps to a letter, View goes to Settings and back, and Start opens the Control Centre from the top. The selected spine opens to show the game's art and logo. Classic stays the default.
- **Light on resources** (Settings, under Appearance): one switch for a smaller PC. It turns off moving backgrounds, the background that follows the selected game, the startup animation, the artwork screensaver (a dim clock is shown instead) and the focus glow. Turn it off and each comes back as it was, unless you changed it yourself in the meantime.
- **Accessibility** (Settings): **Text size** (Normal, Large, Larger), **High contrast** (solid panels, strong outlines, a yellow highlight), **Reduce motion** (no sliding, zooming or moving backgrounds) and **Swap A and B** (B selects and A goes back, in GameNow only; games are not affected).
- **Steam launch prompts**: while a Steam game starts, GameNow stays behind Steam's own windows. If the game hasn't appeared after 25 seconds and a Steam prompt is in front (for example a DirectX or launch-option picker), GameNow says "Check Steam for a prompt" underneath it and ignores the controller, so a button press can't pick Retry by mistake. Answer the prompt and the game starts as usual; GameNow comes back when it quits. If you cancel the prompt and GameNow doesn't come forward, open the quick menu and choose Back to GameNow (or press Ctrl+Alt+G).
- **Quitting a Steam game**: GameNow waits behind the game, so you see it, not the desktop, when the game closes. Once the game has clearly closed and Steam agrees, your game's tile is back in a couple of seconds. If anything else is on screen at that moment, such as a Steam prompt, GameNow waits a little longer and stays underneath it.
- **Controller**: works with Xbox pads (XInput), a Steam Controller running through Steam Input, and — without Steam — DualSense, DualShock 4, Switch Pro and most other gamepads (through the bundled SDL3 library). Several controllers can drive GameNow at once. On PlayStation pads the touchpad click works as **View**. If every controller disconnects while GameNow is on screen, a banner says so until one is back (the phone remote, keyboard and mouse keep working). GameNow only reads them: it does not change rumble, lights or the controller's mode, so games and Steam see the pad exactly as before.
- **Mouse pointer**: stays hidden inside GameNow until you move the mouse, click or scroll, and hides again 2 seconds after you stop or as soon as you press a controller button. The Windows pointer outside GameNow is unchanged.

  | Button | In GameNow |
  |---|---|
  | D-pad / left stick | Browse |
  | A | Launch / select |
  | B | Back (returns to the exact tile you came from) |
  | X | Options for the selected item |
  | Y | Search (coming in a later update) |
  | LB / RB | Previous / next section |
  | LT / RT | Jump a page of tiles |
  | Menu (Start) | Quick settings |
  | View | Settings; press again (or B) to go back |

  Buttons that are part of the quick menu combination (View + LB + RB by default) act when you
  let go, so reaching for the quick menu never also switches sections.
- **Websites full screen:** add a website under Apps (Add game → Website). It opens full screen in GameNow. Press **Back** on your controller to return to the launcher. Logins and cookies are kept between visits.
- **Controller on websites:** D-pad moves a highlight between buttons and links, **A** selects, **B** goes back a page, **Start** plays/pauses, **LB/RB** skip to the previous/next track, the left stick scrolls, and **View** returns to GameNow. Websites open in their own window, which has no access to GameNow.
- **Stock tiles:** Steam Big Picture (Games), Plex, YouTube Music and Netflix (Apps) are always added. Plex opens the Plex HTPC app and Netflix opens the Netflix app from the Microsoft Store; if either is not installed, GameNow opens its download page or Store page instead. YouTube Music opens full screen in GameNow. Removed stock tiles come back with **Settings → Restore stock tiles**. Their artwork lives in `gamenow/web/stock/<tile id>.png`.
- **Artwork from SteamGridDB:** under **Settings → SteamGridDB**, paste a free API key from [steamgriddb.com](https://www.steamgriddb.com) (sign in, then Preferences → API). GameNow then downloads a tile picture and a banner for each Steam game (by App ID) and program (by name) that lacks one; **Utilities → Refresh artwork** fetches them all again. Art is saved in `%APPDATA%\GameNow\art`, the key in `%APPDATA%\GameNow\steamgriddb_key.txt`. Stock tiles keep their own artwork.
- **Log file:** problems with icons, launches and websites are written to `%APPDATA%\GameNow\gamenow.log`.
- **Recall hotkey**: while a game runs, press **Ctrl+Alt+G** to bring GameNow back. If another app already uses that combination, the hint is hidden.
- **Adding games from the controller:** the Add game dialog opens on-screen, but typing the App ID or name needs a keyboard or mouse.
- **Stays out of the way**: when you launch something, GameNow hides completely. It comes back when the game exits (after a short grace period, so launcher hand-offs don't bounce it back early).

## Setup

1. Install **Python 3.10+** from python.org. In the installer, keep **tcl/tk and IDLE** ticked (the default).
2. Clone this repo somewhere permanent (the startup entry points at this folder).
3. Run `GameNow.pyw` by double-clicking it (it uses `pythonw.exe`, so no console window).
4. Select **Start with Windows: Off** to turn it on. It will now launch at each sign-in.

Install the dependencies: `py -m pip install --require-hashes -r requirements-lock.txt` (exact, hash-checked versions; `requirements.txt` gives the supported ranges) (pywebview for the screen, psutil for detecting launcher-based games). The screen uses Microsoft Edge WebView2, which ships with Windows 11.

Tests: `python -m unittest discover -s tests` and `node --test tests/js/nav.test.js`.

To preview the screen in a browser with sample data, open `gamenow/web/preview.html`. The real app uses `gamenow/web/index.html`, which has no sample data.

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

## Updating GameNow

For current GameNow - Obsidian builds, use the verified prerelease in [HANDOFF.md](HANDOFF.md) and the manual playtest procedure in [VALIDATION.md](VALIDATION.md). The automatic update and recovery details below describe the legacy `GameNow.exe` installation.

- **Settings → Update GameNow** checks for a newer build, downloads it, checks its SHA-256, and restarts GameNow on the new version. A release without a checksum is refused.
- Releases are numbered (`build-<number>-<commit>`): only a higher number is offered, so an update never goes backwards.
- GameNow also checks once at startup and shows a notice if an update is available.
- **Rollback:** the previous `GameNow.exe` is kept as `GameNow.old.exe` until the new version has run for 2 minutes. If the new version keeps crashing before that, the supervisor (below) puts the previous version back, with the settings from before the update, and that build is not offered again.
- **Not yet:** releases are not code-signed. The checksum only proves the download is the file GitHub published; signing needs a certificate or key the owner controls (see the review notes).

## Recovery: the supervisor and safe mode

`GameNow.exe` carries a small second program, `GameNowSupervisor.exe`, which it installs to `%LOCALAPPDATA%\GameNow\`. **Start with Windows** and **Replace Windows desktop** start the supervisor, which starts GameNow and watches it:

- GameNow crashes or stops responding for 45 s: it is restarted.
- Three crashes in two minutes: a just-installed update is rolled back if it never ran properly; otherwise GameNow starts in **safe mode** (only the essentials), which offers: try again, go back to the previous version, start with fresh settings (the old ones are kept), or open the Windows desktop.
- Safe mode crashes too, GameNow is missing, or you choose Exit GameNow while it replaces the desktop: the Windows desktop starts. The TV is never left on a black screen.
- **Hold View + Menu on the controller while the PC starts** to go straight to the Windows desktop.

The GameNow updater never replaces the supervisor in the same step as GameNow, so a bad update cannot break its own recovery. Settings made before this version (a sign-in entry or desktop replacement that starts `GameNow.exe` directly) are moved to the supervisor automatically.

## Your data

- `config.json` is written to a temporary file, flushed to disk and then swapped in, so a crash or power cut leaves the old or the new file, never half of one.
- A copy of the last file that loaded correctly is kept as `config.bak.json`. If `config.json` cannot be read, it is moved aside as `config.corrupt-<time>.json` (never deleted), the last good copy is used, and GameNow tells you.
- The Plex token, SteamGridDB key and phone remote key are encrypted for your Windows account (DPAPI).

**The repo is public, so updates need no token.** If you ever make the repo private again, create a fine-grained personal access token with *Contents: Read-only* on `xk4l1br384/GameNow` and save it as one line in `%APPDATA%\GameNow\update_token.txt`.

Updates only install from the built `GameNow.exe`. Running from source just checks and reports.

## Steam Controller

GameNow reads controllers through **XInput**. Steam Input presents a Steam Controller to Windows as
an XInput pad, so:

1. Keep Steam running (it's usually started at sign-in too).
2. In Steam: **Settings → Controller → General Controller Settings**, make sure the Xbox/XInput
   support for Steam Controller is on.
3. For full Steam Input mapping (your own button layout) on this launcher, add `GameNow.pyw` as a
   **Non-Steam Game** (*Games → Add a Non-Steam Game*) and set its controller config in Steam. Steam
   Input then applies to GameNow the same way it does to your games.

## Console features

**Quick menu.** Press **View + LB + RB** together at any time: in a game, an app, a website or the
launcher. To use other buttons, choose *Settings → Quick menu buttons*, hold the combination you
want and let go. Pick one Steam and your games don't use, such as LS + RS (Guide on
its own works too, but Steam opens its own menu on it). The **Control Centre** slides in on the
right: the time and status, CPU/GPU/RAM, then a volume slider, media buttons, the app in front
(**Switch**, **Close**, **Force close**) and a grid of tiles. The D-pad moves in any direction,
A selects, B closes (or goes back from Power, Switch to, Notifications and Wi-Fi and Bluetooth).

- Back to GameNow, and Volume (left/right to change, A to mute).
- **Controller as**: Off, Mouse or Keyboard for the app in front (remembered per app).
- **Switch to**: every other open app or game window (as Alt+Tab would list them, without GameNow or Windows itself); pick one to bring it to the front.
- **Notifications**: GameNow's own: a controller battery running low, a Steam download finishing, a screenshot saved, an update ready. The latest 20 are listed here (with *Clear all*), and a banner appears when GameNow is on screen. Windows' own notifications are left as they are (there is no documented way to hold them back).
- **Screenshot**: takes one with Windows' Win+PrtScn (saved to Pictures > Screenshots) after the menu is out of the way.
- **Media**: play/pause, next and previous for whatever is playing (Spotify, a browser, Plex and other apps that use Windows media controls), even when it is not in front. GameNow does not show the track name yet (that needs Windows Runtime APIs GameNow does not use).
- Close the app in front. It's asked to close first; if it's still running after 4 seconds, it's ended.
  GameNow never closes itself or Windows processes.
- **Resolution** (A for the next one) for the screen GameNow or the app is on. Refresh rate and sound output work the same way. A new resolution is on trial: choose **Keep this resolution** within 15 seconds or the old one comes back, so a mode the TV cannot show never leaves you with a black screen.
- **Wi-Fi and Bluetooth**: opens GameNow's Wi-Fi or Bluetooth screen (the app in front keeps running).
- Toggle HDR (sends Windows 11's Win+Alt+B), Windows desktop, Sleep, Restart and Shut down.
  Closing an app and the power items ask for a second A press.

**Mouse mode** is for apps without controller support. The left stick moves the cursor and the right
stick scrolls. RT or A left-clicks (hold to drag), LT or X right-clicks. B is Escape, the D-pad sends
arrow keys and Start is Enter. Netflix and the Windows desktop start in mouse mode; switch any app
from the quick menu. It turns off when you return to GameNow.

**Keyboard mode** is for TV-style apps: the D-pad or left stick sends arrow keys, A is Enter, B is
Escape, X is Space, LB/RB are Page Up/Down and Start is play/pause.

**Launch screen.** "Launching *name*..." covers the launcher until the game or app is on screen,
instead of flashing the desktop. Press B to dismiss it early. When the app exits, GameNow comes back
to the front with the tile you started it from selected. For a game outside Steam, GameNow stays open
underneath it instead of hiding, even if it can't tell which window is the game's, so quitting shows
GameNow rather than the desktop. B on the launch screen only works while GameNow is in front; it never
closes the game.

**Sessions.** GameNow knows a game is running from Steam itself or, for games Steam does not report,
from any program running in the game's install folder. If you pick something that is already running
(after returning with *Back to GameNow*, for example), GameNow switches to it instead of starting a
second copy. If something does not start, a prompt offers **Retry** (A) or **Back** (B).
If the game is running but its window hasn't shown, Retry watches that copy again and brings its
window forward; it never starts a second copy.

**Websites in Edge** (Settings, off by default) opens website tiles in Microsoft Edge as full-screen
apps, each with its own profile and sign-in, with the controller as a mouse. When off, websites open
inside GameNow with controller navigation.

**YouTube (TV).** The YouTube tile opens YouTube's TV interface in Microsoft Edge, full screen, with
its own profile in `%APPDATA%\GameNow\edge-tv`. It runs in keyboard mode. Close it from the quick
menu. **Settings → YouTube** switches between the TV interface and the regular website (inside
GameNow, with controller navigation); GameNow also uses the website when Edge is not installed.

**Home.** The first section is a dashboard of shelves, one at a time under a large hero, with a line naming the next shelf; up/down moves between them:
**Jump Back In** (your five most recently played games and apps: Steam's own history plus launches
from GameNow, ending with **Surprise me** and **All Games**, which opens the Games tab), **Favorites**,
then **Movies & TV**, **Music** and **Apps**. Before anything has been played, **Your Games** takes Jump
Back In's place. Within a
shelf the most recently played come first, and the category shelves themselves follow what you
played last. Empty shelves are hidden. Mark favourites and choose an item's shelf with X.

**Status bar.** Shown top right: connected controllers with their battery level, Wi-Fi, Ethernet or
offline, and the time.

**Clock.** **Settings → Clock** sets how the time looks at the top right, on the dim screen and on
the screensaver. Press A, move up and down to a row, and press left or right to change it:
**Time format** (Automatic follows your Windows language, or 12-hour, or 24-hour), **Show the date**
(Off, the day, or the day and date) and **Clock size** (Normal or Large). B closes it.

**Intro video.** The first time Obsidian starts, it plays its intro video. Any button skips it. To see
it every time, turn on **Settings → Intro video every start**.

**Sounds and dimming.** Navigation clicks can be turned off in Settings. After 10 minutes without input,
the launcher dims to a drifting clock to protect OLED TVs. Choose Off, 5, 10 or 20 minutes; any
button wakes it.

**Startup animation.** The Obsidian logo shows full screen while the library loads. To use your own video, save it as
`%APPDATA%\GameNow\boot.mp4`. Any button skips it, and Settings turns it off.

**Replace Windows desktop** (Settings, off by default) makes GameNow start instead of the taskbar and
desktop when you sign in, for this Windows account only. The quick menu's *Windows desktop* item
starts the normal desktop when you need it. Turning the setting off restores the usual desktop at
the next sign-in. If GameNow ever fails to start: press Ctrl+Alt+Delete, open Task Manager, choose
*Run new task* and type `explorer`.

### Podcasts

Media → Podcasts plays podcasts inside GameNow, and they keep playing while you play a game.

1. In Pocket Casts (or another podcast app), export your podcasts as an OPML file and save it to Downloads, Documents or Desktop on this PC.
2. In GameNow, go to Media → Podcasts → Set up podcasts and choose the file. This copies your podcast list only; nothing is signed in.
3. Pick an episode and press A. Press A on it again to pause.
4. Open the Control Centre and choose Podcast to skip back 10 s, pause, skip forward 30 s, change the podcast's own volume, or stop. Your game's sound and the Windows volume don't change.

GameNow remembers where you stopped each episode on this PC. It doesn't sync with Pocket Casts on your phone yet.

## Limitations and things to check on your PC

The full, current list is in `KNOWN_ISSUES.md`. The main points:

This was written on Linux, where the Windows-specific parts can't be run. The pure logic (config,
navigation, launch watching) is covered by tests, but please verify these on Windows:

- **Big Picture detection** looks for a visible window titled exactly `Steam Big Picture Mode`
  (`gamenow/win.py`). If your Steam shows a different title, change `BIG_PICTURE_TITLE`. Until it's
  detected, GameNow restores itself after 60 seconds.
- **Steam game detection** reads `HKCU\Software\Valve\Steam\RunningAppID`, which Steam sets while a
  game runs.
- **Programs** count as running while the launched process is alive, or while any process started
  since launch runs from the same folder. Launcher stubs that start the game from that folder are handled.
  A game in a different folder than the stub is not detected; add its real `.exe` or add it as a Steam game.
- **Escape** on the GameNow screen: tap it to open the Control Centre, or hold it for three
  seconds to exit GameNow (a bar shows while you hold). In a dialog it cancels; Backspace is Back.
- **Keyboard and mouse** work fully. Adding and removing games uses standard Windows dialogs, so
  those steps need keyboard or mouse.
- The icon step runs PowerShell (built into Windows) once per tile.
- **Guide button** (if you choose it for the quick menu) is read through XInput's undocumented
  `XInputGetStateEx`. If your setup does not report it, pick other buttons.
- **YouTube TV** depends on YouTube accepting Edge's TV identity. If YouTube stops serving it,
  set **Settings → YouTube** to *Website* (or change `TV_USER_AGENT` in `gamenow/launcher.py`).
- **Not built yet:** automatic per-app HDR or resolution changes, and showing the playing track's
  name (Windows Runtime media sessions).

## Project documents

| File | What it holds |
|---|---|
| `ARCHITECTURE.md` | How GameNow is built, with a map of every file |
| `DECISIONS.md` | Why things are the way they are, including approaches that were turned down |
| `KNOWN_ISSUES.md` | Open bugs, limitations and what is not yet checked on Windows |
| `ROADMAP.md` | What comes next |
| `CHANGELOG.md` | What changed, build by build |
| `docs/reviews/` | The independent code reviews behind milestones 18–39 |
| `VALIDATION.md` | Checklist for trying each feature on the PC and TV |
| `AGENTS.md`, `HANDOFF.md` | Authoritative development instructions and the current session handoff |

**Games library:** Obsidian shows games in a portrait grid with a compact selection header. Up from the first row reaches Search, Sort and All games / Favourites only beside the Games library heading on the left; Up again reaches the section tabs. Y opens Search directly. Sort cycles My order, A–Z, Recently played and Most played. LT/RT skip two rows; X opens options. Move is available only in My order with All games. Apps use square artwork. Sorting and filtering are session-only.

**Safe browser preview (no Windows integration):** open `gamenow/web/preview.html?boot=off` in a browser from a local checkout. Try `&games=0`, `&games=150` or `&games=1000` for library sizes, `&theme=light`, `&text=larger`, `&contrast=high`, `&motion=reduce`, `&swap=on`, `&size=small`, `&art=off` or `&art=missing`. Use arrows/Enter/Backspace and Tab/Shift+Tab; tap Escape for the Control Centre, hold it for the exit request. Artwork is generated sample art and actions are simulated. `menu-preview.html` previews the Control Centre independently.

## GameNow Obsidian Preview (isolated Windows build)
Starting with the renamed previews, download `GameNow-Obsidian-Preview.exe` from a GameNow Obsidian Preview prerelease on GitHub Releases (tags `obsidian-preview-*`). Earlier prerelease links and assets keep their original names. Keep it in its own folder and close other GameNow builds and their supervisors before launching as a normal user. The independent build retains `%APPDATA%\\GameNow-Preview` for continuity with existing settings and games. Interactive audio, media, display, Wi-Fi, Bluetooth, power, desktop and app switching/closing use the existing Windows handlers and confirmations; these affect the actual PC. Startup registration, shell replacement, taskbar modification, supervisor installation, automatic updater, phone remote and restart-based profile switching remain disabled. Do not run alongside another GameNow shell. Manual downloads only; no production data migration. Exit via Settings > Exit GameNow or Alt+F4.

The preview keeps the same data folder to retain imported games and settings. Close any other GameNow build before opening it. Home's right-side vertical rail shows the active shelf and moves with Up/Down; no rail for zero or one shelf.

**Build number:** the line under the GameNow logo names the build you are running and when it was built, for example "Build 142 · Dec 12, 2026, 10:40 AM EST". The same number is in the release notes. Quote it in bug reports.

**Top tabs:** Home, Games, Media & Apps, Utilities, Settings. LB/RB cycles through the full rail in both directions; Home wraps back to Settings and Settings wraps forward to Home.

**Media & Apps:** Up/Down switches between Apps, Movies & TV, Music, Podcasts and any available Plex shelves. Browse and launch from one tab; streaming shortcuts appear only on their media shelf. To reorder ordinary app shortcuts, use X → Move on the Apps shelf, then Left/Right and A to finish. This leaves the order of shortcuts on other shelves intact.

**Prism Control Centre:** the bottom dock is grouped by available controls. Left/Right chooses a category, A or Up enters its panel, Down at the bottom or Back returns to the dock, and Back from the dock dismisses the menu. Volume uses Left/Right within its panel. The independent build enables existing system controls, with hardware-dependent availability and confirmation prompts. These are preview-only prereleases and manual downloads; they never become the production latest release.

**Installed library:** Steam, Epic and GOG discovery checks installation status after startup, on return from games and from **Utilities → Refresh games**. Turn on **Settings → Add new games automatically** to add new store games on the next refresh. It starts off for profiles without a saved choice. **Utilities → Import games**, **Add shortcut** and **Scan folder** let you choose shortcuts to add. RetroArch imports are manual. Saved shortcuts and their favourites and play history stay in the library when installations go offline. Use **Restore hidden items** to undo an explicit Hide. To choose the folder, press A on the folder box: a folder tree opens with your drives. Right opens a folder, Left closes it, A uses the selected folder, and Y (or X on the box) types a path instead. **Settings → Game drive** picks the drive the tree opens on. The folder scan remembers the last path, has limits, skips common installer and support directories, and does not follow links. Use a narrower folder if the results are partial.
