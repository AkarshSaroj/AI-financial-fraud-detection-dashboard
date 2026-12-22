"""Open every page of the app in headless Chrome, look for errors, and save the README screenshots.

Start the app first:   .venv/bin/streamlit run app/streamlit_app.py --server.headless true --server.port 8599
Then run:              .venv/bin/python scripts/16_check_app.py [folder for screenshots]
"""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from _common import FIGURES

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else FIGURES
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
    for name in ["overview", "queue", "simulator", "monitoring"]:
        page.goto("http://localhost:8599/" + ("" if name == "overview" else name))
        page.wait_for_selector("h2", timeout=60_000)
        page.wait_for_function("!document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=60_000)
        page.wait_for_timeout(2500)
        errors = page.locator("[data-testid='stException']").count()
        page.screenshot(path=folder / f"app_{name}.png")
        print(name, page.locator("h2").first.inner_text(), "| errors:", errors)
        assert errors == 0
    browser.close()
