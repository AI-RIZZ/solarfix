from decimal import Decimal

import pytest

from solarfix.contracts import read_json
from solarfix.energy import calculate_energy


@pytest.mark.parametrize('fixture', read_json('tests/fixtures/energy-parity.json'), ids=lambda item: item['name'])
def test_shared_offline_energy_examples(fixture):
    actual = calculate_energy(fixture['appliances'])
    assert actual['total_wh'] == fixture['total']
    assert actual['percentage'] == (Decimal(str(fixture['percentage'])) if fixture['percentage'] is not None else None)
    assert actual['over_allowance'] == fixture['over']
