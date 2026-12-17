"""Send the app's exact bare-wires request through the app's own code 10 times, with photos read by
Claude Sonnet 4.6 on Bedrock (guardrail attached), the same way the live app did before the gateway took photos."""
import sys, json, time, uuid, copy, os, logging, datetime
os.environ["SOLARFIX_GUARDRAIL_ID"] = "sv1c95oh1oou"
from solarfix.lambda_handler import _bedrock_client
from solarfix.bedrock import BedrockProvider
from solarfix.app import PreviewApp
logging.basicConfig(level=logging.WARNING)
SONNET = "global.anthropic.claude-sonnet-4-6"; HAIKU45 = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
body = json.load(open(sys.argv[1], encoding="utf-8")); body.pop("weather_evidence", None)
MYT = datetime.timezone(datetime.timedelta(hours=8)); out = []
for i in range(1, 11):
    start = time.monotonic()
    provider = BedrockProvider(_bedrock_client(), HAIKU45, SONNET, lambda: 25 - (time.monotonic() - start),
                               image_client=_bedrock_client(image=True), photo_model=SONNET)
    app = PreviewApp(provider, live=True, photo_analysis=True)
    b = copy.deepcopy(body); b["request_id"] = str(uuid.uuid4()); b["device_nonce"] = str(uuid.uuid4())
    t = datetime.datetime.now(MYT).strftime("%H:%M:%S")
    status, res = app.handle("/diagnose", b)
    d = res.get("diagnosis") or {}; ph = (res.get("technician_report") or {}).get("photo") or {}
    secs = round(time.monotonic() - start, 1)
    row = {"run": i, "time_myt": t, "status": status, "outcome": d.get("outcome"), "reason": d.get("reason"),
           "messages": [m.get("key") if isinstance(m, dict) else m for m in res.get("messages", [])],
           "seconds": secs, "photo_observations": ph.get("observations")}
    out.append(row); print(i, t, status, d.get("outcome"), d.get("reason"), secs, "s", flush=True)
json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), indent=1, ensure_ascii=False)
