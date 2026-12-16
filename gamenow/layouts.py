"""Settings → Layout: which home screen Obsidian draws (D-85).

Pure logic with no Windows calls, so it is tested anywhere. "classic" is the tabbed Home that
Obsidian has always had and stays the default. Every other layout is drawn by the page: a
module in `web/` registers itself with `GN_LAYOUTS` (web/layouts.js) under the same id and
names the sections it draws. Python only keeps, checks and cycles the choice.

Adding a layout:
1. add its id to LAYOUTS and a short name to LABELS (the order is the order A cycles through);
2. add its page module (`web/<id>.js`, `web/<id>.css`) and list both in index.html, preview.html
   and the self-test file list in web_app.py;
3. register it in that module with `GN_LAYOUTS.register({ id, sections, ... })`.
"""
from __future__ import annotations

LAYOUTS = ("classic", "orbit", "spines")
DEFAULT = "classic"
LABELS = {
    "classic": "Classic",
    "orbit": "Orbit",
    "spines": "Spines",
}
DESCRIPTIONS = {
    "classic": "Home as rows of tiles, with the section tabs across the top.",
    "orbit": "Home as one round field of your games: the middle is what you played last. "
             "The left stick sweeps a lens across it, LB and RB rearrange it, Start opens the dial.",
    "spines": "Home as one shelf of spines: Playing, Recent, A to Z, Apps, Utilities and Settings. "
              "Left and right move along it, LB and RB jump a section, Y jumps to a letter.",
}


def valid(value) -> bool:
    return isinstance(value, str) and value in LAYOUTS


def layout_from(value) -> str:
    """A stored value, or the default when it is unknown (an older or newer build's layout)."""
    return value if valid(value) else DEFAULT


def next_layout(current) -> str:
    """The layout after `current`, round the list."""
    index = LAYOUTS.index(layout_from(current))
    return LAYOUTS[(index + 1) % len(LAYOUTS)]


def label(value) -> str:
    return LABELS[layout_from(value)]
