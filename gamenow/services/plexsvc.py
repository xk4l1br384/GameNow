"""Plex in GameNow: linking an account, the Continue Watching shelf, and playing an item in
Plex's web player inside GameNow's website window."""
from __future__ import annotations

import json
import threading
import time
import urllib.error

from .. import config, log, plex

REFRESH_EVERY = 300.0   # seconds between Continue Watching checks
COLOR = "#e5a00d"       # Plex orange


class PlexMixin:
    """Plex account link and Continue Watching."""

    def _plex_init(self) -> None:
        base = self.path.parent
        self._plex_store = base / "plex.json"
        self._plex_art = base / "plex_art"
        self._plex_cards: list[dict] = []
        self._plex_watchlist: list[dict] = []
        self._plex_recent: list[dict] = []
        self._plex_urls: dict[str, str] = {}   # item id -> web player URL
        self._plex_pin: dict | None = None     # the code being entered, while linking
        self._plex_wake = threading.Event()
        self._plex_token_for_web: str | None = None
        self._plex_art_paths: dict[str, list] = {}   # item id -> its cached artwork files
        # Linking and unlinking bump the generation; a refresh started under an older one
        # publishes nothing and writes nothing (an unlink is never undone by it). One refresh
        # runs at a time.
        self._plex_gen = 0
        self._plex_lock = threading.Lock()
        self._plex_refresh_lock = threading.Lock()

    # --- what the page sees ----------------------------------------------------------------

    def _plex_card(self) -> dict:
        data = plex.load(self._plex_store)
        server = (data.get("server") or {}).get("name")
        subtitle = ("Linked" + (f" · {server}" if server else "")) if data.get("token") else "Not linked"
        return {"id": "action:plex", "kind": "action", "name": "Plex", "subtitle": subtitle,
                "kicker": "Setting", "glyph": "▶",
                "description": "Shows your Plex Continue Watching on Home. Link with a code at "
                               f"{plex.LINK_URL} on your phone; press again to unlink.",
                "color": COLOR}

    def plex_shelf(self) -> list[dict]:
        return list(self._plex_cards)

    def plex_watchlist(self) -> list[dict]:
        return list(self._plex_watchlist)

    def plex_recent(self) -> list[dict]:
        return list(self._plex_recent)

    # --- linking ---------------------------------------------------------------------------

    def _plex_action(self, action: str) -> dict:
        if action == "plex":
            if plex.linked(self._plex_store):
                return {"refresh": False, "confirm": {
                    "title": "Unlink Plex?",
                    "text": "Continue Watching disappears from Home. You can link again any time.",
                    "yes": "Unlink", "then": "action:plex-unlink"}}
            try:
                pin = plex.start_link(plex.client_id(self._plex_store))
            except (OSError, ValueError, urllib.error.URLError) as exc:
                log.write(f"plex: could not start linking: {exc}")
                return {"message": "Could not reach plex.tv. Check the network and try again."}
            self._plex_pin = {**pin, "until": time.monotonic() + plex.PIN_TIMEOUT}
            threading.Thread(target=self._plex_wait_for_link, args=(pin["id"],), daemon=True).start()
            log.write("plex: link code shown")
            return {"open": "plexlink", "code": pin["code"], "url": plex.LINK_URL, "refresh": False}
        if action == "plex-cancel":
            with self._plex_lock:
                self._plex_pin = None
            return {}
        if action == "plex-unlink":
            with self._plex_lock:
                self._plex_gen += 1
                self._plex_pin = None
                plex.unlink(self._plex_store)
                self._plex_cards, self._plex_urls, self._plex_watchlist = [], {}, []
                self._plex_recent = []
                self._plex_art_paths = {}
            plex.clear_images(self._plex_art)   # the account's posters go too
            log.write("plex: unlinked")
            return {"message": "Plex unlinked."}
        return {"message": "Unknown action."}

    def _plex_wait_for_link(self, pin_id: int, poll: float = 2.0, check=None) -> None:
        check = check or plex.check_link
        client = plex.client_id(self._plex_store)
        while self._plex_pin is not None and self._plex_pin["id"] == pin_id:
            if time.monotonic() > self._plex_pin["until"]:
                self._plex_pin = None
                self._plex_linked(False, "The code expired. Choose Plex again for a new one.")
                return
            try:
                token = check(client, pin_id)
            except (OSError, ValueError, urllib.error.URLError):
                token = None
            if token:
                # Cancel may have been pressed while that request was out: check, and store
                # the token, in one step under the lock.
                with self._plex_lock:
                    if self._plex_pin is None or self._plex_pin["id"] != pin_id:
                        log.write("plex: linking was cancelled; the code's answer is ignored")
                        return
                    self._plex_pin = None
                    self._plex_gen += 1

                    def link(data):
                        data.update({"client_id": client, "token": token})
                        data.pop("server", None)
                    plex.update(link, self._plex_store)
                log.write("plex: linked")
                self._plex_refresh()
                server = (plex.load(self._plex_store).get("server") or {}).get("name")
                self._plex_linked(True, f"Plex linked{f' to {server}' if server else ''}.")
                return
            time.sleep(poll)

    def _plex_linked(self, ok: bool, message: str) -> None:
        self._run_js(f"window.gn && window.gn.plexLinked({json.dumps({'ok': ok, 'message': message})})")

    # --- Continue Watching -----------------------------------------------------------------

    def _plex_loop(self) -> None:
        while True:
            self._plex_refresh()
            self._plex_wake.wait(REFRESH_EVERY)
            self._plex_wake.clear()

    def _plex_refresh(self, http=plex.http_json, fetch=None) -> None:
        """Read Continue Watching from the server, finding it again if its address changed."""
        with self._plex_refresh_lock:
            self._plex_refresh_once(http, fetch)

    def _plex_refresh_once(self, http, fetch) -> None:
        gen = self._plex_gen
        data = plex.load(self._plex_store)
        token, client = data.get("token"), data.get("client_id")
        if not token or not client:
            self._plex_set([], {})
            return
        server = data.get("server")
        items = None
        for attempt in range(2):
            if not server or not server.get("uri") or attempt:
                # Once chosen, only that server: never quietly switch to a friend's.
                server = self._plex_find_server(client, token, http, (server or {}).get("machine"))
                if server is None:
                    break
                if not self._plex_store_server(server, token, gen):
                    return   # unlinked or relinked meanwhile: this refresh is stale
            try:
                items = plex.continue_watching(server["uri"], client, server["token"], http)
                if items or attempt:
                    break
            except (OSError, ValueError, urllib.error.URLError):
                continue
        if items is None:
            log.write("plex: server not reachable")
            return   # keep showing the last list
        cards, urls, keep, art = [], {}, set(), {}
        for meta in items[:20]:
            c = plex.card(meta)
            if not c["key"] or not c["name"]:
                continue
            item_id = f"plex:{c['key']}"
            poster = self._plex_image(server, c["poster"], 360, 540, fetch)
            hero = self._plex_image(server, c["art"], 1280, 720, fetch)
            art[item_id] = [p for p in (poster, hero) if p is not None]
            keep.update(art[item_id])
            cards.append({
                "id": item_id, "kind": "plex", "name": c["name"], "subtitle": c["subtitle"],
                "description": c["episodeTitle"] if c["episodeTitle"] != c["name"] else "",
                "kicker": "Continue Watching", "progress": c["progress"],
                "icon": poster.as_uri() if poster else None, "fullArt": poster is not None,
                "hero": hero.as_uri() if hero else None, "color": COLOR, "glyph": None,
                "category": "video", "provider": "plex", "fixed": True,
            })
            urls[item_id] = plex.web_url(server["machine"], c["key"])
        recent, recent_urls = self._plex_read_recent(server, client, http, fetch, keep, art,
                                                     {c["id"].split(":", 1)[1] for c in cards})
        urls.update(recent_urls)
        watch, watch_urls = self._plex_read_watchlist(client, token, server, http, fetch, keep, art)
        with self._plex_lock:
            if self._plex_gen != gen:
                return   # unlinked or relinked while this ran: publish nothing
            if recent is None:   # the server stopped answering midway: keep the last list
                for c in self._plex_recent:
                    art[c["id"]] = self._plex_art_paths.get(c["id"], [])
                    keep.update(art[c["id"]])
                    if c["id"] in self._plex_urls:
                        urls[c["id"]] = self._plex_urls[c["id"]]
            if watch is None:   # plex.tv did not answer: the kept watchlist keeps its artwork
                for c in self._plex_watchlist:
                    art[c["id"]] = self._plex_art_paths.get(c["id"], [])
                    keep.update(art[c["id"]])
            changed = (cards != self._plex_cards or (watch is not None and watch != self._plex_watchlist)
                       or (recent is not None and recent != self._plex_recent))
            self._plex_set(cards, {**urls, **watch_urls})
            if watch is not None:
                self._plex_watchlist = watch
            if recent is not None:
                self._plex_recent = recent
            self._plex_art_paths = art
        plex.prune_images(keep, self._plex_art)
        if changed:
            self._run_js("window.gn && window.gn.refresh()")

    def _plex_store_server(self, server: dict, token: str, gen: int) -> bool:
        """Remember the server, but only for the account this refresh started with."""
        def change(data):
            if self._plex_gen != gen or data.get("token") != token:
                return False
            data["server"] = server
        with self._plex_lock:
            if self._plex_gen != gen:
                return False
            return plex.update(change, self._plex_store).get("server") == server

    def _plex_read_recent(self, server, client, http, fetch, keep, art, skip: set[str]):
        """(cards, urls) for the Recently Added shelf; (None, {}) when the server did not answer."""
        try:
            items = plex.recently_added(server["uri"], client, server["token"], http)
        except OSError as exc:
            log.write(f"plex: recently added not reachable: {exc}")
            return None, {}
        cards, urls = [], {}
        for meta in items[:20]:
            c = plex.card(meta)
            if not c["key"] or not c["name"] or c["key"] in skip:
                continue
            item_id = f"plexr:{c['key']}"
            poster = self._plex_image(server, c["poster"], 360, 540, fetch)
            hero = self._plex_image(server, c["art"], 1280, 720, fetch)
            art[item_id] = [p for p in (poster, hero) if p is not None]
            keep.update(art[item_id])
            cards.append({
                "id": item_id, "kind": "plex", "name": c["name"], "subtitle": c["subtitle"],
                "description": "New on your Plex server.", "kicker": "Recently Added", "progress": 0,
                "icon": poster.as_uri() if poster else None, "fullArt": poster is not None,
                "hero": hero.as_uri() if hero else None, "color": COLOR, "glyph": None,
                "category": "video", "provider": "plex", "fixed": True,
            })
            urls[item_id] = plex.web_url(server["machine"], c["key"])
        return cards, urls

    def _plex_read_watchlist(self, client, token, server, http, fetch, keep, art):
        """(cards, urls) for the Watchlist shelf; (None, kept urls) when plex.tv did not answer,
        so the last list stays."""
        try:
            items = plex.watchlist(client, token, http)
        except OSError as exc:
            log.write(f"plex: watchlist not reachable: {exc}")
            return None, {c["id"]: u for c in self._plex_watchlist if (u := self._plex_urls.get(c["id"]))}
        cards, urls = [], {}
        for meta in items[:30]:
            local = plex.find_on_server(server["uri"], client, server["token"], str(meta.get("guid") or ""), http)
            c = plex.watchlist_card(meta, local is not None)
            if not c["key"] or not c["name"]:
                continue
            item_id = f"plexw:{c['key']}"
            poster = self._plex_image(server, c["poster"], 360, 540, fetch)
            hero = self._plex_image(server, c["art"], 1280, 720, fetch)
            art[item_id] = [p for p in (poster, hero) if p is not None]
            keep.update(art[item_id])
            cards.append({
                "id": item_id, "kind": "plex", "name": c["name"], "subtitle": c["subtitle"],
                "description": "In your Plex library." if local else "Not on your server: opens Plex's page for it.",
                "kicker": "Watchlist", "progress": 0,
                "icon": poster.as_uri() if poster else None, "fullArt": poster is not None,
                "hero": hero.as_uri() if hero else None, "color": COLOR, "glyph": None,
                "category": "video", "provider": "plex", "fixed": True, "local": local is not None,
            })
            urls[item_id] = plex.web_url(server["machine"], local) if local else plex.discover_url(c["key"])
        return cards, urls

    def _plex_set(self, cards: list[dict], urls: dict[str, str]) -> None:
        self._plex_cards, self._plex_urls = cards, urls

    def _plex_find_server(self, client: str, token: str, http, machine: str | None = None) -> dict | None:
        try:
            found = plex.servers(client, token, http)
        except (OSError, ValueError, urllib.error.URLError) as exc:
            log.write(f"plex: could not list servers: {exc}")
            return None
        if machine:
            found = [s for s in found if s["machine"] == machine]
        for server in found:
            uri = plex.reachable(server, client, http)
            if uri:
                log.write(f"plex: using server '{server['name']}'")
                return {"name": server["name"], "machine": server["machine"], "token": server["token"], "uri": uri}
        log.write(f"plex: none of {len(found)} server(s) answered")
        return None

    def _plex_image(self, server: dict, path: str, width: int, height: int, fetch):
        if not path:
            return None
        if path.startswith(("http://", "https://")):
            # plex.tv's own artwork (watchlist): public, never given the token, and only from
            # Plex's own hosts (the address comes from a web response).
            if not plex.is_plex_image_host(path):
                return None
            url = path
        else:
            url = plex.image_url(server["uri"], server["token"], path, width, height)
        return plex.cache_image(url, f"{server['machine']}{path}{width}", self._plex_art, fetch)

    # --- playing ---------------------------------------------------------------------------

    def _plex_play(self, item_id: str) -> dict:
        url = self._plex_urls.get(item_id)
        card = next((c for c in self._plex_cards + self._plex_watchlist + self._plex_recent
                     if c["id"] == item_id), None)
        if not url or card is None:
            return {"message": "That item is no longer on your Plex shelves.", "refresh": True}
        self._focus_after = item_id
        # Plex's web player signs in with the linked account (see _on_web_loaded).
        self._plex_token_for_web = plex.load(self._plex_store).get("token")
        log.write(f"plex: playing '{card['name']}' in the web player")
        return self._open_web(config.Tile(config.WEB, card["name"], url, COLOR, id=item_id))

    def _plex_sign_in_script(self) -> str | None:
        """For app.plex.tv: store the linked account's token where Plex's web app looks for it,
        so it opens signed in. Only when it has none of its own yet."""
        token = self._plex_token_for_web
        if not token:
            return None
        return ("(function(){try{if(location.hostname==='app.plex.tv'&&!localStorage.getItem('myPlexAccessToken'))"
                f"{{localStorage.setItem('myPlexAccessToken',{json.dumps(token)});location.reload();}}}}catch(e){{}}}})();")
