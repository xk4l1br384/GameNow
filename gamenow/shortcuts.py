"""Start-menu shortcuts, so programs can be added with a controller instead of a file dialog.

Windows shortcuts (.lnk) are read with a small parser for the Shell Link format
([MS-SHLLINK]); nothing is executed and no COM is used, so this also runs in tests.
"""
from __future__ import annotations

import ntpath
import os
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

# LinkFlags
HAS_ID_LIST = 0x01
HAS_LINK_INFO = 0x02
HAS_NAME = 0x04
HAS_RELATIVE_PATH = 0x08
HAS_WORKING_DIR = 0x10
HAS_ARGUMENTS = 0x20
HAS_ICON_LOCATION = 0x40
IS_UNICODE = 0x80
HAS_EXP_STRING = 0x200

ENVIRONMENT_BLOCK = 0xA0000001
HEADER_SIZE = 0x4C
LINK_CLSID = bytes.fromhex("0114020000000000c000000000000046")

# Start-menu entries that are not something you would want on a TV.
SKIP_WORDS = ("uninstall", "unins", "readme", "read me", "release notes", "license",
              "documentation", "manual", "help", "website", "support", "changelog",
              "setup", "installer", "repair", "safe mode")


@dataclass(frozen=True)
class Link:
    target: str = ""        # resolved path (environment variables expanded)
    arguments: str = ""
    working_dir: str = ""
    name: str = ""          # the shortcut's comment/description, if any
    icon: str = ""


@dataclass(frozen=True)
class Program:
    name: str     # the shortcut's file name, as the Start menu shows it
    target: str   # the .exe it starts
    args: str     # command-line arguments, often empty
    folder: str   # Start-menu folder it is in ('' at the top level)


class LinkError(ValueError):
    pass


def parse(data: bytes) -> Link:
    """Read a .lnk file's target, arguments and working folder. Raises LinkError if the
    data is not a shell link."""
    if len(data) < HEADER_SIZE or struct.unpack_from("<I", data, 0)[0] != HEADER_SIZE \
            or data[4:20] != LINK_CLSID:
        raise LinkError("not a shell link")
    flags = struct.unpack_from("<I", data, 20)[0]
    pos = HEADER_SIZE
    try:
        if flags & HAS_ID_LIST:
            pos += 2 + struct.unpack_from("<H", data, pos)[0]
        local_path = ""
        if flags & HAS_LINK_INFO:
            local_path = _link_info_path(data, pos)
            pos += struct.unpack_from("<I", data, pos)[0]
        unicode = bool(flags & IS_UNICODE)
        strings = {}
        for flag, key in ((HAS_NAME, "name"), (HAS_RELATIVE_PATH, "relative"),
                          (HAS_WORKING_DIR, "working_dir"), (HAS_ARGUMENTS, "arguments"),
                          (HAS_ICON_LOCATION, "icon")):
            if flags & flag:
                strings[key], pos = _string_data(data, pos, unicode)
        env_target = _environment_target(data, pos) if flags & HAS_EXP_STRING else ""
    except (struct.error, ValueError, IndexError) as exc:
        raise LinkError("truncated shell link") from exc
    target = env_target or local_path
    if not target and strings.get("relative"):
        target = strings["relative"]   # resolved against the shortcut's folder by read()
    return Link(target=_expand(target), arguments=strings.get("arguments", ""),
                working_dir=_expand(strings.get("working_dir", "")),
                name=strings.get("name", ""), icon=_expand(strings.get("icon", "")))


def read(path: Path) -> Link:
    link = parse(Path(path).read_bytes())
    if link.target and not ntpath.isabs(link.target) and not link.target.startswith("%"):
        resolved = ntpath.normpath(ntpath.join(str(Path(path).parent), link.target))
        link = Link(resolved, link.arguments, link.working_dir, link.name, link.icon)
    return link


def _link_info_path(data: bytes, start: int) -> str:
    header_size = struct.unpack_from("<I", data, start + 4)[0]
    info_flags = struct.unpack_from("<I", data, start + 8)[0]
    if not info_flags & 0x1:   # VolumeIDAndLocalBasePath
        return ""
    base_off, _, suffix_off = struct.unpack_from("<III", data, start + 16)
    if header_size >= 0x24:
        uni_base, uni_suffix = struct.unpack_from("<II", data, start + 28)
        if uni_base:
            suffix = _wide_z(data, start + uni_suffix) if uni_suffix else ""
            return _wide_z(data, start + uni_base) + suffix
    base = _ansi_z(data, start + base_off)
    suffix = _ansi_z(data, start + suffix_off) if suffix_off else ""
    return base + suffix


def _string_data(data: bytes, pos: int, unicode: bool) -> tuple[str, int]:
    count = struct.unpack_from("<H", data, pos)[0]
    pos += 2
    size = count * 2 if unicode else count
    if pos + size > len(data):
        raise struct.error("string runs past the end")
    raw = data[pos:pos + size]
    text = raw.decode("utf-16-le" if unicode else "mbcs" if os.name == "nt" else "latin-1",
                      errors="replace")
    return text, pos + size


def _environment_target(data: bytes, pos: int) -> str:
    while pos + 8 <= len(data):
        size, signature = struct.unpack_from("<II", data, pos)
        if size < 4:
            break
        if signature == ENVIRONMENT_BLOCK and size >= 8 + 260 + 520:
            wide = data[pos + 8 + 260:pos + 8 + 260 + 520].decode("utf-16-le", errors="replace")
            text = wide.split("\0", 1)[0]
            if not text:
                text = data[pos + 8:pos + 8 + 260].split(b"\0", 1)[0].decode("latin-1")
            return text
        pos += size
    return ""


def _ansi_z(data: bytes, pos: int) -> str:
    end = data.index(b"\0", pos)
    return data[pos:end].decode("mbcs" if os.name == "nt" else "latin-1", errors="replace")


def _wide_z(data: bytes, pos: int) -> str:
    end = pos
    while end + 1 < len(data) and data[end:end + 2] != b"\0\0":
        end += 2
    return data[pos:end].decode("utf-16-le", errors="replace")


def _expand(text: str) -> str:
    return ntpath.expandvars(text) if "%" in text else text


# --- the Start menu ---------------------------------------------------------------------

def start_menu_roots() -> list[Path]:
    roots = []
    for var, sub in (("APPDATA", r"Microsoft\Windows\Start Menu\Programs"),
                     ("ProgramData", r"Microsoft\Windows\Start Menu\Programs")):
        base = os.environ.get(var)
        if base:
            roots.append(Path(base) / sub)
    return roots


def wanted(name: str, target: str) -> bool:
    """Whether a Start-menu entry is something to offer: it starts an .exe and is not an
    uninstaller, readme or similar."""
    if not target.lower().endswith(".exe"):
        return False
    text = (name + " " + ntpath.basename(target)).lower()
    return not any(word in text for word in SKIP_WORDS)


def scan(roots: Iterable[Path] | None = None) -> list[Program]:
    """Programs in the Start menu, sorted by name, one entry per .exe + arguments.
    Unreadable shortcuts are skipped."""
    found: dict[tuple[str, str], Program] = {}
    for root in (start_menu_roots() if roots is None else roots):
        root = Path(root)
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.lnk")):
            try:
                link = read(path)
            except (OSError, LinkError):
                continue
            name = path.stem.strip()
            if not name or not wanted(name, link.target):
                continue
            key = (link.target.lower(), link.arguments.strip().lower())
            folder = str(path.parent.relative_to(root)).replace("/", "\\")
            program = Program(name, link.target, link.arguments.strip(),
                              "" if folder == "." else folder)
            if key not in found or len(name) < len(found[key].name):
                found[key] = program
    return sorted(found.values(), key=lambda p: (p.name.lower(), p.folder.lower()))
