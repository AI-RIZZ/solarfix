import sys, json, time
from solarfix.lambda_handler import _bedrock_client, _aws_session
from solarfix.gateway import GatewayClient
s = _aws_session(); URL = open(sys.argv[1]).read().strip(); img = open(sys.argv[2], "rb").read()
msg = [{"role": "user", "content": [{"image": {"format": "jpeg", "source": {"bytes": img}}},
        {"text": "List what you see on this solar or electrical equipment, and any danger signs, in 4 short lines."}]}]
system = [{"text": "You check photos for a solar help app. Be short and factual."}]
for m in ("haiku-5.5", "sonnet-5.5"):
    gw = GatewayClient(_bedrock_client(), url=URL, model=m, region=s.region_name, credentials=s.get_credentials(), remaining_seconds=lambda: 25)
    t = time.monotonic(); r = gw._send({"messages": msg, "system": system, "inferenceConfig": {"maxTokens": 300}}, m)
    print(m, "| tokens", r["usage"], "| cost USD", r["costUsd"], "|", round(time.monotonic() - t, 1), "s")
br = _aws_session().client("bedrock-runtime")
for m in ("global.anthropic.claude-sonnet-4-6", "global.anthropic.claude-haiku-4-5-20251001-v1:0"):
    t = time.monotonic(); r = br.converse(modelId=m, messages=msg, system=system, inferenceConfig={"maxTokens": 300})
    print(m, "| tokens", r["usage"]["inputTokens"], r["usage"]["outputTokens"], "|", round(time.monotonic() - t, 1), "s")
print("gateway month used", r.get("usedMonthUsd") if isinstance(r, dict) else "")
