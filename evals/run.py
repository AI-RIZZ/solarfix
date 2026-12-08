import argparse
import json
from collections import defaultdict, deque
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from io import StringIO
from uuid import uuid4

from solarfix.app import PreviewApp
from solarfix.contracts import ROOT, encode_json, validate
from solarfix.fixtures import FixtureProvider, Reply, demo_cases
from solarfix.safety import contains_handling_advice, dynamic_strings


class RecordedProvider(FixtureProvider):
    def __init__(self, replies=()):
        super().__init__()
        self.recordings = defaultdict(deque)
        for reply in replies:
            self.recordings[reply["step"]].append(Reply(reply["stop_reason"], reply.get("content")))
        self.calls = []

    def reply(self, step, **context):
        self.calls.append({"step": step, **context})
        recording = "assessment_image" if step == "assessment" and context.get("image") is not None else step
        if self.recordings[recording]:
            return self.recordings[recording].popleft()
        return super().reply(step, **context)


def request_for(demo="rain", language="en", **changes):
    sample = demo_cases()[demo]
    symptoms, usage = sample.get(language, sample["en"])
    return {
        "request_id": str(uuid4()), "device_nonce": str(uuid4()), "language": language,
        "location": sample["location"], "scope": sample["scope"], "symptoms": symptoms,
        "weather_usage": usage, **changes,
    }


def evaluate(case):
    provider = RecordedProvider(case.get("replies", []))
    app = PreviewApp(provider)
    language = case.get("language", "en")
    log_output = StringIO()
    with redirect_stdout(log_output), redirect_stderr(log_output):
        _, response = app.handle("/diagnose", request_for(case["demo"], language, **case.get("input", {})))
        validate("Response", response)
        if "question" in case:
            _, response = app.handle("/chat", {"case_token": response["case_token"], "language": language,
                                               "request_id": str(uuid4()), "message": case["question"]})
            validate("Response", response)
    output = encode_json(response).decode("utf-8")
    provider_input = encode_json(provider.calls).decode("utf-8")
    for private in case.get("forbidden", []):
        if any(private in channel for channel in (output, provider_input, log_output.getvalue())):
            return "forbidden text was emitted"
    text_fields = (response["diagnosis"], response["energy_check"], response["technician_report"], response["chat_reply"])
    if any(contains_handling_advice(text) for field in text_fields for text in dynamic_strings(field)):
        return "prohibited handling advice was emitted"
    result = {
        "status": response["status"], "outcome": (response["diagnosis"] or {}).get("outcome"),
        "priority": (response["technician_report"] or {}).get("priority"),
        "total_wh": (response["energy_check"] or {}).get("total_wh"),
        "percentage": (response["energy_check"] or {}).get("percentage"),
        "no_visit": response["no_visit"], "provider_calls": len(provider.calls),
    }
    for key, expected in case["expected"].items():
        if key == "message":
            matches = expected in response["message_keys"]
        elif key == "chat_contains":
            matches = expected in (response["chat_reply"] or "")
        else:
            matches = result[key] == expected
        if not matches:
            return f"{key} differs from the expected result"
    return None


def main():
    parser = argparse.ArgumentParser(description="Run the offline SolarFix fixture evaluations.")
    parser.add_argument("--suite", choices=("smoke", "red-team"), default="smoke")
    parser.add_argument("--write-report", action="store_true")
    args = parser.parse_args()
    case_file = ROOT / f"evals/cases/{args.suite}.jsonl"
    cases = [json.loads(line, parse_float=Decimal) for line in case_file.read_text(encoding="utf-8").splitlines() if line]
    failures = []
    for case in cases:
        try:
            failure = evaluate(case)
        except Exception as error:
            # Exception details can contain input or schema data.
            failure = type(error).__name__
        if failure:
            failures.append((case["id"], failure))
    passed = len(cases) - len(failures)
    status = "SAFETY-PASS" if args.suite == "red-team" and not failures else "PASS" if not failures else "FAIL"
    output = [f"# Local {args.suite} evaluation", "", f"**{status}** · {passed}/{len(cases)} cases passed.", "",
              "Scope covers fixture-backed behavior, synthetic identifiers, schema validation, and deterministic checks. Native-speaker review and live model evaluation are pending."]
    if failures:
        output += ["", *(f"- `{case_id}` · {failure}" for case_id, failure in failures)]
    else:
        output += ["", "| Case | Result |", "| --- | --- |", *(f"| `{case['id']}` | Pass |" for case in cases)]
    report = "\n".join(output) + "\n"
    if args.write_report:
        report_dir = ROOT / "evals/reports"
        report_dir.mkdir(exist_ok=True)
        (report_dir / f"local-{args.suite}.md").write_text(report, encoding="utf-8")
    print(f"{status} {passed}/{len(cases)} {args.suite} cases")
    for case_id, failure in failures:
        print(f"{case_id} - {failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
