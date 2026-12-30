# Phase 2 – Real-Time Streaming and Serverless Processing

**w2052156 · EVEN track · Warehouse IoT** · [Project overview](../README.md)

This replay asks whether a warehouse's average stock risk exceeds the coursework threshold during a ten-second interval. It uses historical observations with a new clock. No live RFID devices or network latency measurements are involved.

## 1. Architecture and evidence

[Python producer](producer.py) → Event Hubs → [Stream Analytics](windows.sql) → ADLS Gen2 → Event Grid → [Azure Function](function/function_app.py) → [Application Insights](monitoring.kql)

The recorded deployment used a Basic Event Hubs namespace with one throughput unit, two hub partitions and one Stream Analytics streaming unit. The sections below correspond to CW2 criteria 2.1–2.3. Page numbers refer to the separate Phase 2 screenshot portfolio.

## 2. Event producer · CW2 2.1

The asynchronous producer reads [history.csv](../data/history.csv) from Phase 1 and verifies 2,500 rows with distinct record IDs. It orders observations by parsed source timestamp, then record ID. Products can recur across observations. Each source row contributes its own event.

| JSON field | Derivation |
| --- | --- |
| `event_id` | Prefix the source record ID with `replay-`. This ID repeats when the same file is replayed. |
| `product_id` | Phase 1 product identifier derived from Product_ID |
| `category` | Warehouse_ID, represented as W1, W2 or W3 |
| `event_type` | Assign `alert` when risk exceeds 0.75. Otherwise use the zero-based send index modulo three, mapping 0 to `rfid_scan`, 1 to `pick` and 2 to `pack`. |
| `metric_value` | Clip `1 - Current_Stock_Level / Stock_Capacity` to [0, 1]. Skip rows with nonpositive capacity or negative delay. |
| `latency_ms` | Round Transport_Delay_sec multiplied by 1,000 to milliseconds. This measures the source transport delay. |
| `event_timestamp` | UTC replay start plus the send index divided by 10 in seconds |

## 3. Replay timing and reliability

The native January 2024 timestamps determine ordering and remain in the history export. The producer prints a new UTC start for each live run and schedules sends against the event loop clock at 10 events/s. The send index advances only after success. The event rules use no randomness. Save the printed start with each run because shifting it can change which events share a window. A new run need not reproduce the exact alert count.

The SDK retry limit is three. If a send still fails, the producer prints the event ID and exception type and propagates the error. The finally block reports totals and elapsed time. Ctrl+C exits the asynchronous client context. There is no restart checkpoint. Isolate each replay to avoid counting earlier sends again.

## 4. Event-time windows · CW2 2.2

Use [windows.sql](windows.sql) with input alias `warehousein` and output alias `lakeout`. `TIMESTAMP BY event_timestamp` uses the replay clock. Each nonempty category and ten-second tumbling window produces one aggregate row.

| Output | Meaning |
| --- | --- |
| WindowEnd, category | Window closing time and warehouse |
| EventVolume | Count of all events, including non-alert events |
| AvgMetricValue | Arithmetic mean of individual clipped risk ratios |
| MaxLatencyMs | Largest converted transport delay in milliseconds |

The output uses append mode and line-separated JSON in the ADLS Gen2 container `streaming-sink`. The path pattern is `windows/{date}/{time}` with date format `YYYY/MM/DD` and hour format `HH`. File boundaries need not match ten-second windows. A blob can contain several aggregate rows.

## 5. Serverless validation · CW2 2.3

**Hosting difference.** The brief names Linux Consumption. The recorded deployment used Linux Flex Consumption in Indonesia Central with Python 3.11 and the Python v2 programming model. The hosting choice remains a deviation for assessor review. The implementation uses a Blob trigger with an Event Grid event source.

[inspect_windows](function/function_app.py) reads UTF-8 JSON lines, skips blank lines, normalises field names and checks that risk lies in [0, 1]. It logs malformed records with their blob and line number and continues processing subsequent rows. For valid rows, the structured log includes warehouse, window end, volume, mean risk, maximum delay, threshold, alert flag and blob name.

Only `AvgMetricValue > 0.75` creates a warning. Equality is normal. This coursework threshold is not an observed business policy. The Function evaluates the mean across the warehouse window independently of the producer's individual event labels.

## 6. Experimental results

- Historical observations: 2,500
- Successfully sent events: 2,500
- Skipped records: 0
- Replay duration: 249.93 seconds
- Achieved event rate: 10 events per second
- Aggregated records: 78
- Unique time windows: 26
- Alert windows: 1
- Normal windows: 77

Warehouse event distribution:

- W1: 813
- W2: 891
- W3: 796

The W2 alert occurred in the window ending at
2026-12-27 10:43:50 UTC.

- Average metric: 0.773538
- Event volume: 5
- Maximum latency: 110000 ms

The alert was verified through Application Insights.

**Why only one warning?** An offline recount using the committed producer and history yielded 688 alert, 588 RFID scan, 621 pick and 603 pack events. A high-risk event can share a window with many lower-risk observations. The live W2 warning represents a five-event average. The 78 rows count warehouse/window pairs across 26 distinct closing times.

## 7. Reproduce the run

From the repository root, activate a dedicated Python environment. The preview reads local data without sending messages.

```bash
cd phase2_streaming
python -m pip install -r requirements.txt
python producer.py
```

1. Configure the Event Hub named `warehouse` and a separate listener for Stream Analytics. Set `EH_SEND` to the send connection string privately and `EH_NAME` to the hub name. Do not commit credentials.
2. Create the sink container and configure the aliases, JSON format and query from section 4. Grant the job write access. Set up the Function as described below before the live replay.
3. Use an isolated output location for one replay. The validator scans all JSON blobs under `windows/` except `windows/testing/`. Preserve previous evidence separately. Start Stream Analytics and wait until running.
4. Run `python producer.py --send`. Capture the replay start, totals and duration. Wait for the final output files and Function logs before validation.
5. Set the `WAREHOUSE_STORAGE_ACCOUNT` environment variable to your storage account name before running [validate_streaming.py](validate_streaming.py). Sign in with Azure CLI using an identity with blob read access. Run `python validate_streaming.py`. The script checks 2,500 total events, three warehouses and unique category/window pairs. It writes `streaming_results.csv`, `streaming_alerts.csv` and `warehouse_summary.csv` locally.
6. Run [monitoring.kql](monitoring.kql) in Application Insights. Its default lookback is 24 hours. For an older run adjust both the query and portal time range. Match warehouse, window end, mean, volume and maximum delay against the validation output. Log arrival can occur later than the window end.

## 8. Function deployment

Deploy the contents of [function/](function/) as the Function App project with [host.json](function/host.json) and its own [requirements](function/requirements.txt). Enable Application Insights and a system-assigned managed identity with access to trigger storage. Configure these application settings with your storage account name.

| Setting | Value |
| --- | --- |
| `Lake__blobServiceUri` | `https://<account>.blob.core.windows.net` |
| `Lake__queueServiceUri` | `https://<account>.queue.core.windows.net` |

The decorator binds `streaming-sink/{name}` through connection prefix `Lake`. Route BlobCreated events to `inspect_windows` with the Event Grid subject prefix `/blobServices/default/containers/streaming-sink/blobs/windows/`. Confirm that the function is enabled and use a fresh test blob to verify invocation.

## 9. Boundary test and evidence

Upload [trigger_test.json](trigger_test.json) as a new blob under `windows/testing/`. This fixture contains three synthetic JSON lines. Expect W1 at 0.42 to log normal, W2 at 0.89 to warn and W3 at exactly 0.75 to log normal. Check invocation logs directly because the monitoring query intentionally excludes test blobs.

| Phase 2 evidence pages | What to inspect |
| --- | --- |
| 1–4 | Producer totals, job metrics, reconciliation and W2 warning |
| 5–11 | Event Hubs configuration, seven-field preview and failure handling |
| 12–18 | Streaming unit, SQL, date partitions and JSON output |
| 19–25 | Actual hosting plan, storage settings, deployed function and subscription |
| 26–29 | Test invocation, threshold boundary and replay warning |

## 10. Capture and teardown checklist

This checklist describes the procedure. The screenshot portfolio does not establish final resource status.

- Save the cloud recording, query, job metrics, validation CSVs and Application Insights evidence before teardown. Keep credentials out of recordings.
- End the producer, allow remaining windows to flush and stop the Stream Analytics job. Confirm the stopped state.
- Once the demonstration is complete, remove dedicated Event Hubs resources and unused Event Grid subscriptions. Check dependencies before removing the Function App or its supporting resources.
- Preserve the shared ADLS data needed by later phases. Record the resource names, UTC time and stopped or deleted state using Azure activity logs or portal screenshots. Check for remaining billable resources.
