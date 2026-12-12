"""Set up the isolated in-app update lab (issue #22, D-71). Test keys and test copies only.

    python tools/update_lab.py init C:\\lab
    python tools/update_lab.py publish C:\\lab path\\to\\GameNow-Obsidian-Preview.exe --build 900
    python tools/update_lab.py publish C:\\lab other.exe --build 901 --break bad-signature

init makes a throwaway test key (lab-key.secret, kept in the lab folder, never committed) and
lab.json. publish copies an executable into the lab feed and signs its offer. --break makes a
deliberately bad offer for the failure checks in VALIDATION.md:

    bad-signature   signed by a different, untrusted test key
    changed-bytes   one byte of the copied exe changed after signing (same size)
    wrong-channel   an offer for the other channel placed in this channel's folder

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

from gamenow import ed25519, update_offer  # noqa: E402

KEY_ID = "lab-test-1"
SECRET = "lab-key.secret"


def init(lab: Path) -> None:
    lab.mkdir(parents=True, exist_ok=True)
    secret = lab / SECRET
    if not secret.exists():
        secret.write_text(secrets.token_hex(32), encoding="ascii")
    seed = bytes.fromhex(secret.read_text(encoding="ascii").strip())
    (lab / "feed").mkdir(exist_ok=True)
    (lab / "lab.json").write_text(json.dumps({
        "feed": str((lab / "feed").resolve()),
        "keys": {KEY_ID: ed25519.public_key(seed).hex()}}, indent=2), encoding="utf-8")
    print(f"Lab ready in {lab}. Start the build under test with GAMENOW_UPDATE_LAB={lab.resolve()}")


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "0" * 40


def publish(lab: Path, exe: Path, channel: str, build: int, breakage: str) -> None:
    seed = bytes.fromhex((lab / SECRET).read_text(encoding="ascii").strip())
    folder = lab / "feed" / channel
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / update_offer.ASSET_NAME
    shutil.copyfile(exe, target)
    body = target.read_bytes()
    offered = channel
    if breakage == "wrong-channel":
        offered = update_offer.STABLE if channel == update_offer.PREVIEW else update_offer.PREVIEW
    published = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    meta = update_offer.metadata_bytes(offered, build, _commit(), published, len(body),
                                       hashlib.sha256(body).hexdigest())
    signer = os.urandom(32) if breakage == "bad-signature" else seed
    (folder / "offer.json").write_bytes(meta)
    (folder / "offer.sig").write_bytes(update_offer.sign_offer(signer, KEY_ID, meta))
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
    p_pub.add_argument("--break", dest="breakage", default="",
                       choices=["", "bad-signature", "changed-bytes", "wrong-channel"])
    args = parser.parse_args()
    if args.command == "init":
        init(args.lab)
    else:
        publish(args.lab, args.exe, args.channel, args.build, args.breakage)


if __name__ == "__main__":
    main()
