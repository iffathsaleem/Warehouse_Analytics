# Phase 3 – Operational Serving, Analytics and Dashboard

## 1. Overview

This phase implements operational data serving, historical
analytics and interactive visualisation using Azure Cosmos DB,
Azure Data Explorer and Streamlit.

The implementation uses the EVEN warehouse analytics track.

## 2. Architecture

Phase 1 Silver data
- Product snapshot → Azure Cosmos DB → Streamlit
- Historical observations → Azure Data Explorer → KQL

## 3. Azure Cosmos DB

Configuration:

- API: Azure Cosmos DB for NoSQL
- Capacity mode: Serverless
- Database: WarehouseDB
- Container: Products
- Partition key: /product_id
- Documents: 100

Each document contains:

- id
- product_id
- category
- primary_metric
- secondary_metric
- target_label

The primary metric represents current stock in units.
The secondary metric represents order fulfilment time in seconds.

### Concurrent bulk ingestion

[ingest_products.py](ingest_products.py) uses one asynchronous Cosmos client and upserts the snapshot across product partitions. The [Microsoft Python SDK guide](https://learn.microsoft.com/en-us/python/api/overview/azure/cosmos-readme?view=azure-python) describes async concurrency as the alternative to native bulk requests. Each product has a distinct partition key, so a single transactional batch cannot cover this snapshot.

The script checks the six fields, unique IDs, binary labels, finite metrics and the container partition path before writing. It accepts 1–1,000 prepared documents. The preparation step expects exactly 100 products for this dataset. A semaphore limits concurrent writes to five by default. Lower the limit if request-unit pressure or throttling is high.

Each write uses the same product ID for both the document ID and partition key. Replaying a snapshot replaces those items without creating additional IDs. The operation is not atomic across products. Failed writes can leave a partial load. Inspect failed IDs and rerun the same input after resolving errors. The script never deletes unrelated items. Use a dedicated container because verification reads the six fields across all partitions and expects the stored set to equal the input.

### Original sequential ingestion results

The earlier sequential run provides a baseline for the 100-product snapshot.

| Metric | Result |
|---|---:|
| Source documents | 100 |
| Successful upserts | 100 |
| Failed upserts | 0 |
| Stored documents | 100 |
| Execution duration | 2.43 seconds |

### Concurrent Azure run

The live run used `python ingest_products.py --concurrency 5` against `WarehouseDB/Products`. The container already held the same 100 products. The script reported 100 successful upserts, zero failures and 100 stored documents. Readback verified all six fields for every product.

The write phase took **1.587 seconds**. This measurement excludes the verification query. The sequential and concurrent figures come from single runs, so they cannot establish a typical speedup.

### Partition key analysis

| Metric | /product_id | /category |
|---|---:|---:|
| Cardinality | 100 | 3 |
| Minimum documents | 1 | 24 |
| Maximum documents | 1 | 40 |
| Maximum-to-mean ratio | 1.00 | 1.20 |
| Largest key percentage | 1% | 40% |

The product identifier provides higher cardinality and an
even document distribution in the current snapshot.

Partitioning by category could improve warehouse-specific
queries but would concentrate documents into three logical
partition key values.

High cardinality does not guarantee the prevention of hot
partitions because request activity may remain uneven.

### Request Unit benchmarking

Each operation was executed three times using the Python SDK.

| Operation | Average RU | Documents returned |
|---|---:|---:|
| Point read | 1.00 | 1 |
| Single-partition query | 2.82 | 1 |
| Cross-partition query | 3.81 | 40 |

The point read used product P100.

The cross-partition query retrieved products with fulfilment
times exceeding 300 seconds.

Differences in returned document counts also influence
the comparison of query costs.

## 4. Azure Data Explorer

- Cluster: WarehouseCluster
- Database: WarehouseAnalytics
- Table: WarehouseHistory
- Imported observations: 2,500
- Warehouses: 3
- Historical dates: 1–18 January 2024

The historical CSV was ingested from Azure Storage using
a temporary read-only SAS URL.

### KQL scripts

| File | Purpose |
|---|---|
| query1_aggregation.kql | Stock percentile and mean fulfilment |
| query2_search.kql | Full-word warehouse context search |
| query3_timeseries.kql | Daily observation volumes |
| timeseries_chart.kql | Time-series visualisation |
| adx_validation.kql | Imported data validation |

The summary_context field was generated from structured
warehouse attributes during Phase 1.

The has_any operator searches whole terms. The selected
terms have at least three characters and can benefit from
Kusto's term index.

The search identified 91 above-capacity observations
across the three warehouses.

Time-series analysis uses the original historical observation
timestamps rather than the Phase 2 replay timestamps.

The final date contains only 52 observations because the
dataset ends at 08:30 UTC.

## 5. Streamlit Dashboard

The dashboard reads Cosmos DB or a local Parquet copy of the Gold product snapshot. Both loaders cache results for 300 seconds.

Features:

- Warehouse selection
- Interactive KPI cards
- Order fulfilment time distribution
- Ten lowest-stock products
- Product inventory table
- Filtered CSV download
- Data caching using st.cache_data with a 300-second TTL

### Dashboard validation

| Warehouse | Products | Stock units |
|---|---:|---:|
| All | 100 | 10014 |
| W1 | 40 | 4539 |
| W2 | 36 | 3078 |
| W3 | 24 | 2397 |

## 6. Running the Cosmos DB scripts

Provision the database and container described above.
The preparation script reads [the latest product snapshot](../data/snapshot.csv) directly.

From the repository root run `cd phase3_serving` and install the dependencies:

```bash
pip install -r requirements.txt
```

Run the offline tests from this directory with `python -m unittest discover -s tests -v`. They prepare the committed snapshot in temporary storage and simulate concurrent writes, repeat runs, failures, invalid input and readback mismatches. No Azure credentials are needed.

For a live run, configure the following environment variables:

- COSMOS_ENDPOINT
- COSMOS_KEY
- COSMOS_DATABASE
- COSMOS_CONTAINER

The ingestion script needs container metadata access, write permission and readback access. Confirm the target before running. Live operations consume request units.

Run the scripts in order:

```bash
python prepare_documents.py
python ingest_products.py --concurrency 5
python partition_analysis.py
python ru_benchmark.py
```

For CW2 evidence, save the real terminal output showing the database, container, concurrency limit, successful and failed counts, write duration and verified count. Expect 100 successes, zero failures and 100 verified products on this snapshot. Write timing excludes the verification query. Keep the separate RU benchmark results distinct from ingestion timing.

## 7. Running the dashboard

From the repository root, activate a Python environment and run

```bash
cd phase3_serving/dashboard
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open http://localhost:8501 and select **Offline · Gold Parquet** for a local demonstration. This mode needs no Azure credentials. The sidebar and footer identify the active source. **Refresh data** clears both caches.

For Cosmos DB, copy [secrets.example.toml](dashboard/secrets.example.toml) to `.streamlit/secrets.toml` in the dashboard directory and configure read-only credentials. Cosmos DB is the default. If its connection or query fails, the dashboard shows a warning and loads the local snapshot.

### Offline data provenance

The Phase 1 notebook exports the latest observation per product to `gold/exports/snapshot/` as CSV. The [conversion script](dashboard/export_snapshot.py) reads that [export](../data/snapshot.csv), keeps the five product fields and copies product_id into id to match the Cosmos schema. The [Parquet file](../data/gold_snapshot.parquet) contains 100 historical products from January 2024. Each row retains the latest observed stock and fulfilment time for one product.

To regenerate the file after replacing the CSV, run `python export_snapshot.py` in the dashboard directory and refresh the dashboard. Check the counts and stock totals against section 5 for the supplied snapshot.

## 8. Security

Database credentials, SAS tokens, virtual environments
and private configuration files are excluded from
version control.