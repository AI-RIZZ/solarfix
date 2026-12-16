import re
from decimal import Decimal, ROUND_HALF_UP

from solarfix.contracts import read_json, validate

ALLOWANCE_WH = 3000
DEFAULTS = read_json("config/appliance_defaults.json")
ALIAS_GROUPS = {name: aliases for name, aliases in read_json('config/appliance_aliases.json').items() if name != '_review'}
ALIASES = {alias: name for name, aliases in ALIAS_GROUPS.items() for alias in aliases}
LIGHTING = re.compile(r"\b(?:lights?|lamps?|leds?|lampu)\b", re.IGNORECASE)
LIGHTING_USE = re.compile(
    r"\b(?:use[ds]?|using|run(?:s|ning)?|on for|guna(?:kan)?|digunakan|dinyalakan|dipakai)\b"
    r"|\b\d+(?:\.\d+)?\s*(?:w(?:atts?)?|h(?:ours?|rs?)?|jam)\b",
    re.IGNORECASE,
)


NUMBER = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?"
    r"(?:\s*[-–]?\s*(kwh|kilowatt[\s-]*(?:hours?|jam)|wh|watt[\s-]*(?:hours?|jam)|%|percent|per cent|peratus))?(?![\w])",
    re.IGNORECASE,
)


def energy_figures(*energies) -> dict:
    """Collect the figures a chat reply may quote from computed energy checks."""
    amounts, shares = {Decimal(999)}, set()
    totals = []
    for energy in energies:
        amounts.add(Decimal(energy.get("allowance_wh", ALLOWANCE_WH)))
        for key in ("total_wh", "known_total_wh"):
            if energy.get(key) is not None:
                total = Decimal(str(energy[key]))
                totals.append(total)
                amounts.update((total, abs(total - ALLOWANCE_WH)))
        if energy.get("percentage") is not None:
            share = Decimal(str(energy["percentage"]))
            shares.update((share, abs(share - 100), Decimal(100)))
        changed = energy.get("changed_appliances", {})
        if changed.get("total_wh") is not None:
            amounts.add(Decimal(str(changed["total_wh"])))
            shares.add(Decimal(str(changed["percentage"])))
        for row in energy.get("rows", ()):
            amounts.update(Decimal(str(row[key])) for key in ("wh", "watts") if row.get(key) is not None)
    amounts.update(abs(first - second) for first in totals for second in totals if first != second)
    return {"amounts": amounts, "shares": shares}


def figures_supported(text: str, figures: dict) -> bool:
    """Reject energy amounts, percentages and other large numbers that the app did not calculate."""
    for whole, fraction, unit in NUMBER.findall(text):
        value = Decimal(whole.replace(",", "") + fraction)
        step = Decimal(1).scaleb(-max(len(fraction) - 1, 0))
        unit = unit.casefold()
        if unit in ("%", "percent", "per cent", "peratus"):
            allowed = figures["shares"]
        elif unit or value >= 100:
            allowed = figures["amounts"]
            if unit.startswith("k"):
                value, step = value * 1000, step * 1000
        else:
            continue
        # A quoted figure may be rounded, but only to the precision shown.
        if not any(abs(value - known) <= step / 2 for known in allowed):
            return False
    return True


MOST = re.compile(r"\b(?:most(?! likely)|highest|biggest|largest|paling (?:banyak|tinggi|besar)|terbanyak|tertinggi|terbesar)\b", re.I)
CLAUSE = re.compile(r"[.!?;,](?!\d)|\b(?:while|whereas|but|than|manakala|tetapi|tapi|berbanding)\b", re.I)


def highest_use_first(energy: dict) -> list[dict]:
    """Rank appliances by energy, so that the chat never has to compare them itself."""
    totals = {}
    for row in energy.get("rows", ()):
        if row.get("wh") is not None:
            totals[row["name"]] = totals.get(row["name"], Decimal(0)) + Decimal(str(row["wh"]))
    return [{"name": name, "wh": wh} for name, wh in sorted(totals.items(), key=lambda item: -item[1])]


def ranking_supported(text: str, *energies) -> bool:
    """Reject a sentence that names the wrong appliance as the biggest user."""
    top = set()
    for energy in energies:
        ranked = highest_use_first(energy)
        top.update(row["name"] for row in ranked if row["wh"] == ranked[0]["wh"])
    if not top:
        return True
    names = re.compile(r"\b(" + "|".join(map(re.escape, sorted(ALIASES, key=len, reverse=True))) + r")(?:e?s)?\b", re.I)
    for clause in CLAUSE.split(text):
        if MOST.search(clause):
            named = {appliance_name(match[1]) for match in names.finditer(clause)}
            if named and not named & top:
                return False
    return True


def appliance_name(name: str) -> str:
    key = " ".join(name.casefold().split())
    return ALIASES.get(key, key)


def explicit_appliances(rows, *facts):
    source = ' '.join(facts).casefold()
    watts = set(Decimal(value) for value in re.findall(r'(?<!\w)(\d+(?:\.\d+)?)\s*(?:w|watts?)\b', source))
    hours = set(Decimal(value) for value in re.findall(r'(?<!\w)(\d+(?:\.\d+)?)\s*(?:h|hours?|hrs?|jam)\b', source))
    output = []
    for row in rows:
        name = appliance_name(row['name'])
        aliases = sorted(ALIAS_GROUPS.get(name, [name]), key=len, reverse=True)
        counts = re.findall(r'(?<![\w.])(\d{1,4})\s+(?:' + '|'.join(map(re.escape, aliases)) + r')\b', source)
        qty = int(counts[0]) if len(set(counts)) == 1 and 1 <= int(counts[0]) <= 1000 else 1
        output.append({'name': name, 'qty': qty, 'watts': row['watts'] if row['watts'] in watts else None,
                       'hours': row['hours'] if row['hours'] in hours else None})
    return sorted(output, key=lambda row: (row['name'], str(row['watts']), str(row['hours']), row['qty']))


def reported_appliances(rows: list[dict], weather_usage: str, symptoms: str) -> list[dict]:
    # The model may mistake loss of lighting for evidence of an appliance's usage.
    reported_lighting = LIGHTING.search(weather_usage) or any(
        LIGHTING.search(sentence) and LIGHTING_USE.search(sentence)
        for sentence in re.split(r"[!?\n;]+|\.(?!\d)", symptoms)
    )
    return [row for row in rows if reported_lighting or appliance_name(row["name"]) != "led light"]


def merge_appliances(appliances: list[dict], changes: list[dict]) -> list[dict]:
    rows = [row.copy() for row in appliances]
    indices = {appliance_name(row["name"]): index for index, row in enumerate(rows)}
    for change in changes:
        name = appliance_name(change["name"])
        if not name:
            continue
        if name not in indices:
            if len(rows) >= 32 or (name not in DEFAULTS and all(change[field] is None for field in ("watts", "hours"))):
                continue
            indices[name] = len(rows)
            rows.append({"name": name if name in DEFAULTS else change["name"], "watts": None, "hours": None})
        row = rows[indices[name]]
        if change["watts"] is not None:
            row["watts"] = change["watts"]
        if change["hours"] is not None:
            row["hours"] = change["hours"]
            row["estimated"] = change.get("estimated", False)
    return rows


def calculate_energy(appliances: list[dict], *, precise: bool = False) -> dict:
    # The planner validates power_basis against its own row schema.
    # Leave the report and assessment model contracts unchanged.
    validated = [{k: v for k, v in row.items() if k != "power_basis"} for row in appliances] if precise else appliances
    validate("Appliances", {"appliances": validated})
    rows = []
    for appliance in appliances:
        key = appliance_name(appliance["name"])
        defaults = DEFAULTS.get(key, {})
        name = key if defaults else appliance["name"].strip()
        watts = appliance["watts"] if appliance["watts"] is not None else defaults.get("watts")
        hours = appliance["hours"] if appliance["hours"] is not None else defaults.get("hours")
        qty = appliance.get('qty', 1)
        basis = appliance.get("power_basis", "rated")
        duty_cycle = defaults.get("duty_cycle", Decimal(1)) if basis == "rated" else Decimal(1)
        energy = None
        if defaults and watts is not None and hours is not None:
            energy = qty * Decimal(str(watts)) * Decimal(str(hours)) * duty_cycle
            if precise and energy:
                resolution = Decimal("0.000001")
                energy = max(resolution, energy.quantize(resolution, rounding=ROUND_HALF_UP))
            if not precise:
                energy = energy.quantize(Decimal(1), rounding=ROUND_HALF_UP)
        used_default = (
            (appliance["watts"] is None and watts is not None)
            or (appliance["hours"] is None and hours is not None)
            or duty_cycle != 1
        )
        estimated = appliance.get("estimated", False) or (used_default and defaults.get("estimated", False))
        row = {"name": name, "watts": watts, "hours": hours, "wh": energy, "estimated": estimated}
        if basis == "average":
            row["power_basis"] = basis
        if qty != 1:
            row['qty'] = qty
        if duty_cycle != 1:
            row['duty_cycle'] = duty_cycle
        rows.append(row)

    total = None
    percentage = None
    over_allowance = None
    if rows and all(row["wh"] is not None for row in rows):
        total = sum((row["wh"] for row in rows), Decimal(0))
        percentage = (100 * total / ALLOWANCE_WH).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        over_allowance = total > ALLOWANCE_WH
    known = [row['wh'] for row in rows if row['wh'] is not None]
    return {
        "rows": rows, "total_wh": total, "allowance_wh": ALLOWANCE_WH,
        "percentage": percentage, "over_allowance": over_allowance,
        **({'known_total_wh': sum(known)} if total is None and known else {}),
    }
