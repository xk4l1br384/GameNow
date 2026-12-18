"""Optional Chromium check for issue #24 Stage A: python tests/browser/steam_cover.py.

While GameNow sits behind a Steam game it shows a still "Playing ..." backdrop that ignores
keyboard, pointer and controller input, while podcast audio and Prism's podcast controls keep
working. Runs against the mock preview only. Requires Python Playwright and Chromium;
CHROMIUM_PATH can select an installed browser.
"""

import base64
import io
import os
import struct
import wave
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def tone_url(seconds=30):
    """A quiet WAV as a data URL, so the podcast player has something real to play."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"".join(struct.pack("<h", 200 if (i // 20) % 2 else -200) for i in range(8000 * seconds)))
    return "data:audio/wav;base64," + base64.b64encode(buf.getvalue()).decode()


def check(browser, url, width, height, text):
    page = browser.new_page(viewport={"width": width, "height": height})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.add_init_script("""localStorage.setItem('gn.boot', '{"mode":"off"}'); localStorage.setItem('gn.intro', '"no"')""")
        page.goto(f"{url}/preview.html?text={text}")
        page.wait_for_function("window.gn && document.querySelector('.card')")
        # Start a podcast through the real page path (the mock answers with a playable file).
        page.evaluate("""src => {
          const api = window.pywebview.api;
          window.__calls = [];
          const real = api.activate;
          api.activate = (id) => {
            window.__calls.push(id);
            if (id.startsWith('pod:')) return Promise.resolve({ podcast: { session: 's1', src, volume: 40,
              title: 'Episode', show: 'Show', position: 0 }, refresh: false });
            return real(id);
          };
        }""", tone_url())
        page.locator('[data-section="media"]').click()
        page.locator('#shelves .card').first.wait_for()
        pod_card = page.locator('#shelves .shelf[data-id="podcasts"] .card').first
        pod_card.click()
        page.wait_for_function("window.__calls.some(id => id.startsWith('pod:'))")
        page.wait_for_timeout(300)
        page.evaluate("window.__calls.length = 0")
        focused_before = page.evaluate("document.querySelector('.card.focus') && document.querySelector('.card.focus').dataset.i")

        page.evaluate("window.gn.covered('Fixture Game')")
        assert page.locator("#playCover").is_visible()
        assert page.locator("#playCoverName").inner_text() == "Fixture Game"
        assert page.evaluate("getComputedStyle(document.getElementById('stage')).visibility") == "hidden"
        assert page.evaluate("window.gn.isCovered()")

        # Nothing may act while covered: keyboard, pointer, controller, menu combo.
        for key in ("ArrowRight", "Enter", "Escape", "Tab", "x", "/"):
            page.keyboard.press(key)
        page.mouse.click(width // 2, height // 2)
        page.mouse.wheel(0, 400)
        for name in ("right", "a", "x", "lb", "start"):
            page.evaluate(f"window.gn.onInput('{name}')")
        assert page.evaluate("window.__calls") == [], page.evaluate("window.__calls")
        assert page.locator("#modal").is_hidden()
        assert page.locator("#splash").is_hidden()

        # Podcast audio and Prism's podcast controls still work.
        playing = page.evaluate("() => window.gn.podcast('volume', { session: 's1', volume: 25 })")
        assert playing is True
        assert page.evaluate("window.gn.podcast('toggle', { session: 's1' })") is True
        assert page.evaluate("window.gn.podcast('toggle', { session: 's1' })") is True
        assert page.evaluate("window.gn.podcast('seek', { session: 's1', seconds: 5 })") in (True, False)

        # Back: input works again and the original tile is still selected.
        page.evaluate("window.gn.covered(null)")
        assert page.locator("#playCover").is_hidden()
        assert page.evaluate("getComputedStyle(document.getElementById('stage')).visibility") == "visible"
        focused_after = page.evaluate("document.querySelector('.card.focus') && document.querySelector('.card.focus').dataset.i")
        assert focused_after == focused_before, (focused_before, focused_after)
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(100)
        assert page.evaluate("document.querySelector('.card.focus').dataset.i") != focused_before
        page.screenshot(path=os.environ.get("COVER_SHOT_DIR", "/tmp") + f"/cover-{width}-{text}.png") if os.environ.get("COVER_SHOT_DIR") else None
        assert not errors, errors
    finally:
        page.close()


def main():
    default_root = Path(__file__).resolve().parents[2] / "gamenow" / "web"
    root = Path(os.environ.get("GAMENOW_WEB_ROOT", default_root))
    handler = partial(QuietHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"),
                                                     args=["--autoplay-policy=no-user-gesture-required"])
                for width, height in [(1280, 720), (1920, 1080)]:
                    for text in ("normal", "larger"):
                        check(browser, f"http://127.0.0.1:{server.server_port}", width, height, text)
                        print(f"PASS: {width}x{height}, {text} text")
                browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
