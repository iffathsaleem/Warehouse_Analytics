# Phase 1 · Warehouse lakehouse and Spark execution

[Project overview and Kaggle provenance](../README.md) · [Databricks notebook source](warehouse.py) · [Published exports](../data/)

The EVEN track follows 2,500 warehouse observations from 1–18 January 2024. The pipeline keeps every accepted observation for historical analysis, summarises 300 warehouse–product pairs and selects one latest record for each of 100 products. These outputs answer different questions. The snapshot cannot reconstruct the history of a product across warehouses.

## Reproduce the Azure run

1. Verify the [source CSV](../data/raw/warehouse_iot_dataset.csv) against the SHA-256 in the project README. Create ADLS Gen2 containers named `bronze`, `silver` and `gold`. Upload the unchanged file as `bronze/raw/warehouse_iot_dataset.csv`.
2. Use an Azure Databricks workspace with authorised read/write access to these paths. The original setup used an access connector, storage credential and external locations. Grant the notebook identity access to the locations. Keep credentials outside the notebook.
3. Import `warehouse.py` as a Databricks Python notebook. Attach compute supporting Spark RDDs and Delta Lake. The notebook uses the runtime's Spark session, Delta Python API and notebook display function. See [runtime dependencies](requirements.txt). The captured plan used Photon. The exact runtime version was not recorded in the evidence reviewed.
4. Set the `WAREHOUSE_STORAGE_ACCOUNT` environment variable on the cluster to your storage account name before starting the notebook. Paths resolve as `abfss://<container>@<account>.dfs.core.windows.net/<path>`. The notebook sets the session time zone to UTC. Check that the opening Spark and storage tests succeed, then run the remaining cells in order.
5. Inspect the counts, MERGE history and equality assertions below. Save the timing output, extended plan and Spark UI stages before stopping compute. Record the runtime version, cluster size and Photon setting for any new benchmark.

**Reruns.** Use fresh output paths for a new input. The notebook reuses existing Delta tables and writes CSV exports in ignore mode. An existing export can retain old values even when the count and column names match. The notebook contains checks specific to this dataset. It reads the source file into driver memory, which is practical here but would limit larger ingestions.

## 1.1 · Medallion storage

| Layer and path | Processing | Checks for this file |
| --- | --- | --- |
| `bronze/observations` | Preserve 18 source columns as strings. Add source row, file URI, digest, publisher and ingestion timestamp. | 2,500 rows, 23 columns |
| `silver/records` | Cast and validate fields, retain source attributes and partition Delta by warehouse category. | 2,500 accepted, 0 rejected, 2,500 distinct record IDs |
| `gold/metrics` | Group by category and product ID. Compute observation count, two means and positive-label rate. | 300 groups whose counts sum to 2,500 |

### Silver field contract

| Output | Mapping and purpose |
| --- | --- |
| `record_id` | Source SHA-256 joined to the source row number with a hyphen. Repeated product observations retain separate IDs. |
| `product_id`, `category` | Trim `Product_ID` and `Warehouse_ID`. Preserve the source product identifier as `source_Product_ID`. |
| `event_timestamp` | Parse native `Timestamp` in the UTC session. Phase 2 assigns a separate replay clock. |
| `primary_metric`, `scd_value` | Current_Stock_Level, in units. |
| `secondary_metric` | Order_Fulfillment_Time_sec, in seconds. |
| `target_label` | Cast the supplied Target to a binary integer. |
| `above_capacity` | True when stock exceeds capacity. Retain these observations for analysis. |
| `summary_context` | Construct a factual sentence from warehouse, section, stock, capacity, temperature, transport delay and target. Append “overflow” for above-capacity rows. |

The notebook preserves the original strings of eight numeric measurements in `raw_` columns before casting to double. It rejects blank product or warehouse identifiers, invalid timestamps, non-binary labels and missing or non-finite measurements. It displays rejected records before filtering.

In Gold, `mean_units` measures average observed stock and `mean_seconds` measures average fulfilment time. The mean of the binary label is the fraction of positive observations. These are observation-weighted measures. On the ODD electronics track the corresponding metrics would represent price, satisfaction and purchase intention.

## 1.2 · Product history with SCD Type 2

The business key is `product_id` across warehouses. Sort each product by descending event timestamp, then descending record ID to resolve ties. The first row supplies the base stock value and effective start. This creates 100 current rows in `gold/Dim_ProductState`.

The synthetic batch sorts by product ID and takes up to 500 distinct products, so all 100 qualify. It adds one unit exactly one day after each base start. This fixed rule uses no random numbers. The historical and ML exports come from the original Silver observations.

The notebook retains only changed stock values with a later effective time. It stages each eligible change twice. The keyed row matches the current version and closes it. The null-key row triggers insertion of the new current version in the same Delta MERGE. Replaying that identical batch finds no later change to apply.

**Example from the recorded run** · P100, UTC

| Stock | Valid from | Valid to (exclusive) | Current | Synthetic |
| ---: | --- | --- | --- | --- |
| 135 | 17 Jan 2024 09:30 | 18 Jan 2024 09:30 | False | False |
| 136 | 18 Jan 2024 09:30 | Open | True | True |

Check for 200 versions, 100 closed rows and one current row per product. Only current rows should have null end times.

## 1.3 · RDD and DataFrame comparison

Both implementations count observations by warehouse and Section_ID where capacity is positive and stock divided by capacity is strictly below 0.25. A recount of [history.csv](../data/history.csv) gives 688 observations across 60 groups, comprising 232 in W1, 240 in W2 and 216 in W3. The notebook compares the complete result dictionaries on each run.

| Run | RDD seconds | DataFrame seconds | Difference |
| --- | ---: | ---: | ---: |
| 1 | 1.7491 | 0.4645 | 1.2846 |
| 2 | 0.1707 | 0.1446 | 0.0261 |
| 3 | 0.1921 | 0.1550 | 0.0371 |

**RDD lineage.** The Python filter and map produce keyed counts. `reduceByKey` combines counts locally and redistributes keys for the final reduction. Inspect `toDebugString()` and Job 113. Stage 181 wrote 2.1 KiB of shuffle data and stage 182 read 2.1 KiB. Both stages completed four tasks.

**DataFrame plan.** The expressions expose filters, projections and grouping to Catalyst. The extended plan shows a Photon scan and partial aggregation before a hash exchange on warehouse and section. Adaptive execution coalesced the shuffle read before the final aggregation. Job 114 stage 183 wrote 9.9 KiB. Job 115 stage 185 read 9.9 KiB with one task. The UI marked stage 184 skipped. The DataFrame still shuffled data and wrote more bytes in these stages.

**Interpretation.** Spark SQL can fuse compatible operators through JVM Whole-Stage Code Generation. The recorded plan reports full Photon support, so it provides no basis for attributing the timing difference to JVM code generation. The timings include collection to the driver and conversion to dictionaries. The RDD always ran first. Worker startup, scheduling, data reuse and Python object handling could influence the measurements. The DataFrame finished sooner on all three runs, but the gap fell to 26–37 ms after the first run. Three fixed-order trials on 2,500 rows cannot establish a general speedup. A follow-up benchmark should warm both paths, alternate their order and compare repeated timings on the same compute.

Evidence references in the separate Phase 1 screenshot portfolio are pages 11–14 for the lakehouse, 15–17 for the dimension, 18–23 for timings and plans, 24–31 for Spark jobs and 32 for exports.

## Downstream exports

Each directory under `gold/exports/` contains a CSV part with a header. The notebook checks saved row counts and column order. Use the part files with the following local names.

| Export | Rows | Consumer |
| --- | ---: | --- |
| [history.csv](../data/history.csv) | 2,500 | Streaming replay, ADX and W1 summaries |
| [snapshot.csv](../data/snapshot.csv) | 100 | Cosmos DB document preparation |
| [train.csv](../data/train.csv) | 1,750 | Training before 13 January 03:40 UTC |
| [validation.csv](../data/validation.csv) | 375 | Validation from 13 January 03:40 until 15 January 18:10 UTC |
| [test.csv](../data/test.csv) | 375 | Test from 15 January 18:10 UTC |

The split uses timestamp boundaries in January 2024. Each later split includes its start timestamp. From the repository root run `python phase4_mlops/automl/phase4_label_check.py data` to compare each split against the ordered history. See the [classification notes](../phase4_mlops/automl/README.md) for the target leakage analysis.
