"""Signed access to frontier models on the CendekiAwan AI gateway, with Bedrock as the fallback."""

import base64
import http.client
import json
import logging
import re
import time
import urllib.error
import urllib.request

from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

from solarfix.contracts import decode_json, encode_json

log = logging.getLogger("solarfix.gateway")
log.setLevel(logging.INFO)

READ_TIMEOUT = 10
# 10s here, then Bedrock's 1s connect and 8s read, plus 2s spare.
MIN_REMAINING = READ_TIMEOUT + 11
# A photo needs only the gateway's 10s plus 2s spare: when no time is left for Bedrock, the report goes on without it.
MIN_REMAINING_PHOTO = READ_TIMEOUT + 2
# Bedrock's photo call: 1s connect, 13s read, 1s spare.
BEDROCK_PHOTO_SECONDS = 15
QUOTA_PAUSE = 600
# Frontier models spend part of the limit on reasoning before they answer.
MIN_TOKENS = 3000
# A caller with no Lambda clock (the planner) gets this many seconds per call: the backup model runs
# only after a failure within 2 s, leaving time for Bedrock inside the 27 s Lambda.
CALL_BUDGET = MIN_REMAINING + 2
MAX_REPLY = 128 * 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args):
        return None


_open = urllib.request.build_opener(_NoRedirect).open


def _json_messages(messages):
    """Converse over HTTP carries image bytes as base64 text."""
    def block(item):
        image = item.get("image")
        if not image or not isinstance(image.get("source", {}).get("bytes"), bytes):
            return item
        data = base64.b64encode(image["source"]["bytes"]).decode("ascii")
        return {"image": {**image, "source": {"bytes": data}}}
    return [{**message, "content": [block(item) for item in message["content"]]} for message in messages]


class GatewayRefused(http.client.HTTPException):
    """The gateway model declined. A backup model is not asked: Bedrock, with the guardrail, answers."""


class GatewayClient:
    """Serves `converse` calls, photos included, from the gateway. Everything else goes to Bedrock.

    The gateway ignores tools and output schemas, so callers ask for JSON in the prompt instead.
    """

    # Tells BedrockProvider to run chat as JSON over `converse` instead of tool calls over `invoke_model`.
    json_only = True

    # Shared by warm invocations so a spent quota does not delay every report.
    paused_until = 0.0

    def __init__(self, bedrock, *, url, model, region, credentials, remaining_seconds, guard=None, backup_model=None):
        self.last_bytes = 0
        self.guard = guard
        self.bedrock = bedrock
        self.url = url
        self.model = model
        # Text calls try the backup gateway model when the first fails quickly; photos use only the first.
        self.models = [model] + ([backup_model] if backup_model and backup_model != model else [])
        self.region = region
        self.credentials = credentials
        self.remaining_seconds = remaining_seconds
        self.call_started = 0.0
        self.read_timeout = READ_TIMEOUT

    def invoke_model(self, **request):
        return self.bedrock.invoke_model(**request)

    def converse(self, **request):
        has_image = any("image" in block for message in request["messages"] for block in message["content"])
        needed = MIN_REMAINING_PHOTO if has_image else MIN_REMAINING
        self.call_started = time.monotonic()
        if self.guard is not None and self.guard.blocks(request):
            # Bedrock, which carries the guardrail, gives the blocked reply in the usual form.
            log.info("event=guardrail_blocked kind=%s", "photo" if has_image else "text")
            return self.bedrock.converse(**request)
        for model in self.models[:1] if has_image else self.models:
            if self.remaining_seconds() < needed or time.monotonic() < GatewayClient.paused_until:
                break
            try:
                result = self._send(request, model)
                if self.guard is None or not self.guard.blocks_reply(result):
                    log.info("event=gateway_reply model=%s", model)
                    return result
                # Bedrock answers again, with the guardrail attached to its own answer.
                log.info("event=guardrail_blocked_reply model=%s kind=%s", model, "photo" if has_image else "text")
                break
            except GatewayRefused:
                log.info("event=gateway_refused model=%s kind=%s", model, "photo" if has_image else "text")
                break
            except urllib.error.HTTPError as error:
                reason = _error_reason(error)
                error.close()
                if error.code == 429:
                    GatewayClient.paused_until = time.monotonic() + QUOTA_PAUSE
                # Which job failed, how big it was and the gateway's own reason, never the resident's text.
                log.warning("event=gateway_fallback model=%s status=%d kind=%s bytes=%d reason=%s",
                            model, error.code, "photo" if has_image else "text", self.last_bytes, reason)
            except Exception as error:
                log.warning("event=gateway_fallback model=%s error=%s kind=%s bytes=%d",
                            model, type(error).__name__, "photo" if has_image else "text", self.last_bytes)
        if has_image and self.remaining_seconds() < BEDROCK_PHOTO_SECONDS:
            raise TimeoutError("No time left to check the photo on Bedrock")
        return self.bedrock.converse(**request)

    def _send(self, request, model):
        body = encode_json({
            "modelId": model, "stream": False, "messages": _json_messages(request["messages"]), "system": request["system"],
            "inferenceConfig": {"maxTokens": max(MIN_TOKENS, request["inferenceConfig"]["maxTokens"])},
        })
        self.last_bytes = len(body)
        signed = AWSRequest("POST", self.url, data=body, headers={"Content-Type": "application/json"})
        SigV4Auth(self.credentials.get_frozen_credentials(), "execute-api", self.region).add_auth(signed)
        outgoing = urllib.request.Request(self.url, data=body, headers=dict(signed.headers), method="POST")
        with _open(outgoing, timeout=self.read_timeout) as response:
            result = decode_json(response.read(MAX_REPLY))
        if result.get("stopReason") in ("refusal", "content_filtered", "guardrail_intervened"):
            raise GatewayRefused(result["stopReason"])
        if result["stopReason"] != "end_turn" or not any(
                isinstance(block.get("text"), str) for block in result["output"]["message"]["content"]):
            raise http.client.HTTPException("Unusable gateway reply")
        return result


def _error_reason(error) -> str:
    """The gateway's short error message, cut to 120 characters, for the logs."""
    try:
        data = json.loads(error.read(2048) or b"{}")
        message = (data.get("message") or data.get("error") or "") if isinstance(data, dict) else ""
    except Exception:
        message = ""
    return re.sub(r"\s+", "_", str(message).strip())[:120] or "none"
