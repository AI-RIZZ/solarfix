import hashlib
import hmac
import secrets
import time
from collections import deque
from contextlib import contextmanager
from decimal import Decimal

from botocore.exceptions import BotoCoreError, ClientError

from solarfix.app import Unavailable
from solarfix.contracts import decode_json, encode_json
from solarfix.store import DAY, Case, CaseConflict

DAILY_DIAGNOSIS_LIMIT = 0


class DynamoCaseStore:
    def __init__(self, table, counter_key: bytes, clock=time.time):
        self.table = table
        self.counter_key = counter_key
        self.clock = clock

    def now(self) -> int:
        return int(self.clock())

    def allow_diagnosis(self, nonce: str) -> bool:
        if not DAILY_DIAGNOSIS_LIMIT:
            return True
        day = self.now() // DAY
        digest = hmac.new(self.counter_key, f"{day}:{nonce.lower()}".encode(), "sha256").hexdigest()
        try:
            self.table.update_item(
                Key={"pk": f"limit#{digest}"},
                UpdateExpression="SET expires_at = :expiry ADD diagnosis_count :one",
                ConditionExpression="attribute_not_exists(diagnosis_count) OR diagnosis_count < :limit",
                ExpressionAttributeValues={":expiry": (day + 1) * DAY, ":one": 1, ":limit": DAILY_DIAGNOSIS_LIMIT},
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise Unavailable from None
        except BotoCoreError:
            raise Unavailable from None
        return True

    def create(self, case: Case, token: str | None = None) -> str:
        if token is None:
            token = secrets.token_urlsafe(32)
            self._put(_case_key(token), case, version=0, condition='attribute_not_exists(pk)')
            return token
        try:
            self._put(_case_key(token), case, version=0, condition="attribute_not_exists(pk) OR expires_at <= :now",
                      values={":now": self.now()})
        except CaseConflict:
            pass
        return token

    def claim(self, key: str) -> tuple[str, dict | None]:
        now = self.now()
        try:
            self.table.put_item(
                Item={'pk': key, 'expires_at': now + 2 * DAY, 'claimed_until': now + 30},
                ConditionExpression=('attribute_not_exists(pk) OR expires_at <= :now OR '
                                     '(attribute_not_exists(result_json) AND claimed_until <= :now)'),
                ExpressionAttributeValues={':now': now},
            )
            return 'claimed', None
        except ClientError as exc:
            if exc.response['Error']['Code'] != 'ConditionalCheckFailedException':
                raise Unavailable from None
        except BotoCoreError:
            raise Unavailable from None
        try:
            receipt = self.table.get_item(Key={'pk': key}, ConsistentRead=True).get('Item', {})
        except (BotoCoreError, ClientError):
            raise Unavailable from None
        if 'result_json' not in receipt:
            return 'busy', None
        if receipt['expires_at'] - DAY <= now:
            return 'expired', None
        return 'replay', decode_json(receipt['result_json'])

    def finish(self, key: str, result: dict | None) -> None:
        try:
            update = {'UpdateExpression': 'SET claimed_until = :finished',
                      'ExpressionAttributeValues': {':finished': 0}}
            if result is not None:
                update['UpdateExpression'] += ', result_json = :result'
                update['ExpressionAttributeValues'][':result'] = encode_json(result).decode('utf-8')
            self.table.update_item(Key={'pk': key}, **update)
        except (BotoCoreError, ClientError):
            raise Unavailable from None

    @contextmanager
    def edit(self, token: str):
        key = _case_key(token)
        try:
            item = self.table.get_item(Key={"pk": key}, ConsistentRead=True).get("Item")
        except (BotoCoreError, ClientError):
            raise Unavailable from None
        if item is None or item["expires_at"] <= self.now():
            yield None
            return
        appliances = [row.copy() for row in item["appliances"]]
        for row in appliances:
            if "qty" in row:
                row["qty"] = _restore_integer(row["qty"])
        weather = item.get("weather")
        if weather and "forecast_limit_wh" in weather:
            weather = {**weather, "forecast_limit_wh": _restore_integer(weather["forecast_limit_wh"])}
        case = Case(
            scenario=item["scenario"], outcome=item["outcome"], reason=item["reason"],
            concerns=item["concerns"].copy(), appliances=appliances,
            expires_at=int(item["expires_at"]), turns=deque(item["turns"], maxlen=6),
            request_ids=deque(item["request_ids"], maxlen=64),
            facts=item.get('facts', {}), questions=item.get('questions', []), rounds=int(item.get('rounds', 0)),
            answers=item.get('answers', {}), weather=weather, observations=item.get('observations', []),
            components=item.get('components', []), priority=item.get('priority', 'normal'),
            demo_id=item.get('demo_id'), report_district=item.get('report_district'),
            photo_notice=item.get('photo_notice'),
        )
        yield case
        version = item["version"]
        if _item(key, case, version) != item:
            self._put(
                key, case, version=version + 1,
                condition="#version = :version AND expires_at > :now",
                values={":version": version, ":now": self.now()},
            )

    def _put(self, key, case, version, condition, values=None):
        options = {"ExpressionAttributeValues": values} if values is not None else {}
        if "#version" in condition:
            options["ExpressionAttributeNames"] = {"#version": "version"}
        try:
            self.table.put_item(Item=_item(key, case, version), ConditionExpression=condition, **options)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise CaseConflict from None
            raise Unavailable from None
        except BotoCoreError:
            raise Unavailable from None


def _restore_integer(value):
    # Boto3 reads all DynamoDB numbers as Decimal, including JSON integer fields.
    if isinstance(value, Decimal) and value.is_finite() and value == value.to_integral_value():
        return int(value)
    return value


def _case_key(token: str) -> str:
    return f"case#{hashlib.sha256(token.encode()).hexdigest()}"


def _item(key, case, version):
    return {
        "pk": key, "version": version, "expires_at": case.expires_at,
        "scenario": case.scenario, "outcome": case.outcome, "reason": case.reason,
        "concerns": case.concerns, "appliances": case.appliances,
        "turns": list(case.turns), "request_ids": list(case.request_ids),
        'facts': case.facts, 'questions': case.questions, 'rounds': case.rounds, 'answers': case.answers,
        'weather': case.weather, 'observations': case.observations, 'components': case.components, 'priority': case.priority,
        **({'demo_id': case.demo_id} if case.demo_id else {}),
        **({'report_district': case.report_district} if case.report_district else {}),
        **({'photo_notice': case.photo_notice} if case.photo_notice else {}),
    }
