"""Bare-wires photo through the app's own code, photos read by a gateway model (argv[3]); Bedrock fallback is
logged as gateway_fallback, so a run counts for the gateway model only when the log says gateway_reply."""
import sys, json, time, uuid, copy, os, logging, datetime, io
os.environ["SOLARFIX_GUARDRAIL_ID"] = "sv1c95oh1oou"
from solarfix.lambda_handler import _bedrock_client, _aws_session
from solarfix.bedrock import BedrockProvider
from solarfix.gateway import GatewayClient
from solarfix.app import PreviewApp
buf = io.StringIO(); h = logging.StreamHandler(buf); logging.getLogger().addHandler(h); logging.getLogger().setLevel(logging.INFO)
SONNET = "global.anthropic.claude-sonnet-4-6"; HAIKU45 = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
body = json.load(open(sys.argv[1], encoding="utf-8")); body.pop("weather_evidence", None)
URL = open(sys.argv[4]).read().strip(); MODEL = sys.argv[3]; N = int(sys.argv[5])
MYT = datetime.timezone(datetime.timedelta(hours=8)); out = []; s = _aws_session()
for i in range(1, N + 1):
    start = time.monotonic(); buf.seek(0); buf.truncate()
    gw = GatewayClient(_bedrock_client(image=True), url=URL, model=MODEL, region=s.region_name, credentials=s.get_credentials(),
                       remaining_seconds=lambda: 25 - (time.monotonic() - start), guard=_bedrock_client())
    provider = BedrockProvider(_bedrock_client(), HAIKU45, SONNET, lambda: 25 - (time.monotonic() - start),
                               image_client=gw, photo_model=SONNET)
    b = copy.deepcopy(body); b["request_id"] = str(uuid.uuid4()); b["device_nonce"] = str(uuid.uuid4())
    t = datetime.datetime.now(MYT).strftime("%H:%M:%S")
    status, res = PreviewApp(provider, live=True, photo_analysis=True).handle("/diagnose", b)
    d = res.get("diagnosis") or {}; ph = (res.get("technician_report") or {}).get("photo") or {}
    logs = [l for l in buf.getvalue().splitlines() if "gateway_" in l]
    by = MODEL if any("gateway_reply" in l for l in logs) else "Bedrock fallback (" + "; ".join(l[-120:] for l in logs) + ")"
    row = {"run": i, "time_myt": t, "status": status, "outcome": d.get("outcome"), "reason": d.get("reason"),
           "seconds": round(time.monotonic() - start, 1), "answered_by": by, "photo_observations": ph.get("observations")}
    out.append(row); print(i, t, status, d.get("outcome"), d.get("reason"), row["seconds"], "s |", by[:160], flush=True)
json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), indent=1, ensure_ascii=False)
