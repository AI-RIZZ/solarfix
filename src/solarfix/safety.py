import re
import unicodedata

from solarfix.contracts import read_json

CATALOG = read_json("web/content/safety.json")
PLACE_NAMES = read_json('config/place_names.json')
MYKAD = re.compile(r"(?<!\d)\d{6}[-–\s]\d{2}[-–\s]\d{4}(?!\d)")
CARD = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
CARD_DETAIL = re.compile(
    r"\b(?:expiry|expires|exp|valid thru|tamat|luput|cvv|cvc)\b[\s:.]*(?:date|tempoh)?[\s:.]*\d{1,4}(?:\s*[/-]\s*\d{2,4})?(?!\d)",
    re.IGNORECASE)
EMAIL = re.compile(r"[\w.!#$%&'*+/=?^`{|}~+-]+@[\w-]+(?:\.[\w-]+)+", re.IGNORECASE)
PHONE = re.compile(
    r"(?<!\w)(?:\(?0|(?:\+?60|0060)[ .-]*(?:\(0\)[ .-]*)?)"
    r"(?:1\d\)?[ .-]*\d{3,4}[ .-]*\d{4}|"
    r"3\)?[ .-]*\d{4}[ .-]*\d{4}|"
    r"[4-9]\d\)?[ .-]*\d{3}[ .-]*\d{3}|"
    r"[4-9]\)?[ .-]*\d{3}[ .-]*\d{4})(?!\w)"
)
IDENTIFIERS = (MYKAD, CARD, CARD_DETAIL, EMAIL, PHONE)
PERSONAL_MARKERS = ("my name is", "my address is", "nama saya", "alamat rumah saya", "nama aku nya")


def clean_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    return "".join(char for char in normalized if unicodedata.category(char) != "Cf")


def phrase_text(text: str) -> str:
    word_text = re.sub(r"[\W_]+", " ", clean_text(text).casefold(), flags=re.UNICODE)
    return f" {word_text.strip()} "


def redact(text: str) -> str:
    for pattern in IDENTIFIERS:
        text = pattern.sub("[redacted]", clean_text(text))
    return text.strip()


def redact_verbatim(text: str) -> str:
    original = text.strip()
    for pattern in IDENTIFIERS:
        original = pattern.sub('[redacted]', original)
    normalized = redact(text)
    if normalized.count('[redacted]') > original.count('[redacted]'):
        return normalized
    return original


def contains_personal_marker(text: str) -> bool:
    normalized = phrase_text(text)
    return any(phrase_text(marker) in normalized for marker in PERSONAL_MARKERS)


def concerns_in(*fields: str) -> list[str]:
    normalized = [phrase_text(field) for field in fields]
    return [
        concern for concern, phrases in CATALOG["danger"].items()
        if any(phrase_text(phrase) in field for phrase in phrases for field in normalized)
    ]


def report_concerns(report: dict) -> list[str]:
    location = report.get('location')
    candidates = set(phrase_text(name).strip() for name in PLACE_NAMES)
    if isinstance(location, str):
        candidates.update(phrase_text(name).strip() for name in (location, *location.split(','))
                          if not concerns_in(name))
    pattern = re.compile(r'(?<!\w)(?:' + '|'.join(map(re.escape, sorted(candidates - {''}, key=len, reverse=True))) + r')(?!\w)')
    fields = [report[key] for key in ('symptoms', 'weather_usage', 'scope_detail') if isinstance(report.get(key), str)]
    # Separate the residual spans so masking cannot join words into a new danger phrase.
    return concerns_in(*(span for field in fields for span in pattern.split(phrase_text(field))))


def safety_messages(concerns):
    fire = ['fire_call_999'] if set(concerns) & {'smoke', 'fire', 'burning_smell'} else []
    return ['safety_keep_away', *fire, 'call_caretaker']


def contains_handling_advice(text: str) -> bool:
    normalized = phrase_text(text)
    return any(phrase_text(phrase) in normalized for phrase in CATALOG["handling"])


def unsafe_output_text(text: str) -> bool:
    return contains_handling_advice(text) or contains_personal_marker(text)


def _without_sentences(text: str | None, blocked) -> str | None:
    if not text or not blocked(text):
        return text
    sentences = re.split(r"(?<=[.!?])\s+|[\r\n]+", text)
    preserved = " ".join(part.strip() for part in sentences if part.strip() and not blocked(part))
    return preserved if preserved and not blocked(preserved) else None


def safe_report_text(text: str | None) -> str | None:
    return _without_sentences(text, unsafe_output_text)


def resident_text(text: str | None) -> str | None:
    """Keep the resident's own account, such as "the lights turn off". Only identifying sentences are dropped."""
    return _without_sentences(text, contains_personal_marker)


def dynamic_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for field in value.values():
            yield from dynamic_strings(field)
    elif isinstance(value, list):
        for item in value:
            yield from dynamic_strings(item)


def scrub_output(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {key: scrub_output(field) for key, field in value.items()}
    if isinstance(value, list):
        return [scrub_output(item) for item in value]
    return value
