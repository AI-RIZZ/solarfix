import base64
import logging
import os
import time
from functools import cache

from solarfix.app import PreviewApp, Unavailable, envelope
from solarfix.bedrock import BedrockProvider
from solarfix.contracts import MAX_BODY, decode_json, encode_json

log = logging.getLogger("solarfix.lambda")
log.setLevel(logging.INFO)


@cache
def _aws_session():
    import boto3

    return boto3.session.Session()


@cache
def _bedrock_client(*, image=False, read_timeout=None):
    from botocore.config import Config

    config = Config(connect_timeout=1, read_timeout=read_timeout or (13 if image else 8), retries={"total_max_attempts": 1})
    client = _aws_session().client("bedrock-runtime", config=config)
    guardrail = os.environ.get("SOLARFIX_GUARDRAIL_ID")
    if not guardrail:
        return client
    from solarfix.guardrail import GuardedBedrock

    return GuardedBedrock(client, guardrail)


@cache
def _aws_resources():
    from botocore.config import Config

    from solarfix.dynamo import DynamoCaseStore

    no_retries = {"total_max_attempts": 1}
    table = _aws_session().resource("dynamodb", config=Config(connect_timeout=1, read_timeout=2, retries=no_retries)).Table(
        os.environ["SOLARFIX_CASE_TABLE"],
    )
    store = DynamoCaseStore(table, os.environ["SOLARFIX_COUNTER_KEY"].encode())
    return _bedrock_client(), store


def _provider(bedrock, context, *, image_client=None):
    return BedrockProvider(
        bedrock, os.environ["SOLARFIX_PRIMARY_MODEL"], os.environ["SOLARFIX_REFUSAL_MODEL"],
        lambda: context.get_remaining_time_in_millis() / 1000,
        image_client=image_client, photo_model=os.environ.get("SOLARFIX_PHOTO_MODEL"),
    )


def _assessment_client(bedrock, context):
    url, model = os.environ.get('SOLARFIX_GATEWAY_URL'), os.environ.get('SOLARFIX_GATEWAY_MODEL')
    if not url or not model:
        return bedrock
    from solarfix.gateway import GatewayClient

    session = _aws_session()
    from solarfix.gateway import CALL_BUDGET

    # The planner has no context: it gets a fixed budget per call, counted from the call's start.
    remaining = (lambda: context.get_remaining_time_in_millis() / 1000) if context else (
        lambda: CALL_BUDGET - (time.monotonic() - client.call_started))
    # The gateway can't use the guardrail, so the resident's words are checked with it first.
    guard = _bedrock_client() if os.environ.get("SOLARFIX_GUARDRAIL_ID") else None
    client = GatewayClient(bedrock, url=url, model=model, region=session.region_name,
                           credentials=session.get_credentials(), remaining_seconds=remaining, guard=guard,
                           backup_model=os.environ.get('SOLARFIX_GATEWAY_BACKUP_MODEL'))
    return client


def _application(context):
    bedrock, store = _aws_resources()
    key = os.environ.get('SOLARFIX_COUNTER_KEY', '').encode()
    photo_analysis = os.environ.get('SOLARFIX_PHOTO_ANALYSIS') == 'true'
    # Photos go straight to Bedrock (Claude Sonnet 4.6, guardrail attached), not to the gateway: on 17 December
    # Haiku 5.5 on the gateway missed the bare-wires judge photo 4 times in 14; Sonnet 4.6 was right 14 of 14.
    image_client = _bedrock_client(image=True) if photo_analysis else None
    return PreviewApp(_provider(_assessment_client(bedrock, context), context, image_client=image_client), store, live=True, evidence_key=key,
                      photo_analysis=photo_analysis, area_keys=_area_keys(),
                      weather_lookup=_forecast_service().diagnosis_history)


@cache
def _area_keys():
    from solarfix.around_me import AreaKeys

    root = os.environ.get('SOLARFIX_AREA_KEY')
    return AreaKeys(root.encode()) if root else None


@cache
def _forecast_service():
    from solarfix.forecast import ForecastService

    return ForecastService(evidence_key=os.environ.get('SOLARFIX_COUNTER_KEY', '').encode())


@cache
def _planner():
    from solarfix.plan_service import PlannerService

    # The gateway ignores tools, so it gets the plan as JSON written into the prompt.
    # If that fails, Bedrock's forced tool call answers; 10s gateway + 15s Bedrock fits the 27s Lambda.
    fallback = _NoFallback()
    gateway = _assessment_client(fallback, None)
    gateway = None if gateway is fallback else gateway
    return PlannerService("live", bedrock=_bedrock_client(read_timeout=13 if gateway else 16),
                          model=os.environ["SOLARFIX_PRIMARY_MODEL"], gateway=gateway,
                          refusal_model=os.environ.get("SOLARFIX_REFUSAL_MODEL"))


class _NoFallback:
    """The planner falls back to its own Bedrock tool call, not to a plain Converse request."""

    def converse(self, **_request):
        raise RuntimeError("gateway failed")


def _resolve_districts(context, place, districts, villages):
    # A short limit on each try: the resident is filling in the report, which never waits for this.
    client = _assessment_client(_bedrock_client(read_timeout=4), context)
    if hasattr(client, "read_timeout"):
        client.read_timeout = 4
    reply = _provider(client, context).reply(
        "district", scenario="forecast", language="en", attempt=0, place=place, districts=districts, villages=villages,
    )
    if reply.stop_reason != "end_turn":
        raise Unavailable
    return reply.content


def handler(event, context):
    started = time.monotonic()
    route = event.get("resource")
    if route not in ("/diagnose", "/chat", "/forecast", '/photo-check', '/energy-plan'):
        return _reply(404, envelope("en", "invalid_request", "invalid_request"))
    if event.get("httpMethod") != "POST":
        return _reply(405, envelope("en", "invalid_request", "invalid_request"))

    try:
        headers = {key.lower(): value for key, value in (event.get("headers") or {}).items()}
        body = event.get("body")
        if not isinstance(body, str) or headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise ValueError
        if event.get("isBase64Encoded"):
            if len(body) > 4 * ((MAX_BODY + 2) // 3):
                raise ValueError
            body = base64.b64decode(body, validate=True)
        else:
            body = body.encode("utf-8")
        if not 0 < len(body) <= MAX_BODY:
            raise ValueError
        payload = decode_json(body)
    except (ValueError, RecursionError):
        return _reply(400, envelope("en", "invalid_request", "invalid_request"))

    try:
        if route == "/forecast":
            status, result = _forecast_service().handle(payload, lambda place, districts, villages: _resolve_districts(context, place, districts, villages))
        elif route == '/energy-plan':
            status, result = _planner().handle(payload)
        else:
            status, result = _application(context).handle(route, payload)
        response = _reply(status, result)
    except Unavailable:
        status = 503
        response = _reply(status, envelope(_language(payload), "unavailable", "temporarily_unavailable"))
    except Exception:
        status = 503
        log.error("route=%s event=internal_error", route)
        response = _reply(status, envelope(_language(payload), "unavailable", "temporarily_unavailable"))
    log.info("route=%s status=%d elapsed_ms=%d", route, status, (time.monotonic() - started) * 1000)
    return response


def _language(payload):
    language = payload.get("language") if isinstance(payload, dict) else None
    return language if language in ("en", "ms", "iba") else "en"


def _reply(status: int, result: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"},
        "body": encode_json(result).decode("utf-8"),
    }
