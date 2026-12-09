"""Play time and the Stats screen."""
from __future__ import annotations


from .. import (
    config,
    log,
    stats,
)


class PlayTimeMixin:
    """Play time: recording sessions, totals (GameNow's or Steam's) and the Stats screen."""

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
