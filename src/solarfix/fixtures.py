from copy import deepcopy
from dataclasses import dataclass
from functools import cache

from solarfix.contracts import read_json
from solarfix.safety import phrase_text

LANGUAGES = ("en", "ms", "iba")
CATALOGS = {lang: read_json(f"web/content/i18n/{lang}.json") for lang in LANGUAGES}
GUIDANCE = read_json("guidance/entries.json")
TOPICS = {
    "energy": ("energy", "allowance", "wh", "appliance", "appliances", "tenaga", "watt", "peruntukan", "karan"),
    "visit": ("technician", "caretaker", "juruteknik", "penjaga"),
    "diagnosis": ("why", "diagnosis", "battery", "light", "lights", "mengapa", "kenapa", "bateri", "lampu", "laban"),
}


@dataclass(frozen=True)
class Reply:
    stop_reason: str
    content: object


@cache
def demo_cases() -> dict:
    return read_json("web/content/demos.json")


@cache
def _fixture_replies() -> dict:
    return read_json("prompts/fixtures/replies.json")


def match_demo(report: dict) -> str | None:
    for scenario, example in demo_cases().items():
        for locale in LANGUAGES:
            if locale not in example:
                continue
            symptoms, usage = example[locale]
            if (phrase_text(report["symptoms"]) == phrase_text(symptoms)
                    and phrase_text(report["weather_usage"]) == phrase_text(usage)
                    and report["scope"] == example["scope"]):
                return scenario
    return None


def chat_topic(question: str) -> str:
    words = phrase_text(question)
    for topic, terms in TOPICS.items():
        if any(phrase_text(term) in words for term in terms):
            return topic
    return "other"


class FixtureProvider:
    def reply(self, step: str, *, scenario: str, language: str, attempt: int,
              topic: str = "other", history=(), tool_results=(), appliances=(), **context) -> Reply:
        if step == 'photo_check':
            return Reply('end_turn', {'observations': ['unrelated_photo'], 'components': []})
        if step == 'assessment':
            fixture = deepcopy(_fixture_replies()[scenario])
            diagnosis = fixture['diagnosis']
            if diagnosis['reason'] == 'allowance_used_up':
                diagnosis['outcome'] = 'B'
            reason = diagnosis['reason']
            strings = CATALOGS[language]
            questions = context.get('allowed_questions', [])[:2] if scenario == 'unclear' else []
            return Reply('end_turn', {
                'outcome': diagnosis['outcome'], 'reason': reason, 'explanation': strings[f'explain_{reason}'],
                'technician_check': None, 'concerns': diagnosis['concerns'], 'questions': questions,
                'observations': [], 'components': [], 'parts_or_tools': [],
                'appliances': fixture.get('energy', {}).get('appliances', []),
                'unrelated_photo': bool(context.get('image')), 'visible_damage': False,
            })
        if step != "chat":
            content = deepcopy(_fixture_replies()[scenario][step])
            if step == "diagnosis":
                translations = content["explanation"]
                content["explanation"] = translations.get(language, translations["en"])
            return Reply("end_turn", content)

        if not tool_results:
            calls = {
                "energy": ("energy_calc", {"appliances": list(appliances)}),
                "diagnosis": ("get_case", {}),
                "visit": ("get_case", {}),
                "other": ("search_guidance", {"query": "assessment"}),
            }
            name, arguments = calls[topic]
            return Reply("tool_use", [{"name": name, "arguments": arguments}])

        translation = CATALOGS[language]
        result = tool_results[-1]
        message = translation["chat_guidance"]
        if topic == "energy":
            if result.get("status") == "energy_unavailable":
                message = translation["energy_unavailable"]
            elif result["total_wh"] is None:
                message = translation["energy_partial" if result["rows"] else "energy_incomplete"]
            else:
                message = translation["chat_energy_result"].format(
                    total=f"{result['total_wh']:,.0f}",
                    percentage=result["percentage"], allowance=f"{result['allowance_wh']:,}",
                )
        elif result.get("outcome") == "C":
            message = translation["chat_visit"]
        elif topic == "visit":
            message = translation["no_visit"]
        elif topic == "diagnosis" and scenario == "rain":
            message = translation["chat_rain_reason"]
        elif topic == "other" and result["passages"]:
            message = result["passages"][0]
        return Reply("end_turn", {"reply": message, "escalate_to_c": False, "topic": topic, "concerns": []})
