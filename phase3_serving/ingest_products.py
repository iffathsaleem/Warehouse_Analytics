"""Bounded concurrent upserts for the coursework product snapshot."""

import argparse
import asyncio
import json
import math
import os
import time
from pathlib import Path

from azure.core.exceptions import AzureError
from azure.cosmos.aio import CosmosClient

INPUT_FILE = Path(__file__).with_name("products.json")
FIELDS = {
    "id",
    "product_id",
    "category",
    "primary_metric",
    "secondary_metric",
    "target_label",
}


def validate(documents):
    if not isinstance(documents, list) or not 1 <= len(documents) <= 1000:
        raise ValueError("Expected 1 to 1000 product documents")
    seen = set()
    for i, doc in enumerate(documents):
        if not isinstance(doc, dict) or set(doc) != FIELDS:
            raise ValueError(f"Invalid fields at row {i}")
        key = doc["id"]
        if (
            not isinstance(key, str)
            or not key.strip()
            or key != doc["product_id"]
            or key in seen
        ):
            raise ValueError(f"Invalid or duplicate product ID at row {i}")
        seen.add(key)
        if not isinstance(doc["category"], str) or not doc["category"].strip():
            raise ValueError(f"Missing warehouse at row {i}")
        for field in ("primary_metric", "secondary_metric"):
            value = doc[field]
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"Invalid {field} at row {i}")
        if type(doc["target_label"]) is not int or doc["target_label"] not in (0, 1):
            raise ValueError(f"Invalid target at row {i}")


async def ingest(container, documents, concurrency=5):
    validate(documents)
    if not 1 <= concurrency <= 20:
        raise ValueError("Concurrency must be between 1 and 20")
    properties = await container.read()
    if properties["partitionKey"]["paths"] != ["/product_id"]:
        raise ValueError("Expected /product_id partition key")

    slots = asyncio.Semaphore(concurrency)

    async def write(doc):
        async with slots:
            try:
                await container.upsert_item(body=doc)
            except AzureError as exc:
                print(
                    "Failed product:",
                    doc["id"],
                    type(exc).__name__,
                    getattr(exc, "status_code", None),
                )
                return False
            return True

    print("Source documents:", len(documents), "Concurrency limit:", concurrency)
    start = time.perf_counter()
    outcomes = await asyncio.gather(*(write(doc) for doc in documents))
    elapsed = time.perf_counter() - start
    failed = outcomes.count(False)
    print("Successful upserts:", sum(outcomes))
    print("Failed upserts:", failed)
    print(f"Write duration: {elapsed:.3f} seconds")
    if failed:
        raise RuntimeError("Partial ingestion. Review failed IDs before retrying.")

    expected = {doc["id"]: doc for doc in documents}
    query = (
        "SELECT c.id, c.product_id, c.category, c.primary_metric, "
        "c.secondary_metric, c.target_label FROM c"
    )
    verified = set()
    count = 0
    async for row in container.query_items(query=query):
        count += 1
        if row == expected.get(row["id"]):
            verified.add(row["id"])
    print("Stored documents:", count, "Verified:", len(verified))
    if len(verified) != len(expected) or count != len(expected):
        raise RuntimeError("Stored data differs from the dedicated product snapshot")
    print("Cosmos DB ingestion successful")


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--concurrency", type=int, default=5)
    args = parser.parse_args()
    documents = json.loads(INPUT_FILE.read_text(encoding="utf-8"))
    async with CosmosClient(
        os.environ["COSMOS_ENDPOINT"], credential=os.environ["COSMOS_KEY"]
    ) as client:
        db = client.get_database_client(os.environ["COSMOS_DATABASE"])
        container = db.get_container_client(os.environ["COSMOS_CONTAINER"])
        print("Database:", db.id, "Container:", container.id)
        await ingest(container, documents, args.concurrency)


if __name__ == "__main__":
    asyncio.run(main())
