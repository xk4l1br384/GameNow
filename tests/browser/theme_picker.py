"""Chromium preview test; not a Windows or physical-controller test."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os

from playwright.sync_api import expect, sync_playwright


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def run(browser, origin, size, extra, shot_dir):
    page = browser.new_page(viewport=dict(zip(("width", "height"), size)))
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("""localStorage.setItem('gn.boot','{"mode":"off"}'); localStorage.setItem('gn.intro','"no"')""")
    page.goto(origin + "/preview.html?theme=light&" + extra)
    page.wait_for_function("window.gn && document.querySelector('.card')")
    pad = lambda name: page.evaluate("(name) => window.gn.onInput(name)", name)
    selected = lambda: page.locator(".set-row.focus .name").text_content()
    modal = page.locator("#modal")
    body = page.locator("body")

    # Gamepad events through the app bridge, not mouse interaction.
    pad("lb")  # Home wraps backwards to Settings.
    for _ in range(18):
        pad("down")
        if selected() == "Theme":
            break
    assert selected() == "Theme"
    pad("a")
    expect(modal).to_be_visible()
    expect(modal.get_by_role("heading", name="Theme")).to_be_visible()
    expect(modal.locator("button.focus")).to_contain_text("Light")
    pad("down")
    expect(body).to_have_attribute("data-theme", "night-shift")
    assert page.evaluate("async () => (await window.pywebview.api.state()).theme") == "light"
    if shot_dir:
        page.screenshot(animations="disabled", path=str(Path(shot_dir) / f"{size[0]}-night-shift-picker.png"))
    pad("down")
    expect(body).to_have_attribute("data-theme", "signal-run")
    pad("b")
    expect(modal).to_be_hidden()
    expect(body).to_have_attribute("data-theme", "light")
    assert selected() == "Theme"

    pad("a")
    pad("down")
    pad("down")
    # Report a denied write faithfully; do not claim it was applied.
    page.evaluate("""() => {
      const api=window.pywebview.api;
      window.realActivate=api.activate;
      api.activate=id => id.startsWith('action:theme-apply:') ?
        Promise.resolve({ok:false,message:'Theme was not written.'}) : window.realActivate(id);
    }""")
    pad("a")
    expect(modal.get_by_role("alert")).to_have_text("Theme was not written.")
    assert page.evaluate("async () => (await window.pywebview.api.state()).theme") == "light"
    page.evaluate("() => { window.pywebview.api.activate = window.realActivate; }")
    pad("a")
    expect(modal).to_be_hidden()
    expect(body).to_have_attribute("data-theme", "signal-run")
    expect(page.locator(".set-row.focus")).to_contain_text("Signal Run")
    assert page.evaluate("async () => (await window.pywebview.api.state()).theme") == "signal-run"
    if "contrast=high" in extra:
        expect(body).to_have_attribute("data-contrast", "high")
        expect(body).to_have_attribute("data-text", "larger")
        expect(body).to_have_attribute("data-motion", "reduce")
        expect(body).to_have_css("background-color", "rgb(0, 0, 0)")
    # Confirm the independent native-window markup consumes the same persisted theme
    # through its own look fixture, including accessibility when enabled.
    page.goto(origin + "/menu-preview.html?theme=signal-run&" + extra)
    expect(page.locator("#prism-hud")).to_have_attribute("data-theme", "signal-run")
    if "contrast=high" in extra:
        expect(page.locator("#prism-hud")).to_have_attribute("data-contrast", "high")
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2] / "gamenow" / "web"
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(root))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
                for size, extra in [((1280, 720), ""), ((1920, 1080), "text=larger&contrast=high&motion=reduce"),
                                    ((3840, 2160), "")]:
                    run(browser, f"http://127.0.0.1:{server.server_port}", size, extra, os.getenv("THEME_SHOT_DIR"))
                    print(f"PASS {size[0]}x{size[1]} {extra}")
                browser.close()
        finally:
            server.shutdown()
