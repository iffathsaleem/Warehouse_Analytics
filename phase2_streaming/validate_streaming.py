import json
import os
import pandas as pd
from azure.identity import AzureCliCredential
from azure.storage.blob import BlobServiceClient

# Storage configuration
ACCOUNT = os.environ["WAREHOUSE_STORAGE_ACCOUNT"]
CONTAINER = "streaming-sink"
THRESHOLD = 0.75

# Authenticate using Azure CLI
credential = AzureCliCredential()

service = BlobServiceClient(
    account_url=f"https://{ACCOUNT}.blob.core.windows.net",
    credential=credential
)

container = service.get_container_client(CONTAINER)

records = []

# Read aggregated streaming output
for blob in container.list_blobs(name_starts_with="windows/"):

    if not blob.name.endswith(".json"):
        continue

    # Exclude synthetic testing files
    if blob.name.startswith("windows/testing/"):
        continue

    print("Reading:", blob.name)

    content = container.download_blob(
        blob.name
    ).readall().decode("utf-8-sig")

    for line in content.splitlines():
        if line.strip():
            records.append(json.loads(line))

if not records:
    raise ValueError("No streaming output found")

df = pd.DataFrame(records)

df.columns = df.columns.str.lower()

# Validate streaming output
print("\nSTREAMING OUTPUT VALIDATION")

print("Aggregated records:", len(df))
print("Original events:", df["eventvolume"].sum())
print("Unique warehouses:", df["category"].nunique())
print("Unique windows:", df["windowend"].nunique())

print("\nEVENTS PER WAREHOUSE")

print(df.groupby("category")["eventvolume"].sum())

# Validate this coursework replay
assert df["eventvolume"].sum() == 2500
assert df["category"].nunique() == 3
assert not df.duplicated(
    ["category", "windowend"]
).any()

# Apply coursework-defined alert threshold
alerts = df[df["avgmetricvalue"] > THRESHOLD]

print("\nALERT ANALYSIS")
print("Alert windows:", len(alerts))
print("Normal windows:", len(df) - len(alerts))

print(alerts.to_string(index=False))

# Warehouse summary
summary = df.groupby("category").agg(
    total_events=("eventvolume", "sum"),
    total_windows=("windowend", "count"),
    mean_window_metric=("avgmetricvalue", "mean"),
    maximum_metric=("avgmetricvalue", "max"),
    maximum_latency=("maxlatencyms", "max")
)

print("\nWAREHOUSE SUMMARY")
print(summary.to_string())

# Save validation evidence
df.to_csv("streaming_results.csv", index=False)

alerts.to_csv("streaming_alerts.csv", index=False)

summary.to_csv("warehouse_summary.csv")

print("\nStreaming validation successful")
