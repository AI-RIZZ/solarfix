import base64
import binascii
import hashlib
import hmac
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from solarfix.contracts import decode_json, encode_json, read_json

SYSTEM = read_json('config/system_defaults.json')
WEEKDAYS = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')


def past_sun(now, area, solar):
    dates = [now.date() - timedelta(days=offset) for offset in (3, 2, 1)]
    if any(day.isoformat() not in solar for day in dates):
        return None
    days = [
        {'date': day.isoformat(), 'weekday': WEEKDAYS[day.weekday()],
         'sun_hours': solar[day.isoformat()].quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}
        for day in dates
    ]
    return {'source': 'Open-Meteo', 'area_label': area, 'days': days,
            'normal_sun_hours': SYSTEM['normal_sun_hours'],
            'low_days': sum(day['sun_hours'] < SYSTEM['low_sun_threshold_hours'] for day in days)}


def sign_weather(evidence, expiry, key):
    payload = base64.urlsafe_b64encode(encode_json({'expires_at': int(expiry), 'sun': evidence})).decode('ascii')
    signature = hmac.new(key, b'solarfix-weather:' + payload.encode('ascii'), hashlib.sha256).hexdigest()
    return f'{payload}.{signature}'


def read_weather(token, key, now):
    if not isinstance(token, str) or not key or len(token) > 2048:
        return None
    try:
        payload, signature = token.split('.', 1)
        expected = hmac.new(key, b'solarfix-weather:' + payload.encode('ascii'), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            return None
        record = decode_json(base64.urlsafe_b64decode(payload))
        return record['sun'] if record['expires_at'] > now else None
    except (ValueError, TypeError, KeyError, binascii.Error):
        return None


def weather_line(evidence):
    days = ', '.join(f"{day['weekday']} {day['sun_hours']:.1f}" for day in evidence['days'])
    return (f"Estimated sun (Open-Meteo), last 3 days: {days} h; "
            f"normal {evidence['normal_sun_hours']:.1f} h; {evidence['low_days']} low days.")
