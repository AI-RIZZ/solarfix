"""Small, explicitly selected local language fixture. Never a fallback for Bedrock."""
import re
from copy import deepcopy
from decimal import Decimal as D

from solarfix.energy import ALIASES

ALIASES_TEST = {**ALIASES, "tvs": "tv", "watch television": "tv", "rice": "rice cooker", "rice cooking": "rice cooker",
                "cook rice": "rice cooker", "cooking": "rice cooker", "masak nasi": "rice cooker",
                "food frozen": "freezer", "fann": "fan", "telivision": "tv", "charging my phone": "phone charger"}
NAMES = re.compile(r"\b(" + "|".join(sorted(ALIASES_TEST, key=len, reverse=True)) + r")\b")
WORDS = dict(zip("one two three four five six seven eight nine ten eleven twelve".split(), range(1, 13)))
WORDS.update(zip("satu dua tiga empat lima enam tujuh lapan sembilan sepuluh".split(), range(1, 11)))
WORDS.update(zero=0, twenty=20, thirty=30, forty=40, fifty=50, both=2, half="0.5", quarter="0.25")
NUM = r"\d+(?:\.\d+)?"
TIME = re.compile(r"(" + NUM + r")\s*(?:more\s+|less\s+|an?\s+)?(hours?|h(?:rs?)?|jam|minutes?|mins?|minit)\b")


def simple(kind, steps=None, **flags):
    return dict(kind=kind, steps=steps or [], **flags)


def interpret(text, context, rows):
    t = text.lower().strip(" ?!.")
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    t = re.sub(r"\b(\w+)\b", lambda m: str(WORDS.get(m[0], m[0])), t)
    t = t.replace("1 of the ", "1 ").replace("1/2", "0.5").replace("1/4", "0.25").replace("all day", "24 hours")
    test = lambda pat: re.search(pat, t)
    if test(r"\b(cancel|start again|original plan|batal|never mind)\b"):
        return simple("cancel")
    if "battery" in t or "bateri" in t:
        return simple("battery")
    if test("what a watt|what is a watt|what watts"):
        return simple("units")
    if test("washing machine|microwave|air ?con|hair dryer|oven|mesin basuh"):
        return simple("unsupported")
    if test("most electricity|uses the most|biggest"):
        return simple("largest")
    if test("use less|make .*last|optimise|cut back") and test("keep|need|protect"):
        return simple("save", protect=list(dict.fromkeys(ALIASES_TEST[m[0]] for m in NAMES.finditer(t))))
    if test("use less|make .*last|reduce my|optimise|cut back") and not NAMES.search(t):
        return simple("save")
    if "everything together" in t:
        return simple("all")
    if test("only for|without using any|all day without|for free"):
        return simple("conflict")
    if "everything together" in t:
        return simple("all")
    if "food cold" in t and not NAMES.search(t):
        return simple("cold")
    if test("other fan"):
        return simple("clarify")
    tags = list(NAMES.finditer(t))
    times = list(TIME.finditer(t))
    previous = deepcopy(context or simple("plan"))
    prior = previous["steps"]
    reserve = test(r"\b(?:save|saving|reserve|reserving|keep(?! the light| my)|set aside|simpan)\b")
    args = {}
    if reserve:
        rest = t[reserve.end():].strip()
        num = re.match(
            r"(?:about )?(" + NUM + r")\s*(%|kwh?|wh?|percent)?", rest)
        if "all remaining" in rest or "entire" in rest or "everything" in rest:
            args["fraction"] = 1
        elif num and not re.match(NUM + r"\s*(minutes?|hours?|mins?|jam|minit)\b", rest):
            n, u = D(num[1]), num[2] or ""
            if u in ("%", "percent") or n in (D("0.5"), D("0.25")) and not u:
                args.update(fraction=n/100 if u else n, daily="daily" in rest)
            else:
                args["reserve"] = n * (1000 if u.startswith("k") else 1)
    if not tags and args:
        if prior and test("also|but|instead|while"):
            return simple("plan", prior, **args)
        return simple("plan", **args)
    if tags and not args and (test("without using everything|leave some|keep some|save some") or
                              (reserve and reserve.start() > tags[-1].start() and not test("keep .* on"))):
        return simple("later", [dict(name=ALIASES_TEST[tags[0][0]], action="use")])
    if not tags and (reserve or test("some electricity|some power|enough left")):
        return simple("later", prior)
    if not tags:
        if times and prior and len(times) <= 2:
            prior[-1]["hours"] = duration(times)
            return previous
        correction = test(r"(?:actually|what about|make that|how about|instead|^)\s*(" + NUM + r")\b")
        if prior and correction and len(prior) == 1:
            prior[0]["qty"] = int(correction[1])
            return previous
        if test(r"\b(it|them|another|longer|that)\b"):
            if prior and len(prior) == 1:
                if "another" in t:
                    return simple("plan", [dict(name=prior[0]["name"], action="add")])
                return previous
            if len(rows) == 1:
                return simple("plan", [dict(name=rows[0]["name"], action="use")])
            return simple("clarify")
        return simple("unrelated")
    if len(tags) > 1 and test(r"\b(then|after|before)\b"):
        args["sequential"] = True
    follow = bool((previous["kind"] == "later" or (prior and test("also|but i|need to|later")))
                  and not test("how long|what if|how much"))
    steps = [s for s in prior if s["action"] != "reserve"] if follow else []
    for i, match in enumerate(tags):
        name = ALIASES_TEST[match[0]]
        pre = t[:match.start()]
        post = t[match.end():tags[i+1].start() if i+1 < len(tags) else None]
        q = re.search(r"(" + NUM + r")\s*(?:my |identical )?$", pre) or re.match(r"\s*(" + NUM + r")\s*biji", post)
        ts = list(TIME.finditer(post))
        if i+1 < len(tags) and ts and " and " in post and "for" not in post:
            ts = []
        action = "use"
        if follow or (reserve and match.start() > reserve.start() and not args) or ("later" in post and i):
            action = "reserve"
            ts = ts or list(TIME.finditer(pre[reserve.end():] if reserve else pre))
        elif test("instead of"):
            action = "remove" if not i else "use"
        elif test("remove|turn off|delete"):
            action = "remove"
        elif test("more hour|extra hour|additional hour"):
            action = "more"
        elif test("less hour|use .* less|reduce "):
            action = "less"
        elif test("change |set |replace |make my"):
            action = "set" if ts else "count"
            if action == "count":
                q = q or re.search(r"to (" + NUM + r")\b", post)
        elif test("another|add |new |second "):
            action = "add"
        elif test("all afternoon|tonight|sampai malam") and not args and not ts:
            action = "add" if not any(r["name"] == name for r in rows) else "set"
        step = dict(name=name, action=action)
        if q:
            step["qty"] = int(q[1])
        if ts and not (reserve and reserve.start() > match.end() and reserve.start() < match.end()+ts[0].start()):
            step["hours"] = duration(ts)
        w = re.search(r"(" + NUM + r")\s*(kw|w|watts?)\b", post)
        if w and not args:
            step["watts"] = D(w[1]) * (1000 if w[2] == "kw" else 1)
        steps.append(step)
    if len(steps) > 1 and "hours" in steps[-1] and all(s["action"] == "use" for s in steps) and not test("after|before|then|how long"):
        for s in steps:
            s.setdefault("hours", steps[-1]["hours"])
    return simple("compare" if test("compare|versus| vs |uses more") else "plan", steps, **args)


def duration(times):
    return sum(D(m[1]) / (60 if m[2].startswith("m") else 1) for m in times).quantize(D("0.000000000001")).normalize()
