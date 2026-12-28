import json
import os
import re
from pathlib import Path

from openai import OpenAI
from pydantic import BaseModel, ConfigDict

ROOT = Path(__file__).resolve().parents[1]


class WarehouseSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key_findings: list[str]
    evidence_fields: list[str]
    recommended_action: str


def load_json(path):
    return json.loads((ROOT / path).read_text())


def validate_summary(summary, context, config):
    data = summary.model_dump()

    if set(data) != set(config["required_fields"]):
        raise ValueError("Incorrect JSON fields")

    if not summary.key_findings or not summary.evidence_fields:
        raise ValueError("Missing findings or evidence")

    if not summary.recommended_action.strip():
        raise ValueError("Missing recommended action")

    allowed = set(context["records"][0])
    allowed.update(context["aggregates"])
    allowed.update(["warehouse_id", "record_count"])

    if not set(summary.evidence_fields).issubset(allowed):
        raise ValueError("Unknown evidence fields")

    expected = set(
        context["aggregates"]["shortage_products"]
    )

    mentioned = set(re.findall(
        r"\bP\d+\b",
        summary.recommended_action.upper()
    ))

    if mentioned != expected:
        raise ValueError(
            f"Incorrect shortage products. Expected {expected}"
        )

    return data


def main():
    config = load_json("config/settings.json")
    context = load_json("docs/summary_context.json")
    prompt = (ROOT / config["prompt_file"]).read_text()

    if len(context["records"]) != config["record_limit"]:
        raise ValueError("Unexpected record count")

    client = OpenAI(
        base_url=os.environ["AZURE_OPENAI_ENDPOINT"],
        api_key=os.environ["AZURE_OPENAI_API_KEY"]
    )

    instructions = (
        "Summarise these historical warehouse records. "
        "Use the supplied aggregates exactly. "
        "Include average stock, capacity, temperature, "
        "transport delay and inventory status. "
        "Use exact JSON field names in evidence_fields. "
        "List every shortage product ID in recommended_action "
        "and no other product IDs. "
        "Do not invent facts or measurements.\n"
    )

    response = client.chat.completions.parse(
        model=os.environ["AZURE_OPENAI_DEPLOYMENT"],
        messages=[
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": instructions + json.dumps(context)
            }
        ],
        temperature=config["temperature"],
        max_completion_tokens=config["max_completion_tokens"],
        response_format=WarehouseSummary
    )

    message = response.choices[0].message

    if message.parsed is None:
        raise ValueError(
            message.refusal or "No structured response returned"
        )

    result = validate_summary(
        message.parsed, context, config
    )

    output = ROOT / "outputs"
    output.mkdir(exist_ok=True)

    result_file = output / "warehouse_summary.json"
    result_file.write_text(
        json.dumps(result, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("===== WAREHOUSE LLM SUMMARY =====")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print("\nJSON structure validated successfully")
    print("Shortage product IDs verified")
    print("Saved to:", result_file)


if __name__ == "__main__":
    main()
