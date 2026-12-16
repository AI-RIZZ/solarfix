import base64
import secrets
import binascii
from decimal import DecimalException
from io import BytesIO

from jsonschema.exceptions import ValidationError
from PIL import Image

from solarfix import content_safety
from solarfix.contracts import MAX_PHOTO_BYTES, payload_photos, validate
from solarfix.energy import (
    DEFAULTS, appliance_name, calculate_energy, energy_figures, figures_supported, highest_use_first, merge_appliances,
    ranking_supported, reported_appliances,
)
from solarfix.fixtures import CATALOGS, GUIDANCE, LANGUAGES, FixtureProvider, chat_topic, demo_report_id, match_demo
from solarfix.request_format import Wishes, mostly_malay, read_wishes
from solarfix.safety import (
    concerns_in, contains_personal_marker, dynamic_strings, phrase_text, redact, report_concerns, safety_messages,
    redact_verbatim, resident_text, safe_report_text, scrub_output, unsafe_output_text,
)
from solarfix.store import DAY, Case, CaseConflict, CaseStore

REPORT_TEXT = ("location", "symptoms", "weather_usage", "scope_detail")
TEXT_LIMITS = {"location": 160, "scope_detail": 160, "symptoms": 2000, "weather_usage": 2000, "message": 2000}
STATUSES = {"invalid_request": 400, "privacy_review": 400, "expired": 404,
            "conflict": 409, "rate_limited": 429, "unavailable": 503}
REASONS = {"A": {"allowance_used_up"}, "B": {"low_sun"}, "C": {"fault_evidence", "uncertain"}}
TOOL_SCHEMAS = {"get_case": "GetCaseArgs", "energy_calc": "EnergyCalcArgs", "search_guidance": "SearchGuidanceArgs"}

CONTENT_MESSAGES = {"refused": "content_refused", "self_harm": "support_self_harm", "abuse": "support_abuse"}
# What "explain this in Malay" asks for when nothing else is in the message.
ABOUT_THIS_CASE = "Why did I get this assessment?"

CHAT_CORRECTION = (
    "Your last reply could not be shown. Answer again in at most three short sentences, each under 20 words. "
    "Quote only figures supplied in energy or returned by energy_calc, and give no handling or repair advice. "
    "Do not say anything was sent, saved, changed or booked, and do not say how long recovery takes. "
    "Do not use the words open, touch, fix, repair, turn off or switch off, even to warn against them."
)


class Refused(Exception):
    pass


class Unavailable(Exception):
    pass


class ModelTimedOut(Unavailable):
    pass


class ImageDeadline(Unavailable):
    pass


class InvalidModelReply(Unavailable):
    pass


class UnparseableModelReply(InvalidModelReply):
    pass


def envelope(language: str, status: str = "complete", *messages: str) -> dict:
    return {
        "status": status, "language": language, "case_token": None, "expires_at": None,
        "diagnosis": None, "energy_check": None, "technician_report": None,
        "no_visit": False, "chat_reply": None, "message_keys": list(messages), "missing_fields": [],
    }


def report_fields(facts: dict, concerns: list[str], *, priority: str,
                  photo: str = "none", details: dict | None = None) -> dict:
    details = details or {}
    return {
        "location": facts.get("location") or None,
        "symptoms": facts.get("symptoms") or None,
        "scope": facts.get("scope"),
        "scope_detail": (facts.get("scope_detail") or None) if facts.get("scope") == "other" else None,
        "weather_usage": facts.get("weather_usage") or None,
        "photo": {"status": photo, "observations": None},
        "components": details.get("components", []),
        "safety_concerns": concerns,
        "parts_or_tools": details.get("parts_or_tools", []),
        "priority": priority,
    }


def valid_photo(photo: dict) -> bool:
    try:
        content = base64.b64decode(photo["data"], validate=True)
        if len(content) > MAX_PHOTO_BYTES or not content.startswith(b"\xff\xd8"):
            return False
        with Image.open(BytesIO(content)) as image:
            if image.format != "JPEG" or min(image.size) < 1 or max(image.size) > 1280:
                return False
            image.verify()
        return True
    except (binascii.Error, OSError, Image.DecompressionBombError, ValueError):
        return False


def _case_explanation(case: Case, language: str) -> str:
    strings = CATALOGS[language]
    return strings.get(f"explain_{case.reason}", strings["explain_batteries"])


def _chat_fallback(case: Case, language: str, topic: str, energies: list[dict]) -> str:
    latest = energies[-1] if energies else {}
    if topic == "energy" and latest.get("total_wh") is not None:
        return CATALOGS[language]["chat_energy_total"].format(
            total=f"{latest['total_wh']:,.0f}", percentage=latest["percentage"], allowance=f"{latest['allowance_wh']:,}",
        )
    if topic == "other" and not case.concerns:
        return CATALOGS[language]["chat_friendly_fallback"]
    return _case_explanation(case, language)


class PreviewApp:
    def __init__(self, provider=None, store=None, *, live=False, evidence_key=None, photo_analysis=False, area_keys=None,
                 weather_lookup=None):
        self.provider = provider if provider is not None else FixtureProvider()
        self.store = store if store is not None else CaseStore()
        self.live = live
        self.evidence_key = evidence_key or secrets.token_bytes(32)
        self.photo_analysis = photo_analysis
        self.area_keys = area_keys
        self.weather_lookup = weather_lookup

    def handle(self, path: str, data) -> tuple[int, dict]:
        payload = data if isinstance(data, dict) else {}
        language = payload.get("language")
        if language not in LANGUAGES:
            language = "en"
        advanced = (payload.get('assessment_version') == 2 or 'answers' in payload or path == '/photo-check'
                    or (path == '/diagnose' and bool(demo_report_id(payload))))
        contract = {"/diagnose": "DiagnoseRequest", "/chat": "ChatRequest", '/photo-check': 'PhotoCheckRequest'}.get(path)
        if contract is None:
            return 404, envelope(language, "invalid_request", "invalid_request")

        fields = REPORT_TEXT if path == "/diagnose" else ("message",)
        masked = {key: redact(payload[key]) for key in fields if isinstance(payload.get(key), str)}
        if path == '/chat' and isinstance(payload.get('answers'), list):
            masked['message'] = ' '.join(redact(answer['text']) for answer in payload['answers']
                                         if isinstance(answer, dict) and isinstance(answer.get('text'), str))[:1600]
        danger = report_concerns(masked) if path == '/diagnose' else concerns_in(*masked.values())
        if danger and path != '/photo-check':
            if advanced and path == '/diagnose':
                from solarfix.assessment import AssessmentPipeline, resident_facts

                pipeline = AssessmentPipeline(self)
                try:
                    result = pipeline.tracked(path, payload, language, lambda token: self._danger(
                        path, payload, resident_facts(payload), language, danger, token))
                    if result['status'] != 'safety':
                        result = self._danger(path, payload, resident_facts(payload), language, danger, store_case=False)
                except Unavailable:
                    result = self._danger(path, payload, resident_facts(payload), language, danger, store_case=False)
            elif path == '/chat' and self.area_keys and payload.get('area_pending'):
                from solarfix.assessment import AssessmentPipeline

                pipeline = AssessmentPipeline(self)
                try:
                    result = pipeline.tracked(path, payload, language, lambda _token: self._danger(
                        path, payload, masked, language, danger))
                    if result['status'] != 'safety':
                        result = self._danger(path, payload, masked, language, danger, store_case=False)
                except Unavailable:
                    result = self._danger(path, payload, masked, language, danger, store_case=False)
            else:
                result = self._danger(path, payload, masked, language, danger)
        else:
            try:
                validate(contract, data)
            except ValidationError:
                too_long = any(isinstance(payload.get(key), str) and len(payload[key]) > limit
                               for key, limit in TEXT_LIMITS.items() if key in fields)
                return 400, envelope(language, "invalid_request", "text_too_long" if too_long else "invalid_request")
            if any(contains_personal_marker(text) for text in masked.values()):
                return 400, envelope(language, "privacy_review", "remove_identifying_details")
            masked = {key: text[:TEXT_LIMITS[key]] for key, text in masked.items()}
            if path == '/chat' and 'message' in payload and not masked['message']:
                return 400, envelope(language, "invalid_request", "ef_blank")
            content = content_safety.review(' . '.join(masked.values())) if 'answers' not in payload else None
            if content == 'refused' and path == '/diagnose':
                return 400, envelope(language, "invalid_request", "content_refused")
            if content and path == '/chat':
                # Nothing reaches a model, the case or the report.
                return 200, self._with_support(envelope(language), masked) if content != 'refused' else envelope(
                    language, "complete", "content_refused")
            wishes = read_wishes(masked['message']) if path == '/chat' and 'message' in payload else Wishes('')
            if advanced:
                from solarfix.assessment import AssessmentPipeline

                pipeline = AssessmentPipeline(self)
                if path == '/photo-check':
                    result = pipeline.tracked(path, payload, language, lambda _token: pipeline.photo_check(payload, language))
                    if 'observations' in result:
                        return 200, result
                elif path == '/diagnose':
                    result = pipeline.tracked(path, payload, language, lambda token: pipeline.diagnose(payload, language, token))
                elif 'answers' in payload:
                    result = pipeline.tracked(path, payload, language, lambda _token: pipeline.answer(payload, language))
                else:
                    result = pipeline.tracked(path, payload, language, lambda _token: self._chat(payload, wishes, language))
            elif path == "/diagnose":
                result = self._diagnose(payload, masked, language)
            else:
                result = self._chat(payload, wishes, language)
        result = self._with_support(self._finalize(result, preserve_report=advanced), masked)
        return STATUSES.get(result["status"], 200), result

    @staticmethod
    def _with_support(result: dict, words: dict) -> dict:
        """Add where to get help for a person who is hurt or in danger, whatever else the answer says."""
        text = ' . '.join(words.values())
        content = content_safety.review(text)
        keys = [CONTENT_MESSAGES[content]] if content in ('self_harm', 'abuse') else []
        if content_safety.injured(text):
            keys.append('injury_call_999')
        result['message_keys'] = list(dict.fromkeys(result['message_keys'] + keys))
        return validate('Response', result)

    def _danger(self, path: str, payload: dict, masked: dict, language: str, concerns: list[str],
                token=None, store_case=True) -> dict:
        facts = {key: text[:TEXT_LIMITS[key]] for key, text in masked.items() if key in TEXT_LIMITS}
        if path == "/chat":
            facts["symptoms"] = facts.get("message", "")
        if payload.get("scope") in ("single_house", "whole_longhouse", "unknown", "other"):
            facts["scope"] = payload["scope"]
        result = envelope(language, 'safety', *safety_messages(concerns))
        if path == '/diagnose' and (demo_id := demo_report_id(payload)):
            result['demo_id'] = demo_id
        result["diagnosis"] = {"outcome": "C", "reason": "danger_match", "explanation": None}
        result["technician_report"] = report_fields(
            facts, concerns, priority="high", photo="omitted" if payload_photos(payload) else "none",
        )
        if not store_case:
            return result
        try:
            if path == "/diagnose":
                case = Case("danger", "C", "danger_match", concerns, [], self.store.now() + DAY,
                            facts=facts if payload.get('assessment_version') == 2 else {}, priority='high')
                result["case_token"] = self.store.create(case, token) if token else self.store.create(case)
                result["expires_at"] = case.expires_at
            else:
                token = payload.get("case_token")
                if isinstance(token, str) and len(token) == 43:
                    self._persist_danger(token, concerns, result)
        except Unavailable:
            # A storage outage cannot suppress the immediate safety response.
            pass
        return result

    def _persist_danger(self, token: str, concerns: list[str], result: dict):
        for _ in range(3):
            try:
                with self.store.edit(token) as case:
                    if case is None:
                        return
                    self._promote(case, "danger_match", concerns)
                result["case_token"], result["expires_at"] = token, case.expires_at
                result["technician_report"]["safety_concerns"] = case.concerns
                return
            except CaseConflict:
                continue

    def _invoke(self, step: str, **context):
        for attempt in range(2):
            response = self.provider.reply(step, attempt=attempt, **context)
            if response.stop_reason != "refusal":
                return response
        raise Refused

    def _completed(self, phase: str, schema: str, **context):
        response = self._invoke(phase, **context)
        if response.stop_reason != "end_turn":
            raise Unavailable
        return validate(schema, scrub_output(validate(schema, response.content)))

    def _diagnose(self, payload: dict, masked: dict, language: str) -> dict:
        required = ["scope", "symptoms", "weather_usage"]
        if payload.get("scope") == "other":
            required.append("scope_detail")
        missing = [key for key in required if not masked.get(key, payload.get(key))]
        if missing:
            result = envelope(language, "needs_input")
            result["missing_fields"] = missing
            return result

        facts = {**masked, "scope": payload["scope"]}
        scenario = "live" if self.live else match_demo(facts)
        if scenario is None:
            return envelope(language, "unavailable", "temporarily_unavailable")
        result = envelope(language)
        photo_status = "none"
        if payload_photos(payload):
            if not all(valid_photo(item) for item in payload_photos(payload)):
                return envelope(language, "invalid_request", "invalid_request")
            photo_status = "omitted"
            result["message_keys"].append("photo_omitted")
        if not self.store.allow_diagnosis(payload["device_nonce"]):
            return envelope(language, "rate_limited", "diagnosis_limit")
        appliances = []
        concerns = []
        context = {"scenario": scenario, "language": language}
        if self.live:
            context["facts"] = facts
        try:
            assessment = self._completed("diagnosis", "DiagnosisModel", **context)
            outcome, reason = assessment["outcome"], assessment["reason"]
            if reason not in REASONS[outcome]:
                raise Unavailable
            concerns = assessment["concerns"]
            if concerns and outcome != "C":
                outcome, reason = "C", "fault_evidence"
            result["diagnosis"] = {"outcome": outcome, "reason": reason, "explanation": assessment["explanation"]}
            if outcome == "C":
                result["message_keys"].append("call_caretaker")
                if reason == "uncertain":
                    result["message_keys"].append("cause_uncertain")
                result["technician_report"] = report_fields(facts, concerns, priority="high" if concerns else "normal", photo=photo_status)
                report_context = {**context, "reason": reason} if self.live else context
                details = self._completed("report", "ReportModel", **report_context)
                concerns = list(dict.fromkeys(concerns + details["concerns"]))
                result["technician_report"] = report_fields(
                    facts, concerns, priority="high" if concerns else "normal", photo=photo_status, details=details,
                )
            else:
                energy_context = context
                if self.live:
                    energy_context = {**context, "facts": {key: facts[key] for key in ("symptoms", "weather_usage")}}
                appliances = self._completed("energy", "Appliances", **energy_context)["appliances"]
                if self.live:
                    appliances = reported_appliances(appliances, facts["weather_usage"], facts["symptoms"])
                energy = calculate_energy(appliances)
                if not energy["rows"]:
                    result["message_keys"].append("energy_incomplete")
                result["energy_check"] = energy
                result["no_visit"] = True
                appliances = [
                    row for row in appliances
                    if appliance_name(row["name"]) in DEFAULTS
                ]
        except Refused:
            result["status"] = "caretaker"
            result["message_keys"].append("call_caretaker")
        except (ValidationError, Unavailable, KeyError, ValueError, DecimalException):
            result["status"] = "unavailable"
            result["message_keys"].append("temporarily_unavailable")

        diagnosis = result["diagnosis"]
        if diagnosis:
            case = Case(scenario, diagnosis["outcome"], diagnosis["reason"], concerns, appliances, self.store.now() + DAY)
            result["case_token"] = self.store.create(case)
            result["expires_at"] = case.expires_at
        return result

    def _chat(self, payload: dict, wishes: Wishes, language: str) -> dict:
        message = wishes.message or ABOUT_THIS_CASE
        token = payload["case_token"]
        request_id = payload["request_id"]
        topic = chat_topic(message)
        try:
            result = self._update_chat(token, request_id, language, topic, message, wishes.language or language)
        except CaseConflict:
            return envelope(language, "conflict", "retry_question")
        if wishes.language:
            result["reply_language"] = wishes.language
        if wishes.notices and result["status"] == "complete" and "content_refused" not in result["message_keys"]:
            result["notices"] = wishes.notices + result.get("notices", [])
        return result

    def _update_chat(self, token: str, request_id: str, language: str, topic: str, message: str, reply_language: str) -> dict:
        with self.store.edit(token) as case:
            if case is None:
                return envelope(language, "expired", "case_expired")
            if request_id in case.request_ids:
                return envelope(language, "conflict", "retry_question")
            if case.outcome == 'pending':
                return envelope(language, 'conflict', 'retry_question')
            result = envelope(language)
            result["case_token"], result["expires_at"] = token, case.expires_at
            if case.outcome == "C" and topic == "energy":
                result["message_keys"].append("energy_unavailable")
            else:
                app_text = False
                try:
                    answer, energy_appliances = self._chat_reply(case, reply_language, topic, message)
                    # The model sees the case's known concerns and often repeats them. Only news replaces the answer.
                    new_concerns = [code for code in answer["concerns"] if code not in case.concerns]
                    if new_concerns or (answer["escalate_to_c"] and case.outcome != "C"):
                        self._promote(case, "fault_evidence", new_concerns)
                        result["message_keys"].append("call_caretaker")
                        if case.concerns:
                            result["message_keys"].append("safety_keep_away")
                    elif case.outcome == "C" and answer["topic"] == "energy":
                        result["message_keys"].append("energy_unavailable")
                    else:
                        if answer["concerns"]:
                            result["message_keys"].append("safety_keep_away")
                        result["chat_reply"] = answer["reply"]
                        app_text = answer.get("app_text")
                        if energy_appliances is not None and not unsafe_output_text(answer["reply"]):
                            result["energy_check"] = calculate_energy(energy_appliances)
                            case.appliances = [
                                row for row in energy_appliances if appliance_name(row["name"]) in DEFAULTS
                            ]
                except Refused as refused:
                    if "guardrail" in refused.args and not content_safety.electrical_hazard(message) and not content_safety.injured(message):
                        result["message_keys"].append("content_refused")
                    elif case.facts and not case.concerns:
                        result["chat_reply"], app_text = CATALOGS[reply_language]["chat_friendly_fallback"], True
                    else:
                        result["status"] = "caretaker"
                        result["message_keys"].append("call_caretaker")
                except (ValidationError, Unavailable, KeyError, TypeError, ValueError, DecimalException):
                    result["status"] = "unavailable"
                    result["message_keys"].append("temporarily_unavailable")
                if reply_language == "iba" and (app_text or mostly_malay(result["chat_reply"] or "")):
                    # Some app sentences have no Iban wording yet, and the model often slips into Malay. Say so.
                    result["notices"] = [{"code": "iban_partial"}]

            case.request_ids.append(request_id)
            case.turns.append({"topic": topic, "outcome": case.outcome})
            result["diagnosis"] = {"outcome": case.outcome, "reason": case.reason, "explanation": None}
            if case.outcome == "C":
                if case.facts:
                    from solarfix.assessment import AssessmentPipeline

                    result['technician_report'] = AssessmentPipeline.report(case, language=language)
                else:
                    result["technician_report"] = report_fields({}, case.concerns, priority="high" if case.concerns else "normal")
            if case.facts:
                result['priority'] = case.priority
            return result

    def _chat_reply(self, case: Case, language: str, topic: str, message: str) -> tuple[dict, list[dict] | None]:
        tool_results = []
        energy_appliances = None
        live_context = {}
        appliances = tuple(case.appliances)
        energies = []
        corrected = None
        if self.live:
            live_context = {
                "question": message,
                "assessment": {"outcome": case.outcome, "reason": case.reason, "concerns": case.concerns},
            }
            if case.outcome != "C":
                energies.append(calculate_energy(case.appliances))
                appliances = tuple(
                    {key: row[key] for key in ("name", "qty", "watts", "hours", "estimated") if key in row} for row in energies[0]["rows"]
                )
            if case.facts:
                live_context["assessment"]["explanation"] = _case_explanation(case, language)
                live_context["assessment"]["technician_visit_needed"] = case.outcome == "C"
                if energies and case.appliances:
                    live_context["energy"] = {**energies[0], "highest_use_first": highest_use_first(energies[0])}
        retry = 0
        while True:
            try:
                response = self.provider.reply(
                    "chat", scenario=case.scenario, language=language, attempt=retry,
                    topic=topic, history=tuple(case.turns), tool_results=tuple(tool_results),
                    appliances=appliances, **live_context,
                )
            except Unavailable:
                if corrected is None:
                    raise
                # The first answer was usable apart from its wording, so keep the app's own text.
                return corrected, energy_appliances
            if response.stop_reason == "refusal":
                if retry == 1 or response.content == "guardrail":
                    raise Refused(response.content)
                retry = 1
                continue
            if response.stop_reason == "end_turn":
                answer = validate("ChatModel", scrub_output(validate("ChatModel", response.content)))
                if (not case.facts or set(answer["concerns"]) - set(case.concerns)
                        or (answer["escalate_to_c"] and case.outcome != "C")):
                    return answer, energy_appliances
                from solarfix.assessment import chat_copy

                reply = chat_copy(answer["reply"])
                if reply and self.live and not (figures_supported(reply, energy_figures(*energies)) and ranking_supported(reply, *energies)):
                    reply = None
                if reply:
                    return {**answer, "reply": reply}, energy_appliances
                answer = {**answer, "reply": _chat_fallback(case, language, answer["topic"], energies), "app_text": True}
                if not self.live or corrected is not None:
                    return answer, energy_appliances
                corrected = answer
                live_context["correction"] = CHAT_CORRECTION
                continue
            if response.stop_reason != "tool_use" or not isinstance(response.content, list) or not response.content:
                raise Unavailable
            if len(response.content) + len(tool_results) > 4:
                raise Unavailable
            for tool in response.content:
                current = case.appliances if energy_appliances is None else energy_appliances
                arguments, result, updated = self._tool(tool, case, language, current)
                if updated is not None:
                    energy_appliances = updated
                    energies.append(result)
                if self.live:
                    if updated is not None:
                        result = {**result, "highest_use_first": highest_use_first(result)}
                    result = {"id": tool["id"], "name": tool["name"], "arguments": arguments, "result": result}
                tool_results.append(result)

    @staticmethod
    def _tool(tool: dict, case: Case, language: str, appliances: list[dict]) -> tuple[dict, dict, list[dict] | None]:
        if not isinstance(tool, dict) or tool.get("name") not in TOOL_SCHEMAS:
            raise Unavailable
        name = tool["name"]
        arguments = validate(TOOL_SCHEMAS[name], tool.get("arguments"))
        arguments = scrub_output(arguments)
        if any(unsafe_output_text(text) or concerns_in(text) for text in dynamic_strings(arguments)):
            raise Unavailable
        if name == "get_case":
            return arguments, {"outcome": case.outcome, "reason": case.reason, "concerns": case.concerns}, None
        if name == "energy_calc":
            if case.outcome == "C":
                return arguments, {"status": "energy_unavailable"}, None
            updated = merge_appliances(appliances, arguments["appliances"])
            energy = calculate_energy(updated)
            changed_names = {appliance_name(row["name"]) for row in arguments["appliances"]}
            if changed_names:
                subtotal = calculate_energy([row for row in updated if appliance_name(row["name"]) in changed_names])
                energy["changed_appliances"] = {key: subtotal[key] for key in ("total_wh", "percentage")}
            return arguments, energy, updated
        normalized = phrase_text(arguments["query"])
        return arguments, {"passages": [
            CATALOGS[language][entry["key"]] for entry in GUIDANCE
            if any(phrase_text(term) in normalized for term in entry["topics"])
        ][:3]}, None

    @staticmethod
    def _promote(case: Case, reason: str, concerns: list[str]):
        case.outcome = "C"
        if case.reason != "danger_match":
            case.reason = reason
        case.concerns = list(dict.fromkeys(case.concerns + concerns))
        if case.concerns:
            case.priority = 'high'
        case.appliances = []

    @staticmethod
    def _finalize(result: dict, preserve_report=False) -> dict:
        fields = ("diagnosis", "energy_check", "technician_report", "chat_reply")
        for key in fields:
            original = result[key]
            result[key] = scrub_output(original)
            if key == 'technician_report' and original and preserve_report:
                for name in REPORT_TEXT:
                    if isinstance(original.get(name), str):
                        result[key][name] = redact_verbatim(original[name])
        diagnosis = result.get('diagnosis') or {}
        screened_fields = {key: result[key] for key in fields}
        if preserve_report and result['technician_report']:
            # These fields are the resident's own words, such as "the lights turn off", not advice from the model.
            screened_fields['technician_report'] = {
                key: value for key, value in result['technician_report'].items() if key not in REPORT_TEXT}
        if preserve_report and diagnosis.get('evidence'):
            # Evidence text is checked against the report word for word. Only its label comes from the model.
            screened_fields['diagnosis'] = {**screened_fields['diagnosis'],
                'evidence': [item['label'] for item in diagnosis['evidence']]}
        if diagnosis.get('reason') == 'battery_not_holding_charge':
            screened_fields['diagnosis'] = {**diagnosis,
                'explanation': (diagnosis.get('explanation') or '').replace('Open-Meteo', 'weather provider')}
        if any(unsafe_output_text(text) for key in fields for text in dynamic_strings(screened_fields[key])):
            result["status"] = "safety"
            photo_notices = [key for key in result['message_keys'] if key in ('photo_unrelated_notice', 'photo_not_used')]
            result['message_keys'] = safety_messages((result.get('technician_report') or {}).get('safety_concerns', [])) + photo_notices
            result["chat_reply"], result["energy_check"], result["no_visit"] = None, None, False
            if result["diagnosis"]:
                result["diagnosis"]["explanation"] = None
                result['diagnosis'].pop('technician_check', None)
            if result["technician_report"]:
                old_report = result["technician_report"]
                keep = resident_text if preserve_report else safe_report_text
                facts = {key: keep(old_report.get(key)) for key in REPORT_TEXT}
                facts["scope"] = old_report["scope"]
                concerns = old_report["safety_concerns"]
                if (old_report["symptoms"] and not facts["symptoms"] and result["diagnosis"]
                        and result["diagnosis"]["reason"] == "danger_match"):
                    catalog = CATALOGS[result["language"]]
                    facts["symptoms"] = ", ".join(catalog[f"concerns_{code}"] for code in concerns)
                result["technician_report"] = report_fields(
                    facts, concerns, priority=old_report["priority"], photo=old_report["photo"]["status"],
                )
                if photo_notices and old_report['photo']['status'] == 'omitted':
                    key = 'photo_unrelated' if 'photo_unrelated_notice' in photo_notices else 'photo_not_used'
                    result['technician_report']['photo']['observations'] = CATALOGS[result['language']][key]
        if result['status'] == 'safety':
            result.pop('past_sun', None)
        result["message_keys"] = list(dict.fromkeys(result["message_keys"]))
        return validate("Response", result)
