import json
from decimal import Decimal
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]
MAX_BODY = 768 * 1024
MAX_PHOTO_BYTES = 512 * 1024


def read_json(relative: str):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"), parse_float=Decimal)


SCHEMA = read_json("schemas/contracts.json")
VALIDATORS = {
    name: Draft202012Validator({**SCHEMA, "$ref": f"#/$defs/{name}"}, format_checker=FormatChecker())
    for name in SCHEMA["$defs"]
}


def validate(name: str, data):
    VALIDATORS[name].validate(data)
    return data


def encode_json(data) -> bytes:
    def encode_decimal(value):
        if isinstance(value, Decimal):
            return float(value)
        raise TypeError(f"Unsupported JSON type {type(value).__name__}")

    return json.dumps(data, ensure_ascii=False, allow_nan=False, default=encode_decimal).encode("utf-8")
