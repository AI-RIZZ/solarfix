import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import urlopen

from jsonschema.exceptions import ValidationError

from solarfix.app import Unavailable
from solarfix.contracts import decode_json, read_json, validate
from solarfix.safety import contains_personal_marker, phrase_text, redact
from solarfix.weather_evidence import past_sun, sign_weather

DISTRICTS = read_json("config/districts.json")
SYSTEM = read_json("config/system_defaults.json")
SARAWAK_TIME = timezone(timedelta(hours=8))
CACHE_SECONDS = 3 * 60 * 60
RESPONSE_LIMIT = 128 * 1024
# Real SARES names carry brackets, dots, commas, "/" and "@", and now and then a short number: "Sg Gaat (14)".
PLACE_NAME = re.compile(r"[^\W\d_]+(?:[ .,'’()/@&\-]+(?:[^\W\d_]+|\d{1,3}))*[ (),.]*")
WET_SUFFIXES = (
    "", " di beberapa tempat", " di beberapa tempat di kawasan pedalaman",
    " di satu dua tempat", " di satu dua tempat di kawasan pantai",
    " di satu dua tempat di kawasan pedalaman", " di kebanyakan tempat",
)
MET_CONDITIONS = {
    "tiada hujan": "dry",
    "berjerebu": "haze",
    **{f"hujan{suffix}": "rain" for suffix in WET_SUFFIXES},
    **{f"ribut petir{suffix}": "storm" for suffix in WET_SUFFIXES},
}
WET = {"rain", "storm"}


def _read_forecast(url: str, timeout=2.5):
    with urlopen(url, timeout=timeout) as response:
        data = response.read(RESPONSE_LIMIT + 1)
    if len(data) > RESPONSE_LIMIT:
        raise ValueError("Forecast response exceeds the size limit")
    return decode_json(data)


def _condition(value) -> str:
    return MET_CONDITIONS.get(phrase_text(value).strip(), "unknown") if isinstance(value, str) else "unknown"


def _met_forecast(fetch, district_id: str) -> dict:
    query = urlencode({"contains": f"{district_id}@location__location_id", "limit": 7})
    records = fetch(f"https://api.data.gov.my/weather/forecast?{query}")
    days = {}
    if not isinstance(records, list):
        return days
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("date"), str):
            continue
        location = record.get("location")
        if not isinstance(location, dict) or location.get("location_id") != district_id:
            continue
        morning = _condition(record.get("morning_forecast"))
        afternoon = _condition(record.get("afternoon_forecast"))
        summary = _condition(record.get("summary_forecast"))
        timing = record.get("summary_when")
        all_day = isinstance(timing, str) and phrase_text(timing).strip() == "sepanjang hari"
        low_sun = (morning in WET and afternoon in WET) or (all_day and summary in WET)
        if summary == "unknown":
            night = _condition(record.get("night_forecast"))
            summary = next((value for value in (afternoon, morning, night) if value != "unknown"), "unknown")
        if summary != "unknown":
            days[record["date"]] = (summary, low_sun)
    return days


def _solar_forecast(fetch, coordinates: list) -> dict:
    query = urlencode({
        "latitude": coordinates[0], "longitude": coordinates[1],
        "daily": "shortwave_radiation_sum", "timezone": "Asia/Kuching", "forecast_days": 4, "past_days": 3,
    })
    response = fetch(f"https://api.open-meteo.com/v1/forecast?{query}")
    daily = response.get("daily") if isinstance(response, dict) else None
    if not isinstance(daily, dict):
        return {}
    dates, radiation = daily.get("time"), daily.get("shortwave_radiation_sum")
    if not isinstance(dates, list) or not isinstance(radiation, list):
        return {}
    return {
        date: Decimal(str(value)) / Decimal("3.6")
        for date, value in zip(dates, radiation)
        if isinstance(date, str) and type(value) in (int, float, Decimal) and 0 <= value <= 100
    }


def _whole_wh(value: int | Decimal) -> int:
    return int(Decimal(value).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def charge_limit(sun_hours) -> int:
    allowance = SYSTEM['daily_allowance_wh']
    limit = allowance * sum(Decimal(str(hours)) for hours in sun_hours) / len(sun_hours) / SYSTEM['normal_sun_hours']
    return _whole_wh(max(SYSTEM['min_tonight_limit_wh'], min(allowance, limit)))


SHORT_FORMS = {"rumah": "rh", "sungai": "sg", "nanga": "ng", "bukit": "bkt", "kampung": "kpg", "kampong": "kpg",
               "batang": "btg"}


def place_key(text: str) -> str:
    return " ".join(SHORT_FORMS.get(word, word) for word in phrase_text(text).split())


DISTRICT_KEYS: dict[str, set[str]] = {}
for _district_id, _district in DISTRICTS.items():
    for _name in (_district["name"], *_district.get("aliases", ())):
        DISTRICT_KEYS.setdefault(place_key(_name), set()).add(_district_id)

SARES_VILLAGES = read_json("config/sares-villages.json")["villages"]
VILLAGE_KEYS: dict[str, set[str]] = {}
for _village in SARES_VILLAGES:
    _village["district_id"] = next(iter(DISTRICT_KEYS[place_key(_village["district"])]))
    for _name in (_village["name"], re.split(r"[(,]", _village["name"])[0]):
        if place_key(_name):
            VILLAGE_KEYS.setdefault(place_key(_name), set()).add(_village["district_id"])
# Built once, for the AI district step: "village name=district ID" for every SARES village.
VILLAGE_LIST = "; ".join(f"{village['name']}={village['district_id']}" for village in SARES_VILLAGES)


def match_district(place):
    """The district for a place, by exact lookup only: a SARES village, or a district name."""
    if not isinstance(place, str) or not place_key(place):
        return None
    key = place_key(place)
    villages = VILLAGE_KEYS.get(key, set())
    if len(villages) == 1:
        return next(iter(villages))
    for piece in (key, place_key(place.rsplit(",", 1)[-1])):
        districts = DISTRICT_KEYS.get(piece, set())
        if len(districts) == 1:
            return next(iter(districts))
    return None


def summarize_forecast(dates: list[str], met: dict, solar: dict) -> dict:
    days = []
    run = longest_run = 0
    for date in dates:
        sun_hours = solar.get(date)
        condition, met_low = met.get(date, ("unknown", False))
        charge = None
        if sun_hours is None:
            low_sun = met_low
        else:
            low_sun = sun_hours < SYSTEM["low_sun_threshold_hours"]
            charge = _whole_wh(SYSTEM["panel_kwp"] * 1000 * sun_hours * SYSTEM["performance_ratio"])
        run = run + 1 if low_sun else 0
        longest_run = max(longest_run, run)
        if condition == "unknown" and sun_hours is not None:
            condition = "low_sun" if low_sun else "sun"
        days.append({"date": date, "condition": condition, "expected_charge_wh": charge})

    tonight_limit = None
    if len(dates) >= 2 and all(date in solar for date in dates[:2]):
        tonight_limit = charge_limit([solar[date] for date in dates[:2]])
    return {"days": days, "low_sun_days": longest_run if longest_run >= 2 else 0, "tonight_limit_wh": tonight_limit}


class ForecastService:
    def __init__(self, fetch=_read_forecast, clock=lambda: datetime.now(SARAWAK_TIME), evidence_key=None):
        self.fetch = fetch
        self.clock = clock
        self.evidence_key = evidence_key
        self.cache: dict[tuple[str, str], tuple[datetime, dict]] = {}

    def diagnosis_history(self, district_id):
        district = DISTRICTS[district_id]
        if not district['coordinates']:
            return None
        now = self.clock()
        key = (district_id, 'diagnosis_solar')
        saved = self.cache.get(key)
        if saved and saved[0] > now:
            return saved[1]
        try:
            fetch = (lambda url: _read_forecast(url, timeout=2)) if self.fetch is _read_forecast else self.fetch
            solar = _solar_forecast(fetch, district['coordinates'])
            history = past_sun(now, district['name'], solar)
        except (OSError, HTTPException, ValueError):
            return None
        if history:
            dates = [(now.date() + timedelta(days=offset)).isoformat() for offset in (0, 1)]
            if all(date in solar for date in dates):
                history['forecast_limit_wh'] = charge_limit([solar[date] for date in dates])
            midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            self.cache[key] = (min(now + timedelta(hours=1), midnight), history)
        return history

    def handle(self, payload, resolve_districts) -> tuple[int, dict]:
        if not isinstance(payload, dict) or len(payload) != 1:
            return 400, {"status": "invalid_place"}
        if "district_id" in payload:
            district_id = payload["district_id"]
            if isinstance(district_id, str) and district_id in DISTRICTS:
                return self._for_district(district_id)
            return 400, {"status": "invalid_place"}

        place = payload.get("place")
        if not isinstance(place, str) or len(place) > 80:
            return 400, {"status": "invalid_place"}
        place = " ".join(redact(place).split())
        if not PLACE_NAME.fullmatch(place) or contains_personal_marker(place):
            return 400, {"status": "invalid_place"}
        district_id = match_district(place)
        if district_id:
            return self._for_district(district_id)
        candidates = {district_id: district["name"] for district_id, district in DISTRICTS.items()}
        try:
            # Only when the exact lookup finds nothing: the AI picks from the districts, helped by the village list.
            matches = validate("DistrictMatchModel", resolve_districts(place, candidates, VILLAGE_LIST))["district_ids"]
        except (Unavailable, ValidationError, ValueError, TimeoutError, OSError):
            return 200, {"status": "no_match"}
        suggestions = [
            {"district_id": district_id, "name": candidates[district_id]}
            for district_id in dict.fromkeys(matches) if district_id in candidates
        ]
        return 200, {"status": "confirm", "districts": suggestions} if suggestions else {"status": "no_match"}

    def _for_district(self, district_id: str) -> tuple[int, dict]:
        now = self.clock()
        dates = [(now.date() + timedelta(days=offset)).isoformat() for offset in (1, 2, 3)]
        for key in list(self.cache):
            if self.cache[key][0] <= now:
                del self.cache[key]
        district = DISTRICTS[district_id]
        met = self._cached(district_id, "met", now, lambda: _met_forecast(self.fetch, district_id))
        coordinates = district["coordinates"]
        solar = self._cached(district_id, "solar", now, lambda: _solar_forecast(self.fetch, coordinates)) if coordinates else {}
        if not any(date in met or date in solar for date in dates):
            return 200, {"status": "unavailable"}
        result = {
            "status": "complete", "district": district["name"], **summarize_forecast(dates, met, solar),
            "sources": [name for name, feed in (("met", met), ("solar", solar)) if any(date in feed for date in dates)],
        }
        history = past_sun(now, district['name'], solar)
        if self.evidence_key:
            result['past_sun'] = history
            today = solar.get(now.date().isoformat())
            result['today_sun_hours'] = today
            result['normal_sun_hours'] = SYSTEM['normal_sun_hours']
            if history:
                if all(day in solar for day in (now.date().isoformat(), dates[0])):
                    history['forecast_limit_wh'] = charge_limit([solar[now.date().isoformat()], solar[dates[0]]])
                expiry, _ = self.cache[(district_id, 'solar')]
                result['weather_evidence'] = sign_weather(history, expiry.timestamp(), self.evidence_key)
        return 200, result

    def _cached(self, district_id: str, source: str, now: datetime, read) -> dict:
        key = (district_id, source)
        if key in self.cache:
            return self.cache[key][1]
        try:
            days = read()
        except (OSError, HTTPException, ValueError):
            return {}
        if days:
            midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
            self.cache[key] = (min(now + timedelta(seconds=CACHE_SECONDS), midnight), days)
        return days
