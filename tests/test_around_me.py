from datetime import datetime, timezone
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError

from evals.run import RecordedProvider, request_for
from solarfix import area_lambda
from solarfix.app import PreviewApp
from solarfix.area_lambda import AreaService, AreaStore, ViewerThrottle, viewer_ip
from solarfix.around_me import (DAY, RETENTION, AreaKeys, aggregate, area_event, day_slot, hmac_hex,
                                longhouse_key, lookup_code, normalize_cell, normalize_code, selected_areas)
from solarfix.fixtures import Reply

NOW = int(datetime(2026, 12, 8, 15, 59, 59, tzinfo=timezone.utc).timestamp())
REGISTRY = {key: {'code': key, 'name': name, 'district_id': 'Ds514'}
            for key, name in (('LA-UGAT', 'Synthetic Ugat'), ('ZZZ-LH', 'Synthetic Longhouse'))}


class Events:
    def __init__(self):
        self.events = {}
        self.queries = []

    def add(self, event):
        self.events.setdefault((event['pk'], event['sk']), event)

    def read(self, partition, earliest):
        self.queries.append(partition)
        return [row for row in self.events.values() if row['pk'] == partition and row['reported_at'] >= earliest]


def fixture(**changes):
    value = dict(outcome='C', reason='fault_evidence', explanation='Power cuts out earlier than expected.',
                 technician_check=None, concerns=[], questions=[], observations=[], components=[], parts_or_tools=[],
                 appliances=[], unrelated_photo=False, visible_damage=False, power_pattern='night_cutoff')
    return {'step': 'assessment', 'stop_reason': 'end_turn', 'content': {**value, **changes}}


def make_claim(now=NOW, share=True, category='night_cutoff', **areas):
    return {'at': now, 'exp': now + 300, 'share': share, 'category': category, 'scope': 'single_house',
            'outcome': 'C', 'areas': areas, 'language': 'en'}


def area_report(service, claim, nonce=None, share=True, explain=True):
    nonce = nonce or str(uuid4())
    token = service.keys.sign('report', nonce, claim)
    return {'device_nonce': nonce, 'share': share, 'grant': token, 'explain': explain}


@pytest.mark.parametrize('raw', ['la-ugat ', 'LA UGAT', 'LA-UGAT'])
def test_codes_normalize_without_automatically_merging(raw):
    assert normalize_code(raw) == 'LA-UGAT'
    assert lookup_code('LA-UAGT', REGISTRY) == ('suggested', REGISTRY['LA-UGAT'])
    assert lookup_code('UNLISTED', REGISTRY) == ('unlisted', None)
    assert normalize_code('A/UGAT') is None
    assert normalize_code('012-345-6789') is None
    assert normalize_code('010101-13-1234') is None
    close = {**REGISTRY, 'LA-UGBT': {'code': 'LA-UGBT', 'name': 'Synthetic one letter apart', 'district_id': 'Ds514'}}
    assert lookup_code('LA-UGAT', close) == ('exact', close['LA-UGAT'])
    assert lookup_code('LA-UGBT', close) == ('exact', close['LA-UGBT'])
    assert lookup_code('LA-UGCT', close) == ('unlisted', None)


def test_suggestion_hides_code_until_confirmed_and_unknown_is_supported():
    service = AreaService(AreaKeys(b'key'), Events(), REGISTRY, lambda: NOW)
    status, suggestion = service.find_code({'code': 'LA-UAGT'})
    assert status == 200 and suggestion['status'] == 'suggested' and 'code' not in suggestion
    assert service.find_code({'code': 'UNLISTED'}) == (200, {'status': 'unlisted'})
    assert service.find_code({'code': 'LA-UAGT', 'proof': suggestion['proof'] + 'bad'})[0] == 400
    assert service.find_code({'code': 'LA-UAGT', 'proof': suggestion['proof']})[1]['code'] == 'LA-UGAT'
    assert normalize_cell('01.20_-0.00') == '1.20_0.00'
    assert normalize_cell('1.234_112.34') is None
    assert normalize_cell('90.01_112.34') is None


def test_consent_storage_and_atomic_day_slot():
    events, keys = Events(), AreaKeys(b'key')
    service = AreaService(keys, events, REGISTRY, lambda: NOW)
    nonce = str(uuid4())
    areas = selected_areas({'lh': 'la ugat ', 'cell': '1.23_111.40', 'district': 'wrong'}, REGISTRY)
    def never_call(*_args):
        pytest.fail('No enrichment expected')
    unshared = area_report(service, make_claim(share=False, **areas), nonce, explain=False)
    assert service.report(unshared, never_call)[0] == 200 and not events.events
    revoked = area_report(service, make_claim(**areas), nonce, share=False, explain=False)
    service.report(revoked, never_call)
    assert not events.events
    request = area_report(service, make_claim(**areas), nonce, explain=False)
    service.report(request, never_call)
    service.report(request, never_call)
    assert {row['pk'] for row in events.events.values()} == {'lh#LA-UGAT', 'cell#1.23_111.40', 'district#Ds514'}
    for row in events.events.values():
        assert set(row) == {'pk', 'sk', 'reported_at', 'category', 'outcome', 'danger', 'device_hash', 'ttl'}
        assert row['ttl'] == NOW + RETENTION and row['reported_at'] == NOW
        assert row['device_hash'] != nonce and len(row['device_hash']) == 64
    assert day_slot(NOW) == '2026-12-07T16:00:00Z'
    assert day_slot(NOW + 1) == '2026-12-08T16:00:00Z'
    assert area_event('lh#LA-UGAT', make_claim(now=NOW - 1), nonce, keys.sort)['sk'] == area_event('lh#LA-UGAT', make_claim(), nonce, keys.sort)['sk']
    assert area_event('lh#LA-UGAT', make_claim(now=NOW + 1), nonce, keys.sort)['sk'] != area_event('lh#LA-UGAT', make_claim(), nonce, keys.sort)['sk']


def test_aggregate_enforces_k_anonymity_and_danger_hour_for_each_partition():
    events, keys = Events(), AreaKeys(b'key')
    service = AreaService(keys, events, REGISTRY, lambda: NOW)
    for device, timestamp, category in [('one', NOW - 180, 'danger'), ('two', NOW - DAY + 19, 'night_cutoff')]:
        events.add(area_event('lh#LA-UGAT', make_claim(timestamp, category=category), device, keys.sort))
    events.add(area_event('cell#1.23_111.40', make_claim(), 'third', keys.sort))
    events.add(area_event('lh#LA-UGAT', make_claim(NOW - RETENTION - 1), 'expired', keys.sort))
    selectors = {'lh': 'LA UGAT', 'cell': '1.23_111.40'}
    data, ttl = service.summary(selectors)
    assert data['longhouse']['last_24h'] == {'status': 'below_threshold', 'danger_reported': True,
                                              'latest_danger_hour': '2026-12-08T15:00:00Z'}
    assert 0 < ttl <= 19 and events.queries == ['lh#LA-UGAT', 'district#Ds514']
    events.add(area_event('lh#LA-UGAT', make_claim(NOW - 1), 'third', keys.sort))
    events.add(area_event('lh#LA-UGAT', make_claim(NOW - DAY - 1), 'third', keys.sort))
    data, _ = service.summary(selectors)
    assert data['longhouse']['last_24h']['homes'] == 3
    assert data['longhouse']['last_7d']['categories']['night_cutoff'] == 2
    assert data['longhouse']['last_7d']['categories']['danger'] == 1
    assert aggregate(list(events.events.values()), NOW, RETENTION)['homes'] == 3
    assert longhouse_key(selected_areas({'cell': '1.00_111.20'})) == 'cell#1.00_111.20'


def test_no_area_and_opt_out_do_not_affect_diagnosis_or_store_a_grant():
    provider = RecordedProvider([fixture(), fixture(), fixture()])
    keys = AreaKeys(b'key')
    app = PreviewApp(provider, live=True, area_keys=keys)
    request = request_for('rain', assessment_version=2, symptoms='The lights go off around 8 pm.')
    request.pop('location')
    status, own = app.handle('/diagnose', request)
    assert status == 200 and own['diagnosis']['outcome'] == 'C' and 'area_grant' not in own
    request.update(request_id=str(uuid4()), area={'lh': ['invalid'], 'share': True})
    assert 'area_grant' not in app.handle('/diagnose', request)[1]
    request.update(request_id=str(uuid4()), area={'lh': 'DEMO-LH1', 'share': False})
    status, own = app.handle('/diagnose', request)
    claim = keys.verify(own['area_grant'], 'report', request['device_nonce'], app.store.now())
    assert status == 200 and claim and not claim['share']
    assert all('area' not in call and 'device_nonce' not in call for call in provider.calls)
    assert 'area_grant' not in app.handle('/diagnose', {**request, 'area': {'lh': 'DEMO-LH2', 'share': True}})[1]


def test_safety_and_clarification_grants_are_separate_from_primary_results():
    provider = RecordedProvider([fixture(questions=['scope'], outcome='B', reason='low_sun'), fixture()])
    keys = AreaKeys(b'key')
    app = PreviewApp(provider, live=True, area_keys=keys)
    sparks = request_for('sparks', assessment_version=2, area={'lh': 'DEMO-LH1', 'share': True})
    status, urgent = app.handle('/diagnose', sparks)
    assert status == 200 and urgent['message_keys'] == ['safety_keep_away', 'fire_call_999', 'call_caretaker']
    assert not provider.calls and keys.verify(urgent['area_grant'], 'report', sparks['device_nonce'], app.store.now())['category'] == 'danger'
    report = request_for('rain', assessment_version=2, scope='unknown', symptoms='Lights sometimes go off', area=sparks['area'])
    _, pending = app.handle('/diagnose', report)
    assert 'area_pending' in pending and 'area_grant' not in pending
    answer = {'request_id': str(uuid4()), 'case_token': pending['case_token'], 'language': 'en', 'device_nonce': report['device_nonce'],
              'area_pending': pending['area_pending'], 'answers': [{'id': 'scope', 'text': 'Only my house'}]}
    _, complete = app.handle('/chat', answer)
    claim = keys.verify(complete['area_grant'], 'report', report['device_nonce'], app.store.now())
    assert claim['category'] == 'night_cutoff' and claim['scope'] == 'single_house'
    assert claim['areas'] == {'lh': 'DEMO-LH1', 'district': 'Ds514'}
    assert 'area_grant' not in app.handle('/chat', answer)[1]


def test_context_excludes_own_reports_and_only_accepts_safe_model_addendum():
    events, keys = Events(), AreaKeys(b'key')
    service = AreaService(keys, events, REGISTRY, lambda: NOW)
    nonce = str(uuid4())
    device = hmac_hex(keys.device, nonce)
    claim = make_claim(lh='LA-UGAT')
    for reporter in (device, 'one', 'two'):
        events.add(area_event('lh#LA-UGAT', claim, reporter, keys.sort))
    events.add(area_event('district#Ds514', claim, 'another district home', keys.sort))
    events.add(area_event('lh#LA-UGAT', make_claim(category='low_sun'), 'different issue', keys.sort))
    seen = []

    def explain(*args):
        seen.append(args)
        return Reply('end_turn', {'explanation_addendum': 'Similar reports suggest a possible shared cause.'})

    payload = area_report(service, claim, nonce)
    assert service.report(payload, explain) == (200, {'status': 'complete'}) and not seen
    events.add(area_event('lh#LA-UGAT', claim, 'three', keys.sort))
    assert service.report(payload, explain)[1]['explanation_addendum'] == 'Similar reports suggest a possible shared cause.'
    assert seen == [('3 other homes in this longhouse reported night cut-offs in the last 24 hours.', 'en', 'single_house')]
    unsafe = Reply('end_turn', {'explanation_addendum': 'Open the battery box to check it.'})
    assert service.report(payload, lambda *_: unsafe) == (200, {'status': 'complete'})
    assert service.report({**payload, 'device_nonce': str(uuid4())}, explain)[0] == 400

    long = ' '.join(['Several'] + ['nearby'] * 40 + ['homes reported this too.'])
    assert service.report(payload, lambda *_: Reply('end_turn', {'explanation_addendum': long}))[1]['explanation_addendum'] == long
    too_long = ' '.join(['Several'] + ['nearby'] * 47 + ['homes reported this too.'])
    assert service.report(payload, lambda *_: Reply('end_turn', {'explanation_addendum': too_long})) == (200, {'status': 'complete'})

    def failing(*_):
        raise TimeoutError
    assert service.report(payload, failing) == (200, {'status': 'complete'})


def test_dynamodb_conditional_failure_and_other_failures_are_distinguished(monkeypatch):
    class Table:
        def put_item(self, **request):
            assert request['ConditionExpression'] == 'attribute_not_exists(pk)'
            raise ClientError({'Error': {'Code': 'ConditionalCheckFailedException'}}, 'PutItem')

    AreaStore(Table()).add({'pk': 'lh#LA-UGAT', 'sk': 'synthetic'})
    keys = AreaKeys(b'key')
    service = AreaService(keys, Events(), REGISTRY, lambda: NOW)
    payload = area_report(service, make_claim(lh='LA-UGAT'))
    def fail(_event):
        raise ClientError({'Error': {'Code': 'InternalServerError'}}, 'PutItem')
    monkeypatch.setattr(service.store, 'add', fail)
    monkeypatch.setattr(area_lambda, '_service', lambda: service)
    from solarfix.contracts import encode_json
    reply = area_lambda.handler({'resource': '/area/report', 'httpMethod': 'POST', 'headers': {'Content-Type': 'application/json'},
                                 'body': encode_json(payload).decode()}, object())
    assert reply['statusCode'] == 503 and reply['headers']['Cache-Control'] == 'no-store'


@pytest.mark.parametrize(('header', 'expected'), [
    ('198.51.100.10:46532', '198.51.100.10'),
    ('2001:0db8::a:46532', '2001:db8::a'),
    ('[2001:db8::a]:1234', '2001:db8::a'),
    ('[::ffff:198.51.100.10]:46532', '198.51.100.10'),
    ('198.51.100.10', None),
    ('198.51.100.10:99999', None),
    ('198.51.100.10:46532, 203.0.113.2:456', None),
])
def test_cloudfront_viewer_ip_ignores_source_port(header, expected):
    assert viewer_ip(header) == expected


def test_uncached_area_requests_are_throttled_without_persisting_viewer_ip(monkeypatch):
    now = [10]
    limiter = ViewerThrottle(lambda: now[0])
    service = AreaService(AreaKeys(b'key'), Events(), REGISTRY, lambda: NOW)
    monkeypatch.setattr(area_lambda, '_service', lambda: service)
    monkeypatch.setattr(area_lambda, 'viewer_throttle', limiter)
    event = {'resource': '/area', 'httpMethod': 'GET', 'queryStringParameters': {'lh': 'LA-UGAT'},
             'headers': {'CloudFront-Viewer-Address': '198.51.100.10:1111'}}
    for _ in range(60):
        response = area_lambda.handler(event, object())
        assert response['statusCode'] == 200 and response['headers']['Cache-Control'] == 'no-store'
    event['headers'] = {'CloudFront-Viewer-Address': '198.51.100.10:2222', 'X-Forwarded-For': '203.0.113.7'}
    throttled = area_lambda.handler(event, object())
    assert throttled['statusCode'] == 429
    assert throttled['headers']['Retry-After'] == '290' and throttled['headers']['Cache-Control'] == 'no-store'
    assert len(service.store.queries) == 120 and not service.store.events
    assert list(limiter.counts.values()) == [60] and '198.51.100.10' not in limiter.counts
    event['headers']['CloudFront-Viewer-Address'] = '203.0.113.7:1234'
    assert area_lambda.handler(event, object())['statusCode'] == 200
    now[0] = 300
    event['headers']['CloudFront-Viewer-Address'] = '198.51.100.10:2222'
    assert area_lambda.handler(event, object())['statusCode'] == 200
    assert list(limiter.counts.values()) == [1]


def test_area_map_lists_only_cells_with_three_homes_and_scans_cells_only(monkeypatch):
    events, keys = Events(), AreaKeys(b'key')
    events.cells = lambda earliest: [row for row in events.events.values()
                                     if row['pk'].startswith('cell#') and row['reported_at'] > earliest]
    service = AreaService(keys, events, REGISTRY, lambda: NOW)
    for device in ('one', 'two', 'three'):
        events.add(area_event('cell#2.01_112.93', make_claim(NOW - 3600, category='low_sun'), device, keys.sort))
    events.add(area_event('cell#2.01_112.93', make_claim(NOW - 2 * DAY, category='danger'), 'four', keys.sort))
    # Two homes, one of them reporting danger: below the threshold, so not even the danger flag is shown.
    for device, category in (('five', 'danger'), ('six', 'no_power')):
        events.add(area_event('cell#1.50_111.90', make_claim(NOW - 60, category=category), device, keys.sort))
    for device in ('seven', 'eight', 'nine'):
        events.add(area_event('lh#LA-UGAT', make_claim(NOW - 60), device, keys.sort))
        events.add(area_event('cell#3.00_113.00', make_claim(NOW - RETENTION - 5), device, keys.sort))
    data = service.area_map()
    assert data == {'areas': [{
        'lat': 2.01, 'lon': 112.93, 'radius_m': 800,
        'last_7d': {'status': 'complete', 'danger_reported': True, 'homes': 4,
                    'categories': {'night_cutoff': 0, 'allowance_used_up': 0, 'low_sun': 3, 'no_power': 0,
                                   'technician_other': 0, 'danger': 1},
                    'latest_danger_hour': '2026-12-06T15:00:00Z'},
        'last_24h': {'status': 'complete', 'danger_reported': False, 'homes': 3,
                     'categories': {'night_cutoff': 0, 'allowance_used_up': 0, 'low_sun': 3, 'no_power': 0,
                                    'technician_other': 0, 'danger': 0}},
    }]}
    monkeypatch.setattr(area_lambda, '_service', lambda: service)
    reply = area_lambda.handler({'resource': '/area/map', 'httpMethod': 'GET', 'headers': {}}, object())
    assert reply['statusCode'] == 200 and '1.5' not in reply['body'] and '"lat":2.01' in reply['body'].replace(' ', '')
    assert area_lambda.handler({'resource': '/area/map', 'httpMethod': 'POST', 'headers': {}}, object())['statusCode'] == 404


def test_area_store_scan_reads_only_cells_and_pages():
    class Table:
        def __init__(self):
            self.calls = []

        def scan(self, **request):
            self.calls.append(request)
            assert request['ExpressionAttributeValues'] == {':cell': 'cell#', ':earliest': 5}
            if len(self.calls) == 1:
                return {'Items': [{'pk': 'cell#1.00_111.00'}], 'LastEvaluatedKey': {'pk': 'x'}}
            return {'Items': [{'pk': 'cell#1.01_111.00'}]}

    table = Table()
    assert [row['pk'] for row in AreaStore(table).cells(5)] == ['cell#1.00_111.00', 'cell#1.01_111.00']
    assert table.calls[1]['ExclusiveStartKey'] == {'pk': 'x'}
