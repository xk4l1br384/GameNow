"""Home layouts (D-85): the Settings switch, and the few things a page layout needs from Python.

The page draws every layout; Python only keeps the choice, tells the input loop when the page
wants the analog stick and the Start button for itself, and reads a tile's own cover picture
when the page cannot read its pixels directly (a file:// image on a file:// page can be
"tainted" for the canvas, depending on the WebView2 build)."""
from __future__ import annotations

import base64
from pathlib import Path
from urllib.parse import unquote, urlparse

from .. import config, layouts, log

COVER_SAMPLE_MAX = 4 * 1024 * 1024   # bytes; covers are a few hundred KB
COVER_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def file_from_uri(uri: str | None) -> Path | None:
    """The local file behind a file:// URL this code made (query string ignored)."""
    if not uri or not uri.startswith("file:"):
        return None
    parsed = urlparse(uri)
    path = unquote(parsed.path)
    if len(path) >= 3 and path[0] == "/" and path[2] == ":":   # /C:/... on Windows
        path = path[1:]
    if parsed.netloc:                                          # \\server\share
        path = f"//{parsed.netloc}{path}"
    return Path(path)


class LayoutMixin:
    """The Layout setting and Orbit's helpers. Reached through action ids (D-37: the page
    sends a tile id, never a path)."""

    _layout_input = False   # the page reads the analog stick and Start itself

    def _layout_action(self, action: str) -> dict:
        if action == "layout":
            with self._state_lock:
                self.settings["layout"] = layouts.next_layout(self.settings.get("layout"))
                chosen = self.settings["layout"]
            self._save()
            log.write(f"layout: {chosen}")
            return {"message": f"Layout: {layouts.label(chosen)}"}
        if action in ("layout-input:on", "layout-input:off"):
            self._layout_input = action.endswith(":on")
            return {"refresh": False}
        if action.startswith("cover-sample:"):
            return {"refresh": False, "cover": self._layout_cover(action.removeprefix("cover-sample:"))}
        return {"refresh": False}

    def _running_id(self) -> str | None:
        """The game GameNow launched and has seen running, if it is still watching it."""
        watch, tile = getattr(self, "watch", None), getattr(self, "active_tile", None)
        if watch is None or tile is None or not getattr(watch, "seen", False):
            return None
        return tile.id

    def _layout_cover_path(self, tile: config.Tile) -> Path | None:
        if tile.kind == config.STEAM and not self._art_uri(tile, "grid"):
            path = file_from_uri(self._steam_art(tile, "portrait"))
            if path is not None:
                return path
        return file_from_uri(self._art_uri(tile, "grid"))

    def _layout_cover(self, tile_id: str) -> str | None:
        """A tile's own cover as a data URI, so the page can read its colour. Only the cover of
        a tile that exists, only a picture file, only up to COVER_SAMPLE_MAX."""
        tile = self._tile(tile_id)
        if tile is None:
            return None
        path = self._layout_cover_path(tile)
        if path is None:
            return None
        kind = COVER_TYPES.get(path.suffix.lower())
        try:
            if kind is None or not path.is_file() or path.stat().st_size > COVER_SAMPLE_MAX:
                return None
            data = path.read_bytes()
        except OSError:
            return None
        return f"data:{kind};base64,{base64.b64encode(data).decode('ascii')}"
