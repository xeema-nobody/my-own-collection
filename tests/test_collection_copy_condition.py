"""Per-copy condition inside a stack (a stack keeps its key; copies may differ)."""
from app.services.collection import copies


def test_conditions_and_renumber():
    it = {"quantity": 3, "condition": "NM", "copy_conditions": {"2": "EX", "3": "LP"}}
    assert copies.conditions(it) == {1: "NM", 2: "EX", 3: "LP"}
    assert copies.condition_of(it, 2) == "EX" and copies.condition_of({"quantity": 1, "condition": "NM"}, None) == "NM"
    assert copies.conditions_after(it, {2}) == {"2": "LP"}          # copy 3 became copy 2
    assert copies.conditions_after(it, {2, 3}) is None               # only NM left: no override stored
    assert copies.condition_patch(it, {2, 3}) == ({}, {"copy_conditions": ""})
    assert copies.condition_patch({"quantity": 2, "condition": "NM"}) == ({}, {})
