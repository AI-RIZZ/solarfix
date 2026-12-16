"""Fixture dialogue and isolated mock-inference regression checks."""
import json
import uuid
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

import pytest

from solarfix.plan_service import PlannerService, infer
from solarfix.planning import forecast, snapshot

CASES = {key: question for key, question, _ in json.loads(
    Path(__file__).with_name("fixtures").joinpath("planner-dialogue.json").read_text())}
HOUSE = [dict(name=name, qty=qty, watts=watts, hours=hours) for name, qty, watts, hours in
         [("freezer", 1, 100, 24), ("fan", 2, 50, 6), ("tv", 1, 80, 4)]]


def ask(question, rows=None, **state):
    rows = [] if rows is None else deepcopy(rows)
    before = deepcopy(rows)
    status, data = PlannerService().handle(dict(rows=rows, message=question, version=0,
                                               language="en", id=str(uuid.uuid4()), **state))
    assert rows == before
    assert status == 200
    return data


@pytest.mark.parametrize("key,field,expected", [
    ("H2","amount",1120), ("H7","amount",600), ("Ha","amount",960), ("Hb","amount",1880),
    ("Hc","amount",960), ("Hd","delta",300), ("H6","left",820), ("He","left",1280),
    ("Hf","left",800), ("Hg","minutes",672), ("Hh","minutes",1344),
    ("E7","name","tv"), ("G9","minutes",510), ("F5","excess",4),
    ("M6","delta",60), ("M7","delta",320), ("M9","left",0),
    ("D2","code","quantity_question"), ("D8","code","duration"), ("D9","code","quantity_question"),
    ("I14","code","rating_question"), ("I8","code","quantity_limit")])
def test_reference_dialogue(key, field, expected):
    result = ask(CASES[key], HOUSE if key.startswith("H") else [])["result"]
    assert result[field] == expected
    if key in ("H2","H7","Ha","Hb","Hc","E7","F5"):
        assert "proposal" not in result
    if key == "F5":
        assert result["requested"] == 1700 and result["alternative"] == 6
    if key == "H6":
        assert result["proposal"][1] == {**HOUSE[1], "qty":3}
    if key == "Hf":
        assert result["proposal"][:3] == HOUSE


def test_pending_edits_and_reservation():
    state = {}
    for index, cost in enumerate([720,800,640,160],1):
        response = ask(CASES[f"C2.{index}"], **state)
        assert response["result"]["delta"] == cost
        state = {"context":response["context"]}
    state["context"]["reserve"] = 500
    assert ask("Make TV 3 hours.", **state)["result"]["left"] == 2260


def test_history_recomputes_current_balance():
    first = ask("How long can I use five fans?")["context"]
    second = ask("What about two irons?",context=first)
    assert second["result"]["minutes"] == 90
    history = [first, second["context"]]
    assert ask("Go back to the first scenario.",history=history)["result"]["minutes"] == 720
    assert ask("Go back to the first scenario.",history=[])["result"]["code"] == "recall"
    assert ask("Go back to the first scenario.",HOUSE[:1],history=history)["result"]["minutes"] == 489


@pytest.mark.parametrize("fallback", [False, True])
def test_mock_gateway_and_native_rating_evidence(fallback):
    steps = [dict(name="fan", action="use", watts=120), dict(name="tv", action="use", watts=60)]
    intent = dict(kind="plan", steps=steps)
    gateway, native = Mock(), Mock()
    gateway.converse.return_value = {"output":{"message":{"content":[{"text":json.dumps(intent)}]}}}
    if fallback:
        gateway.converse.side_effect = TimeoutError()
    native.converse.return_value = {"stopReason":"tool_use","output":{"message":{"content":[
        {"toolUse":{"name":"interpret_plan","input":intent}}]}}}
    response = infer("My fan is 60 W and my TV is 120 W.",None,snapshot([],0),gateway=gateway,bedrock=native)
    assert response["kind"] == "rating_question"
    assert native.converse.call_count == int(fallback)


def test_average_requires_evidence_and_retains_basis():
    from solarfix.plan_service import _accept
    avg = dict(kind="plan", steps=[dict(name="fridge",action="use",hours=24,watts=32,power_basis="average")])
    assert _accept(deepcopy(avg),"My fridge is 32 W",None)["kind"] == "rating_question"
    assert _accept(deepcopy(avg),"My fridge averages 32 W",None) == avg
    assert _accept(deepcopy(avg),"Same fridge again",avg) == avg
    assert forecast([],avg)["delta"] == 768


def test_explicit_frequency_and_zero_duration():
    assert ask("A 0.06 kW fan for 15 minutes 4 times each day.")["result"]["delta"] == 60
    assert ask("Fan for zero hours.")["result"]["delta"] == 0
    assert ask("Change my existing two fans to three, same hours.",HOUSE+[HOUSE[1]])["result"]["code"] == "which"
