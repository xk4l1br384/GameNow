"""The objects pywebview exposes to each page. They only forward to `Api`."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..api import Api


class PageApi:
    """The only methods the launcher page can call (pywebview exposes every public attribute
    of the js_api object, recursively, so Api itself is never handed to pywebview)."""

    def __init__(self, api: Api) -> None:
        self._api = api

    def state(self) -> dict:
        return self._api.state()

    def steam_catalog_status(self) -> dict:
        return self._api.steam_catalog_status()

    def steam_catalog_connect(self, account: str, key: str) -> dict:
        return self._api.steam_catalog_connect(account, key)

    def steam_setup_start(self) -> dict:
        return self._api.steam_setup_start()

    def steam_setup_status(self, url: str) -> dict:
        return self._api.steam_setup_status(url)

    def steam_setup_cancel(self, url: str) -> dict:
        return self._api.steam_setup_cancel(url)

    def steam_catalog_refresh(self, automatic: bool = False) -> dict:
        return self._api.steam_catalog_refresh(automatic is True)

    def steam_catalog_disconnect(self) -> dict:
        return self._api.steam_catalog_disconnect()

    def steam_catalog_games(self) -> dict:
        return self._api.steam_catalog_games()

    def steam_install(self, appid: str) -> dict:
        return self._api.steam_install(appid)

    def steam_install_play(self, appid: str) -> dict:
        return self._api.steam_install_play(appid)

    def steam_downloads_open(self) -> dict:
        return self._api.steam_downloads_open()

    def menu_state(self) -> dict:
        return self._api.menu_state() if self._api.menu_open and self._api._inline_menu else {}

    def menu_action(self, action: str, arg: str = "") -> dict:
        if not self._api.menu_open or not self._api._inline_menu:
            return {}
        return self._api.menu_action(str(action), str(arg or ""))

    def activate(self, item_id: str) -> dict:
        return self._api.activate(item_id)

    def add_tile(self, kind: str, target: str, name: str, args: str = "") -> dict:
        return self._api.add_tile(kind, target, name, str(args or ""))

    def pick_exe(self) -> str:
        return self._api.pick_exe()

    def programs(self) -> dict:
        return self._api.programs()

    def icons(self, refs: list) -> dict:
        return self._api.icons([str(r) for r in (refs or [])][:2000])

    def scan_games(self) -> dict:
        return self._api.scan_games()

    def scan_folder(self, folder: str) -> dict:
        return self._api.scan_folder(str(folder))

    def import_folder_games(self, keys: list, token: str) -> dict:
        return self._api.import_folder_games([str(k) for k in (keys or [])][:500], str(token))

    def import_games(self, keys: list) -> dict:
        return self._api.import_games([str(k) for k in (keys or [])][:2000])

    def remove(self, tile_id: str) -> dict:
        return self._api.remove(tile_id)

    def move(self, tile_id: str, delta: int, neighbor_id: str | None = None) -> dict:
        return self._api.move(tile_id, delta, neighbor_id)

    def item_action(self, item_id: str, action: str) -> dict:
        return self._api.item_action(str(item_id), str(action))

    def rename_item(self, item_id: str, name: str) -> dict:
        return self._api.rename_item(str(item_id), name if isinstance(name, str) else "")

    def set_griddb_key(self, key: str) -> dict:
        return self._api.set_griddb_key(key)

    def status(self) -> dict:
        return self._api.status()

    def profile_add(self, name: str) -> dict:
        return self._api.profile_add(name)

    def podcast_status(self, status: dict) -> dict:
        return self._api.podcast_status(status)

    def wifi_networks(self) -> dict:
        return self._api.wifi_networks()

    def wifi_connect(self, ssid: str, auth: str, password: str = "") -> dict:
        return self._api.wifi_connect(ssid, auth, password)


class MenuApi:
    """The only methods the quick menu page can call."""

    def __init__(self, api: Api) -> None:
        self._api = api

    def state(self) -> dict:
        return self._api.menu_state()

    def action(self, action: str, arg: str = "") -> dict:
        return self._api.menu_action(str(action), str(arg or ""))
