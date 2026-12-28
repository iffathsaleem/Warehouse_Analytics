import os
import time
import pandas as pd
from azure.cosmos import CosmosClient

# Connect to Azure Cosmos DB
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

PRODUCT_ID = "P100"
THRESHOLD = 300
REPETITIONS = 3

results = []

print("COSMOS DB RU BENCHMARKING")
print("-------------------------")
print("Database:", database.id)
print("Container:", container.id)
print("Product:", PRODUCT_ID)
print("Secondary metric threshold:", THRESHOLD)

# Benchmark an individual operation
def benchmark(name, operation, run):

    charges = []

    # Capture SDK-reported request charges
    def capture_charge(headers, body):
        charge = headers.get("x-ms-request-charge")

        if charge is not None:
            charges.append(float(charge))

    start = time.perf_counter()

    documents = operation(capture_charge)

    elapsed = (time.perf_counter() - start) * 1000

    if not charges:
        raise RuntimeError(
            "No RU charge received for " + name
        )

    total_ru = sum(charges)

    results.append({
        "operation": name,
        "run": run,
        "documents_returned": len(documents),
        "request_units": total_ru,
        "duration_ms": elapsed
    })

    print("\nOperation:", name)
    print("Run:", run)
    print("Documents returned:", len(documents))
    print("Request charge:", round(total_ru, 4), "RU")
    print("Duration:", round(elapsed, 2), "ms")

    return documents


# A - Point read using ID and partition key
def point_read(hook):

    document = container.read_item(
        item=PRODUCT_ID,
        partition_key=PRODUCT_ID,
        response_hook=hook
    )

    return [document]


# B - Projected single-partition query
def single_partition(hook):

    query = """
    SELECT c.id, c.primary_metric, c.secondary_metric
    FROM c
    WHERE c.product_id = @product
    """

    return list(
        container.query_items(
            query=query,
            parameters=[
                {
                    "name": "@product",
                    "value": PRODUCT_ID
                }
            ],
            partition_key=PRODUCT_ID,
            response_hook=hook
        )
    )


# C - Cross-partition query
def cross_partition(hook):

    query = """
    SELECT c.id, c.primary_metric, c.secondary_metric
    FROM c
    WHERE c.secondary_metric > @threshold
    """

    return list(
        container.query_items(
            query=query,
            parameters=[
                {
                    "name": "@threshold",
                    "value": THRESHOLD
                }
            ],
            enable_cross_partition_query=True,
            response_hook=hook
        )
    )


# Execute each benchmark three times
for run in range(1, REPETITIONS + 1):

    print("\n============================")
    print("BENCHMARK RUN", run)
    print("============================")

    a = benchmark("Point read", point_read, run)

    b = benchmark(
        "Single-partition query",
        single_partition,
        run
    )

    c = benchmark(
        "Cross-partition query",
        cross_partition,
        run
    )

    # Validate returned results
    assert len(a) == 1
    assert len(b) == 1
    assert a[0]["id"] == PRODUCT_ID
    assert b[0]["id"] == PRODUCT_ID

    assert all(
        item["secondary_metric"] > THRESHOLD
        for item in c
    )

# Create results table
df = pd.DataFrame(results)

print("\nDETAILED BENCHMARK RESULTS")
print("--------------------------")

print(df.round(4).to_string(index=False))

# Calculate average performance
summary = df.groupby("operation").agg(
    runs=("run", "count"),
    average_ru=("request_units", "mean"),
    minimum_ru=("request_units", "min"),
    maximum_ru=("request_units", "max"),
    average_duration_ms=("duration_ms", "mean"),
    documents_returned=("documents_returned", "mean")
)

print("\nAVERAGE RU COMPARISON")
print("---------------------")

print(summary.round(4).to_string())

# Save experimental evidence
df.to_csv("ru_benchmark_results.csv", index=False)

summary.to_csv("ru_benchmark_summary.csv")

print("\nTotal benchmark operations:", len(df))
print("Total RUs consumed:",
      round(df["request_units"].sum(), 4))

print("\nRU benchmarking completed successfully")
