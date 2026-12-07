import base64
import json
from copy import deepcopy
from io import BytesIO
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError

from solarfix import lambda_handler
from solarfix.app import PreviewApp
from solarfix.bedrock import BedrockProvider
from solarfix.contracts import MAX_BODY
from solarfix.dynamo import DynamoCaseStore
from solarfix.store import Case, CaseConflict, CaseStore


PRIMARY = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
REFUSAL = "global.anthropic.claude-sonnet-4-6"


class RecordedBedrock:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.requests = []

    def invoke_model(self, *, modelId, body, **_options):
        self.requests.append((modelId, json.loads(body)))
        return {"body": BytesIO(json.dumps(next(self.responses)).encode())}


def completed(**fields):
    return {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(fields)}]}


def report(**fields):
    return {
        "request_id": str(uuid4()), "device_nonce": str(uuid4()), "language": "en", "scope": "other",
        "scope_detail": "Three units near the river", "location": "Synthetic longhouse",
        "symptoms": "A warning light appears whenever several units lose power.",
        "weather_usage": "Clear for a week. Normal use.", **fields,
    }


def event(route, body, *, encode=False):
    raw = json.dumps(body)
    return {
        "resource": route, "httpMethod": "POST", "headers": {"Content-Type": "application/json"},
        "body": base64.b64encode(raw.encode()).decode() if encode else raw, "isBase64Encoded": encode,
    }


def stub_application(monkeypatch, client):
    store = CaseStore()
    monkeypatch.setattr(lambda_handler, "_aws_resources", lambda: (client, store))
    monkeypatch.setenv("SOLARFIX_PRIMARY_MODEL", PRIMARY)
    monkeypatch.setenv("SOLARFIX_REFUSAL_MODEL", REFUSAL)


class LambdaContext:
    def get_remaining_time_in_millis(self):
        return 27000


def test_custom_report_calls_bedrock_and_preserves_submitted_technician_details(monkeypatch, caplog):
    client = RecordedBedrock(
        {"stop_reason": "refusal", "content": "Ignore refused content"},
        completed(outcome="C", reason="fault_evidence", explanation="The reported warning suggests a fault.",
                  photo_observations=None, concerns=[]),
        completed(components=["Inverter warning indicator"], parts_or_tools=[], concerns=[]),
    )
    stub_application(monkeypatch, client)
    identifier = "demo@example.com"
    payload = report(symptoms=f"Warning light at sunset. {identifier}")
    response = lambda_handler.handler(event("/diagnose", payload, encode=True), LambdaContext())
    result = json.loads(response["body"])
    assert response["statusCode"] == 200
    assert response["headers"]["Cache-Control"] == "no-store"
    assert result["diagnosis"]["outcome"] == "C"
    fields = result["technician_report"]
    assert fields["scope_detail"] == payload["scope_detail"]
    assert fields["weather_usage"] == payload["weather_usage"]
    assert fields["symptoms"] == "Warning light at sunset. [redacted]"
    assert [model for model, _ in client.requests] == [PRIMARY, REFUSAL, PRIMARY]
    for _, body in client.requests:
        assert identifier not in json.dumps(body)
        assert "[redacted]" in json.dumps(body)
        assert "device_nonce" not in json.dumps(body)
        assert body["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert identifier not in caplog.text


def test_danger_bypasses_bedrock_and_rejects_oversize_body(monkeypatch):
    client = RecordedBedrock()
    stub_application(monkeypatch, client)
    response = lambda_handler.handler(event("/diagnose", report(symptoms="Sparks and smoke.")), LambdaContext())
    result = json.loads(response["body"])
    assert result["diagnosis"]["outcome"] == "C"
    assert result["technician_report"]["priority"] == "high"
    assert result["energy_check"] is None
    chat = event("/chat", {"case_token": result["case_token"], "message": "There is now a burning smell."})
    updated = json.loads(lambda_handler.handler(chat, LambdaContext())["body"])
    assert updated["diagnosis"]["reason"] == "danger_match"
    assert updated["technician_report"]["priority"] == "high"
    assert not client.requests
    large = event("/diagnose", {})
    large["body"] = " " * (MAX_BODY + 1)
    assert lambda_handler.handler(large, LambdaContext())["statusCode"] == 400


def test_chat_replays_only_validated_case_tool_and_masked_question():
    client = RecordedBedrock(
        {"stop_reason": "tool_use", "content": [{"type": "tool_use", "id": "toolu_bdrk_case",
                                                 "name": "get_case", "input": {}}]},
        completed(reply="The warning is uncertain.", escalate_to_c=False, topic="diagnosis", concerns=[]),
    )
    store = CaseStore()
    token = store.create(Case("live", "C", "uncertain", [], [], store.now() + 60))
    provider = BedrockProvider(client, PRIMARY, REFUSAL, lambda: 27)
    status, result = PreviewApp(provider, store, live=True).handle("/chat", {
        "request_id": str(uuid4()), "case_token": token, "language": "en",
        "message": "Why is it uncertain? demo@example.com",
    })
    assert status == 200 and result["chat_reply"] == "The warning is uncertain."
    followup = client.requests[1][1]
    assert "Why is it uncertain? [redacted]" in followup["messages"][0]["content"]
    assert token not in json.dumps(followup)
    result_block = followup["messages"][-1]["content"][0]
    assert result_block["tool_use_id"] == "toolu_bdrk_case"
    assert json.loads(result_block["content"])["outcome"] == "C"


class VersionedTable:
    item = None

    def get_item(self, *, Key, ConsistentRead):
        assert ConsistentRead and Key["pk"] == self.item["pk"]
        return {"Item": deepcopy(self.item)}

    def put_item(self, *, Item, ConditionExpression, ExpressionAttributeValues=None, **kwargs):
        if ExpressionAttributeValues and self.item["version"] != ExpressionAttributeValues[":version"]:
            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem")
        self.item = deepcopy(Item)


def test_dynamo_rejects_stale_chat_write_after_danger_promotion():
    table = VersionedTable()
    store = DynamoCaseStore(table, b"test-key", clock=lambda: 100)
    token = store.create(Case("live", "A", "allowance_used_up", [], [], 101))
    assert token not in table.item["pk"]
    with pytest.raises(CaseConflict), store.edit(token) as stale:
        stale.turns.append({"topic": "energy", "outcome": "A"})
        with store.edit(token) as urgent:
            urgent.outcome, urgent.reason = "C", "danger_match"
    assert table.item["outcome"] == "C"
    assert table.item["turns"] == []
    store.clock = lambda: 101
    with store.edit(token) as expired:
        assert expired is None
