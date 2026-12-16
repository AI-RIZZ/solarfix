import logging
import os
import re
import secrets
import time
from functools import cache
from ipaddress import ip_address

from botocore.config import Config
from botocore.exceptions import ClientError
from jsonschema.exceptions import ValidationError

from solarfix.app import Unavailable
from solarfix.around_me import (DAY, LONGHOUSES, RETENTION, AreaKeys, aggregate, area_event, day_slot, device_id,
                                hmac_hex, longhouse_key, lookup_code, normalize_code, selected_areas)
from solarfix.assessment import friendly_copy
from solarfix.contracts import decode_json, validate
from solarfix.lambda_handler import _assessment_client, _aws_session, _bedrock_client, _reply
from solarfix.safety import contains_personal_marker, scrub_output, unsafe_output_text

log = logging.getLogger('solarfix.area')
log.setLevel(logging.INFO)

CATEGORY_TEXT = {
    'night_cutoff': 'night cut-offs', 'allowance_used_up': 'reaching the daily energy allowance',
    'low_sun': 'power running low after little sun', 'no_power': 'no power',
    'technician_other': 'a power problem needing a technician',
}


def viewer_ip(header):
    address, _, port = header.rpartition(':')
    if not re.fullmatch(r'[0-9]{1,5}', port) or not 0 < int(port) <= 65535 or '%' in address:
        return None
    try:
        ip = ip_address(address.removeprefix('[').removesuffix(']'))
        return str(getattr(ip, 'ipv4_mapped', None) or ip)
    except ValueError:
        return None


class ViewerThrottle:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.key = secrets.token_bytes(32)
        self.window = None
        self.counts = {}

    def retry_after(self, address):
        now = int(self.clock())
        window, age = divmod(now, 300)
        if self.window != window:
            self.window = window
            self.counts.clear()
        fingerprint = hmac_hex(self.key, address or 'missing-viewer-address')
        count = self.counts.get(fingerprint, 0)
        if count >= 60:
            return 300 - age
        self.counts[fingerprint] = count + 1
        return 0


viewer_throttle = ViewerThrottle()


class AreaStore:
    def __init__(self, table):
        self.table = table

    def add(self, event):
        try:
            self.table.put_item(Item=event, ConditionExpression='attribute_not_exists(pk)')
        except ClientError as error:
            if error.response['Error']['Code'] != 'ConditionalCheckFailedException':
                raise

    def read(self, partition, earliest):
        query = {
            'KeyConditionExpression': 'pk = :partition AND sk >= :begin',
            'ExpressionAttributeValues': {':partition': partition, ':begin': day_slot(earliest)},
            'ConsistentRead': True,
            'Limit': 1000,
        }
        rows = []
        for _ in range(8):
            result = self.table.query(**query)
            rows.extend(result['Items'])
            if not result.get('LastEvaluatedKey'):
                return rows
            query['ExclusiveStartKey'] = result['LastEvaluatedKey']
        raise Unavailable

    def cells(self, earliest):
        """Every recent report filed under a GPS cell, for the area map."""
        scan = {
            'FilterExpression': 'begins_with(pk, :cell) AND reported_at > :earliest',
            'ExpressionAttributeValues': {':cell': 'cell#', ':earliest': earliest},
            'ProjectionExpression': 'pk, reported_at, category, danger, device_hash, #ttl',
            'ExpressionAttributeNames': {'#ttl': 'ttl'},
        }
        rows = []
        for _ in range(8):
            result = self.table.scan(**scan)
            rows.extend(result['Items'])
            if not result.get('LastEvaluatedKey'):
                return rows
            scan['ExclusiveStartKey'] = result['LastEvaluatedKey']
        raise Unavailable


class AreaService:
    def __init__(self, keys, store, registry=LONGHOUSES, clock=time.time):
        self.keys = keys
        self.store = store
        self.registry = registry
        self.clock = clock

    def summary(self, selectors):
        areas = selected_areas(selectors, self.registry)
        now = int(self.clock())
        expires = [now + 300]
        summary = {}
        for label, partition in (
            ('longhouse', longhouse_key(areas)),
            ('district', f"district#{areas['district']}" if 'district' in areas else None),
        ):
            if not partition:
                summary[label] = None
                continue
            rows = self.store.read(partition, now - RETENTION)
            summary[label] = {'last_24h': aggregate(rows, now, DAY), 'last_7d': aggregate(rows, now, RETENTION)}
            for row in rows:
                timestamp = int(row['reported_at'])
                expires.extend(min(timestamp + window, int(row['ttl'])) for window in (DAY, RETENTION)
                               if now - window < timestamp <= now and int(row['ttl']) > now)
        return summary, max(0, min(expires) - int(self.clock()))

    def area_map(self):
        """Report counts for every GPS cell where at least three homes reported in the last 7 days.

        A cell is 0.01 degrees, about 1.1 km across, so each area is drawn as a circle around the cell
        centre that just covers the cell (the browser rounds GPS to the nearest 0.01 degrees, so the cell
        value is its centre). Cells below the three-home threshold are left out entirely,
        danger flag included, so the map never points at one household."""
        now = int(self.clock())
        partitions = {}
        for row in self.store.cells(now - RETENTION):
            partitions.setdefault(row['pk'], []).append(row)
        areas = []
        for partition, rows in sorted(partitions.items()):
            week = aggregate(rows, now, RETENTION)
            if week['status'] != 'complete':
                continue
            latitude, longitude = map(float, partition.removeprefix('cell#').split('_'))
            day = aggregate(rows, now, DAY)
            areas.append({'lat': latitude, 'lon': longitude, 'radius_m': 800,
                          'last_7d': week, 'last_24h': day if day['status'] == 'complete' else None})
        return {'areas': areas}

    def find_code(self, payload):
        code = normalize_code(payload.get('code'))
        if not code:
            return 400, {'status': 'invalid_code'}
        state, match = lookup_code(code, self.registry)
        if match is None:
            return 200, {'status': state}
        details = {'name': match['name'], 'district': match['district_id']}
        if state == 'exact':
            return 200, {'status': state, **details}
        now = int(self.clock())
        subject = f"{code}:{match['code']}"
        if 'proof' not in payload:
            return 200, {'status': state, **details, 'proof': self.keys.sign('code', subject, {'exp': now + 300})}
        if not self.keys.verify(payload['proof'], 'code', subject, now):
            return 400, {'status': 'invalid_code'}
        return 200, {'status': 'exact', 'code': match['code'], **details}

    def report(self, payload, explain):
        nonce = device_id(payload.get('device_nonce'))
        now = int(self.clock())
        claim = self.keys.verify(payload.get('grant'), 'report', nonce, now) if nonce else None
        if not claim:
            return 400, {'status': 'invalid_grant'}
        areas = claim['areas']
        device = hmac_hex(self.keys.device, nonce)
        if claim['share'] and payload.get('share') is True:
            for kind, value in areas.items():
                self.store.add(area_event(f'{kind}#{value}', claim, device, self.keys.sort))
        category = claim['category']
        partition = longhouse_key(areas)
        if not partition or category not in CATEGORY_TEXT or payload.get('explain') is not True:
            return 200, {'status': 'complete'}
        neighbours = {
            row['device_hash'] for row in self.store.read(partition, now - DAY)
            if row['category'] == category and row['device_hash'] != device
            and now - DAY < int(row['reported_at']) <= now and int(row['ttl']) > now
        }
        if len(neighbours) < 3:
            return 200, {'status': 'complete'}
        place = 'this longhouse' if 'lh' in areas else 'the area around this phone'
        sentence = f'{len(neighbours)} other homes in {place} reported {CATEGORY_TEXT[category]} in the last 24 hours.'
        try:
            addendum = safe_addendum(explain(sentence, claim['language'], claim['scope']))
        except Exception:
            # The report is already counted; the extra sentence is optional.
            log.warning('event=area_explain_failed')
            addendum = ''
        return 200, {'status': 'complete', **({'explanation_addendum': addendum} if addendum else {})}


def safe_addendum(reply):
    if not reply or reply.stop_reason != 'end_turn':
        log.warning('event=area_addendum_rejected reason=stop')
        return ''
    try:
        text = validate('AreaExplanation', scrub_output(reply.content))['explanation_addendum']
    except (ValidationError, ValueError, TypeError, KeyError):
        log.warning('event=area_addendum_rejected reason=schema')
        return ''
    if unsafe_output_text(text) or contains_personal_marker(text) or '[redacted]' in text or re.search(r'[.!?][”\"]?\s+\S', text):
        log.warning('event=area_addendum_rejected reason=unsafe_or_several_sentences')
        return ''
    # This one sentence may run to 50 words; everything else keeps the 20-word rule.
    checked = friendly_copy(text, '', sentence_words=51)
    if not checked:
        log.warning('event=area_addendum_rejected reason=wording words=%d', len(text.split()))
    return checked


@cache
def _service():
    dynamo = _aws_session().resource('dynamodb', config=Config(connect_timeout=1, read_timeout=1,
                                                               retries={'total_max_attempts': 1}))
    return AreaService(AreaKeys(os.environ['SOLARFIX_AREA_KEY'].encode()),
                       AreaStore(dynamo.Table(os.environ['SOLARFIX_AREA_TABLE'])))


def _explain(context, sentence, language, scope):
    from solarfix.bedrock import BedrockProvider

    model = os.environ['SOLARFIX_PRIMARY_MODEL']
    provider = BedrockProvider(_assessment_client(_bedrock_client(), context), model, model,
                               lambda: context.get_remaining_time_in_millis() / 1000)
    return provider.reply('area_context', scenario='live', language=language, attempt=0,
                          neighbour_context=sentence, scope=scope)


def handler(event, context):
    route = event.get('resource')
    expected = {'/area': 'GET', '/area/map': 'GET', '/area/report': 'POST', '/longhouse-code': 'POST'}.get(route)
    if not expected or event.get('httpMethod') != expected:
        return _reply(404, {'status': 'unavailable'})
    headers = {name.lower(): value for name, value in (event.get('headers') or {}).items()}
    retry_after = viewer_throttle.retry_after(viewer_ip(headers.get('cloudfront-viewer-address') or ''))
    if retry_after:
        reply = _reply(429, {'status': 'rate_limited'})
        reply['headers']['Retry-After'] = str(retry_after)
        return reply
    try:
        if route == '/area':
            selectors = event.get('queryStringParameters') or {}
            summary, _ = _service().summary(selectors)
            return _reply(200, summary)
        if route == '/area/map':
            return _reply(200, _service().area_map())
        raw = event.get('body')
        if (not isinstance(raw, str) or len(raw) > 1800 or event.get('isBase64Encoded')
                or headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/json'):
            return _reply(400, {'status': 'invalid_request'})
        try:
            payload = decode_json(raw)
        except (ValueError, RecursionError):
            return _reply(400, {'status': 'invalid_request'})
        if not isinstance(payload, dict):
            return _reply(400, {'status': 'invalid_request'})
        if route == '/longhouse-code':
            return _reply(*_service().find_code(payload))
        return _reply(*_service().report(payload, lambda *args: _explain(context, *args)))
    except Exception:
        log.warning('route=%s event=area_unavailable', route)
        return _reply(503, {'status': 'unavailable'})
