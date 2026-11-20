"""Fullscreen tile UI. Controller (XInput / Steam Input), keyboard and mouse."""
from __future__ import annotations

import queue
import sys
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

from . import config, icons, launcher, nav, win

BG = "#0e141b"
FG = "#ffffff"
MUTED = "#8a96a3"
ITEM_BG = "#2a3440"
TILE_W, TILE_H, GAP = 240, 220, 28
ICON_SIZE = 128
TITLE_H = 90
HINT = "A / Enter: launch     Y / Delete: remove     D-pad or arrows: move"

FAST_MS = 16    # controller polling while visible
SLOW_MS = 250   # watching for the game to exit while hidden


@dataclass
class Item:
    label: str
    color: str
    action: str  # "launch", "add", "startup", "exit"
    tile: config.Tile | None = None


class App:
    def __init__(self, root: tk.Tk, tiles: list[config.Tile]) -> None:
        self.root = root
        self.tiles = tiles
        self.sel = 0
        self.hidden = False
        self.watch: launcher.RunWatch | None = None
        self.controller = win.Controller()
        self.startup_on = win.startup_enabled()
        self.prev_buttons = 0
        self.stick_held = False
        self.stick_next = 0.0
        self.photos: dict[str, tk.PhotoImage] = {}
        self.rects: list[tuple[int, int, int, int]] = []
        self.icon_jobs: queue.Queue[config.Tile] = queue.Queue()
        self.icon_done: queue.Queue[str] = queue.Queue()
        self.icon_attempted: set[str] = set()

        root.title("GameNow")
        root.configure(bg=BG)
        root.attributes("-fullscreen", True)
        root.attributes("-topmost", True)
        self.canvas = tk.Canvas(root, bg=BG, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        for key, dx, dy in (("<Left>", -1, 0), ("<Right>", 1, 0), ("<Up>", 0, -1), ("<Down>", 0, 1)):
            root.bind(key, lambda e, dx=dx, dy=dy: self.step(dx, dy))
        root.bind("<Return>", lambda e: self.activate())
        root.bind("<Delete>", lambda e: self.remove_selected())
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<Button-1>", self.on_click)

        threading.Thread(target=self._icon_worker, daemon=True).start()
        for tile in self.tiles:
            self.queue_icon(tile)

        self.redraw()
        root.after(FAST_MS, self.tick)

    # --- items and layout ----------------------------------------------------------------

    def items(self) -> list[Item]:
        out = [Item(t.name, t.color, "launch", t) for t in self.tiles]
        out.append(Item("Add game", ITEM_BG, "add"))
        out.append(Item(f"Start with Windows: {'On' if self.startup_on else 'Off'}", ITEM_BG, "startup"))
        out.append(Item("Exit GameNow", ITEM_BG, "exit"))
        return out

    def columns(self) -> int:
        return max(1, (self.canvas.winfo_width() - GAP) // (TILE_W + GAP))

    def redraw(self) -> None:
        c = self.canvas
        c.delete("all")
        items = self.items()
        self.sel = min(self.sel, len(items) - 1)
        width = c.winfo_width()
        cols = self.columns()
        self.rects = []

        c.create_text(GAP, GAP + 10, text="GameNow", anchor="nw", fill=FG,
                      font=("Segoe UI", 28, "bold"))
        c.create_text(width - GAP, GAP + 22, text=HINT, anchor="ne", fill=MUTED,
                      font=("Segoe UI", 11))

        grid_w = cols * TILE_W + (cols - 1) * GAP
        x0 = max(GAP, (width - grid_w) // 2)
        for i, item in enumerate(items):
            col, row = i % cols, i // cols
            x = x0 + col * (TILE_W + GAP)
            y = TITLE_H + GAP + row * (TILE_H + GAP)
            self.rects.append((x, y, x + TILE_W, y + TILE_H))

            c.create_rectangle(x, y, x + TILE_W, y + TILE_H, fill=item.color, outline="")
            if i == self.sel:
                c.create_rectangle(x - 4, y - 4, x + TILE_W + 4, y + TILE_H + 4,
                                   outline=FG, width=4)

            cx = x + TILE_W // 2
            photo = self._photo_for(item.tile) if item.tile else None
            if photo is not None:
                c.create_image(cx, y + 16 + ICON_SIZE // 2, image=photo)
            elif item.tile:
                initials = "".join(w[0] for w in item.tile.name.split()[:2]).upper() or "?"
                c.create_text(cx, y + 16 + ICON_SIZE // 2, text=initials, fill=FG,
                              font=("Segoe UI", 40, "bold"))
            else:
                glyph = {"add": "+", "startup": "⏻", "exit": "×"}[item.action]
                c.create_text(cx, y + 16 + ICON_SIZE // 2, text=glyph, fill=FG,
                              font=("Segoe UI", 56, "bold"))

            c.create_text(cx, y + TILE_H - 26, text=item.label, fill=FG, width=TILE_W - 20,
                          font=("Segoe UI", 14, "bold"), justify="center")

    def _photo_for(self, tile: config.Tile) -> tk.PhotoImage | None:
        if tile.id in self.photos:
            return self.photos[tile.id]
        path = icons.icon_path(tile)
        if not path.exists():
            return None
        try:
            photo = tk.PhotoImage(file=str(path))
        except tk.TclError:
            return None
        self.photos[tile.id] = photo
        return photo

    # --- main loop -----------------------------------------------------------------------

    def tick(self) -> None:
        now = time.monotonic()
        delay = FAST_MS
        if self.hidden:
            if self.watch is not None and self.watch.poll():
                self.restore()
            delay = SLOW_MS
        else:
            self.poll_controller(now)
        self.drain_icons()
        self.root.after(delay, self.tick)

    def poll_controller(self, now: float) -> None:
        pad = self.controller.read()
        if pad is None:
            self.prev_buttons = 0
            self.stick_held = False
            return

        pressed = pad.buttons & ~self.prev_buttons
        self.prev_buttons = pad.buttons

        if pressed & win.BUTTON["left"]:
            self.step(-1, 0)
        elif pressed & win.BUTTON["right"]:
            self.step(1, 0)
        elif pressed & win.BUTTON["up"]:
            self.step(0, -1)
        elif pressed & win.BUTTON["down"]:
            self.step(0, 1)
        elif pressed & win.BUTTON["a"]:
            self.activate()
        elif pressed & win.BUTTON["y"]:
            self.remove_selected()
        else:
            self._poll_stick(pad, now)

    def _poll_stick(self, pad: win.Pad, now: float) -> None:
        if max(abs(pad.lx), abs(pad.ly)) < 0.6:
            self.stick_held = False
            return
        if self.stick_held and now < self.stick_next:
            return
        self.stick_next = now + (0.2 if self.stick_held else 0.4)
        self.stick_held = True
        if abs(pad.lx) >= abs(pad.ly):
            self.step(1 if pad.lx > 0 else -1, 0)
        else:
            self.step(0, -1 if pad.ly > 0 else 1)  # stick up means row up (screen y grows down)

    # --- actions -------------------------------------------------------------------------

    def step(self, dx: int, dy: int) -> None:
        if self.hidden:
            return
        self.sel = nav.move(self.sel, len(self.items()), self.columns(), dx, dy)
        self.redraw()

    def on_click(self, event: tk.Event) -> None:
        for i, (x0, y0, x1, y1) in enumerate(self.rects):
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                self.sel = i
                self.activate()
                return

    def activate(self) -> None:
        if self.hidden:
            return
        item = self.items()[self.sel]
        if item.tile is not None:
            self.launch(item.tile)
        elif item.action == "add":
            self.add_game()
        elif item.action == "startup":
            self.toggle_startup()
        elif item.action == "exit":
            self.root.destroy()

    def launch(self, tile: config.Tile) -> None:
        try:
            is_running, timeout = launcher.launch(tile)
        except (OSError, ValueError) as exc:
            messagebox.showerror("GameNow", f"Could not start {tile.name}:\n{exc}", parent=self.root)
            return
        self.watch = launcher.RunWatch(is_running, timeout)
        self.hide()

    def hide(self) -> None:
        self.hidden = True
        self.root.withdraw()

    def restore(self) -> None:
        self.hidden = False
        self.watch = None
        self.root.deiconify()
        self.root.attributes("-fullscreen", True)
        self.root.attributes("-topmost", True)
        self.root.lift()
        self.root.focus_force()
        self.redraw()

    def add_game(self) -> None:
        steam = messagebox.askyesno(
            "Add game",
            "Add a Steam game by App ID?\n\nYes = Steam game (App ID or Steam link)\n"
            "No = program (.exe) on this PC",
            parent=self.root,
        )
        if steam:
            raw = simpledialog.askstring("Add Steam game", "Steam App ID or link (e.g. 1245620):",
                                         parent=self.root)
            if not raw:
                return
            appid = config.parse_appid(raw)
            if not appid:
                messagebox.showerror("GameNow", "That doesn't look like a Steam App ID.", parent=self.root)
                return
            name = simpledialog.askstring("Name", "Tile name:", initialvalue=f"Steam {appid}",
                                          parent=self.root) or f"Steam {appid}"
            tile = config.Tile(config.STEAM, name.strip(), appid, self._next_color())
        else:
            path = filedialog.askopenfilename(
                parent=self.root, title="Choose a game (.exe)",
                filetypes=[("Programs", "*.exe"), ("All files", "*.*")])
            if not path:
                return
            default = Path(path).stem
            name = simpledialog.askstring("Name", "Tile name:", initialvalue=default,
                                          parent=self.root) or default
            tile = config.Tile(config.PROGRAM, name.strip(), path, self._next_color())

        self.tiles.append(tile)
        self._save()
        self.queue_icon(tile)
        self.redraw()

    def remove_selected(self) -> None:
        if self.hidden:
            return
        item = self.items()[self.sel]
        if item.tile is None:
            return
        if not messagebox.askyesno("Remove", f"Remove '{item.tile.name}' from GameNow?\n"
                                   "(The game itself is not deleted.)", parent=self.root):
            return
        self.tiles.remove(item.tile)
        self.photos.pop(item.tile.id, None)
        icons.remove(item.tile)
        self._save()
        self.redraw()

    def toggle_startup(self) -> None:
        new_state = not self.startup_on
        try:
            win.set_startup(new_state, startup_command())
        except OSError as exc:
            messagebox.showerror("GameNow", f"Could not change startup setting:\n{exc}", parent=self.root)
            return
        self.startup_on = new_state
        self.redraw()

    def _next_color(self) -> str:
        return config.PALETTE[len(self.tiles) % len(config.PALETTE)]

    def _save(self) -> None:
        try:
            config.save(self.tiles)
        except OSError as exc:
            messagebox.showerror("GameNow", f"Could not save settings:\n{exc}", parent=self.root)

    # --- icons (built on a worker thread; PowerShell takes a moment) ---------------------

    def queue_icon(self, tile: config.Tile) -> None:
        if tile.id in self.icon_attempted or icons.icon_path(tile).exists():
            return
        self.icon_attempted.add(tile.id)
        self.icon_jobs.put(tile)

    def _icon_worker(self) -> None:
        while True:
            tile = self.icon_jobs.get()
            try:
                icons.build(tile)
            except Exception:  # never let one bad icon kill the worker
                pass
            self.icon_done.put(tile.id)

    def drain_icons(self) -> None:
        changed = False
        while True:
            try:
                tile_id = self.icon_done.get_nowait()
            except queue.Empty:
                break
            self.photos.pop(tile_id, None)
            changed = True
        if changed:
            self.redraw()


def startup_command() -> str:
    """Command Windows runs at sign-in. Frozen builds run the exe; otherwise pythonw on GameNow.pyw."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    interpreter = pythonw if pythonw.exists() else exe
    script = Path(__file__).resolve().parent.parent / "GameNow.pyw"
    return f'"{interpreter}" "{script}"'


def main() -> None:
    win.set_dpi_aware()
    root = tk.Tk()
    App(root, config.load())
    root.mainloop()
