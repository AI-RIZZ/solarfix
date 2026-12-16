import io
import json
import urllib.error

import pytest
from botocore.credentials import Credentials

from solarfix import gateway, lambda_handler
from solarfix.gateway import GatewayClient


URL = "https://gateway.example.test/prod/v1/converse"
REPLY = {"output": {"message": {"role": "assistant", "content": [{"text": "{}"}]}}, "stopReason": "end_turn"}
REQUEST = {
    "modelId": "bedrock-model", "system": [{"text": "system"}],
    "messages": [{"role": "user", "content": [{"text": "case"}]}],
    "inferenceConfig": {"maxTokens": 1024, "temperature": 0},
}


class Bedrock:
    def __init__(self):
        self.calls = []

    def converse(self, **request):
        self.calls.append(("converse", request))
        return "bedrock"

    def invoke_model(self, **request):
        self.calls.append(("invoke_model", request))
        return "bedrock"


@pytest.fixture(autouse=True)
def reset_pause(monkeypatch):
    monkeypatch.setattr(GatewayClient, "paused_until", 0.0)


def client(monkeypatch, respond, *, remaining=26):
    sent = []

    def fake_open(request, timeout):
        sent.append((request, timeout))
        return respond()

    monkeypatch.setattr(gateway, "_open", fake_open)
    bedrock = Bedrock()
    return GatewayClient(bedrock, url=URL, model="haiku-5.5", region="ap-southeast-5",
                         credentials=type("C", (), {"get_frozen_credentials": lambda _: Credentials("test", "test", "test")})(),
                         remaining_seconds=lambda: remaining), bedrock, sent


def reply(value):
    return lambda: io.BytesIO(json.dumps(value).encode())


def failure(status):
    def respond():
        raise urllib.error.HTTPError(URL, status, "failed", {}, io.BytesIO())
    return respond


def test_text_assessment_is_signed_and_uses_the_gateway_model(monkeypatch):
    subject, bedrock, sent = client(monkeypatch, reply(REPLY))
    assert subject.converse(**REQUEST) == REPLY
    (request, timeout), = sent
    body = json.loads(request.data)
    assert body["modelId"] == "haiku-5.5" and body["inferenceConfig"] == {"maxTokens": gateway.MIN_TOKENS}
    assert "/ap-southeast-5/execute-api/aws4_request" in request.headers["Authorization"]
    assert timeout == gateway.READ_TIMEOUT and not bedrock.calls


@pytest.mark.parametrize("respond", [
    failure(403), failure(500), reply({}), reply([]), reply({**REPLY, "stopReason": "max_tokens"}),
    lambda: io.BytesIO(b"not json"),
])
def test_gateway_failures_use_bedrock_with_the_original_request(monkeypatch, respond):
    subject, bedrock, _ = client(monkeypatch, respond)
    assert subject.converse(**REQUEST) == "bedrock"
    assert bedrock.calls == [("converse", REQUEST)]


def test_timeout_uses_bedrock(monkeypatch):
    def respond():
        raise TimeoutError
    subject, _, _ = client(monkeypatch, respond)
    assert subject.converse(**REQUEST) == "bedrock"


def test_spent_quota_pauses_the_gateway(monkeypatch):
    subject, bedrock, sent = client(monkeypatch, failure(429))
    subject.converse(**REQUEST)
    subject.converse(**REQUEST)
    assert len(sent) == 1 and len(bedrock.calls) == 2


PHOTO = {**REQUEST, "messages": [{"role": "user", "content": [
    {"text": "x"}, {"image": {"format": "jpeg", "source": {"bytes": b"\xff\xd8jpeg"}}}]}]}


def test_photo_goes_to_the_gateway_as_base64(monkeypatch):
    subject, bedrock, sent = client(monkeypatch, reply(REPLY), remaining=gateway.MIN_REMAINING_PHOTO)
    assert subject.converse(**PHOTO) == REPLY
    (request, _), = sent
    image = json.loads(request.data)["messages"][0]["content"][1]["image"]
    assert image == {"format": "jpeg", "source": {"bytes": "/9hqcGVn"}} and not bedrock.calls


def test_failed_photo_falls_back_to_bedrock_only_when_time_is_left(monkeypatch):
    subject, bedrock, _ = client(monkeypatch, failure(500), remaining=gateway.BEDROCK_PHOTO_SECONDS)
    assert subject.converse(**PHOTO) == "bedrock" and bedrock.calls == [("converse", PHOTO)]
    late, late_bedrock, _ = client(monkeypatch, failure(500), remaining=gateway.MIN_REMAINING_PHOTO)
    with pytest.raises(TimeoutError):
        late.converse(**PHOTO)
    assert not late_bedrock.calls


def test_chat_and_short_deadlines_stay_on_bedrock(monkeypatch):
    subject, bedrock, sent = client(monkeypatch, reply(REPLY))
    subject.invoke_model(modelId="chat")
    late, late_bedrock, late_sent = client(monkeypatch, reply(REPLY), remaining=gateway.MIN_REMAINING - 1)
    late.converse(**REQUEST)
    assert not sent and not late_sent and len(bedrock.calls) == 1 and len(late_bedrock.calls) == 1


def test_gateway_is_off_unless_configured(monkeypatch):
    monkeypatch.delenv("SOLARFIX_GATEWAY_URL", raising=False)
    monkeypatch.setenv("SOLARFIX_GATEWAY_MODEL", "haiku-5.5")
    bedrock = Bedrock()
    assert lambda_handler._assessment_client(bedrock, None) is bedrock


def test_chat_runs_as_json_tool_calls_through_the_gateway(monkeypatch):
    from solarfix.bedrock import BedrockProvider

    texts = iter(['{"tool": "energy_calc", "arguments": {"appliances": []}}', '```json\n{"reply": "ok"}\n```'])
    subject, bedrock, sent = client(monkeypatch, lambda: io.BytesIO(json.dumps(
        {**REPLY, "output": {"message": {"role": "assistant", "content": [{"text": next(texts)}]}}}).encode()))
    provider = BedrockProvider(subject, "primary", "refusal", lambda: 26)
    first = provider.reply("chat", scenario="x", language="en", attempt=0, question="How much?")
    (tool,) = first.content
    assert first.stop_reason == "tool_use" and tool["name"] == "energy_calc" and tool["id"].startswith("toolu_gw")
    result = {**tool, "result": {"total_wh": 100}}
    second = provider.reply("chat", scenario="x", language="en", attempt=0, question="How much?", tool_results=(result,))
    assert second.stop_reason == "end_turn" and second.content == {"reply": "ok"}
    first_body, second_body = (json.loads(request.data) for request, _ in sent)
    assert "energy_calc" in first_body["system"][0]["text"] and "toolConfig" not in first_body
    assert json.loads(second_body["messages"][0]["content"][0]["text"])["tool_results"][0]["result"] == {"total_wh": 100}
    assert not bedrock.calls


def test_a_refused_request_logs_its_kind_size_and_reason_but_not_the_text(monkeypatch, caplog):
    def respond():
        raise urllib.error.HTTPError(URL, 400, "failed", {}, io.BytesIO(b'{"message": "Input is too long for requested model."}'))
    subject, _, _ = client(monkeypatch, respond)
    with caplog.at_level("WARNING", logger="solarfix.gateway"):
        assert subject.converse(**REQUEST) == "bedrock"
    assert "status=400 kind=text bytes=" in caplog.text
    assert "reason=Input_is_too_long_for_requested_model." in caplog.text
    text = json.dumps(REQUEST["messages"])
    assert not any(len(word) > 6 and word in caplog.text for word in text.split() if word.isalpha())
