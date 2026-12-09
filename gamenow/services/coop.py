"""Couch co-op."""
from __future__ import annotations


from .. import (
    config,
    log,
    steamstore,
)


class CoopMixin:
    """Couch co-op: which games support it (Steam store or the player's choice), controllers connected."""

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
