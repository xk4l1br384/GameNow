"""Optional Chromium smoke check: python tests/browser/games_grid.py.

Requires Python Playwright and Chromium; CHROMIUM_PATH can select an installed
browser. Runs against the mock preview only, with no Windows or account access.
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


def check_focus(page, index, *, row_aligned=False):
    card = page.locator("#row .card.focus")
    card.wait_for()
    assert card.count() == 1
    assert int(card.get_attribute("data-i")) == index
    geom = card.evaluate("""async card => {
      const grid = card.parentElement;
      const animations = [...grid.querySelectorAll(".card")].flatMap(tile => tile.getAnimations());
      await Promise.allSettled(animations.map(animation => animation.finished));
      const bounds = grid.getBoundingClientRect();
      const focused = card.getBoundingClientRect();
      return {
        top: focused.top - bounds.top,
        bottom: bounds.bottom - focused.bottom,
        gutter: parseFloat(getComputedStyle(grid).scrollPaddingTop),
        columns: Number(grid.style.getPropertyValue('--columns')),
        scrollX: grid.scrollLeft,
        previousRowsVisible: [...grid.querySelectorAll('.card')].some(earlier => {
          const rect = earlier.getBoundingClientRect();
          return rect.top < focused.top - 10 && rect.top < bounds.top && rect.bottom > bounds.top + 1;
        }),
      };
    }""")
    assert geom["top"] >= -1 and geom["bottom"] >= -1, geom
    assert geom["scrollX"] == 0, geom
    if row_aligned:
        # Allow the small visual transform of the focused card.
        assert abs(geom["top"] - geom["gutter"]) <= 10, geom
        assert not geom["previousRowsVisible"], geom
    return geom["columns"]


def check_grid(browser, url, width, height, text, count):
    page = browser.new_page(viewport={"width": width, "height": height})
    try:
        page.add_init_script("""localStorage.setItem('gn.boot', '{"mode":"off"}'); localStorage.setItem('gn.intro', '"no"')""")
        page.goto(f"{url}/preview.html?games={count}&text={text}")
        page.locator('[data-section="games"]').click()
        # Enter library controls, then the game grid, using the keyboard input path.
        page.keyboard.press("ArrowDown")
        page.keyboard.press("ArrowDown")
        columns = check_focus(page, 0)
        page.keyboard.press("ArrowDown")
        check_focus(page, columns, row_aligned=True)
        page.keyboard.press("ArrowRight")
        index = min(columns + 1, count - 1)
        check_focus(page, index, row_aligned=True)
        if count > 2 * columns:
            page.keyboard.press("ArrowDown")
            check_focus(page, index + columns, row_aligned=True)
            page.keyboard.press("ArrowUp")
            check_focus(page, index, row_aligned=True)
        page.keyboard.press("Tab")
        page.keyboard.press("Shift+Tab")
        check_focus(page, index)
        page.keyboard.press("ArrowUp")
        check_focus(page, index % columns)
        if count > 2 * columns:
            page.keyboard.press("ArrowDown")
            page.set_viewport_size({"width": 1100, "height": 900})
            page.wait_for_function("""document.querySelector('#row')
              .style.getPropertyValue('--columns') === '5'""")
            check_focus(page, index)
            page.set_viewport_size({"width": width, "height": height})
            page.wait_for_function("""document.querySelector('#row')
              .style.getPropertyValue('--columns') === '7'""")
            check_focus(page, index)
            selection = page.locator("#row .focus .label").inner_text()
            page.locator('#libraryTools [data-tool="1"]').click()
            page.keyboard.press("ArrowDown")
            assert page.locator("#row .focus .label").inner_text() == selection
            page.locator('#libraryTools [data-tool="2"]').click()
            assert page.locator("#row .card").count() < count
            page.keyboard.press("ArrowDown")
            focused = page.locator("#row .card.focus")
            check_focus(page, int(focused.get_attribute("data-i")))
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
                for width, height in [(1280, 720), (1920, 1080)]:
                    for text in ("normal", "larger"):
                        for count in (8, 150):
                            check_grid(browser, f"http://127.0.0.1:{server.server_port}",
                                       width, height, text, count)
                            print(f"PASS: {width}x{height}, {text} text, {count} games")
                browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
