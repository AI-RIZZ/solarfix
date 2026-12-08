import base64
from io import BytesIO
from uuid import uuid4

from PIL import Image
import pytest

from evals.run import RecordedProvider, request_for
from solarfix.app import PreviewApp
from solarfix.assessment import priority_for
from solarfix.forecast import SARAWAK_TIME
from solarfix.weather_evidence import past_sun, read_weather, sign_weather
from datetime import datetime
from decimal import Decimal


def recorded(step='assessment', **fields):
    values = dict(outcome='B', reason='low_sun', explanation='The batteries may have charged less during the rainy days.',
                  technician_check=None, concerns=[], questions=[], observations=[], components=[], parts_or_tools=[],
                  appliances=[], unrelated_photo=False, visible_damage=False) if step == 'assessment' else {}
    return {'step': step, 'stop_reason': 'end_turn', 'content': {**values, **fields}}


def report(**fields):
    return request_for('rain', assessment_version=2, **fields)


def answers(case, *questions, **fields):
    return {'case_token': case['case_token'], 'request_id': str(uuid4()), 'language': 'en',
            'answers': [{'id': key, 'text': value} for key, value in questions], **fields}


def jpeg():
    data = BytesIO()
    Image.new('RGB', (48, 40), '#bbbbbb').save(data, 'JPEG')
    return {'mime_type': 'image/jpeg', 'data': base64.b64encode(data.getvalue()).decode()}


def test_sunny_nightly_cutoffs_and_verbatim_technician_facts():
    provider = RecordedProvider([recorded(outcome='C', reason='uncertain',
                                          explanation='Insufficient evidence for outcome B.')])
    app = PreviewApp(provider, live=True)
    symptoms = 'Lights  only LAST about 3 hours after dark, even after sunny days.\nThe Fans Stop.'
    _, result = app.handle('/diagnose', report(symptoms=symptoms, location='  Rumah BÁDA  ',
                                               weather_usage='Sunny week. Normal use.'))
    assert result['diagnosis']['outcome'] == 'C'
    assert 'batteries may be wearing out' in result['diagnosis']['explanation']
    assert 'cause_uncertain' not in result['message_keys']
    technician = result['technician_report']
    assert technician['location'] == 'Rumah BÁDA' and technician['symptoms'] == symptoms
    assert technician['priority'] == 'high' and technician['safety_concerns'] == []


@pytest.mark.parametrize(('scope', 'symptoms', 'concerns', 'expected'), [
    ('whole_longhouse', 'No power at all.', [], 'high'),
    ('whole_longhouse', 'Power cuts off every night.', [], 'high'),
    ('single_house', 'Flooded battery room.', [], 'high'),
    ('single_house', 'Storm damage to the frame.', [], 'high'),
    ('single_house', 'Sparks', ['sparks'], 'high'),
    ('single_house', 'Power cuts off every night.', [], 'normal'),
    ('whole_longhouse', 'A brief flicker at noon.', [], 'normal'),
    ('whole_longhouse', 'A storm may arrive tomorrow.', [], 'normal'),
])
def test_deterministic_priority(scope, symptoms, concerns, expected):
    assert priority_for({'scope': scope, 'symptoms': symptoms}, concerns) == expected


def test_foreground_replay_preserves_id_and_creates_one_case():
    provider = RecordedProvider([recorded()])
    app = PreviewApp(provider, live=True)
    request = report(offline_replay=True, slow_network=True)
    del request['location']
    first = app.handle('/diagnose', request)
    second = app.handle('/diagnose', request)
    assert first == second and first[1]['case_token']
    assert len(provider.calls) == len(app.store._cases) == 1


def test_two_question_rounds_and_replayed_answer_are_bounded():
    provider = RecordedProvider([recorded(questions=['scope']), recorded(questions=['timing']),
                                 recorded(questions=['appliances'])])
    app = PreviewApp(provider, live=True)
    _, first = app.handle('/diagnose', report(scope='unknown', symptoms='Power problem', weather_usage='Not sure.'))
    assert first['status'] == 'needs_info' and first['questions'][0]['id'] == 'scope'
    first_answer = answers(first, ('scope', 'Only my house'))
    status, second = app.handle('/chat', first_answer)
    assert status == 200 and second['questions'][0]['id'] == 'timing'
    assert app.handle('/chat', first_answer) == (status, second)
    _, done = app.handle('/chat', answers(first, ('timing', 'About 10 pm')))
    assert done['status'] == 'complete' and 'questions' not in done
    assert app.handle('/chat', answers(first, ('appliances', 'TV')))[0] == 409
    assert len(provider.calls) == 3 and provider.calls[-1]['allowed_questions'] == []


@pytest.mark.parametrize(('fields', 'outcome', 'first_observation'), [
    ({'observations': ['A terminal cover is broken.']}, 'B', 'A terminal cover is broken.'),
    ({'unrelated_photo': True}, 'B', 'Photo does not show the solar equipment'),
    ({'visible_damage': True, 'observations': ['Plastic is melted.']}, 'C', 'Plastic is melted.'),
])
def test_photo_report_without_real_model_calls(fields, outcome, first_observation):
    provider = RecordedProvider([recorded(**fields)])
    app = PreviewApp(provider, live=True, photo_analysis=True)
    _, result = app.handle('/diagnose', report(photo=jpeg()))
    assert result['diagnosis']['outcome'] == outcome
    assert result['technician_report']['photo'] == {'status': 'provided', 'observations': [first_observation]}
    assert provider.calls[0]['image'].startswith(b'\xff\xd8')
    if outcome == 'C':
        assert result['message_keys'][:2] == ['safety_keep_away', 'call_caretaker']


def test_danger_never_calls_the_model_until_photo_check():
    provider = RecordedProvider([recorded('photo_check', observations=['Broken cover.'], components=['Battery cover'])])
    app = PreviewApp(provider, live=True, photo_analysis=True)
    _, result = app.handle('/diagnose', request_for('sparks', assessment_version=2, photo=jpeg()))
    assert result['status'] == 'safety' and provider.calls == []
    assert result['message_keys'] == ['safety_keep_away', 'fire_call_999', 'call_caretaker']
    status, fields = app.handle('/photo-check', {'case_token': result['case_token'], 'request_id': str(uuid4()),
                                                 'language': 'en', 'photo': jpeg()})
    assert status == 200 and fields == {'observations': ['Broken cover.'], 'components': ['Battery cover']}
    assert app.store.get(result['case_token']).outcome == 'C'


def test_disabled_photo_mode_never_sends_bytes_to_model():
    provider = RecordedProvider([recorded()])
    app = PreviewApp(provider, live=True)
    _, result = app.handle('/diagnose', report(photo=jpeg()))
    assert 'photo_review' in result['message_keys']
    assert 'image' not in provider.calls[0]


def test_complete_and_signed_past_sun_data():
    now = datetime(2026, 12, 8, 12, tzinfo=SARAWAK_TIME)
    solar = {'2026-12-05': Decimal('1.12'), '2026-12-06': Decimal('0.9'), '2026-12-07': Decimal('1.27')}
    key = b'test-weather-key'
    history = past_sun(now, 'Lubok Antu', solar)
    assert [day['sun_hours'] for day in history['days']] == [Decimal('1.1'), Decimal('0.9'), Decimal('1.3')]
    assert history['low_days'] == 3
    token = sign_weather(history, now.timestamp() + 60, key)
    provider = RecordedProvider([recorded()])
    app = PreviewApp(provider, live=True, evidence_key=key)
    app.store.clock = lambda: now.timestamp()
    _, result = app.handle('/diagnose', report(weather_evidence=token))
    assert result['past_sun'] == history
    assert provider.calls[0]['estimated_sun'].startswith('Estimated sun (Open-Meteo), last 3 days:')
    assert read_weather(token + 'tampered', key, now.timestamp()) is None
    assert read_weather(token, key, now.timestamp() + 60) is None
    assert past_sun(now, 'Lubok Antu', {}) is None


@pytest.mark.parametrize(('input_weather', 'hours', 'field'), [
    ('Sunny week. Normal use.', '1.2', 'weather_disagreement'),
    ('Rainy week. Normal use.', '4.8', 'weather_drier_than_reported'),
])
def test_weather_disagreement_in_both_directions_keeps_assessment(input_weather, hours, field):
    now = datetime(2026, 12, 8, 12, tzinfo=SARAWAK_TIME)
    history = past_sun(now, 'Lubok Antu', {f'2026-12-0{day}': Decimal(hours) for day in (5, 6, 7)})
    key = b'test-weather-key'
    provider = RecordedProvider([recorded()])
    app = PreviewApp(provider, live=True, evidence_key=key)
    app.store.clock = lambda: now.timestamp()
    _, result = app.handle('/diagnose', report(weather_usage=input_weather,
                                               weather_evidence=sign_weather(history, now.timestamp() + 60, key)))
    assert result[field] is True and result['diagnosis']['outcome'] == 'B'
