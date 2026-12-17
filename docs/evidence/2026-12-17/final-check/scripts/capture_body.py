"""Capture the exact /diagnose request body the live web app sends for one photo."""
import sys
from playwright.sync_api import sync_playwright
PHOTO, OUT = sys.argv[1], sys.argv[2]
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    pg = b.new_context(viewport={"width": 430, "height": 900}, locale="en-GB").new_page()
    pg.goto("https://d2goi3b8ejbbxq.cloudfront.net/#report", wait_until="networkidle"); pg.wait_for_timeout(800)
    if pg.locator("#storage-ok").count() and pg.locator("#storage-ok").is_visible(): pg.click("#storage-ok")
    pg.fill("#location", "Rumah Bada, Batang Ai"); pg.select_option("#scope", "single_house")
    pg.fill("#symptoms", "Everything is working normally."); pg.fill("#weather_usage", "Sunny weather. Normal use.")
    pg.set_input_files("#photo", [PHOTO]); pg.wait_for_timeout(1500)
    with pg.expect_request(lambda r: "/diagnose" in r.url and r.method == "POST", timeout=60000) as r:
        pg.click("#submit-report")
    open(OUT, "w", encoding="utf-8").write(r.value.post_data)
    print("saved", len(r.value.post_data), "bytes")
