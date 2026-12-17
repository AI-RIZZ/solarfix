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


def replies(*steps):
    """Answers each gateway request with the next step: a reply, or an HTTP status to fail with."""
    queue = list(steps)

    def respond():
        step = queue.pop(0)
        if isinstance(step, int):
            raise urllib.error.HTTPError(URL, step, "failed", {}, io.BytesIO())
        return io.BytesIO(json.dumps(step).encode())
    return respond


def test_a_quick_text_failure_tries_the_backup_gateway_model(monkeypatch):
    subject, bedrock, sent = client(monkeypatch, replies(500, REPLY))
    subject.models = ["haiku-5.5", "gpt-6-luna"]
    assert subject.converse(**REQUEST) == REPLY
    assert [json.loads(request.data)["modelId"] for request, _ in sent] == ["haiku-5.5", "gpt-6-luna"]
    assert not bedrock.calls


def test_a_spent_quota_skips_the_backup_and_uses_bedrock(monkeypatch):
    subject, bedrock, sent = client(monkeypatch, replies(429, REPLY))
    subject.models = ["haiku-5.5", "gpt-6-luna"]
    assert subject.converse(**REQUEST) == "bedrock" and len(sent) == 1


def test_the_backup_is_skipped_when_time_is_short(monkeypatch):
    times = iter([26, gateway.MIN_REMAINING - 1, gateway.MIN_REMAINING - 1])
    subject, bedrock, sent = client(monkeypatch, replies(500, REPLY))
    subject.models, subject.remaining_seconds = ["haiku-5.5", "gpt-6-luna"], lambda: next(times)
    assert subject.converse(**REQUEST) == "bedrock" and len(sent) == 1


def test_photos_never_use_the_backup_gateway_model(monkeypatch):
    subject, bedrock, sent = client(monkeypatch, replies(500, REPLY), remaining=gateway.BEDROCK_PHOTO_SECONDS)
    subject.models = ["haiku-5.5", "gpt-6-luna"]
    assert subject.converse(**PHOTO) == "bedrock" and len(sent) == 1


def test_a_failed_photo_model_falls_back_to_the_primary_model_on_bedrock_directly():
    from solarfix.bedrock import BedrockProvider

    class Direct(Bedrock):
        def converse(self, **request):
            self.calls.append(request["modelId"])
            if request["modelId"] == "sonnet-4.6":
                raise RuntimeError("busy")
            return {"stopReason": "end_turn", "output": {"message": {"content": [
                {"text": '{"observations": ["Burnt socket"], "components": ["Socket"]}'}]}}}

    class Gateway:  # stands in for GatewayClient, which falls back to the photo model itself
        def __init__(self, bedrock):
            self.bedrock = bedrock

        def converse(self, **request):
            return self.bedrock.converse(**request)

    direct = Direct()
    provider = BedrockProvider(direct, "haiku-4.5", "sonnet-4.6", lambda: 26, image_client=Gateway(direct), photo_model="sonnet-4.6")
    answer = provider.reply("photo_check", scenario="x", language="en", attempt=1, image=[b"jpeg"])
    assert direct.calls == ["sonnet-4.6", "haiku-4.5"] and answer.content["observations"] == ["Burnt socket"]


def test_the_planner_backup_runs_only_after_a_quick_failure(monkeypatch):
    monkeypatch.setenv("SOLARFIX_GATEWAY_URL", URL)
    monkeypatch.setenv("SOLARFIX_GATEWAY_MODEL", "haiku-5.5")
    monkeypatch.setenv("SOLARFIX_GATEWAY_BACKUP_MODEL", "gpt-6-luna")
    monkeypatch.delenv("SOLARFIX_GUARDRAIL_ID", raising=False)
    monkeypatch.setattr(lambda_handler, "_aws_session", lambda: type("S", (), {
        "region_name": "ap-southeast-5", "get_credentials": lambda _: None})())
    planner = lambda_handler._assessment_client(Bedrock(), None)
    assert planner.models == ["haiku-5.5", "gpt-6-luna"]
    clock = iter([100.5, 112.0])
    monkeypatch.setattr(gateway.time, "monotonic", lambda: next(clock))
    planner.call_started = 100.0
    assert planner.remaining_seconds() >= gateway.MIN_REMAINING  # 0.5 s in: the backup may run
    assert planner.remaining_seconds() < gateway.MIN_REMAINING   # 12 s in: straight to Bedrock


def test_the_template_sets_the_backup_model_from_the_tests():
    from pathlib import Path

    template = Path("infra/template.yaml").read_text(encoding="utf-8")
    assert "AllowedValues: ['', gpt-6-luna]\n    Default: gpt-6-luna" in template
    assert template.count("SOLARFIX_GATEWAY_BACKUP_MODEL: !Ref GatewayBackupModel") == 2


def test_a_refusal_goes_to_bedrock_not_to_the_backup_model(monkeypatch):
    refused = {**REPLY, "stopReason": "refusal"}
    subject, bedrock, sent = client(monkeypatch, replies(refused, REPLY))
    subject.models = ["haiku-5.5", "gpt-6-luna"]
    assert subject.converse(**REQUEST) == "bedrock" and len(sent) == 1


def test_the_chat_retry_after_a_refusal_goes_straight_to_the_refusal_model_on_bedrock(monkeypatch):
    from solarfix.bedrock import BedrockProvider

    subject, bedrock, sent = client(monkeypatch, reply(REPLY))
    answer = {"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"reply": "ok"}'}]}
    bedrock.invoke_model = lambda **request: bedrock.calls.append(("invoke_model", request["modelId"])) or {
        "body": io.BytesIO(json.dumps(answer).encode())}
    provider = BedrockProvider(subject, "primary", "refusal", lambda: 26)
    retry = provider.reply("chat", scenario="x", language="en", attempt=1, question="How much?")
    assert retry.content == {"reply": "ok"} and not sent and bedrock.calls == [("invoke_model", "refusal")]


def test_live_photos_skip_the_gateway_and_go_to_bedrock(monkeypatch):
    """Photos are read on Bedrock (the photo model, guardrail attached), never through the gateway."""
    monkeypatch.setenv("SOLARFIX_GATEWAY_URL", "https://gateway.example/v1")
    monkeypatch.setenv("SOLARFIX_GATEWAY_MODEL", "haiku-5.5")
    monkeypatch.setenv("SOLARFIX_PHOTO_ANALYSIS", "true")
    clients = []

    def bedrock_client(*, image=False, read_timeout=None):
        clients.append(image)
        return ("image" if image else "text", len(clients))

    seen = {}
    monkeypatch.setattr(lambda_handler, "_bedrock_client", bedrock_client)
    monkeypatch.setattr(lambda_handler, "_aws_resources", lambda: (bedrock_client(), object()))
    monkeypatch.setattr(lambda_handler, "_assessment_client", lambda client, context: ("gateway", client))
    monkeypatch.setattr(lambda_handler, "_provider", lambda client, context, *, image_client=None: seen.update(image=image_client) or object())
    monkeypatch.setattr(lambda_handler, "PreviewApp", lambda *a, **k: object(), raising=False)
    monkeypatch.setattr(lambda_handler, "_forecast_service", lambda: type("F", (), {"diagnosis_history": None})())
    monkeypatch.setattr(lambda_handler, "_area_keys", lambda: None)
    lambda_handler._application(None)
    assert seen["image"][0] == "image"
