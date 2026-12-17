"""Re-letter the proof bar at the bottom of each screenshot with the new version names.
Only the name in the bar changes; the label, the web address and the time it was taken stay as captured.
Usage: relabel_bars.py <raw screens dir> <raw judge dir> <out screens dir> <out judge dir>"""
import sys, json
from PIL import Image, ImageDraw, ImageFont
RS, RJ, OS, OJ = sys.argv[1:5]
NAME = {"before": "SECOND-STAGE APP · 8 Dec 2026", "after": "FINALISED APP · 17 Dec 2026"}
HOST = {"before": "d3c0d0jjon7nmo.cloudfront.net", "after": "d2goi3b8ejbbxq.cloudfront.net"}
COL = {"before": (122, 46, 31), "after": (23, 64, 47)}
FONT = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 24)
def bar_top(im, col):
    w, h = im.size
    for y in range(h - 1, h - 400, -1):
        if im.getpixel((w - 3, y)) != col: return y + 1
    return h - 400
def wrap(d, text, width):
    words, lines, cur = text.split(" "), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=FONT) <= width: cur = t
        else: lines.append(cur); cur = wd
    lines.append(cur); return lines
def relabel(src, dst, which, text):
    im = Image.open(src).convert("RGB"); w, h = im.size; d = ImageDraw.Draw(im)
    lines = wrap(d, text, w - 40); lh = 32; need = len(lines) * lh + 24
    top = min(bar_top(im, COL[which]), h - need)
    d.rectangle((0, top, w, h), fill=COL[which])
    y = top + 12
    for ln in lines: d.text((20, y), ln, font=FONT, fill="white"); y += lh
    im.save(dst, optimize=True)
n = 0
for which in ("before", "after"):
    for e in json.load(open(f"{RS}/{which}-log.json", encoding="utf-8")):
        if "name" not in e: continue
        relabel(f"{RS}/{e['name']}.png", f"{OS}/{e['name']}.png", which, f"{NAME[which]} · {e['label']} · {HOST[which]} · {e['time']}"); n += 1
    for r in json.load(open(f"{RJ}/{which}-judge.json", encoding="utf-8")):
        relabel(f"{RJ}/{which}-judge-{r['n']}.png", f"{OJ}/{which}-judge-{r['n']}.png", which,
                f"{NAME[which]} · Judge photo {r['n']}: {r['photo']} · expected: {r['expected']} · HTTP {r['http']} · {HOST[which]} · {r['time_myt']}"); n += 1
print("relabelled", n)
