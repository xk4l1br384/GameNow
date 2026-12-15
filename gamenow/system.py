"""System actions for the quick menu and controller modes: synthetic mouse and keyboard input,
volume, closing apps, power, the HDR shortcut, network state, foreground handling and the
optional shell replacement.

Windows only. Every function is a harmless no-op elsewhere so the module imports anywhere;
the pure helpers (network_kind, is_protected) are tested on any platform.
"""
from __future__ import annotations

from collections import deque
import ctypes
import ntpath
import os
import subprocess
import sys
from pathlib import Path
from typing import Iterable

from . import preview_mode, win

IS_WINDOWS = win.IS_WINDOWS

# Virtual-key codes used here.
VK = {
    "enter": 0x0D, "escape": 0x1B, "space": 0x20, "backspace": 0x08, "tab": 0x09,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "pageup": 0x21, "pagedown": 0x22,
    "alt": 0x12, "lwin": 0x5B, "b": 0x42, "d": 0x44, "f4": 0x73, "f11": 0x7A,
    "volume_mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF,
    "snapshot": 0x2C,
    "media_playpause": 0xB3, "media_next": 0xB0, "media_prev": 0xB1,
}
# Keys that need the "extended" flag so apps see the navigation key rather than the numpad one.
_EXTENDED = {0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x5B, 0x2C}

# Processes the quick menu must never close.
PROTECTED = {
    "explorer.exe", "dwm.exe", "csrss.exe", "winlogon.exe", "lsass.exe", "services.exe",
    "smss.exe", "wininit.exe", "system", "svchost.exe", "fontdrvhost.exe", "sihost.exe",
    "shellexperiencehost.exe", "startmenuexperiencehost.exe", "searchhost.exe",
    "textinputhost.exe", "lockapp.exe", "logonui.exe", "taskmgr.exe",
}

WINLOGON_KEY = r"Software\Microsoft\Windows NT\CurrentVersion\Winlogon"

_user32 = None


def _u32():
    global _user32
    if _user32 is None:
        _user32 = ctypes.WinDLL("user32", use_last_error=True)
    return _user32


# --- synthetic input ---------------------------------------------------------------------

if IS_WINDOWS:
    from ctypes import wintypes

    ULONG_PTR = ctypes.c_size_t

    class _MouseInput(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _KeybdInput(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _HardwareInput(ctypes.Structure):
        _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]

    class _InputUnion(ctypes.Union):
        _fields_ = [("mi", _MouseInput), ("ki", _KeybdInput), ("hi", _HardwareInput)]

    class _Input(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP = 0x0001, 0x0002
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL = 0x0800, 0x1000


def _send(*inputs) -> None:
    if not IS_WINDOWS or not inputs:
        return
    array = (_Input * len(inputs))(*inputs)
    _u32().SendInput(len(inputs), array, ctypes.sizeof(_Input))


def _key_input(vk: int, up: bool):
    flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if vk in _EXTENDED else 0)
    item = _Input(type=INPUT_KEYBOARD)
    item.ki = _KeybdInput(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)
    return item


def key(name: str, down: bool) -> None:
    """Press or release one key by name (see VK)."""
    if IS_WINDOWS:
        _send(_key_input(VK[name], up=not down))


KEYEVENTF_UNICODE = 0x0004


def type_text(text: str) -> None:
    """Type text into whatever has focus, as if from a keyboard (any language: each character
    is sent as itself, not as a key on a layout). Newlines press Enter."""
    if not IS_WINDOWS or not text:
        return
    inputs = []
    for ch in text[:500]:
        if ch == "\n":
            inputs += [_key_input(VK["enter"], False), _key_input(VK["enter"], True)]
            continue
        units = ch.encode("utf-16-le")
        for i in range(0, len(units), 2):   # characters beyond U+FFFF go as two halves
            code = int.from_bytes(units[i:i + 2], "little")
            for up in (False, True):
                item = _Input(type=INPUT_KEYBOARD)
                item.ki = _KeybdInput(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0),
                                      time=0, dwExtraInfo=0)
                inputs.append(item)
    _send(*inputs)


def tap(*names: str) -> None:
    """Press keys in order and release them in reverse: tap('lwin', 'alt', 'b')."""
    if not IS_WINDOWS:
        return
    codes = [VK[n] for n in names]
    _send(*([_key_input(c, False) for c in codes] + [_key_input(c, True) for c in reversed(codes)]))


def mouse_button(button: str, down: bool) -> None:
    if not IS_WINDOWS:
        return
    flags = {("left", True): MOUSEEVENTF_LEFTDOWN, ("left", False): MOUSEEVENTF_LEFTUP,
             ("right", True): MOUSEEVENTF_RIGHTDOWN, ("right", False): MOUSEEVENTF_RIGHTUP}[(button, down)]
    item = _Input(type=INPUT_MOUSE)
    item.mi = _MouseInput(dx=0, dy=0, mouseData=0, dwFlags=flags, time=0, dwExtraInfo=0)
    _send(item)


def mouse_wheel(amount: int, horizontal: bool = False) -> None:
    """amount in wheel units (120 is one notch); positive scrolls up (or right)."""
    if not IS_WINDOWS or not amount:
        return
    item = _Input(type=INPUT_MOUSE)
    item.mi = _MouseInput(dx=0, dy=0, mouseData=ctypes.c_ulong(amount & 0xFFFFFFFF).value,
                          dwFlags=MOUSEEVENTF_HWHEEL if horizontal else MOUSEEVENTF_WHEEL,
                          time=0, dwExtraInfo=0)
    _send(item)


def mouse_move(dx: int, dy: int) -> None:
    """Move the cursor by whole pixels. SetCursorPos is exact (no pointer acceleration)."""
    if not IS_WINDOWS or (not dx and not dy):
        return
    pt = wintypes.POINT()
    user32 = _u32()
    if user32.GetCursorPos(ctypes.byref(pt)):
        user32.SetCursorPos(pt.x + dx, pt.y + dy)


def volume(step: str) -> None:
    """'up', 'down' or 'mute'. Media keys drive Windows' own volume (and its on-screen flyout)."""
    tap({"up": "volume_up", "down": "volume_down", "mute": "volume_mute"}[step])


def toggle_hdr() -> None:
    """Windows 11's own HDR toggle shortcut (Win+Alt+B)."""
    tap("lwin", "alt", "b")


# --- windows and processes -----------------------------------------------------------------

def foreground() -> tuple[int, int, str]:
    """(hwnd, pid, title) of the foreground window, or (0, 0, '')."""
    if not IS_WINDOWS:
        return 0, 0, ""
    user32 = _u32()
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0, 0, ""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    return int(hwnd), int(pid.value), buf.value


def process_name(pid: int) -> str:
    try:
        import psutil
        return psutil.Process(pid).name()
    except Exception:
        return ""


def is_protected(pid: int, name: str, own_pids: set[int]) -> bool:
    """True for GameNow itself and for Windows processes that must never be closed."""
    return pid <= 4 or pid in own_pids or name.lower() in PROTECTED


_WEBVIEW2_EXE = "msedgewebview2.exe"


def _norm_exe(path: str | None) -> str:
    """Normalized lowercase executable path, or '' when blank/unreadable."""
    cleaned = str(path or "").strip().strip('"').strip("'")
    if not cleaned:
        return ""
    return ntpath.normcase(ntpath.normpath(cleaned))


def own_pid_identities_from(
    me_pid: int,
    me_exe: str,
    me_created: float | None,
    parent_info: dict | None,
    procs: Iterable[dict],
    *,
    frozen: bool = False,
    max_nodes: int = 256,
    strict: bool = True,
) -> dict[int, float | None]:
    """Build GameNow's own PID -> creation-time map from one process snapshot.

    Includes `me_pid`, an unbroken WebView2 UI child tree (`msedgewebview2.exe`)
    ordered by creation time, and (in frozen builds only) the matching bootloader
    parent without descending into sibling processes.

    When `strict=True` (foreground/input authority), requires positive exact-path
    matching for the frozen parent and positive creation-time ordering for both
    parent and children. When `strict=False` (conservative Close protection),
    unreadable parent paths matching by basename and unreadable child creation
    times are still protected from termination.
    """
    admitted: dict[int, float | None] = {me_pid: me_created}
    result: dict[int, float | None] = {me_pid: me_created}

    if frozen and isinstance(parent_info, dict):
        ppid = parent_info.get("pid")
        if isinstance(ppid, int) and not isinstance(ppid, bool) and ppid > 0 and ppid != me_pid:
            p_created = parent_info.get("create_time")
            if strict:
                order_ok = p_created is not None and me_created is not None and p_created <= me_created
            else:
                order_ok = p_created is None or me_created is None or p_created <= me_created
            if order_ok:
                norm_me = _norm_exe(me_exe)
                norm_parent = _norm_exe(parent_info.get("exe"))
                if norm_me and norm_parent:
                    if norm_parent == norm_me:
                        result[ppid] = p_created
                elif not strict:
                    me_name = ntpath.basename(norm_me) if norm_me else ""
                    p_name = str(parent_info.get("name") or "").strip().lower()
                    if me_name and p_name and p_name == me_name:
                        result[ppid] = p_created

    by_parent: dict[int, list[dict]] = {}
    for info in procs:
        if not isinstance(info, dict):
            continue
        pid = info.get("pid")
        ppid = info.get("ppid")
        if (isinstance(pid, int) and not isinstance(pid, bool) and pid > 0
                and isinstance(ppid, int) and not isinstance(ppid, bool) and ppid > 0):
            by_parent.setdefault(ppid, []).append(info)

    queue: deque[tuple[int, float | None]] = deque([(me_pid, me_created)])
    while queue and len(admitted) < max_nodes:
        cur_pid, cur_created = queue.popleft()
        for info in by_parent.get(cur_pid, ()):
            cid = info.get("pid")
            if cid in admitted or cid in result:
                continue
            c_created = info.get("create_time")
            if strict:
                if cur_created is None or c_created is None or c_created < cur_created:
                    continue
            elif cur_created is not None and c_created is not None and c_created < cur_created:
                continue
            cname = str(info.get("name") or "").strip().lower()
            if cname != _WEBVIEW2_EXE:
                continue
            admitted[cid] = c_created
            result[cid] = c_created
            queue.append((cid, c_created))
            if len(admitted) >= max_nodes:
                break
    return result


def own_pids_from(
    me_pid: int,
    me_exe: str,
    me_created: float | None,
    parent_info: dict | None,
    procs: Iterable[dict],
    *,
    frozen: bool = False,
    max_nodes: int = 256,
    strict: bool = True,
) -> set[int]:
    """Build GameNow's own PID set from one process snapshot."""
    return set(own_pid_identities_from(
        me_pid, me_exe, me_created, parent_info, procs,
        frozen=frozen, max_nodes=max_nodes, strict=strict,
    ))


def own_pid_identities(*, include_unverified: bool = False) -> dict[int, float | None]:
    """GameNow's process, its one-file bootloader parent and its own WebView2 children
    mapped to their creation times."""
    me_pid = os.getpid()
    try:
        import psutil
        me = psutil.Process(me_pid)
        try:
            me_exe = me.exe() or sys.executable or ""
        except Exception:
            me_exe = sys.executable or ""
        try:
            me_created = me.create_time()
        except Exception:
            me_created = None
        parent_info = None
        try:
            parent = me.parent()
            if parent is not None:
                try:
                    p_name = parent.name()
                except Exception:
                    p_name = ""
                try:
                    p_exe = parent.exe()
                except Exception:
                    p_exe = ""
                try:
                    p_created = parent.create_time()
                except Exception:
                    p_created = None
                parent_info = {"pid": parent.pid, "name": p_name, "exe": p_exe, "create_time": p_created}
        except Exception:
            parent_info = None
        procs: list[dict] = []
        for proc in psutil.process_iter(["pid", "ppid", "name", "create_time"]):
            try:
                procs.append(dict(proc.info))
            except Exception:
                continue
        return own_pid_identities_from(
            me_pid, me_exe, me_created, parent_info, procs,
            frozen=bool(getattr(sys, "frozen", False)),
            strict=not include_unverified,
        )
    except Exception:
        return {me_pid: None}


def own_pids(*, include_unverified: bool = False) -> set[int]:
    """GameNow's process, its one-file bootloader parent and its own WebView2 children."""
    return set(own_pid_identities(include_unverified=include_unverified))


def close_window(hwnd: int) -> None:
    """Ask a window to close, as its close button would."""
    if IS_WINDOWS and hwnd:
        _u32().PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE


def pid_alive(pid: int) -> bool:
    try:
        import psutil
        return psutil.pid_exists(pid) and psutil.Process(pid).status() != "zombie"
    except Exception:
        return False


def kill_tree(pid: int, *, started_at: float | None = None) -> bool:
    """End a process and everything it started.

    When `started_at` is provided, re-verifies the live Process handle's creation time
    and protection status immediately before terminating to avoid PID-reuse races.
    """
    try:
        import psutil
        proc = psutil.Process(pid)
        own = own_pids(include_unverified=True)
        try:
            pname = proc.name()
        except Exception:
            pname = ""
        if is_protected(pid, pname, own):
            return False
        if started_at is not None:
            if proc.create_time() != started_at:
                return False
        children = proc.children(recursive=True)
    except Exception:
        return False
    targets = []
    for child in children:
        try:
            cpid = child.pid
            cname = child.name()
            if is_protected(cpid, cname, own):
                continue
            if started_at is not None:
                try:
                    if child.create_time() < started_at:
                        continue
                except Exception:
                    pass
            targets.append(child)
        except Exception:
            continue
    targets.append(proc)
    for p in targets:
        try:
            if started_at is not None and p is proc and p.create_time() != started_at:
                continue
            p.kill()
        except Exception:
            pass
    return True


def windows_of(pid: int, *, include_hidden: bool = False) -> list[int]:
    """Visible (or, with include_hidden, all) top-level windows that belong to a process."""
    if not IS_WINDOWS:
        return []
    user32 = _u32()
    found: list[int] = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and (include_hidden or user32.IsWindowVisible(hwnd)):
            found.append(int(hwnd))
        return True

    user32.EnumWindows(proto(_cb), 0)
    return found


def top_windows() -> list[tuple[int, int, str]]:
    """(hwnd, pid, title) of the windows Alt+Tab would show: visible, titled, not owned by
    another window, not a tool window and not hidden by Windows (cloaked)."""
    if not IS_WINDOWS:
        return []
    user32 = _u32()
    try:
        dwm = ctypes.WinDLL("dwmapi")
    except OSError:
        dwm = None
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    found: list[tuple[int, int, str]] = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):   # GW_OWNER
            return True
        if user32.GetWindowLongPtrW(hwnd, -20) & 0x80:                      # WS_EX_TOOLWINDOW
            return True
        if dwm is not None:
            cloaked = wintypes.DWORD(0)
            dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
            if cloaked.value:
                return True
        title = window_title(int(hwnd)).strip()
        if title:
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            found.append((int(hwnd), int(pid.value), title))
        return True

    user32.EnumWindows(proto(_cb), 0)
    return found


def window_traits(hwnd: int) -> dict | None:
    """Diagnostics for #42: why a window would or wouldn't count as an Alt+Tab window, as
    yes/no facts only (never its title). None off Windows or when the window is gone."""
    if not IS_WINDOWS or not hwnd:
        return None
    user32 = _u32()
    h = wintypes.HWND(hwnd)
    if not user32.IsWindow(h):
        return None
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    ex = user32.GetWindowLongPtrW(h, -20)                                  # GWL_EXSTYLE
    cloaked = wintypes.DWORD(0)
    try:
        ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(h, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    except OSError:
        pass
    return {"visible": bool(user32.IsWindowVisible(h)), "owned": bool(user32.GetWindow(h, 4)),
            "tool": bool(ex & 0x80), "topmost": bool(ex & 0x8), "cloaked": bool(cloaked.value),
            "titled": bool(window_title(int(hwnd)).strip())}


def exe_readable(pid: int) -> bool | None:
    """Whether a process's exe path can be read (diagnostics: protected or elevated processes
    hide it, which stops GameNow matching them). None when the process can't be found."""
    try:
        import psutil
        return bool(psutil.Process(pid).exe())
    except Exception as exc:   # noqa: BLE001
        return False if type(exc).__name__ == "AccessDenied" else None


def switchable(windows: list[tuple[int, int, str]], names: dict[int, str], own: set[int],
               limit: int = 8) -> list[tuple[int, int, str]]:
    """The windows the quick menu offers under Switch to: never GameNow or Windows itself.
    `names` maps pid to process name. Pure, so it is tested anywhere."""
    out = []
    for hwnd, pid, title in windows:
        if is_protected(pid, names.get(pid, ""), own):
            continue
        out.append((hwnd, pid, title))
        if len(out) >= limit:
            break
    return out


def main_window(pids: list[int]) -> int:
    """The first visible, titled top-level window of any of these processes, or 0."""
    for pid in pids:
        for hwnd in windows_of(pid):
            if window_title(hwnd).strip():
                return hwnd
    return 0


def window_pid(hwnd: int) -> int:
    """PID of the process that owns `hwnd`, or 0 when unavailable."""
    if not IS_WINDOWS or not hwnd:
        return 0
    user32 = _u32()
    h = wintypes.HWND(hwnd)
    if not user32.IsWindow(h):
        return 0
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    return int(pid.value)


def drive_type(path: str) -> int | None:
    """Windows GetDriveTypeW for `path`'s drive root (4 = DRIVE_REMOTE), or None off Windows."""
    if not IS_WINDOWS or not path:
        return None
    drive, _ = ntpath.splitdrive(ntpath.normpath(path))
    if not drive or drive.startswith("\\\\"):
        return 4
    root = drive + "\\"
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetDriveTypeW.restype = wintypes.UINT
        return int(kernel32.GetDriveTypeW(root))
    except Exception:
        return None


def window_class(hwnd: int) -> str | None:
    """Window class name, or None when it cannot be read (or off Windows)."""
    if not IS_WINDOWS or not hwnd:
        return None
    user32 = _u32()
    if not user32.IsWindow(wintypes.HWND(hwnd)):
        return None
    buf = ctypes.create_unicode_buffer(128)
    if not user32.GetClassNameW(wintypes.HWND(hwnd), buf, 128):
        return None
    return buf.value


def window_state(hwnd: int) -> str | None:
    """"gone", "hidden", "minimized" or "visible"; None off Windows."""
    if not IS_WINDOWS or not hwnd:
        return None
    user32 = _u32()
    h = wintypes.HWND(hwnd)
    if not user32.IsWindow(h):
        return "gone"
    if not user32.IsWindowVisible(h):
        return "hidden"
    return "minimized" if user32.IsIconic(h) else "visible"


def is_window_fullscreen(hwnd: int) -> bool | None:
    """True when hwnd covers its monitor without a title bar; None when unknown."""
    if not IS_WINDOWS or not hwnd:
        return None
    try:
        user32 = _u32()
        h = wintypes.HWND(hwnd)
        if not user32.IsWindow(h) or not user32.IsWindowVisible(h):
            return None
        if user32.IsIconic(h):
            return False
        rect = wintypes.RECT()
        if not user32.GetWindowRect(h, ctypes.byref(rect)):
            return None
        ml, mt, mr, mb = monitor_rect(hwnd)
        if mr <= ml or mb <= mt:
            return None
        if rect.left > ml or rect.top > mt or rect.right < mr or rect.bottom < mb:
            return False
        style = user32.GetWindowLongW(h, -16)   # GWL_STYLE
        if style & 0x00C00000 == 0x00C00000:   # WS_CAPTION still present (e.g. maximized)
            return False
        return True
    except Exception:
        return None


def process_started_at(pid: int) -> float | None:
    """Process identity timestamp, or None if it cannot be read."""
    try:
        import psutil
        return psutil.Process(pid).create_time()
    except Exception:
        return None


def pid_matches(pid: int, started_at: float | None) -> bool:
    """Strict positive identity check: True only when `pid` is definitely alive with
    exact creation timestamp `started_at`. AccessDenied or unknown returns False."""
    if not pid or pid <= 0 or started_at is None:
        return False
    try:
        import psutil
        if not psutil.pid_exists(pid):
            return False
        process = psutil.Process(pid)
        return process.create_time() == started_at and process.status() != psutil.STATUS_ZOMBIE
    except Exception:
        return False


def pid_state(pid: int, *, started_at: float | None = None) -> bool | None:
    """True while the process runs, False once it has definitely ended, None when that
    cannot be told (unlike pid_alive, an error is never reported as an exit)."""
    try:
        import psutil
    except Exception:
        return None
    try:
        if not psutil.pid_exists(pid):
            return False
        process = psutil.Process(pid)
        if started_at is not None and process.create_time() != started_at:
            return False  # The original process exited; another process owns this PID.
        return process.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        return True
    except Exception:
        return None


def top_of_screen(own: int) -> bool | None:
    """Is `own` the first ordinary window in the z-order, so it is what the screen shows?
    Skips hidden, cloaked, tool, empty and other apps' always-on-top windows (the taskbar).
    None off Windows or when the order cannot be read. A z-order check, not a screen capture."""
    if not IS_WINDOWS or not own:
        return None
    user32 = _u32()
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    try:
        dwm = ctypes.WinDLL("dwmapi")
    except OSError:
        dwm = None
    user32.GetTopWindow.restype = wintypes.HWND
    user32.GetWindow.restype = wintypes.HWND
    hwnd = user32.GetTopWindow(None)
    for _ in range(4096):
        if not hwnd:
            return None
        h = int(hwnd)
        hwnd = wintypes.HWND(h)
        ex = user32.GetWindowLongPtrW(hwnd, -20)
        rect = wintypes.RECT()
        usable = (user32.IsWindowVisible(hwnd) and not (ex & 0x80)          # WS_EX_TOOLWINDOW
                  and user32.GetWindowRect(hwnd, ctypes.byref(rect))
                  and rect.right > rect.left and rect.bottom > rect.top)
        if usable and dwm is not None:
            cloaked = wintypes.DWORD(0)
            dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
            usable = not cloaked.value
        if usable and (h == own or not ex & 0x8):                           # WS_EX_TOPMOST
            return h == own
        hwnd = user32.GetWindow(hwnd, 2)                                      # GW_HWNDNEXT
    return None


def set_topmost(hwnd: int, topmost: bool) -> bool:
    """Make a window always-on-top or not without waiting for the thread that owns it.

    SWP_ASYNCWINDOWPOS posts the change to the window's own thread. GameNow's window
    belongs to the WinForms thread, and setting pywebview's `on_top` from a worker
    thread sets WinForms' TopMost there, which waits for the WinForms thread while
    holding Python's lock: if that thread is waiting for Python at the same moment,
    both stop for good (the freeze on Preview build 39)."""
    if not IS_WINDOWS or not hwnd:
        return False
    flags = 0x0001 | 0x0002 | 0x0010 | 0x4000   # NOSIZE | NOMOVE | NOACTIVATE | ASYNCWINDOWPOS
    after = wintypes.HWND(-1 if topmost else -2)  # HWND_TOPMOST / HWND_NOTOPMOST
    return bool(_u32().SetWindowPos(wintypes.HWND(hwnd), after, 0, 0, 0, 0, flags))


def allow_any_foreground() -> None:
    """Let whatever GameNow starts next take the foreground (Windows otherwise refuses
    processes that were not started by the foreground app, such as games started by Steam)."""
    if IS_WINDOWS:
        _u32().AllowSetForegroundWindow(-1)  # ASFW_ANY


def force_foreground(hwnd: int) -> None:
    """Bring a window to the front even when another app is foreground."""
    if not IS_WINDOWS or not hwnd:
        return
    user32 = _u32()
    fg = user32.GetForegroundWindow()
    iconic = bool(user32.IsIconic(hwnd))
    if fg == hwnd and not iconic:
        return
    kernel32 = ctypes.WinDLL("kernel32")
    this_thread = kernel32.GetCurrentThreadId()
    fg_thread = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = bool(fg_thread and fg_thread != this_thread
                    and user32.AttachThreadInput(this_thread, fg_thread, True))
    try:
        # A key event from this process lifts the foreground lock.
        tap("alt")
        if iconic:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(this_thread, fg_thread, False)


# --- power ----------------------------------------------------------------------------------

def sleep() -> None:
    if IS_WINDOWS:
        ctypes.WinDLL("powrprof").SetSuspendState(False, False, False)


def restart() -> None:
    if IS_WINDOWS:
        subprocess.Popen(["shutdown", "/r", "/t", "0"], creationflags=win.CREATE_NO_WINDOW)


def shutdown() -> None:
    if IS_WINDOWS:
        subprocess.Popen(["shutdown", "/s", "/t", "0"], creationflags=win.CREATE_NO_WINDOW)


# --- network ----------------------------------------------------------------------------------

_WIFI_WORDS = ("wi-fi", "wifi", "wireless", "wlan")
_SKIP_WORDS = ("loopback", "vethernet", "virtual", "vmware", "virtualbox", "bluetooth",
               "hyper-v", "tailscale", "zerotier", "vpn", "tap-", "wsl")


def network_kind(stats: dict, addrs: dict) -> str:
    """'ethernet', 'wifi' or 'offline' from psutil.net_if_stats() and net_if_addrs().

    An adapter counts when it is up and has a real IPv4 address (not loopback or the
    169.254 self-assigned range). Ethernet wins over Wi-Fi when both are connected."""
    best = "offline"
    for name, stat in stats.items():
        lowered = name.lower()
        if not getattr(stat, "isup", False) or any(w in lowered for w in _SKIP_WORDS):
            continue
        has_ip = False
        for addr in addrs.get(name, ()):
            ip = str(getattr(addr, "address", ""))
            if "." in ip and ip.count(".") == 3 and not ip.startswith(("127.", "169.254.", "0.")):
                has_ip = True
                break
        if not has_ip:
            continue
        if any(w in lowered for w in _WIFI_WORDS):
            best = "wifi" if best == "offline" else best
        else:
            best = "ethernet"
    return best


def network() -> str:
    try:
        import psutil
        return network_kind(psutil.net_if_stats(), psutil.net_if_addrs())
    except Exception:
        return "unknown"


def parse_wlan_interfaces(text: str) -> dict | None:
    """SSID and signal of the connected Wi-Fi network from `netsh wlan show interfaces`.

    The labels are translated on non-English Windows, but "SSID" is not and the signal is
    the only value ending in %, so both are found without knowing the language. Returns
    None when no interface is connected (no SSID line)."""
    ssid, signal = None, None
    for line in text.splitlines():
        key, sep, value = line.partition(" :")
        if not sep:
            key, sep, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if not sep:
            continue
        if key.upper() == "SSID" and ssid is None:
            ssid = value
        elif value.endswith("%") and value[:-1].strip().isdigit() and signal is None:
            signal = int(value[:-1])
    if not ssid:
        return None
    return {"ssid": ssid, "signal": signal}


def wifi() -> dict | None:
    """{'ssid', 'signal'} of the connected Wi-Fi network, or None. Windows 11 may hide the
    name unless location access is on; then this returns None and the status shows Wi-Fi."""
    if not IS_WINDOWS:
        return None
    try:
        out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True,
                             timeout=4, creationflags=win.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    text = out.stdout.decode("mbcs" if IS_WINDOWS else "utf-8", errors="replace")
    return parse_wlan_interfaces(text)


OSK_CLASS = "OSKMainClass"   # window class of Windows' On-Screen Keyboard (osk.exe)


def osk_path() -> Path:
    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    # A 32-bit process sees SysWOW64 in place of System32, which has no osk.exe.
    native = windir / "Sysnative" / "osk.exe"
    return native if native.exists() else windir / "System32" / "osk.exe"


def toggle_osk() -> str:
    """Open Windows' On-Screen Keyboard, or close it when it is open. Returns what happened.

    osk.exe asks for UI access, so it must be started through the shell (ShellExecute),
    not CreateProcess, or Windows refuses with "requires elevation"."""
    if not IS_WINDOWS:
        return "unavailable"
    hwnd = _u32().FindWindowW(OSK_CLASS, None)
    if hwnd:
        _u32().PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        return "closed"
    try:
        os.startfile(str(osk_path()))
    except OSError as exc:
        return f"could not start: {exc}"
    return "opened"


def lock() -> None:
    if IS_WINDOWS:
        _u32().LockWorkStation()


# --- shell replacement ---------------------------------------------------------------------

def explorer_running() -> bool:
    try:
        import psutil
        return any((p.info.get("name") or "").lower() == "explorer.exe"
                   for p in psutil.process_iter(["name"]))
    except Exception:
        return True


def start_explorer() -> None:
    """Starts the Windows desktop (taskbar, Start) when it is not running; otherwise opens
    a File Explorer window."""
    if IS_WINDOWS:
        windir = os.environ.get("WINDIR", r"C:\Windows")
        subprocess.Popen([str(Path(windir) / "explorer.exe")], env=win.child_env())


def shell_value() -> str:
    """The per-user shell override, or '' when Windows uses the normal desktop."""
    if not IS_WINDOWS:
        return ""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WINLOGON_KEY) as key:
            value, _ = winreg.QueryValueEx(key, "Shell")
            return str(value)
    except OSError:
        return ""


def set_shell(command: str | None) -> None:
    """command: run this instead of the Windows desktop at sign-in (this user only).
    None: remove the override, so the normal desktop starts again. Raises OSError."""
    if preview_mode.ENABLED:
        raise OSError("Shell changes are disabled in the preview.")
    if not IS_WINDOWS:
        return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, WINLOGON_KEY) as key:
        if command:
            winreg.SetValueEx(key, "Shell", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, "Shell")
            except FileNotFoundError:
                pass


def window_title(hwnd: int) -> str:
    if not IS_WINDOWS or not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    _u32().GetWindowTextW(hwnd, buf, 256)
    return buf.value


def monitor_rect(hwnd: int = 0) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of the monitor showing hwnd, or the primary one."""
    user32 = _u32()

    class _MonitorInfo(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    MONITOR_DEFAULTTOPRIMARY = 1
    info = _MonitorInfo()
    info.cbSize = ctypes.sizeof(info)
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    monitor = user32.MonitorFromWindow(wintypes.HWND(hwnd or 0), MONITOR_DEFAULTTOPRIMARY)
    if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        r = info.rcMonitor
        return r.left, r.top, r.right, r.bottom
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def dock_right(width: int, height: int, fraction: float = 0.3, min_width: int = 460) -> tuple[int, int, int, int]:
    """(x, y, w, h) of a full-height panel on the right of a width x height screen."""
    w = min(width, max(min_width, int(width * fraction)))
    return width - w, 0, w, height


def place_right(hwnd: int, over: int = 0, fraction: float = 0.3, min_width: int = 460) -> None:
    """Dock a window to the right edge of the monitor showing `over`, full height, topmost."""
    if not IS_WINDOWS or not hwnd:
        return
    user32 = _u32()
    left, top, right, bottom = monitor_rect(over)
    x, y, w, h = dock_right(right - left, bottom - top, fraction, min_width)
    HWND_TOPMOST, SWP_SHOWWINDOW = -1, 0x0040
    user32.SetWindowPos(wintypes.HWND(hwnd), wintypes.HWND(HWND_TOPMOST), left + x, top + y, w, h,
                        SWP_SHOWWINDOW)


def dock_bottom(width: int, height: int) -> tuple[int, int, int, int]:
    """Centered lower-screen panel with a gap for the taskbar; pure geometry."""
    width, height = max(1, width), max(1, height)
    margin = min(int(height * 0.07), 100)
    w = min(width, max(600, int(width * 0.48)))
    h = min(height - margin, max(260, int(height * 0.32)))
    return (width - w) // 2, height - margin - h, w, h


def place_bottom(hwnd: int, over: int = 0) -> None:
    """Place the existing topmost window on the monitor of the foreground app."""
    if not IS_WINDOWS or not hwnd:
        return
    left, top, right, bottom = monitor_rect(over)
    x, y, w, h = dock_bottom(right - left, bottom - top)
    user32 = _u32()
    user32.SetWindowPos(wintypes.HWND(hwnd), wintypes.HWND(-1), left + x, top + y, w, h, 0x0040)


# --- taskbar ---------------------------------------------------------------------------------
# Windows shows the taskbar over a full-screen app as soon as another window (the quick menu)
# takes the foreground. It is hidden while the menu is open and shown again afterwards. A marker
# file records that it is hidden, so a crash in between is repaired at the next start.

TASKBAR_MARKER = preview_mode.app_dir() / "taskbar_hidden"


def _taskbars() -> list[int]:
    user32 = _u32()
    found: list[int] = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd, _lparam):
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, buf, 64)
        if buf.value in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            found.append(int(hwnd))
        return True

    user32.EnumWindows(proto(_cb), 0)
    return found


def set_taskbar_visible(visible: bool) -> None:
    if preview_mode.ENABLED or not IS_WINDOWS:
        return
    user32 = _u32()
    for hwnd in _taskbars():
        user32.ShowWindow(wintypes.HWND(hwnd), 8 if visible else 0)   # SW_SHOWNA / SW_HIDE
    try:
        if visible:
            TASKBAR_MARKER.unlink(missing_ok=True)
        else:
            TASKBAR_MARKER.parent.mkdir(parents=True, exist_ok=True)
            TASKBAR_MARKER.write_text("1", encoding="ascii")
    except OSError:
        pass


def repair_taskbar() -> None:
    """At startup: show the taskbar again if GameNow last exited while it was hidden."""
    if not preview_mode.ENABLED and TASKBAR_MARKER.exists():
        set_taskbar_visible(True)
