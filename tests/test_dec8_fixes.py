from datetime import datetime
from decimal import Decimal

import pytest

from evals.run import RecordedProvider, request_for
from solarfix.app import PreviewApp
from solarfix.forecast import ForecastService, SARAWAK_TIME
from solarfix.weather_evidence import past_sun, sign_weather


def fact_reply(appliances=(), **changes):
    return {'step': 'assessment', 'stop_reason': 'end_turn', 'content': {
        'explanation': 'The report describes a cutoff.', 'technician_check': None, 'concerns': [],
        'observations': [], 'components': [], 'parts_or_tools': [], 'appliances': list(appliances),
        'unrelated_photo': False, 'visible_damage': False, 'reported_weather': 'rain',
        'repeated_night_cutoffs': True, 'power_pattern': 'night_cutoff', **changes,
    }}


def appliance(name, qty=1, watts=None, hours=None):
    return {'name': name, 'qty': qty, 'watts': watts, 'hours': hours}


def report(**fields):
    defaults = {'assessment_version': 2, 'location': 'Uma Daro, Sungai Asap, Belaga', 'scope': 'single_house',
                'symptoms': 'Di Sungai Asap, lampu padam pukul 8 malam setiap malam.',
                'weather_usage': 'Hujan lebat. Satu periuk nasi, peti sejuk dan pembesar suara karaoke.'}
    return request_for('rain', **{**defaults, **fields})


def history(*hours):
    day = datetime(2026, 12, 8, 10, tzinfo=SARAWAK_TIME)
    return past_sun(day, 'Belaga', {f'2026-12-0{date}': Decimal(value) for date, value in zip((5, 6, 7), hours)})


def test_place_name_and_allowance_model_facts():
    provider = RecordedProvider([fact_reply([appliance('periuk nasi'), appliance('peti sejuk'),
                                              appliance('pembesar suara karaoke')], allowance_cutoff_reported=True)])
    app = PreviewApp(provider, live=True)
    _, result = app.handle('/diagnose', report(language='ms'))
    assert result['diagnosis']['reason'] == 'allowance_used_up'
    assert [(row['name'], row['wh']) for row in result['energy_check']['rows']] == [('fridge', 768), ('rice cooker', 350), ('speaker', 300)]
    assert result['energy_check']['total_wh'] == 1418


@pytest.mark.parametrize(('symptoms', 'fire'), [
    ('Ada asap dari bilik bateri', True), ('Asap keluar dari inverter di Sungai Asap', True),
    ('Smoke and a burning smell from the battery room', True), ('Sparks from the box', False),
    ('Water in the battery box', False),
])
def test_danger_still_short_circuits_weather_and_model(symptoms, fire):
    provider = RecordedProvider([])
    app = PreviewApp(provider, live=True, weather_lookup=lambda *_: pytest.fail('Danger waited for forecast'))
    _, result = app.handle('/diagnose', report(symptoms=symptoms, location='asap'))
    assert result['diagnosis']['outcome'] == 'C' and result['technician_report']['priority'] == 'high'
    assert result['message_keys'] == ['safety_keep_away', *(['fire_call_999'] if fire else []), 'call_caretaker']
    assert not provider.calls


def test_repeated_cutoffs_with_normal_sun_and_usage():
    provider = RecordedProvider([fact_reply([appliance('LED lights', 4), appliance('fridge')],
                                              reported_weather='sunny')])
    app = PreviewApp(provider, live=True, evidence_key=b'test')
    token = sign_weather(history('4.9', '6.3', '5.1'), app.store.now() + 60, b'test')
    _, result = app.handle('/diagnose', report(symptoms='Lights go off at 8 pm every night.',
                                              weather_usage='Sunny all week. 4 LED lights and a fridge.',
                                              weather_evidence=token))
    assert result['diagnosis']['reason'] == 'battery_not_holding_charge'
    assert result['technician_report']['priority'] == 'normal'
    assert [(row['name'], row.get('qty', 1), row['wh']) for row in result['energy_check']['rows']] == [
        ('fridge', 1, 768), ('led light', 4, 200),
    ]
    copy = result['diagnosis']['explanation'].splitlines()
    assert len(copy) == 3 and '968 Wh' in '\n'.join(copy)
    assert 'tonight_limit_wh' not in result


def test_reported_rain_is_believed_over_the_area_estimate():
    provider = RecordedProvider([fact_reply([appliance('freezer'), appliance('tv'), appliance('rice cooker')])])
    app = PreviewApp(provider, live=True, weather_lookup=lambda _: history('6.1', '5.1', '5.5'))
    _, result = app.handle('/diagnose', report(
        location='Rumah Bada, Batang Ai', symptoms='Lights go off around 9 pm every night. Power comes back by itself in the morning.',
        weather_usage='Rain for 3 days. Freezer, TV and rice cooker used every evening.'))
    assert result['diagnosis']['reason'] == 'low_sun' and result['no_visit']
    assert 'call_caretaker' not in result['message_keys'] and 'after a sunny day' in result['diagnosis']['explanation']
    assert result['weather_drier_than_reported'] and 'tonight_limit_wh' not in result


@pytest.mark.parametrize('hours', [('6.1', '5.1', '5.5'), ('1.1', '0.9', '1.2')])
def test_a_working_system_stays_normal_whatever_the_weather(hours):
    provider = RecordedProvider([fact_reply(normal_operation_reported=True, repeated_night_cutoffs=False, power_pattern='other')])
    app = PreviewApp(provider, live=True, weather_lookup=lambda _: history(*hours))
    _, result = app.handle('/diagnose', report(symptoms='All good, no problem.', weather_usage='Rain for 3 days. Normal use.'))
    assert result['diagnosis']['outcome'] == 'A'


def test_fallback_asks_about_incomplete_usage_before_weather_verdict():
    called = []
    def get_history(district):
        called.append(district)
        return history('4.9', '6.3', '5.1')
    app = PreviewApp(RecordedProvider([fact_reply(reported_weather='not_stated')]), live=True, weather_lookup=get_history)
    _, result = app.handle('/diagnose', report(weather_usage='Normal use.', weather_evidence='invalid'))
    assert called and result['status'] == 'needs_info'
    assert result['questions'] == [{'id': 'appliances', 'text': 'Which appliances do you use in the evening, and for how long?'}]


def test_two_low_days_produce_limit_and_known_subtotal():
    app = PreviewApp(RecordedProvider([fact_reply([appliance('fridge'), appliance('blender')])]), live=True,
                     weather_lookup=lambda _: history('1.1', '0.9', '4.7'))
    _, result = app.handle('/diagnose', report(weather_usage='Heavy rain. A fridge and a blender.'))
    assert result['diagnosis']['reason'] == 'low_sun' and 0 < result['tonight_limit_wh'] < 3000
    assert result['energy_check']['known_total_wh'] == 768 and result['energy_check']['total_wh'] is None


def test_weather_timeout_keeps_existing_no_history_path():
    def timeout(_):
        raise TimeoutError
    forecast = ForecastService(fetch=timeout)
    app = PreviewApp(RecordedProvider([fact_reply([appliance('fridge')])]), live=True, weather_lookup=forecast.diagnosis_history)
    _, result = app.handle('/diagnose', report())
    assert result['diagnosis']['reason'] == 'low_sun' and not result.get('past_sun')


def test_assessment_drops_invalid_and_ungrounded_evidence_without_losing_the_result():
    symptoms = 'Lights go off at 8 pm every night.'
    usage = 'Heavy rain. A fridge.'
    evidence = [{'label': 'Outcome B', 'text': symptoms},
                {'label': 'Invented', 'text': 'The battery failed.'},
                {'label': 'Too long', 'text': 'rain ' * 21},
                {'label': 'Timing', 'text': symptoms},
                {'label': 'Reported weather', 'text': 'Heavy rain.'}]
    app = PreviewApp(RecordedProvider([fact_reply([appliance('fridge')], evidence=evidence)]), live=True)
    code, response = app.handle('/diagnose', report(symptoms=symptoms, weather_usage=usage))
    assert code == 200
    assert response['diagnosis']['evidence'] == evidence[3:]


def test_unchanged_video_demos_use_example_weather_and_never_share():
    from solarfix.around_me import AreaKeys

    provider = RecordedProvider([])
    app = PreviewApp(provider, live=True, area_keys=AreaKeys(b'test'),
                     weather_lookup=lambda *_: pytest.fail('Demo requested live weather'))
    for scenario, demo_id in [('rain', 'rainy_days'), ('sparks', 'sparks')]:
        body = request_for(scenario, assessment_version=2, demo_id=demo_id, area={'district': 'Ds528', 'share': True})
        status, response = app.handle('/diagnose', body)
        assert status == 200 and response['demo_id'] == demo_id
        assert 'area_grant' not in response and 'area_pending' not in response
        if scenario == 'rain':
            assert response['diagnosis']['reason'] == 'low_sun'
            assert response['past_sun']['source'] == 'example' and response['past_sun']['low_days'] == 3
            assert response['energy_check']['total_wh'] == 1630
            assert response['report_district'] == 'Ds514'
        else:
            assert response['status'] == 'safety'
            assert 'fire_call_999' in response['message_keys']
    assert not provider.calls


@pytest.mark.parametrize('demo_id', ['rainy_days', 'unknown-demo'])
def test_edited_or_unknown_demos_resolve_the_report_district_and_use_live_weather(demo_id):
    checked = []
    provider = RecordedProvider([fact_reply([appliance('fridge')])])
    app = PreviewApp(provider, live=True, weather_lookup=lambda district: checked.append(district))
    body = report(location='Rh Sambau, Engkari, Lubok Antu', demo_id=demo_id, area={'district': 'Ds528', 'share': False})
    status, response = app.handle('/diagnose', body)
    assert status == 200 and checked == ['Ds514']
    assert response['report_district'] == 'Ds514' and 'demo_id' not in response
