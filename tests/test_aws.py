import base64
import json
from copy import deepcopy
from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import pytest
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from solarfix import lambda_handler
from solarfix.app import PreviewApp, Unavailable
from solarfix.bedrock import BedrockProvider
from solarfix.contracts import MAX_BODY
from solarfix.dynamo import DynamoCaseStore
from solarfix.forecast import ForecastService, SARAWAK_TIME
from solarfix.store import Case, CaseConflict, CaseStore


PRIMARY = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
REFUSAL = "global.anthropic.claude-sonnet-4-6"


def test_bedrock_client_has_separate_image_and_text_timeouts(monkeypatch):
    class Session:
        def client(self, service, *, config):
            assert service == 'bedrock-runtime'
            return config

    monkeypatch.setattr(lambda_handler, '_aws_session', Session)
    lambda_handler._bedrock_client.cache_clear()
    try:
        image = lambda_handler._bedrock_client(image=True)
        text = lambda_handler._bedrock_client()
        assert (image.read_timeout, text.read_timeout) == (13, 8)
        assert all(config.retries == {'total_max_attempts': 1} for config in (image, text))
        assert sum(config.connect_timeout + config.read_timeout for config in (image, text)) == 23 < 27
    finally:
        lambda_handler._bedrock_client.cache_clear()


@pytest.mark.parametrize(('response_format', 'valid'), [
    ('{}', True),
    ('```json\n{}\n```', True),
    ('```\r\n{}\r\n```', True),
    ('```json\n{}\n```\nExtra commentary.', False),
])
def test_converse_photo_reply_accepts_a_single_json_object(response_format, valid):
    findings = {'observations': ['Cracked cover.'], 'components': ['Battery cover']}

    class RecordedConverse:
        def converse(self, **request):
            assert request['messages'][0]['content'][1]['image']['source']['bytes'] == b'fake-jpeg'
            return {'stopReason': 'end_turn', 'output': {'message': {
                'content': [{'text': response_format.format(json.dumps(findings))}],
            }}}

    provider = BedrockProvider(RecordedConverse(), PRIMARY, REFUSAL, lambda: 27)
    args = dict(scenario='live', language='en', attempt=0, image=b'fake-jpeg')
    if valid:
        assert provider.reply('photo_check', **args).content == findings
    else:
        with pytest.raises(Unavailable):
            provider.reply('photo_check', **args)


def test_live_fact_prompt_excludes_weather_estimates_and_model_calculations():
    class RecordedConverse:
        def converse(self, **request):
            prompt = request['system'][0]['text']
            schema = json.loads(prompt.split('Match this schema: ', 1)[1])
            assert set(schema['properties']['appliances']['items']['properties']) == {'name', 'qty', 'watts', 'hours'}
            assert 'outcome' not in schema['properties']
            assert 'explanation' not in schema['properties'] and 'explanation' not in schema['required']
            assert 'technician_check is one short sentence under 150 characters, or null.' in prompt
            assert json.loads(request['messages'][0]['content'][0]['text']) == {
                'language': 'en', 'facts': {'symptoms': 'Lights go off at 8 pm every night.'}, 'answers': {},
            }
            assert request['inferenceConfig']['temperature'] == 0
            return {'stopReason': 'end_turn', 'output': {'message': {'content': [{'text': '{}'}]}}}

    provider = BedrockProvider(RecordedConverse(), PRIMARY, REFUSAL, lambda: 27)
    provider.reply('assessment', scenario='live', language='en', attempt=0,
                   facts={'symptoms': 'Lights go off at 8 pm every night.'}, answers={},
                   estimated_sun='Normal sun', previous_result='C', allowed_questions=['appliances'])



def test_photo_assessment_uses_its_own_model(monkeypatch):
    class RecordedConverse:
        def __init__(self):
            self.models = []

        def converse(self, **request):
            self.models.append(request['modelId'])
            assert any('image' in block for block in request['messages'][0]['content'])
            return {'stopReason': 'end_turn', 'output': {'message': {'content': [{'text': '{}'}]}}}

    client = RecordedConverse()
    monkeypatch.setenv("SOLARFIX_PRIMARY_MODEL", "global.anthropic.claude-haiku-5-5")
    monkeypatch.setenv("SOLARFIX_REFUSAL_MODEL", "global.anthropic.claude-sonnet-5-5")
    monkeypatch.setenv("SOLARFIX_PHOTO_MODEL", "global.anthropic.claude-sonnet-4-6")
    lambda_handler._provider(client, LambdaContext()).reply(
        'assessment', scenario='live', language='en', attempt=0,
        facts={'symptoms': 'Burnt smell from the controller.'}, answers={}, image=b'\xff\xd8jpeg')
    assert client.models == ["global.anthropic.claude-sonnet-4-6"]


def test_each_photo_is_its_own_image_block():
    class RecordedConverse:
        content = None

        def converse(self, **request):
            RecordedConverse.content = request['messages'][0]['content']
            return {'stopReason': 'end_turn', 'output': {'message': {'content': [{'text': '{}'}]}}}

    BedrockProvider(RecordedConverse(), PRIMARY, REFUSAL, lambda: 27).reply(
        'assessment', scenario='live', language='en', attempt=0,
        facts={'symptoms': 'Burnt smell from the controller.'}, answers={}, image=(b'\xff\xd8one', b'\xff\xd8two', b'\xff\xd8three'))
    images = [block['image']['source']['bytes'] for block in RecordedConverse.content if 'image' in block]
    assert images == [b'\xff\xd8one', b'\xff\xd8two', b'\xff\xd8three']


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


def stub_application(monkeypatch, client, store=None):
    if store is None:
        store = CaseStore()
    monkeypatch.setattr(lambda_handler, "_aws_resources", lambda: (client, store))
    monkeypatch.setattr(lambda_handler, "_bedrock_client", lambda *, image=False: client)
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


def test_chat_reads_stored_appliance_quantities():
    class DecimalTable(VersionedTable):
        def get_item(self, **request):
            # The real table returns every number as Decimal.
            response = super().get_item(**request)
            return {"Item": decode_decimals(response["Item"])} if "Item" in response else response

    def decode_decimals(value):
        if isinstance(value, dict):
            return {key: decode_decimals(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [decode_decimals(item) for item in value]
        return Decimal(value) if type(value) is int else value

    client = RecordedBedrock(completed(reply="Use less tonight.", escalate_to_c=False, topic="diagnosis", concerns=[]))
    store = DynamoCaseStore(DecimalTable(), b"test-key", clock=lambda: 100)
    token = store.create(Case("live", "B", "low_sun", [], [{"name": "tv", "qty": 2, "watts": 100, "hours": 5}], 200))
    provider = BedrockProvider(client, PRIMARY, REFUSAL, lambda: 27)
    status, result = PreviewApp(provider, store, live=True).handle("/chat", {
        "request_id": str(uuid4()), "case_token": token, "language": "en", "message": "What happens next?",
    })
    assert status == 200 and result["chat_reply"] == "Use less tonight."


def test_rainy_report_and_chat_merge_use_computed_totals(monkeypatch):
    client = RecordedBedrock(
        completed(outcome="B", reason="low_sun", explanation="Several rainy days.", photo_observations=None, concerns=[]),
        completed(appliances=[
            {"name": name, "watts": None, "hours": 4, "estimated": True}
            for name in ("freezer", "TV", "rice cooker")
        ]),
        {"stop_reason": "tool_use", "content": [{
            "type": "tool_use", "id": "toolu_energy", "name": "energy_calc",
            "input": {"appliances": [
                {"name": "freezer", "hours": 10.0, "watts": None, "estimated": True},
                {"name": "TV", "hours": 3.0, "watts": None, "estimated": False},
            ]},
        }]},
        completed(reply="The freezer and TV use about 640 Wh, or 21.3% of your allowance. The full table totals 3,440 Wh.",
                  escalate_to_c=False, topic="energy", concerns=[]),
        {"stop_reason": "tool_use", "content": [{
            "type": "tool_use", "id": "toolu_read_energy", "name": "energy_calc", "input": {"appliances": []},
        }]},
        completed(reply="The saved estimate is 3,440 Wh.", escalate_to_c=False, topic="energy", concerns=[]),
    )
    store = DynamoCaseStore(VersionedTable(), b"test-key", clock=lambda: 100)
    stub_application(monkeypatch, client, store)

    initial = lambda_handler.handler(event("/diagnose", report(
        scope="single_house", scope_detail="", symptoms="Lights go off at 9 pm and return in the morning.",
        weather_usage="Rain for three days. Freezer, TV and rice cooker used every evening.",
    )), LambdaContext())
    result = json.loads(initial["body"])
    assert initial["statusCode"] == 200
    assert result["energy_check"]["total_wh"] == 3280
    assert result["energy_check"]["percentage"] == 109.3
    assert all(row["hours"] == 4 and row["wh"] is not None for row in result["energy_check"]["rows"])

    def follow_up(message):
        response = lambda_handler.handler(event("/chat", {
            "request_id": str(uuid4()), "case_token": result["case_token"], "language": "en", "message": message,
        }), LambdaContext())
        assert response["statusCode"] == 200
        return json.loads(response["body"])

    update = follow_up("Freezer all night, TV 7–10 pm. Is that too much?")
    assert update["expires_at"] == result["expires_at"]
    assert update["case_token"] == result["case_token"]
    energy = update["energy_check"]
    assert [(row["watts"], row["hours"], row["wh"]) for row in energy["rows"]] == [
        (100, 10, 400), (80, 3, 240), (700, 4, 2800),
    ]
    assert energy["total_wh"] == 3440 and energy["percentage"] == 114.7
    assert "640 Wh" in update["chat_reply"] and "3,440 Wh" in update["chat_reply"] and "wattage" not in update["chat_reply"]
    assert follow_up("What is the updated energy estimate?")["energy_check"] == energy

    model_context = json.loads(client.requests[2][1]["messages"][0]["content"])
    assert [row["watts"] for row in model_context["appliances"]] == [100, 80, 700]
    tool_message = client.requests[3][1]["messages"][-1]["content"][0]
    tool_energy = json.loads(tool_message["content"])
    assert tool_energy.pop("changed_appliances") == {"total_wh": 640, "percentage": 21.3}
    assert [row["name"] for row in tool_energy.pop("highest_use_first")] == ["rice cooker", "freezer", "tv"]
    assert tool_energy == energy


@pytest.mark.parametrize("lighting_usage, expected", [
    ("", ["tv"]),
    (" An LED light is used for five hours.", ["led light", "tv"]),
])
def test_light_outage_is_only_counted_when_lighting_usage_is_reported(lighting_usage, expected):
    client = RecordedBedrock(
        completed(outcome="B", reason="low_sun", explanation="Rainy days.", photo_observations=None, concerns=[]),
        completed(appliances=[
            {"name": "lights", "watts": None, "hours": 1, "estimated": True},
            {"name": "TV", "watts": None, "hours": 4, "estimated": True},
        ]),
    )
    provider = BedrockProvider(client, PRIMARY, REFUSAL, lambda: 27)
    status, result = PreviewApp(provider, CaseStore(), live=True).handle("/diagnose", report(
        symptoms="Lights go off at 9 pm and come back in the morning.",
        weather_usage="Rain for three days, TV used every evening." + lighting_usage,
    ))
    assert status == 200
    assert [row["name"] for row in result["energy_check"]["rows"]] == expected
    assert result["energy_check"]["total_wh"] is not None


def test_forecast_lambda_never_initializes_case_storage_or_logs_place(monkeypatch, caplog):
    from datetime import datetime

    class RecordedConverse:
        requests = []

        def converse(self, **request):
            self.requests.append(request)
            return {"stopReason": "end_turn", "output": {"message": {"content": [
                {"text": '```json\n{"district_ids": ["Ds514"]}\n```'}]}}}

    client = RecordedConverse()
    service = ForecastService(fetch=lambda _: [], clock=lambda: datetime(2026, 12, 7, tzinfo=SARAWAK_TIME))
    monkeypatch.setattr(lambda_handler, "_forecast_service", lambda: service)
    monkeypatch.setattr(lambda_handler, "_bedrock_client", lambda **_settings: client)
    monkeypatch.setattr(lambda_handler, "_aws_resources", lambda: pytest.fail("Forecast initialized case storage"))
    monkeypatch.setenv("SOLARFIX_PRIMARY_MODEL", PRIMARY)
    monkeypatch.setenv("SOLARFIX_REFUSAL_MODEL", REFUSAL)
    place = "Synthetic Place"

    with caplog.at_level("INFO", logger="solarfix.lambda"):
        response = lambda_handler.handler(event("/forecast", {"place": place}), LambdaContext())
    assert response["statusCode"] == 200 and response["headers"]["Cache-Control"] == "no-store"
    assert json.loads(response["body"])["districts"] == [{"district_id": "Ds514", "name": "Lubok Antu"}]
    request, = client.requests
    context = json.loads(request["messages"][0]["content"][0]["text"])
    assert request["modelId"] == PRIMARY and "Match this schema: " in request["system"][0]["text"]
    assert set(context) == {"language", "place", "districts", "villages"} and "Rh Pengabang" in context["villages"]
    assert "toolConfig" not in request and place not in caplog.text


class VersionedTable:
    item = None

    def update_item(self, **_):
        return {}

    def get_item(self, *, Key, ConsistentRead):
        assert ConsistentRead and Key["pk"] == self.item["pk"]
        return {"Item": TypeDeserializer().deserialize(TypeSerializer().serialize(self.item))}

    def put_item(self, *, Item, ConditionExpression, ExpressionAttributeValues=None, **kwargs):
        TypeSerializer().serialize(Item)
        if ExpressionAttributeValues and self.item["version"] != ExpressionAttributeValues[":version"]:
            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem")
        self.item = deepcopy(Item)


def test_follow_up_reads_saved_appliance_quantities_from_dynamo(monkeypatch):
    client = RecordedBedrock(
        {"stop_reason": "tool_use", "content": [{
            "type": "tool_use", "id": "toolu_energy", "name": "energy_calc", "input": {"appliances": []},
        }]},
        completed(reply="Four LED lights use about 200 Wh.", escalate_to_c=False, topic="energy", concerns=[]),
    )
    store = DynamoCaseStore(VersionedTable(), b"test-key", clock=lambda: 100)
    token = store.create(Case("live", "B", "low_sun", [], [
        {"name": "led light", "qty": 4, "watts": 10, "hours": 5},
    ], 200, weather={"forecast_limit_wh": 1400}))
    with store.edit(token) as case:
        assert type(case.weather["forecast_limit_wh"]) is int
    stub_application(monkeypatch, client, store)
    response = lambda_handler.handler(event("/chat", {
        "request_id": str(uuid4()), "case_token": token, "language": "en", "message": "How much energy do the lights use?",
    }), LambdaContext())
    assert response["statusCode"] == 200
    result = json.loads(response["body"])
    assert result["energy_check"]["total_wh"] == 200
    assert result["energy_check"]["rows"][0]["qty"] == 4
    assert json.loads(client.requests[0][1]["messages"][0]["content"])["appliances"][0]["qty"] == 4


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


def test_newer_models_drop_temperature_and_thinking():
    requests = []

    class Recorded:
        def converse(self, **request):
            requests.append(request)
            return {'stopReason': 'end_turn', 'output': {'message': {'content': [{'text': '{}'}]}}}

    haiku, sonnet = 'global.anthropic.claude-haiku-5-5', 'global.anthropic.claude-sonnet-5-5'
    provider = BedrockProvider(Recorded(), haiku, sonnet, lambda: 27)
    provider.reply('assessment', scenario='live', language='en', attempt=0, facts={'symptoms': 'Lights off at night.'}, answers={})
    assert 'temperature' not in requests[0]['inferenceConfig']
    assert requests[0]['additionalModelRequestFields'] == {'thinking': {'type': 'disabled'}}
    from solarfix.bedrock import thinking_off
    assert thinking_off(sonnet) == {'thinking': {'type': 'between_tools'}} and thinking_off(PRIMARY) == {}
