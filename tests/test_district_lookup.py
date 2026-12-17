"""Exact district lookup for any SARES longhouse, and the AI district step only when it finds nothing."""
import pytest

from solarfix.app import Unavailable
from solarfix.forecast import DISTRICTS, SARES_VILLAGES, VILLAGE_LIST, ForecastService, PLACE_NAME, match_district


@pytest.mark.parametrize("village", SARES_VILLAGES, ids=lambda village: village["name"])
def test_every_sares_name_as_listed_gives_its_own_district_or_none(village):
    assert match_district(village["name"]) in (village["district_id"], None)


def test_almost_every_sares_name_finds_its_district_and_none_finds_a_wrong_one():
    found = [village for village in SARES_VILLAGES if match_district(village["name"]) == village["district_id"]]
    assert len(SARES_VILLAGES) == 546 and len(found) >= 540


@pytest.mark.parametrize("place, district", [
    ("Rh Pengabang", "Ds528"), ("Rumah Pengabang", "Ds528"), ("Rumah Bada, Batang Ai", "Ds514"), ("Kapit", "Ds528"),
    ("Bkt Mabong", "Ds529"), ("Bukit Mabong", "Ds529"),
    # Only a word in the name is a district: the village list gives the real one, Julau and Telang Usan.
    ("Rh Anthony Bau", "Ds518"), ("Long Miri", "Ds536"),
])
def test_exact_lookup(place, district):
    assert match_district(place) == district


@pytest.mark.parametrize("place", ["my house", "Rh Anthony", "", None, "Kampung Contoh"])
def test_no_exact_match(place):
    assert match_district(place) is None


def test_every_sares_name_passes_the_place_check():
    assert all(PLACE_NAME.fullmatch(" ".join(village["name"].split())) for village in SARES_VILLAGES)


def test_the_village_list_for_the_ai_is_built_once_with_every_village_and_known_codes():
    entries = VILLAGE_LIST.split("; ")
    assert len(entries) == 546 and all(entry.rsplit("=", 1)[1] in DISTRICTS for entry in entries)


class FakeAI:
    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def __call__(self, place, districts, villages):
        self.calls.append((place, villages))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def no_fetch(_):
    pytest.fail("Weather fetched before the resident confirmed a district")


def test_the_ai_runs_only_when_the_exact_lookup_fails():
    ai = FakeAI({"district_ids": ["Ds528"]})
    service = ForecastService(lambda _: [], lambda: __import__("datetime").datetime(2026, 12, 7))
    service.handle({"place": "Rh Pengabang"}, ai)
    service.handle({"place": "Kapit"}, ai)
    assert ai.calls == []
    assert ForecastService(no_fetch).handle({"place": "Rh Pengarang, Sg Bena"}, ai) == (200, {
        "status": "confirm", "districts": [{"district_id": "Ds528", "name": "Kapit"}]})
    place, villages = ai.calls[0]
    assert place == "Rh Pengarang, Sg Bena" and villages == VILLAGE_LIST


def test_codes_not_in_the_list_are_dropped_and_order_is_kept():
    ai = FakeAI({"district_ids": ["Ds529", "Ds999", "Ds528"]})
    assert ForecastService(no_fetch).handle({"place": "Ng Semirah"}, ai)[1]["districts"] == [
        {"district_id": "Ds529", "name": "Bukit Mabong"}, {"district_id": "Ds528", "name": "Kapit"}]


@pytest.mark.parametrize("reply", [{"district_ids": []}, {"district_ids": ["Ds999"]}, {"wrong": 1}, Unavailable(),
                                   TimeoutError(), ValueError("not JSON")])
def test_an_empty_or_failed_reply_gives_no_match(reply):
    assert ForecastService(no_fetch).handle({"place": "my house"}, FakeAI(reply)) == (200, {"status": "no_match"})


def test_private_details_never_reach_the_ai():
    ai = FakeAI({"district_ids": ["Ds528"]})
    assert ForecastService(no_fetch).handle({"place": "Rh Seli 012-345 6789"}, ai)[0] == 400
    assert ai.calls == []
