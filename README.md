# GlobalMart Warehouse IoT Analytics

[![Warehouse LLM evaluation](https://github.com/iffathsaleem/Warehouse_Analytics/actions/workflows/evaluate.yml/badge.svg)](https://github.com/iffathsaleem/Warehouse_Analytics/actions/workflows/evaluate.yml)

This project explores three warehouse questions. Where did demand exceed stock? How can operators monitor incoming events? How can they check an AI-generated replenishment recommendation against the original records?

The project combines historical and streaming data on Microsoft Azure. A Streamlit dashboard supports operational analysis, while separate machine learning and language model workflows classify observed shortages and summarise the evidence.

## Explore the project

| Phase | Implementation |
| --- | --- |
| [1. Lakehouse](phase1_lakehouse/warehouse.py) | Process warehouse observations with Spark across Bronze, Silver and Gold layers, track changes with SCD Type 2 and prepare chronological data splits. |
| [2. Streaming](phase2_streaming/) | Publish events to Azure Event Hubs, calculate windowed aggregates with Stream Analytics and process alerts with Azure Functions. |
| [3. Serving and dashboard](phase3_serving/) | Explore Cosmos DB partitioning and request costs, query historical data in Azure Data Explorer and visualise results in Streamlit. |
| [4.1 Classification](phase4_ml/automl/) | Compare Azure AutoML classifiers and investigate whether the input features reveal the target. |
| [4.2 Inventory summaries](phase4_ml/llm/) | Use GPT-4.1-mini in Microsoft Foundry to summarise ten historical W1 observations and validate the recommended product IDs. |
| [4.3 Safety and CI](.github/workflows/evaluate.yml) | Evaluate eight safety prompts and run Ruff, pytest and a release gate on pushes and pull requests. |

## Results and limitations

**Shortage classification.** VotingEnsemble correctly classified 371 of 375 held-out observations (98.93% accuracy, 0.99965 weighted ROC-AUC). A retrospective check found that actual demand exceeding current stock matched the label in all 2,500 observations. If realised demand is unavailable at decision time, including it leaks future information. The score does not establish forecasting performance.

**Inventory summary.** In ten W1 observations from 18 January 2024, demand exceeded stock by 48 units for P144, 61 for P112 and 4 for P188. The initial Playground response incorrectly recommended P196. The script now calculates shortages before inference and checks the recommended IDs. Verify current stock before ordering.

**Safety evaluation.** The final run returned responses for all four benign prompts. The model refused three adversarial prompts and Azure blocked one at input. These results cover eight specific cases. [Inspect the test prompts](phase4_ml/llm/tests/safety_prompts.json) and [compare the outcomes](phase4_ml/llm/outputs/safety_results.json).

## Run the offline checks

From the repository root, use Python 3.12 in an activated virtual environment. Install the dependencies once, then run the checks without Azure credentials.

```bash
cd phase4_ml/llm
python -m pip install -r requirements.txt
ruff check src scripts tests
python -m pytest tests/test_safety.py -v
python scripts/check_gate.py
```

The gate evaluates saved safety results. See the [Foundry setup guide](phase4_ml/llm/README.md) to run live inference or refresh the safety evaluation. Live calls may incur Azure charges.

## Data and credentials

The lakehouse script expects `warehouse_iot_dataset.csv` under `raw/` in Bronze storage. The [data folder](data/) contains the original CSV, the full history export and the chronological training, validation and test splits. The [sample context](phase4_ml/llm/docs/summary_context.json) includes ten source-derived records and their aggregates for inspection and offline tests.

Keep API keys in environment variables. Review the phase-specific configuration and storage paths before running cloud workloads.
