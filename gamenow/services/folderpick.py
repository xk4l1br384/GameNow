"""The controller folder tree for Scan folder and Add game, and the Game drive setting."""
from __future__ import annotations

import ctypes
import uuid
from pathlib import Path

from .. import folders, log, win


def _logical_drives() -> list[str]:
    """Drive letters Windows reports (GetLogicalDrives); [] off Windows or on failure."""
    if not win.IS_WINDOWS:
        return []
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetLogicalDrives.restype = ctypes.c_uint32
        return folders.letters_from_mask(int(kernel32.GetLogicalDrives()))
    except Exception as exc:   # noqa: BLE001 (no drives is a usable answer)
        log.write(f"folders: drive list unavailable: {type(exc).__name__}")
        return []


def _drive_type(path: str) -> int | None:
    from .. import system
    return system.drive_type(path)


class FolderPickMixin:
    """The page refers to folders by the number this tree gave them, never by path (D-37), and
    every number is looked up and checked again here before it is listed or chosen (D-81)."""

    def _folder_roots(self) -> list[str]:
        """Where the tree starts: each local drive's root on Windows, "/" elsewhere (source runs)."""
        if not win.IS_WINDOWS:
            return ["/"]
        return [d + "\\" for d in folders.local_drives(_logical_drives(), _drive_type)]

    def _game_drives(self) -> list[str]:
        return [d for d in (folders.drive_letter(r) for r in self._folder_roots()) if d]

    def _game_drive_subtitle(self) -> str:
        drive = self.settings.get("game_drive", "")
        if not drive:
            return "Not set"
        return drive if drive in self._game_drives() else f"{drive} (not connected)"

    def _cycle_game_drive(self) -> dict:
        choices = [""] + self._game_drives()
        with self._state_lock:
            current = self.settings.get("game_drive", "")
            index = choices.index(current) if current in choices else 0
            self.settings["game_drive"] = choices[(index + 1) % len(choices)]
            chosen = self.settings["game_drive"]
        self._save()
        if len(choices) == 1:
            return {"message": "No local drives found."}
        return {"message": f"Folder lists open on {chosen}" if chosen else "Folder lists show every drive"}

    # --- the tree ---------------------------------------------------------------------------

    def _ftree_add(self, path: str, name: str, parent: int) -> dict:
        self._ftree_paths.append(path)
        return {"id": len(self._ftree_paths) - 1, "name": name, "parent": parent}

    def _ftree_children(self, folder: str, parent: int) -> tuple[list[dict], bool]:
        names, more = folders.subfolders(Path(folder))
        room = folders.MAX_NODES - len(self._ftree_paths)
        if len(names) > room:
            names, more = names[:max(room, 0)], True
        return [self._ftree_add(str(Path(folder) / n), n, parent) for n in names], more

    def _ftree_path(self, token: str, raw_id: str) -> str | None:
        """The folder a page number stands for, only if it still is a usable local folder."""
        try:
            node = int(raw_id)
        except ValueError:
            return None
        paths = self._ftree_paths
        if not token or token != self._ftree_token or not 0 <= node < len(paths):
            return None
        path = paths[node]
        if not folders.usable_folder(Path(path)):
            return None
        if win.IS_WINDOWS and _drive_type(path) not in folders.LOCAL_DRIVE_TYPES:
            return None
        return path

    def _folder_open(self) -> dict:
        roots = self._folder_roots()
        if not roots:
            return {"refresh": False, "error": "No local drives found."}
        token = uuid.uuid4().hex
        self._ftree_token, self._ftree_paths = token, []
        nodes = [self._ftree_add(r, folders.drive_letter(r) or r, -1) for r in roots]
        drive = self.settings.get("game_drive", "")
        start = next((i for i, r in enumerate(roots) if drive and folders.drive_letter(r) == drive), None)
        scope = [roots[start]] if start is not None else roots
        steps = folders.chain(self.settings.get("game_scan_folder", ""), scope)
        if not steps and start is not None:
            steps = [roots[start]]
        focus = start if start is not None else 0
        if steps:
            # Open the tree down to the last folder scanned (or the game drive), as far as it
            # still exists, and focus that folder.
            node = roots.index(steps[0])
            focus = node
            for i, folder in enumerate(steps):
                if not folders.usable_folder(Path(folder)) or i == len(steps) - 1 and len(steps) > 1:
                    break
                try:
                    children, more = self._ftree_children(folder, node)
                except OSError:
                    break
                nodes[node].update(open=True, loaded=True, more=more)
                nodes.extend(children)
                if i + 1 >= len(steps):
                    break
                want = Path(steps[i + 1]).name.casefold()
                nxt = next((c for c in children if c["name"].casefold() == want), None)
                if nxt is None:
                    break
                node = focus = nxt["id"]
        return {"refresh": False, "folders": {"token": token, "nodes": nodes, "focus": focus}}

    def _folder_action(self, action: str) -> dict:
        if self.safe_mode:
            return {"refresh": False, "error": "Not available in safe mode."}
        with self._ftree_lock:   # one listing at a time; each is bounded (folders.SECONDS)
            return self._folder_step(action)

    def _folder_step(self, action: str) -> dict:
        if action == "folders-open":
            return self._folder_open()
        verb, _, rest = action.partition(":")
        token, _, raw_id = rest.partition(":")
        path = self._ftree_path(token, raw_id)
        if path is None:
            return {"refresh": False, "error": "That folder is no longer available. Open the list again."}
        if verb == "folders-pick":
            return {"refresh": False, "path": path}
        if verb == "folders-list":
            if len(self._ftree_paths) >= folders.MAX_NODES:
                return {"refresh": False, "error": "Too many folders open. Close the list and open it again."}
            try:
                children, more = self._ftree_children(path, int(raw_id))
            except OSError:
                return {"refresh": False, "error": "This folder can't be opened."}
            return {"refresh": False, "folders": {"token": token, "parent": int(raw_id),
                                                  "nodes": children, "more": more}}
        return {"refresh": False}
