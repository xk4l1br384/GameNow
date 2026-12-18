"""Optional Chromium check for issue #45: python tests/browser/screensaver_click.py.

One click on the artwork screensaver, or on the plain dark screen that follows it, wakes the
launcher and does nothing else: the tile under the pointer isn't launched, the selection stays
where it was, and a second click straight after (a double click) is dropped. A later click
works normally. Moving the mouse doesn't wake the screen, and a key used to wake still does
nothing else. Uses the mock preview with a fake clock (no Windows, no WebView2). Requires
Python Playwright and Chromium; CHROMIUM_PATH can select an installed browser.
"""

import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

MINUTE = 60_000


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def calls(page):
    return page.evaluate("window.__calls.slice()")


def selection(page):
    return page.evaluate("""() => {
      const card = document.querySelector('.card.focus');
      const tab = document.querySelector('#rail .tab.active, #rail .tab.focus');
      return [card ? card.dataset.i : null, tab ? tab.dataset.section : null];
    }""")


def card_centre(page):
    box = page.locator("#row .card, #shelves .card").first.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def check(browser, url, width, height, query):
    page = browser.new_page(viewport={"width": width, "height": height})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.clock.install()
        page.add_init_script("""localStorage.setItem('gn.boot', '{"mode":"off"}'); localStorage.setItem('gn.intro', '"no"')""")
        page.goto(f"{url}/preview.html?{query}")
        page.wait_for_function("window.gn && document.querySelector('.card')")
        page.evaluate("""() => {
          const api = window.pywebview.api;
          window.__calls = [];
          const real = api.activate;
          api.activate = (id) => { window.__calls.push(id); return real(id); };
        }""")
        x, y = card_centre(page)
        before = selection(page)

        # Ten idle minutes start the artwork screensaver. Moving the mouse doesn't end it.
        page.clock.run_for(10 * MINUTE + 11_000)
        assert page.locator("#ambient").is_visible()
        page.mouse.move(x - 40, y - 40)
        page.mouse.move(x, y)
        assert page.locator("#ambient").is_visible()

        # One click wakes it; the tile under the pointer isn't launched and nothing moves.
        # A second click straight after is dropped.
        page.mouse.click(x, y)
        assert page.locator("#ambient").is_hidden()
        page.mouse.click(x, y)
        page.mouse.dblclick(x, y)
        page.clock.run_for(100)
        assert calls(page) == [], calls(page)
        assert selection(page) == before, (selection(page), before)

        # The next deliberate click works normally.
        page.clock.run_for(500)
        page.mouse.click(x, y)
        page.clock.run_for(100)
        assert len(calls(page)) == 1, calls(page)
        page.clock.run_for(3000)   # the mock game "runs" and GameNow comes back
        page.evaluate("window.__calls.length = 0")
        before = selection(page)

        # After the hour of artwork comes the plain dark screen; a click wakes it the same way.
        page.clock.run_for(71 * MINUTE)
        assert page.locator("#dim").is_visible()
        assert page.locator("#ambient").is_hidden()
        page.mouse.click(x, y)
        assert page.locator("#dim").is_hidden()
        page.mouse.click(x, y)
        page.clock.run_for(100)
        assert calls(page) == [], calls(page)
        assert selection(page) == before, (selection(page), before)

        # A key used to wake does nothing else (unchanged).
        page.clock.run_for(10 * MINUTE + 11_000)
        assert page.locator("#ambient").is_visible()
        page.keyboard.press("Enter")
        page.clock.run_for(100)
        assert page.locator("#ambient").is_hidden()
        assert calls(page) == [], calls(page)
        assert selection(page) == before, (selection(page), before)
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
                for width, height, query in [(1280, 720, "text=normal"), (1920, 1080, "text=larger")]:
                    check(browser, f"http://127.0.0.1:{server.server_port}", width, height, query)
                    print(f"PASS: {width}x{height}, {query}")
                browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
