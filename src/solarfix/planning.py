"""Household scenarios. Interpreter inputs are untrusted, previews are pure values."""
from decimal import Decimal as D, ROUND_FLOOR, ROUND_CEILING
from copy import deepcopy

from jsonschema import Draft202012Validator

from solarfix.energy import DEFAULTS, ALLOWANCE_WH, calculate_energy

NAMES = list(DEFAULTS)
COOL = {"fridge", "freezer"}
NUM = {"type": "number", "minimum": 0, "maximum": 100000}
FIELDS = {
    "name": {"enum": NAMES},
    "qty": {"type": "integer", "minimum": 1, "maximum": 1000},
    "hours": {**NUM, "maximum": 24},
    "watts": {"type": "number", "exclusiveMinimum": 0, "maximum": 100000},
}


def obj(properties, *required):
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


POWER_BASIS = {"enum": ["rated", "average"]}
STEP = obj({**FIELDS, "power_basis": POWER_BASIS, "minutes": {**NUM, "maximum": 1440},
            "kilowatts": {"type": "number", "exclusiveMinimum": 0, "maximum": 100},
            "sessions": {"type": "integer", "minimum": 1, "maximum": 1440},
            "background": {"type": "boolean"},
            "action": {"enum": ["new", "rate", "use", "add", "more", "set", "remove", "count", "reserve", "less"]}},
           "name", "action")
INTENT = obj({
    "kind": {"enum": ["daily_scope", "balance", "allocated", "quantity_question", "rating_question", "recall", "plan", "compare", "largest", "save", "all", "battery", "clarify", "later",
                      "unsupported", "unrelated", "cancel", "units", "conflict", "cold", "options"]},
    "steps": {"type": "array", "maxItems": 10, "items": STEP},
    "reserve": NUM,
    "additive": {"type": "boolean"},
    "savings_wh": NUM,
    "cut": {"enum": NAMES},
    "inverter_check": {"type": "boolean"},
    "reserve_kwh": {**NUM, "maximum": 100},
    "percent": {**NUM, "maximum": 100},
    "protect": {"type": "array", "items": {"enum": NAMES}, "uniqueItems": True, "maxItems": 10},
    "fraction": {**NUM, "maximum": 1},
    "daily": {"type": "boolean"},
    "sequential": {"type": "boolean"},
    "horizon": {**NUM, "maximum": 24},
}, "kind", "steps")
ROW = obj({**FIELDS, "watts": NUM, "power_basis": POWER_BASIS}, *FIELDS)
REQUEST = obj({
    "rows": {"type": "array", "maxItems": 32, "items": ROW},
    "version": {"type": "integer", "minimum": 0, "maximum": 2**31},
    "id": {"type": "string", "pattern": "^[a-f0-9-]{36}$"},
    "message": {"type": "string", "minLength": 1, "maxLength": 500},
    "history": {"type": "array", "maxItems": 4, "items": INTENT},
    "context": INTENT, "pending_question": {"type": "string", "minLength": 1, "maxLength": 500}, "language": {"enum": ["en", "ms", "iba"]},
}, "rows", "version", "id", "message", "language")


def check(schema, data):
    def finite(x):
        if isinstance(x, (float, D)):
            n = D(str(x))
            return n.is_finite() and (not n or -16 <= n.adjusted() <= 6) and len(n.as_tuple().digits) <= 18
        if isinstance(x, dict):
            return all(finite(v) for v in x.values())
        if isinstance(x, list):
            return all(finite(v) for v in x)
        return True
    if not finite(data) or not Draft202012Validator(schema).is_valid(data):
        raise ValueError("invalid planner data")


def snapshot(rows, version):
    check(REQUEST["properties"]["rows"], rows)
    cost = calculate_energy(rows, precise=True)
    total = cost["total_wh"] or 0
    return dict(rows=cost["rows"], version=version, allocated=total, remaining=ALLOWANCE_WH-total,
                allowance=ALLOWANCE_WH)


def total(rows):
    return calculate_energy(rows, precise=True)["total_wh"] or 0


def power(row):
    duty = DEFAULTS[row["name"]].get("duty_cycle", 1) if row.get("power_basis") != "average" else 1
    return D(str(row["watts"])) * row["qty"] * duty


def reductions(rows, eligible, target):
    """Use the largest eligible allocation first and round reductions up to a minute."""
    cuts = []
    for i in sorted(eligible, key=lambda i: -total([rows[i]])):
        row = rows[i]
        if target <= 0:
            break
        load = power(row)
        hours = D(str(row["hours"]))
        minutes = (target * 60 / load).to_integral_value(rounding=ROUND_CEILING)
        cut = min(hours, (minutes / 60).quantize(D("0.000000000001"), rounding=ROUND_CEILING))
        left = hours - cut
        cuts.append(dict(name=row["name"], action="set", hours=left))
        target -= total([row]) - total([{**row, "hours": left}])
    return cuts, target


def forecast(original, intent):
    check(INTENT, intent)
    snap = snapshot(original, 0)
    rows = deepcopy(original)
    steps = deepcopy(intent["steps"])
    kind = intent["kind"]
    balance = snap["remaining"]

    def reply(code, **fields):
        return dict(code=code, **fields)

    if kind == "balance":
        return reply(kind, amount=balance)
    if kind == "allocated":
        if len(steps) > 1:
            return reply("clarify")
        if not steps:
            return reply(kind, amount=snap["allocated"])
        name = steps[0]["name"]
        selected = [r for r in rows if r["name"] == name]
        return reply(kind, name=name, amount=total(selected)) if selected else reply("missing", name=name)
    percentage = {"fraction", "percent"} & intent.keys()
    absolute = {"reserve", "reserve_kwh"} & intent.keys()
    if len(percentage) > 1 or len(absolute) > 1 or (percentage and absolute and not intent.get("additive")):
        return reply("conflict")
    if kind != "save" and ("savings_wh" in intent or "cut" in intent):
        return reply("conflict")
    if "daily" in intent and not ("fraction" in intent or "percent" in intent):
        return reply("conflict")
    if kind == "options":
        # Quantity/time trade-off has no unique answer. Compare four independent
        # scenarios against the same committed plan, never allocate them together.
        if len(steps) != 1 or steps[0]["action"] != "use" or any(
                k in steps[0] for k in ("qty", "hours", "minutes")) or intent.get("sequential"):
            return reply("conflict")
        options = []
        for qty in range(1, 5):
            scenario = {**intent, "kind": "plan", "steps": [{**steps[0], "qty": qty}]}
            result = forecast(original, scenario)
            if result["code"] not in ("runtime", "short", "none"):
                return result
            options.append(dict(qty=qty, minutes=result["minutes"], theoretical=result["theoretical"],
                                code=result["code"]))
        return reply("options", name=steps[0]["name"], options=options,
                     limited=any(o["theoretical"] > o["minutes"] for o in options))
    for step in steps:
        if "minutes" in step:
            hours = D(str(step.get("hours", 0))) + D(str(step.pop("minutes"))) / 60
            if hours > 24:
                return reply("horizon")
            step["hours"] = hours.quantize(D("0.000000000001")).normalize()
        if "sessions" in step:
            if "hours" not in step or step["action"] not in ("use", "add", "reserve"):
                return reply("conflict")
            step["hours"] = D(str(step["hours"])) * step["sessions"]
            if step["hours"] > 24:
                return reply("horizon")
        if "kilowatts" in step:
            if "watts" in step:
                return reply("conflict")
            step["watts"] = D(str(step.pop("kilowatts"))) * 1000
    if kind in ("largest", "all") and steps:
        return reply("conflict")
    if kind in ("largest", "save"):
        if not rows:
            return reply("empty")
        groups = {}
        for row, item in zip(rows, snap["rows"]):
            groups[row["name"]] = groups.get(row["name"], 0) + item["wh"]
        if kind == "largest":
            name = max(groups, key=groups.get)
            return reply("largest", name=name, amount=groups[name])
        if percentage or absolute or any(s["action"] != "add" or "hours" not in s for s in steps):
            return reply("conflict")
        if steps and "savings_wh" in intent:
            return reply("conflict")
        options = [i for i, r in enumerate(rows) if r["name"] in ("tv", "speaker", "fan")
                   and r["name"] not in intent.get("protect", [])
                   and ("cut" not in intent or r["name"] == intent["cut"])
                   and snap["rows"][i]["wh"] > 0]
        if any(sum(r["name"] == rows[i]["name"] for r in rows) > 1 for i in options):
            return reply("clarify")
        if "savings_wh" in intent or steps:
            additions = [dict(name=s["name"], qty=s.get("qty", 1),
                              watts=s.get("watts", DEFAULTS[s["name"]]["watts"]), hours=s["hours"],
                              power_basis=s.get("power_basis", "rated")) for s in steps]
            target = D(str(intent["savings_wh"])) if "savings_wh" in intent else max(0, total(additions) - balance)
            cuts, deficit = reductions(rows, options, target)
            if deficit > 0:
                return reply("saving_shortfall", amount=deficit)
            steps = cuts + steps
        elif options:
            i = max(options, key=lambda j: snap["rows"][j]["wh"])
            r = rows[i]
            steps = [dict(name=r["name"], action="less", hours=min(1, r["hours"]))]
        else:
            return reply("protect")
    elif kind == "all":
        if not original:
            return reply("empty")
        steps = [dict(name=r["name"], action="use", qty=r["qty"], watts=r["watts"],
                      power_basis=r.get("power_basis", "rated")) for r in rows]
    elif kind not in ("plan", "compare"):
        return reply(kind)
    if kind == "compare" and any(s["action"] != "use" for s in steps):
        return reply("conflict")
    if any(step.get("hours") is not None and step["action"] in ("count", "remove") for step in steps):
        return reply("conflict")
    amount = D(str(intent.get("reserve", 0))) + D(str(intent.get("reserve_kwh", 0))) * 1000
    fraction = D(str(intent.get("fraction", 0))) + D(str(intent.get("percent", 0))) / 100
    reserve = amount + fraction * (ALLOWANCE_WH if intent.get("daily") else max(0, balance))
    if reserve > max(0, balance) and not any(s["action"] in ("less", "remove", "set", "count") for s in steps):
        return reply("over", details=[], delta=0, reserve=reserve, left=balance-reserve)
    # Validate and resolve future activities before processing read-only runtime targets.
    steps.sort(key=lambda s: s["action"] != "reserve")
    if not steps and not any(k in intent for k in ("reserve", "fraction", "percent", "reserve_kwh")):
        return reply("clarify")
    if kind == "compare" and len(steps) < 2:
        return reply("clarify")

    horizon = D(str(intent.get("horizon", 24)))
    if any(D(str(s.get("hours", 0))) > horizon and s["action"] in ("use", "add") for s in steps):
        return reply("horizon")
    if intent.get("sequential"):
        horizon -= sum(D(str(s.get("hours", 0))) for s in steps if s["action"] in ("use", "add") and not s.get("background"))
        if horizon < 0:
            if all(s["action"] in ("use", "add") and "hours" in s for s in steps):
                requested = [dict(name=s["name"], qty=s.get("qty", 1), hours=s["hours"],
                                  watts=s.get("watts", DEFAULTS[s["name"]]["watts"]),
                                  power_basis=s.get("power_basis", "rated")) for s in steps]
                last = requested[-1]
                alternative = D(str(last["hours"])) + horizon
                eligible = not steps[-1].get("background") and last["name"] not in COOL
                answer = reply("horizon", excess=-horizon, requested=total(requested))
                if eligible and alternative >= 0 and total(requested[:-1]+[{**last,"hours":alternative}]) <= balance-reserve:
                    answer.update(alternative=alternative, device=last["name"])
                return answer
            return reply("horizon")
    targets, details, comparisons = [], [], []
    freed = D(0)
    reserved_names = set()
    simultaneous = False
    for pos, step in enumerate(steps):
        name, action = step["name"], step["action"]
        matches = [r for r in rows if r["name"] == name]
        if action in ("new", "add"):
            matches = []
        if len(matches) > 1 and kind != "all":
            return reply("which", name=name)
        old = original[pos] if kind == "all" else matches[0] if matches else None
        if action == "rate":
            if not old or "watts" not in step:
                return reply("clarify")
            if old.get("power_basis") == "average" and not step.get("power_basis"):
                return reply("rating_question")
            old.update(watts=step["watts"], power_basis=step.get("power_basis", "rated"))
            details.append(dict(**old, action="set"))
            continue
        qty = step.get("qty", old["qty"] if old and action != "add" else 1)
        watts = step.get("watts", old["watts"] if old else DEFAULTS[name]["watts"])
        hours = step.get("hours")
        if name in intent.get("protect", []) and action in ("less", "remove", "set", "count"):
            return reply("protect")
        if "watts" in step and old and action not in ("use", "add") and watts != old["watts"]:
            return reply("which", name=name)
        if not watts:
            return reply("zero", name=name)
        row = dict(name=name, qty=qty, watts=watts, hours=hours)
        basis = step.get("power_basis", old.get("power_basis") if old and "watts" not in step else None)
        if basis == "average":
            if "watts" not in step and not (old and old.get("power_basis") == "average"):
                return reply("conflict")
            row["power_basis"] = basis
        elif old and old.get("power_basis") == "average" and action not in ("use", "add"):
            return reply("which", name=name)
        if kind == "compare":
            row["hours"] = 1 if hours is None else hours
            comparisons.append(dict(**row, wh=total([row])))
            continue
        if action in ("set", "remove", "count", "more", "less"):
            if not old:
                return reply("missing", name=name)
            if action == "count" and "qty" not in step:
                return reply("clarify")
            if action == "remove":
                if name in COOL:
                    return reply("protect")
                n = step.get("qty", old["qty"])
                if n > old["qty"]:
                    return reply("conflict")
                old["qty"] -= n
                if not old["qty"]:
                    rows.remove(old)
                details.append(dict(name=name, action=action, qty=n))
                continue
            if action != "count" and hours is None:
                return reply("duration", name=name)
            if action in ("more", "less"):
                if qty != old["qty"]:
                    return reply("which", name=name)
                hours = D(str(old["hours"])) + (1 if action == "more" else -1) * D(str(hours))
            row["hours"] = old["hours"] if hours is None else hours
            if not 0 <= row["hours"] <= 24:
                return reply("horizon", name=name)
            if name in COOL and (row["hours"] < old["hours"] or qty < old["qty"]):
                return reply("protect")
            freed += max(0, total([old]) - total([row]))
            if not row["hours"]:
                rows.remove(old)
            else:
                old.update(row)
        elif action == "reserve":
            if name in reserved_names:
                return reply("conflict")
            reserved_names.add(name)
            if hours is None and not old:
                return reply("duration", name=name)
            row["hours"] = old["hours"] if hours is None else hours
            row["wh"] = max(0, total([row]) - (total([old]) if old else 0))
            reserve += row["wh"]
            if reserve > max(0, balance) and not any(s["action"] in ("less", "remove", "set", "count") for s in steps):
                return reply("over", details=[*details, dict(**row, action=action)],
                             delta=0, reserve=reserve, left=balance-reserve)
        elif hours is None:
            if action == "add":
                return reply("duration", name=name)
            if old:
                horizon = min(horizon, 24 - D(str(old["hours"])))
            targets.append(row)
            if action == "new":
                action = "use"
        elif hours:
            if action == "use" and old:
                if qty != old["qty"] or watts != old["watts"] or row.get("power_basis") != old.get("power_basis"):
                    return reply("which", name=name)
                updated = D(str(old["hours"])) + D(str(hours))
                if updated > 24:
                    return reply("horizon", name=name)
                old["hours"] = updated
            else:
                if len(rows) >= 32:
                    return reply("full")
                rows.append(row.copy())
        simultaneous |= qty > 1 or watts >= 1000
        details.append(dict(**row, action=action))
    if reserved_names.intersection(s["name"] for s in steps if s["action"] != "reserve"):
        return reply("conflict")
    if comparisons:
        return reply("compare", details=sorted(comparisons, key=lambda r: r["wh"]))
    after = total(rows)
    delta = after - snap["allocated"]
    available = balance - delta - reserve
    data = dict(details=details, delta=delta, left=available, reserve=reserve,
                combined=simultaneous or len(targets) > 1 or len(steps) > 1)
    if kind == "save" and freed:
        data["freed"] = freed
    if intent.get("inverter_check"):
        use = [r for r in details if r["action"] in ("use", "add")]
        data["inverter_check"] = True
        if use and not intent.get("sequential") and all(r.get("power_basis") != "average" for r in use):
            data["nominal_watts"] = sum(D(str(r["watts"])) * r["qty"] for r in use)
    if available < 0:
        return reply("over", **data)
    if targets:
        if kind != "all" and len(set(row["name"] for row in targets)) != len(targets):
            return reply("clarify")
        if kind != "all":
            for target in targets:
                if any(s["name"] == target["name"] and s["action"] == "new" for s in steps):
                    continue
                for r in rows:
                    if r["name"] == target["name"]:
                        horizon = min(horizon, 24 - D(str(r["hours"])))
        load = sum(map(power, targets))
        if load <= 0:
            return reply("zero")
        minutes = (available * 60 / load).to_integral_value(rounding=ROUND_FLOOR)
        feasible = min(minutes, (horizon * 60).to_integral_value(rounding=ROUND_FLOOR))
        return reply("runtime" if feasible else "short" if available and horizon else "none",
                     minutes=int(feasible), theoretical=int(minutes), **data)
    if rows != original and (delta != 0 or kind == "save"):
        check(REQUEST["properties"]["rows"], rows)
        data["proposal"] = rows
    return reply("saving" if kind == "save" else "budget" if reserve or not steps else "fits", **data)
