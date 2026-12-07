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
def _aws_resources():
    import boto3
    from botocore.config import Config

    from solarfix.dynamo import DynamoCaseStore

    no_retries = {"total_max_attempts": 1}
    session = boto3.session.Session()
    bedrock = session.client("bedrock-runtime", config=Config(connect_timeout=1, read_timeout=8, retries=no_retries))
    table = session.resource("dynamodb", config=Config(connect_timeout=1, read_timeout=2, retries=no_retries)).Table(
        os.environ["SOLARFIX_CASE_TABLE"],
    )
    store = DynamoCaseStore(table, os.environ["SOLARFIX_COUNTER_KEY"].encode())
    return bedrock, store


def _application(context):
    bedrock, store = _aws_resources()
    provider = BedrockProvider(
        bedrock, os.environ["SOLARFIX_PRIMARY_MODEL"], os.environ["SOLARFIX_REFUSAL_MODEL"],
        lambda: context.get_remaining_time_in_millis() / 1000,
    )
    return PreviewApp(provider, store, live=True)


def handler(event, context):
    started = time.monotonic()
    request_http = (event.get("requestContext") or {}).get("http") or {}
    route = event.get("resource") or event.get("rawPath")
    method = event.get("httpMethod") or request_http.get("method")
    if route not in ("/diagnose", "/chat"):
        return _reply(404, envelope("en", "invalid_request", "invalid_request"))
    if method != "POST":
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
