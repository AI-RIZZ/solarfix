"""Attaches the SolarFix Amazon Bedrock Guardrail to every model call.

Bedrock calls carry the guardrail themselves. The CendekiAwan gateway runs in another account and
cannot use it, so the resident's words are checked with ApplyGuardrail before a gateway call.
"""
import logging

log = logging.getLogger(__name__)


class GuardedBedrock:
    """A bedrock-runtime client whose Converse and InvokeModel calls always use the guardrail."""

    def __init__(self, client, guardrail_id, version="DRAFT"):
        self.client = client
        self.guardrail_id = guardrail_id
        self.version = version

    def converse(self, **request):
        return self.client.converse(**request, guardrailConfig={
            "guardrailIdentifier": self.guardrail_id, "guardrailVersion": self.version, "trace": "disabled"})

    def invoke_model(self, **request):
        return self.client.invoke_model(**request, guardrailIdentifier=self.guardrail_id, guardrailVersion=self.version)

    def blocks(self, request) -> bool:
        """True when the guardrail stops the user's text in a Converse request.

        Used before a gateway call. If the check itself fails, the call goes ahead: the Bedrock
        fallback still carries the guardrail.
        """
        texts = [block["text"] for message in request.get("messages", []) if message.get("role") == "user"
                 for block in message.get("content", []) if isinstance(block.get("text"), str) and block["text"].strip()]
        if not texts:
            return False
        try:
            result = self.client.apply_guardrail(
                guardrailIdentifier=self.guardrail_id, guardrailVersion=self.version, source="INPUT",
                content=[{"text": {"text": text}} for text in texts])
        except Exception as error:
            log.warning("event=guardrail_check_failed error=%s", type(error).__name__)
            return False
        return result.get("action") == "GUARDRAIL_INTERVENED"

    def __getattr__(self, name):
        return getattr(self.client, name)
