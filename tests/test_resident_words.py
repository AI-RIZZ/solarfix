from evals.run import RecordedProvider, request_for
from solarfix.app import PreviewApp

import pytest

ACCOUNT = ("The lights turn off by themselves and the inverter shows a red warning light. "
           "Please fix it. Only my house is affected.")


class Recorder(RecordedProvider):
    def reply(self, step, **context):
        self.context = context
        return super().reply(step, **context)


def diagnose(symptoms):
    facts = dict(outcome="C", reason="fault_evidence", explanation="A technician can check the cause.",
                 technician_check=None, concerns=[], questions=[], observations=[], components=[], parts_or_tools=[],
                 appliances=[], unrelated_photo=False, visible_damage=False)
    provider = Recorder([{"step": "assessment", "stop_reason": "end_turn", "content": facts}])
    _, result = PreviewApp(provider, live=True).handle(
        "/diagnose", request_for("rain", assessment_version=2, symptoms=symptoms))
    return result, provider


def test_the_residents_account_reaches_the_model_and_the_technician():
    result, provider = diagnose(ACCOUNT)
    assert result["status"] == "complete"
    assert result["technician_report"]["symptoms"] == ACCOUNT
    assert provider.context["facts"]["symptoms"] == ACCOUNT


@pytest.mark.parametrize("symptoms", ["The lights turn off at 8 pm every night.", "Lampu tidak dapat dibuka pada waktu malam.",
                                      "We cannot open the app and the lights switch off."])
def test_a_one_sentence_report_is_not_treated_as_empty(symptoms):
    result, _ = diagnose(symptoms)
    assert result["status"] == "complete" and "symptoms" not in result["missing_fields"]


def test_advice_written_by_the_model_is_still_blocked():
    facts = dict(outcome="C", reason="fault_evidence", explanation="Open the battery box.",
                 technician_check="Open the battery box.", concerns=[], questions=[], observations=[],
                 components=["Open the cover."], parts_or_tools=["Unscrew the panel."], appliances=[],
                 unrelated_photo=False, visible_damage=False)
    provider = RecordedProvider([{"step": "assessment", "stop_reason": "end_turn", "content": facts}])
    _, result = PreviewApp(provider, live=True).handle(
        "/diagnose", request_for("rain", assessment_version=2, symptoms=ACCOUNT))
    for advice in ("Open the", "Unscrew"):
        assert advice not in str(result)
    assert result["technician_report"]["symptoms"] == ACCOUNT


def test_danger_reports_keep_the_account_but_not_names():
    _, result = PreviewApp(live=True).handle("/diagnose", request_for(
        "rain", assessment_version=2,
        symptoms="My name is Ali. Sparks came out when I tried to turn off the lights. Call 012-345 6789."))
    assert result["status"] == "safety"
    symptoms = result["technician_report"]["symptoms"]
    assert "Sparks came out when I tried to turn off the lights." in symptoms
    assert "Ali" not in symptoms and "6789" not in symptoms
