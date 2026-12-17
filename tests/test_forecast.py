from datetime import datetime, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest

from solarfix.app import Unavailable
from solarfix.forecast import DISTRICTS, ForecastService, SARAWAK_TIME, summarize_forecast

TODAY = datetime(2026, 12, 7, 10, tzinfo=SARAWAK_TIME)
DATES = ["2026-12-08", "2026-12-09", "2026-12-10"]


def met_day(date, morning, afternoon, summary=None, timing="Petang", district="Ds514"):
    return {
        "date": date, "location": {"location_id": district}, "morning_forecast": morning,
        "afternoon_forecast": afternoon, "summary_forecast": summary or afternoon, "summary_when": timing,
    }


def no_model(*_):
    pytest.fail("Known district lookup should skip Bedrock")


def test_afternoon_thunderstorms_do_not_warn_and_exact_alias_uses_cached_met(monkeypatch):
    monkeypatch.setitem(DISTRICTS['Ds514'], 'coordinates', None)
    feed = [met_day(date, " Tiada Hujan ", "Ribut petir di kebanyakan tempat") for date in DATES]
    calls = []

    def fetch(url):
        calls.append(parse_qs(urlsplit(url).query))
        return feed

    now = TODAY
    service = ForecastService(fetch, lambda: now)
    status, result = service.handle({"place": "Batang Ai"}, no_model)
    assert status == 200 and result["status"] == "complete"
    assert result["district"] == "Lubok Antu" and len(DISTRICTS) == 45
    assert result["low_sun_days"] == 0 and result["tonight_limit_wh"] is None
    assert [day["condition"] for day in result["days"]] == ["storm"] * 3
    assert service.handle({"district_id": "Ds514"}, no_model)[1] == result
    assert calls == [{"contains": ["Ds514@location__location_id"], "limit": ["7"]}]
    now += timedelta(hours=3)
    service.handle({"district_id": "Ds514"}, no_model)
    assert len(calls) == 2


def test_two_consecutive_days_and_clamp_use_solar_when_available():
    solar = {date: Decimal(hours) for date, hours in zip(DATES, ("2.8", "2.9", "4.0"))}
    result = summarize_forecast(DATES, {}, solar)
    assert result["low_sun_days"] == 2 and result["tonight_limit_wh"] == 1900
    assert [day["expected_charge_wh"] for day in result["days"]] == [2100, 2175, 3000]
    floor = summarize_forecast(DATES, {}, dict.fromkeys(DATES, Decimal("1")))
    assert floor["tonight_limit_wh"] == 1500
    ceiling = summarize_forecast(DATES, {}, dict.fromkeys(DATES, Decimal("6")))
    assert ceiling["tonight_limit_wh"] == 3000 and ceiling["low_sun_days"] == 0


def test_open_meteo_outage_uses_met_and_unknown_forecasts_break_a_run(monkeypatch):
    monkeypatch.setitem(DISTRICTS, "Ds514", {**DISTRICTS["Ds514"], "coordinates": [1, 111]})
    base = [
        met_day(DATES[0], "Hujan", "Ribut petir"),
        met_day(DATES[1], "Tidak diketahui", "Bunyi tidak dikenali"),
        met_day(DATES[2], "Hujan", "Hujan di beberapa tempat"),
    ]
    calls = []

    def fetch(url):
        calls.append(urlsplit(url))
        if calls[-1].hostname == "api.open-meteo.com":
            raise TimeoutError
        return base

    assert ForecastService(fetch, lambda: TODAY).handle({"district_id": "Ds514"}, no_model)[1]["low_sun_days"] == 0
    solar_query = parse_qs(calls[-1].query)
    assert solar_query["daily"] == ["shortwave_radiation_sum"] and solar_query["timezone"] == ["Asia/Kuching"]
    base[1] = met_day(DATES[1], "Tiada Hujan", "Ribut petir", timing="Sepanjang Hari")
    result = ForecastService(fetch, lambda: TODAY).handle({"district_id": "Ds514"}, no_model)[1]
    assert result["low_sun_days"] == 3 and result["tonight_limit_wh"] is None and result["sources"] == ["met"]
    base.clear()
    assert ForecastService(fetch, lambda: TODAY).handle({"district_id": "Ds514"}, no_model)[1] == {"status": "unavailable"}


def test_model_suggestions_require_confirmation_and_private_input_is_rejected():
    def fetch(_):
        pytest.fail("Forecast provider called before district confirmation")

    service = ForecastService(fetch, lambda: TODAY)
    queries = []

    def resolve(place, candidates, villages):
        queries.append(place)
        assert candidates["Ds514"] == "Lubok Antu" and "Rh Pengabang" in villages
        return {"district_ids": ["Ds514", "Ds001", "Ds514"]}

    assert service.handle({"place": "Kampung Contoh"}, resolve) == (200, {
        "status": "confirm", "districts": [{"district_id": "Ds514", "name": "Lubok Antu"}],
    })
    assert service.handle({"place": "Place resident@example.test"}, resolve)[0] == 400
    assert service.handle({"district_id": "Ds001"}, resolve)[0] == 400
    assert service.handle({"latitude": 1, "longitude": 111}, resolve)[0] == 400
    assert queries == ["Kampung Contoh"]

    def unavailable(*_):
        raise Unavailable

    assert service.handle({"place": "Kampung Contoh"}, unavailable) == (200, {"status": "no_match"})
