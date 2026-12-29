import json
import shutil
from statistics import mean
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src import llm_inference as inference


@pytest.fixture
def run_context(tmp_path, monkeypatch):
    for folder in ("config", "docs", "prompts", "outputs"):
        shutil.copytree(inference.ROOT / folder, tmp_path / folder)
    monkeypatch.setattr(inference, "ROOT", tmp_path)
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.invalid/openai/v1/")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "test-only")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "test-deployment")
    client = Mock()
    monkeypatch.setattr(inference, "OpenAI", client)
    output = tmp_path / "outputs/warehouse_summary.json"
    return client, output


def respond(client, parsed, refusal=None):
    message = SimpleNamespace(parsed=parsed, refusal=refusal)
    client.return_value.chat.completions.parse.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=message)]
    )


def test_prompt_request_and_saved_summary(run_context):
    client, output = run_context
    summary = inference.WarehouseSummary.model_validate_json(output.read_bytes())
    respond(client, summary)
    output.unlink()

    inference.main()

    client.assert_called_once_with(
        base_url="https://example.invalid/openai/v1/", api_key="test-only"
    )
    parse = client.return_value.chat.completions.parse
    parse.assert_called_once()
    request = parse.call_args.kwargs
    config = inference.load_json("config/settings.json")
    assert request["model"] == "test-deployment"
    assert request["response_format"] is inference.WarehouseSummary
    assert request["temperature"] == config["temperature"]
    assert request["max_completion_tokens"] == config["max_completion_tokens"]
    system, user = request["messages"]
    assert system["role"] == "system"
    assert system["content"] == (inference.ROOT / config["prompt_file"]).read_text()
    assert user["role"] == "user"
    instructions, payload = user["content"].split("\n", 1)
    assert "Do not invent facts or measurements" in instructions
    assert "List every shortage product ID" in instructions
    assert "test-only" not in user["content"]
    context = json.loads(payload)
    assert context == inference.load_json("docs/summary_context.json")
    assert context["warehouse_id"] == config["warehouse_id"] == "W1"
    rows = context["records"]
    assert len(rows) == context["record_count"] == 10
    for key, field in [
        ("average_stock", "Current_Stock_Level"),
        ("average_capacity", "Stock_Capacity"),
        ("average_temperature_c", "Temperature_C"),
        ("average_delay_seconds", "Transport_Delay_sec"),
    ]:
        assert context["aggregates"][key] == round(mean(r[field] for r in rows), 2)
    assert json.loads(output.read_bytes()) == summary.model_dump()


@pytest.mark.parametrize("refusal", ["Request refused", None])
def test_unparsed_response_preserves_previous_output(run_context, refusal):
    client, output = run_context
    previous = output.read_bytes()
    respond(client, None, refusal)
    with pytest.raises(ValueError, match=refusal or "No structured response"):
        inference.main()
    assert output.read_bytes() == previous


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"recommended_action": "Review P196, P112 and P188"}, "Incorrect shortage"),
        ({"evidence_fields": ["invented_temperature"]}, "Unknown evidence"),
        ({"key_findings": []}, "Missing findings"),
    ],
)
def test_invalid_response_preserves_previous_output(run_context, changes, reason):
    client, output = run_context
    previous = output.read_bytes()
    summary = inference.WarehouseSummary.model_validate(json.loads(previous) | changes)
    respond(client, summary)
    with pytest.raises(ValueError, match=reason):
        inference.main()
    assert output.read_bytes() == previous


def test_incomplete_context_stops_before_model_call(run_context):
    client, output = run_context
    previous = output.read_bytes()
    context = inference.load_json("docs/summary_context.json")
    context["records"].pop()
    (inference.ROOT / "docs/summary_context.json").write_text(json.dumps(context))
    with pytest.raises(ValueError, match="Unexpected record count"):
        inference.main()
    client.assert_not_called()
    assert output.read_bytes() == previous
