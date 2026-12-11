# Windows validation checklist

The automated tests (Python and JavaScript) run on every push, along with a self-test of the built exes on Windows. They cover the logic, but not real hardware, the TV, the network or the Windows features listed below. Nothing here is marked as validated until it has been tried on the real PC.

Tick each item after trying it on the TV PC with the latest release. Note anything odd, and include `%APPDATA%\GameNow\gamenow.log`, which records what happened.

## Before starting
- [ ] Update from the previous build with **Settings → Update GameNow**. GameNow restarts by itself.
- [ ] `gamenow.log` shows the new build id and `controller: XInput found, SDL3 on`.

## Recovery (milestones 18–21)
- [ ] Damage `config.json` (e.g. delete its last character), then start GameNow.
  - Your games are still there, from `config.bak.json`.
  - A notice says what happened.
  - The damaged file is kept as `config.corrupt-<time>.json`.
- [ ] Hold **View + Menu** while GameNow starts: you go straight to the Windows desktop.
- [ ] End `GameNow.exe` three times in two minutes (Task Manager). The supervisor restarts it, then offers safe mode.
- [ ] In safe mode, **Restart normally** works.
- [ ] Plex, the SteamGridDB key and the phone remote still work after the update. Their keys are now encrypted.

## Controllers (milestones 24–26)
- [ ] An Xbox pad works as before, including the quick menu combination.
- [ ] Without Steam running, a DualSense or DualShock 4:
  - moves around GameNow;
  - opens the quick menu;
  - the touchpad click acts as View;
  - shows its battery in the status bar.
- [ ] Switch Pro or another pad, if you have one, behaves the same.
- [ ] Rumble and light-bar behaviour in a game is unchanged.
- [ ] Turn every controller off while GameNow is on screen: the **Controller disconnected** banner appears. Turn one on again and the banner goes away.
- [ ] Settings → **Text size** Larger, **High contrast**, **Reduce motion**: each is readable from the sofa.
- [ ] Settings → **Swap A and B**: B selects and A goes back in GameNow. In a game, the buttons are unchanged.

## Quick menu / Control Centre (milestones 27–29, 34–35, 38)
- [ ] **Switch to** lists the other open apps, and picking one brings it to the front.
- [ ] **Media**: play/pause and next work for Spotify or YouTube in a browser, even with a game in front.
- [ ] **Resolution**: change it and do nothing; after 15 seconds the old resolution comes back.
- [ ] **Resolution**: change it again and choose **Keep this resolution**; it is still set after a restart.
- [ ] **Screenshot**: a file appears in Pictures > Screenshots, and **Notifications** says so.
- [ ] **Wi-Fi and Bluetooth** opens GameNow's screens while a game keeps running.
- [ ] A controller battery going low produces a notification.

## Wi-Fi and Bluetooth (milestones 32–33)
- [ ] Settings → **Wi-Fi** lists nearby networks, with the connected one marked.
- [ ] Join a new network, typing its password with the on-screen keyboard. It connects, and the log does not contain the network name or password.
- [ ] A wrong password fails gracefully.
- [ ] Settings → **Bluetooth** lists paired devices, with connected ones first.
- [ ] **Pair a new device** opens Windows' Bluetooth page with the controller as a mouse. Closing it brings GameNow back.

## Library and media (milestones 30–31, 37)
- [ ] Utilities → **Storage**:
  - drives and free space look right;
  - the biggest Steam games are listed;
  - a Steam update in progress shows its progress.
- [ ] A finished Steam download produces a "ready to play" notification.
- [ ] Settings → **YouTube**: *TV interface* opens youtube.com/tv in Edge, and *Website* opens the normal site inside GameNow.
- [ ] Plex: **Recently Added on Plex** appears on Home after linking, and an item plays.

## Profiles (milestone 36)
- [ ] Settings → **Profile** → Add profile, then switch to it. GameNow restarts with the stock tiles only.
- [ ] Switch back: your original games, favourites and play time are all there.
- [ ] Remove the extra profile: its folder stays in `%APPDATA%\GameNow\profiles`.

## Obsidian redesign (after the `ui-obsidian` merge)
- [ ] After the update, GameNow opens in the Obsidian look: tabs across the top, the selected game's art or colour behind the title, and cards with artwork. If you had chosen Light before, Light is kept.
- [ ] LB/RB switch sections. From the first row, Up reaches the tabs, and left/right there also switch. Down or A goes back into the row.
- [ ] The focus ring is easy to see from the sofa on every screen: cards, tabs, Settings rows, dialog options, keyboard keys and Control Centre tiles.
- [ ] Settings: grouped rows, a switch or value on each, and the description on the right. The last row (Exit GameNow) is fully visible when selected.
- [ ] Settings → **Theme** cycles Obsidian → Light. **Dynamic background** Off gives a plain dark background.
- [ ] **Text size** Large and Larger make the text bigger everywhere, Control Centre included. **High contrast** and **Reduce motion** still work.
- [ ] Control Centre (View + LB + RB) in a game:
  - the slider changes the volume;
  - the media buttons work;
  - Switch / Close / Force close work, and Force close asks first, in full;
  - the tiles work: A steps refresh rate and resolution;
  - Power opens Sleep / Restart / Shut down / Lock;
  - B goes back, then closes.
- [ ] Nothing is cut off at your TV's resolution and Windows scaling. Note both if something is.
- [ ] Moving around feels instant: no lag from the background fading or cards scaling.

## Still needs a decision from you
- **Code signing:** SmartScreen will keep warning about the exe until it is signed. That needs a certificate, and a decision on who holds the key and where CI may use it.
- **Splitting `web/app.js` into modules:** recommended in the review. It is postponed until the features above are confirmed on the TV, so a large refactor does not mix with first-time validation.
- **Track name in the quick menu and pairing inside GameNow:** both need Windows Runtime APIs (a new dependency).

## Obsidian refinement checks
- [ ] Games grid: left/right stay on a row, up/down traverse rows; first-row Up reaches toolbar, toolbar Up reaches tabs. LT/RT skip two rows. Small tile size changes density.
- [ ] Search, sort and favourites work using only controller, including an empty filter. Sorting never changes saved order; Move only works with My order and All games.
- [ ] Selection survives section switches and refreshes. Search can find a game hidden by favourites filter. Options works by mouse and controller.
- [ ] Artwork, progress and favourite status update; reduced motion stops smooth scrolling. Test long libraries and larger text/high contrast at TV resolution.
- [ ] Legacy Classic/dark preferences migrate to Obsidian and Light remains selectable. With Swap A/B, Control Centre confirmation labels match input. Repeated Enter does not confirm destructive actions.

- [ ] Home: next shelf is discoverable, active card stays visible after moving between shelves, refreshing, resizing, text-size changes and returning from another section. Static/high-contrast mode does not show background art.
- [ ] Settings: scrolling and focus remain stable while navigating and changing values.
- [ ] Control Centre: group labels are readable, long confirmation text wraps, navigation retains focus, and a refresh or reopening requires a fresh confirmation.

- [ ] Open the browser preview with 0, 150, and 1000 games; check sorting, focus, missing art, large text, high contrast and reduced motion before testing the real executable. Preview actions are simulated.

## Packaged preview checks
- [ ] Run packaged self-test and check all results pass. Close production before preview launch. Check preview badge and separate AppData directory; original config, registry entries, supervisor, updater files and taskbar marker untouched.
- [ ] Test actual Xbox / DualSense navigation, imports, launch and return, Plex sign-in in separate WebView storage; verify disabled actions cannot modify production. Exit preview normally. Do not install it as the shell.

- [ ] Check Netflix, YouTube, Plex and YouTube Music artwork is centered, fully readable and proportionate on Movies & TV / Music shelves and square Apps tiles. Check both tile sizes, 720p through 4K, Light/high contrast, and focus scaling. No changes to game cover cropping.

- [ ] Home shelf position: one vertical indicator stays fixed in the right gutter while active pill moves up/down; count matches shelf selection, no clipping of last card. Test first/last shelf, one shelf, refresh, reduced motion, 720p/4K and large text. Verify streaming hero wordmarks are readable. Confirm ChatGPT executable title and retained preview data.

- [ ] Media: LB/RB and mouse tabs enter the Media view, video/music/Plex shelves appear in fixed order, game/utility cards are excluded, empty shelves are omitted. Select and return from a service, switch between Media/Home/Apps, and check restored focus and vertical position. Confirm no additional login or duplicate library records; check six tabs at 720p and larger text.

- [ ] Bottom Control Centre: open on launcher and while a game/app is active; check correct monitor, taskbar clearance, DPI, 720p/4K, larger text, high contrast and reduced motion. Left/Right changes category; A/Up enters panel; Down at bottom or B returns to dock; B dismisses. Confirm volume, media, submenu and confirmation controls remain correct. Test no-input/empty controls and returning focus. Exclusive fullscreen may not show the overlay; do not inject into game processes.
- [ ] ChatGPT release assets include renamed exe, hash and packaged self-test. Verify prerelease flag, unique `chatgpt-` tag, and existing production latest release unchanged.

- [ ] Start with installed Steam/Epic/GOG games; compare Games and Jump Back In, hide/restore utilities, uninstall/reinstall and refresh. Verify favourites/artwork retained. Scan local games folder/drive, select actual game EXEs, verify duplicate same-executable prevention and launch/return. Test inaccessible/partial scans and cancellation. No execution during scan.

- [ ] Open/dismiss Control Centre, then quit via Settings; verify both PyInstaller processes disappear and immediate relaunch succeeds. Repeat with Alt+F4 on main window and after opening/closing website. Ensure returning from a game still works and external apps aren't killed. Check compact dock at 720p/1080p/4K and larger text, volume/output row fully reachable. Hide Framepacer from Jump Back In; ensure absent from Games/Home after refresh/restart. Restore hidden items; remove manual app shortcut without deleting app.

- [ ] Prism: test 720p, 1080p, 1440p and 4K, both inline and native fallback. Check compact capsule, caret safe margins, telemetry stacking, bottom-first Audio/Media/Capture/Display/Network, scrollable overflow and remapping. Close via B/menu chord; exact dashboard focus restored and no duplicate hint bar. Verify no orphan process after opening each overlay. Check power confirmations and resolution reversion in non-preview tests only; preview blocks those actions. Browser preview uses F2 to open Prism; menu-preview.html shows full simulated capabilities.

- [ ] Independent full-control build: verify all six supported Prism categories; test Wi-Fi adapter absent/present, Bluetooth pairing handoff, HDR supported/unknown, resolution timeout/Keep, audio and media, application switch and desktop return. Cancel power and close/force-close confirmations first; test real actions only when safe and work is saved. Confirm old library/settings persist, startup/shell/automatic updates stay blocked, and Quit still leaves no process.

- [ ] Appearance: cycle palettes/glow, check both HUD hosts, high contrast, static background, cover fit and persistence after relaunch.

- [ ] Add a Steam App ID not detected as installed after background sync; confirm it remains visible, favourite/history survive restart and refresh, Steam handoff works as expected, install/reconnect updates the label, and explicit Hide still hides it. This does not yet change offline local/Epic/GOG visibility.


## ChatGPT: offline game persistence
- [ ] Favourite and play a scanned local game, disconnect its drive, refresh library; the card and history remain, with an installation warning. Attempt launch, confirm reconnect message. Reconnect and refresh; launch succeeds and metadata remains. Repeat for GOG and check Epic handoff. Hide remains independent of availability.


## ChatGPT: owner playtest regression checks
- [ ] Power > Exit GameNow: cancel confirmation first, then confirm; check Task Manager for no GameNow process, relaunch successfully. Repeat from both inline and external menu; leave a harmless running app open to confirm it is not terminated. No Windows+D.
- [ ] Existing manual executable shortcut with Shelf = Game appears in Games, not Apps; artwork, launch arguments, favourites and history persist. Cycle back to App and verify the reverse, then restore Game and restart. Reordering respects the chosen category.

- [ ] X > Rename for a manually added game and a store title; edit using controller keyboard, cancel once, save, verify Home/Games/Apps/search/recent names and unchanged launch target. Restart and refresh discovery; verify alias persists, then restore by entering original name. Check long/blank name errors.

- [ ] Utilities: check five-wide group rows, all controls accessible by D-pad, up/down between short groups and LT/RT, mouse activation, no focus clipping at 720p/1080p/4K and large text; verify Add shortcut, refresh, restore, storage and captures invoke existing actions. Surprise me remains on Home for eligible libraries. Check SteamGridDB art unchanged.

## ChatGPT: optional automatic importing

- [ ] In the independent ChatGPT installation, confirm **Settings → Add new games automatically** starts Off for a profile with no saved choice. Refresh with a new Steam, Epic or GOG installation and verify only saved shortcuts appear. Check that availability labels update and manually import a game.
- [ ] Turn the setting on and refresh. Verify newly detected store games are added once, and hidden games stay hidden. Turn it off and restart. Confirm the setting stays Off and previously saved shortcuts, favourites and play history are retained.

- [ ] Playtest the ChatGPT prerelease in its separate profile directory after closing other GameNow builds. Confirm the prerelease commit matches the successful Windows workflow run and use the provided SHA256.txt to check the download.
