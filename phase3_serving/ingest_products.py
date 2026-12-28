import os
import json
import time
from pathlib import Path
from azure.cosmos import CosmosClient
from azure.cosmos.exceptions import CosmosHttpResponseError

# Define input file
BASE_DIR = Path(__file__).resolve().parent
INPUT_FILE = BASE_DIR / "products.json"

# Establish Cosmos DB connection
client = CosmosClient(
    os.environ["COSMOS_ENDPOINT"],
    credential=os.environ["COSMOS_KEY"]
)

database = client.get_database_client(
    os.environ["COSMOS_DATABASE"]
)

container = database.get_container_client(
    os.environ["COSMOS_CONTAINER"]
)

# Load prepared product documents
with open(INPUT_FILE, "r", encoding="utf-8") as file:
    documents = json.load(file)

# Validate documents before ingestion
required_fields = {
    "id",
    "product_id",
    "category",
    "primary_metric",
    "secondary_metric",
    "target_label"
}

assert len(documents) == 100
assert len({doc["id"] for doc in documents}) == 100

for doc in documents:
    assert required_fields.issubset(doc)
    assert doc["id"] == doc["product_id"]

assert container.read()["partitionKey"]["paths"] == [
    "/product_id"
]

print("COSMOS DB PRODUCT INGESTION")
print("---------------------------")
print("Database:", database.id)
print("Container:", container.id)
print("Source documents:", len(documents))

successful = 0
failed = 0

start_time = time.perf_counter()

# Upsert product documents
for doc in documents:

    try:
        container.upsert_item(body=doc)

        successful += 1

        if successful % 10 == 0:
            print("Documents upserted:", successful)

    except CosmosHttpResponseError as error:

        failed += 1

        print("Failed product:", doc["product_id"])
        print("Status code:", error.status_code)

elapsed = time.perf_counter() - start_time

# Verify stored document count
query = "SELECT VALUE COUNT(1) FROM c"

stored_count = list(
    container.query_items(
        query=query,
        enable_cross_partition_query=True
    )
)[0]

print("\nINGESTION SUMMARY")
print("---------------------------")
print("Source documents:", len(documents))
print("Successful upserts:", successful)
print("Failed upserts:", failed)
print("Stored documents:", stored_count)
print("Duration:", round(elapsed, 2), "seconds")

assert successful == 100
assert failed == 0
assert stored_count == 100

print("\nCosmos DB ingestion successful")
