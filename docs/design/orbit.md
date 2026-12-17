# Obsidian Orbit: design spec

Orbit is a Home layout for the Obsidian launcher (decision D-85). Every game sits on one round field. The middle is now, and the further out a game sits, the longer since it was played. The left stick moves a lens across the field and games near it swell. LT and RT change the filter: the same games round the circle by hours played, A to Z or cover colour, or only the favourites. LB and RB switch the launcher's tabs as on Classic. Start opens the Control Centre; holding Start for two seconds opens a dial of eight directions that never move (D-88).

Turn it on in **Settings → Layout** (Appearance). Classic, the tabs and rows, stays the default.

## Files

| File | What it holds |
|---|---|
| `gamenow/web/orbit.css` | The style sheet. Design tokens on `.orbit`, then the components. Nothing below the tokens uses a raw colour or time. |
| `gamenow/web/orbitcore.js` | Pure rules, tested in Node: rings, arrangements, overlap, the lens fisheye, D-pad steps, the dial's slots. |
| `gamenow/web/orbit.js` | Draws Orbit and handles its input. Registers with `GN_LAYOUTS`. |
| `gamenow/web/layouts.js` | The layout registry and the interface every layout implements. |
| `gamenow/layouts.py`, `gamenow/services/layoutsvc.py` | The Layout setting, the stick switch and the cover sampler on the Python side. |

## The stage

Orbit draws on a 1920 × 1080 reference stage. `orbit.js` scales the whole stage to the window in one transform, keeping its shape and centring it (letterboxed when the window isn't 16:9). Every size in `orbit.css` is in reference pixels, so 720p, 1080p and 4K show the same picture. The side safe margin is `--o-mx`, 96 px.

The field is 920 × 920, its centre at (1320, 560) on the stage. The panel on the left, from 96 px to about 830 px, shows the game under the lens.

## Tokens

### Colour

| Token | Dark (default) | Light | High contrast | Use |
|---|---|---|---|---|
| `--o-wall` | `#08080A` | `#EEEAE2` | `#000` | The room |
| `--o-raised` | `#1C1D21` | `#FFFFFF` | `#000` | Clock disc, details, wedges |
| `--o-raised2` | `#2A2C31` | `#F5F1EA` | `#1A1A1A` | Current arrangement, pointed wedge |
| `--o-line` | `#3A3C43` | `#B9B2A6` | `#FFF` | Hairlines, ring guides |
| `--o-ink` | `#F4F1EA` | `#16171A` | `#FFF` | Text |
| `--o-hi` | = `--o-line` | = `--o-line` | (dark) | Outline of the current arrangement (the theme's accent in Night Shift and Signal Run) |
| `--o-ink2` | `#ABA79E` | `#4F4C46` | `#FFF` | Secondary text |
| `--o-focus` | `#F7F4EC` | `#16171A` | `#FFD400` | Focus ring |
| `--o-gap` | `#030304` | `#FFFFFF` | (dark) | The gap inside the ring |
| `--o-live` | `#7CF29A` | `#1E7B3A` | (dark) | A game that's running |
| `--o-star` | `#FFD66B` | (dark) | (dark) | Favourite |

The Accent setting doesn't recolour Orbit: the colour on screen comes from the covers.

### Type

One family, the launcher's own (`--font`: Segoe UI Variable Display, then Segoe UI). No fonts are bundled. Every size is multiplied by `--ts`, which follows Settings → Text size (1, 1.2, 1.4).

| Token | Size at Normal | Use |
|---|---|---|
| `--o-fs-title` | 84 px | Game name when it has no logo |
| `--o-fs-clock` | 56 px | Clock in the middle |
| `--o-fs-name` | 40 px | Game name under a logo |
| `--o-fs-body` | 26 px | Body |
| `--o-fs-meta` | 25 px | Play time, library |
| `--o-fs-small` | 22 px | Actions, details |
| `--o-fs-label` | 20 px | Ring and rim labels (upper case) |

### Space and shape

`--o-mx` 96 px side margin; gaps `--o-gap-s` 14, `--o-gap-m` 22, `--o-gap-l` 34; `--o-radius` 14 px on covers (scaled with the cover).

### Focus

The selected game gets a ring that isn't colour alone: a 4 px dark gap, a `--o-ring` (5 px) light ring, and a soft outer shadow, so it shows on a bright or a dark cover. High contrast makes it a 7 px yellow ring. The selected game is also the biggest on the field and its name fills the panel.

### Motion

| Token | Time | Use |
|---|---|---|
| `--o-t` | 160 ms | Small changes: pills, wedges, the dial opening |
| `--o-tm` | 360 ms | Panel text swapping |
| `--o-tf` | 520 ms | Room light fading |

Changing the filter (LT/RT) glides each cover round the circle over 760 ms, staggered by angle. The lens follows the stick with a short ease. **Reduce motion** (Settings, or Windows' own setting) turns every transition and the glide off: covers jump to their places and the lens moves with the stick exactly. **Dynamic background off** (or Light on resources) turns off the room light, the lens glass and cover shadows, and also stops the glide.

### Variants

- **Light**: a warm paper room, dark ink, a dark focus ring. No room light.
- **Night Shift and Signal Run**: the room, raised surfaces, text, lines and focus ring take the theme's own colours (`--bg`, `--surface`, `--raised`, `--text`, `--muted`, `--line-strong`, `--focus` from `style.css`), and the current arrangement is outlined in the theme's accent. The room light stays.
- **High contrast**: black, white text and lines, yellow ring, no room light. It wins over any theme.
- **Text size**: every size grows with `--ts`; at Larger the two-line legend under the panel is hidden to make room.

## Behaviour

- **Rings**: a game's distance from the middle comes from how long since it was last played (log scale, today about 150 px out, five months and more at 420 px). Never-played games sit on the outer edge. The running game takes the middle and the clock steps aside.
- **Filters** (LT/RT, remembered on this PC, D-88), in this order: **Most played** (the default: most hours at the top, going clockwise), **A to Z** ("The" skipped, digits first), **Favourites** (only the favourite games, by hours played; the pill shows only while at least one game is a favourite), **Colour** (the cover's main colour round the hue circle). A saved filter that can't apply (Favourites with no favourites left, or an unknown value) becomes Most played, so unfavouriting the last favourite while on Favourites never leaves the field empty. The filter bar shows the LT and RT badges either side of the pills.
- **Cover colour**: read from the cover's own pixels on a small canvas. A `file://` cover the page can't read is sent once as a data URI by Python (`action:cover-sample:<id>`, only that tile's own cover file, pictures only, 4 MB at most). The result is kept per cover in `localStorage`. A grey cover, or one that can't be read, keeps its tile colour.
- **Crowding**: covers shrink and pack closer as the library grows. Orbit shows the 240 most recently played games; the rest are in All games.
- **Lens**: the stick's position goes from Python to the page about 30 times a second while Orbit shows (`window.gn.stick`). When the stick is let go, the lens settles on the game under it. The D-pad steps to the nearest game in that direction.
- **Buttons**: A plays (or switches back to a running game). X shows details. Y favourites. View opens the game's options. B closes details, else goes to the game nearest the middle. LB and RB switch to the launcher's other tabs (Games, Media & Apps, Utilities, Settings) by the same path as Classic; coming back to Home shows Orbit again. Start tapped (let go within two seconds) opens the Control Centre. Start held for two seconds opens the dial, and letting go after that does nothing more. On a keyboard, M opens and closes the dial and Escape tapped opens the Control Centre.
- **Start, tap or hold** (D-88): Python times the hold (`navinput.StartHold`, `START_HOLD` = 2 s) only while Orbit wants Start (`layout-input:on`), and sends the page `start` when a tap is let go or `start-hold` once at two seconds. A press that began while Orbit wasn't reading Start (a dialog, the Control Centre, a game in front) counts for nothing until it is let go. `orbitcore.route` decides what each input does: with the dial open, Start (tap or hold) and B close it, and LB, RB, LT and RT do nothing, so no tab changes behind the dial.
- **Tip**: the two-line tip at the bottom left (rings and lens) shows when Orbit comes on screen and fades after seven seconds (instantly with Reduce motion). It goes at once when X opens Details, so the details box never sits over it.
- **Dial**: eight fixed directions. Up: Back to game (only while one runs). Clockwise: Search, Media & Apps, Wi-Fi and Bluetooth (a second dial), Control Centre (power, sound, closing a game), Settings, Utilities, All games. Point with the stick or step with the D-pad; A chooses, B goes back or closes.
- **Other sections**: Orbit is Home only. The dial opens Games, Media & Apps, Utilities and Settings in their Classic look; B from their tabs comes back to Orbit.

## Differences from the prototype

The prototype was a design study. The real layout keeps its look and moves, with these changes:

- The dial only offers things Obsidian already does safely. Power, sound and closing a game go through the Control Centre, which keeps their confirmations. The prototype's own Sleep, Restart, volume and Quit wedges aren't copied.
- No fly-to-play animation: Obsidian's own launch screen shows when a game starts.
- Covers, logos, backdrops, play time and last played come from the real library; nothing is made up.
- The prototype's sample covers and play history are gone; an empty library shows a short note that says where to add games.
- Buttons follow the controller in use and Swap A and B.

## Adding another layout

A new layout plugs in at three places, described at the top of `layouts.js`:

1. Add its id, name and description to `gamenow/layouts.py` (`LAYOUTS`, `LABELS`, `DESCRIPTIONS`).
2. Add `gamenow/web/<id>.js` (and a `.css`) that calls `GN_LAYOUTS.register({...})` with `id`, `takes(section)`, `mount`, `show`, `hide`, `onInput` and, if it wants the stick, `analog: true` and `onStick`.
3. Load the files in `index.html` and `preview.html` before `app.js`, and add them to the self-test list in `web_app.py`.

The Settings card, the saved setting, the stick switch and falling back to Classic if a layout fails all come for free.
