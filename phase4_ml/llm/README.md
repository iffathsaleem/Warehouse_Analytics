# Phase 4.2 • Warehouse inventory summary

The script uses a Microsoft Foundry deployment of GPT-4.1-mini to summarise the latest ten accepted W1 observations in the Phase 1 history export. These observations date from 18 January 2024. Verify current stock before acting on the recommendation.

## Reproduce the run

Run these commands from phase4_ml/llm in Bash with Python 3.12 and an active virtual environment.

```bash
python -m pip install -r requirements.txt
export AZURE_OPENAI_ENDPOINT="https://<resource>.openai.azure.com/openai/v1/"
export AZURE_OPENAI_DEPLOYMENT="gpt-4.1-mini"
read -rsp "Foundry API key: " AZURE_OPENAI_API_KEY
export AZURE_OPENAI_API_KEY
echo
python src/llm_inference.py
unset AZURE_OPENAI_API_KEY
```

Replace the resource placeholder and use your deployment name. The inference command sends docs/summary_context.json to Foundry and writes outputs/warehouse_summary.json. API usage may incur charges. Keep credentials out of Git.

To rebuild the context, place the Phase 1 history.csv at the repository root and run `python scripts/prepare_context.py` before inference. Keep the raw CSV local. The included context lets you skip this step.

## Evidence and checks

The preparation script sorts by event_timestamp. Each shortage equals the positive difference between actual demand and current stock. A capacity breach occurs when stock exceeds capacity.

| W1 historical measure | Result |
|---|---:|
| Mean stock | 104.5 units |
| Mean capacity | 240 units |
| Mean temperature | 23.06 °C |
| Mean transport delay | 64.9 seconds |
| Sufficient / shortage records | 7 / 3 |
| Capacity breaches | 0 |

P144, P112 and P188 had shortages of 48, 61 and 4 units respectively, totalling 113 units.

An initial Playground response incorrectly recommended P196. The script now supplies calculated aggregates and checks the recommendation against the shortage IDs. It validates the JSON structure and evidence field names. Review numerical claims and wording against the source context after each run. These checks cannot verify every statement in free text.