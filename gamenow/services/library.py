"""The library: tiles, sections, recent items, artwork and icons."""
from __future__ import annotations

import json
import ntpath
import threading
import time
from urllib.parse import urlparse

from .. import (
    config,
    griddb,
    hotkey,
    icons,
    items,
    log,
    padmodes,
    providers,
    safeio,
    sections,
    shortcuts,
    stats,
    steamstore,
    steam_library,
    stock,
    win,
)
from ..providers import retroarch
from .common import (
    BOOT_VIDEO,
    RECENT_COUNT,
    _icon_data_uri,
    arrange,
    boot_info,
    played_label,
)


class LibraryMixin:
    """The library: tiles, sections, recent items, artwork and icons."""

    # --- state for the page --------------------------------------------------------------

    def state(self) -> dict:
        result = self._state()
        if not self._page_ready.is_set():
            self._page_ready.set()
            log.write(f"startup: library on screen after {self._elapsed()} "
                      f"({len(result['items'][sections.GAMES])} games, "
                      f"{len(result['items'][sections.APPS])} apps)")
        return result

    def _elapsed(self) -> str:
        return f"{time.monotonic() - self._t0:.1f}s"

    def _state(self) -> dict:
        return {
            "sections": [{"id": s, "title": sections.TITLES[s]} for s in sections.ORDER],
            "items": {s: self._items(s) for s in (*sections.ORDER, sections.RECENT)},
            "shelves": self._compact_shelves(self._home_shelves()),
            "tileSize": self.settings["tile_size"],
            "theme": self.settings["theme"],
            "recall": self.recall.registered,
            "recallLabel": hotkey.RECALL_LABEL,
            "sounds": self.settings["sounds"],
            "boot": boot_info(self.settings["boot_animation"], BOOT_VIDEO),
            "dimMinutes": self.settings["dim_minutes"],
            "notice": self._config_notice,
            "safeMode": ({"rollback": self._can_roll_back()} if self.safe_mode else None),
            "idleScreen": self.settings["idle_screen"],
            "ambient": self._ambient_slides() if self.settings["idle_screen"] == "screensaver" else [],
            "menuLabel": f"{padmodes.combo_label(self.settings['menu_buttons'])}: quick menu",
        }

    @staticmethod
    def expand_shelves(state: dict) -> list[dict]:
        """Shelves with their cards filled in, as the page does it (app.js expandShelves)."""
        by_id = {it["id"]: it for items in state["items"].values() for it in items}
        return [{**sh, "items": [{**by_id[c], "fixed": True} if isinstance(c, str) else c for c in sh["items"]]}
                for sh in state["shelves"]]

    def _compact_shelves(self, shelves: list[dict]) -> list[dict]:
        """Home shelves refer to library items by id (the page fills them in from "items"),
        so the same card is not sent twice. Cards that exist only on Home (Recent, Plex,
        Surprise me) are sent whole."""
        ids = {t.id for t in self.tiles}
        return [{**sh, "items": [c["id"] if c.get("kind") == "tile" and c.get("id") in ids else c
                                 for c in sh["items"]]} for sh in shelves]

    def _items(self, section: str) -> list[dict]:
        items = self._section_items(section)
        if section in (sections.UTILITIES, sections.SETTINGS):
            items = arrange(items, self.settings["action_order"].get(section, []))
            for item in items:
                self._decorate_action(item)
        return items

    # Settings that are on/off show a switch on their card.
    TOGGLES = {"action:startup": "startup", "action:sounds": "sounds", "action:boot": "boot",
               "action:shell": "shell", "action:edgeweb": "edgeweb", "action:systems": "systems"}

    def _decorate_action(self, item: dict) -> None:
        """Live state for an action card: a switch for on/off settings, a spinner while busy."""
        if item["id"] in self.TOGGLES:
            item["toggle"] = item["subtitle"] in ("On", "Opens quick menu")
        if item["id"] == "action:update" and self.update_status.endswith("..."):
            item["busy"] = True
        if item["id"] == "action:update" and self.update_status == "Update available":
            item["badge"] = "New"
        if item["id"] in ("action:sgdb", "action:art") and not griddb.read_key():
            item["badge"] = "Set up"

    def _home_shelves(self) -> list[dict]:
        """Home's shelves (see sections.home_shelves)."""
        steam_played = self._steam_played
        cards = []
        for tile in self.tiles:
            played = self.item_state.get(tile.id).last_played
            if tile.kind == config.STEAM:
                played = max(played, int(steam_played.get(tile.target, 0)))
            card = self._tile_item(tile)
            system = retroarch.system_of(tile)
            if system:
                card["system"] = system
            cards.append((card, played))
        shelves = sections.home_shelves(self._recent_items(), cards, self.settings["system_shelves"],
                                        watching=self.plex_shelf(), coop=self._pad_count() >= 2,
                                        watchlist=self.plex_watchlist())
        # "What should I play?" at the end of the first shelf, once there are games to pick from.
        if shelves and sum(1 for t in self.tiles if sections.section_of(t) == sections.GAMES) >= 2:
            shelves[0]["items"].append({"id": "action:pick", "kind": "action", "name": "Surprise me",
                                        "subtitle": "What should I play?", "kicker": "Utility",
                                        "glyph": "\u2684", "color": "#7e57c2", "fixed": True,
                                        "description": "Picks one of your games for you."})
        return shelves

    def _section_items(self, section: str) -> list[dict]:
        if section == sections.HOME:
            return []   # Home is drawn from "shelves"
        if section == sections.RECENT:
            return self._recent_items()
        if section in (sections.GAMES, sections.APPS):
            return [self._tile_item(t) for t in sections.tiles_in(section, self.tiles)]
        if section == sections.UTILITIES:
            return [
                {"id": "action:import", "kind": "action", "name": "Import games",
                 "subtitle": "Steam, Epic, GOG, RetroArch", "kicker": "Utility", "glyph": "S",
                 "description": "Finds games installed through Steam, the Epic Games Launcher and GOG, "
                                "and games in your RetroArch playlists, and lets you pick which to add.",
                 "color": "#1a9fff"},
                {"id": "action:add", "kind": "action", "name": "Add game",
                 "subtitle": "Steam, program or website", "kicker": "Utility", "glyph": "+",
                 "description": "Add a Steam game, a program on this PC, or a website that opens full screen.",
                 "color": "#2de2a6"},
                {"id": "action:pick", "kind": "action", "name": "What should I play?",
                 "subtitle": "Let GameNow choose", "kicker": "Utility", "glyph": "\u2684",
                 "description": "Picks one of your games for you, leaning towards ones you haven't "
                                "played in a while.",
                 "color": "#7e57c2"},
                {"id": "action:stats", "kind": "action", "name": "Play time",
                 "subtitle": self._week_subtitle(), "kicker": "Utility", "glyph": "\u25F7",
                 "description": "How long you have played this week, your most-played games and "
                                "your longest recent session.",
                 "color": "#ff7043"},
                {"id": "action:art", "kind": "action", "name": "Refresh artwork",
                 "subtitle": "From SteamGridDB" if griddb.read_key() else "Needs a SteamGridDB key",
                 "kicker": "Utility", "glyph": "\u25A6",
                 "description": "Downloads tile and banner artwork from SteamGridDB for every game "
                                "and program again. Stock tiles keep their own artwork.",
                 "color": "#3a7bd5"},
            ]
        return [
            {"id": "action:size", "kind": "action", "name": "Tile size",
             "subtitle": self.settings["tile_size"].title(), "kicker": "Setting", "glyph": "Aa",
             "description": "Switch between large and small tiles.", "color": "#c77dff"},
            {"id": "action:theme", "kind": "action", "name": "Theme",
             "subtitle": self.settings["theme"].title(), "kicker": "Setting",
             "glyph": "\u263E" if self.settings["theme"] == "dark" else "\u2600",
             "description": "Switch between the dark and light theme.", "color": "#5b6b8c"},
            {"id": "action:startup", "kind": "action", "name": "Start with Windows",
             "subtitle": "On" if self.startup_on else "Off", "kicker": "Setting", "glyph": "ON",
             "description": "Launch GameNow when you sign in.", "color": "#ff7a3d"},
            {"id": "action:update", "kind": "action", "name": "Update GameNow",
             "subtitle": self.update_status, "kicker": "Setting", "glyph": "UP",
             "description": "Checks GitHub for a newer build, downloads it and restarts GameNow.",
             "color": "#4caf50"},
            {"id": "action:sgdb", "kind": "action", "name": "SteamGridDB",
             "subtitle": "Key saved" if griddb.read_key() else "Not set up",
             "kicker": "Setting", "glyph": "SG",
             "description": "Enter your SteamGridDB API key so GameNow can download tile and banner "
                            "artwork. Get a free key at steamgriddb.com under Preferences, API.",
             "color": "#3a7bd5"},
            self._plex_card(),
            {"id": "action:remote", "kind": "action", "name": "Phone remote",
             "subtitle": "On" if self.settings["remote"] else "Off", "kicker": "Setting", "glyph": "\u260E",
             "description": "Use your phone as a remote: buttons, typing into any text box, your "
                            "library and volume. Scan the code shown here with the phone's camera "
                            "(same Wi-Fi as this PC).",
             "color": "#29b6f6"},
            {"id": "action:restore", "kind": "action", "name": "Restore stock tiles",
             "subtitle": (f"{len(self.settings['hidden_stock'])} removed"
                          if self.settings["hidden_stock"] else "All shown"),
             "kicker": "Setting", "glyph": "\u21BA",
             "description": "Brings back Steam Big Picture, Plex, YouTube Music, YouTube and Netflix "
                            "if you removed any of them.",
             "color": "#00897b"},
            {"id": "action:sounds", "kind": "action", "name": "Sounds",
             "subtitle": "On" if self.settings["sounds"] else "Off", "kicker": "Setting",
             "glyph": "\u266A", "description": "Clicks as you move around the launcher.",
             "color": "#f0b400"},
            {"id": "action:dim", "kind": "action", "name": "Screen dimming",
             "subtitle": (f"After {self.settings['dim_minutes']} min" if self.settings["dim_minutes"]
                          else "Off"),
             "kicker": "Setting", "glyph": "\u25D0",
             "description": "Dims the launcher when nothing has been pressed for a while, which "
                            "protects OLED TVs. Any button wakes it.",
             "color": "#5c6bc0"},
            {"id": "action:idle", "kind": "action", "name": "Idle screen",
             "subtitle": "Screensaver" if self.settings["idle_screen"] == "screensaver" else "Dim",
             "kicker": "Setting", "glyph": "\u25A3",
             "description": "What the TV shows when nothing has been pressed for a while (see Screen "
                            "dimming for how long). Screensaver: slowly moving artwork from your "
                            "library, then a dark screen after an hour. Dim: a dark screen with a "
                            "clock. Both keep moving, which protects OLED TVs.",
             "color": "#26c6da"},
            {"id": "action:boot", "kind": "action", "name": "Startup animation",
             "subtitle": "On" if self.settings["boot_animation"] else "Off", "kicker": "Setting",
             "glyph": "\u25B6",
             "description": "Plays an intro when GameNow starts. To use your own video, save it as "
                            f"{BOOT_VIDEO}.",
             "color": "#e91e63"},
            {"id": "action:edgeweb", "kind": "action", "name": "Websites in Edge",
             "subtitle": "On" if self.settings["web_in_edge"] else "Off", "kicker": "Setting",
             "glyph": "e",
             "description": "Opens website tiles in Microsoft Edge, each with its own sign-in, "
                            "with the controller as a mouse. Off: they open inside GameNow with "
                            "controller navigation.",
             "color": "#0078d4"},
            {"id": "action:systems", "kind": "action", "name": "Emulator shelves",
             "subtitle": "On" if self.settings["system_shelves"] else "Off", "kicker": "Setting",
             "glyph": "\u25A4",
             "description": "Gives each RetroArch system (SNES, PlayStation, ...) its own shelf on "
                            "Home. Off: emulator games sit on Your Games.",
             "color": "#8e24aa"},
            {"id": "action:menukey", "kind": "action", "name": "Quick menu buttons",
             "subtitle": padmodes.combo_label(self.settings["menu_buttons"]),
             "kicker": "Setting", "glyph": "\u2302",
             "description": "The controller buttons that open GameNow's quick menu from anywhere. "
                            "Choose a combination Steam and your games don't use.",
             "color": "#107c10"},
            {"id": "action:mouse", "kind": "action", "name": "Controller as mouse",
             "subtitle": ("Right stick" if self.settings["mouse"]["stick"] == "right" else "Left stick")
                         + " \u00B7 " + padmodes.mouse_label(self.settings["mouse"], "speed"),
             "kicker": "Setting", "glyph": "\u2316",
             "description": "How the controller drives the mouse in apps set to Mouse: which stick "
                            "moves the pointer (the other scrolls), how fast, the dead zone and the "
                            "response curve. Y opens the Windows on-screen keyboard.",
             "color": "#26a69a",
             "mouse": [{"key": k, "label": padmodes.MOUSE_LABELS[k],
                        "value": padmodes.mouse_label(self.settings["mouse"], k)}
                       for k in padmodes.MOUSE_LABELS]},
            {"id": "action:shell", "kind": "action", "name": "Replace Windows desktop",
             "subtitle": "On" if self._shell_on() else "Off", "kicker": "Setting", "glyph": "\u229E",
             "description": "Starts GameNow instead of the Windows desktop when you sign in, like a "
                            "console. The quick menu's Windows desktop item still opens it.",
             "color": "#ff7a3d"},
            {"id": "action:exit", "kind": "action", "name": "Exit GameNow",
             "subtitle": "Close the launcher", "kicker": "Setting", "glyph": "X",
             "description": "Closes GameNow.", "color": "#ff4d6d"},
        ]

    def _tile_item(self, tile: config.Tile) -> dict:
        if tile.kind == config.BIG_PICTURE:
            subtitle, description, kicker = "Steam", "Open Steam Big Picture mode.", "Steam"
        elif tile.kind == config.STEAM:
            subtitle, description, kicker = "Steam game", f"Steam App ID {tile.target}", "Steam game"
        elif tile.kind == config.WEB:
            subtitle, description, kicker = "Website", tile.target, "Website"
        elif tile.kind == config.STORE:
            subtitle, description, kicker = "App", f"Opens the {tile.name} app.", "App"
        elif tile.kind == config.TV:
            subtitle, description, kicker = ("TV app", "The TV version, in Microsoft Edge. Your "
                                             "controller works as a remote; the quick menu closes it.",
                                             "TV app")
        elif tile.kind == config.URI:
            subtitle, description, kicker = "Epic Games", "Starts through the Epic Games Launcher.", "Epic Games"
        elif tile.id.startswith("gog-"):
            subtitle, description, kicker = "GOG game", tile.target, "GOG"
        elif tile.id.startswith("ra-"):
            subtitle = retroarch.system_of(tile) or "RetroArch"
            description, kicker = f"Runs in RetroArch ({subtitle}).", "RetroArch"
        else:
            subtitle, description, kicker = "Program", tile.target, "Program"
        if tile.id == "stock-plex":
            subtitle, description, kicker = "App", "Opens Plex HTPC.", "App"
        return {
            "id": tile.id, "kind": "tile", "name": tile.name,
            "subtitle": subtitle, "description": description, "kicker": kicker,
            "icon": self._tile_icon(tile),
            # Artwork with its own background fills the tile (stock logos, SteamGridDB grids).
            "fullArt": stock.icon_file(tile.id) is not None or self._art_uri(tile, "grid") is not None,
            "hero": self._art_uri(tile, "hero") or self._steam_art(tile, "hero"),
            "color": tile.color, "glyph": None,
            **self._item_fields(tile),
        }

    def _item_fields(self, tile: config.Tile) -> dict:
        """Registry fields the page can use (category shelves, favourites, controller hints)."""
        item = self.registry.item(tile, self.item_state.get(tile.id))
        return {"category": item.category, "provider": item.provider, "launchMethod": item.launch_method,
                "controllerSupport": item.controller_support, "favorite": item.is_favorite,
                "playCount": item.play_count, "padMode": self._pad_mode(tile),
                "playSeconds": self._total_seconds(tile),
                "lastPlayed": max(item.last_played, int(self._steam_played.get(tile.target, 0))
                                  if tile.kind == config.STEAM else 0),
                "avgSession": self._average_sessions().get(tile.id, 0),
                "coop": self._is_coop(tile), "coopChoice": self.item_state.get(tile.id).coop}

    # --- couch co-op ------------------------------------------------------------------------

    def _is_coop(self, tile: config.Tile) -> bool:
        choice = self.item_state.get(tile.id).coop
        if choice:
            return choice == "on"
        return tile.kind == config.STEAM and self.store_cache.coop(tile.target) is True

    def _pad_count(self) -> int:
        controller = self.controller
        if controller is None:
            return 0
        try:
            return len(controller.read_all())
        except Exception:
            return 0

    def _check_coop(self) -> None:
        """Background: ask the Steam store about Steam games not looked up yet."""
        if not self._coop_busy.acquire(blocking=False):
            return   # already running
        try:
            appids = [t.target for t in self.tiles if t.kind == config.STEAM]
            changed = steamstore.check(self.store_cache, appids)
            if changed:
                log.write(f"steam store: {changed} game(s) marked couch co-op or changed")
                self._run_js("window.gn && window.gn.refresh()")
        finally:
            self._coop_busy.release()

    # --- play time ----------------------------------------------------------------------------

    def _total_seconds(self, tile: config.Tile) -> int:
        """All-time play time: GameNow's own count, or Steam's when it knows more."""
        own = self.item_state.get(tile.id).play_seconds
        if tile.kind == config.STEAM:
            return max(own, self._steam_minutes.get(tile.target, 0) * 60)
        return own

    def _average_sessions(self) -> dict[str, int]:
        """Average session length per item from the session log (cached until it changes)."""
        key = (len(self.playlog), self.playlog[-1]["start"] if self.playlog else 0)
        cached = getattr(self, "_avg_cache", None)
        if cached is None or cached[0] != key:
            sums: dict[str, list[int]] = {}
            for s in self.playlog:
                entry = sums.setdefault(s["id"], [0, 0])
                entry[0] += s["seconds"]
                entry[1] += 1
            cached = (key, {k: total // count for k, (total, count) in sums.items()})
            self._avg_cache = cached
        return cached[1]

    def _can_roll_back(self) -> bool:
        import sys
        from pathlib import Path as _Path
        from .. import supervisor
        return supervisor.previous_exe(_Path(sys.executable)).exists()

    def _week_subtitle(self) -> str:
        week = stats.summarize(self.playlog, {}, {})["week"]
        return f"{week['text']} this week" if week["seconds"] >= 60 else "Nothing yet this week"

    def _record_play(self, item_id: str, seconds: float) -> None:
        if self._tile(item_id) is None or not stats.add_session(self.playlog, item_id, seconds):
            return
        self.item_state.add_play_time(item_id, seconds)
        log.write(f"stats: {item_id} played {stats.duration(int(seconds))}")
        self._save()

    def _stats(self) -> dict:
        totals = {t.id: self._total_seconds(t) for t in self.tiles}
        names = {t.id: {"name": t.name, "color": t.color} for t in self.tiles}
        summary = stats.summarize(self.playlog, totals, names)
        for entry in summary["top"]:   # icons only for what is shown
            tile = self._tile(entry["id"])
            entry["icon"] = self._tile_icon(tile) if tile else None
        return summary

    # Categories the player can pick from the options menu (System is GameNow's own).
    PICKABLE_CATEGORIES = (items.GAME, items.VIDEO, items.MUSIC, items.APP)

    def item_action(self, item_id: str, action: str) -> dict:
        """The X options menu: "favorite" toggles, "category" and "padmode" step to the next
        choice. Works for Recent shortcuts too (they share the tile's state)."""
        tile_id = item_id.split(":", 1)[1] if item_id.startswith("recent:") else item_id
        tile = self._tile(tile_id) or self._recent_tile(tile_id)
        if tile is None:
            return {"ok": False, "message": "That item no longer exists.", "refresh": True}
        state = self.item_state
        if action == "favorite":
            favorite = not state.get(tile.id).favorite
            state.set_favorite(tile.id, favorite)
            message = f"{tile.name} {'added to' if favorite else 'removed from'} favourites."
        elif action == "category":
            current = self.registry.item(tile, state.get(tile.id)).category
            choices = self.PICKABLE_CATEGORIES
            nxt = choices[(choices.index(current) + 1) % len(choices)] if current in choices else choices[0]
            # Back to the provider's own choice when the cycle reaches it, so it stays automatic.
            default = self.registry.item(tile).category
            state.set_category(tile.id, "" if nxt == default else nxt)
            message = ""
        elif action == "padmode":
            state.set_pad_mode(tile.id, padmodes.next_mode(self._pad_mode(tile)))
            message = ""
        elif action == "coop":
            # From the store -> Yes -> No -> from the store.
            order = items.COOP_CHOICES
            state.set_coop(tile.id, order[(order.index(state.get(tile.id).coop) + 1) % len(order)])
            message = ""
        else:
            return {"ok": False, "message": "Unknown option."}
        self._save()
        return {"ok": True, "message": message, "refresh": True}

    def library(self) -> list[items.Item]:
        """Every stored tile as a registry item (with artwork), for the dashboard and tests."""
        return [self.registry.item(t, self.item_state.get(t.id), with_artwork=True) for t in self.tiles]

    # --- screensaver ----------------------------------------------------------------------------

    AMBIENT_MAX = 40

    def _ambient_slides(self) -> list[dict]:
        """Backdrops for the screensaver: recently played first, then the rest; each with a
        line about it. Plex's Continue Watching joins in when linked."""
        now = time.time()
        slides = []
        ranked = sorted(self.tiles, key=lambda t: -self._last_played(t))
        for tile in ranked:
            image = self._art_uri(tile, "hero") or self._steam_art(tile, "hero")
            if not image:
                continue
            played = self._last_played(tile)
            total = self._total_seconds(tile)
            line = (played_label(played, now) if played
                    else f"{stats.duration(total)} played" if total >= 3600
                    else self._tile_item_kicker(tile))
            slides.append({"image": image, "name": tile.name, "line": line})
        for card in self.plex_shelf():
            if card.get("hero"):
                slides.append({"image": card["hero"], "name": card["name"],
                               "line": f"Continue Watching \u00B7 {card['subtitle']}"})
        return slides[: self.AMBIENT_MAX]

    def _last_played(self, tile: config.Tile) -> int:
        played = self.item_state.get(tile.id).last_played
        if tile.kind == config.STEAM:
            played = max(played, int(self._steam_played.get(tile.target, 0)))
        return played

    def _tile_item_kicker(self, tile: config.Tile) -> str:
        return {config.STEAM: "Steam game", config.BIG_PICTURE: "Steam", config.WEB: "Website",
                config.URI: "Epic Games"}.get(tile.kind, "In your library")

    def _steam_art(self, tile: config.Tile, kind: str) -> str | None:
        """Steam's own cached artwork for a Steam game, as a file URL (looked up once)."""
        if tile.kind != config.STEAM:
            return None
        cache = self.__dict__.setdefault("_steam_art_cache", {})
        key = (tile.target, kind)
        if key not in cache:
            root = win.steam_path()
            path = steam_library.library_art(root, tile.target, kind) if root else None
            cache[key] = path.as_uri() if path else None
        return cache[key]

    # --- recently played ------------------------------------------------------------------

    def _recent_tiles(self) -> list[tuple[int, config.Tile]]:
        """(time, tile) for the most recently played games and apps, newest first: launches
        from GameNow plus Steam's own history (installed games only)."""
        played: dict[str, tuple[int, config.Tile]] = {}
        for tile_id, stamp in self.item_state.recent().items():
            tile = self._tile(tile_id)
            if tile is not None:
                played[tile.id] = (stamp, tile)
        steam_tiles = {t.target: t for t in self.tiles if t.kind == config.STEAM}
        for appid, stamp in self._steam_played.items():
            tile = steam_tiles.get(appid)
            if tile is None:
                name = self._steam_names.get(appid)
                if not name:
                    continue   # not installed, so it cannot start straight away
                tile = config.Tile(config.STEAM, name, appid, config.PALETTE[int(appid) % len(config.PALETTE)],
                                   id=f"steam-{appid}")
            if tile.id not in played or stamp > played[tile.id][0]:
                played[tile.id] = (stamp, tile)
        return sorted(played.values(), key=lambda e: -e[0])[:RECENT_COUNT]

    def _recent_items(self) -> list[dict]:
        items = []
        now = time.time()
        for stamp, tile in self._recent_tiles():
            item = self._tile_item(tile)
            if item["icon"] is None:
                portrait = self._steam_art(tile, "portrait")
                if portrait:
                    item["icon"], item["fullArt"] = portrait, True
            item.update({"id": f"recent:{tile.id}", "fixed": True, "kicker": "Recently played",
                         "subtitle": played_label(stamp, now)})
            items.append(item)
        return items

    def _recent_tile(self, tile_id: str) -> config.Tile | None:
        return next((t for _, t in self._recent_tiles() if t.id == tile_id), None)

    def _mark_recent(self, tile: config.Tile) -> None:
        if self._tile(tile.id) is None:
            return  # Steam games without a tile are already in Steam's history
        self.item_state.mark_played(tile.id, int(time.time()))
        self._save()

    def _load_steam_history(self) -> None:
        """Background: read Steam's play history and installed games (can take a moment)."""
        root = win.steam_path()
        if root is None:
            return
        t0 = time.monotonic()
        try:
            names = dict(steam_library.installed_games(root))
            played = steam_library.last_played(root)
            self._steam_minutes = steam_library.playtime(root)
        except Exception as exc:
            log.write(f"recent: could not read Steam history: {exc}")
            return
        changed = played != self._steam_played or names != self._steam_names
        self._steam_names, self._steam_played = names, played
        log.write(f"recent: read Steam history in {time.monotonic() - t0:.1f}s "
                  f"({len(played)} played, {len(names)} installed)")
        if changed:
            self._run_js("window.gn && window.gn.refresh()")


    def _art_uri(self, tile: config.Tile, kind: str) -> str | None:
        """SteamGridDB art as a file URL. The page is itself a local file, so it can load
        these directly; embedding banners would push megabytes through every refresh.
        The modification time busts the cache when the art is replaced."""
        if stock.is_stock(tile.id):
            return None
        path = griddb.art_path(tile.id, kind)
        if path is None:
            return None
        try:
            return f"{path.as_uri()}?v={int(path.stat().st_mtime)}"
        except OSError:
            return None

    ICON_REF = "gnicon:"

    def _tile_icon(self, tile: config.Tile) -> str | None:
        """Bundled stock artwork is referenced by URL (it sits next to the page). Generated
        icons are sent by reference ("gnicon:<id>:<mtime>"): the page asks for each one once
        through icons() and keeps it, so a refresh no longer carries every icon's bytes."""
        if stock.icon_file(tile.id) is not None:
            return f"stock/{tile.id}.png"
        grid = self._art_uri(tile, "grid")
        if grid is not None:
            return grid
        path = icons.icon_path(tile)
        try:
            mtime = int(path.stat().st_mtime)
        except OSError:
            return None
        return f"{self.ICON_REF}{tile.id}:{mtime}"

    def icons(self, refs: list) -> dict:
        """The icons behind "gnicon:" references, as data URIs (unknown ones are left out)."""
        out = {}
        for ref in list(refs or [])[:2000]:
            ref = str(ref)
            if not ref.startswith(self.ICON_REF):
                continue
            tile = self._tile(ref[len(self.ICON_REF):].rsplit(":", 1)[0])
            if tile is None:
                continue
            path = icons.icon_path(tile)
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            cached = self._uri_cache.get(path)
            if cached is None or cached[0] != mtime:
                cached = (mtime, _icon_data_uri(path))
                self._uri_cache[path] = cached
            if cached[1]:
                out[ref] = cached[1]
        return out

    def _discovered(self) -> list[tuple[str, config.Tile]]:
        """(source label, tile) for every game the stores report as installed."""
        found = []
        for name, label in providers.GAME_SOURCES:
            try:
                tiles = self.registry.get(name).discover()
            except Exception as exc:   # one broken source must not hide the others
                log.write(f"import: {label} scan failed: {exc}")
                continue
            found += [(label, t) for t in tiles]
        return found

    def _already_added(self, tile: config.Tile) -> bool:
        if tile.kind == config.STEAM:   # older imports gave Steam tiles random ids
            return any(t.kind == config.STEAM and t.target == tile.target for t in self.tiles)
        return any(t.id == tile.id for t in self.tiles)

    def scan_games(self) -> dict:
        """Installed games for the Import games checklist."""
        games = [{"key": t.id, "name": t.name, "source": label, "added": self._already_added(t)}
                 for label, t in self._discovered()]
        log.write(f"import: found {len(games)} game(s), "
                  f"{sum(1 for g in games if not g['added'])} not yet in GameNow")
        return {"games": games}

    def import_games(self, keys: list) -> dict:
        wanted = {str(k) for k in (keys or [])}
        added = []
        for _, tile in self._discovered():
            if tile.id in wanted and not self._already_added(tile):
                tile.color = self._next_color()
                self.tiles.append(tile)
                added.append(tile)
        if added:
            self._save()
            for tile in added:
                self._queue_icon(tile)
                self._queue_art(tile)
            if self._start_threads and any(t.kind == config.STEAM for t in added):
                threading.Thread(target=self._check_coop, daemon=True).start()
        count = len(added)
        return {"ok": True, "count": count,
                "message": f"Added {count} game{'' if count == 1 else 's'}." if count else "Nothing new to add."}

    def add_tile(self, kind: str, target: str, name: str, args: str = "") -> dict:
        name = (name or "").strip()
        args = (args or "").strip()
        target = (target or "").strip()
        try:
            if kind == "steam":
                appid = config.parse_appid(target)
                if not appid:
                    return {"ok": False, "message": "That doesn't look like a Steam App ID."}
                tile = config.Tile(config.STEAM, name or f"Steam {appid}", appid, self._next_color())
            elif kind == "program":
                if not target:
                    return {"ok": False, "message": "Choose a program first."}
                default_name = ntpath.splitext(ntpath.basename(target))[0]
                tile = config.Tile(config.PROGRAM, name or default_name, target, self._next_color(),
                                   args=args)
            elif kind == "web":
                if not target.lower().startswith(("http://", "https://")):
                    return {"ok": False, "message": "The address must start with http:// or https://"}
                tile = config.Tile(config.WEB, name or (urlparse(target).hostname or target), target, self._next_color())
            else:
                return {"ok": False, "message": "Unknown kind of game."}
        except ValueError as exc:
            return {"ok": False, "message": str(exc)}
        self.tiles.append(tile)
        self._save()
        self._queue_icon(tile)
        self._queue_art(tile)
        return {"ok": True, "message": f"Added {tile.name}."}

    def programs(self) -> dict:
        """Start-menu programs for the controller picker. `added` marks ones already tiles."""
        try:
            found = shortcuts.scan()
        except OSError as exc:
            log.write(f"programs: Start menu scan failed: {exc}")
            found = []
        have = {(t.target.lower(), t.args.lower()) for t in self.tiles if t.kind == config.PROGRAM}
        log.write(f"programs: {len(found)} Start-menu program(s)")
        return {"programs": [
            {"name": p.name, "target": p.target, "args": p.args, "folder": p.folder,
             "added": (p.target.lower(), p.args.lower()) in have}
            for p in found]}

    def pick_exe(self) -> str:
        """Native file picker for a program. Returns the chosen path, or '' if cancelled."""
        if self.window is None:
            return ""
        import webview

        dialog = webview.FileDialog.OPEN if hasattr(webview, "FileDialog") else webview.OPEN_DIALOG
        result = self.window.create_file_dialog(
            dialog, allow_multiple=False, file_types=("Programs (*.exe)", "All files (*.*)"))
        return result[0] if result else ""

    def remove(self, tile_id: str) -> dict:
        tile = self._tile(tile_id)
        if tile is None:
            return {"ok": False}
        self.tiles.remove(tile)
        if stock.is_stock(tile.id):
            if tile.id not in self.settings["hidden_stock"]:
                self.settings["hidden_stock"].append(tile.id)
        else:
            icons.remove(tile)
            griddb.remove_art(tile.id)
        self._save()
        return {"ok": True}

    def set_griddb_key(self, key: str) -> dict:
        key = (key or "").strip()
        if not key:
            return {"ok": False, "message": "Paste your SteamGridDB API key first."}
        if len(key) > 200 or any(c.isspace() for c in key):
            return {"ok": False, "message": "That does not look like a SteamGridDB API key."}
        try:
            griddb.save_key(key)
        except OSError as exc:
            return {"ok": False, "message": f"Could not save the key: {exc}"}
        self._art_enabled = True
        count = self._queue_all_art(force=False)
        log.write("steamgriddb: key saved")
        return {"ok": True, "message": f"Key saved. Fetching artwork for {count} tile(s)..."}

    def move(self, tile_id: str, delta: int) -> dict:
        """Swap a tile with its nearest neighbour in the same section (X + left/right).
        Utilities and Settings cards are rearranged the same way, by remembered order."""
        if tile_id.startswith("action:"):
            return self._move_action(tile_id, delta)
        idx = next((i for i, t in enumerate(self.tiles) if t.id == tile_id), None)
        if idx is None:
            return {"ok": False}
        section = sections.section_of(self.tiles[idx])
        step = 1 if delta > 0 else -1
        j = idx + step
        while 0 <= j < len(self.tiles) and sections.section_of(self.tiles[j]) != section:
            j += step
        if 0 <= j < len(self.tiles):
            self.tiles[idx], self.tiles[j] = self.tiles[j], self.tiles[idx]
            self._save()
        return {"ok": True}

    def _move_action(self, action_id: str, delta: int) -> dict:
        for section in (sections.UTILITIES, sections.SETTINGS):
            ids = [item["id"] for item in self._items(section)]
            if action_id not in ids:
                continue
            i = ids.index(action_id)
            j = i + (1 if delta > 0 else -1)
            if 0 <= j < len(ids):
                ids[i], ids[j] = ids[j], ids[i]
                self.settings["action_order"][section] = ids
                self._save()
            return {"ok": True}
        return {"ok": False}

    # --- internals -----------------------------------------------------------------------

    def _tile(self, tile_id: str) -> config.Tile | None:
        return next((t for t in self.tiles if t.id == tile_id), None)

    def _next_color(self) -> str:
        return config.PALETTE[len(self.tiles) % len(config.PALETTE)]

    def _save(self) -> None:
        """Write config.json from a consistent snapshot. Safe from any thread: snapshots are
        numbered and written in order, so an older one never overwrites a newer one."""
        text = None
        for _ in range(3):
            with self._state_lock:
                try:
                    # Keep the legacy mirrors current in memory too.
                    self.settings["recent"] = self.item_state.legacy_recent()
                    self.settings["pad_modes"] = self.item_state.legacy_pad_modes()
                    payload = config.build_payload(list(self.tiles), dict(self.settings), self.item_state,
                                                   list(self.playlog))
                    text = json.dumps(payload, indent=2)
                except RuntimeError:   # something changed it mid-copy: take the snapshot again
                    continue
                self._save_seq += 1
                seq = self._save_seq
                break
        if text is None:
            log.write("config: could not take a consistent snapshot; not saved")
            self.save_failed = True
            return
        with self._write_lock:
            if seq <= self._saved_seq:
                return   # a newer snapshot is already on disk
            try:
                config.backup_before_upgrade(self.path)
                safeio.write_text(self.path, text)
                self._saved_seq = seq
                self.save_failed = False
            except OSError as exc:
                self.save_failed = True
                log.write(f"config: could not save: {exc}")   # the page keeps working

    # --- SteamGridDB artwork ----------------------------------------------------------------

    def _wants_art(self, tile: config.Tile) -> bool:
        # Stock tiles bring their own artwork; websites rarely exist on SteamGridDB.
        return not stock.is_stock(tile.id) and tile.kind in (config.STEAM, config.PROGRAM, config.STORE, config.URI)

    def _queue_art(self, tile: config.Tile, force: bool = False) -> bool:
        if not self._wants_art(tile) or not griddb.read_key():
            return False
        if not force and (tile.id in self._art_attempted or griddb.art_path(tile.id, "grid")):
            return False
        self._art_attempted.add(tile.id)
        self._art_jobs.put(tile)
        return True

    def _queue_all_art(self, force: bool) -> int:
        return sum(1 for tile in list(self.tiles) if self._queue_art(tile, force))

    def _art_worker(self) -> None:
        while True:
            tile = self._art_jobs.get()
            key = griddb.read_key()
            if not key or not self._art_enabled or self._tile(tile.id) is None:
                continue
            try:
                got_grid, got_hero = griddb.fetch(tile, key)
            except griddb.GridDBError as exc:
                log.write(f"steamgriddb: '{tile.name}': {exc}")
                if "rejected the API key" in str(exc):
                    self._art_enabled = False
                    self._toast(str(exc))
                continue
            except Exception as exc:  # never let one bad reply stop the worker
                log.write(f"steamgriddb: '{tile.name}' failed: {exc}")
                continue
            log.write(f"steamgriddb: '{tile.name}' grid={'yes' if got_grid else 'no'} "
                      f"hero={'yes' if got_hero else 'no'}")
            if got_grid or got_hero:
                self._run_js("window.gn && window.gn.refresh()")
            time.sleep(0.3)  # be gentle with the API

    def _queue_icon(self, tile: config.Tile) -> None:
        if tile.kind in (config.WEB, config.STORE) or stock.icon_file(tile.id) is not None:
            return
        if tile.id in self._icon_attempted or icons.icon_path(tile).exists():
            return
        self._icon_attempted.add(tile.id)
        with self._icon_lock:
            self._icon_jobs.append(tile)

    def _icon_worker(self) -> None:
        while True:
            tile = None
            with self._icon_lock:
                if self._icon_jobs:
                    tile = self._icon_jobs.pop(0)
            if tile is None:
                time.sleep(0.5)
                continue
            try:
                art = self.registry.provider_for(tile).artwork(tile)
                built = icons.build(tile, art.get("poster") if tile.id.startswith("ra-") else None)
            except Exception as exc:
                log.write(f"icon worker error for '{tile.name}': {exc}")
                built = False
            if built:
                self._run_js("window.gn && window.gn.refresh()")
