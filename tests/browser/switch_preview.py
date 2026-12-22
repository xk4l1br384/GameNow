"""Run with python tests/browser/switch_preview.py. Fake bridge, no native calls."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parents[2] / "gamenow/web"
MOCK = """
window.calls = [];
const state = async () => ({
  look: { textSize: 'larger', highContrast: true },
  items: [{id:'switcher', label:'Switch to', children:
    Array.from({length:8}, (_,i) => ({
      id:'switch', label:'Application ' + i, arg:String(i+1), previewToken:'demo'
    }))}]
});
const action = async (id, arg) => {
  calls.push([id, id === 'switch-preview' ? JSON.parse(arg) : arg]);
  return {};
};
window.pywebview = {api: {state,action,menu_state:state,menu_action:action}};
"""


def run(browser, inline, w, h):
    page = browser.new_page(viewport={"width": w, "height": h})
    page.set_default_timeout(3000)
    page.add_init_script(MOCK)
    # Use the shared menu markup with the desired host before menu.js initializes.
    markup = (WEB / "menu.html").read_text(encoding="utf-8")
    markup = markup.replace('data-inline="no"', f'data-inline="{inline}"')
    page.route("https://switch.test/**", lambda route: route.fulfill(
        content_type="text/html", body=markup) if route.request.url.endswith("/menu.html")
        else route.fulfill(path=WEB / route.request.url.rsplit("/", 1)[-1]))
    page.goto("https://switch.test/menu.html")
    page.evaluate("window.ov.open()")
    page.wait_for_selector('[data-key="switcher"]')
    page.evaluate("ov.onInput('a'); ov.onInput('a')")
    page.wait_for_function("calls.some(([k,a])=>k==='switch-preview' && a.id==='1')")
    page.evaluate("for(let i=0;i<7;i++) ov.onInput('down')")
    page.wait_for_function("calls.at(-1)[1].id==='8'")
    x, y, right, bottom = page.evaluate("calls.at(-1)[1].box")
    assert 0 <= x < right <= 1 and 0 <= y < bottom <= 1
    page.evaluate("ov.onInput('a')")
    assert page.evaluate("calls.some(([k,a])=>k==='switch' && a==='8')")
    page.evaluate("ov.onInput('b')")
    page.wait_for_function("calls.at(-1)[1].id===''")
    page.evaluate("ov.onInput('a')")
    page.wait_for_function("calls.at(-1)[1].id==='1'")
    page.evaluate("ov.close()")
    assert page.evaluate("calls.at(-1)[1].id===''")
    page.close()
    print("PASS", inline, w, h)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        for host, width, height in [("no", 960, 320), ("yes", 1280, 720), ("yes", 1920, 1080)]:
            run(browser, host, width, height)
        browser.close()
