"""Windows 98-style fullscreen launcher. Controller (XInput / Steam Input), keyboard and mouse."""
from __future__ import annotations

import queue
import sys
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

from . import config, hotkey, icons, launcher, nav, steam_library, win

# Windows 98 palette
TEAL = "#008080"
GREY = "#c0c0c0"
LIGHT = "#dfdfdf"
WHITE = "#ffffff"
DARK = "#808080"
BLACK = "#000000"
NAVY = "#000080"
FONT = "Microsoft Sans Serif"

SIZES = {
    "large": {"tile_w": 200, "tile_h": 190, "icon": 128, "subsample": 1, "label_size": 10},
    "small": {"tile_w": 130, "tile_h": 120, "icon": 64, "subsample": 2, "label_size": 9},
}
GAP = 16
WINDOW_MARGIN = 16
TITLE_H = 24
TASKBAR_H = 40

FAST_MS = 16    # controller polling while visible
SLOW_MS = 250   # watching for the game to exit while hidden


@dataclass
class Item:
    label: str
    action: str  # "launch", "import", "add", "size", "startup", "exit"
    tile: config.Tile | None = None


def bevel(c: tk.Canvas, x0: int, y0: int, x1: int, y1: int, raised: bool = True, fill: str = GREY) -> None:
    """Win98 two-pixel bevel. raised=False gives the sunken look used for selected items."""
    c.create_rectangle(x0 + 2, y0 + 2, x1 - 2, y1 - 2, fill=fill, outline="")
    if raised:
        tl_outer, tl_inner, br_inner, br_outer = WHITE, LIGHT, DARK, BLACK
    else:
        tl_outer, tl_inner, br_inner, br_outer = DARK, BLACK, LIGHT, WHITE
    c.create_line(x0, y0, x1, y0, fill=tl_outer)
    c.create_line(x0, y0, x0, y1, fill=tl_outer)
    c.create_line(x0 + 1, y0 + 1, x1 - 1, y0 + 1, fill=tl_inner)
    c.create_line(x0 + 1, y0 + 1, x0 + 1, y1 - 1, fill=tl_inner)
    c.create_line(x0, y1, x1, y1, fill=br_outer)
    c.create_line(x1, y0, x1, y1, fill=br_outer)
    c.create_line(x0 + 1, y1 - 1, x1 - 1, y1 - 1, fill=br_inner)
    c.create_line(x1 - 1, y0 + 1, x1 - 1, y1 - 1, fill=br_inner)


class App:
    def __init__(self, root: tk.Tk, tiles: list[config.Tile], settings: dict) -> None:
        self.root = root
        self.tiles = tiles
        self.settings = settings
        self.sel = 0
        self.scroll_row = 0
        self.hidden = False
        self.watch: launcher.RunWatch | None = None
        self.controller = win.Controller()
        self.recall = hotkey.RecallHotkey()
        self.startup_on = win.startup_enabled()
        self.prev_buttons = 0
        self.stick_held = False
        self.stick_next = 0.0
        self.photos: dict[tuple[str, str], tk.PhotoImage] = {}
        self.hit_boxes: list[tuple[int, int, int, int, int]] = []
        self.icon_jobs: queue.Queue[config.Tile] = queue.Queue()
        self.icon_done: queue.Queue[str] = queue.Queue()
        self.icon_attempted: set[str] = set()
        self._clock = ""
        self._hotkey_shown = False

        root.title("GameNow")
        root.configure(bg=TEAL)
        root.attributes("-fullscreen", True)
        root.attributes("-topmost", True)
        self.canvas = tk.Canvas(root, bg=TEAL, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        for key, dx, dy in (("<Left>", -1, 0), ("<Right>", 1, 0), ("<Up>", 0, -1), ("<Down>", 0, 1)):
            root.bind(key, lambda e, dx=dx, dy=dy: self.step(dx, dy))
        root.bind("<Control-Left>", lambda e: self.move_tile(-1))
        root.bind("<Control-Right>", lambda e: self.move_tile(1))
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
        out = [Item(t.name, "launch", t) for t in self.tiles]
        out.append(Item("Import Steam games", "import"))
        out.append(Item("Add game", "add"))
        out.append(Item(f"Tile size: {self.settings['tile_size'].title()}", "size"))
        out.append(Item(f"Start with Windows: {'On' if self.startup_on else 'Off'}", "startup"))
        out.append(Item("Exit GameNow", "exit"))
        return out

    def redraw(self) -> None:
        c = self.canvas
        c.delete("all")
        width, height = c.winfo_width(), c.winfo_height()
        if width < 50 or height < 50:
            return
        items = self.items()
        self.sel = min(self.sel, len(items) - 1)
        self.hit_boxes = []
        self._hotkey_shown = self.recall.registered
        self._clock = time.strftime("%H:%M")

        c.create_rectangle(0, 0, width, height, fill=TEAL, outline="")

        # Application window
        wx0, wy0 = WINDOW_MARGIN, WINDOW_MARGIN
        wx1, wy1 = width - WINDOW_MARGIN, height - TASKBAR_H - WINDOW_MARGIN
        bevel(c, wx0, wy0, wx1, wy1, raised=True)
        tb = (wx0 + 3, wy0 + 3, wx1 - 3, wy0 + 3 + TITLE_H)
        c.create_rectangle(*tb, fill=NAVY, outline="")
        c.create_text(tb[0] + 8, (tb[1] + tb[3]) // 2, text="GameNow", anchor="w", fill=WHITE,
                      font=(FONT, 10, "bold"))

        body_x0, body_y0 = wx0 + 12, tb[3] + 12
        body_x1, body_y1 = wx1 - 12, wy1 - 12
        size = SIZES[self.settings["tile_size"]]
        tw, th = size["tile_w"], size["tile_h"]
        cols = max(1, (body_x1 - body_x0 + GAP) // (tw + GAP))
        grid_w = cols * tw + (cols - 1) * GAP
        left = body_x0 + max(0, (body_x1 - body_x0 - grid_w) // 2)
        row_h = th + GAP
        view_h = body_y1 - body_y0
        visible_rows = max(1, (view_h + GAP) // row_h)

        # Keep the selected row on screen (scroll by whole rows).
        sel_row = self.sel // cols
        if sel_row < self.scroll_row:
            self.scroll_row = sel_row
        elif sel_row >= self.scroll_row + visible_rows:
            self.scroll_row = sel_row - visible_rows + 1

        for i, item in enumerate(items):
            row, col = divmod(i, cols)
            if row < self.scroll_row or row >= self.scroll_row + visible_rows:
                continue
            x = left + col * (tw + GAP)
            y = body_y0 + (row - self.scroll_row) * row_h
            self._draw_tile(item, i == self.sel, x, y, tw, th, size)
            self.hit_boxes.append((i, x, y, x + tw, y + th))

        self._draw_taskbar(width, height)

    def _draw_tile(self, item: Item, selected: bool, x: int, y: int, tw: int, th: int, size: dict) -> None:
        c = self.canvas
        bevel(c, x, y, x + tw, y + th, raised=not selected)
        off = 1 if selected else 0  # sunken items look pressed in by one pixel
        cx = x + tw // 2
        icon = size["icon"]
        icon_cy = y + 12 + icon // 2 + off

        photo = self._photo_for(item.tile, size) if item.tile else None
        if photo is not None:
            c.create_image(cx, icon_cy, image=photo)
        elif item.tile is not None:
            half = icon // 2
            c.create_rectangle(cx - half, icon_cy - half, cx + half, icon_cy + half,
                               fill=item.tile.color, outline=BLACK)
            initials = "".join(w[0] for w in item.tile.name.split()[:2]).upper() or "?"
            c.create_text(cx, icon_cy, text=initials, fill=WHITE,
                          font=(FONT, max(14, icon // 3), "bold"))
        else:
            glyph = {"import": "S", "add": "+", "size": "Aa", "startup": "ON", "exit": "X"}[item.action]
            c.create_text(cx, icon_cy, text=glyph, fill=BLACK,
                          font=(FONT, max(18, icon // 3), "bold"))

        label_cy = y + th - (24 if size["icon"] > 64 else 18) + off
        band = 15 if size["icon"] > 64 else 13
        if selected:
            c.create_rectangle(x + 8, label_cy - band, x + tw - 8, label_cy + band, fill=NAVY, outline="")
            color = WHITE
        else:
            color = BLACK
        c.create_text(cx, label_cy, text=item.label, fill=color, width=tw - 20, justify="center",
                      font=(FONT, size["label_size"], "bold"))
        if selected:
            c.create_rectangle(x + 10, label_cy - band + 2, x + tw - 10, label_cy + band - 2,
                               outline=WHITE, dash=(1, 1))

    def _draw_taskbar(self, width: int, height: int) -> None:
        c = self.canvas
        ty0 = height - TASKBAR_H
        c.create_rectangle(0, ty0, width, height, fill=GREY, outline="")
        c.create_line(0, ty0, width, ty0, fill=WHITE)
        mid = ty0 + TASKBAR_H // 2
        bevel(c, 6, ty0 + 5, 190, height - 5, raised=False)
        c.create_text(98, mid, text="GameNow", font=(FONT, 9, "bold"))

        hint = "A: launch    Y: remove    LB/RB: move    Left stick / D-pad: browse"
        if self._hotkey_shown:
            hint += "    " + hotkey.RECALL_LABEL
        c.create_text(204, mid, text=hint, anchor="w", font=(FONT, 9))

        bevel(c, width - 92, ty0 + 5, width - 6, height - 5, raised=False)
        c.create_text(width - 49, mid, text=self._clock, font=(FONT, 9))

    def _photo_for(self, tile: config.Tile, size: dict) -> tk.PhotoImage | None:
        key = (tile.id, self.settings["tile_size"])
        if key in self.photos:
            return self.photos[key]
        path = icons.icon_path(tile)
        if not path.exists():
            return None
        try:
            photo = tk.PhotoImage(file=str(path))
            if size["subsample"] > 1:
                photo = photo.subsample(size["subsample"])
        except tk.TclError:
            return None
        self.photos[key] = photo
        return photo

    # --- main loop -----------------------------------------------------------------------

    def tick(self) -> None:
        now = time.monotonic()
        if self.recall.consume() and self.hidden:
            self.restore()
        delay = FAST_MS
        if self.hidden:
            if self.watch is not None and self.watch.poll():
                self.restore()
            delay = SLOW_MS
        else:
            self.poll_controller(now)
            if time.strftime("%H:%M") != self._clock or self.recall.registered != self._hotkey_shown:
                self.redraw()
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
        elif pressed & win.BUTTON["lb"]:
            self.move_tile(-1)
        elif pressed & win.BUTTON["rb"]:
            self.move_tile(1)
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
        cols = self._columns()
        self.sel = nav.move(self.sel, len(self.items()), cols, dx, dy)
        self.redraw()

    def _columns(self) -> int:
        size = SIZES[self.settings["tile_size"]]
        body_w = self.canvas.winfo_width() - 2 * (WINDOW_MARGIN + 12)
        return max(1, (body_w + GAP) // (size["tile_w"] + GAP))

    def move_tile(self, delta: int) -> None:
        """Swap the selected tile with its neighbour (only real game tiles move)."""
        if self.hidden or self.sel >= len(self.tiles):
            return
        target = self.sel + delta
        if 0 <= target < len(self.tiles):
            self.tiles[self.sel], self.tiles[target] = self.tiles[target], self.tiles[self.sel]
            self.sel = target
            self._save()
            self.redraw()

    def on_click(self, event: tk.Event) -> None:
        for i, x0, y0, x1, y1 in self.hit_boxes:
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
        elif item.action == "import":
            self.import_steam()
        elif item.action == "add":
            self.add_game()
        elif item.action == "size":
            self.toggle_size()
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

    def toggle_size(self) -> None:
        self.settings["tile_size"] = "small" if self.settings["tile_size"] == "large" else "large"
        self._save()
        self.redraw()

    def import_steam(self) -> None:
        steam_root = win.steam_path()
        if steam_root is None:
            messagebox.showerror("GameNow", "Steam was not found on this PC.", parent=self.root)
            return
        games = steam_library.installed_games(steam_root)
        known = {t.target for t in self.tiles if t.kind == config.STEAM}
        added = []
        for appid, name in games:
            if appid in known:
                continue
            tile = config.Tile(config.STEAM, name, appid, self._next_color())
            self.tiles.append(tile)
            added.append(tile)
            known.add(appid)
        if added:
            self._save()
            for tile in added:
                self.queue_icon(tile)
        self.redraw()
        messagebox.showinfo("Import Steam games",
                            f"Found {len(games)} installed game(s). Added {len(added)} new.",
                            parent=self.root)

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
        self.photos = {k: v for k, v in self.photos.items() if k[0] != item.tile.id}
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
            config.save(self.tiles, settings=self.settings)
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
            self.photos = {k: v for k, v in self.photos.items() if k[0] != tile_id}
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
    App(root, config.load(), config.load_settings())
    root.mainloop()
