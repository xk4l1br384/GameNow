"""Set up the isolated in-app update lab (issue #22, D-71). Test copies only, no network.

    python tools/update_lab.py init C:\\lab
    python tools/update_lab.py publish C:\\lab path\\to\\GameNow-Obsidian-Preview.exe --build 901
    python tools/update_lab.py publish C:\\lab other.exe --build 902 --full-release
    python tools/update_lab.py publish C:\\lab other.exe --build 903 --break changed-bytes

The lab stands in for GitHub: releases.json is a GitHub "list releases" answer and each
release's files sit in <lab>/<tag>/. publish adds a release the way the build workflow does
(a pre-release unless --full-release, so Preview by default). --break makes a deliberately bad
release for the failure checks in VALIDATION.md:

    changed-bytes      one byte of the copied exe changed after its checksum was written
    bad-checksum       SHA256.txt that isn't a checksum line for the exe
    checksum-mismatch  GitHub's own digest for the exe disagrees with SHA256.txt
    no-checksum        no SHA256.txt (the release is not a GameNow build and is ignored)

Then start the copy under test with GAMENOW_UPDATE_LAB set to the lab folder, in a disposable
Windows profile.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gamenow import update_offer  # noqa: E402

BREAKS = ["", "changed-bytes", "bad-checksum", "checksum-mismatch", "no-checksum"]


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "0" * 40


def init(lab: Path) -> None:
    lab.mkdir(parents=True, exist_ok=True)
    if not (lab / "releases.json").exists():
        (lab / "releases.json").write_text("[]", encoding="utf-8")
    print(f"Lab ready in {lab}. Start the build under test with GAMENOW_UPDATE_LAB={lab.resolve()}")


def publish(lab: Path, exe: Path, build: int, full_release: bool, breakage: str) -> str:
    commit = _commit()
    tag = update_offer.tag_for(build, commit)
    folder = lab / tag
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / update_offer.ASSET_NAME
    shutil.copyfile(exe, target)
    body = target.read_bytes()
    digest = hashlib.sha256(body).hexdigest()
    entry = update_offer.release_entry(tag, len(body), prerelease=not full_release, commit=commit,
                                       published=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    checksum = update_offer.checksum_line(digest)
    if breakage == "bad-checksum":
        checksum = b"not a checksum\n"
    elif breakage == "checksum-mismatch":
        entry["assets"][0]["digest"] = "sha256:" + hashlib.sha256(b"something else").hexdigest()
    if breakage == "no-checksum":
        entry["assets"] = entry["assets"][:1]
    else:
        (folder / update_offer.CHECKSUM_NAME).write_bytes(checksum)
    if breakage == "changed-bytes":
        changed = bytearray(body)
        changed[len(changed) // 2] ^= 0xFF
        target.write_bytes(bytes(changed))
    releases = json.loads((lab / "releases.json").read_text(encoding="utf-8"))
    releases = [r for r in releases if r.get("tag_name") != tag]
    releases.insert(0, entry)        # GitHub lists the newest first
    (lab / "releases.json").write_text(json.dumps(releases, indent=2), encoding="utf-8")
    kind = "full release (Stable and Preview)" if full_release else "pre-release (Preview)"
    print(f"Published build {build} as a {kind}" + (f" ({breakage})" if breakage else "") + f" in {folder}")
    return tag


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p_init = sub.add_parser("init")
    p_init.add_argument("lab", type=Path)
    p_pub = sub.add_parser("publish")
    p_pub.add_argument("lab", type=Path)
    p_pub.add_argument("exe", type=Path)
    p_pub.add_argument("--build", type=int, required=True)
    p_pub.add_argument("--full-release", action="store_true", help="publish as a full release (Stable)")
    p_pub.add_argument("--break", dest="breakage", default="", choices=BREAKS)
    args = parser.parse_args()
    if args.command == "init":
        init(args.lab)
    else:
        if not 0 < args.build < 10 ** 9:
            parser.error("--build must be 1 to 999999999")
        publish(args.lab, args.exe, args.build, args.full_release, args.breakage)


if __name__ == "__main__":
    main()
