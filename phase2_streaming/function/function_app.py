import logging
import json
import azure.functions as func

app = func.FunctionApp()

ALERT_THRESHOLD = 0.75


@app.blob_trigger(
    arg_name="blob",
    path="streaming-sink/{name}",
    connection="Lake",
    source="EventGrid"
)
def inspect_windows(blob: func.InputStream):

    logging.info(
        "Processing streaming file: %s",
        blob.name
    )

    processed = 0
    alerts = 0
    invalid = 0

    content = blob.read().decode("utf-8-sig")

    for line_number, line in enumerate(
        content.splitlines(), start=1
    ):

        if not line.strip():
            continue

        try:
            row = {
                key.lower(): value
                for key, value in json.loads(line).items()
            }

            warehouse = row["category"]
            window_end = row["windowend"]
            event_volume = int(row["eventvolume"])
            risk = float(row["avgmetricvalue"])
            latency = float(row["maxlatencyms"])

            if not 0 <= risk <= 1:
                raise ValueError("Invalid metric value")

            alert = risk > ALERT_THRESHOLD

            result = {
                "warehouse": warehouse,
                "window_end": window_end,
                "event_volume": event_volume,
                "average_metric": risk,
                "max_latency_ms": latency,
                "threshold": ALERT_THRESHOLD,
                "alert": alert,
                "source_blob": blob.name
            }

            if alert:
                logging.warning(
                    "WAREHOUSE ALERT: %s",
                    json.dumps(result)
                )
                alerts += 1

            else:
                logging.info(
                    "NORMAL WINDOW: %s",
                    json.dumps(result)
                )

            processed += 1

        except (
            ValueError,
            KeyError,
            TypeError,
            AttributeError
        ) as error:

            invalid += 1

            logging.error(
                "Invalid record in %s at line %s: %s",
                blob.name,
                line_number,
                str(error)
            )

    logging.info(
        "Processing complete. Windows: %s, Alerts: %s, Invalid: %s",
        processed,
        alerts,
        invalid
    )
