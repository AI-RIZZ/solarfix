"""AI district check: sends places straight to the gateway's district step (not through the website).

Run only with the team's approval; it calls the CendekiAwan gateway once per place (about 28 calls).
    python -m evals.district_check GATEWAY_URL_FILE [OUT.json]
The gateway URL is read from a file that is never committed. AWS credentials come from the usual profile.
"""
import json
import random
import re
import sys
import time

from solarfix.app import Unavailable
from solarfix.bedrock import BedrockProvider
from solarfix.contracts import validate
from solarfix.forecast import DISTRICTS, SARES_VILLAGES, VILLAGE_LIST, match_district
from solarfix.gateway import GatewayClient

MODEL = "haiku-5.5"
HAIKU45 = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
FIXED = [  # place, the districts that count as right
    ("Rh Pengarang, Sg Bena", {"Ds528"}), ("Rh Seli", {"Ds528"}), ("Sg Bena", {"Ds528"}),
    ("Ng Semirah", {"Ds528", "Ds529"}), ("Rh Anthony Bau", {"Ds518"}), ("Long Miri", {"Ds536"}),
    ("Rh Liok, Wong Pantu", {"Ds529"}), ("my house", set()),
]


def misspelt(count=20, seed=17):
    """SARES names with one word misspelt or left out, that the exact lookup cannot find."""
    rng, places = random.Random(seed), []
    for village in rng.sample(SARES_VILLAGES, len(SARES_VILLAGES)):
        words = re.split(r"[(,]", village["name"])[0].split()
        # Never the first word ("Rh", "Long", "Kpg"): a misspelt or missing name word, as a resident might type it.
        long_words = [index for index, word in enumerate(words) if index and len(word) > 4 and word.isalpha()]
        if len(words) < 2 or not long_words:
            continue
        changed = list(words)
        if len(words) < 3 or rng.random() < 0.5:
            index = rng.choice(long_words)
            word = changed[index]
            spot = rng.randrange(1, len(word) - 2)
            changed[index] = word[:spot] + word[spot + 1] + word[spot] + word[spot + 2:]
        else:
            del changed[rng.choice(long_words)]
        place = " ".join(changed)
        if len(changed) and match_district(place) is None and place not in {item[0] for item in places}:
            places.append((place, {village["district_id"]}))
        if len(places) == count:
            return places
    return places


def main(url_file, out=None):
    import boto3

    session = boto3.Session()
    bedrock = session.client("bedrock-runtime")
    costs = []
    client = GatewayClient(bedrock, url=open(url_file).read().strip(), model=MODEL, region=session.region_name,
                           credentials=session.get_credentials(), remaining_seconds=lambda: 60)
    client.read_timeout = 4
    send = client._send

    def counted(request, model):
        result = send(request, model)
        costs.append((result.get("costUsd"), (result.get("usage") or {}).get("inputTokens")))
        return result

    client._send = counted
    provider = BedrockProvider(client, HAIKU45, HAIKU45, lambda: 60)
    candidates = {district_id: district["name"] for district_id, district in DISTRICTS.items()}
    rows = []
    for place, right in FIXED + misspelt():
        started = time.monotonic()
        try:
            reply = provider.reply("district", scenario="forecast", language="en", attempt=0,
                                   place=place, districts=candidates, villages=VILLAGE_LIST)
            ids = [code for code in validate("DistrictMatchModel", reply.content)["district_ids"] if code in DISTRICTS]
        except (Unavailable, ValueError, Exception) as error:  # noqa: B014 - any failure counts as no answer
            ids = [f"error: {type(error).__name__}"]
        first = bool(ids) and ids[0] in right if right else not ids
        anywhere = bool(right & set(ids)) if right else not ids
        rows.append({"place": place, "right": sorted(right), "suggested": ids, "first": first, "in_three": anywhere,
                     "seconds": round(time.monotonic() - started, 1)})
        print(f"{'OK ' if first else ('3rd' if anywhere else 'NO ')} {place!r:45} -> {ids} (right: {sorted(right)})")
    first, anywhere = sum(row["first"] for row in rows), sum(row["in_three"] for row in rows)
    paid = [cost for cost, _ in costs if cost is not None]
    tokens = [count for _, count in costs if count]
    summary = {"places": len(rows), "right_first": first, "right_in_three": anywhere,
               "gateway_calls": len(costs), "usd_total": round(sum(map(float, paid)), 6) if paid else None,
               "input_tokens_per_call": round(sum(tokens) / len(tokens)) if tokens else None}
    print(json.dumps(summary))
    if out:
        json.dump({"summary": summary, "rows": rows}, open(out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
