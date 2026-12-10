"""Podcasts from Pocket Casts, played inside GameNow.

The audio plays in the launcher page (an <audio> element), so it carries on while a game is
in front, with its own volume. Python keeps the lists, decides what plays (the page only
names an episode id it was given), keeps Pocket Casts up to date with the position, and
moves on to the next Up Next episode at the end. The Control Centre shows what is playing
and controls it.
"""
from __future__ import annotations

import json
import threading
import time

from .. import log, pocketcasts

REFRESH_EVERY = 10 * 60      # seconds between list refreshes (sooner after signing in or finishing)
SYNC_EVERY = 60              # seconds between position updates to Pocket Casts while playing
VOLUME_STEP = 5
SHOW_EPISODES = 40           # episodes listed for one podcast
DESCRIPTION = ("Your podcasts, Up Next and new episodes from Pocket Casts. They keep playing while "
               "you play a game, with their own volume in the Control Centre.")


class PodcastMixin:
    """Pocket Casts: sign-in, lists, playback decisions and progress sync."""

    def _pc_init(self) -> None:
        self._pc_store = self.path.parent / "pocketcasts.json"   # per profile, like Plex
        self._pc_http = pocketcasts.http_json
        self._pc_sleep = time.sleep
        self._pc_lock = threading.RLock()
        self._pc_gen = 0
        self._pc_link: dict | None = None      # the device sign-in being shown
        self._pc_signed = pocketcasts.signed_in(self._pc_store)
        self._pc_lists = {"upnext": [], "inprogress": [], "new": [], "shows": []}
        self._pc_titles: dict[str, str] = {}   # podcast uuid -> title
        self._pc_eps: dict[str, dict] = {}     # episode uuid -> what the lists said about it
        self._pc_now: dict | None = None       # play_info of the loaded episode
        self._pc_status: dict = {}             # the page player's last report
        self._pc_synced_at = 0.0
        self._pc_wake = threading.Event()

    def _pc_client(self) -> pocketcasts.Client:
        return pocketcasts.Client(self._pc_store, self._pc_http)

    # --- what the page shows -----------------------------------------------------------------

    def _pc_cards(self, key: str, kicker: str) -> list[dict]:
        cards = [pocketcasts.episode_card(ep, self._pc_titles, kicker) for ep in self._pc_lists[key]]
        return [c for c in cards if c]

    def _podcast_state(self) -> dict:
        """The Podcasts screen: shelves of cards, or a sign-in card."""
        with self._pc_lock:
            if not self._pc_signed:
                return {"signedIn": False, "shelves": [{"id": "pcsignin", "title": "Pocket Casts", "items": [
                    {"id": "action:pocketcasts", "kind": "action", "name": "Sign in to Pocket Casts",
                     "subtitle": "With a code on your phone, or email and password", "kicker": "Pocket Casts",
                     "description": "Approve GameNow on your phone (works with Google sign-in), or use your "
                                    "email and password.", "color": pocketcasts.COLOR, "fixed": True}]}]}
            upnext = self._pc_cards("upnext", "Up Next")
            queued = {c["id"] for c in upnext}
            listening = [c for c in self._pc_cards("inprogress", "Continue Listening") if c["id"] not in queued]
            new = [c for c in self._pc_cards("new", "New Release") if c["id"] not in queued]
            shows = [c for c in (pocketcasts.show_card(s) for s in self._pc_lists["shows"]) if c]
        shelves = [{"id": "pcupnext", "title": "Up Next", "items": upnext},
                   {"id": "pclistening", "title": "Continue Listening", "items": listening},
                   {"id": "pcnew", "title": "New Releases", "items": new[:30]},
                   {"id": "pcshows", "title": "Your Podcasts", "items": shows}]
        shelves = [s for s in shelves if s["items"]]
        if not shelves:
            shelves = [{"id": "pcempty", "title": "Pocket Casts", "items": [
                {"id": "action:pc-refresh", "kind": "action", "name": "Nothing here yet",
                 "subtitle": "Subscribe to podcasts in Pocket Casts, then refresh", "kicker": "Pocket Casts",
                 "description": "", "color": pocketcasts.COLOR, "fixed": True}]}]
        return {"signedIn": True, "shelves": shelves}

    def _podcast_home_shelf(self) -> list[dict]:
        """Up Next on Home, when signed in."""
        with self._pc_lock:
            return self._pc_cards("upnext", "Up Next")[:12] if self._pc_signed else []

    def _podcast_app_card(self) -> dict:
        with self._pc_lock:
            n = len(self._pc_lists["upnext"]) if self._pc_signed else 0
            subtitle = (f"{n} in Up Next" if n else "Your podcasts") if self._pc_signed else "Sign in to listen"
        return {"id": "action:podcasts", "kind": "action", "name": "Pocket Casts", "subtitle": subtitle,
                "kicker": "App", "description": DESCRIPTION, "color": pocketcasts.COLOR, "fixed": True,
                "category": "app"}

    def _podcast_setting_card(self) -> dict:
        return {"id": "action:pocketcasts", "kind": "action", "name": "Pocket Casts",
                "subtitle": "Signed in" if self._pc_signed else "Not signed in", "kicker": "Setting",
                "description": "Sign in to play your podcasts in GameNow. Progress stays in step with "
                               "Pocket Casts on your other devices. Choose again to sign out.",
                "color": pocketcasts.COLOR}

    # --- actions -------------------------------------------------------------------------------

    def _podcast_action(self, action: str) -> dict:
        if action == "podcasts":
            return {"open": "podcasts", "refresh": False}
        if action == "pc-refresh":
            self._pc_wake.set()
            return {"message": "Checking Pocket Casts…", "refresh": False}
        if action == "pocketcasts":
            if self._pc_signed:
                return {"refresh": False, "confirm": {
                    "title": "Sign out of Pocket Casts?",
                    "text": "Your podcasts disappear from GameNow until you sign in again. Nothing changes in Pocket Casts.",
                    "yes": "Sign out", "then": "action:pc-signout"}}
            return self._pc_start_sign_in()
        if action == "pc-cancel":
            with self._pc_lock:
                self._pc_link = None
                self._pc_gen += 1
            return {}
        if action == "pc-signout":
            with self._pc_lock:
                self._pc_gen += 1
                self._pc_link = None
                pocketcasts.sign_out(self._pc_store)
                self._pc_signed = False
                self._pc_lists = {"upnext": [], "inprogress": [], "new": [], "shows": []}
                self._pc_eps, self._pc_titles = {}, {}
            self._pc_stop_player()
            log.write("podcasts: signed out")
            return {"message": "Signed out of Pocket Casts."}
        return {"message": "Unknown action."}

    def _pc_start_sign_in(self) -> dict:
        try:
            code = pocketcasts.start_device(self._pc_http)
        except OSError as exc:
            log.write(f"podcasts: could not start sign-in: {exc}")
            return {"message": "Could not reach Pocket Casts. Check the network and try again."}
        except pocketcasts.PocketCastsError as exc:
            log.write(f"podcasts: could not start sign-in: {exc}")
            return {"message": "Pocket Casts could not start a sign-in. Try again in a moment."}
        with self._pc_lock:
            self._pc_gen += 1
            gen = self._pc_gen
            self._pc_link = {"device_code": code["device_code"], "interval": code["interval"], "gen": gen}
        threading.Thread(target=self._pc_wait_for_approval, args=(gen,), daemon=True).start()
        log.write("podcasts: sign-in code shown")
        return {"open": "pclink", "refresh": False, **self._pc_code_view(code)}

    @staticmethod
    def _pc_code_view(code: dict) -> dict:
        from .. import qr
        url = str(code.get("verification_uri_complete") or code.get("verification_uri") or "")
        return {"code": code["user_code"], "url": pocketcasts.PAIR_HOST, "qr": qr.svg(url) if url else ""}

    def _pc_wait_for_approval(self, gen: int, max_codes: int = 3) -> None:
        """Poll until the code is approved on the phone; a new code when one runs out."""
        codes = 1
        while True:
            with self._pc_lock:
                link = self._pc_link
                if link is None or link["gen"] != gen:
                    return
                device_code, interval = link["device_code"], link["interval"]
            self._pc_sleep(interval)
            try:
                state, tokens = pocketcasts.poll_device(device_code, self._pc_http)
            except OSError:
                continue   # the network blinked: keep waiting
            if state == "pending":
                continue
            if state == "slow":
                with self._pc_lock:
                    if self._pc_link is not None and self._pc_link["gen"] == gen:
                        self._pc_link["interval"] = interval + 5
                continue
            if state == "expired" and codes < max_codes:
                try:
                    code = pocketcasts.start_device(self._pc_http)
                except (OSError, pocketcasts.PocketCastsError):
                    code = None
                if code:
                    codes += 1
                    with self._pc_lock:
                        if self._pc_link is None or self._pc_link["gen"] != gen:
                            return
                        self._pc_link.update(device_code=code["device_code"], interval=code["interval"])
                    self._run_js(f"window.gn && window.gn.pcCode({json.dumps(self._pc_code_view(code))})")
                    continue
            if state == "ok":
                # Cancel may have been pressed while that request was out: check and store in one step.
                with self._pc_lock:
                    if self._pc_link is None or self._pc_link["gen"] != gen:
                        log.write("podcasts: sign-in was cancelled; the approval is ignored")
                        return
                    self._pc_link = None
                    pocketcasts.save(tokens, self._pc_store)
                    self._pc_signed = True
                log.write("podcasts: signed in with a code")
                self._pc_refresh()
                self._pc_told(True, "Signed in to Pocket Casts.")
                return
            with self._pc_lock:
                if self._pc_link is not None and self._pc_link["gen"] == gen:
                    self._pc_link = None
            self._pc_told(False, "The sign-in was not approved. Choose Pocket Casts to try again."
                          if state in ("denied", "expired") else "Pocket Casts stopped the sign-in. Try again.")
            return

    def _pc_told(self, ok: bool, message: str) -> None:
        self._run_js(f"window.gn && window.gn.pcLinked({json.dumps({'ok': ok, 'message': message})})")

    def pocketcasts_login(self, email: str, password: str) -> dict:
        """Email and password sign-in (the page's form). The password is not kept."""
        email, password = str(email).strip()[:254], str(password)[:200]
        if "@" not in email or not password:
            return {"ok": False, "message": "Enter your Pocket Casts email and password."}
        try:
            tokens = pocketcasts.login_password(email, password, self._pc_http)
        except pocketcasts.SignInError as exc:
            return {"ok": False, "message": str(exc)}
        except (OSError, pocketcasts.PocketCastsError) as exc:
            log.write(f"podcasts: password sign-in failed: {exc}")
            return {"ok": False, "message": "Could not reach Pocket Casts. Check the network and try again."}
        with self._pc_lock:
            self._pc_gen += 1
            self._pc_link = None
            pocketcasts.save(tokens, self._pc_store)
            self._pc_signed = True
        log.write("podcasts: signed in with email and password")
        threading.Thread(target=self._pc_refresh, daemon=True).start()
        return {"ok": True, "message": "Signed in to Pocket Casts."}

    # --- lists ----------------------------------------------------------------------------------

    def _pc_loop(self) -> None:
        while True:
            if self._pc_signed:
                self._pc_refresh()
            self._pc_wake.wait(REFRESH_EVERY)
            self._pc_wake.clear()

    def _pc_refresh(self) -> None:
        client = self._pc_client()
        gen = self._pc_gen
        try:
            shows = client.podcasts()
            upnext = client.up_next()
            inprogress = client.in_progress()
            new = client.new_releases()
        except pocketcasts.SignInError:
            log.write("podcasts: the sign-in has run out; sign in again")
            with self._pc_lock:
                if gen == self._pc_gen:
                    pocketcasts.sign_out(self._pc_store)
                    self._pc_signed = False
            self._run_js("window.gn && window.gn.refresh()")
            return
        except (OSError, pocketcasts.PocketCastsError) as exc:
            log.write(f"podcasts: lists not refreshed ({exc}); the last ones stay")
            return
        titles = {str(s["uuid"]): str(s.get("title") or "") for s in shows}
        with self._pc_lock:
            if gen != self._pc_gen:
                return   # signed out (or in again) meanwhile
            changed = (self._pc_lists["upnext"], self._pc_lists["inprogress"], self._pc_lists["new"],
                       self._pc_lists["shows"]) != (upnext, inprogress, new, shows)
            self._pc_lists = {"upnext": upnext, "inprogress": inprogress, "new": new, "shows": shows}
            self._pc_titles = titles
            for ep in (*upnext, *inprogress, *new):
                if ep.get("uuid"):
                    self._pc_eps[str(ep["uuid"])] = {**self._pc_eps.get(str(ep["uuid"]), {}), **ep}
        if changed:
            self._run_js("window.gn && window.gn.refresh()")

    def _pc_open_show(self, item_id: str) -> dict:
        uuid = item_id.split(":", 1)[1]
        with self._pc_lock:
            known = any(str(s.get("uuid")) == uuid for s in self._pc_lists["shows"])
        if not known:
            return {"message": "That podcast is no longer in your list.", "refresh": True}
        try:
            title, episodes = self._pc_client().show_episodes(uuid)
        except (OSError, pocketcasts.PocketCastsError) as exc:
            log.write(f"podcasts: could not list a podcast's episodes: {exc}")
            return {"message": "Could not reach Pocket Casts. Try again in a moment.", "refresh": False}
        cards = []
        with self._pc_lock:
            for ep in episodes[:SHOW_EPISODES]:
                ep = {**ep, "podcastUuid": uuid, "podcastTitle": title or self._pc_titles.get(uuid, "")}
                self._pc_eps[str(ep["uuid"])] = {**ep, **self._pc_eps.get(str(ep["uuid"]), {})}
                card = pocketcasts.episode_card(ep, self._pc_titles, "Episode")
                if card:
                    cards.append(card)
        return {"open": "pcshow", "title": title or "Podcast", "episodes": cards, "refresh": False}

    # --- playing ------------------------------------------------------------------------------

    def _pc_play(self, item_id: str) -> dict:
        """Start an episode the page was shown. Returns what the page's player needs."""
        uuid = item_id.split(":", 1)[1]
        with self._pc_lock:
            known = dict(self._pc_eps.get(uuid) or {})
        if not known:
            return {"message": "That episode is no longer in your lists.", "refresh": True}
        info = self._pc_info(uuid, known)
        if info is None:
            return {"message": "Pocket Casts did not give an address for that episode.", "refresh": False}
        with self._pc_lock:
            self._pc_now = info
            self._pc_status = {"state": "loading", "position": info["position"], "duration": info["duration"]}
        log.write("podcasts: playing an episode")
        return {"play": {**info, "volume": self.settings["podcast_volume"]}, "refresh": False}

    def _pc_info(self, uuid: str, known: dict) -> dict | None:
        """play_info with the latest resume point from Pocket Casts (the lists can be minutes old)."""
        try:
            fresh = self._pc_client().episode(uuid)
        except (OSError, pocketcasts.PocketCastsError):
            fresh = {}
        return pocketcasts.play_info({**known, **{k: v for k, v in fresh.items() if v not in (None, "")}},
                                     self._pc_titles)

    def podcast_report(self, status: object) -> dict:
        """The page player's state: playing / paused / ended / error, and where it is."""
        if not isinstance(status, dict):
            return {}
        with self._pc_lock:
            now = self._pc_now
            if now is None or status.get("id") != now["id"]:
                return {}
            state = status.get("state") if status.get("state") in ("playing", "paused", "ended", "error") else "paused"
            try:
                position = max(0.0, float(status.get("position") or 0))
                duration = max(0.0, float(status.get("duration") or 0))
            except (TypeError, ValueError):
                return {}
            before = self._pc_status.get("state")
            self._pc_status = {"state": state, "position": position, "duration": duration or now["duration"]}
            due = state == "paused" and before == "playing" or (
                state == "playing" and time.monotonic() - self._pc_synced_at >= SYNC_EVERY)
            if due:
                self._pc_synced_at = time.monotonic()
        if state == "ended":
            threading.Thread(target=self._pc_finished, args=(now,), daemon=True).start()
        elif due and position >= 5:
            threading.Thread(target=self._pc_save_position, args=(now, position), daemon=True).start()
        elif state == "error":
            log.write("podcasts: the episode could not be played")
        if state != before and self.menu_open:
            self._menu_js("window.ov && window.ov.reload && window.ov.reload()")
        return {}

    def _pc_save_position(self, now: dict, position: float) -> None:
        try:
            self._pc_client().save_position(now["uuid"], now["podcastUuid"], position)
        except (OSError, pocketcasts.PocketCastsError) as exc:
            log.write(f"podcasts: position not saved ({exc})")

    def _pc_finished(self, now: dict) -> None:
        """Mark it played, take it out of Up Next and play the next one."""
        client = self._pc_client()
        try:
            client.mark_played(now["uuid"], now["podcastUuid"])
            client.remove_from_up_next(now["uuid"])
        except (OSError, pocketcasts.PocketCastsError) as exc:
            log.write(f"podcasts: could not mark an episode played ({exc})")
        with self._pc_lock:
            queue = [ep for ep in self._pc_lists["upnext"] if str(ep.get("uuid")) != now["uuid"]]
            self._pc_lists["upnext"] = queue
            following = dict(queue[0]) if queue else None
        info = self._pc_info(str(following["uuid"]), following) if following else None
        with self._pc_lock:
            if self._pc_now is not now:
                return   # something else was chosen meanwhile
            self._pc_now = info
            self._pc_status = {"state": "loading", "position": info["position"], "duration": info["duration"]} if info else {}
        if info:
            log.write("podcasts: playing the next Up Next episode")
            self._run_js(f"window.gn && window.gn.podcast('play', {json.dumps({**info, 'volume': self.settings['podcast_volume']})})")
        else:
            self._run_js("window.gn && window.gn.podcast('stop')")
        self._pc_wake.set()   # the lists have changed

    def _pc_stop_player(self) -> None:
        with self._pc_lock:
            self._pc_now, self._pc_status = None, {}
        self._run_js("window.gn && window.gn.podcast('stop')")

    # --- Control Centre ------------------------------------------------------------------------

    def _podcast_menu_item(self) -> dict | None:
        with self._pc_lock:
            now, status = self._pc_now, dict(self._pc_status)
        if now is None:
            return None
        return {"id": "podcast", "label": now["title"], "value": now["podcast"], "art": now["art"],
                "playing": status.get("state") in ("playing", "loading"), "position": int(status.get("position") or 0),
                "duration": int(status.get("duration") or now["duration"] or 0), "volume": self.settings["podcast_volume"]}

    def _podcast_menu_action(self, arg: str) -> dict:
        if self._pc_now is None or arg not in ("toggle", "back", "fwd", "vol-up", "vol-down", "mute"):
            return {}
        if arg in ("vol-up", "vol-down", "mute"):
            vol = self.settings["podcast_volume"]
            if arg == "mute":
                if vol:
                    self._pc_unmute, vol = vol, 0
                else:
                    vol = getattr(self, "_pc_unmute", 0) or 80
            else:
                vol = max(0, min(100, vol + (VOLUME_STEP if arg == "vol-up" else -VOLUME_STEP)))
            self.settings["podcast_volume"] = vol
            self._save()
            self._run_js(f"window.gn && window.gn.podcast('volume', {vol})")
        else:
            self._run_js(f"window.gn && window.gn.podcast({json.dumps(arg)})")
            if arg == "toggle":
                with self._pc_lock:
                    playing = self._pc_status.get("state") in ("playing", "loading")
                    self._pc_status["state"] = "paused" if playing else "playing"
        item = self._podcast_menu_item()
        return {"podcast": item} if item else {}
