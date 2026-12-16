"""Signed access to frontier models on the CendekiAwan AI gateway, with Bedrock as the fallback."""

import http.client
import logging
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
QUOTA_PAUSE = 600
# Frontier models spend part of the limit on reasoning before they answer.
MIN_TOKENS = 3000
MAX_REPLY = 128 * 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args):
        return None


_open = urllib.request.build_opener(_NoRedirect).open


class GatewayClient:
    """Serves text `converse` calls from the gateway. Everything else goes to Bedrock.

    The gateway ignores tools and output schemas, so `invoke_model` stays on Bedrock.
    """

    # Shared by warm invocations so a spent quota does not delay every report.
    paused_until = 0.0

    def __init__(self, bedrock, *, url, model, region, credentials, remaining_seconds):
        self.bedrock = bedrock
        self.url = url
        self.model = model
        self.region = region
        self.credentials = credentials
        self.remaining_seconds = remaining_seconds

    def invoke_model(self, **request):
        return self.bedrock.invoke_model(**request)

    def converse(self, **request):
        has_image = any("image" in block for message in request["messages"] for block in message["content"])
        if not has_image and self.remaining_seconds() >= MIN_REMAINING and time.monotonic() >= GatewayClient.paused_until:
            try:
                result = self._send(request)
                log.info("event=gateway_reply model=%s", self.model)
                return result
            except urllib.error.HTTPError as error:
                error.close()
                if error.code == 429:
                    GatewayClient.paused_until = time.monotonic() + QUOTA_PAUSE
                log.warning("event=gateway_fallback status=%d", error.code)
            except Exception as error:
                log.warning("event=gateway_fallback error=%s", type(error).__name__)
        return self.bedrock.converse(**request)

    def _send(self, request):
        body = encode_json({
            "modelId": self.model, "stream": False, "messages": request["messages"], "system": request["system"],
            "inferenceConfig": {"maxTokens": max(MIN_TOKENS, request["inferenceConfig"]["maxTokens"])},
        })
        signed = AWSRequest("POST", self.url, data=body, headers={"Content-Type": "application/json"})
        SigV4Auth(self.credentials.get_frozen_credentials(), "execute-api", self.region).add_auth(signed)
        outgoing = urllib.request.Request(self.url, data=body, headers=dict(signed.headers), method="POST")
        with _open(outgoing, timeout=READ_TIMEOUT) as response:
            result = decode_json(response.read(MAX_REPLY))
        if result["stopReason"] != "end_turn" or not any(
                isinstance(block.get("text"), str) for block in result["output"]["message"]["content"]):
            raise http.client.HTTPException("Unusable gateway reply")
        return result
