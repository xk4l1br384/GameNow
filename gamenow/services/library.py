"""The library: state for the page, Home shelves, items and their options, recent play, saving."""
from __future__ import annotations

import json
import time

from .. import (
    buildmeta,
    config,
    discovery,
    griddb,
    hotkey,
    icons,
    items,
    log,
    padmodes,
    preview_mode,
    safeio,
    sections,
    steam_library,
    stock,
    win,
)
from ..providers import retroarch
from .common import (
    BOOT_VIDEO,
    RECENT_COUNT,
    arrange,
    boot_info,
    intro_state,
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

    def steam_catalog_status(self) -> dict:
        status = self._steam_catalog.status()
        account = status.pop("account", None)
        if account:
            status["account"] = "?" * (len(account) - 4) + account[-4:]
        return status

    def _steam_catalog_operation(self, operation, *args) -> dict:
        from ..steam_catalog import CatalogError
        try:
            getattr(self._steam_catalog, operation)(*args)
            return {"ok": True, "status": self.steam_catalog_status()}
        except (CatalogError, OSError) as exc:
            code = exc.code if isinstance(exc, CatalogError) else "storage_error"
            return {"ok": False, "error": code, "status": self.steam_catalog_status()}

    def steam_catalog_connect(self, account, key) -> dict:
        return self._steam_catalog_operation("connect", account, key)

    def steam_setup_start(self) -> dict:
        from ..steam_setup import Setup
        with self._steam_setup_lock:
            if self._shutdown.is_set():
                return {"ok": False}
            if self._steam_setup:
                self._steam_setup.cancel()
            try:
                self._steam_setup = Setup(self._steam_catalog)
            except OSError:
                self._steam_setup = None
                return {"ok": False}
            return {"ok": True, "url": self._steam_setup.url, "svg": self._steam_setup.svg}

    def steam_setup_status(self, url="") -> dict:
        with self._steam_setup_lock:
            return {"state": self._steam_setup.status() if self._steam_setup and self._steam_setup.url == url else "cancelled"}

    def steam_setup_cancel(self, url=None) -> dict:
        with self._steam_setup_lock:
            if self._steam_setup and (url is None or self._steam_setup.url == url):
                self._steam_setup.cancel()
                self._steam_setup = None
        return {"ok": True}

    def steam_catalog_refresh(self, automatic: bool = False) -> dict:
        return self._steam_catalog_operation("refresh", automatic is True)

    def steam_catalog_disconnect(self) -> dict:
        return self._steam_catalog_operation("disconnect")

    def _owned_steam_game(self, appid):
        if not isinstance(appid, str) or not appid.isascii() or not appid.isdigit() or appid.startswith("0") or len(appid) > 10:
            return None
        hidden = (v.split(":", 1)[1] for v in self.settings["hidden_games"] if v.startswith("steam:"))
        if any(v.isascii() and v.isdigit() and int(v) == int(appid) for v in hidden):
            return None
        return next((g for g in self._steam_catalog.games() if str(g["appid"]) == appid), None)

    def _steam_install_states(self):
        root = win.steam_path()
        return steam_library.install_states(root) if root else {}

    def steam_install(self, appid) -> dict:
        with self._steam_install_lock:
            if not self._owned_steam_game(appid):
                return {"ok": False, "error": "Invalid or unavailable game."}
            state = self._steam_install_states().get(appid, {}).get("state")
            if state in ("installed", "queued", "downloading", "finishing"):
                return {"ok": False, "error": "Check the current Steam download."}
            sent = self._steam_install_sent.get(appid)
            if sent is not None and time.monotonic() - sent < 30:
                return {"ok": False, "error": "Already sent to Steam."}
            self._steam_install_sent[appid] = time.monotonic()
            try:
                win.open_uri("steam://install/" + appid)
            except (OSError, ValueError):
                self._steam_install_sent.pop(appid, None)
                return {"ok": False, "error": "Could not open Steam."}
            return {"ok": True}

    def steam_install_play(self, appid) -> dict:
        with self._steam_install_lock:
            game = self._owned_steam_game(appid)
            if not game or self._steam_install_states().get(appid, {}).get("state") != "installed":
                return {"message": "Steam installation is not ready.", "refresh": False}
            tile = config.Tile(kind=config.STEAM, target=appid, name=game["name"], id="owned-steam:" + appid)
            with self._activate_lock:
                if self._activating or self.launching is not None or self.hidden or self.web_mode:
                    return {"refresh": False}
                self._activating = True
            try:
                return self._activate_tile(tile.id, tile)
            finally:
                with self._activate_lock:
                    self._activating = False

    def steam_downloads_open(self) -> dict:
        try:
            win.open_uri("steam://open/downloads")
            return {"ok": True}
        except (OSError, ValueError):
            return {"ok": False}

    def steam_catalog_games(self) -> dict:
        games = self._steam_catalog.games()
        visible = [tile for tile in self._visible_tiles() if tile.kind == config.STEAM]
        by_appid = {int(t.target): t for t in visible if str(t.target).isdigit() and int(t.target) > 0}
        hidden = {int(v.split(":", 1)[1]) for v in self.settings["hidden_games"]
                  if v.startswith("steam:") and v.split(":", 1)[1].isdigit()}
        states = self._steam_install_states()
        cards = []
        for game in games:
            appid = game["appid"]
            if appid in hidden:
                continue
            key = str(appid)
            info = states.get(key, {})
            state = info.get("state")
            if state == "installed" and appid in by_appid:
                cards.append({**self._tile_item(by_appid[appid]), "steamAppid": key, "subtitle": "Installed \u00b7 Play"})
                continue
            sent = self._steam_install_sent.get(key)
            if not state and sent is not None:
                state = "sent" if time.monotonic() - sent < 30 else "retry"
            state = state or "not_installed"
            labels = {"not_installed": "Owned on Steam \u00b7 Install", "sent": "Sent to Steam",
                      "retry": "Check Steam \u00b7 Retry", "queued": "Queued \u00b7 View download",
                      "downloading": "Downloading \u00b7 View download", "finishing": "Finishing \u00b7 View download",
                      "installed": "Installed \u00b7 Play"}
            subtitle = labels[state]
            if state in ("queued", "downloading") and "percent" in info:
                subtitle = subtitle.replace(" \u00b7", f" {info['percent']}% \u00b7")
            cards.append({"id": "owned-steam:" + key, "kind": "owned-steam", "name": by_appid[appid].name if appid in by_appid else game["name"],
                          "subtitle": subtitle, "installState": state, "steamAppid": key,
                          "kicker": "Steam", "glyph": "S", "color": "#1a9fff"})
        return {"items": cards, "status": self.steam_catalog_status()}

    def _elapsed(self) -> str:
        return f"{time.monotonic() - self._t0:.1f}s"

    def _state(self) -> dict:
        return {
            "steamCatalog": self.steam_catalog_status(),
            "sections": [{"id": s, "title": sections.TITLES[s]} for s in sections.ORDER],
            "items": {s: self._items(s) for s in (*sections.ORDER, sections.RECENT)},
            "shelves": self._compact_shelves(self._home_shelves()),
            "podcasts": self._podcast_shelf(),
            "tileSize": self.settings["tile_size"],
            "gameScanFolder": self.settings["game_scan_folder"],
            "gameDrive": self.settings["game_drive"],
            "theme": self.settings["theme"],
            # The Home layout (D-85) and the game GameNow is watching, for Orbit's "Back to game".
            "layout": self.settings["layout"],
            "running": self._running_id(),
            "preview": preview_mode.ENABLED,
            "build": buildmeta.describe(),
            "dynamicBg": self.settings["dynamic_bg"],
            "accent": self.settings["accent"], "glow": self.settings["glow"],
            "bgIntensity": self.settings["bg_intensity"], "artFit": self.settings["art_fit"],
            "textSize": self.settings["text_size"],
            "clock": dict(self.settings["clock"]),
            "brand": dict(self.settings["brand"]),
            "highContrast": self.settings["high_contrast"],
            "reduceMotion": self.settings["reduce_motion"],
            "swapAB": self.settings["swap_ab"],
            "recall": self.recall.registered,
            "recallLabel": hotkey.RECALL_LABEL,
            "sounds": self.settings["sounds"],
            "boot": boot_info(self.settings["boot_animation"], BOOT_VIDEO),
            "intro": intro_state(self.settings),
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
        if preview_mode.ENABLED:
            items = [it for it in items if not preview_mode.blocked_setting(str(it["id"]).removeprefix("action:"))]
        if section in (sections.UTILITIES, sections.SETTINGS):
            items = arrange(items, self.settings["action_order"].get(section, []))
            for item in items:
                self._decorate_action(item)
        return items

    def _effective_category(self, tile: config.Tile) -> str:
        return self.item_state.get(tile.id).category or self.registry.provider_for(tile).category(tile)

    def _library_section(self, tile: config.Tile) -> str:
        """Use the same saved category and provider default as the Home shelves."""
        return sections.section_of(tile, self._effective_category(tile))

    def _home_shelves(self) -> list[dict]:
        """Home's shelves (see sections.home_shelves)."""
        steam_played = self._steam_played
        cards = []
        for tile in self._visible_tiles():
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
                                        watchlist=self.plex_watchlist(), plex_recent=self.plex_recent())
        # The lead row (found by id) ends with "What should I play?", once there are games to pick
        # from, and All Games, which opens the Games tab. Before anything is played, a library of
        # emulator games only gets a small Browse Games row so those two are never lost.
        games = sum(1 for t in self._visible_tiles() if self._library_section(t) == sections.GAMES)
        lead = sections.lead_shelf(shelves)
        if lead is None and games:
            lead = {"id": sections.BROWSE, "title": sections.SHELF_TITLES[sections.BROWSE], "items": []}
            shelves.insert(0, lead)
        if lead is not None:
            if games >= 2:
                lead["items"].append({"id": "action:pick", "kind": "action", "name": "Surprise me",
                                      "subtitle": "What should I play?", "kicker": "Utility",
                                      "glyph": "\u2684", "color": "#7e57c2", "fixed": True,
                                      "description": "Picks one of your games for you."})
            lead["items"].append(dict(sections.ALL_GAMES_CARD))
        return shelves

    def _tile_item(self, tile: config.Tile) -> dict:
        installation_missing = self._installation_missing(tile)
        if tile.kind == config.BIG_PICTURE:
            subtitle, description, kicker = "Steam", "Open Steam Big Picture mode.", "Steam"
        elif tile.kind == config.STEAM:
            subtitle, description, kicker = "Steam game", f"Steam App ID {tile.target}", "Steam game"
            if installation_missing:
                subtitle = "Not detected as installed"
                description += " — open Steam to install or locate the game."
        elif tile.kind == config.WEB:
            subtitle, description, kicker = "Website", tile.target, "Website"
        elif tile.kind == config.STORE:
            subtitle, description, kicker = "App", f"Opens the {tile.name} app.", "App"
        elif tile.kind == config.TV:
            if tile.id == "stock-youtube" and self.settings.get("youtube_player") == "vacuumtube":
                subtitle, description, kicker = (
                    "VacuumTube",
                    "YouTube in VacuumTube (fullscreen, native controller).",
                    "App",
                )
            elif tile.id == "stock-youtube" and self.settings.get("youtube_player") == "website":
                subtitle, description, kicker = (
                    "Website",
                    "The regular YouTube website inside GameNow.",
                    "Website",
                )
            else:
                subtitle, description, kicker = ("TV app", "The TV version, in Microsoft Edge. Your "
                                                 "controller works as a remote; the quick menu closes it.",
                                                 "TV app")
        elif tile.kind == config.URI:
            subtitle, description, kicker = "Epic Games", "Starts through the Epic Games Launcher.", "Epic Games"
        elif tile.id.startswith("gog-"):
            subtitle, description, kicker = "GOG game", tile.target, "GOG"
        elif tile.id.startswith("local-"):
            subtitle, description, kicker = "Local game", tile.target, "Local game"
        elif tile.id.startswith("ra-"):
            subtitle = retroarch.system_of(tile) or "RetroArch"
            description, kicker = f"Runs in RetroArch ({subtitle}).", "RetroArch"
        else:
            label = "Game shortcut" if self._library_section(tile) == sections.GAMES else "Program"
            subtitle, description, kicker = label, tile.target, label
        if tile.id.startswith(("local-", "gog-", "epic-")) and installation_missing:
            subtitle = "Installation not detected"
            description += " — reconnect the drive or check the installation."
        if tile.id == "stock-plex":
            subtitle, description, kicker = "App", "Opens Plex HTPC.", "App"
        sgdb_grid = self._art_uri(tile, "grid")
        sgdb_wide = self._art_uri(tile, "wide")
        portrait = sgdb_grid or (self._steam_art(tile, "portrait") if tile.kind == config.STEAM else None)
        wide = sgdb_wide or (self._steam_art(tile, "header") if tile.kind == config.STEAM else None)
        custom_art = griddb.custom_slots(tile.id) if self._wants_art(tile) else []
        card = {
            "id": tile.id, "kind": "tile", "name": self._display_name(tile),
            "originalName": tile.name, "installationMissing": installation_missing,
            "subtitle": subtitle, "description": description, "kicker": kicker,
            # A line about the service for stock apps; other tiles show their facts instead.
            "tagline": stock.BY_ID[tile.id].tagline if tile.id in stock.BY_ID else "",
            "icon": portrait or self._tile_icon(tile),
            # Artwork with its own background fills the tile (stock logos, SteamGridDB grids).
            "fullArt": bool(portrait) or stock.icon_file(tile.id) is not None,
            "hero": self._art_uri(tile, "hero") or self._steam_art(tile, "hero"),
            "logo": self._art_uri(tile, "logo") or self._steam_art(tile, "logo"),
            "color": tile.color, "glyph": None,
            **self._item_fields(tile),
        }
        if wide:
            card["wide"] = wide
        if custom_art:
            card["customArt"] = list(custom_art)
        if not self._wants_art(tile):
            card["canPickArt"] = False
        return card

    def _display_name(self, tile: config.Tile) -> str:
        return self.item_state.get(tile.id).custom_name or tile.name

    def rename_item(self, item_id: str, name: str) -> dict:
        """Rename the displayed shortcut, not the executable, store or artwork identity."""
        tile_id = item_id.removeprefix("recent:")
        tile = self._tile(tile_id) or self._recent_tile(tile_id)
        if tile is None:
            return {"ok": False, "message": "That item no longer exists.", "refresh": True}
        if not items.valid_display_name(name):
            return {"ok": False, "message": "Enter a name between 1 and 120 characters, without line breaks."}
        name = name.strip()
        self.item_state.set_custom_name(tile.id, "" if name == tile.name else name)
        self._save()
        if self.save_failed:
            return {"ok": False, "message": "Name changed for this session, but settings could not be saved.", "refresh": True}
        return {"ok": True, "message": "Name updated.", "refresh": True}

    def _item_fields(self, tile: config.Tile) -> dict:
        """Registry fields the page can use (category shelves, favourites, controller hints)."""
        item = self.registry.item(tile, self.item_state.get(tile.id))
        pair = discovery.identity(tile)
        # Only Steam history can create an unsaved tile; all store entries use Hide.
        can_remove = not (pair and pair[0] in discovery.STORE_SOURCES)
        fields = {"category": item.category, "provider": item.provider, "launchMethod": item.launch_method,
                  "canRemove": can_remove,
                  "controllerSupport": item.controller_support, "favorite": item.is_favorite,
                  "playCount": item.play_count, "padMode": self._pad_mode(tile),
                  "playSeconds": self._total_seconds(tile),
                  "lastPlayed": max(item.last_played, int(self._steam_played.get(tile.target, 0))
                                    if tile.kind == config.STEAM else 0),
                  "avgSession": self._average_sessions().get(tile.id, 0),
                  "coop": self._is_coop(tile), "coopChoice": self.item_state.get(tile.id).coop}
        if self._is_vacuumtube_tile(tile):
            fields["padModeLocked"] = True
        return fields

    # --- couch co-op ------------------------------------------------------------------------

    def _can_roll_back(self) -> bool:
        import sys
        from pathlib import Path as _Path
        from .. import supervisor
        return supervisor.previous_exe(_Path(sys.executable)).exists()

    # Categories the player can pick from the options menu (System is GameNow's own).
    PICKABLE_CATEGORIES = (items.GAME, items.VIDEO, items.MUSIC, items.APP)

    def item_action(self, item_id: str, action: str) -> dict:
        """The X options menu: "favorite" toggles, "category" and "padmode" step to the next
        choice. Works for Recent shortcuts too (they share the tile's state)."""
        tile_id = item_id.split(":", 1)[1] if item_id.startswith("recent:") else item_id
        tile = self._tile(tile_id) or self._recent_tile(tile_id)
        if tile is None:
            return {"ok": False, "message": "That item no longer exists.", "refresh": True}
        if action == "hide":
            return self._hide_library_item(tile)
        if action.startswith("art:"):
            return self._art_action(tile, action)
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
            if self._is_vacuumtube_tile(tile):
                return {"ok": True, "message": "VacuumTube uses the controller directly.", "refresh": False}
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

    def _recent_tiles(self) -> list[tuple[int, config.Tile]]:
        """(time, tile) for the most recently played games and apps, newest first: launches
        from GameNow plus Steam history for saved shortcuts or installed unsaved games."""
        played: dict[str, tuple[int, config.Tile]] = {}
        visible = {t.id: t for t in self._visible_tiles()}
        for tile_id, stamp in self.item_state.recent().items():
            tile = visible.get(tile_id)
            if tile is not None:
                played[tile.id] = (stamp, tile)
        steam_tiles = {t.target: t for t in visible.values() if t.kind == config.STEAM}
        for appid, stamp in self._steam_played.items():
            if "steam:" + appid in self.settings["hidden_games"]:
                continue
            tile = steam_tiles.get(appid)
            if tile is None:
                if "steam" in self._installed_sources and appid not in self._installed_sources["steam"]:
                    continue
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


    def _hide_library_item(self, tile: config.Tile) -> dict:
        if tile.id == "stock-youtube":
            self._clear_youtube_recovery()
        key = discovery.hidden_key(tile)
        with self._state_lock:
            if key not in self.settings["hidden_games"]:
                self.settings["hidden_games"].append(key)
        self._save()
        return {"ok": True, "refresh": True,
                "message": f"{tile.name} hidden. Restore hidden items from Utilities."}

    def remove(self, tile_id: str) -> dict:
        tile_id = tile_id.removeprefix("recent:")
        tile = self._tile(tile_id)
        if tile is None:
            return {"ok": False, "message": "That item is not a saved shortcut."}
        if tile.id == "stock-youtube":
            self._clear_youtube_recovery()
        pair = discovery.identity(tile)
        if pair and pair[0] in discovery.STORE_SOURCES and pair[0] in self._installed_sources:
            return self._hide_library_item(tile)
        with self._state_lock:
            self.tiles.remove(tile)
            key = discovery.hidden_key(tile)
            if key in self.settings["hidden_games"]:
                self.settings["hidden_games"].remove(key)
        if stock.is_stock(tile.id):
            if tile.id not in self.settings["hidden_stock"]:
                self.settings["hidden_stock"].append(tile.id)
        else:
            icons.remove(tile)
            griddb.remove_art(tile.id)
        self._save()
        return {"ok": True}

    def _move_visible_app(self, tile_id: str, delta: int, neighbor_id: str) -> dict:
        """Swap adjacent shortcuts on the Apps shelf but leave all other slots alone."""
        rejected = {"ok": False, "message": "App order changed. Try the move again."}
        if not isinstance(neighbor_id, str) or type(delta) is not int or delta not in (-1, 1):
            return rejected
        with self._state_lock:
            visible = [tile.id for tile in self._visible_tiles()
                       if self._library_section(tile) == sections.APPS
                       and self._effective_category(tile) not in ("video", "music")]
            if tile_id not in visible:
                return rejected
            other = visible.index(tile_id) + delta
            if not 0 <= other < len(visible) or visible[other] != neighbor_id:
                return rejected
            positions = {tile.id: i for i, tile in enumerate(self.tiles)}
            i, j = positions[tile_id], positions[neighbor_id]
            self.tiles[i], self.tiles[j] = self.tiles[j], self.tiles[i]
        self._save()
        return {"ok": True}

    def move(self, tile_id: str, delta: int, neighbor_id: str | None = None) -> dict:
        """Swap a tile with its nearest neighbour in the same section (X + left/right).
        Utilities and Settings cards are rearranged the same way, by remembered order."""
        if neighbor_id is not None:
            return self._move_visible_app(tile_id, delta, neighbor_id)
        if tile_id.startswith("action:"):
            return self._move_action(tile_id, delta)
        idx = next((i for i, t in enumerate(self.tiles) if t.id == tile_id), None)
        if idx is None:
            return {"ok": False}
        section = self._library_section(self.tiles[idx])
        step = 1 if delta > 0 else -1
        j = idx + step
        while 0 <= j < len(self.tiles) and self._library_section(self.tiles[j]) != section:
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

    def _next_color(self, offset: int = 0) -> str:
        return config.PALETTE[(len(self.tiles) + offset) % len(config.PALETTE)]

    def _save(self, *, tiles: list[config.Tile] | None = None,
              hidden_games: list[str] | None = None) -> bool:
        """Write config.json from a consistent snapshot. Safe from any thread: snapshots are
        numbered and written in order, so an older one never overwrites a newer one.
        Imports can supply proposed tiles and hidden keys while holding _state_lock,
        then publish them in memory only after a successful write."""
        text = None
        for _ in range(3):
            with self._state_lock:
                try:
                    # Keep the legacy mirrors current in memory too.
                    self.settings["recent"] = self.item_state.legacy_recent()
                    self.settings["pad_modes"] = self.item_state.legacy_pad_modes()
                    settings = dict(self.settings)
                    if hidden_games is not None:
                        settings["hidden_games"] = hidden_games
                    payload = config.build_payload(list(self.tiles if tiles is None else tiles), settings,
                                                   self.item_state, list(self.playlog))
                    text = json.dumps(payload, indent=2)
                except RuntimeError:   # something changed it mid-copy: take the snapshot again
                    continue
                self._save_seq += 1
                seq = self._save_seq
                break
        if text is None:
            log.write("config: could not take a consistent snapshot; not saved")
            self.save_failed = True
            return False
        with self._write_lock:
            if seq <= self._saved_seq:
                return True   # a newer snapshot is already on disk
            try:
                config.backup_before_upgrade(self.path)
                safeio.write_text(self.path, text)
                self._saved_seq = seq
                self.save_failed = False
                return True
            except OSError as exc:
                self.save_failed = True
                log.write(f"config: could not save: {exc}")   # the page keeps working
                return False

    # --- SteamGridDB artwork ----------------------------------------------------------------
