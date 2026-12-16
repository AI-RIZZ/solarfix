import json
from uuid import uuid4

import pytest

from solarfix.app import PreviewApp, Unavailable
from solarfix.assessment import chat_copy
from solarfix.energy import calculate_energy, energy_figures, figures_supported
from solarfix.fixtures import CATALOGS, Reply
from solarfix.store import Case, CaseStore


APPLIANCES = [
    {"name": "kettle", "qty": 1, "watts": 1500, "hours": 1},
    {"name": "rice cooker", "qty": 1, "watts": 1000, "hours": 2},
    {"name": "tv", "qty": 1, "watts": 100, "hours": 5},
]
FACTS = {"symptoms": "Lights stopped at 8 pm.", "weather_usage": "Sunny.", "scope": "single_house"}


@pytest.mark.parametrize(("text", "supported"), [
    ("The TV used 500 watt-hours (0.5 kWh).", True),
    ("You used 4,000 Wh, 1,000 Wh over your 3000 Wh allowance.", True),
    ("That is 133.3% of the allowance, or about 133 percent.", True),
    ("Your 1500 watt kettle ran for 1 hour.", True),
    ("Jumlahnya 4000 Wh sehari.", True),
    ("Call 999 if there is a fire.", True),
    ("No figures here.", True),
    ("Your total daily use is 4.5 kWh.", False),
    ("Your system uses about 5.5 kWh daily.", False),
    ("Your system uses 5500 Wh daily.", False),
    ("Together you used 480.", False),
    ("That is 26% of your allowance.", False),
    ("Jumlahnya 4500 watt jam.", False),
])
def test_chat_figures_must_match_the_calculated_energy(text, supported):
    assert figures_supported(text, energy_figures(calculate_energy(APPLIANCES))) is supported


def test_long_replies_keep_their_leading_sentences():
    long = " ".join(["word"] * 31) + "."
    assert chat_copy("Use less tonight. " + long) == "Use less tonight."
    assert chat_copy(" ".join(["word"] * 22) + ".") is not None
    assert chat_copy(long) is None
    assert chat_copy("Turn off the inverter.") is None
    assert chat_copy("The batteries are depleted.") is None


class Provider:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []

    def reply(self, step, **context):
        self.requests.append(context)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def says(text, topic="energy", **changes):
    return Reply("end_turn", {"reply": text, "escalate_to_c": False, "topic": topic, "concerns": [], **changes})


def ask(*replies, outcome="B", reason="allowance_used_up", appliances=APPLIANCES, language="en"):
    store, provider = CaseStore(), Provider(*replies)
    token = store.create(Case("live", outcome, reason, [], [dict(row) for row in appliances], store.now() + 60, facts=FACTS))
    status, result = PreviewApp(provider, store, live=True).handle("/chat", {
        "request_id": str(uuid4()), "case_token": token, "language": language, "message": "How much did I use?",
    })
    assert status == 200
    return result, provider


def test_chat_receives_the_computed_totals_and_assessment():
    result, provider = ask(says("You used 4,000 Wh today."))
    assert result["chat_reply"] == "You used 4,000 Wh today."
    context, = provider.requests
    assert context["energy"]["total_wh"] == 4000 and "correction" not in context
    assert context["assessment"]["technician_visit_needed"] is False
    assert context["assessment"]["explanation"] == CATALOGS["en"]["explain_allowance_used_up"]


def test_wrong_total_is_corrected_once():
    result, provider = ask(says("You used 5500 Wh."), says("You used 4000 Wh."))
    assert result["chat_reply"] == "You used 4000 Wh."
    assert "correction" in provider.requests[1]


@pytest.mark.parametrize("second", [says("You used 4500 Wh."), Unavailable()])
@pytest.mark.parametrize("language", ["en", "ms", "iba"])
def test_repeated_wrong_total_uses_the_app_total(second, language):
    result, _ = ask(says("You used 5500 Wh."), second, language=language)
    assert "4,000 Wh" in result["chat_reply"] and "133.3%" in result["chat_reply"]


def test_unsafe_reply_uses_the_case_explanation():
    unsafe = says("Open the battery box.", topic="diagnosis")
    result, _ = ask(unsafe, unsafe, outcome="C", reason="fault_evidence", appliances=[])
    assert result["chat_reply"] == CATALOGS["en"]["explain_fault_evidence"]


def test_new_hazard_is_not_delayed_by_a_wording_retry():
    result, provider = ask(says("You used 5500 Wh.", topic="diagnosis", escalate_to_c=True, concerns=["sparks"]))
    assert len(provider.requests) == 1
    assert result["diagnosis"]["outcome"] == "C" and "safety_keep_away" in result["message_keys"]


def test_figures_from_a_requested_change_are_allowed():
    change = {"name": "kettle", "watts": None, "hours": 0.5, "estimated": False}
    result, _ = ask(
        Reply("tool_use", [{"id": "toolu_1", "name": "energy_calc", "arguments": {"appliances": [change]}}]),
        says("The kettle would use 750 Wh. Your total falls to 3,250 Wh."),
    )
    assert "3,250 Wh" in result["chat_reply"] and result["energy_check"]["total_wh"] == 3250
    assert json.dumps(result["energy_check"]["percentage"], default=float) == "108.3"


def ask_case(*replies, concerns=(), reason="fault_evidence", symptoms="The inverter beeps.", message="hello"):
    store, provider = CaseStore(), Provider(*replies)
    token = store.create(Case("live", "C", reason, list(concerns), [], store.now() + 60,
                              facts={**FACTS, "symptoms": symptoms}))
    status, result = PreviewApp(provider, store, live=True).handle("/chat", {
        "request_id": str(uuid4()), "case_token": token, "language": "en", "message": message, "assessment_version": 2,
    })
    assert status == 200
    return result


def test_repeating_the_existing_escalation_does_not_replace_the_answer():
    result = ask_case(says("Hello! What would you like to know?", topic="other", escalate_to_c=True))
    assert result["chat_reply"] == "Hello! What would you like to know?" and result["message_keys"] == []


def test_a_known_hazard_keeps_the_warning_beside_the_answer():
    result = ask_case(says("Please contact your caretaker.", topic="safety", escalate_to_c=True, concerns=["sparks"]),
                      concerns=["sparks"], reason="danger_match")
    assert result["chat_reply"] == "Please contact your caretaker."
    assert result["message_keys"] == ["safety_keep_away"]


def test_another_hazard_still_replaces_the_answer():
    result = ask_case(says("Stay away.", topic="safety", escalate_to_c=True, concerns=["sparks", "other_risk"]),
                      concerns=["sparks"], reason="danger_match")
    assert result["chat_reply"] is None
    assert result["message_keys"] == ["call_caretaker", "safety_keep_away"]
    assert result["technician_report"]["safety_concerns"] == ["sparks", "other_risk"]


def test_words_in_the_residents_report_do_not_block_the_answer():
    result = ask_case(says("Hello!", topic="other"), symptoms="The lights turn off at night. Can you fix it?")
    assert result["status"] == "complete" and result["chat_reply"] == "Hello!"
    assert result["technician_report"]["symptoms"] == "The lights turn off at night. Can you fix it?"


def test_refused_or_unusable_small_talk_gets_the_help_text():
    help_text = CATALOGS["en"]["chat_friendly_fallback"]
    refusal = Reply("refusal", None)
    assert ask_case(refusal, refusal)["chat_reply"] == help_text
    unsafe = says("Open the battery box.", topic="other")
    assert ask_case(unsafe, unsafe)["chat_reply"] == help_text
    blocked = ask_case(refusal, refusal, concerns=["sparks"], reason="danger_match")
    assert blocked["chat_reply"] is None and blocked["message_keys"] == ["call_caretaker"]


@pytest.mark.parametrize("claim", [
    "Yes, your report has been sent.", "I've booked a technician for Friday.", "I have now saved your note.",
    "Laporan telah dihantar.", "The system usually recovers within a few days of good weather.",
    "Bateri akan pulih dalam beberapa hari.", "Keep an eye on your battery gauge.", "The sun will help. Keep the solar panels clear of shade.",
])
def test_claims_the_app_cannot_back_are_replaced(claim):
    assert ask_case(says(claim, topic="other"), says("Nothing has been sent.", topic="other"))["chat_reply"] == "Nothing has been sent."
    assert ask_case(says(claim, topic="other"), says(claim, topic="other"))["chat_reply"] != claim


@pytest.mark.parametrize("reply", [
    "Your report has not been sent.", "I haven't booked anything.", "No visit has been booked.",
    "Once your caretaker has been contacted, they can arrange a technician.", "There was little sun in the last few days.",
    "A technician can check the batteries.", "Please keep clear of the solar equipment.",
    "Laporan belum dihantar.", "Cahaya matahari kurang dalam beberapa hari ini.",
])
def test_honest_replies_are_kept(reply):
    assert ask_case(says(reply, topic="other"))["chat_reply"] == reply


def test_card_details_are_masked_before_the_model_sees_them():
    from solarfix.safety import redact

    masked = redact("My IC is 990101-14-5678 and my card is 4111 1111 1111 1234, expiry 09/28, CVV 123. Fan 50 W, 6 hours.")
    assert not any(value in masked for value in ("5678", "4111", "1234", "09/28", "123"))
    assert masked.endswith("Fan 50 W, 6 hours.")
    assert redact("Lights off at 10 pm on 12/09, 3 nights, 350 Wh of 3000 Wh") == "Lights off at 10 pm on 12/09, 3 nights, 350 Wh of 3000 Wh"
