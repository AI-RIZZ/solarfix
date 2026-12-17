import sys, os, glob, json, time, datetime
from playwright.sync_api import sync_playwright
PH, OUT, WHICH = sys.argv[1], sys.argv[2], sys.argv[3]
HOST = {"before": "d3c0d0jjon7nmo.cloudfront.net", "after": "d2goi3b8ejbbxq.cloudfront.net"}[WHICH]
TAG = {"before": "SECOND-STAGE APP · 8 Dec 2026", "after": "FINALISED APP · 17 Dec 2026"}[WHICH]
COL = {"before": "#7A2E1F", "after": "#17402F"}[WHICH]
BASE = "https://" + HOST; MYT = datetime.timezone(datetime.timedelta(hours=8))
def stamp(pg, label):
    t = datetime.datetime.now(MYT).strftime("%d %b %Y %H:%M:%S MYT")
    pg.evaluate("""([l,t,c]) => {let d=document.getElementById('__proof'); if(!d){d=document.createElement('div');d.id='__proof';document.body.appendChild(d);}
      d.style.cssText='position:fixed;left:0;right:0;bottom:0;z-index:2147483647;background:'+c+';color:#fff;font:600 12px Arial;padding:6px 10px;';
      d.textContent=l+' \\u00b7 '+t;}""", [label, t, COL]); return t
log = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    for f in sorted(glob.glob(os.path.join(PH, "*.jpg"))):
        n = os.path.basename(f).split(" ")[0]; name, expected = os.path.basename(f)[2:-4].split(" - ")
        pg = b.new_context(viewport={"width": 430, "height": 900}, device_scale_factor=2, locale="en-GB").new_page()
        pg.goto(BASE + "/#report", wait_until="networkidle"); pg.wait_for_timeout(800)
        if pg.locator("#storage-ok").count() and pg.locator("#storage-ok").is_visible(): pg.click("#storage-ok")
        pg.fill("#location", "Rumah Bada, Batang Ai")
        pg.select_option("#scope", "single_house")
        pg.fill("#symptoms", "Everything is working normally.")
        pg.fill("#weather_usage", "Sunny weather. Normal use.")
        pg.set_input_files("#photo", [f]); pg.wait_for_timeout(1500)
        status = pg.inner_text("#photo-status")
        t0 = time.time()
        with pg.expect_response(lambda r: "/diagnose" in r.url and r.request.method == "POST", timeout=60000) as r:
            pg.click("#submit-report")
        resp = r.value; secs = round(time.time() - t0, 1)
        try: body = resp.json()
        except Exception: body = {"raw": resp.text()[:500]}
        pg.wait_for_timeout(2500)
        head = pg.inner_text("#results")[:600] if pg.locator("#results").count() else ""
        diag = body.get("diagnosis") or {}
        photo = (body.get("technician_report") or {}).get("photo")
        t = stamp(pg, f"{TAG} · Judge photo {n}: {name} · expected: {expected} · HTTP {resp.status} · {HOST}")
        pg.locator("#results").first.scroll_into_view_if_needed(); pg.wait_for_timeout(300)
        pg.screenshot(path=f"{OUT}/{WHICH}-judge-{n}.png")
        log.append({"n": int(n), "photo": name, "expected": expected, "time_myt": t, "http": resp.status, "seconds": secs,
                    "photo_status": status, "outcome": diag.get("outcome"), "reason": diag.get("reason"),
                    "explanation": diag.get("explanation"), "message_keys": body.get("message_keys"),
                    "photo_finding": photo, "screen_text": head})
        print(n, name, "| expected", expected, "| HTTP", resp.status, "| outcome", diag.get("outcome"), diag.get("reason"), "|", secs, "s", flush=True)
        pg.context.close(); time.sleep(4)
    b.close()
json.dump(log, open(f"{OUT}/{WHICH}-judge.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
