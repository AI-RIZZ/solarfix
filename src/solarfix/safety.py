import re
import unicodedata

from solarfix.contracts import read_json

CATALOG = read_json("web/content/safety.json")
MYKAD = re.compile(r"(?<!\d)\d{6}[-–\s]\d{2}[-–\s]\d{4}(?!\d)")
EMAIL = re.compile(r"[\w.!#$%&'*+/=?^`{|}~+-]+@[\w-]+(?:\.[\w-]+)+", re.IGNORECASE)
PHONE = re.compile(
    r"(?<!\w)(?:\(?0|(?:\+?60|0060)[ .-]*(?:\(0\)[ .-]*)?)"
    r"(?:1\d\)?[ .-]*\d{3,4}[ .-]*\d{4}|"
    r"3\)?[ .-]*\d{4}[ .-]*\d{4}|"
    r"[4-9]\d\)?[ .-]*\d{3}[ .-]*\d{3}|"
    r"[4-9]\)?[ .-]*\d{3}[ .-]*\d{4})(?!\w)"
)
PERSONAL_MARKERS = ("my name is", "my address is", "nama saya", "alamat rumah saya", "nama aku nya")


def clean_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    return "".join(char for char in normalized if unicodedata.category(char) != "Cf")


def phrase_text(text: str) -> str:
    word_text = re.sub(r"[\W_]+", " ", clean_text(text).casefold(), flags=re.UNICODE)
    return f" {word_text.strip()} "


def redact(text: str) -> str:
    for pattern in (MYKAD, EMAIL, PHONE):
        text = pattern.sub("[redacted]", clean_text(text))
    return text.strip()


def redact_verbatim(text: str) -> str:
    original = text.strip()
    for pattern in (MYKAD, EMAIL, PHONE):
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


def contains_handling_advice(text: str) -> bool:
    normalized = phrase_text(text)
    return any(phrase_text(phrase) in normalized for phrase in CATALOG["handling"])


def unsafe_output_text(text: str) -> bool:
    return contains_handling_advice(text) or contains_personal_marker(text)


def safe_report_text(text: str | None) -> str | None:
    if not text or not unsafe_output_text(text):
        return text
    sentences = re.split(r"(?<=[.!?])\s+|[\r\n]+", text)
    preserved = " ".join(part.strip() for part in sentences if part.strip() and not unsafe_output_text(part))
    return preserved if preserved and not unsafe_output_text(preserved) else None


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
