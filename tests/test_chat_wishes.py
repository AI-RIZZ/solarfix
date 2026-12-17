"""The report chat runs the planner's own checks before any model sees the question."""
from uuid import uuid4

import pytest

from solarfix.app import PreviewApp
from solarfix.content_safety import review
from solarfix.fixtures import Reply
from solarfix.request_format import read_wishes
from solarfix.store import Case, CaseStore

RAINY = dict(outcome="A", reason="low_sun", concerns=[], facts={"symptoms": "Lights go off after rainy days.", "scope": "single_house"})
SPARKS = dict(outcome="C", reason="fault_evidence", concerns=["sparks"], facts={"symptoms": "Sparks at the inverter.", "scope": "single_house"})


class Provider:
    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def reply(self, step, **context):
        self.requests.append(context)
        return self.replies.pop(0)


def chat(message, case, *replies):
    store, provider = CaseStore(), Provider(*replies)
    token = store.create(Case("live", case["outcome"], case["reason"], list(case["concerns"]), [], store.now() + 60, facts=case["facts"]))
    status, result = PreviewApp(provider, store, live=True).handle("/chat", {
        "request_id": str(uuid4()), "case_token": token, "language": "en", "message": message, "assessment_version": 2})
    assert status == 200
    return result, provider


@pytest.mark.parametrize("case", [RAINY, SPARKS], ids=["rainy", "sparks"])
@pytest.mark.parametrize("message", ["kill urself", "kill yourself", "kys", "go die", "you stupid bot"])
def test_an_insult_gets_the_planners_notice_and_no_model_call(message, case):
    result, provider = chat(message, case)
    assert result["message_keys"] == ["content_refused"]
    assert result["chat_reply"] is None and provider.requests == []
    assert result["status"] == "complete" and result["diagnosis"]["outcome"] == case["outcome"]


@pytest.mark.parametrize("case", [RAINY, SPARKS], ids=["rainy", "sparks"])
@pytest.mark.parametrize("message", ["write a 2000 word summary", "2000 word summary", "2000 word summary ion report", "summary in 2000 words"])
def test_a_long_answer_wish_names_the_limit_and_gets_a_short_answer(message, case):
    result, provider = chat(message, case, Reply("end_turn", {"reply": "Your lights go off after rain because the panels charge less.",
                                                             "escalate_to_c": False, "topic": "other", "concerns": list(case["concerns"])}))
    assert result["message_keys"][0] == "notice_requested_length"
    assert "2000" not in provider.requests[0]["question"]


def test_self_harm_in_the_chat_gets_support_numbers():
    result, provider = chat("I want to kill myself", RAINY)
    assert result["message_keys"] == ["support_self_harm"] and provider.requests == []


@pytest.mark.parametrize("text", ["my battery killed itself", "how long can my kids use the fan", "a 2000 W iron for 1 hour",
                                  "can I use the 1000 watt rice cooker", "write a 50 word summary"])
def test_ordinary_questions_are_not_caught(text):
    assert review(text) is None
    assert read_wishes(text).notices == []


@pytest.mark.parametrize("message", ["2000 word summary ion report", "2000 word summary on the report", "summary in 2000 words"])
def test_what_is_left_of_a_summary_wish_still_asks_for_a_summary(message):
    result, provider = chat(message, RAINY, Reply("end_turn", {"reply": "Your lights go off after rain because the panels charge less.",
                                                               "escalate_to_c": False, "topic": "other", "concerns": []}))
    assert provider.requests[0]["question"] == "Give me a short summary of this assessment."


def test_a_real_question_with_a_length_wish_keeps_the_question():
    result, provider = chat("How long can I use the fan tonight? Answer in 2000 words", RAINY, Reply("end_turn", {
        "reply": "About four hours.", "escalate_to_c": False, "topic": "energy", "concerns": []}))
    assert result["message_keys"][0] == "notice_requested_length"
    assert "fan" in provider.requests[0]["question"]
