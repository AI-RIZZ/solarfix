"""Bounded, local interpretation for explicit planner constraints."""
import re
from copy import deepcopy
from decimal import Decimal

from solarfix.energy import ALIASES

NAMES = {**ALIASES, "tvs": "tv", "cooker": "rice cooker"}
DEVICE = re.compile(r"\b(" + "|".join(map(re.escape, sorted(NAMES, key=len, reverse=True))) + r")\b")
POWER = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(kw|watts?|w)\b")
AVERAGE = re.compile(r"\b(?:averages?|averaged|purata)\b")
TIME = re.compile(r"\b(\d+(?:\.\d+)?)\s*(hours?|hrs?|h|minutes?|mins?|jam|minit)\b")
WORDS = dict(zip("zero one two three four five six seven eight nine ten eleven twelve".split(), range(13)))


def normalized(message):
    return re.sub(r"\b[a-z]+\b", lambda m: str(WORDS.get(m[0], m[0])), message.casefold().strip(" .?!"))


def ratings(text):
    """Associate each power statement within its own appliance clause."""
    result = {}
    devices = {NAMES[m[0]] for m in DEVICE.finditer(text)}
    for clause in re.split(r"\b(?:and|then|dan|plus)\b|[,;]|\.(?!\d)", text):
        names = {NAMES[m[0]] for m in DEVICE.finditer(clause)} or devices
        for m in POWER.finditer(clause):
            if len(names) != 1:
                return None
            name = next(iter(names))
            value = Decimal(m[1]) * (1000 if m[2] == "kw" else 1)
            pair = value, bool(AVERAGE.search(clause))
            if name in result and result[name] != pair:
                return None
            result[name] = pair
    return result


def contextual_query(text, names):
    """Recognise narrow, read-only references before the saved-balance router."""
    q = re.sub(r"^(?:(?:now|so|please)[, ]+)+", "", text)
    q = re.sub(r"[, ]+please$", "", q)
    scope = r"(?:this|that|the current|my current|our current) (?:estimate|scenario|proposal)"
    reserve = r"(?:reservation|reserve|reserved energy|energy kept for later)"
    def query(metric, name=None):
        result = dict(kind="query", scope="scenario", metric=metric, steps=[])
        if name:
            result["query_appliance"] = name
        return result

    if re.fullmatch(
        r"how much(?: (?:energy|electricity|power|wh))? (?:did|have) (?:i|we) "
        r"(?:keep|kept|reserve|reserved|save|saved|set aside)"
        r"(?: for (?:later|cooking(?: later)?|tonight))?", q
    ) or re.fullmatch(
        r"how much(?: (?:energy|electricity|power|wh))? (?:is |was )?"
        r"(?:reserved|kept|set aside)(?: for (?:later|cooking(?: later)?|tonight))?"
        rf"(?: in {scope})?", q
    ) or re.fullmatch(r"berapa(?: banyak)? (?:tenaga|elektrik) (?:yang )?(?:kita |saya )?(?:simpan|disimpan)(?: untuk (?:memasak|nanti))?", q):
        return query("reserved_energy")
    if re.fullmatch(
        r"how much (?:energy|electricity|power|wh) (?:is )?(?:available|left|remaining)"
        rf"(?: for (?:the |my |our )?{DEVICE.pattern})? after (?:the |my |our )?{reserve}", q
    ) or re.fullmatch(
        rf"how much (?:energy|electricity|power|wh) (?:is )?(?:available|left|remaining) (?:in|under) {scope}", q
    ) or re.fullmatch(r"berapa(?: banyak)? (?:baki )?(?:tenaga|elektrik)(?: yang tinggal)? selepas (?:simpanan|menyimpan)", q):
        return query("available_energy", names[0] if len(set(names)) == 1 else None)
    if re.fullmatch(rf"how much (?:energy|electricity) (?:is )?(?:used|consumed) in {scope}", q):
        return query("consumption")
    # Only intercept explicit current-estimate references. Ordinary questions
    # about the saved household retain their established semantics.
    if len(set(names)) == 1:
        device = DEVICE.pattern
        for metric, pattern in (
            ("quantity", rf"how many {device}(?: are there)? in {scope}"),
            ("watts", rf"how many watts (?:is|are) (?:the |each |my )?{device} in {scope}"),
            ("duration", rf"how long (?:is|are) (?:the |my )?{device}(?: running| on)? in {scope}"),
        ):
            if re.fullmatch(pattern, q):
                return query(metric, names[0])
    return None


def direct(message, ctx, history, rows):
    text = normalized(message)
    names = [NAMES[m[0]] for m in DEVICE.finditer(text)]
    def intent(kind, steps=None, **fields):
        return dict(kind=kind, steps=steps or [], **fields)

    if re.search(r"\b(?:go back|return to|restore|previous scenario|earlier scenario)\b", text):
        if re.search(r"\b(?:first|1st|original)\b", text):
            return history[0] if len(history) >= 2 else intent("recall")
        if re.search(r"\b(?:previous|last|earlier)\b", text) and len(history) >= 2:
            return history[-2]
        return intent("recall")
    query = contextual_query(text, names)
    if query is not None:
        return query
    # Let the model interpret other explicit scenario questions rather than
    # silently falling through to the saved household's balance/usage routes.
    if text.startswith(("how much", "how many", "what", "show", "berapa")) and re.search(
            r"\b(?:this|that|current|previous|last) (?:estimate|scenario|proposal)\b|\bafter (?:the |my |our )?(?:reservation|reserve)\b", text):
        return None
    if not names:
        if text.startswith(("how much", "what", "show")) and re.search(r"\b(?:electricity|energy|allowance|wh) (?:(?:is|do i have|do we have) )?(?:left|remaining)\b", text):
            return intent("balance")
        if re.search(r"\b(?:planned altogether|total (?:household )?(?:consumption|usage)|already allocated)\b", text):
            return intent("allocated")
        if "uses the most" in text:
            return intent("largest")
        return None
    name = names[0]
    if len(names) == 1 and ("already planned" in text or re.search(r"how much (?:electricity|energy) does my .+ use$", text)):
        return intent("allocated", [dict(name=name, action="use")])
    evidence = ratings(text)
    if evidence is None:
        return intent("rating_question")
    if "exactly" in text and len(set(names)) == 1 and len(set(re.findall(r"exactly (\d+)", text))) > 1:
        return intent("quantity_question")
    if re.search(r"\b(?:until .*sleepy|until .*sleep|sampai mengantuk)\b", text) and len(names) == 1:
        return intent("plan", [dict(name=name, action="add")])
    if len(names) == 1 and re.search(r"\b(?:fans|lights|tvs|speakers) for ", text) and not re.search(r"\d+ (?:fans|lights|tvs|speakers)", text) and not rows:
        return intent("quantity_question")
    if len(names) == 2 and "then" in text and "how long" in text and not TIME.search(text):
        return intent("plan", [dict(name=name, action="add"), dict(name=names[1], action="use")], sequential=True)
    if ctx and "keep" in text and "actually" in text and len(names) >= 2:
        updated = deepcopy(ctx)
        quantity = re.search(r"\b(\d+)\s+" + re.escape(DEVICE.search(text)[0]), text)
        selected = [r for r in updated["steps"] if r["name"] == name]
        if quantity and len(selected) == 1:
            selected[0]["qty"] = int(quantity[1])
            return updated
    if text.startswith("new scenario") and len(names) == 1 and not TIME.search(text):
        qty = re.search(r"\b(\d+)\s+" + re.escape(DEVICE.search(text)[0]), text)
        if qty and "how long" in text:
            return intent("plan", [dict(name=name, action="use", qty=int(qty[1]))])
    if len(names) == 1:
        if re.search(r"\b(?:per week|per month|each week|each month|weekly|monthly)\b", text) and not re.search(r"per day|each day|daily", text):
            return intent("daily_scope")
        times = list(TIME.finditer(text))
        change = re.search(r"\b(?:change|make|actually|remove|replace|set|correct)\b", text)
        count = re.search(r"\bto (\d+)\b(?!\s*(?:hours?|minutes?|w|watts?))", text)
        if change and not re.search(r"\b(?:save|reserve|protect|instead|also)\b", text):
            pending = deepcopy(ctx or {})
            matches = [s for s in pending.get("steps", []) if s["name"] == name and s["action"] in ("add", "use", "new")]
            if re.search(r"\b(?:saved|existing|confirmed)\b", text):
                matches = []
            if len(matches) > 1:
                return intent("clarify")
            if matches or "estimate" in text:
                if not matches:
                    return intent("recall")
                step = matches[0]
                if "remove" in text:
                    pending["steps"].remove(step)
                    return pending if pending["steps"] else intent("cancel")
                if times:
                    step.pop("minutes", None)
                    step.pop("hours", None)
                    step.update(duration(times[-1]))
                if count:
                    step["qty"] = int(count[1])
                if name in evidence:
                    step.pop("kilowatts", None)
                    value, avg = evidence[name]
                    if step.get("power_basis") == "average" and not avg and "rated" not in text:
                        return intent("rating_question")
                    step.update(watts=value, power_basis="average" if avg else "rated")
                if times or count or evidence:
                    return pending
            elif rows:
                if "remove" in text and not re.search(r"\d", text):
                    return intent("plan", [dict(name=name, action="remove")])
                if count and not times:
                    return intent("plan", [dict(name=name, action="count", qty=int(count[1]))])
                if times and "to " in text and "from " in text:
                    return intent("plan", [dict(name=name, action="set", **duration(times[-1]))])
                if name in evidence and not times:
                    value, avg = evidence[name]
                    if not avg and "rated" not in text and any(
                        row["name"] == name and row.get("power_basis") == "average" for row in rows
                    ):
                        return intent("rating_question")
                    return intent("plan", [dict(name=name, action="rate", watts=value,
                                                power_basis="average" if avg else "rated")])
        if re.search(r"\b(?:another|additional|new)\b", text) and not re.search(r"reserve|save|%|keep", text):
            if not times and "how long" not in text:
                return None
            qty = re.search(r"(\d+) (?:additional|new)", text)
            if len(times) <= 1 and not evidence:
                return intent("plan", [dict(name=name, action="add" if times else "new",
                                            qty=int(qty[1]) if qty else 1, **(duration(times[0]) if times else {}))])
        if "how much longer" in text and "existing" in text:
            return intent("plan", [dict(name=name, action="use")])
    return None


def duration(match):
    return {"minutes" if match[2].startswith("m") else "hours": Decimal(match[1])}


def schedule(message):
    """Parse fixed single-device clauses with an explicit daily scope or order."""
    text = normalized(message)
    if re.search(r"\b(?:or|except|without|before|after|remaining|reserve|only during|simultaneous|safely|inverter)\b", text):
        return None
    if len(TIME.findall(text)) < 2 and not re.search(r"\btwice\b|\d+ times|per day for|each day for|no overlap|\bfirst\b|\b(?:kw|watts?|w)\b.*\band\b.*\b(?:kw|watts?|w)\b", text):
        return None
    if re.search(r"\b(?:save|reserve|remove|change|cut|reduce|extra|instead|also|weekly total|monthly total|compare|more|less|existing|another|actually)\b|%", text):
        return None
    steps = []
    for part in re.split(r"\b(?:and|then)\b|[.?](?!\d)", text):
        devices = list(DEVICE.finditer(part))
        if not devices:
            continue
        if len(devices) != 1:
            return None
        device = devices[0]
        name = NAMES[device[0]]
        prefix = POWER.sub("", part[:device.start()])
        qty = re.search(r"(?<![\d.])(\d+)\s*$", prefix)
        if re.search(r"\d+\.\d+\s*$", prefix):
            return dict(kind="conflict", steps=[])
        step = dict(name=name, action="use", qty=int(qty[1]) if qty else 1)
        times = list(TIME.finditer(part))
        if len(times) == 1:
            step.update(duration(times[0]))
        elif times or "how long" not in part:
            return None
        if name in ("fridge","freezer") and "first" in part and "no overlap" not in text:
            step["background"] = True
        if "twice" in part:
            step["sessions"] = 2
        elif match := re.search(r"(\d+) times", part):
            step["sessions"] = int(match[1])
        power = ratings(part)
        if power is None:
            return None
        if name in power:
            value, avg = power[name]
            step.update(watts=value, power_basis="average" if avg else "rated")
        steps.append(step)
    if steps:
        return dict(kind="plan", steps=steps, sequential="then" in text or "no overlap" in text)
