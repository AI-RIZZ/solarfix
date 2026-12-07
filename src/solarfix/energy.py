import re
from decimal import Decimal, ROUND_HALF_UP

from solarfix.contracts import read_json, validate

ALLOWANCE_WH = 3000
DEFAULTS = read_json("config/appliance_defaults.json")
ALIASES = {
    "refrigerator": "fridge",
    "television": "tv",
    "led lights": "led light",
    "led bulb": "led light",
    "led bulbs": "led light",
    "light": "led light",
    "lights": "led light",
    "lamp": "led light",
    "lamps": "led light",
    "mobile phone charger": "phone charger",
}
LIGHTING = re.compile(r"\b(?:lights?|lamps?|leds?|lampu)\b", re.IGNORECASE)
LIGHTING_USE = re.compile(
    r"\b(?:use[ds]?|using|run(?:s|ning)?|on for|guna(?:kan)?|digunakan|dinyalakan|dipakai)\b"
    r"|\b\d+(?:\.\d+)?\s*(?:w(?:atts?)?|h(?:ours?|rs?)?|jam)\b",
    re.IGNORECASE,
)


def appliance_name(name: str) -> str:
    key = " ".join(name.casefold().split())
    return ALIASES.get(key, key)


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
        duty_cycle = defaults.get("duty_cycle", Decimal(1))
        energy = None
        if watts is not None and hours is not None:
            energy = Decimal(str(watts)) * Decimal(str(hours)) * duty_cycle
        used_default = (
            (appliance["watts"] is None and watts is not None)
            or (appliance["hours"] is None and hours is not None)
            or duty_cycle != 1
        )
        estimated = appliance.get("estimated", False) or (used_default and defaults.get("estimated", False))
        rows.append({"name": name, "watts": watts, "hours": hours, "wh": energy, "estimated": estimated})

    total = None
    percentage = None
    over_allowance = None
    if rows and all(row["wh"] is not None for row in rows):
        total = sum((row["wh"] for row in rows), Decimal(0))
        percentage = (100 * total / ALLOWANCE_WH).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        over_allowance = total > ALLOWANCE_WH
    return {
        "rows": rows, "total_wh": total, "allowance_wh": ALLOWANCE_WH,
        "percentage": percentage, "over_allowance": over_allowance,
    }
