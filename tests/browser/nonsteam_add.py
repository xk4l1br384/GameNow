"""Optional mock-UI check for #41; controller events go through the production onInput handler."""
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


def check(browser, url, width, height, theme):
    page = browser.new_page(viewport={"width": width, "height": height})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.add_init_script("""localStorage.setItem('gn.boot', '{"mode":"off"}'); localStorage.setItem('gn.intro', '"no"')""")
    page.goto(url + "?games=0&" + theme)
    page.wait_for_function("window.gn && document.querySelector('.card')")
    page.evaluate(r"""() => {
        const api = window.pywebview.api;
        const state = api.state;
        const add = api.add_tile;
        const activate = api.activate;
        window.saved = [];
        window.activated = [];
        api.state = async () => ({...await state(), gameScanFolder: 'D:\\Games'});
        api.add_tile = (...args) => {
          window.saved.push(args);
          if (window.saved.length === 1) {
            return Promise.resolve({ok: false, message: "GameNow couldn't save your library. Try again."});
          }
          return add(...args);
        };
        api.activate = id => { window.activated.push(id); return activate(id); };
        return window.gn.refresh();
    }""")

    def keys(*inputs):
        for key in inputs:
            page.evaluate("key => window.gn.onInput(key)", key)

    def open_add():
        keys("a")
        expect(page.locator("#modal h3")).to_have_text("Add game")

    try:
        # Switch by the same handler used for physical controller input.
        for _ in range(6):
            if page.locator('#rail [data-section="utilities"].active').count():
                break
            keys("rb")
        expect(page.locator('#rail [data-section="utilities"].active')).to_have_count(1)
        focused_card = page.locator("#row .card.focus")
        if not focused_card.count():
            keys("down")
        for _ in range(6):
            index = int(focused_card.get_attribute("data-i"))
            if index == 0:
                break
            keys("left" if index < 5 else "up")
        expect(page.locator("#row .card.focus")).to_contain_text("Add game")
        open_add()
        keys("down", "a")
        expect(page.locator("#modal h3")).to_have_text("Add non-Steam game")
        expect(page.locator("#modal .picker-item.focus")).to_contain_text("Scan a folder")
        keys("a")
        expect(page.locator("#modal h3")).to_have_text("Find a non-Steam game")
        keys("a")
        expect(page.locator("#modal .picker-item.focus")).to_contain_text("Example Game")
        keys("a")
        expect(page.locator("#f-path")).to_have_value(r"D:\Games\Example\Game.exe")
        expect(page.locator("#f-name")).to_have_value("Example Game")
        # Back preserves the selection and does not write a shortcut.
        keys("b")
        expect(page.locator("#modal .picker-item.focus")).to_contain_text("Example Game")
        assert page.evaluate("window.saved.length") == 0
        keys("a", "up", "a")
        expect(page.locator("#modal .osk")).to_be_visible()
        keys("b", "down", "a")
        expect(page.locator("#toast")).to_contain_text("Try again")
        expect(page.locator("#f-name")).to_have_value("Example Game")
        state = page.evaluate("window.pywebview.api.state()")
        assert not any(x["name"] == "Example Game" for x in state["items"]["games"])
        keys("a")
        expect(page.locator("#modal")).to_be_hidden()
        assert page.evaluate("window.saved") == [["nonsteam", r"D:\Games\Example\Game.exe", "Example Game", ""]] * 2
        state = page.evaluate("window.pywebview.api.state()")
        assert sum(x["name"] == "Example Game" for x in state["items"]["games"]) == 1
        assert page.evaluate("window.activated") == ["action:add"]

        # The existing Program option still opens its ordinary picker.
        open_add()
        keys("down", "down", "a")
        expect(page.locator("#modal h3")).to_have_text("Add program")
        keys("b", "b")
        expect(page.locator("#modal")).to_be_hidden()
        assert not errors, errors
    finally:
        page.close()


def main():
    root = Path(__file__).resolve().parents[2] / "gamenow" / "web"
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(root))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
                for width, height, theme in [(1280, 720, "text=normal"), (1920, 1080, "text=larger&contrast=high")]:
                    check(browser, f"http://127.0.0.1:{server.server_port}/preview.html", width, height, theme)
                    print(f"PASS {width}x{height}: controller-style scan, confirm, save and Back")
                browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
