"""Optional Chromium check for issue #28: python tests/browser/escape_keys.py.

On the launcher page a tap of Escape asks for the Control Centre when the key is let go, and
holding it for three seconds asks for Exit GameNow once. Auto-repeat, focus loss and dialogs
are covered, and controller navigation and Backspace (Back) keep working. Runs against the
mock preview only (no Windows, no WebView2). Requires Python Playwright and Chromium;
CHROMIUM_PATH can select an installed browser. ESC_SHOT_DIR saves screenshots of the bar.
"""

import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def calls(page):
    return page.evaluate("window.__calls.filter(id => id === 'action:controlcentre' || id === 'action:exit')")


def check(browser, url, width, height, query):
    page = browser.new_page(viewport={"width": width, "height": height})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.add_init_script("""localStorage.setItem('gn.boot', '{"mode":"off"}'); localStorage.setItem('gn.intro', '"no"')""")
        page.goto(f"{url}/preview.html?{query}")
        page.wait_for_function("window.gn && document.querySelector('.card')")
        page.evaluate("""() => {
          const api = window.pywebview.api;
          window.__calls = [];
          const real = api.activate;
          api.activate = (id) => {
            window.__calls.push(id);
            if (id === 'action:controlcentre' || id === 'action:exit') return Promise.resolve({ refresh: false });
            return real(id);
          };
        }""")
        reset = lambda: page.evaluate("window.__calls.length = 0")

        # Tap: nothing on the press, the Control Centre on release.
        page.keyboard.down("Escape")
        page.wait_for_timeout(150)
        assert calls(page) == [], calls(page)
        assert not page.locator("#holdExit").evaluate("e => e.classList.contains('show')")
        page.keyboard.up("Escape")
        page.wait_for_timeout(100)
        assert calls(page) == ["action:controlcentre"], calls(page)
        reset()

        # Early release with auto-repeat: still one tap.
        page.keyboard.down("Escape")
        for _ in range(10):
            page.wait_for_timeout(100)
            page.keyboard.down("Escape")   # Playwright marks these as repeats
        assert page.locator("#holdExit").evaluate("e => e.classList.contains('show')")
        if os.environ.get("ESC_SHOT_DIR"):
            page.screenshot(path=f"{os.environ['ESC_SHOT_DIR']}/hold-{width}-{query.replace('&', '_')}.png")
        page.keyboard.up("Escape")
        page.wait_for_timeout(100)
        assert calls(page) == ["action:controlcentre"], calls(page)
        assert not page.locator("#holdExit").evaluate("e => e.classList.contains('show')")
        reset()

        # Focus loss cancels the hold: nothing on the threshold or the release.
        page.keyboard.down("Escape")
        page.wait_for_timeout(1000)
        page.evaluate("window.dispatchEvent(new Event('blur'))")
        page.wait_for_timeout(2500)
        page.keyboard.up("Escape")
        page.wait_for_timeout(100)
        assert calls(page) == [], calls(page)
        assert not page.locator("#holdExit").evaluate("e => e.classList.contains('show')")

        # Controller navigation and Backspace are unchanged.
        before = page.evaluate("document.querySelector('.card.focus').dataset.i")
        page.evaluate("window.gn.onInput('right')")
        page.wait_for_timeout(100)
        assert page.evaluate("document.querySelector('.card.focus').dataset.i") != before
        page.keyboard.press("Backspace")
        page.wait_for_timeout(100)
        assert page.locator("#rail .tab.focus").count() == 1
        page.evaluate("window.gn.onInput('down')")
        assert calls(page) == [], calls(page)

        # In a dialog Escape cancels it and doesn't open the Control Centre or start a hold.
        page.keyboard.press("/")
        page.wait_for_function("!document.getElementById('modal').classList.contains('hidden')")
        page.keyboard.down("Escape")
        page.wait_for_timeout(3300)
        page.keyboard.up("Escape")
        page.wait_for_timeout(100)
        assert page.locator("#modal").is_hidden()
        assert calls(page) == [], calls(page)

        # Hold: exit once at three seconds, no Control Centre, nothing more on release.
        page.keyboard.down("Escape")
        page.wait_for_timeout(2700)
        assert calls(page) == [], calls(page)
        page.wait_for_timeout(500)
        assert calls(page) == ["action:exit"], calls(page)
        page.wait_for_timeout(1500)
        page.keyboard.up("Escape")
        page.wait_for_timeout(100)
        page.keyboard.press("Escape")   # exit already asked for: nothing more
        page.wait_for_timeout(100)
        assert calls(page) == ["action:exit"], calls(page)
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
                browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
                for width, height, query in [(1280, 720, "text=normal"), (1280, 720, "text=larger"),
                                             (1920, 1080, "theme=light&contrast=high")]:
                    check(browser, f"http://127.0.0.1:{server.server_port}", width, height, query)
                    print(f"PASS: {width}x{height}, {query}")
                browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
