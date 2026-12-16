import json
import os
from decimal import Decimal
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(os.environ.get("LAMBDA_TASK_ROOT") or Path(__file__).resolve().parents[2])
MAX_PHOTOS = 5
# Five photos of up to 200 KB each from the web app, base64-encoded, plus the report text.
MAX_BODY = 1600 * 1024
MAX_PHOTO_BYTES = 512 * 1024



def payload_photos(payload) -> list:
    """The photos in a request: the list sent since multi-photo reports, or the older single photo
    that reports queued offline before then still carry."""
    if payload.get('photos'):
        return list(payload['photos'])[:MAX_PHOTOS]
    return [payload['photo']] if payload.get('photo') else []


def read_json(relative: str):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"), parse_float=Decimal)


SCHEMA = read_json("schemas/contracts.json")
_assessment = SCHEMA['$defs']['AssessmentModel']
ASSESSMENT_DECISION_FIELDS = {'outcome', 'reason', 'questions'}
_omitted_fact_fields = ASSESSMENT_DECISION_FIELDS | {'explanation'}
_fact_properties = {key: value for key, value in _assessment['properties'].items() if key not in _omitted_fact_fields}
_appliance = SCHEMA['$defs']['Appliance']
_fact_properties['appliances'] = {
    **_fact_properties['appliances'],
    'items': {**_appliance, 'properties': {key: value for key, value in _appliance['properties'].items() if key != 'estimated'}},
}
SCHEMA['$defs']['AssessmentFacts'] = {
    **_assessment,
    'properties': _fact_properties,
    'required': [key for key in _assessment['required'] if key not in _omitted_fact_fields] + ['reported_weather'],
}
VALIDATORS = {
    name: Draft202012Validator({**SCHEMA, "$ref": f"#/$defs/{name}"}, format_checker=FormatChecker())
    for name in SCHEMA["$defs"]
}


def validate(name: str, data):
    VALIDATORS[name].validate(data)
    return data


def decode_json(data: bytes | str):
    def reject_constant(_value):
        raise ValueError("Non-finite JSON number")

    if isinstance(data, bytes):
        data = data.decode("utf-8")
    return json.loads(data, parse_float=Decimal, parse_constant=reject_constant)


def encode_json(data) -> bytes:
    def encode_decimal(value):
        if isinstance(value, Decimal):
            return float(value)
        raise TypeError(f"Unsupported JSON type {type(value).__name__}")

    return json.dumps(data, ensure_ascii=False, allow_nan=False, default=encode_decimal).encode("utf-8")
