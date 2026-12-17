import sys, json, glob, os
from PIL import Image, ImageDraw, ImageFont
J, P = sys.argv[1], sys.argv[2]
def font(sz, bold=False): return ImageFont.truetype("C:/Windows/Fonts/calibrib.ttf" if bold else "C:/Windows/Fonts/calibri.ttf", sz)
GREEN, RED, CREAM, BROWN = (23, 64, 47), (183, 28, 28), (251, 247, 238), (122, 46, 31)
logs = {w: {r["n"]: r for r in json.load(open(f"{J}/{w}-judge.json", encoding="utf-8"))} for w in ("before", "after")}
def judge(r):
    keys = r["message_keys"] or []
    res = {"A": "Working normally", "B": "Allowance used up", "C": "Technician needed"}.get(r["outcome"], r["outcome"])
    res += (" + 999" if "fire_call_999" in keys else "") + (" + photo ignored" if "photo_unrelated_notice" in keys else "")
    e = r["expected"]
    ok = (r["outcome"] == "A" and "photo_unrelated_notice" in keys) if e == "Photo ignored" else \
         (r["outcome"] == "A" and "photo_unrelated_notice" not in keys) if e == "Working normally" else (r["outcome"] == "C")
    if "999" in e: ok = ok and "fire_call_999" in keys
    return res, ok
summary = []
for n in sorted(logs["after"]):
    ph = Image.open(glob.glob(os.path.join(P, f"{n} *.jpg"))[0]).convert("RGB"); ph.thumbnail((560, 520))
    shots = {w: Image.open(f"{J}/{w}-judge-{n}.png").convert("RGB") for w in ("before", "after")}
    sh = max(s.height for s in shots.values()); sw = shots["after"].width
    c = Image.new("RGB", (620 + 2 * sw + 40, sh + 150), CREAM); d = ImageDraw.Draw(c)
    r0 = logs["after"][n]
    d.text((30, 30), f"Judge photo {n}", font=font(48, True), fill=GREEN); d.text((30, 90), r0["photo"], font=font(36), fill=(40, 40, 40))
    d.text((30, 150), "Photo sent (same on both):", font=font(28, True), fill=GREEN); c.paste(ph, (30, 190))
    y = 190 + ph.height + 30; d.text((30, y), "Expected:", font=font(30, True), fill=GREEN); d.text((30, y + 40), r0["expected"], font=font(30), fill=(30, 30, 30))
    row = {"n": n, "photo": r0["photo"], "expected": r0["expected"]}
    for k, w in enumerate(("before", "after")):
        r = logs[w][n]; res, ok = judge(r); x = 620 + k * (sw + 40)
        d.text((x, 25), "SECOND-STAGE APP · 8 Dec 2026" if w == "before" else "FINALISED APP · 17 Dec 2026", font=font(40, True), fill=BROWN if w == "before" else GREEN)
        d.text((x, 80), f"{res} · {r['seconds']} s", font=font(30), fill=(30, 30, 30))
        d.rounded_rectangle((x + sw - 190, 20, x + sw, 84), 14, fill=(46, 125, 50) if ok else RED)
        d.text((x + sw - 165, 32), "PASS" if ok else "FAIL", font=font(38, True), fill="white")
        c.paste(shots[w], (x, 140))
        row[w] = {"result": res, "pass": ok, "seconds": r["seconds"], "time": r["time_myt"]}
    c.save(f"{J}/ba-judge-{n}.png", optimize=True); summary.append(row)
json.dump(summary, open(f"{J}/ba-judge-summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for r in summary: print(r["n"], r["photo"], "| B:", r["before"]["result"], r["before"]["pass"], "| A:", r["after"]["result"], r["after"]["pass"])
