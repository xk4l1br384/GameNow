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

## Obsidian redesign (release "GameNow Obsidian - Claude")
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

## Podcasts (Pocket Casts)
- [ ] Apps → **Pocket Casts** → Sign in shows a code and a QR code. Scan it (or go to pocketcasts.com/pair), approve with your usual Google sign-in, and GameNow says it's linked within a few seconds.
- [ ] The Pocket Casts screen shows your **Up Next**, **Continue Listening**, **New Episodes** and **Your Podcasts**, with artwork. Home has a **Podcasts: Up Next** shelf.
- [ ] Pick an episode you've half-heard on your phone: it starts where you left off. The top bar shows it playing.
- [ ] Start a game: the podcast keeps playing over the game's sound.
- [ ] Control Centre in the game: back 10 s, play/pause and forward 30 s work. The podcast volume slider changes only the podcast, not the game. The system volume slider still works.
- [ ] Pause, then open Pocket Casts on your phone: it shows the same place (give it a few seconds).
- [ ] Let an episode finish (skip to near the end): it's marked played, leaves Up Next, and the next one starts.
- [ ] Settings → Pocket Casts → Sign out stops playback and shows the sign-in card again.
- [ ] Optional: sign in with email and password instead.
- [ ] If anything fails, send `%APPDATA%\GameNow\gamenow.log` (lines with "Pocket Casts").

## Prism interface (from the ChatGPT build) and library
- [ ] **Look:** Settings → Theme switches Obsidian and Light. Accent colour, Focus glow, Background intensity and Artwork fit each change what they say, and stay after a restart. Anyone who used Classic now sees Obsidian.
- [ ] **Games:** left/right stay on a row, up/down move between rows; Up from the top row reaches Search / Sort / All games, Up again the tabs. LT/RT jump two rows. Sort and Favourites only work with the controller; Move works only in My order with All games.
- [ ] **Media:** between Games and Apps. Video, music, Podcasts: Up Next and Plex shelves, in that order, with no games. Starting something and coming back lands on the same card.
- [ ] **Selection** is kept when you switch tabs and come back, and after GameNow refreshes.
- [ ] **Hide and restore:** X → Hide from library hides a game; Utilities → Restore hidden items brings it back with its favourite and play time. X → Remove shortcut removes a program you added.
- [ ] **New games:** install a Steam game, then Utilities → Refresh installed games adds it. With Settings → Add new games automatically On, the next one is added after a restart. SteamVR is never added.
- [ ] **Not installed:** add a Steam game you own but haven't installed (Add game → Steam, its App ID). It appears marked "Not installed"; starting it opens Steam's install prompt.
- [ ] **Scan game folder:** pick a folder of games from no store, tick the real games, and they appear in Games and start.
- [ ] **Exit:** open and close the Control Centre and a website, then Settings → Exit GameNow (and separately Alt+F4). No GameNow process is left in Task Manager, and starting it again works.
- [ ] **Control Centre on the launcher:** View + LB + RB over GameNow draws it on the launcher's screen. Left/right picks a group, A opens it, B goes back, B again closes. Text is readable from the sofa.
- [ ] **Control Centre over a game:** the same over a game, as a window across the lower part of the screen: nothing cut off at your TV's resolution and scaling (try Larger text), the taskbar doesn't pop up, and the game gets focus back when it closes.
- [ ] **Podcast group:** with a podcast loaded, the Control Centre opens on Podcast; the buttons and its volume work over a game.

## Still needs a decision from you
- **Code signing:** SmartScreen will keep warning about the exe until it is signed. That needs a certificate, and a decision on who holds the key and where CI may use it.
- **Splitting `web/app.js` into modules:** recommended in the review. It is postponed until the features above are confirmed on the TV, so a large refactor does not mix with first-time validation.
- **Track name in the quick menu and pairing inside GameNow:** both need Windows Runtime APIs (a new dependency).
