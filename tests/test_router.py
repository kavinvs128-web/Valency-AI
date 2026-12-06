import json

import pytest

from app.tools import router


class Scripted:
    def __init__(self, reply):
        self.reply = reply

    def generate(self, system, user, schema=None):
        return self.reply


def use(monkeypatch, reply):
    monkeypatch.setattr(router, "get_llm", lambda: Scripted(reply))


@pytest.mark.parametrize("message", ["molar mass of water", "Balance H2 + O2 -> H2O", "oxidation number of Mn in KMnO4",
                                     "which group is iron in", "how many moles are in 36 g"])
def test_calculation_questions_are_noticed(message):
    assert router.might_need_tools(message)


@pytest.mark.parametrize("message", ["What is oxidation?", "why?", "Who won the match yesterday"])
def test_plain_questions_skip_the_router(message):
    assert not router.might_need_tools(message)


def test_follow_up_after_a_calculation():
    assert router.might_need_tools("and the other one?", "molar mass of CO2")


def test_runs_the_chosen_tool(monkeypatch):
    use(monkeypatch, json.dumps({"calls": [{"tool": "mole_conversion", "formula": "H2O", "grams": 36, "moles": 0}]}))
    assert "= 2 mol" in router.calculate("moles in 36 g water", [])[0]


@pytest.mark.parametrize("reply", ["not json", "[]", '{"calls": 5}', '{"calls": [5]}',
                                   '{"calls": [{"tool": "delete_files"}]}', '{"calls": [{"tool": "molar_mass"}]}',
                                   '{"calls": [{"tool": ["molar_mass"]}]}'])
def test_nonsense_from_the_model_runs_nothing(monkeypatch, reply):
    use(monkeypatch, reply)
    assert router.calculate("molar mass of H2O", []) == []


def test_calculator_refusal_is_reported(monkeypatch):
    use(monkeypatch, json.dumps({"calls": [{"tool": "balance_equation", "equation": "H2 -> O2"}]}))
    assert router.calculate("balance H2 -> O2", [])[0].startswith("Could not calculate")


def test_call_limit(monkeypatch):
    calls = [{"tool": "element_info", "element": name} for name in ("H", "He", "Li", "Be", "B")]
    use(monkeypatch, json.dumps({"calls": calls}))
    assert len(router.calculate("atomic number of these 5", [])) == router.MAX_CALLS


def test_the_model_cannot_supply_its_own_numbers(monkeypatch):
    use(monkeypatch, json.dumps({"calls": [{"tool": "molecular_formula", "formula": "CH2O", "molecular_mass": 180.16}]}))
    assert router.calculate("and the molecular formula of glucose?", []) == []


@pytest.mark.parametrize("text, value", [("2 kg of water", 2000), ("1.5055 x 10^23 atoms", 1.5055e23),
                                         ("6.022 × 10²³ molecules", 6.022e23), ("half a mole", 0.5)])
def test_numbers_are_recognised(text, value):
    assert router._was_given(value, router.numbers_in([text]))


def test_oxygen_by_difference():
    assert router._composition_given("C=40, H=6.67, O=53.33", router.numbers_in(["C 40%, H 6.67%, rest oxygen"]))
    assert not router._composition_given("C=40, H=6.67, O=20", router.numbers_in(["C 40%, H 6.67%"]))
