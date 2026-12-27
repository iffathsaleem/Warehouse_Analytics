# Phase 2 – Real-Time Streaming and Serverless Processing

## Student information

- Student ID: w2052156
- Track: EVEN
- Domain: Warehouse analytics

## 1. Architecture

The streaming pipeline uses the following Azure services.

Python asynchronous producer
→ Azure Event Hubs
→ Azure Stream Analytics
→ Azure Data Lake Storage Gen2
→ Azure Event Grid
→ Azure Functions
→ Application Insights

## 2. Event producer

The producer replays 2,500 historical warehouse observations
obtained from the Phase 1 Silver dataset.

The implementation uses Python asyncio and azure-eventhub.

Configuration:

- Event Hub: warehouse
- Throughput units: 1
- Partitions: 2
- Target event rate: 10 events per second
- SDK retry configuration: 3 retries

Failed sends are logged with their event identifier and
exception type. Unrecoverable send failures stop execution.

The asynchronous context manager handles resource cleanup.

## 3. Data provenance and timestamp adjustment

The events are replayed, source-derived warehouse telemetry.

Historical observations are replayed using a new UTC start
time. Event timestamps are calculated using the replay start
time and the event sequence offset at 10 events per second.

The timestamps represent simulated streaming arrival patterns.
They do not represent the original observation times.

The event schema contains seven fields:

- event_id
- product_id
- category
- event_type
- metric_value
- latency_ms
- event_timestamp

Warehouse identifiers provide the category.

Transport delay is converted from seconds to milliseconds.

## 4. Stream Analytics

The Stream Analytics job uses one streaming unit.

The query uses event-time processing and 10-second
tumbling windows grouped by warehouse category.

Calculated measures:

- EventVolume: number of events
- AvgMetricValue: average shelf-capacity risk
- MaxLatencyMs: maximum converted transport delay

Results are stored as newline-delimited JSON in ADLS Gen2.

Container: streaming-sink

Path pattern: windows/{date}/{time}

## 5. Serverless validation

A Python v2 Azure Function processes streaming output
through an Event Grid-based Blob trigger.

The implementation uses Linux Flex Consumption.
This differs from the Linux Consumption plan named
in the coursework specification.

The function logs structured telemetry to Application Insights.

Alert condition:

AvgMetricValue > 0.75

The threshold is defined by the coursework specification
and does not represent an observed operational policy.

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

## 7. Execution instructions

Install dependencies:

    python -m pip install -r requirements.txt

Configure EH_SEND and EH_NAME as environment variables.

Place the Phase 1 history.csv export in the working
directory expected by the producer.

Start Azure Stream Analytics before sending events.

Preview events:

    python producer.py

Send events:

    python producer.py --send

Validate a single replay:

    python validate_streaming.py

The validation script assumes a single 2,500-event replay
in the output location and excludes synthetic testing files.

Use monitoring.kql in Application Insights to inspect alerts.
Adjust the query time range when reviewing older executions.

## 8. Function deployment

The function directory contains the Python function,
host configuration and deployment dependencies.

The Function App uses a system-assigned managed identity
with storage access permissions.

Required connection settings:

- Lake__blobServiceUri
- Lake__queueServiceUri

An Event Grid subscription connects BlobCreated events
under streaming-sink/windows/ to inspect_windows.

## 9. Testing

Synthetic test records were used to verify alert behaviour.

- 0.42: Normal
- 0.89: Alert
- 0.75: Normal

Synthetic test files are excluded from replay validation.

## 10. Security and resource management

Connection strings and credentials must remain outside
the repository.

Stream Analytics should be stopped after testing.
Event Hubs resources should be removed after capturing
the required demonstration and evidence.
