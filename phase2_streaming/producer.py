import asyncio
import csv
import json
import os
import sys
from pathlib import Path

from datetime import datetime, timezone, timedelta

from azure.eventhub import EventData
from azure.eventhub.aio import EventHubProducerClient


# Replay configuration

EVENT_RATE = 10
EVENT_TYPES = ["rfid_scan", "pick", "pack"]


# Load original Silver observations

def load_records():

    with open(
        Path(__file__).resolve().parents[1] / "data" / "history.csv",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        records = list(csv.DictReader(file))

    # Sort by original timestamp and record ID

    records.sort(
        key=lambda row: (
            datetime.fromisoformat(
                row["event_timestamp"].replace("Z", "+00:00")
            ),
            row["record_id"]
        )
    )

    assert len(records) == 2500

    assert len({
        row["record_id"] for row in records
    }) == len(records)

    return records


# Convert an original observation into a replay event

def create_event(row, index, replay_start):

    stock = float(row["Current_Stock_Level"])

    capacity = float(row["Stock_Capacity"])

    delay = float(row["Transport_Delay_sec"])

    # Reject invalid capacity or negative delay

    if capacity <= 0 or delay < 0:
        return None

    # Calculate stock risk

    risk = 1 - (stock / capacity)

    # Clip risk between zero and one

    risk = max(0.0, min(1.0, risk))

    # Assign deterministic event types

    if risk > 0.75:
        event_type = "alert"
    else:
        event_type = EVENT_TYPES[index % 3]

    # Generate adjusted replay timestamp

    replay_time = replay_start + timedelta(
        seconds=index / EVENT_RATE
    )

    # Construct the seven required JSON fields

    event = {
        "event_id": "replay-" + row["record_id"],
        "product_id": row["product_id"],
        "category": row["category"],
        "event_type": event_type,
        "metric_value": risk,
        "latency_ms": round(delay * 1000),
        "event_timestamp": replay_time.isoformat()
    }

    return event


# Asynchronous Event Hub producer

async def run():

    records = load_records()

    connection = os.environ["EH_SEND"]

    event_hub = os.environ["EH_NAME"]

    producer = EventHubProducerClient.from_connection_string(
        conn_str=connection,
        eventhub_name=event_hub,
        retry_total=3
    )

    sent = 0
    skipped = 0

    async with producer:

        # Initialise the Event Hub connection

        await producer.create_batch()

        replay_start = datetime.now(timezone.utc)

        loop = asyncio.get_running_loop()

        start_time = loop.time()

        print("Starting warehouse event replay")
        print("Replay start:", replay_start.isoformat())
        print("Total source records:", len(records))
        print("Target event rate:", EVENT_RATE)

        try:

            for row in records:

                event = create_event(
                    row,
                    sent,
                    replay_start
                )

                if event is None:
                    skipped += 1
                    continue

                # Control replay speed

                scheduled_time = (
                    start_time + sent / EVENT_RATE
                )

                await asyncio.sleep(
                    max(0, scheduled_time - loop.time())
                )

                # Send JSON event

                try:

                    await producer.send_batch([
                        EventData(
                            json.dumps(event, allow_nan=False)
                        )
                    ])

                except Exception as error:

                    print("Failed event:", event["event_id"])

                    print("Error type:", type(error).__name__)

                    raise

                sent += 1

                # Display the first event

                if sent == 1:

                    print("First event:")

                    print(json.dumps(event, indent=4))

                # Display progress every 50 events

                if sent % 50 == 0:

                    elapsed = loop.time() - start_time

                    print(
                        f"Sent: {sent} | "
                        f"Rate: {sent / elapsed:.2f} events/sec",
                        flush=True
                    )

        finally:

            elapsed = loop.time() - start_time

            print("Total events sent:", sent)
            print("Skipped records:", skipped)
            print("Duration:", round(elapsed, 2), "seconds")


# Offline preview without sending events

def preview():

    records = load_records()

    replay_start = datetime.now(timezone.utc)

    print("OFFLINE EVENT PREVIEW")
    print("Source records:", len(records))

    for index, row in enumerate(records[:3]):

        event = create_event(
            row,
            index,
            replay_start
        )

        print(json.dumps(event, indent=4))


# Program entry point

if __name__ == "__main__":

    if "--send" in sys.argv:

        try:
            asyncio.run(run())

        except KeyboardInterrupt:
            print("Producer stopped safely.")

    else:
        preview()
