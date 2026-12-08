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


def calculate_energy(appliances: list[dict]) -> dict:
    validate("Appliances", {"appliances": appliances})
    rows = []
    for appliance in appliances:
        key = appliance_name(appliance["name"])
        defaults = DEFAULTS.get(key, {})
        name = key if defaults else appliance["name"].strip()
        watts = appliance["watts"] if appliance["watts"] is not None else defaults.get("watts")
        hours = appliance["hours"] if appliance["hours"] is not None else defaults.get("hours")
        qty = appliance.get('qty', 1)
        duty_cycle = defaults.get("duty_cycle", Decimal(1))
        energy = None
        if defaults and watts is not None and hours is not None:
            energy = (qty * Decimal(str(watts)) * Decimal(str(hours)) * duty_cycle).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        used_default = (
            (appliance["watts"] is None and watts is not None)
            or (appliance["hours"] is None and hours is not None)
            or duty_cycle != 1
        )
        estimated = appliance.get("estimated", False) or (used_default and defaults.get("estimated", False))
        row = {"name": name, "watts": watts, "hours": hours, "wh": energy, "estimated": estimated}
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
