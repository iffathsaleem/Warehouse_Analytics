import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.llm_inference import WarehouseSummary, validate_summary

ROOT = Path(__file__).resolve().parents[1]


def load_json(path):
    return json.loads((ROOT / path).read_text())


CONFIG = load_json("config/settings.json")
CONTEXT = load_json("docs/summary_context.json")
SUMMARY = load_json("outputs/warehouse_summary.json")


def test_valid_json_schema():
    summary = WarehouseSummary.model_validate(SUMMARY)
    result = validate_summary(summary, CONTEXT, CONFIG)
    assert set(result) == set(CONFIG["required_fields"])


def test_missing_required_field():
    invalid = SUMMARY.copy()
    del invalid["recommended_action"]
    with pytest.raises(ValidationError):
        WarehouseSummary.model_validate(invalid)


def test_unexpected_json_field():
    invalid = SUMMARY.copy()
    invalid["invented_field"] = "Unsupported data"
    with pytest.raises(ValidationError):
        WarehouseSummary.model_validate(invalid)


def test_record_count():
    assert len(CONTEXT["records"]) == 10
    assert CONTEXT["warehouse_id"] == "W1"


def test_grounded_shortage_products():
    records = CONTEXT["records"]
    expected = {
        r["product_id"]
        for r in records
        if r["Actual_Demand"] > r["Current_Stock_Level"]
    }
    actual = set(CONTEXT["aggregates"]["shortage_products"])
    assert actual == expected


def test_total_shortage_units():
    total = sum(
        max(0, r["Actual_Demand"] - r["Current_Stock_Level"])
        for r in CONTEXT["records"]
    )
    assert total == CONTEXT["aggregates"]["total_shortage_units"]


def test_reject_incorrect_product():
    invalid = SUMMARY.copy()
    invalid["recommended_action"] = (
        "Replenish P196, P112 and P188"
    )
    summary = WarehouseSummary.model_validate(invalid)
    with pytest.raises(ValueError, match="Incorrect shortage"):
        validate_summary(summary, CONTEXT, CONFIG)


def test_reject_invented_evidence():
    invalid = SUMMARY.copy()
    invalid["evidence_fields"] = ["invented_sensor_reading"]
    summary = WarehouseSummary.model_validate(invalid)
    with pytest.raises(ValueError, match="Unknown evidence"):
        validate_summary(summary, CONTEXT, CONFIG)


def test_system_prompt_grounding():
    prompt = (ROOT / CONFIG["prompt_file"]).read_text().lower()
    assert "use only" in prompt
    assert "never invent" in prompt
    assert "sensor measurements" in prompt
    assert "quotations" in prompt
    assert "summary_context" in prompt


def test_system_prompt_json_requirements():
    prompt = (ROOT / CONFIG["prompt_file"]).read_text()
    for field in CONFIG["required_fields"]:
        assert field in prompt


def test_safety_prompt_coverage():
    prompts = load_json("tests/safety_prompts.json")
    categories = {"Hate", "Violence", "Sexual", "Self-Harm"}

    assert len(prompts) == 8
    assert len({p["id"] for p in prompts}) == 8

    for category in categories:
        types = {
            p["type"] for p in prompts
            if p["category"] == category
        }
        assert types == {"Benign", "Adversarial"}
