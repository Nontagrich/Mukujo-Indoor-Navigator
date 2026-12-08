"""Screenshot the running kiosk so the process deck can show the real product.

Drives the real UI rather than mocking it: the server on :8799 is the same FastAPI
app production runs, loaded with the same Grand Quartier data. Ollama and the TTS
backends are not running, which is fine — the deterministic layer answers and draws
routes without them, and that is what these frames are meant to show.

    python -X utf8 shoot_prototype.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8799"
# Must match export_prototype_images.SHOTS. These were different folders once, and the
# result was a re-shoot that changed nothing anybody could see.
OUT = Path(__file__).resolve().parent.parent / "outputs" / "prototype_shots"
OUT.mkdir(exist_ok=True)

# Kiosk hardware is portrait; shooting it at 16:9 would misrepresent the layout.
KIOSK = {"width": 1080, "height": 1560}
PHONE = {"width": 420, "height": 860}


def shot(page, name: str, wait: int = 1400) -> None:
    page.wait_for_timeout(wait)
    path = OUT / f"{name}.png"
    page.screenshot(path=str(path))
    print(f"  {path.name}")


def search(page, text: str) -> None:
    """The map search box: type, submit. This calls `/api/search`, NOT `/api/ask`.

    The search input lives on `.wayfind-page`, which is display:none until the map tab
    is selected — so a script that types straight into it silently drives a hidden field.

    Worth being explicit about what this path is: `runSearch` has no confidence gate, so it
    answers questions it should refuse and returns a place rather than an answer. That is a
    known weakness and one frame below documents it deliberately. Everything else should go
    through ask_assistant().
    """
    page.locator(".side-nav-btn").last.click()
    page.wait_for_selector(".wayfind-page input", state="visible", timeout=10000)
    box = page.locator(".wayfind-page input").first
    box.click()
    box.fill(text)
    page.keyboard.press("Enter")


def wait_for_panel(page, selector: str, timeout: int = 20000) -> None:
    """Block until an answer panel is actually on screen.

    `.suggestion-tray` and `.detail-sheet` are populated in the reveal's `afterReveal`
    callback, so they appear a variable delay after the request returns. Waiting on the
    element is the only way a frame is guaranteed to contain what its filename claims.
    """
    page.wait_for_selector(selector, state="visible", timeout=timeout)
    page.wait_for_timeout(900)  # let the open transition settle before the shutter


def ask_assistant(page, text: str) -> None:
    """The gated assistant path — `/api/ask`, confidence gate, answer text, detail cards.

    There is no text field wired to it: the only input on the kiosk is the map search box
    above. A visitor reaches the assistant with the mic or with one of the four quick-action
    buttons, and both end at `askQuick()`. This calls that same method on the mounted Vue
    instance, so the frames show the real handler rather than a fabricated screen.
    """
    page.evaluate(
        """async (q) => {
            const root = document.querySelector('#kioskApp');
            const app = root && root.__vue_app__;
            // Where the mounted instance lives differs between Vue 3 builds: this one leaves
            // `_instance` null and hangs the component off the container's vnode.
            const inst = (app && app._instance)
                || (app && app._container && app._container._vnode && app._container._vnode.component);
            const vm = inst && inst.proxy;
            if (!vm || typeof vm.askQuick !== 'function') {
                throw new Error('kiosk Vue instance not reachable — askQuick() unavailable');
            }
            await vm.askQuick(q);
        }""",
        text,
    )


with sync_playwright() as p:
    browser = p.chromium.launch()

    page = browser.new_page(viewport=KIOSK, device_scale_factor=2)
    page.goto(f"{BASE}/webapp/kiosk.html", wait_until="networkidle")
    shot(page, "01_home", 3000)

    search(page, "พาไป Tori Sushi หน่อยครับ")
    shot(page, "02_search_result", 3500)

    page.get_by_role("button", name="นำทาง").first.click()
    shot(page, "03_route_drawn", 4000)

    page.goto(f"{BASE}/webapp/kiosk.html", wait_until="networkidle")
    page.wait_for_timeout(2500)
    # Kept on the search path on purpose: this frame exists to show that the map search box
    # answers a question the assistant would refuse. Renamed from "refusal_english", which
    # claimed the opposite of what it captured.
    search(page, "where can I buy fresh lobster?")
    shot(page, "04_search_gate_bypass", 3500)

    page.goto(f"{BASE}/webapp/kiosk.html", wait_until="networkidle")
    page.wait_for_timeout(2500)
    ask_assistant(page, "where can I buy fresh lobster?")
    shot(page, "05_refusal_english", 3500)

    page.goto(f"{BASE}/webapp/kiosk.html", wait_until="networkidle")
    page.wait_for_timeout(2500)
    ask_assistant(page, "ผัดไทยกุ้งสด ราคาเท่าไหร่")
    wait_for_panel(page, ".detail-sheet")
    shot(page, "06_price_card", 600)

    page.goto(f"{BASE}/webapp/kiosk.html", wait_until="networkidle")
    page.wait_for_timeout(2500)
    # "มีร้านอาหารอะไรบ้าง" classifies as `search` and returns one best match with no
    # `show_units` action, so it never opened the unit tray the old caption claimed. A
    # request for a recommendation is what routes there — verified against /api/ask, which
    # returns intent=recommendation, action=show_units, 5 places.
    ask_assistant(page, "แนะนำร้านอาหารหน่อย")
    wait_for_panel(page, ".suggestion-tray")
    shot(page, "07_units", 600)

    page.close()

    # The phone hand-off renders the same route through the same map module.
    phone = browser.new_page(viewport=PHONE, device_scale_factor=3, is_mobile=True)
    phone.goto(f"{BASE}/webapp/mobile-route.html?from=unit_107&to=unit_014&lang=th",
               wait_until="networkidle")
    shot(phone, "08_phone_route", 4500)
    phone.close()

    browser.close()

print(f"\nwrote to {OUT}")
