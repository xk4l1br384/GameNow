"""Optional Chromium check for issue #32: python tests/browser/build_stamp.py.

The build stamp under the GameNow logo shows the stamp from a real Api state, sits inside the
top bar without overlapping the section tabs, adds no horizontal overflow, is never a focus
target, and leaves the tabs where they were. Runs at 720p, 1080p, 1440p and 4K with normal and
Larger text, Light and high contrast. Mock bridge only (no Windows, no WebView2). Requires
Python Playwright and Chromium; CHROMIUM_PATH can select an installed browser. STAMP_SHOT_DIR
saves screenshots of the top bar.
"""

import json
import os
import sys
import tempfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from playwright.sync_api import sync_playwright  # noqa: E402

from gamenow import build_info  # noqa: E402
from gamenow.api import Api  # noqa: E402

WEB = Path(__file__).resolve().parents[2] / "gamenow" / "web"
SHA = "b2d7d26c0ffee0000000000000000000deadbeef"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def real_state():
    with tempfile.TemporaryDirectory() as tmp, \
            mock.patch.object(build_info, "BUILD_ID", SHA), mock.patch.object(build_info, "BUILD_NUMBER", 142), \
            mock.patch.object(build_info, "BUILD_TIME", "2026-12-12T15:40:00Z"):
        return Api(config_path=Path(tmp) / "config.json", start_threads=False).state()


BRIDGE = """(state) => {
  const ok = (v) => Promise.resolve(v);
  window.pywebview = { api: new Proxy({ state: () => ok(state) }, {
    get: (t, k) => (k in t ? t[k] : () => ok({ refresh: false })) }) };
  localStorage.setItem('gn.boot', '{"mode":"off"}'); localStorage.setItem('gn.intro', '"no"');
}"""

MEASURE = """() => {
  const box = (sel) => { const r = document.querySelector(sel).getBoundingClientRect();
    return { top: r.top, bottom: r.bottom, left: r.left, right: r.right }; };
  const s = document.getElementById('buildStamp');
  return { text: s.textContent, hidden: s.hidden, tabindex: s.getAttribute('tabindex'),
    stamp: box('#buildStamp'), tabs: box('#rail'), bar: box('.topbar'),
    clipped: s.scrollWidth > s.clientWidth + 1, overflowX: document.documentElement.scrollWidth > innerWidth };
}"""


def check(browser, url, state, width, height, text, theme, contrast, scale=1):
    page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=scale)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.add_init_script(f"({BRIDGE})({json.dumps(state)})")
        page.goto(f"{url}/index.html?boot=off")
        page.wait_for_function("window.gn && document.getElementById('buildStamp').textContent")
        page.evaluate("""([t, th, c]) => { document.body.dataset.text = t; document.body.dataset.theme = th;
                          document.body.dataset.contrast = c; }""", [text, theme, contrast])
        page.wait_for_timeout(150)
        m = page.evaluate(MEASURE)
        tag = f"{width}x{height}@{scale}x {text} {theme} {contrast}"
        assert m["text"].startswith("Build 142 · ") and "2026" in m["text"], (tag, m["text"])
        assert not m["hidden"] and m["tabindex"] is None, (tag, m)
        assert m["stamp"]["bottom"] <= m["bar"]["bottom"] + 0.5, (tag, "stamp below the top bar", m)
        assert m["stamp"]["right"] < m["tabs"]["left"], (tag, "stamp reaches the tabs", m)
        assert not m["clipped"] and not m["overflowX"], (tag, "clipped or overflow", m)
        before = m["tabs"]
        page.evaluate("document.getElementById('buildStamp').hidden = true")
        after = page.evaluate(MEASURE)["tabs"]
        assert abs(before["top"] - after["top"]) < 0.5, (tag, "tabs moved", before, after)
        page.evaluate("document.getElementById('buildStamp').hidden = false")
        # Controller focus walks the tabs and the row only; the stamp is never focused.
        for key in ("up", "up", "left", "left", "right", "down", "down"):
            page.evaluate(f"window.gn.onInput('{key}')")
            assert not page.evaluate("document.querySelector('#buildStamp.focus, #buildStamp:focus')"), tag
        if os.environ.get("STAMP_SHOT_DIR"):
            page.screenshot(path=str(Path(os.environ["STAMP_SHOT_DIR"]) / f"{width}-{scale}-{text}-{theme}-{contrast}.png"),
                            clip={"x": 0, "y": 0, "width": width, "height": int(m["bar"]["bottom"]) + 40})
        assert not errors, (tag, errors)
        print("ok", tag, "|", m["text"])
    finally:
        page.close()


def main():
    state = real_state()
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(WEB)))
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with sync_playwright() as p:
            opts = {"executable_path": os.environ["CHROMIUM_PATH"]} if os.environ.get("CHROMIUM_PATH") else {}
            browser = p.chromium.launch(**opts)
            for width, height in ((1280, 720), (1920, 1080), (2560, 1440), (3840, 2160)):
                for text, theme, contrast in (("normal", "obsidian", "normal"), ("large", "obsidian", "normal"),
                                              ("large", "light", "high")):
                    check(browser, url, state, width, height, text, theme, contrast)
            # Windows display scaling: 1920x1080 at 150% is a 1280x720 CSS viewport at 1.5 device pixels.
            check(browser, url, state, 1280, 720, "large", "obsidian", "normal", scale=1.5)
            browser.close()
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
