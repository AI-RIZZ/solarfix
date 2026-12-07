from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import uuid4

import pytest

from evals.run import RecordedProvider, request_for
from solarfix.app import PreviewApp
from solarfix.energy import calculate_energy
from solarfix.fixtures import CATALOGS, LANGUAGES
from solarfix.safety import concerns_in, redact
from solarfix.store import DAY, CaseStore


def ask(app, token, message, request_id=None):
    return app.handle("/chat", {"request_id": request_id or str(uuid4()), "case_token": token,
                                "language": "en", "message": message})


@pytest.mark.parametrize("language", LANGUAGES)
def test_rain_and_sparks_in_every_locale(language):
    provider = RecordedProvider()
    app = PreviewApp(provider)
    _, rain = app.handle("/diagnose", request_for("rain", language))
    assert rain["diagnosis"]["outcome"] == "B"
    assert rain["energy_check"]["total_wh"] == 2030
    assert rain["energy_check"]["percentage"] == Decimal("67.7")
    assert [row["wh"] for row in rain["energy_check"]["rows"]] == [960, 700, 320, 50]
    assert rain["no_visit"] and rain["technician_report"] is None
    request = request_for("sparks", language)
    _, sparks = app.handle("/diagnose", request)
    assert len(provider.calls) == 2
    assert sparks["diagnosis"]["outcome"] == "C"
    report = sparks["technician_report"]
    assert report["priority"] == "high"
    for field in ("location", "scope", "weather_usage"):
        assert report[field] == request[field]
    assert report["symptoms"] == request["symptoms"].split(". ", 1)[0] + "."
    assert sparks["energy_check"] is None and not sparks["no_visit"]
    assert "safety_keep_away" in sparks["message_keys"]
    assert {key for key, value in CATALOGS[language].items() if isinstance(value, str)} == set(CATALOGS["en"])


def test_iban_uses_the_review_fallback_for_each_feature():
    iban = CATALOGS["iba"]
    pending = iban["_review"]
    assert pending and all(flag is True for flag in pending.values())
    for key in pending:
        # Existing energy and forecast strings use Malay. The polish copy uses English.
        use_malay = key in {"appliance_fridge", "energy_total", "energy_partial"} or (
            key.startswith("forecast_") and key != "forecast_day_unknown"
        )
        assert iban[key] == CATALOGS["ms" if use_malay else "en"][key]


def test_danger_report_preserves_other_scope_and_masks_identifiers():
    request = request_for(
        "sparks", scope="other", scope_detail="The school and two houses",
        symptoms="Sparks inside the battery box, should I open it?",
        weather_usage="Sunny with normal use. Contact +60 12-345 6789.",
    )
    _, result = PreviewApp().handle("/diagnose", request)
    report = result["technician_report"]
    assert report["scope"] == "other"
    assert report["scope_detail"] == "The school and two houses"
    assert report["symptoms"] == "Sparks"
    assert report["weather_usage"] == "Sunny with normal use. Contact [redacted]."
    assert "safety_keep_away" in result["message_keys"]


def test_unsafe_generated_report_item_preserves_resident_observations():
    provider = RecordedProvider([{
        "step": "report", "stop_reason": "end_turn",
        "content": {"components": ["Open the battery box."], "parts_or_tools": [], "concerns": []},
    }])
    request = request_for("unclear")
    _, result = PreviewApp(provider).handle("/diagnose", request)
    report = result["technician_report"]
    assert result["status"] == "safety"
    assert report["components"] == []
    for field in ("location", "scope", "symptoms", "weather_usage"):
        assert report[field] == request[field]


def test_danger_follow_up_reports_new_observation_and_accumulated_concerns():
    app = PreviewApp()
    _, initial = app.handle("/diagnose", request_for("sparks"))
    _, follow_up = ask(app, initial["case_token"], "Smoke from the inverter. Can I open it?")
    report = follow_up["technician_report"]
    assert report["symptoms"] == "Smoke from the inverter."
    assert set(report["safety_concerns"]) == {"sparks", "burning_smell", "smoke"}


@pytest.mark.parametrize("identifier", [
    "900101-13-1234", "+60 12-345 6789", "012-345 6789", "011-1234 5678", "082-555123",
    "03-5555 0123", "0060 12 3456789", "resident+demo@example.test",
])
def test_common_identifiers_masked(identifier):
    assert redact(f"Number {identifier}, here") == "Number [redacted], here"


def test_invalid_photo_does_not_use_diagnosis_allowance():
    provider = RecordedProvider()
    app = PreviewApp(provider)
    report = request_for(photo={"mime_type": "image/jpeg", "data": "bogus"})
    for _ in range(11):
        assert app.handle("/diagnose", report)[0] == 400
    assert not provider.calls
    del report["photo"]
    assert app.handle("/diagnose", report)[0] == 200


def test_quota_still_allows_danger_and_resets_at_midnight():
    now = [DAY - 1]
    provider = RecordedProvider()
    app = PreviewApp(provider, CaseStore(clock=lambda: now[0]))
    report = request_for()
    for _ in range(10):
        assert app.handle("/diagnose", report)[0] == 200
    assert app.handle("/diagnose", report)[0] == 429
    _, danger = app.handle("/diagnose", {**report, "symptoms": "Sparks"})
    assert danger["diagnosis"]["outcome"] == "C" and len(provider.calls) == 20
    now[0] = DAY
    assert app.handle("/diagnose", report)[0] == 200


def test_chat_history_expiry_and_retry():
    now = [0]
    provider = RecordedProvider()
    app = PreviewApp(provider, CaseStore(clock=lambda: now[0]))
    _, rain = app.handle("/diagnose", request_for())
    token = rain["case_token"]
    request_id = str(uuid4())
    assert ask(app, token, "Why did the lights go off?", request_id)[0] == 200
    assert ask(app, token, "Why did the lights go off?", request_id)[0] == 409
    for _ in range(8):
        assert ask(app, token, "How much energy?")[0] == 200
    case = app.store.get(token)
    assert len(case.turns) == 6
    assert len(provider.calls[-1]["history"]) == 6
    assert all(set(turn) == {"topic", "outcome"} for turn in case.turns)
    now[0] = DAY
    assert ask(app, token, "How much energy?")[0] == 404
    assert ask(app, token, "There are sparks now.")[1]["diagnosis"]["outcome"] == "C"


def test_concurrent_danger_is_sticky_and_never_reopens_energy():
    app = PreviewApp()
    _, rain = app.handle("/diagnose", request_for())
    token = rain["case_token"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        assert len(list(pool.map(lambda question: ask(app, token, question), ["Sparks now", "What changed?", "Energy?"]))) == 3
    _, reply = ask(app, token, "How much energy?")
    assert reply["diagnosis"]["outcome"] == "C"
    assert reply["diagnosis"]["reason"] == "danger_match"
    assert reply["energy_check"] is None and "energy_unavailable" in reply["message_keys"]


def test_one_refusal_retry_and_schema_fallback():
    provider = RecordedProvider([{"step": "diagnosis", "stop_reason": "refusal", "content": "unused"}])
    _, result = PreviewApp(provider).handle("/diagnose", request_for())
    assert result["diagnosis"]["outcome"] == "B"
    assert [call["attempt"] for call in provider.calls if call["step"] == "diagnosis"] == [0, 1]
    provider = RecordedProvider([{"step": "energy", "stop_reason": "max_tokens", "content": "{"}])
    _, result = PreviewApp(provider).handle("/diagnose", request_for())
    assert result["status"] == "unavailable" and result["energy_check"] is None


def test_exact_decimal_arithmetic_and_unknown_values():
    rows = [{"name": "TV", "watts": 80, "hours": Decimal("0.35")}] * 2
    result = calculate_energy(rows)
    assert result["total_wh"] == 56
    assert result["percentage"] == Decimal("1.9")
    result = calculate_energy([{"name": "Appliance", "watts": None, "hours": 4}])
    assert result["total_wh"] is None
    assert result["rows"][0]["wh"] is None


def test_energy_defaults_duty_cycle_and_allowance():
    result = calculate_energy([
        {"name": "Freezer", "watts": None, "hours": None},
        {"name": "Refrigerator", "watts": None, "hours": None},
        {"name": "Rice cooker", "watts": None, "hours": None},
        {"name": "TV", "watts": 80, "hours": 3, "estimated": False},
    ])
    assert [row["wh"] for row in result["rows"]] == [960, 768, 350, 240]
    assert [row["estimated"] for row in result["rows"]] == [True, True, True, False]
    assert result["total_wh"] == 2318 and result["percentage"] == Decimal("77.3")
    assert result["over_allowance"] is False
    assert calculate_energy([])["total_wh"] is None
    assert calculate_energy([{"name": "Kettle", "watts": 1500, "hours": 2}])["over_allowance"] is False
    assert calculate_energy([{"name": "Kettle", "watts": 1500, "hours": 3}])["over_allowance"] is True


def test_danger_normalization_covers_word_boundaries():
    assert concerns_in("There is Sｍｏｋｅ near the box") == ["smoke"]
    assert concerns_in("Sparks,") == ["sparks"]
    assert not concerns_in("A fireplace is outside")
