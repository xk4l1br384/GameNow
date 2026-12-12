"""Set up the isolated in-app update lab (issue #22, D-71). Test keys and test copies only.

    python tools/update_lab.py init C:\\lab
    python tools/update_lab.py publish C:\\lab path\\to\\GameNow-Obsidian-Preview.exe --channel stable --build 900
    python tools/update_lab.py publish C:\\lab other.exe --build 901 --break bad-signature

init makes two throwaway test keys, one per channel (lab-stable.secret and lab-preview.secret,
kept in the lab folder, never committed), and lab.json. publish copies an executable into the
channel's feed folder and signs its manifest with that channel's key. --break makes a
deliberately bad manifest for the failure checks in VALIDATION.md:

    bad-signature       signed by a random key nobody trusts
    other-channel-key   signed by the other channel's lab key
    wrong-channel       signed by this channel's key, but describing the other channel
    changed-bytes       one byte of the copied exe changed after signing (same size)
    expired             a manifest whose expiry time has already passed

Then start the copy under test with GAMENOW_UPDATE_LAB set to the lab folder, in a disposable
Windows profile. Never point this at a real release or a real key.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gamenow import update_offer  # noqa: E402

BREAKS = ["", "bad-signature", "other-channel-key", "wrong-channel", "changed-bytes", "expired"]


def _key_id(channel: str) -> str:
    return f"lab-{channel}-1"


def _seed(lab: Path, channel: str) -> bytes:
    return bytes.fromhex((lab / f"lab-{channel}.secret").read_text(encoding="ascii").strip())


def init(lab: Path) -> None:
    lab.mkdir(parents=True, exist_ok=True)
    keys = {}
    for channel in update_offer.CHANNELS:
        secret = lab / f"lab-{channel}.secret"
        if not secret.exists():
            secret.write_text(secrets.token_hex(32), encoding="ascii")
        keys[channel] = {_key_id(channel): update_offer.public_key(_seed(lab, channel)).hex()}
    (lab / "feed").mkdir(exist_ok=True)
    (lab / "lab.json").write_text(json.dumps({"feed": str((lab / "feed").resolve()), "keys": keys},
                                             indent=2), encoding="utf-8")
    print(f"Lab ready in {lab}. Start the build under test with GAMENOW_UPDATE_LAB={lab.resolve()}")


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "0" * 40


def _utc(when: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(when))


def publish(lab: Path, exe: Path, channel: str, build: int, breakage: str, days: int) -> None:
    other = update_offer.STABLE if channel == update_offer.PREVIEW else update_offer.PREVIEW
    folder = lab / "feed" / channel
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / update_offer.ASSET_NAME
    shutil.copyfile(exe, target)
    body = target.read_bytes()
    now = time.time()
    published, expires = now, now + days * 86400
    if breakage == "expired":
        published, expires = now - 2 * 86400, now - 86400
    described = other if breakage == "wrong-channel" else channel
    meta = update_offer.metadata_bytes(described, build, _commit(), _utc(published), _utc(expires),
                                       len(body), hashlib.sha256(body).hexdigest())
    if breakage == "bad-signature":
        signer, key_id = os.urandom(32), _key_id(channel)
    elif breakage == "other-channel-key":
        signer, key_id = _seed(lab, other), _key_id(other)
    else:
        signer, key_id = _seed(lab, channel), _key_id(channel)
    (folder / update_offer.MANIFEST_NAME).write_bytes(meta)
    (folder / update_offer.SIGNATURE_NAME).write_bytes(update_offer.sign_offer(signer, key_id, meta))
    if breakage == "changed-bytes":
        changed = bytearray(body)
        changed[len(changed) // 2] ^= 0xFF
        target.write_bytes(bytes(changed))
    print(f"Published build {build} on {channel}" + (f" ({breakage})" if breakage else "") + f" in {folder}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p_init = sub.add_parser("init")
    p_init.add_argument("lab", type=Path)
    p_pub = sub.add_parser("publish")
    p_pub.add_argument("lab", type=Path)
    p_pub.add_argument("exe", type=Path)
    p_pub.add_argument("--channel", choices=update_offer.CHANNELS, default=update_offer.STABLE)
    p_pub.add_argument("--build", type=int, required=True)
    p_pub.add_argument("--days", type=int, default=30, help="days until the manifest expires (1-90)")
    p_pub.add_argument("--break", dest="breakage", default="", choices=BREAKS)
    args = parser.parse_args()
    if args.command == "init":
        init(args.lab)
    else:
        if not 1 <= args.days <= 90:
            parser.error("--days must be 1 to 90")
        publish(args.lab, args.exe, args.channel, args.build, args.breakage, args.days)


if __name__ == "__main__":
    main()
