import json

import pytest
from test_assessment_release import RecordedProvider, jpeg, recorded, report, text_facts

from solarfix.app import PreviewApp
from solarfix.bedrock import BedrockProvider
from solarfix.energy import calculate_energy, highest_use_first, ranking_supported


def diagnose(**fields):
    provider = RecordedProvider([recorded('assessment_image', **fields)])
    return PreviewApp(provider, live=True, photo_analysis=True).handle('/diagnose', report(photo=jpeg()))[1]


def test_photo_naming_equipment_is_used_despite_the_unrelated_flag():
    result = diagnose(unrelated_photo=True, visible_damage=False,
                      observations=['Battery with a swollen side and a yellow leak.'], components=['Battery (12V 200Ah)'])
    assert 'photo_unrelated_notice' not in result['message_keys']
    assert result['message_keys'][:2] == ['safety_keep_away', 'call_caretaker']
    assert result['technician_report']['photo']['status'] == 'provided'


@pytest.mark.parametrize('seen', ['Burn marks around a wall socket.', 'Kesan terbakar pada soket.', 'Cecair bocor dari bateri.'])
def test_visible_danger_gives_a_warning_even_if_the_model_forgets_it(seen):
    assert 'safety_keep_away' in diagnose(visible_damage=False, observations=[seen])['message_keys']


def test_visible_flames_always_give_the_fire_message():
    result = diagnose(visible_damage=True, observations=['Flames and smoke from a battery.'])
    assert 'fire_call_999' in result['message_keys']
    result = diagnose(observations=['Bateri dengan api dan asap - ilustrasi, bukan foto sebenar'])
    assert 'fire_call_999' in result['message_keys']


def test_absent_danger_gives_no_warning():
    result = diagnose(observations=['Solar panel with no burn marks, swelling or leaks.'])
    assert 'safety_keep_away' not in result['message_keys']


def test_photo_never_reassures():
    result = diagnose(visible_damage=True, observations=[
        'No visible burn marks, swelling or leaks.', 'Solar panel array on roof, appears intact with no damage.', 'Corroded cable ends.'])
    assert result['technician_report']['photo']['observations'] == ['Solar panel array on roof.', 'Corroded cable ends.']


@pytest.mark.parametrize('seen', ['Corroded copper terminals.', 'Cracks across the panel glass.', 'Bare wires near the box.',
                                  'Solar panels displaced among flood debris.', 'Panel solar tumbang di atas lumpur.'])
def test_corrosion_cracks_and_bare_wires_warn(seen):
    assert 'safety_keep_away' in diagnose(visible_damage=False, observations=[seen])['message_keys']


def test_guessed_cause_is_cut_but_the_damage_stays():
    result = diagnose(visible_damage=True, observations=['Branching cracks across the panel, consistent with lightning'])
    assert result['technician_report']['photo']['observations'] == ['Branching cracks across the panel']


def test_corrosion_is_not_reported_as_water():
    result = diagnose(visible_damage=True, concerns=['water_in_box'], observations=['Blue corrosion on a terminal.'])
    assert result['technician_report']['safety_concerns'] == ['other_risk']


def test_ranking_counts_every_appliance():
    energy = calculate_energy([
        {'name': 'fan', 'qty': 2, 'watts': 50, 'hours': 8}, {'name': 'rice cooker', 'watts': 700, 'hours': 1},
    ])
    assert [row['name'] for row in highest_use_first(energy)] == ['fan', 'rice cooker']
    assert not ranking_supported('The rice cooker used the most energy at 700 watt-hours.', energy)
    assert not ranking_supported('Periuk nasi guna paling banyak tenaga.', energy)
    assert ranking_supported('Your fans used the most, more than the rice cooker.', energy)
    assert ranking_supported('The rice cooker most likely used 700 Wh.', energy)
    assert ranking_supported('The rice cooker used the most.', calculate_energy([]))


def with_separate_calls(said, seen):
    class Client:
        def converse(self, **request):
            with_image = len(request['messages'][0]['content']) == 2
            facts = text_facts(**(seen if with_image else said))
            return {'stopReason': 'end_turn', 'output': {'message': {'content': [{'text': json.dumps(facts)}]}}}

    app = PreviewApp(BedrockProvider(Client(), 'primary', 'fallback', lambda: 24), live=True, photo_analysis=True)
    return app.handle('/diagnose', report(photo=jpeg()))[1]


SOUND_ROOF = dict(observations=['Solar panels on a roof.'], components=['Solar panels'])


def test_photo_of_sound_panels_does_not_make_a_working_system_faulty():
    result = with_separate_calls(dict(normal_operation_reported=True), dict(**SOUND_ROOF, fault_reported=True, parts_or_tools=['Meter']))
    assert result['diagnosis']['outcome'] == 'A' and result['no_visit']
    assert 'call_caretaker' not in result['message_keys']
    assert result['technician_report']['components'] == [] and result['technician_report']['parts_or_tools'] == []
    assert result['technician_report']['photo']['observations'] == ['Solar panels on a roof.']


def test_photo_damage_still_wins_over_a_working_system():
    result = with_separate_calls(dict(normal_operation_reported=True), dict(
        observations=['Cracks across the panel glass.'], components=['Solar panel'], visible_damage=True))
    assert result['status'] == 'safety' and result['technician_report']['components'] == ['Solar panel']


@pytest.mark.parametrize('seen', ['Large black scorch mark on the socket.', 'Kesan hangus pada soket.'])
def test_burn_marks_always_give_the_fire_message_without_inventing_a_smell(seen):
    result = diagnose(visible_damage=True, observations=[seen], concerns=['burning_smell'])
    assert result['message_keys'][:3] == ['safety_keep_away', 'fire_call_999', 'call_caretaker']
    assert result['technician_report']['safety_concerns'] == ['other_risk']
    assert 'fire_call_999' not in diagnose(visible_damage=True, observations=['Corroded battery terminal.'])['message_keys']


def test_photo_text_never_judges_whether_the_photo_fits_the_report():
    from solarfix.assessment import photo_text

    assert photo_text(['Solar panels on the roof.', 'This is not the reported SARES off-grid system equipment.']) == ['Solar panels on the roof.']
