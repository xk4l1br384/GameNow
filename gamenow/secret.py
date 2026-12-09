"""Secrets at rest (the Plex token, the SteamGridDB key, the phone remote's pairing key),
encrypted for the signed-in Windows user with DPAPI (CryptProtectData).

What this protects against: copies of %APPDATA%\\GameNow (a backup, another account on the PC,
a disk taken out of the machine). What it does not: programs running as the same user, which
Windows lets decrypt the data, as it lets them read the user's other files.

Values are stored as "dpapi:<base64>". Plain values from older versions are still read, and are
encrypted the next time they are saved. Off Windows (tests) values are stored as given.
"""
from __future__ import annotations

import base64
import ctypes

from . import log, win

PREFIX = "dpapi:"
_ENTROPY = b"GameNow secret v1"
CRYPTPROTECT_UI_FORBIDDEN = 0x1


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> tuple[_Blob, object]:
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _call(name: str, data: bytes) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    fn = getattr(crypt32, name)
    fn.argtypes = [ctypes.POINTER(_Blob), ctypes.c_wchar_p, ctypes.POINTER(_Blob), ctypes.c_void_p,
                   ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_Blob)]
    fn.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    inp, keep1 = _blob(data)
    ent, keep2 = _blob(_ENTROPY)
    out = _Blob()
    args = [ctypes.byref(inp), None, ctypes.byref(ent), None, None, CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out)]
    if name == "CryptProtectData":
        args[1] = "GameNow"
    if not fn(*args):
        raise OSError(ctypes.get_last_error(), f"{name} failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def protect(value: str) -> str:
    """Encrypt for storage. If DPAPI is unavailable the value is stored as given (and logged)."""
    if not value or not win.IS_WINDOWS or value.startswith(PREFIX):
        return value
    try:
        return PREFIX + base64.b64encode(_call("CryptProtectData", value.encode("utf-8"))).decode("ascii")
    except (OSError, AttributeError) as exc:
        log.write(f"secret: could not encrypt, stored as plain text: {exc}")
        return value


def reveal(stored: str | None) -> str | None:
    """The secret from a stored value: decrypts "dpapi:" values, returns older plain values as
    they are. None when it cannot be decrypted (another user's or another PC's data)."""
    if not stored or not stored.startswith(PREFIX):
        return stored
    if not win.IS_WINDOWS:
        return None
    try:
        return _call("CryptUnprotectData", base64.b64decode(stored[len(PREFIX):])).decode("utf-8")
    except (OSError, ValueError, AttributeError, UnicodeDecodeError) as exc:
        log.write(f"secret: could not decrypt a stored secret: {exc}")
        return None
