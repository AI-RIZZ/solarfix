import io
import json
from pathlib import Path

from solarfix.bedrock import BedrockProvider
from solarfix.guardrail import GuardedBedrock
from tests.test_gateway import REPLY, REQUEST, client


class Runtime:
    """A stand-in bedrock-runtime client that records each call."""

    def __init__(self, action="NONE", fails=False, body=None):
        self.calls = []
        self.action = action
        self.fails = fails
        self.body = body or {"stop_reason": "end_turn", "content": [{"type": "text", "text": "{}"}]}

    def converse(self, **request):
        self.calls.append(("converse", request))
        return REPLY

    def invoke_model(self, **request):
        self.calls.append(("invoke_model", request))
        return {"body": io.BytesIO(json.dumps(self.body).encode())}

    def apply_guardrail(self, **request):
        self.calls.append(("apply_guardrail", request))
        if self.fails:
            raise RuntimeError("down")
        action = self.action.get(request["source"], "NONE") if isinstance(self.action, dict) else self.action
        return {"action": action}


def test_every_bedrock_call_carries_the_guardrail():
    runtime = Runtime()
    guarded = GuardedBedrock(runtime, "gr-123")
    guarded.converse(**REQUEST)
    guarded.invoke_model(modelId="m", body=b"{}")
    (_, converse), (_, invoke) = runtime.calls
    assert converse["guardrailConfig"] == {"guardrailIdentifier": "gr-123", "guardrailVersion": "DRAFT", "trace": "disabled"}
    assert (invoke["guardrailIdentifier"], invoke["guardrailVersion"]) == ("gr-123", "DRAFT")


def test_only_the_residents_words_are_checked():
    runtime = Runtime(action="GUARDRAIL_INTERVENED")
    request = {**REQUEST, "messages": [{"role": "user", "content": [{"text": "bad words"}, {"image": {}}]},
                                       {"role": "assistant", "content": [{"text": "earlier reply"}]}]}
    assert GuardedBedrock(runtime, "gr-123").blocks(request)
    (_, checked), = runtime.calls
    assert checked["source"] == "INPUT" and checked["content"] == [{"text": {"text": "bad words"}}]


def test_a_failed_check_lets_the_call_go_ahead():
    assert not GuardedBedrock(Runtime(fails=True), "gr-123").blocks(REQUEST)


def test_blocked_words_skip_the_gateway_and_get_the_guarded_bedrock_reply(monkeypatch):
    subject, bedrock, sent = client(monkeypatch, lambda: io.BytesIO(json.dumps(REPLY).encode()))
    subject.guard = GuardedBedrock(Runtime(action="GUARDRAIL_INTERVENED"), "gr-123")
    assert subject.converse(**REQUEST) == "bedrock"
    assert sent == [] and bedrock.calls == [("converse", REQUEST)]


def test_allowed_words_still_use_the_gateway(monkeypatch):
    subject, bedrock, sent = client(monkeypatch, lambda: io.BytesIO(json.dumps(REPLY).encode()))
    subject.guard = GuardedBedrock(Runtime(), "gr-123")
    assert subject.converse(**REQUEST) == REPLY
    assert len(sent) == 1 and bedrock.calls == []


def test_a_bad_gateway_answer_is_dropped_and_bedrock_answers_with_the_guardrail(monkeypatch):
    subject, bedrock, sent = client(monkeypatch, lambda: io.BytesIO(json.dumps(REPLY).encode()))
    runtime = Runtime(action={"OUTPUT": "GUARDRAIL_INTERVENED"})
    subject.guard = GuardedBedrock(runtime, "gr-123")
    assert subject.converse(**REQUEST) == "bedrock"
    assert len(sent) == 1 and bedrock.calls == [("converse", REQUEST)]
    (_, before), (_, after) = runtime.calls
    texts = [block["text"] for block in REPLY["output"]["message"]["content"] if "text" in block]
    assert before["source"] == "INPUT"
    assert after["source"] == "OUTPUT" and after["content"] == [{"text": {"text": text}} for text in texts]


def test_a_good_gateway_answer_is_checked_and_kept(monkeypatch):
    subject, bedrock, sent = client(monkeypatch, lambda: io.BytesIO(json.dumps(REPLY).encode()))
    runtime = Runtime()
    subject.guard = GuardedBedrock(runtime, "gr-123")
    assert subject.converse(**REQUEST) == REPLY
    assert [call["source"] for _, call in runtime.calls] == ["INPUT", "OUTPUT"] and bedrock.calls == []


def test_a_failed_answer_check_keeps_the_gateway_answer():
    assert not GuardedBedrock(Runtime(fails=True), "gr-123").blocks_reply(REPLY)


def test_a_guardrail_block_on_invoke_model_is_a_refusal():
    runtime = Runtime(body={"amazon-bedrock-guardrailAction": "INTERVENED", "stop_reason": "end_turn",
                            "content": [{"type": "text", "text": "SolarFix can only help with your solar power system."}]})
    provider = BedrockProvider(GuardedBedrock(runtime, "gr-123"), "primary", "refusal", lambda: 26)
    reply = provider.reply("chat", scenario="x", language="en", attempt=0, question="something hateful")
    assert reply.stop_reason == "refusal"


def test_the_template_attaches_the_guardrail_to_both_functions():
    template = (Path(__file__).parents[1] / "infra" / "template.yaml").read_text(encoding="utf-8")
    assert "Type: AWS::Bedrock::Guardrail" in template
    assert template.count("SOLARFIX_GUARDRAIL_ID: !GetAtt Guardrail.GuardrailId") == 2
    assert template.count("Action: bedrock:ApplyGuardrail") == 2
    for alarm in ("RefusedRequestsAlarm", "ServerErrorsAlarm"):
        assert f"  {alarm}:\n" in template


def test_the_template_has_no_budget_because_ap_southeast_5_cannot_create_one():
    template = (Path(__file__).parents[1] / "infra" / "template.yaml").read_text(encoding="utf-8")
    assert "AWS::Budgets::Budget" not in template
