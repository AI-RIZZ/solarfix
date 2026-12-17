import sys
from PIL import Image, ImageDraw, ImageFont
D, OUT = sys.argv[1], sys.argv[2]
F = lambda s: ImageFont.truetype("C:/Windows/Fonts/calibrib.ttf", s)
BROWN, GREEN = (122, 46, 31), (23, 64, 47)
names = ["home","s3-empty","rainy-result","s6-notice","typed-result","chat-lab1","s2-ignore","s2-hateful","chat-insult","chat-2000","sparks-result","sparks-insult","around-me","planner"]
for n in names:
    a, b = Image.open(f"{D}/before-{n}.png").convert("RGB"), Image.open(f"{D}/after-{n}.png").convert("RGB")
    h = max(a.height, b.height); gap = 40; top = 90
    c = Image.new("RGB", (a.width + b.width + gap, h + top), "white"); d = ImageDraw.Draw(c)
    d.rectangle((0, 0, a.width, top - 12), fill=BROWN); d.rectangle((a.width + gap, 0, c.width, top - 12), fill=GREEN)
    d.text((24, 16), "SECOND-STAGE APP · 8 December 2026", font=F(46), fill="white"); d.text((a.width + gap + 24, 16), "FINALISED APP · 17 December 2026", font=F(46), fill="white")
    c.paste(a, (0, top)); c.paste(b, (a.width + gap, top)); c.save(f"{OUT}/pair-{n}.png", optimize=True)
    print(n, c.size)
for n in ("planner-wishes", "planner-s2"):
    Image.open(f"{D}/after-{n}.png").save(f"{OUT}/only-{n}.png", optimize=True)
