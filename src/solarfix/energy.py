from decimal import Decimal, ROUND_HALF_UP

from solarfix.contracts import validate

ALLOWANCE_WH = 3000
TYPICAL_WATTS = {
    "led light": 10, "fan": 50, "tv": 80, "rice cooker": 700,
    "freezer": 100, "kettle": 1500, "iron": 1000, "phone charger": 10,
}


def calculate_energy(appliances: list[dict], *, inferred: bool = True) -> dict:
    validate("Appliances", {"appliances": appliances})
    rows = []
    for appliance in appliances:
        name = appliance["name"].strip()
        watts = appliance["watts"]
        estimated = inferred or watts is None
        if watts is None:
            watts = TYPICAL_WATTS.get(name.casefold())
        hours = appliance["hours"]
        energy = None
        if watts is not None and hours is not None:
            energy = Decimal(str(watts)) * Decimal(str(hours))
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
