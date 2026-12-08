import base64
import binascii
import hashlib
import hmac
import re
from datetime import datetime, timezone
from uuid import UUID

from solarfix.contracts import decode_json, encode_json, read_json
from solarfix.forecast import SARAWAK_TIME
from solarfix.safety import contains_personal_marker, redact

DAY = 86400
RETENTION = 7 * DAY
DISTRICTS = read_json('config/districts.json')
LONGHOUSES = {house['code']: house for house in read_json('config/longhouses.json')}
CATEGORIES = ('night_cutoff', 'allowance_used_up', 'low_sun', 'no_power', 'technician_other', 'danger')
SCOPES = ('single_house', 'whole_longhouse', 'unknown', 'other')
LANGUAGES = ('en', 'ms', 'iba')
CODE = re.compile(r'[A-Za-z0-9-]{3,16}', re.ASCII)
CONTACT_NUMBER = re.compile(r'[0-9-]+', re.ASCII)
CELL = re.compile(r'(-?[0-9]{1,2}\.[0-9]{2})_(-?[0-9]{1,3}\.[0-9]{2})', re.ASCII)
GRANT = re.compile(r'[A-Za-z0-9_-]+\.[a-f0-9]{64}')


def normalize_code(value):
    if not isinstance(value, str) or len(value) > 96:
        return None
    code = re.sub(r' +', '-', value.strip())
    if not CODE.fullmatch(code) or (CONTACT_NUMBER.fullmatch(code) and len(code.replace('-', '')) >= 8):
        return None
    if redact(code) != code or contains_personal_marker(code):
        return None
    return code.upper()


def normalize_cell(value):
    match = CELL.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        return None
    latitude, longitude = map(float, match.groups())
    if abs(latitude) > 90 or abs(longitude) > 180:
        return None
    return f'{latitude or 0:.2f}_{longitude or 0:.2f}'


def selected_areas(value, registry=LONGHOUSES):
    if not isinstance(value, dict):
        return {}
    code, cell = normalize_code(value.get('lh')), normalize_cell(value.get('cell'))
    district = registry.get(code, {}).get('district_id', value.get('district'))
    return {key: selection for key, selection in (
        ('lh', code), ('cell', cell), ('district', district if isinstance(district, str) and district in DISTRICTS else None),
    ) if selection}


def longhouse_key(areas):
    if 'lh' in areas:
        return f"lh#{areas['lh']}"
    if 'cell' in areas:
        return f"cell#{areas['cell']}"
    return None


def edit_distance(left, right):
    matrix = [[0] * (len(right) + 1) for _ in range(len(left) + 1)]
    matrix[0] = list(range(len(right) + 1))
    for row, char in enumerate(left, 1):
        matrix[row][0] = row
        for col, other in enumerate(right, 1):
            matrix[row][col] = min(matrix[row - 1][col] + 1, matrix[row][col - 1] + 1,
                                   matrix[row - 1][col - 1] + (char != other))
            if row > 1 and col > 1 and char == right[col - 2] and other == left[row - 2]:
                matrix[row][col] = min(matrix[row][col], matrix[row - 2][col - 2] + 1)
    return matrix[-1][-1]


def lookup_code(code, registry):
    if code in registry:
        return 'exact', registry[code]
    matches = sorted((edit_distance(code, known), known) for known in registry)
    if not matches or matches[0][0] > 2 or (len(matches) > 1 and matches[0][0] == matches[1][0]):
        return 'unlisted', None
    return 'suggested', registry[matches[0][1]]


def device_id(value):
    try:
        return str(UUID(value)) if isinstance(value, str) and len(value) == 36 else None
    except ValueError:
        return None


def hmac_hex(key, value):
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


class AreaKeys:
    def __init__(self, root):
        self.signing = hmac.digest(root, b'solarfix-area-grants-v1', 'sha256')
        self.device = hmac.digest(root, b'solarfix-area-device-v1', 'sha256')
        self.sort = hmac.digest(root, b'solarfix-area-sort-v1', 'sha256')

    def sign(self, purpose, subject, claims):
        segment = base64.urlsafe_b64encode(encode_json(claims)).decode().rstrip('=')
        return f'{segment}.{hmac_hex(self.signing, f"{purpose}:{subject}:{segment}")}'

    def verify(self, grant, purpose, subject, now):
        if not isinstance(grant, str) or len(grant) > 1200 or not GRANT.fullmatch(grant):
            return None
        segment, mac = grant.split('.')
        if not hmac.compare_digest(mac, hmac_hex(self.signing, f'{purpose}:{subject}:{segment}')):
            return None
        try:
            claims = decode_json(base64.urlsafe_b64decode(segment + '=' * (-len(segment) % 4)))
            return claims if isinstance(claims, dict) and claims.get('exp', 0) > now else None
        except (ValueError, binascii.Error, TypeError):
            return None

    def attach(self, path, payload, result, now, power_pattern=None, scope=None):
        if path not in ('/diagnose', '/chat') or payload.get('offline_replay'):
            return result
        nonce = device_id(payload.get('device_nonce'))
        if not nonce:
            return result
        case = result.get('case_token')
        if path == '/chat':
            pending = self.verify(payload.get('area_pending'), 'pending', f'{nonce}:{case}', now) if case else None
            if not pending:
                return result
            areas, share = pending['areas'], pending['share']
        else:
            selection = payload.get('area')
            areas = selected_areas(selection)
            share = bool(areas and selection.get('share') is True)
        if not areas or (not share and not longhouse_key(areas)):
            return result
        if result['status'] == 'needs_info' and case:
            pending = self.sign('pending', f'{nonce}:{case}', {'areas': areas, 'share': share, 'exp': now + 3600})
            return {**result, 'area_pending': pending}
        category = category_for(result, power_pattern)
        if not category or (not share and (category == 'danger' or not longhouse_key(areas))):
            return result
        claims = {'areas': areas, 'share': share, 'category': category, 'outcome': result['diagnosis']['outcome'],
                  'scope': scope if scope in SCOPES else None, 'language': result['language'],
                  'at': now, 'exp': now + 300}
        return {**result, 'area_grant': self.sign('report', nonce, claims)}


def category_for(result, power_pattern=None):
    diagnosis = result.get('diagnosis')
    if not diagnosis or result['status'] not in ('complete', 'safety'):
        return None
    if result['status'] == 'safety' or diagnosis['reason'] == 'danger_match':
        return 'danger'
    if diagnosis['reason'] in ('allowance_used_up', 'low_sun'):
        return diagnosis['reason']
    if power_pattern in ('night_cutoff', 'no_power') and diagnosis['outcome'] == 'C':
        return power_pattern
    return 'technician_other' if diagnosis['outcome'] == 'C' else None


def utc_iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def day_slot(timestamp):
    local = datetime.fromtimestamp(timestamp, SARAWAK_TIME)
    return utc_iso(local.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def area_event(partition, claims, device, sort_key):
    began = day_slot(claims['at'])
    category = claims['category']
    suffix = hmac_hex(sort_key, f'{partition}:{began}:{category}:{device}')[:32]
    return {'pk': partition, 'sk': f'{began}#{suffix}', 'reported_at': claims['at'], 'category': category,
            'outcome': claims['outcome'], 'danger': category == 'danger', 'device_hash': device,
            'ttl': claims['at'] + RETENTION}


def aggregate(rows, now, seconds):
    homes = set()
    buckets = {category: set() for category in CATEGORIES}
    danger_at = None
    for row in rows:
        reported = int(row['reported_at'])
        if not now - seconds < reported <= now or int(row['ttl']) <= now:
            continue
        device = row['device_hash']
        homes.add(device)
        buckets[row['category']].add(device)
        if row['danger']:
            danger_at = reported if danger_at is None else max(danger_at, reported)
    result = {'status': 'complete' if len(homes) >= 3 else 'below_threshold', 'danger_reported': danger_at is not None}
    if len(homes) >= 3:
        result.update(homes=len(homes), categories={key: len(value) for key, value in buckets.items()})
    if danger_at is not None:
        result['latest_danger_hour'] = utc_iso(danger_at - danger_at % 3600)
    return result
