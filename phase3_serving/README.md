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

### Ingestion results

| Metric | Result |
|---|---:|
| Source documents | 100 |
| Successful upserts | 100 |
| Failed upserts | 0 |
| Stored documents | 100 |
| Execution duration | 2.43 seconds |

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

The local dashboard retrieves product documents from
Azure Cosmos DB.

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

Install the dependencies:

```bash
pip install -r requirements.txt
```

Configure the following environment variables:

- COSMOS_ENDPOINT
- COSMOS_KEY
- COSMOS_DATABASE
- COSMOS_CONTAINER

The ingestion script requires write permission.

Run the scripts in order:

```bash
python prepare_documents.py
python ingest_products.py
python partition_analysis.py
python ru_benchmark.py
```

## 7. Running the dashboard

Navigate to the dashboard directory.

```bash
cd dashboard
pip install -r requirements.txt
```

Create .streamlit/secrets.toml using the provided
secrets.example.toml template.

Configure the read-only Cosmos DB credentials.

Launch the application:

```bash
python -m streamlit run app.py
```

Open http://localhost:8501 in a browser.

## 8. Security

Database credentials, SAS tokens, virtual environments
and private configuration files are excluded from
version control.