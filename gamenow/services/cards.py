"""The Utilities and Settings cards."""
from __future__ import annotations


from .. import (
    brandprefs,
    clockprefs,
    config,
    griddb,
    launcher,
    layouts,
    padmodes,
    sections,
)
from .common import (
    BOOT_VIDEO,
)


class CardsMixin:
    """The cards of the Utilities and Settings sections, and their live state (switches, spinners)."""

    # Settings that are on/off show a switch on their card.
    TOGGLES = {"action:startup": "startup", "action:sounds": "sounds", "action:boot": "boot", "action:intro": "intro",
               "action:shell": "shell", "action:edgeweb": "edgeweb", "action:systems": "systems",
               "action:dynamicbg": "dynamicbg", "action:autoimport": "autoimport",
               "action:lightres": "lightres"}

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

    def _section_items(self, section: str) -> list[dict]:
        if section == sections.HOME:
            return []   # Home is drawn from "shelves"
        if section == sections.RECENT:
            return self._recent_items()
        if section in (sections.GAMES, sections.APPS):
            return [self._tile_item(t) for t in self._visible_tiles() if self._library_section(t) == section]
        if section == sections.UTILITIES:
            return [
                {"id": "action:import", "kind": "action", "name": "Import games",
                 "subtitle": "Steam, Epic, GOG, RetroArch", "kicker": "Utility", "glyph": "S",
                 "description": "Finds games installed through Steam, the Epic Games Launcher and GOG, "
                                "and games in your RetroArch playlists, and lets you pick which to add.",
                 "color": "#1a9fff"},
                {"id": "action:syncgames", "kind": "action", "name": "Refresh games",
                 "subtitle": "Steam, Epic, GOG", "kicker": "Utility", "glyph": "\u21BA",
                 "description": "Check installation status. Adds new store games if automatic importing is on.",
                 "color": "#1a9fff"},
                {"id": "action:restorehidden", "kind": "action", "name": "Restore hidden items",
                 "subtitle": f"{len(self.settings['hidden_games'])} hidden", "kicker": "Utility", "glyph": "↺",
                 "description": "Show hidden games and apps again, including saved shortcuts for offline games.",
                 "color": "#69aeff"},
                {"id": "action:scanfolder", "kind": "action", "name": "Scan folder",
                 "subtitle": "Local drive or folder", "kicker": "Utility", "glyph": "+",
                 "description": "Find standalone game executables in a folder you choose. Review candidates before adding.",
                 "color": "#2de2a6"},
                {"id": "action:add", "kind": "action", "name": "Add game",
                 "subtitle": "Steam, non-Steam or shortcut", "kicker": "Utility", "glyph": "+",
                 "description": "Add a Steam or non-Steam game, a program, or a full-screen website.",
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
                {"id": "action:captures", "kind": "action", "name": "Captures",
                 "subtitle": "Screenshots and clips", "kicker": "Utility", "glyph": "\U0001F4F7",
                 "description": "Screenshots (quick menu > Screenshot, or Win+PrtScn) and Game Bar "
                                "clips, newest first. Pick one to view it.",
                 "color": "#8e24aa"},
                {"id": "action:storage", "kind": "action", "name": "Storage",
                 "subtitle": self._downloads_subtitle(), "kicker": "Utility", "glyph": "\u26C1",
                 "description": "Free space on each drive, your biggest Steam games and what Steam "
                                "is downloading or updating.",
                 "color": "#607d8b"},
                {"id": "action:art", "kind": "action", "name": "Refresh artwork",
                 "subtitle": "From SteamGridDB" if griddb.read_key() else "Needs a SteamGridDB key",
                 "kicker": "Utility", "glyph": "\u25A6",
                 "description": "Downloads tile and banner artwork from SteamGridDB for every game "
                                "and program again. Stock tiles keep their own artwork.",
                 "color": "#3a7bd5"},
            ]
        return [
            # Updates come first in Settings (owner's request, Dec 12, 2026; issue #22).
            *(self._upd_cards() if self._upd_enabled else [
                {"id": "action:update", "kind": "action", "name": "Update GameNow",
                 "subtitle": self.update_status, "kicker": "Setting", "glyph": "UP",
                 "description": "Checks GitHub for a newer build, downloads it and restarts GameNow.",
                 "color": "#4caf50"}]),
            {"id": "action:steamcatalog", "kind": "action", "name": "Connect",
             "subtitle": ("Connected " + self.steam_catalog_status().get("account", "")) if self.steam_catalog_status()["connected"] else "Not connected",
             "kicker": "Setting", "glyph": "S", "description": "Connect a Steam account to browse owned games. Your key is stored for this Windows user.", "color": "#1a9fff"},
            {"id": "action:steamcatalog-refresh", "kind": "action", "name": "Refresh",
             "subtitle": ("Last sync: " + __import__("time").strftime("%Y-%m-%d %H:%M", __import__("time").localtime(self.steam_catalog_status()["lastSync"])) + (" ? Stale" if self.steam_catalog_status().get("stale") else "") + (" ? " + self.steam_catalog_status()["error"] if self.steam_catalog_status().get("error") else "")) if self.steam_catalog_status()["connected"] else "Not connected", "kicker": "Setting", "glyph": "?", "description": "Refresh the connected Steam catalog.", "color": "#1a9fff"},
            {"id": "action:steamcatalog-disconnect", "kind": "action", "name": "Disconnect",
             "subtitle": "Remove connection and cached catalog", "kicker": "Setting", "glyph": "?", "description": "Remove the Steam Library connection and cached catalog.", "color": "#1a9fff"},
            {"id": "action:lightres", "kind": "action", "name": "Light on resources",
             "subtitle": "On" if self.settings["light_resources"] else "Off", "kicker": "Setting",
             "glyph": "\u2618",
             "description": "Turns off the heavier effects together, for a smaller PC: moving "
                            "backgrounds, the background that follows the selected game, the startup "
                            "animation, the artwork screensaver (Dim is used instead) and the focus "
                            "glow. Turn it off to put them back as they were.",
             "color": "#43a047"},
            {"id": "action:layout", "kind": "action", "name": "Layout",
             "subtitle": layouts.label(self.settings.get("layout")), "kicker": "Setting",
             "glyph": "\u25CE",
             "description": "How Home looks. Classic is the tabs and rows you know. Orbit puts "
                            "every game on one round field: move the lens with the left stick, "
                            "and press Start for the menu dial. Spines puts everything on one "
                            "shelf: LB and RB jump a section, Y jumps to a letter. Press A for "
                            "the next layout.",
             "color": "#b388ff"},
            {"id": "action:size", "kind": "action", "name": "Tile size",
             "subtitle": self.settings["tile_size"].title(), "kicker": "Setting", "glyph": "Aa",
             "description": "Switch between large and small tiles.", "color": "#c77dff"},
            {"id": "action:theme", "kind": "action", "name": "Theme",
             "subtitle": config.THEME_LABELS.get(self.settings["theme"], "Obsidian"), "kicker": "Setting",
             "glyph": "\u2600" if self.settings["theme"] == "light" else "\u263E",
             "description": "Preview a theme, then choose whether to keep it.", "color": "#5b6b8c"},
            {"id": "action:brand", "kind": "action", "name": "Logo & Icon",
             "subtitle": brandprefs.brand_summary(self.settings["brand"]), "kicker": "Setting",
             "glyph": "\u25C8",
             "description": "Choose the Obsidian logo lockup and icon style shown across the launcher "
                            "and startup screen. Move to preview, press A to keep, or B to cancel.",
             "color": "#e63322"},
            {"id": "action:accent", "kind": "action", "name": "Accent colour",
             "subtitle": self.settings["accent"].title(), "kicker": "Setting", "glyph": "\u25C8",
             "description": "Choose the Prism palette.", "color": "#818cf8"},
            {"id": "action:glow", "kind": "action", "name": "Focus glow",
             "subtitle": self.settings["glow"].title(), "kicker": "Setting", "glyph": "\u25C8",
             "description": "Adjust the illuminated edge. The focus outline remains.", "color": "#818cf8"},
            {"id": "action:bgintensity", "kind": "action", "name": "Background intensity",
             "subtitle": self.settings["bg_intensity"].title(), "kicker": "Setting", "glyph": "\u25C8",
             "description": "Adjust the strength of background artwork.", "color": "#818cf8"},
            {"id": "action:artfit", "kind": "action", "name": "Artwork fit",
             "subtitle": self.settings["art_fit"].title(), "kicker": "Setting", "glyph": "\u25C8",
             "description": "Fill the tile or show the whole cover without stretching.", "color": "#818cf8"},
            {"id": "action:dynamicbg", "kind": "action", "name": "Dynamic background",
             "subtitle": "On" if self.settings["dynamic_bg"] else "Off", "kicker": "Setting", "glyph": "\u25D0",
             "description": "The background takes on the selected game's artwork and colour. "
                            "Off: a plain dark background.", "color": "#37474f"},
            {"id": "action:profiles", "kind": "action", "name": "Profile",
             "subtitle": self._profile_name(), "kicker": "Setting", "glyph": "\U0001F464",
             "description": "One GameNow per person: each profile has its own games, favourites, "
                            "play time, settings and Plex link. Artwork and website sign-ins are shared.",
             "color": "#5c6bc0"},
            {"id": "action:textsize", "kind": "action", "name": "Text size",
             "subtitle": self.settings["text_size"].title(), "kicker": "Accessibility", "glyph": "A+",
             "description": "Makes all launcher text bigger: Normal, Large or Larger.",
             "color": "#6d4c41"},
            {"id": "action:contrast", "kind": "action", "name": "High contrast",
             "subtitle": "On" if self.settings["high_contrast"] else "Off", "kicker": "Accessibility",
             "glyph": "\u25D1",
             "description": "Solid backgrounds behind text, strong outlines and a bright yellow "
                            "highlight on whatever is selected.",
             "color": "#212121"},
            {"id": "action:motion", "kind": "action", "name": "Reduce motion",
             "subtitle": "On" if self.settings["reduce_motion"] else "Off", "kicker": "Accessibility",
             "glyph": "\u2248",
             "description": "Turns off sliding, zooming and moving backgrounds in the launcher.",
             "color": "#546e7a"},
            {"id": "action:swapab", "kind": "action", "name": "Swap A and B",
             "subtitle": "B confirms" if self.settings["swap_ab"] else "A confirms",
             "kicker": "Accessibility", "glyph": "A\u21C4B",
             "description": "Use B to select and A to go back, as on Nintendo and Japanese "
                            "PlayStation layouts. Applies to GameNow only, never to games.",
             "color": "#ef5350"},
            {"id": "action:startup", "kind": "action", "name": "Start with Windows",
             "subtitle": "On" if self.startup_on else "Off", "kicker": "Setting", "glyph": "ON",
             "description": "Launch GameNow when you sign in.", "color": "#ff7a3d"},
            {"id": "action:autoimport", "kind": "action", "name": "Add new games automatically",
             "subtitle": "On" if self.settings["auto_import_games"] else "Off", "kicker": "Setting",
             "glyph": "+", "description": "Add newly detected Steam, Epic and GOG games when the library refreshes.",
             "color": "#1a9fff"},
            {"id": "action:gamedrive", "kind": "action", "name": "Game drive",
             "subtitle": self._game_drive_subtitle(), "kicker": "Setting", "glyph": "\u26C1",
             "description": "The drive folder lists open on when you scan a folder or add a "
                            "non-Steam game. Press A for the next drive.",
             "color": "#2de2a6"},
            {"id": "action:sgdb", "kind": "action", "name": "SteamGridDB",
             "subtitle": "Key saved" if griddb.read_key() else "Not set up",
             "kicker": "Setting", "glyph": "SG",
             "description": "Enter your SteamGridDB API key so GameNow can download tile and banner "
                            "artwork. Get a free key at steamgriddb.com under Preferences, API.",
             "color": "#3a7bd5"},
            self._plex_card(),
            {"id": "action:wifi", "kind": "action", "name": "Wi-Fi",
             "subtitle": "Join a network", "kicker": "Setting", "glyph": "\U0001F4F6",
             "description": "Nearby Wi-Fi networks. Pick one and type its password with the "
                            "on-screen keyboard; Windows remembers it from then on.",
             "color": "#1e88e5"},
            {"id": "action:bluetooth", "kind": "action", "name": "Bluetooth",
             "subtitle": "Devices and pairing", "kicker": "Setting", "glyph": "\u16D2",
             "description": "Your paired controllers, headsets and other Bluetooth devices, and "
                            "whether each is connected. Pair a new one in Windows' Bluetooth page, "
                            "with the controller as a mouse.",
             "color": "#0082fc"},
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
            {"id": "action:clock", "kind": "action", "name": "Clock",
             "subtitle": clockprefs.clock_summary(self.settings["clock"]), "kicker": "Setting",
             "glyph": "\u25D4",
             "description": "How the clock looks at the top of the screen, on the dim screen and "
                            "on the screensaver: 12 or 24 hour, the day and date, and a larger size. "
                            "Press A, then use left and right to change each one.",
             "color": "#26c6da",
             "clock": clockprefs.clock_rows(self.settings["clock"])},
            {"id": "action:boot", "kind": "action", "name": "Startup animation",
             "subtitle": "On" if self.settings["boot_animation"] else "Off", "kicker": "Setting",
             "glyph": "\u25B6",
             "description": "Plays an intro when GameNow starts. To use your own video, save it as "
                            f"{BOOT_VIDEO}.",
             "color": "#e91e63"},
            {"id": "action:intro", "kind": "action", "name": "Intro video every start",
             "subtitle": "On" if self.settings["intro_video"] == "always" else "Off", "kicker": "Setting",
             "glyph": "\u2726",
             "description": "Plays the Obsidian intro video each time Obsidian starts. Off: it plays "
                            "only the first time. Press any button to skip it.",
             "color": "#e5402b"},
            {"id": "action:edgeweb", "kind": "action", "name": "Websites in Edge",
             "subtitle": "On" if self.settings["web_in_edge"] else "Off", "kicker": "Setting",
             "glyph": "e",
             "description": "Opens website tiles in Microsoft Edge, each with its own sign-in, "
                            "with the controller as a mouse. Off: they open inside GameNow with "
                            "controller navigation.",
             "color": "#0078d4"},
            {"id": "action:youtubetv", "kind": "action", "name": "YouTube",
             "subtitle": self._youtube_card_subtitle(),
             "kicker": "Setting", "glyph": "\u25B6",
             "description": "Choose how YouTube opens: TV interface in Microsoft Edge, the regular "
                            "website inside GameNow, or optional VacuumTube launched fullscreen.",
             "color": "#ff0000"},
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

    def _youtube_card_subtitle(self) -> str:
        player = self.settings.get("youtube_player", "edge_tv")
        if player == "vacuumtube":
            ok, _, _ = launcher.validate_vacuumtube_path(self.settings.get("youtube_vacuumtube_path", ""))
            return "VacuumTube" if ok else "VacuumTube (not set up)"
        if player == "website":
            return "Website"
        return "TV interface"
