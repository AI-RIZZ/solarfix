import json, sys, uuid, urllib.request, urllib.error, datetime
MYT = datetime.timezone(datetime.timedelta(hours=8)); out = []
def call(host, path, body):
    req = urllib.request.Request(f"https://{host}{path}", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "solarfix-checklist-test"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r: st, tx = r.status, r.read().decode()
    except urllib.error.HTTPError as e: st, tx = e.code, e.read().decode()
    try: j = json.loads(tx)
    except Exception: j = {"raw": tx[:200]}
    return st, j
for which, host in (("BEFORE", "d3c0d0jjon7nmo.cloudfront.net"), ("AFTER", "d2goi3b8ejbbxq.cloudfront.net")):
    base = {"device_nonce": str(uuid.uuid4()), "language": "en", "location": "Rumah Bada, Batang Ai", "scope": "single_house", "weather_usage": "Sunny."}
    for label, sym in (("empty report", ""), ("report of 2,100 characters", "The lights flicker. " * 105)):
        st, j = call(host, "/diagnose", {**base, "request_id": str(uuid.uuid4()), "symptoms": sym, "assessment_version": 2})
        t = datetime.datetime.now(MYT).strftime("%H:%M:%S")
        out.append({"site": which, "host": host, "test": label, "time": t, "http": st, "status": j.get("status"), "message_keys": j.get("message_keys"), "missing_fields": j.get("missing_fields")})
for o in out: print(o)
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), indent=1)
