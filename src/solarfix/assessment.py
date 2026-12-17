import base64
import hashlib
import hmac
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from time import monotonic

from jsonschema.exceptions import ValidationError
from PIL import Image, ImageOps

from solarfix.app import REPORT_TEXT, ImageDeadline, InvalidModelReply, ModelTimedOut, Refused, Unavailable, UnparseableModelReply, envelope, report_fields
from solarfix.contracts import ASSESSMENT_DECISION_FIELDS, MAX_PHOTO_BYTES, SCHEMA, payload_photos, read_json, validate
from solarfix.energy import appliance_name, calculate_energy, DEFAULTS, explicit_appliances, reported_appliances
from solarfix.fixtures import CATALOGS, Reply, demo_report_id, match_demo
from solarfix.safety import contains_personal_marker, phrase_text, redact, redact_verbatim, resident_text, safety_messages, scrub_output, unsafe_output_text
from solarfix.store import DAY, Case, CaseConflict
from solarfix.weather_evidence import read_weather, weather_line

REASONS = {'A': ('working_normally',), 'B': ('low_sun', 'allowance_used_up'), 'C': ('fault_evidence', 'uncertain')}
BANNED = re.compile(r'\b(outcomes?|classifications?|definitive|depleted|insufficient evidence|consistent with|low_sun|allowance_used_up|fault_evidence)\b', re.I)
OUTAGE = re.compile(r'\b(no (?:electricity|power)|no lights at all|power (?:is )?out|blackout|tiada (?:bekalan|elektrik)|tiada karan|karan padam)\b')
NIGHT = re.compile(r'\b(nightly|every night|after dark|at night|sunset|\d+\s*p\s?m|tiap malam|setiap malam|waktu malam|malam malam)\b')
CUTOFF = re.compile(r'\b(cut(?:s|ting)? off|run(?:s|ning)? out|last(?:s|ing)? only|only last(?:s)?|go(?:es|ing)? off|lights off|stop(?:s|ping)?|outage|padam|terputus|putus)\b')
TIMING = re.compile(r'\b(\d+|night|sunset|dark|morning|malam|petang|pagi)\b')
WEATHER = re.compile(r'\b(sunny|sun|rain|rainy|cloud|cloudy|rainfall|cerah|hujan|mendung|ujan)\b')
DAMAGE = re.compile(r'\b(flood|flooded|banjir|bah|storm damage|damaged by (?:a )?storm|ribut.*rosak|rosak.*ribut)\b')
APPLIANCE = re.compile(r'\b(fridge|freezer|cook(?:er|ing)|kettle|tv|fan|washing|appliances?|peti sejuk|cerek|kipas|periuk)\b')
SUNNY = re.compile(r'\b(sunny|cerah|minggu terang)\b')
RAINY = re.compile(r'\b(rain|rainy|cloudy|hujan|mendung|ujan)\b')
NORMAL_USE = re.compile(r'\b(normal use|usual use|penggunaan biasa|pengena karan baka biasa)\b')
QUESTION_OPTIONS = {'scope': ('scope_single_house', 'scope_whole_longhouse', 'scope_unknown'),
                    'weather': ('question_sunny', 'question_cloudy', 'scope_unknown')}
DEMO_WEATHER = read_json('config/demo_weather.json')
REQUEST_ID = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', re.I | re.ASCII)
ASSESSMENT_ERRORS = (Refused, Unavailable, ValidationError, ValueError, KeyError, TypeError)
log = logging.getLogger(__name__)
log.setLevel(logging.INFO)
CONCERN_VALUES = SCHEMA['$defs']['Concern']['enum']
# Everyday words a resident uses, on top of every word in SolarFix's own English, Malay and Iban texts.
COMMON_WORDS = """i im me my mine we us our you your he she they them it its is are was were be been am do does did done
has have had not no yes ok okay and or but so if then than when while because after before since until a an the this
that these those there here what which who why how all any some every each very too also just only still again more
less much many few one two three four five six seven eight nine ten first last next new old good bad big small long
short now today tonight yesterday tomorrow week weeks month day days night nights hour hours minute minutes time
times morning evening afternoon noon midnight am pm in on at to of for from with without by up down out over off
into about go goes went gone going come comes came coming back get gets got make makes made use uses used using run
runs ran keep keeps kept turn turns turned work works worked working stop stops stopped start starts started see saw
seen hear heard smell smelt smelled happen happens happened think know said say like can cant cannot could would
should will wont dont doesnt didnt isnt wasnt house home room kitchen family people neighbour neighbours light lights
lamp lamps bulb power electricity solar panel panels battery batteries inverter wire wires cable cables switch plug
socket meter rain rains rained raining sun sunny cloud cloudy hot weather storm wind
saya aku kami kita awak anda dia mereka ini itu ada tiada tidak tak bukan ya dan atau tetapi tapi kalau bila sebab
lepas sebelum masih lagi juga sahaja saja semua setiap satu dua tiga empat lima enam tujuh lapan sembilan sepuluh
hari malam pagi petang tengah minggu bulan jam minit semalam kelmarin esok sekarang rumah bilik dapur keluarga
lampu karan api elektrik bateri panel mati padam hidup nyala guna pakai buka tutup hujan panas cerah mendung ribut
aku kami kitai nuan iya sida tu nya enda nadai bisi lalu udah ari lemai pagi tengah rumah panjai bilik ujan
""".split()


def _words(value):
    if isinstance(value, str):
        yield from phrase_text(value).split()
    elif isinstance(value, dict):
        for item in value.values():
            yield from _words(item)
    elif isinstance(value, list):
        for item in value:
            yield from _words(item)


KNOWN_WORDS = {word for word in (*COMMON_WORDS, *_words(list(CATALOGS.values())), *_words(read_json('config/appliance_aliases.json')),
                                 *_words(read_json('config/place_names.json')), *_words(read_json('config/sares-villages.json')))
               if len(word) > 1 and not word.isdigit()}
TIME_WORD = re.compile(r'\b\d{1,2}(?:[.:]\d{2})?\s*(?:am|pm|a m|p m)\b')


def understood(text):
    """False for text with no word SolarFix knows, such as "asdfgh", "???" or "123": the report is not sent on."""
    words = phrase_text(text)
    return bool(TIME_WORD.search(words)) or any(word in KNOWN_WORDS for word in words.split())


def priority_for(facts, concerns):
    symptoms = phrase_text(facts.get('symptoms', ''))
    damage = DAMAGE.search(symptoms) or DAMAGE.search(phrase_text(facts.get('weather_usage', '')))
    widespread = facts.get('scope') == 'whole_longhouse' and (
        OUTAGE.search(symptoms) or (NIGHT.search(symptoms) and CUTOFF.search(symptoms))
    )
    return 'high' if concerns or damage or widespread else 'normal'


def resident_facts(body):
    facts = {key: resident_text(redact_verbatim(body[key])) or '' for key in REPORT_TEXT if isinstance(body.get(key), str)}
    facts['scope'] = body.get('scope') if body.get('scope') in ('single_house', 'whole_longhouse', 'unknown', 'other') else None
    return facts


def jpeg_bytes(photo):
    try:
        raw = base64.b64decode(photo['data'], validate=True)
        if not raw.startswith(b'\xff\xd8') or len(raw) > MAX_PHOTO_BYTES:
            return None
        with Image.open(BytesIO(raw)) as image:
            if image.format != 'JPEG' or min(image.size) < 1 or max(image.size) > 1280:
                return None
            plain = ImageOps.exif_transpose(image).convert('RGB')
            output = BytesIO()
            plain.save(output, format='JPEG', quality=80)
            return output.getvalue()
    except (ValueError, OSError, Image.DecompressionBombError):
        return None


def jpeg_images(payload):
    """Every photo in the request that decodes, in order, or None when none does."""
    images = tuple(image for image in map(jpeg_bytes, payload_photos(payload)) if image is not None)
    return images or None


def friendly_copy(text, alternative, word_limit=59, sentence_words=20):
    if (not text or BANNED.search(text) or unsafe_output_text(text) or len(text.split()) > word_limit
            or any(len(part.split()) >= sentence_words for part in re.split(r'(?<=[.!?])\s+', text))):
        return alternative
    return text


# The chat can only answer. It cannot send, save or book anything, and it cannot know when power will recover.
DONE_CLAIM = re.compile(
    r"\b(?:(?:has|have|is|was|are|were|i['’]ve|we['’]ve)\s+(?:(?:now|already|just|been)\s+)*|(?:i|we)\s+)"
    r"(?:sent|saved|booked|submitted|updated|recorded|scheduled|arranged|contacted|notified|informed)\b"
    r"|\b(?:telah|sudah|dah)\s+(?:pun\s+|saya\s+)?(?:di|meng|men|me)?"
    r"(?:hantar|simpan|tempah|kemas\s*kini|hubungi|rekod(?:kan)?|jadual(?:kan)?|maklum(?:kan)?)\b", re.IGNORECASE)
NOT_DONE = re.compile(
    r"n['’]t\b|\b(?:no|not|nothing|never|none|cannot|if|once|after|when|until|tidak|tak|belum|tiada|bukan|jika|kalau|selepas|apabila)\b",
    re.IGNORECASE)
RECOVERY_TIME = re.compile(
    r"\b(?:within|takes?|in)\s+(?:about\s+|around\s+|only\s+|just\s+)?(?:the\s+next\s+)?(?:a\s+)?"
    r"(?:few|couple(?:\s+of)?|several|one|two|three|day\s+or\s+two)\s+(?:(?:sunny|good|clear)\s+)?(?:hours?|days?|weeks?)\b"
    r"|\bdalam\s+(?:masa\s+)?(?:beberapa|satu|dua|tiga)\s+(?:jam|hari|minggu)\b(?!\s+(?:ini|lepas|lalu|kebelakangan))", re.IGNORECASE)

# Only sentences that tell the resident to do it. "A technician can check the batteries" is fine.
EQUIPMENT_CHECK = re.compile(
    r"(?:^|[.!?;:,—–]\s*)(?:please\s+|also\s+|and\s+|you\s+(?:can|could|should)\s+)*"
    r"(?:(?:check|read|watch|monitor|inspect|clean|look\s+at|keep\s+an\s+eye\s+on)\b[^.!?]{0,30}"
    r"\b(?:gauge|display|meter|screen|panels?|batter(?:y|ies)|inverter)\b|keep\s+(?:the\s+|your\s+)?(?:solar\s+)?panels?\b)",
    re.IGNORECASE)


def unsupported_claim(text):
    return bool(RECOVERY_TIME.search(text) or EQUIPMENT_CHECK.search(text)) or any(
        DONE_CLAIM.search(sentence) and not NOT_DONE.search(sentence) for sentence in re.split(r'(?<=[.!?])\s+', text))


def chat_copy(text, word_limit=59, sentence_limit=30):
    """Return the leading sentences that fit, or None if the reply is unsafe or uses internal wording."""
    if not text or BANNED.search(text) or unsafe_output_text(text) or unsupported_claim(text):
        return None
    kept, words = [], 0
    for sentence in re.split(r'(?<=[.!?])\s+', text.strip()):
        count = len(sentence.split())
        if count > sentence_limit or words + count > word_limit:
            break
        kept.append(sentence)
        words += count
    return ' '.join(kept) or None


# A guessed cause, such as "cracks consistent with lightning", must not hide the damage that was seen.
GUESSED_CAUSE = re.compile(r'[\s,;:–—-]*\b(?:consistent with|selaras dengan|konsisten dengan)\b.*', re.I | re.S)
EQUIPMENT = re.compile(
    r'\b(?:solar|panels?|batter(?:y|ies)|inverters?|controllers?|breakers?|fuses?|sockets?|outlets?|switch(?:es|board)?|plugs?'
    r'|cables?|wir(?:e|es|ing)|terminals?|distribution board|meters?'
    r'|bateri|penyongsang|pengawal|pemutus|fius|soket|suis|palam|kabel|wayar|pendawaian|papan agihan)\b', re.I)
DANGER_SEEN = re.compile(
    r'\b(?:burn(?:t|ed|ing)?|charr(?:ed|ing)|scorch(?:ed|ing)?|melt(?:ed|ing)?|smok(?:e|ing)|flames?|fire|swollen|swelling'
    r'|bulg(?:e|es|ed|ing)|domed|displaced|dislodged|toppled|fallen|collapsed|submerged|flooded|leak(?:s|ed|ing|age)?|corro(?:ded|sion)|crack(?:s|ed|ing)?|shattered|(?:bare|exposed) (?:copper|wir(?:e|es|ing)|conductors?)|terbakar|hangus|cair|lebur|asap|api|bengkak|kembung|bocor|kebocoran|karat|berkarat|kakisan|retak|keretakan|tumbang|runtuh|tercabut|tenggelam|banjir|wayar terdedah)\b', re.I)
FIRE_SEEN = {'smoke': re.compile(r'\b(?:smok(?:e|ing)|asap)\b', re.I),
             'fire': re.compile(r'\b(?:flames?|on fire|burning|nyalaan|api)\b', re.I)}
# The photo text says what is visible, not whether the photo fits the report.
OFF_TOPIC = re.compile(r'\b(?:SARES|off-grid|(?:the )?reported (?:system|equipment|problem|fault|issue)|(?:the|this|your) report|dilaporkan|laporan)\b', re.I)
BURN_SEEN = re.compile(r'\b(?:burn(?:t|ed|s)?|scorch(?:ed|es|ing)?|char(?:red|ring)|melt(?:ed|ing)?|terbakar|hangus|cair)\b', re.I)
NOT_SEEN = re.compile(r"\b(?:no|not|without|none|tiada|tidak|tanpa|bukan)\b", re.I)
WATER_SEEN = re.compile(r'\b(?:water|wet|flood(?:ed|ing)?|puddles?|air|basah|banjir)\b', re.I)


# A photo cannot prove that equipment is sound, and a false "no damage" could leave someone near a hazard.
REASSURANCE = re.compile(
    r"[\s,;:–—-]*\b(?:(?:with|and|dan|shows?|has|have)\s+)?(?:no (?:\w+ )?(?:visible|obvious|apparent|evident|signs?|damage|cracks?|burn|corrosion)"
    r"|without (?:any |visible )*(?:damage|signs?)|tanpa (?:sebarang )?(?:tanda|kesan|kerosakan)|(?:is|are|appears?|looks?|seems?) (?:to be )?(?:\w+ )?(?:intact|undamaged|functional|functioning|working|normal|fine|safe|flat)"
    r"|tiada (?:\w+ )?(?:kesan|tanda|kerosakan|keretakan)|tidak (?:ada|kelihatan|nampak) (?:\w+ )?(?:kesan|tanda|kerosakan)"
    r"|(?:kelihatan|nampak) (?:utuh|baik|normal|selamat|dalam keadaan (?:baik|biasa|normal)))\b[^.;]*", re.I)


def photo_text(values):
    texts = []
    for value in values:
        sentences = []
        for sentence in re.split(r'(?<=[.;])\s+', GUESSED_CAUSE.sub('', value).strip()):
            if OFF_TOPIC.search(sentence):
                continue
            kept = REASSURANCE.sub('', sentence).strip()
            if kept == sentence or len(kept.split()) >= 3:
                sentences.append(kept)
        texts.append(' '.join(sentences).strip().rstrip(';,'))
    return [text for text in texts if photo_copy(text)]


def seen_in(pattern, values):
    """Find a visible thing. "No burn marks, swelling or leaks" does not count, but "smoke, not steam" does."""
    return any(match and not NOT_SEEN.search(sentence[:match.start()])
               for value in values for sentence in re.split(r'[.;]|\s[-–—]\s', value) for match in [pattern.search(sentence)])


def photo_is_unrelated(assessment):
    """Trust the model's flag only when it names no solar or electrical part."""
    return assessment['unrelated_photo'] and not seen_in(EQUIPMENT, [*assessment['components'], *assessment['observations']])


def photo_concerns(concerns, case, values):
    """Corrosion alone is not water in the battery box, and visible smoke or flames always count."""
    if 'water_in_box' in concerns and not any(
            WATER_SEEN.search(value) for value in (*values, *map(str, case.facts.values()))):
        concerns = [concern if concern != 'water_in_box' else 'other_risk' for concern in concerns]
    concerns = ['other_risk' if concern == 'burning_smell' else concern for concern in concerns]  # A photo has no smell.
    fire = [concern for concern, pattern in FIRE_SEEN.items() if seen_in(pattern, values)]
    return [*concerns, *(concern for concern in fire if concern not in concerns)]


def photo_copy(text):
    return bool(text and not BANNED.search(text) and not unsafe_output_text(text))


def trim_to_length(value, limit):
    if not isinstance(value, str) or len(value) <= limit:
        return value
    boundary = limit - 3
    prefix = value[:boundary].rstrip()
    if len(prefix) == boundary and not value[boundary].isspace():
        words = prefix.rsplit(maxsplit=1)
        prefix = words[0] if len(words) == 2 else ''
    return prefix + '...'


def repair_findings(content, schema):
    if not isinstance(content, dict):
        return content
    repaired = content.copy()
    if 'technician_check' in repaired:
        check = repaired['technician_check']
        if isinstance(check, list):
            repaired['technician_check'] = '; '.join(item for item in check if isinstance(item, str)) or None
        elif check is not None and not isinstance(check, str):
            repaired['technician_check'] = None
    if isinstance(repaired.get('concerns'), list):
        repaired['concerns'] = [value if value in CONCERN_VALUES else 'other_risk' for value in repaired['concerns']]
    for field, rules in SCHEMA['$defs'][schema]['properties'].items():
        value = repaired.get(field)
        if isinstance(value, str) and 'maxLength' in rules:
            repaired[field] = trim_to_length(value, rules['maxLength'])
        elif isinstance(value, list):
            items = value[:rules['maxItems']] if 'maxItems' in rules else value
            item_limit = rules.get('items', {}).get('maxLength')
            repaired[field] = items if item_limit is None else [trim_to_length(item, item_limit) for item in items]
    return repaired


def assessment_failure_reason(error):
    if isinstance(error, Refused):
        return 'refusal'
    if isinstance(error, ModelTimedOut):
        return 'timeout'
    if isinstance(error, ImageDeadline):
        return 'no_time'
    if isinstance(error, ValidationError):
        field = next(iter(error.path), 'reply')
        if not error.path and error.validator == 'required' and isinstance(error.instance, dict):
            field = next((key for key in error.validator_value if key not in error.instance), field)
        return f'schema:{field}:{error.validator}'
    if isinstance(error, UnparseableModelReply):
        return 'parse'
    return 'other'


def report_evidence(raw, case):
    if not isinstance(raw, list):
        return []
    sources = [case.facts.get(key, '') for key in ('symptoms', 'weather_usage', 'scope_detail')]
    excerpts = [phrase_text(source) for source in (*sources, *case.answers.values())]
    evidence = []
    for item in raw[:5]:
        try:
            validate('ReportEvidence', item)
        except ValidationError:
            continue
        label, text = (redact(item[key]) for key in ('label', 'text'))
        if (not label or not text or len(label.split()) > 3 or len(text.split()) > 20
                or BANNED.search(f'{label} {text}') or unsafe_output_text(label) or contains_personal_marker(text)
                or '[redacted]' in f'{label} {text}' or phrase_text(text) == '  '
                or not any(phrase_text(text) in excerpt for excerpt in excerpts)):
            continue
        if {'label': label, 'text': text} not in evidence:
            evidence.append({'label': label, 'text': text})
        if len(evidence) == 2:
            break
    return evidence


class AssessmentPipeline:
    def __init__(self, app):
        self.app = app
        self.store = app.store
        self.power_pattern = None
        self.scope = None
        self.photo_handling = ('failed', 0, 0)
        self.photo_reason = 'other'
        self.assessment_reason = None
        self.a_ms = self.b_ms = 0

    def tracked(self, path, payload, language, action):
        identity = payload.get('device_nonce') if path == '/diagnose' else payload.get('case_token')
        request_id = payload.get('request_id')
        if not isinstance(identity, str) or not isinstance(request_id, str):
            return action(None)
        operation_id = 'first-photo-check' if path == '/photo-check' else request_id
        digest = hmac.new(self.app.evidence_key, f'solarfix-request:{path}:{identity}:{operation_id}'.encode(), hashlib.sha256).digest()
        key = 'request#' + digest.hex()
        token = base64.urlsafe_b64encode(digest).decode().rstrip('=') if path == '/diagnose' else None
        state, previous = self.store.claim(key)
        if state == 'replay':
            return previous
        if state == 'busy':
            return envelope(language, 'conflict', 'retry_question')
        if state == 'expired':
            return envelope(language, 'expired', 'case_expired')
        result = None
        try:
            result = action(token)
            if 'status' in result:
                result = self.app._finalize(result, preserve_report=True)
                if self.app.area_keys and not result.get('demo_id'):
                    try:
                        return self.app.area_keys.attach(path, payload, result, self.store.now(), self.power_pattern,
                                                         self.scope or payload.get('scope'))
                    except Exception:
                        logging.getLogger(__name__).warning('event=area_grant_unavailable')
            return result
        finally:
            if path in ('/diagnose', '/photo-check') and payload_photos(payload) and REQUEST_ID.fullmatch(request_id):
                outcome = self.photo_handling[0]
                reason = 'none' if outcome in ('used', 'unrelated') else self.photo_reason
                log.info('event=photo_handling route=%s request_id=%s outcome=%s observations=%d components=%d reason=%s a_ms=%d b_ms=%d',
                         path.strip('/').replace('-', '_'), request_id, *self.photo_handling, reason, self.a_ms, self.b_ms)
            self.store.finish(key, result if result and result.get('status') != 'unavailable' else None)

    def diagnose(self, payload, language, token):
        facts = resident_facts(payload)
        required = ['scope', 'symptoms', 'weather_usage']
        if facts['scope'] == 'other':
            required.append('scope_detail')
        missing = [key for key in required if not facts.get(key)]
        if missing:
            return {**envelope(language, 'needs_input'), 'missing_fields': missing}
        nonsense = [key for key in ('symptoms', 'weather_usage') if not understood(facts[key])]
        if nonsense:
            # Nothing a model could assess: no AI call, no case and no follow-up questions, only "please try again".
            return {**envelope(language, 'needs_input', 'input_not_understood'), 'missing_fields': nonsense}
        if not self.store.allow_diagnosis(payload['device_nonce']):
            return envelope(language, 'rate_limited', 'diagnosis_limit')
        image = jpeg_images(payload) if self.app.photo_analysis and payload_photos(payload) else None
        from solarfix.forecast import match_district

        demo_id = demo_report_id(payload)
        # Exact lookup only: the AI district step runs on the phone's /forecast call, never here.
        district = match_district(facts.get('location'))
        weather = DEMO_WEATHER.get(demo_id) if demo_id else self.assessment_weather(payload, district)
        if not district and weather and not demo_id:
            # No exact match, so the weather came from the signed token of the district the resident confirmed.
            district = match_district(weather['area_label'])
        case = Case('live' if self.app.live else match_demo(facts) or 'unclear', 'pending', 'uncertain', [], [],
                    self.store.now() + DAY, facts=facts, weather=weather, demo_id=demo_id, report_district=district)
        if self.app.photo_analysis and payload_photos(payload) and image is None:
            self.photo_handling = ('undecodable', 0, 0)
            case.photo_notice = 'photo_not_used'
        reply = self.assess(case, language, bool(payload.get('slow_network')), image)
        if self.assessment_reason:
            log.info('event=assessment_failed reason=%s', self.assessment_reason)
        if reply['status'] in ('complete', 'safety', 'needs_info'):
            reply['case_token'] = self.store.create(case, token)
            reply['expires_at'] = case.expires_at
        if payload_photos(payload) and not self.app.photo_analysis:
            reply['message_keys'].append('photo_review')
        return reply

    def assessment_weather(self, payload, district):
        from solarfix.forecast import DISTRICTS

        history = read_weather(payload.get('weather_evidence'), self.app.evidence_key, self.store.now())
        if history and (not district or history['area_label'] == DISTRICTS[district]['name']):
            return history
        return self.app.weather_lookup(district) if district and self.app.weather_lookup else None

    def questions_for(self, case):
        facts = case.facts
        keys = []
        if facts['scope'] == 'unknown':
            keys.append('scope')
        if not TIMING.search(phrase_text(facts['symptoms'])):
            keys.append('timing')
        if not WEATHER.search(phrase_text(facts['weather_usage'])):
            keys.append('weather')
        if not APPLIANCE.search(phrase_text(facts['weather_usage'])):
            keys.append('appliances')
        return [key for key in keys if key not in case.answers]

    def assess(self, case, language, slow, image=None):
        result = envelope(language)
        if case.demo_id:
            result['demo_id'] = case.demo_id
        if case.report_district:
            result['report_district'] = case.report_district
        strings = CATALOGS[language]
        symptoms = phrase_text(case.facts['symptoms'])
        usage = phrase_text(case.facts['weather_usage'])
        sunny_reported = bool(SUNNY.search(symptoms + usage))
        normal_sun = case.weather and all(day['sun_hours'] >= case.weather['normal_sun_hours'] for day in case.weather['days'])
        weather_conflict = bool(case.weather and case.weather['low_days'] >= 2 and sunny_reported)
        drier_than_reported = bool(normal_sun and RAINY.search(symptoms + usage))
        early_cutoff = bool(NIGHT.search(symptoms) and CUTOFF.search(symptoms)) or ' lasts only ' in symptoms
        likely_fault = early_cutoff and not (weather_conflict or drier_than_reported) and (normal_sun or (sunny_reported and NORMAL_USE.search(usage)))
        allowed = [] if slow or likely_fault or case.rounds >= 2 or case.outcome == 'C' else self.questions_for(case)
        context = {'facts': {key: redact(value) if isinstance(value, str) else value for key, value in case.facts.items()},
                   'answers': case.answers, 'allowed_questions': allowed, 'previous_result': case.outcome,
                   'photo_observations': case.observations}
        if case.weather:
            context['estimated_sun'] = weather_line(case.weather)
        try:
            (assessment, extracted, evidence), image = self.assessment_with_photo_fallback(case, language, context, image)
        except Refused as error:
            self.assessment_reason = assessment_failure_reason(error)
            return envelope(language, 'caretaker', 'call_caretaker')
        except (ValidationError, Unavailable, ValueError, KeyError, TypeError) as error:
            self.assessment_reason = assessment_failure_reason(error)
            # No model could assess it, but the resident's own words still make a report for the caretaker.
            result = envelope(language, 'unavailable', 'temporarily_unavailable', 'report_copy_still_works')
            result['technician_report'] = report_fields(case.facts, case.concerns,
                                                        priority='high' if case.concerns else 'normal')
            return result

        unrelated = image is not None and photo_is_unrelated(assessment)
        seen = [*assessment['observations'], *assessment['components']] if image is not None and not unrelated else []
        if image is not None:
            components = [] if unrelated else photo_text(assessment['components'])
        else:
            components = [value for value in assessment['components'] if friendly_copy(value, '')]
        if unrelated:
            case.photo_notice = 'photo_unrelated_notice'
            self.photo_handling = ('unrelated', 0, 0)
        elif image is not None:
            case.observations = photo_text(assessment['observations'])
            self.photo_handling = ('used', len(case.observations), len(components))
        if not (unrelated if image is not None else assessment['unrelated_photo']):
            concerns = assessment['concerns']
            if image is not None:
                concerns = photo_concerns(concerns, case, seen)
            if extracted and image is None:
                # Specific text hazards are handled by the report's deterministic safety check.
                concerns = [concern for concern in concerns if concern == 'other_risk']
            case.concerns = list(dict.fromkeys(case.concerns + concerns))
        photo_damage = image is not None and not unrelated and (assessment['visible_damage'] or seen_in(DANGER_SEEN, seen))
        if photo_damage and not case.concerns:
            case.concerns.append('other_risk')
        if image is not None and not photo_damage:
            components = []  # A part that is only visible is not a faulty part.
        weather = assessment.get('reported_weather', 'not_stated')
        result['reported_weather'] = weather
        raw_appliances = reported_appliances(assessment['appliances'], case.facts['weather_usage'], case.facts['symptoms']) if self.app.live else assessment['appliances']
        energy = None
        if extracted:
            appliances = explicit_appliances(raw_appliances, case.facts['symptoms'], case.facts['weather_usage'], *case.answers.values())
            energy = calculate_energy(appliances)
            outcome, reason = self.fact_verdict(case, assessment, energy, likely_fault)
        else:
            appliances = raw_appliances
            outcome, reason = assessment['outcome'], assessment['reason']
        if case.concerns or photo_damage or (likely_fault and not extracted) or case.outcome == 'C':
            outcome, reason = 'C', 'fault_evidence' if case.reason != 'danger_match' else 'danger_match'
        if extracted:
            ask_for_energy = (case.weather and case.weather['low_days'] == 0 and assessment.get('repeated_night_cutoffs')
                              and energy['total_wh'] is None and 'appliances' not in case.answers and case.rounds < 2)
            questions = ['appliances'] if ask_for_energy and outcome != 'B' and case.outcome != 'C' else (
                allowed[:2] if reason == 'uncertain' else [])
        else:
            questions = [key for key in assessment['questions'] if key in allowed]
        self.power_pattern = assessment.get('power_pattern')
        if self.power_pattern:
            result['report_pattern'] = self.power_pattern
        self.scope = case.facts.get('scope')
        if questions and not case.concerns and not photo_damage and (outcome != 'C' or reason == 'uncertain'):
            case.rounds += 1
            case.questions = questions
            result['status'] = 'needs_info'
            result['questions'] = ([{'id': 'appliances', 'text': strings['question_evening_appliances']}]
                                   if extracted and ask_for_energy and questions == ['appliances'] else self.question_text(questions, strings))
            if case.photo_notice:
                result['message_keys'].append(case.photo_notice)
            return result

        case.questions = []
        case.outcome, case.reason = outcome, reason
        combined = {**case.facts, 'symptoms': ' '.join([case.facts.get('symptoms', ''), *case.answers.values()])}
        case.priority = priority_for(combined, case.concerns)
        default_explanation = strings.get(f'explain_{reason}', strings['explain_batteries'])
        explanation = default_explanation if extracted else friendly_copy(assessment['explanation'], default_explanation)
        if reason == 'battery_not_holding_charge':
            explanation = self.weather_explanation(case, energy, strings)
        elif reason == 'low_sun' and case.weather and not case.weather['low_days']:
            # The area estimate shows no low-sun day, so don't say there was little sun: go by what the resident saw.
            explanation = f"{strings['explain_low_sun_reported']} {strings['explain_low_sun_local']}"
        elif likely_fault and not case.concerns and not extracted:
            explanation = strings['explain_batteries']
        result['diagnosis'] = {'outcome': outcome, 'reason': reason, 'explanation': explanation}
        if evidence and not case.concerns:
            result['diagnosis']['evidence'] = evidence
        technician_check = strings['check_batteries'] if likely_fault and not case.concerns else friendly_copy(assessment['technician_check'], None)
        if outcome == 'C' and technician_check:
            result['diagnosis']['technician_check'] = technician_check
        result['priority'] = case.priority
        if outcome == 'C':
            result['message_keys'].append('call_caretaker')
            if reason == 'battery_not_holding_charge':
                result['energy_check'] = energy
            if case.concerns:
                result['status'] = 'safety'
                result['message_keys'] = safety_messages(case.concerns)
                if seen_in(BURN_SEEN, seen) and 'fire_call_999' not in result['message_keys']:
                    result['message_keys'].insert(1, 'fire_call_999')
        else:
            result['energy_check'] = energy if energy is not None else calculate_energy(appliances)
            case.appliances = [row for row in appliances if appliance_name(row['name']) in DEFAULTS]
            result['no_visit'] = True
            if not result['energy_check']['rows']:
                result['message_keys'].append('energy_incomplete')
        if case.photo_notice:
            result['message_keys'].append(case.photo_notice)
        if not unrelated:
            case.components = components
        if outcome == 'C' or case.observations:
            result['technician_report'] = self.report(case, assessment['parts_or_tools'] if outcome == 'C' else (), language=language)
        if result['status'] != 'safety' and case.weather:
            result['past_sun'] = case.weather
            if reason == 'low_sun' and not (extracted and case.weather['low_days'] == 0):  # No low day, no lower limit to suggest.
                from solarfix.forecast import charge_limit

                limit = case.weather.get('forecast_limit_wh')
                if limit is None:
                    limit = charge_limit([day['sun_hours'] for day in case.weather['days'][-2:]])
                result['tonight_limit_wh'] = limit
            if reason == 'battery_not_holding_charge':
                return result
            if weather_conflict and not ('open-meteo' in explanation.casefold() and SUNNY.search(phrase_text(explanation))):
                result['weather_disagreement'] = True
            if drier_than_reported and not ('open-meteo' in explanation.casefold() and RAINY.search(phrase_text(explanation))):
                result['weather_drier_than_reported'] = True
        return result

    def timed_call(self, is_image, call, *args, **kwargs):
        start = monotonic()
        try:
            return call(*args, **kwargs)
        finally:
            duration = int((monotonic() - start) * 1000)
            if is_image:
                self.b_ms = duration
            else:
                self.a_ms = duration

    def assessment_with_photo_fallback(self, case, language, context, image):
        args = (case, language, context)
        if image is None:
            return self.timed_call(False, self.assessment_reply, *args, None), None

        can_start_image = getattr(self.app.provider, 'can_start_image', None)
        if can_start_image is not None and not can_start_image():
            self.photo_reason = 'no_time'
            assessment = self.timed_call(False, self.assessment_reply, *args, None)
        else:
            # Both calls are bounded by their own Bedrock client timeouts. Drain
            # both workers before mutating the case or returning the Lambda response.
            with ThreadPoolExecutor(max_workers=2) as workers:
                text = workers.submit(self.timed_call, False, self.assessment_reply, *args, None)
                photo = workers.submit(self.timed_call, True, self.assessment_reply, *args, image)
                try:
                    seen = photo.result()
                    try:
                        return self.photo_with_resident_facts(seen, text.result()), image
                    except ASSESSMENT_ERRORS:
                        return seen, image
                except ASSESSMENT_ERRORS as error:
                    self.photo_reason = assessment_failure_reason(error)
                    assessment = text.result()
        case.photo_notice = 'photo_not_used'
        self.photo_handling = ('retried_without_photo', 0, 0)
        return assessment, None

    @staticmethod
    def photo_with_resident_facts(photo, text):
        """The photo call reports only what is in the photo. What the resident said comes from the text call,
        so a photo of sound equipment cannot turn a report into a fault."""
        (seen, photo_extracted, _), (said, text_extracted, evidence) = photo, text
        if not (photo_extracted and text_extracted):
            return photo
        merged = {**said, **{key: seen[key] for key in ('observations', 'components', 'concerns', 'unrelated_photo', 'visible_damage')}}
        if seen['visible_damage']:
            merged.update({key: seen[key] for key in ('technician_check', 'parts_or_tools')})
        return merged, True, evidence

    @staticmethod
    def fact_verdict(case, facts, energy, likely_fault):
        total = energy['total_wh']
        if facts.get('allowance_cutoff_reported') or (total is not None and total >= energy['allowance_wh']):
            return 'B', 'allowance_used_up'
        wet = facts['reported_weather'] in ('rain', 'cloud', 'rain_and_cloud')
        night_cutoff = facts.get('power_pattern') == 'night_cutoff'
        # The area estimate covers many kilometres, so it never overrules a resident who says it rained.
        if case.weather and case.weather['low_days'] == 0 and facts.get('repeated_night_cutoffs') and total is not None and not wet:
            return 'C', 'battery_not_holding_charge'
        if facts.get('fault_reported') or likely_fault and not case.weather:
            return 'C', 'fault_evidence'
        if facts.get('normal_operation_reported') and facts.get('power_pattern') not in ('night_cutoff', 'no_power'):
            return 'A', 'working_normally'
        low_days = case.weather['low_days'] if case.weather else 0
        if (low_days >= 2 and (wet or night_cutoff)) or (wet and (night_cutoff or not case.weather)):
            return 'B', 'low_sun'
        if facts.get('normal_operation_reported'):
            return 'A', 'working_normally'
        return 'C', 'uncertain'

    @staticmethod
    def weather_explanation(case, energy, strings):
        sunlight = case.weather
        values = {'area': sunlight['area_label'], 'normal': f"{sunlight['normal_sun_hours']:.1f}",
                  **{f'd{i}': f"{day['sun_hours']:.1f}" for i, day in enumerate(sunlight['days'], 1)}}
        sunlight_key = 'assessment_weather_normal' if all(day['sun_hours'] >= sunlight['normal_sun_hours'] for day in sunlight['days']) else 'assessment_weather_above_low'
        return '\n'.join([strings[sunlight_key].format(**values),
                          strings['assessment_weather_usage'].format(total=energy['total_wh'], allowance=energy['allowance_wh']),
                          strings['explain_batteries_no_charge']])

    @staticmethod
    def question_text(keys, strings):
        questions = []
        for key in keys:
            question = {'id': key, 'text': strings[f'question_{key}']}
            if key in QUESTION_OPTIONS:
                question['quick_replies'] = [strings[option] for option in QUESTION_OPTIONS[key]]
            questions.append(question)
        return questions

    def assessment_reply(self, case, language, context, image):
        if case.demo_id == 'rainy_days':
            reply = Reply('end_turn', {
                'technician_check': None, 'concerns': [],
                'observations': [], 'components': [], 'parts_or_tools': [], 'unrelated_photo': False,
                'visible_damage': False, 'reported_weather': 'rain', 'power_pattern': 'night_cutoff',
                'repeated_night_cutoffs': True,
                'appliances': [{'name': name, 'qty': 1, 'watts': None, 'hours': None}
                               for name in ('freezer', 'tv', 'rice cooker')],
            })
        else:
            photo = {'image': image} if image is not None else {}
            reply = self.app.provider.reply('assessment', scenario=case.scenario, language=language, attempt=0,
                                            **context, **photo)
        if reply.stop_reason == 'refusal':
            raise Refused
        if reply.stop_reason != 'end_turn':
            raise InvalidModelReply
        content = reply.content
        extracted = isinstance(content, dict) and not ASSESSMENT_DECISION_FIELDS.intersection(content)
        schema = 'AssessmentFacts' if extracted else 'AssessmentModel'
        evidence = report_evidence(content.get('evidence'), case) if extracted else []
        if extracted:
            content = {key: value for key, value in content.items() if key not in ('evidence', 'explanation')}
        content = repair_findings(content, schema)
        assessment = validate(schema, scrub_output(validate(schema, content)))
        if not extracted and assessment['reason'] not in REASONS[assessment['outcome']]:
            raise InvalidModelReply
        return assessment, extracted, evidence

    @staticmethod
    def report(case, parts=(), *, language='en'):
        report = report_fields(case.facts, case.concerns, priority=case.priority,
                               photo='provided' if case.observations else 'none',
                               details={'components': case.components, 'parts_or_tools': list(parts)})
        if case.photo_notice:
            key = 'photo_unrelated' if case.photo_notice == 'photo_unrelated_notice' else 'photo_not_used'
            report['photo'] = {'status': 'omitted', 'observations': CATALOGS[language][key]}
        elif case.observations:
            report['photo']['observations'] = case.observations
        return report

    def answer(self, payload, language):
        token = payload['case_token']
        answers = {entry['id']: redact(entry['text']) for entry in payload['answers']}
        if any(not value or contains_personal_marker(value) for value in answers.values()):
            return envelope(language, 'privacy_review', 'remove_identifying_details')
        try:
            with self.store.edit(token) as case:
                if case is None:
                    return envelope(language, 'expired', 'case_expired')
                if not case.questions or set(answers) != set(case.questions) or len(answers) != len(payload['answers']):
                    return envelope(language, 'conflict', 'retry_question')
                case.answers.update(answers)
                if 'scope' in answers:
                    answer = phrase_text(answers['scope'])
                    for scope in ('single_house', 'whole_longhouse'):
                        if any(phrase_text(catalog[f'scope_{scope}']) == answer for catalog in CATALOGS.values()):
                            case.facts['scope'] = scope
                result = self.assess(case, language, bool(payload.get('slow_network')))
                result['case_token'], result['expires_at'] = token, case.expires_at
                return result
        except CaseConflict:
            return envelope(language, 'conflict', 'retry_question')

    def photo_check(self, payload, language):
        if not self.app.photo_analysis:
            return envelope(language, 'unavailable', 'photo_not_used')
        image = jpeg_images(payload)
        if image is None:
            self.photo_handling = ('undecodable', 0, 0)
            return envelope(language, 'unavailable', 'photo_not_used')
        try:
            with self.store.edit(payload['case_token']) as case:
                if case is None or case.outcome != 'C':
                    return envelope(language, 'expired', 'case_expired')
                if case.observations:
                    self.photo_handling = ('used', len(case.observations), len(case.components))
                    return {'observations': case.observations, 'components': case.components}
                reply = self.timed_call(True, self.app.provider.reply, 'photo_check',
                                        scenario=case.scenario, language=language, attempt=0, image=image)
                if reply.stop_reason == 'refusal':
                    raise Refused
                if reply.stop_reason != 'end_turn':
                    raise Unavailable
                content = repair_findings(reply.content, 'PhotoFinding')
                fields = validate('PhotoFinding', scrub_output(validate('PhotoFinding', content)))
                if 'unrelated_photo' in fields['observations']:
                    self.photo_handling = ('unrelated', 0, 0)
                    return {'observations': ['unrelated_photo'], 'components': []}
                case.observations = photo_text(fields['observations'])
                case.components = photo_text(fields['components'])
                self.photo_handling = ('used', len(case.observations), len(case.components))
                return {'observations': case.observations, 'components': case.components}
        except (Refused, ValidationError, Unavailable, CaseConflict, ValueError, KeyError, TypeError) as error:
            self.photo_reason = assessment_failure_reason(error)
            self.photo_handling = ('failed', 0, 0)
            return envelope(language, 'unavailable', 'photo_not_used')
