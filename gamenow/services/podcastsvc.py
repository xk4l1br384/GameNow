"""Podcasts: public RSS feeds played by GameNow's own player, controlled from Prism.

The audio plays in the launcher page (an <audio> element), so it keeps going while a game is
in front, at its own volume. Python owns everything else:

- the subscriptions (imported from an OPML export, for example Pocket Casts' "Export
  podcasts") and local listening progress, per profile in podcasts.json;
- the feed and artwork downloads (podcasts.py parses, safefetch fetches: public addresses
  only, bounded), cached per profile in podcast_cache.json and podcast_art\\;
- which episode plays. The page only names an episode id it was shown; Python looks it up,
  and hands the player a loopback address (podcast_audio) and a session id, never the feed's
  or episode's real address. Every report and command carries the session id; anything for
  an older session is ignored on both sides.

Prism's podcast controls act on this session only. They never send Windows media keys and
never touch the Windows or game volume.

Not here (issue #23, first slice): Pocket Casts sign-in, private APIs, Up Next and progress
sync with other devices. The provider-neutral card and action contract leaves room for them.
"""
from __future__ import annotations

import json
import math
import secrets
import threading
import time
from pathlib import Path

from .. import log, podcast_audio, podcasts, safefetch, safeio

COLOR = "#f43e37"
REFRESH_EVERY = 60 * 60           # seconds between feed refreshes
SAVE_EVERY = 15                   # seconds between progress saves while playing
SKIP_BACK, SKIP_FORWARD = 10, 30  # seconds
VOLUME_STEP = 5
ART_TIMEOUT = 8.0
SHELF_EPISODES = 24
OPML_LIMIT = 20                   # files offered in the import list
MAX_PROGRESS = 500
STATES = ("loading", "playing", "paused", "ended", "error", "blocked")
MENU_ACTIONS = ("toggle", "back", "fwd", "vol-up", "vol-down", "mute", "stop")


def _opml_folders() -> list[Path]:
    home = Path.home()
    return [home / "Downloads", home / "Documents", home / "Desktop"]


class PodcastMixin:
    """Subscriptions, feeds, artwork, the playback session and its Prism controls."""

    def _pod_init(self) -> None:
        base = self.path.parent
        self._pod_store = base / "podcasts.json"
        self._pod_cache_file = base / "podcast_cache.json"
        self._pod_art = base / "podcast_art"
        self._pod_lock = threading.RLock()
        self._pod_fetch = safefetch.fetch
        self._pod_relay = podcast_audio.AudioRelay()
        self._pod_wake = threading.Event()
        self._pod_gen = 0
        self._pod_session: dict | None = None
        self._pod_status: dict = {}
        self._pod_saved_at = 0.0
        self._pod_unmute = 0
        self._pod_opml: dict[int, tuple[Path, int, float]] = {}
        self._pod_opml_folders = _opml_folders
        stored, _ = safeio.read_json(self._pod_store)
        stored = stored if isinstance(stored, dict) else {}
        self._pod_feeds = [f for f in stored.get("feeds", []) if isinstance(f, dict)
                           and podcasts.clean_url(f.get("url")) == f.get("url")
                           and f.get("id") == podcasts.feed_id(f["url"])][: podcasts.MAX_FEEDS]
        progress = stored.get("progress")
        self._pod_progress = {str(k): v for k, v in progress.items()
                              if isinstance(v, dict)} if isinstance(progress, dict) else {}
        cache, _ = safeio.read_json(self._pod_cache_file)
        self._pod_cache = cache if isinstance(cache, dict) else {}
        self._pod_index()

    # --- stored data ------------------------------------------------------------------------------

    def _pod_index(self) -> None:
        """episode id -> (feed id, episode), for subscribed feeds only."""
        subscribed = {f["id"] for f in self._pod_feeds}
        index = {}
        for fid, entry in self._pod_cache.items():
            if fid not in subscribed or not isinstance(entry, dict):
                continue
            for ep in entry.get("episodes") or []:
                if isinstance(ep, dict) and isinstance(ep.get("id"), str) and podcasts.clean_url(ep.get("audio")):
                    index[ep["id"]] = (fid, ep)
        self._pod_eps = index

    def _pod_save(self) -> None:
        with self._pod_lock:
            if len(self._pod_progress) > MAX_PROGRESS:
                keep = sorted(self._pod_progress.items(), key=lambda kv: -float(kv[1].get("t") or 0))[:MAX_PROGRESS]
                self._pod_progress = dict(keep)
            data = {"version": 1, "feeds": list(self._pod_feeds), "progress": dict(self._pod_progress)}
        try:
            safeio.write_json(self._pod_store, data)
        except OSError as exc:
            log.write(f"podcasts: could not save ({type(exc).__name__})")

    def _pod_save_cache(self) -> None:
        with self._pod_lock:
            data = dict(self._pod_cache)
        try:
            safeio.write_json(self._pod_cache_file, data, indent=None)
        except OSError as exc:
            log.write(f"podcasts: could not save the feed cache ({type(exc).__name__})")

    def _pod_feed(self, fid: str) -> dict | None:
        return next((f for f in self._pod_feeds if f["id"] == fid), None)

    def _pod_show_title(self, fid: str) -> str:
        entry = self._pod_cache.get(fid) or {}
        feed = self._pod_feed(fid) or {}
        return entry.get("title") or feed.get("title") or "Podcast"

    def _pod_art_path(self, fid: str) -> Path | None:
        name = (self._pod_cache.get(fid) or {}).get("artFile")
        if not isinstance(name, str) or not name.startswith(fid + "."):
            return None
        path = self._pod_art / name
        return path if path.is_file() else None

    def _pod_art_uri(self, fid: str) -> str | None:
        """Only artwork GameNow downloaded and checked is shown; otherwise the page shows a
        stable fallback (initials on the podcast colour) of the same size."""
        path = self._pod_art_path(fid)
        if path is None:
            return None
        try:
            return f"{path.as_uri()}?v={int(path.stat().st_mtime)}"
        except OSError:
            return None

    # --- what the page shows ----------------------------------------------------------------------

    def _pod_card(self, fid: str, ep: dict, kicker: str) -> dict:
        saved = self._pod_progress.get(ep["id"]) or {}
        duration = float(saved.get("d") or ep.get("duration") or 0)
        position = 0.0 if saved.get("done") else float(saved.get("p") or 0)
        if position >= podcasts.MIN_RESUME and duration:
            when = f"{podcasts.time_label(duration - position)} left"
        elif duration:
            when = podcasts.time_label(duration)
        else:
            when = podcasts.age_label(ep.get("published") or 0)
        show = self._pod_show_title(fid)
        art = self._pod_art_uri(fid)
        return {"id": f"pod:{ep['id']}", "kind": "podcast", "name": ep.get("title") or "Episode",
                "subtitle": " · ".join(x for x in (show, when) if x), "kicker": kicker, "show": show,
                "description": ep.get("summary") or "", "icon": art, "fullArt": art is not None,
                "color": COLOR, "progress": podcasts.progress_fraction(position, duration),
                "played": bool(saved.get("done")), "fixed": True}

    @staticmethod
    def _pod_action_card(action: str, name: str, subtitle: str, description: str) -> dict:
        return {"id": f"action:{action}", "kind": "action", "name": name, "subtitle": subtitle,
                "kicker": "Podcasts", "description": description, "color": COLOR, "fixed": True}

    def _podcast_shelf(self) -> dict:
        """The Podcasts shelf in Media."""
        with self._pod_lock:
            if not self._pod_feeds:
                return {"id": "podcasts", "title": "Podcasts", "items": [self._pod_action_card(
                    "podcasts-setup", "Set up podcasts", "Import your podcast list",
                    "Bring your subscriptions from Pocket Casts or another app with an OPML export file. "
                    "Episodes play inside GameNow and keep going while you play.")]}
            listening = sorted(((self._pod_progress.get(eid) or {}).get("t") or 0, eid) for eid in self._pod_eps
                               if (self._pod_progress.get(eid) or {}).get("p", 0) >= podcasts.MIN_RESUME
                               and not (self._pod_progress.get(eid) or {}).get("done"))
            cards = [self._pod_card(*self._pod_eps[eid], "Continue listening") for _, eid in reversed(listening)][:8]
            taken = {c["id"] for c in cards}
            latest = sorted(self._pod_eps.values(), key=lambda fe: -(fe[1].get("published") or 0))
            for fid, ep in latest:
                if len(cards) >= SHELF_EPISODES:
                    break
                if f"pod:{ep['id']}" not in taken:
                    cards.append(self._pod_card(fid, ep, "New episode"))
            if not cards:
                cards.append(self._pod_action_card(
                    "podcasts-refresh", "Getting episodes", "Checking your podcasts",
                    "GameNow is downloading your podcast feeds. Choose this to check again."))
            cards.append(self._pod_action_card("podcasts-shows", "All podcasts", f"{len(self._pod_feeds)} podcasts",
                                               "Browse every podcast you follow and pick an episode."))
            cards.append(self._pod_action_card("podcasts-setup", "Podcast list", "Import or remove",
                                               "Import another OPML export, check for new episodes, or remove your podcast list."))
        return {"id": "podcasts", "title": "Podcasts", "items": cards}

    def _pod_shows(self) -> dict:
        with self._pod_lock:
            items = []
            for feed in self._pod_feeds:
                fid = feed["id"]
                entry = self._pod_cache.get(fid) or {}
                count = sum(1 for f, _ in self._pod_eps.values() if f == fid)
                art = self._pod_art_uri(fid)
                sub = f"{count} episodes" if count else ("Couldn't load" if entry.get("error") else "Not loaded yet")
                items.append({"id": f"pods:{fid}", "kind": "podshow", "name": self._pod_show_title(fid),
                              "subtitle": sub, "icon": art, "color": COLOR})
        items.sort(key=lambda it: it["name"].lower())
        return {"open": "podcasts", "view": "shows", "title": "All podcasts", "items": items, "refresh": False}

    def _pod_show(self, item_id: str) -> dict:
        fid = item_id.split(":", 1)[1]
        with self._pod_lock:
            if self._pod_feed(fid) is None:
                return {"message": "That podcast is no longer in your list.", "refresh": True}
            eps = sorted((ep for f, ep in self._pod_eps.values() if f == fid), key=lambda e: -(e.get("published") or 0))
            cards = [self._pod_card(fid, ep, "Episode") for ep in eps]
            title = self._pod_show_title(fid)
        return {"open": "podcasts", "view": "episodes", "title": title, "items": cards, "refresh": False}

    # --- actions ----------------------------------------------------------------------------------

    def _podcast_action(self, action: str) -> dict:
        if action == "podcasts-setup":
            return self._pod_setup()
        if action == "podcasts-shows":
            return self._pod_shows()
        if action == "podcasts-refresh":
            self._pod_wake.set()
            return {"message": "Checking your podcasts for new episodes.", "refresh": False}
        if action.startswith("podcasts-import:"):
            return self._pod_import(action.split(":", 1)[1])
        if action == "podcasts-clear":
            return {"refresh": False, "confirm": {
                "title": "Remove your podcast list?",
                "text": "Your podcasts and listening progress are removed from this profile. Nothing changes in other apps.",
                "yes": "Remove", "then": "action:podcasts-clear-confirm"}}
        if action == "podcasts-clear-confirm":
            self._pod_stop()
            with self._pod_lock:
                self._pod_gen += 1
                self._pod_feeds, self._pod_progress, self._pod_cache, self._pod_eps = [], {}, {}, {}
            self._pod_save()
            self._pod_save_cache()
            self._pod_prune_art(set())
            log.write("podcasts: list removed")
            return {"message": "Podcast list removed.", "refresh": True}
        if action == "podcasts-stop":
            self._pod_stop()
            return {"refresh": False}
        return {"message": "Unknown action."}

    def _pod_setup(self) -> dict:
        """The import screen: OPML files found in Downloads, Documents and Desktop."""
        found = []
        for folder in self._pod_opml_folders():
            try:
                entries = list(folder.iterdir())
            except OSError:
                continue
            for path in entries[:2000]:
                try:
                    if path.suffix.lower() != ".opml" or path.is_symlink() or not path.is_file():
                        continue
                    stat = path.stat()
                except OSError:
                    continue
                if 0 < stat.st_size <= podcasts.MAX_OPML_BYTES:
                    found.append((stat.st_mtime, path, stat.st_size))
        found.sort(key=lambda f: -f[0])
        files, offered = [], {}
        for n, (mtime, path, size) in enumerate(found[:OPML_LIMIT]):
            offered[n] = (path, size, mtime)
            files.append({"n": n, "name": path.name, "folder": path.parent.name,
                          "when": podcasts.age_label(mtime)})
        with self._pod_lock:
            self._pod_opml = offered
            count = len(self._pod_feeds)
        return {"open": "podsetup", "files": files, "feeds": count, "refresh": False}

    def _pod_import(self, arg: str) -> dict:
        try:
            n = int(arg)
        except ValueError:
            return {"message": "Choose a file from the list."}
        with self._pod_lock:
            offered = self._pod_opml.get(n)
        if offered is None:
            return {"message": "That file is no longer in the list. Open the podcast list again."}
        path, size, mtime = offered
        try:
            if path.is_symlink() or not path.is_file():
                raise OSError("gone")
            stat = path.stat()
            if stat.st_size != size or stat.st_mtime != mtime:
                return {"message": "That file changed. Open the podcast list again."}
            data = path.read_bytes()
        except OSError:
            return {"message": "That file could not be read."}
        try:
            entries, invalid = podcasts.parse_opml(data)
        except podcasts.FeedError:
            log.write("podcasts: an import file was not a usable OPML file")
            return {"message": "That file isn't a podcast list (OPML). Export it again and try once more."}
        added = duplicates = 0
        with self._pod_lock:
            known = {f["url"] for f in self._pod_feeds}
            for entry in entries:
                if entry["url"] in known:
                    duplicates += 1
                    continue
                if len(self._pod_feeds) >= podcasts.MAX_FEEDS:
                    invalid += 1
                    continue
                self._pod_feeds.append({"id": podcasts.feed_id(entry["url"]), "url": entry["url"],
                                        "title": entry["title"]})
                known.add(entry["url"])
                added += 1
            self._pod_gen += 1
        if added:
            self._pod_save()
            self._pod_wake.set()
        log.write(f"podcasts: imported a list ({added} added, {duplicates} already there, {invalid} not usable)")
        parts = [f"Added {added} podcast{'' if added == 1 else 's'}."]
        if duplicates:
            parts.append(f"{duplicates} {'was' if duplicates == 1 else 'were'} already here.")
        if invalid:
            parts.append(f"{invalid} couldn't be used.")
        return {"message": " ".join(parts), "refresh": True}

    # --- feeds and artwork ------------------------------------------------------------------------

    def _pod_loop(self) -> None:
        while not self._shutdown.is_set():
            if self._pod_feeds:
                self._pod_refresh()
            self._pod_wake.wait(REFRESH_EVERY)
            self._pod_wake.clear()

    def _pod_refresh(self) -> bool:
        """Download every feed and any missing artwork. Returns True when something changed.
        A feed that fails keeps its last good episodes."""
        with self._pod_lock:
            feeds = [dict(f) for f in self._pod_feeds]
        changed = False
        failed = 0
        for feed in feeds:
            if self._shutdown.is_set():
                return changed
            fid = feed["id"]
            old = dict(self._pod_cache.get(fid) or {})
            try:
                parsed = podcasts.parse_feed(self._pod_fetch(feed["url"], podcasts.MAX_FEED_BYTES), feed["url"])
                entry = {"title": parsed["title"] or feed.get("title") or "", "art": parsed["art"],
                         "episodes": parsed["episodes"], "fetched": time.time(), "error": ""}
            except (OSError, podcasts.FeedError) as exc:
                failed += 1
                entry = {**old, "error": type(exc).__name__}
            entry["artFile"] = old.get("artFile") if old.get("art") == entry.get("art") else None
            if entry.get("art") and not self._pod_art_ok(fid, entry):
                entry["artFile"] = self._pod_fetch_art(fid, entry["art"])
            with self._pod_lock:
                if self._pod_feed(fid) is None:
                    continue   # removed meanwhile
                if self._pod_cache.get(fid) != entry:
                    self._pod_cache[fid] = entry
                    changed = True
        with self._pod_lock:
            subscribed = {f["id"] for f in self._pod_feeds}
            for fid in list(self._pod_cache):
                if fid not in subscribed:
                    del self._pod_cache[fid]
            self._pod_index()
            keep = {e.get("artFile") for e in self._pod_cache.values() if e.get("artFile")}
        self._pod_prune_art(keep)
        if failed:
            log.write(f"podcasts: {failed} of {len(feeds)} feeds could not be refreshed")
        if changed:
            self._pod_save_cache()
            self._run_js("window.gn && window.gn.refresh()")
        return changed

    def _pod_art_ok(self, fid: str, entry: dict) -> bool:
        name = entry.get("artFile")
        return isinstance(name, str) and name.startswith(fid + ".") and (self._pod_art / name).is_file()

    def _pod_fetch_art(self, fid: str, url: str) -> str | None:
        """Download, check and keep one podcast's picture. Anything missing, 404, too big,
        too slow or not really an image gives None: the page then shows the fallback."""
        try:
            data = self._pod_fetch(url, podcasts.MAX_ART_BYTES, ART_TIMEOUT)
        except OSError:
            return None
        kind = podcasts.image_type(data)
        if kind is None:
            return None
        name = f"{fid}.{kind}"
        try:
            safeio.write_bytes(self._pod_art / name, data)
        except OSError:
            return None
        return name

    def _pod_prune_art(self, keep: set) -> None:
        try:
            for path in self._pod_art.iterdir():
                if path.name not in keep and path.suffix.lower() in (".jpg", ".png", ".gif", ".webp"):
                    path.unlink()
        except OSError:
            pass

    # --- playing ----------------------------------------------------------------------------------

    def _pod_play(self, item_id: str) -> dict:
        eid = item_id.split(":", 1)[1]
        with self._pod_lock:
            found = self._pod_eps.get(eid)
            if found is None:
                return {"message": "That episode is no longer available.", "refresh": True}
            fid, ep = found
            saved = self._pod_progress.get(eid) or {}
            duration = float(saved.get("d") or ep.get("duration") or 0)
            start = 0.0 if saved.get("done") else podcasts.resume_at(saved.get("p") or 0, duration)
            src = self._pod_relay.serve(ep["audio"])
            session = {"id": secrets.token_hex(8), "episode": eid, "feed": fid,
                       "title": ep.get("title") or "Episode", "show": self._pod_show_title(fid)}
            self._pod_session = session
            self._pod_status = {"state": "loading", "position": start, "duration": duration, "seekable": None}
            self._pod_saved_at = time.monotonic()
        log.write("podcasts: episode started")
        return {"podcast": {"session": session["id"], "src": src, "title": session["title"], "show": session["show"],
                            "art": self._pod_art_uri(fid), "position": start, "duration": duration,
                            "volume": self.settings["podcast_volume"]}, "refresh": False}

    def podcast_status(self, status: object) -> dict:
        """The page player's report. Anything not for the current session is ignored."""
        if not isinstance(status, dict):
            return {"ok": False}
        with self._pod_lock:
            session = self._pod_session
            if session is None or status.get("session") != session["id"]:
                return {"ok": False, "stale": True}
            state = status.get("state") if status.get("state") in STATES else "paused"
            try:
                position, duration = float(status.get("position") or 0), float(status.get("duration") or 0)
            except (TypeError, ValueError):
                return {"ok": False}
            if not (math.isfinite(position) and math.isfinite(duration)):
                return {"ok": False}
            position, duration = min(max(0.0, position), 1e6), min(max(0.0, duration), 1e6)
            before = self._pod_status.get("state")
            seekable = status.get("seekable") if isinstance(status.get("seekable"), bool) else self._pod_status.get("seekable")
            self._pod_status = {"state": state, "position": position,
                                "duration": duration or self._pod_status.get("duration") or 0, "seekable": seekable}
            now = time.monotonic()
            due = state in ("paused", "ended") or (state == "playing" and now - self._pod_saved_at >= SAVE_EVERY)
            if due and state != "loading":
                self._pod_saved_at = now
                eid = session["episode"]
                if state == "ended":
                    self._pod_progress[eid] = {"p": 0, "d": self._pod_status["duration"], "t": time.time(), "done": True}
                elif position >= podcasts.MIN_RESUME:
                    self._pod_progress[eid] = {"p": round(position, 1), "d": self._pod_status["duration"],
                                               "t": time.time(), "done": False}
                else:
                    due = False
        if due and state != "loading":
            self._pod_save()
        if state != before:
            if state == "error":
                log.write("podcasts: the episode's audio could not be played")
            elif state == "blocked":
                log.write("podcasts: the web view did not allow audio to start (autoplay policy)")
            if self.menu_open:
                self._menu_js("window.ov && window.ov.reload && window.ov.reload()")
        return {"ok": True}

    def _pod_stop(self) -> None:
        with self._pod_lock:
            session, self._pod_session, self._pod_status = self._pod_session, None, {}
        self._pod_relay.revoke()
        if session is not None:
            self._run_js(f"window.gn && window.gn.podcast('stop', {json.dumps({'session': session['id']})})")

    def _pod_shutdown(self) -> None:
        with self._pod_lock:
            self._pod_session, self._pod_status = None, {}
        self._pod_relay.close()

    # --- Prism --------------------------------------------------------------------------------------

    def _podcast_menu_item(self) -> dict | None:
        with self._pod_lock:
            session, status = self._pod_session, dict(self._pod_status)
        if session is None:
            return None
        return {"id": "podcast", "label": session["title"], "value": session["show"],
                "art": self._pod_art_uri(session["feed"]), "state": status.get("state") or "loading",
                "playing": status.get("state") in ("playing", "loading"),
                "position": int(status.get("position") or 0), "duration": int(status.get("duration") or 0),
                "seekable": status.get("seekable") is not False, "volume": self.settings["podcast_volume"],
                "hint": "Only the podcast: game and Windows volume stay as they are"}

    def _podcast_menu_action(self, arg: str) -> dict:
        if arg not in MENU_ACTIONS:
            return {}
        with self._pod_lock:
            session = self._pod_session
            seekable = self._pod_status.get("seekable")
        if session is None:
            return {"message": "Nothing is playing.", "refresh": True}
        if arg == "stop":
            self._pod_stop()
            return {"refresh": True}
        if arg in ("back", "fwd") and seekable is False:
            return {"message": "This episode can't skip."}
        command: dict = {"session": session["id"]}
        if arg in ("vol-up", "vol-down", "mute"):
            vol = self.settings["podcast_volume"]
            if arg == "mute":
                if vol:
                    self._pod_unmute, vol = vol, 0
                else:
                    vol = self._pod_unmute or 80
            else:
                vol = max(0, min(100, vol + (VOLUME_STEP if arg == "vol-up" else -VOLUME_STEP)))
            with self._state_lock:
                self.settings["podcast_volume"] = vol
            self._save()
            command["volume"] = vol
            self._run_js(f"window.gn && window.gn.podcast('volume', {json.dumps(command)})")
        else:
            if arg != "toggle":
                command["seconds"] = -SKIP_BACK if arg == "back" else SKIP_FORWARD
            self._run_js(f"window.gn && window.gn.podcast({json.dumps('seek' if arg != 'toggle' else 'toggle')}, "
                         f"{json.dumps(command)})")
            if arg == "toggle":
                with self._pod_lock:
                    if self._pod_session is session:
                        playing = self._pod_status.get("state") in ("playing", "loading")
                        self._pod_status["state"] = "paused" if playing else "playing"
        item = self._podcast_menu_item()
        return {"podcast": item} if item else {"refresh": True}
