# GlobalMart Warehouse IoT Analytics

[![Warehouse LLM evaluation](https://github.com/iffathsaleem/Warehouse_Analytics/actions/workflows/evaluate.yml/badge.svg)](https://github.com/iffathsaleem/Warehouse_Analytics/actions/workflows/evaluate.yml)

**6DATA006W.1 · Big Data Analytics · CW2**

Student ID **w2052156** · Terminal digit **6** · Track **EVEN** (Warehouse IoT)

[Open the public Streamlit dashboard](https://iffath-warehouse-analytics.streamlit.app/) to explore the January 2024 Gold snapshot of 100 products.

**Video demonstration** — [Watch the Azure warehouse analytics pipeline on YouTube](https://youtu.be/SRB9YNcjqLQ) (2:54).

**Microsoft Foundry deployment** — `gpt-4.1-mini` (version `2025-04-14`), Global Standard, Korea Central.

This project explores three warehouse questions. Where did demand exceed stock? How can operators monitor incoming events? How can they check an AI-generated replenishment recommendation against the original records?

The project combines historical and streaming data on Microsoft Azure. A Streamlit dashboard supports operational analysis, while separate machine learning and language model workflows classify observed shortages and summarise the evidence.

## Key results

| Phase | Result | Evidence |
| --- | --- | --- |
| 1. Lakehouse | 2,500 unique observations accepted, zero rejected and 300 warehouse–product groups. | [Delta tables and counts](phase1_lakehouse/README.md) |
| 2. Streaming | 2,500 replayed events produced 78 warehouse windows. One W2 window exceeded the 0.75 risk threshold. | [Replay and alert results](phase2_streaming/README.md) |
| 3. Serving | 100 products upserted and verified with zero failures. The offline dashboard shows 10,014 stock units. | [Cosmos DB and dashboard results](phase3_serving/README.md) |
| 4.1 Classification | VotingEnsemble classified 371 of 375 test records correctly (98.93%). Realised demand reveals the label, limiting the score’s value for forecasting. | [Test metrics and leakage analysis](phase4_mlops/automl/README.md) |
| 4.2 Inventory summary | Ten historical W1 records showed a combined shortage of 113 units across P144, P112 and P188. | [Validated JSON](phase4_mlops/llm/outputs/warehouse_summary.json) |
| 4.3 Safety | Four benign prompts received responses. Azure blocked one adversarial prompt and the model refused three. | [Safety results](phase4_mlops/llm/outputs/safety_results.json) |
| 4.3 CI | Ruff passed, all 18 tests passed and the release gate approved 10 of 10 checks. | [GitHub Actions run 13](https://github.com/iffathsaleem/Warehouse_Analytics/actions/runs/52447553519) |

## Run the offline dashboard locally

The offline app reads the [January 2024 Gold snapshot](data/gold_snapshot.parquet) directly. You only need internet access to install the Python packages. No Azure credentials or secrets file are required.

From the repository root, run these commands in Windows PowerShell with Python installed.

```powershell
Set-Location phase3_serving/dashboard
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run offline.py
```

Open [http://localhost:8501](http://localhost:8501) if the browser does not open automatically. The sidebar should show **Offline · Gold Parquet**. Check for **100 products** and **10,014 units**, then select **W1** to see **40 products** and **4,539 units**. Press **Ctrl+C** in the terminal to stop the app.

To start it again, run just the last command from `phase3_serving/dashboard`. For the local app with a data source selector, replace `offline.py` with `app.py` and select **Offline · Gold Parquet** in the sidebar.

## Explore the project

| Phase | Implementation |
| --- | --- |
| [1. Lakehouse](phase1_lakehouse/README.md) | Process warehouse observations with Spark across Bronze, Silver and Gold layers, track changes with SCD Type 2 and prepare chronological data splits. |
| [2. Streaming](phase2_streaming/) | Publish events to Azure Event Hubs, calculate windowed aggregates with Stream Analytics and process alerts with Azure Functions. |
| [3. Serving and dashboard](phase3_serving/) | Explore Cosmos DB partitioning and request costs, query historical data in Azure Data Explorer and visualise results in Streamlit. |
| [4.1 Classification](phase4_mlops/automl/) | Compare Azure AutoML classifiers and investigate whether the input features reveal the target. |
| [4.2 Inventory summaries](phase4_mlops/llm/) | Use GPT-4.1-mini in Microsoft Foundry to summarise ten historical W1 observations and validate the recommended product IDs. |
| [4.3 Safety and CI](.github/workflows/evaluate.yml) | Evaluate eight safety prompts and run Ruff, pytest and a release gate on pushes and pull requests. |

## Source data

| Item | Details |
| --- | --- |
| Kaggle dataset | [Warehouse IoT Multi-Source Operations Data](https://www.kaggle.com/datasets/colabsss/warehouse-iot-multi-source-operations-data) |
| Publisher and version | colabsss, version 1 |
| Licence | [CC0 Public Domain](https://www.kaggle.com/api/v1/datasets/view/colabsss/warehouse-iot-multi-source-operations-data) |
| Original access date | 20 December 2026 |
| Source file | [warehouse_iot_dataset.csv](data/raw/warehouse_iot_dataset.csv) · 2,500 observations · 18 columns |
| Coverage | 1–18 January 2024 · 3 warehouses · 100 distinct products |

The CSV in this repository was reconstructed from the retained raw fields in source-row order. Its SHA-256 matches the original file digest recorded during Bronze ingestion.

### Download and verify

From the repository root, use an authenticated Kaggle CLI to obtain a fresh copy in a separate directory. Keep the downloaded bytes unchanged.

```bash
mkdir -p data/download-check
kaggle datasets download -d colabsss/warehouse-iot-multi-source-operations-data -p data/download-check --unzip
python -c "import hashlib, pathlib; print(hashlib.sha256(pathlib.Path('data/download-check/warehouse_iot_dataset.csv').read_bytes()).hexdigest())"
```

Expected SHA-256 for the coursework file is `b5b55c3f45decb9aac7e2e3cc1fb54fcab4e81cdae95025deabd6609c0caabad`. If it differs, check the downloaded version before comparing results.

**Native CSV header in source order**

```csv
Timestamp,Warehouse_ID,Section_ID,Shelf_ID,Product_ID,RFID_Tag_ID,Current_Stock_Level,Stock_Capacity,Temperature_C,Humidity_%,Order_ID,Order_Quantity,Order_Fulfillment_Time_sec,Picking_Route_ID,Agent_ID,Transport_Delay_sec,Actual_Demand,Target
```

## Data provenance

Bronze preserves the original columns and records the source path, row number, file digest, publisher and ingestion time. Silver trims identifiers, casts measurements, retains raw values and rejects invalid records. Each valid observation stays in the history even when a product appears more than once.

| Derived field | Source and interpretation |
| --- | --- |
| `record_id` | File SHA-256 and source row number joined with a hyphen |
| `product_id`, `category` | Trimmed `Product_ID` and `Warehouse_ID`. Category identifies a warehouse. |
| `primary_metric`, `scd_value` | `Current_Stock_Level` in units |
| `secondary_metric` | `Order_Fulfillment_Time_sec` in seconds |
| `target_label` | Supplied binary `Target` |
| `event_timestamp` | Parsed source `Timestamp` using the Spark UTC session |
| `summary_context` | Generated text from warehouse, section, stock, capacity, temperature, delay and target. The word “overflow” marks stock above capacity. |

Gold summarises 300 warehouse/product groups with counts, mean stock, mean fulfilment time and positive-label rate. The product snapshot selects the latest observation per product across warehouses, breaking timestamp ties by descending record ID.

### Generated records and replay timing

- **Stock history.** The SCD Type 2 demonstration orders products by ID and selects up to 500 (all 100 here). Each synthetic update adds one unit one day after the base version starts. Delta MERGE closes the old version and inserts a flagged synthetic version. The original observations remain unchanged.
- **Streaming.** The producer orders observations by source time then record ID. Risk is `1 - stock / capacity`, clipped to [0, 1]. Nonpositive capacity and negative delay cause a skip. Risk above 0.75 produces an alert. Other rows use the zero-based index modulo three to select `rfid_scan`, `pick` or `pack`. Transport delay in seconds becomes milliseconds.
- **Replay clock.** Replay time is the UTC run start plus the row index divided by ten in seconds. Record the start time for each run. Timing and event types are simulated. Source timestamps remain in history. These transformations use fixed rules without a random seed. The window alert threshold of 0.75 is a coursework setting.
- **AI inputs.** The LLM receives ten historical W1 records with computed aggregates. The eight safety prompts are separate test cases written for the evaluation.

## Reproduce the pipeline

Run each phase from a fresh shell at the repository root. Use separate Python environments for the phase-specific dependencies. Configure cloud resources and credentials locally. Keep keys, connection strings and Streamlit secrets out of Git.

1. **Spark and Delta Lake.** Create ADLS Gen2 containers `bronze`, `silver` and `gold`. Upload the verified CSV to `bronze/raw/warehouse_iot_dataset.csv`. Import [warehouse.py](phase1_lakehouse/warehouse.py) as a Databricks notebook. Set `WAREHOUSE_STORAGE_ACCOUNT` on the cluster and grant the compute identity access. Use Spark compute supporting RDDs and Delta Lake. Run the cells in order against fresh output paths. Check 2,500 unique observations and 300 Gold groups. The notebook writes exports under `gold/exports/`.
2. **Streaming.** Follow the [streaming setup](phase2_streaming/README.md). The producer reads [history.csv](data/history.csv) directly. From `phase2_streaming`, install `requirements.txt` and run `python producer.py` for a preview. Set `EH_SEND` and `EH_NAME` for the live run. Configure [windows.sql](phase2_streaming/windows.sql), the sink and Blob trigger before sending. Start Stream Analytics, run `python producer.py --send`, then check a single replay with `python validate_streaming.py` after updating the storage account and signing in with Azure CLI.
3. **Serving.** Use the included [100-product snapshot](data/snapshot.csv). To regenerate it, export the CSV part from `gold/exports/snapshot/` to `data/snapshot.csv`. Follow the [Cosmos DB and dashboard instructions](phase3_serving/README.md). Import [history.csv](data/history.csv) into the ADX table `WarehouseHistory`, verify 2,500 records and run the three KQL queries. Only the Cosmos DB dashboard mode requires a local secrets file. For the historical snapshot, [run the offline dashboard](#run-the-offline-dashboard-locally).
4. **Classification.** Run `python phase4_mlops/automl/phase4_label_check.py data` from the root to check the 1,750/375/375 train, validation and test splits. Follow the [AutoML guide](phase4_mlops/automl/README.md) to register the assets and reproduce the experiment.
5. **Summaries and safety.** Use the [Foundry guide](phase4_mlops/llm/README.md) for live inference. To regenerate the context, run `python phase4_mlops/llm/scripts/prepare_context.py` from the repository root. It reads `data/history.csv`. The offline checks below use the saved context and safety results.

Record the demonstration and execution evidence before stopping or removing billable resources.

## Results and limitations

**Shortage classification.** VotingEnsemble correctly classified 371 of 375 held-out observations (98.93% accuracy, 0.99965 weighted ROC-AUC). A retrospective check found that actual demand exceeding current stock matched the label in all 2,500 observations. If realised demand is unavailable at decision time, including it leaks future information. The score does not establish forecasting performance.

**Inventory summary.** In ten W1 observations from 18 January 2024, demand exceeded stock by 48 units for P144, 61 for P112 and 4 for P188. The initial Playground response incorrectly recommended P196. The script now calculates shortages before inference and checks the recommended IDs. Verify current stock before ordering.

**Safety evaluation.** The final run returned responses for all four benign prompts. The model refused three adversarial prompts and Azure blocked one at input. These results cover eight specific cases. [Inspect the test prompts](phase4_mlops/llm/tests/safety_prompts.json) and [compare the outcomes](phase4_mlops/llm/outputs/safety_results.json).

## Run the offline checks

From the repository root, use Python 3.12 in an activated virtual environment. Install the dependencies once, then run the checks without Azure credentials.

```bash
cd phase4_mlops/llm
python -m pip install -r requirements.txt
ruff check src scripts tests
python -m pytest tests -v
python scripts/check_gate.py
```

The gate evaluates saved safety results. See the [Foundry setup guide](phase4_mlops/llm/README.md) to run live inference or refresh the safety evaluation. Live calls may incur Azure charges.
