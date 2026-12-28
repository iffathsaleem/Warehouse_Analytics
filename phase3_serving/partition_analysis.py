import os
import pandas as pd
from azure.cosmos import CosmosClient

# Connect to Cosmos DB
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

# Retrieve actual stored documents
query = """
SELECT c.id, c.product_id, c.category
FROM c
"""

documents = list(
    container.query_items(
        query=query,
        enable_cross_partition_query=True
    )
)

df = pd.DataFrame(documents)

assert len(df) == 100
assert df["product_id"].nunique() == 100
assert df["category"].nunique() == 3

print("PARTITION KEY ANALYSIS")
print("----------------------")
print("Total documents:", len(df))

# Analyse candidate partition keys
def analyse_key(field):

    counts = df[field].value_counts()

    return {
        "partition_key": "/" + field,
        "cardinality": len(counts),
        "minimum_documents": counts.min(),
        "maximum_documents": counts.max(),
        "mean_documents": round(counts.mean(), 4),
        "standard_deviation": round(counts.std(ddof=0), 4),
        "max_to_mean_ratio": round(
            counts.max() / counts.mean(), 4
        ),
        "largest_key_percentage": round(
            counts.max() / len(df) * 100, 2
        )
    }

results = pd.DataFrame([
    analyse_key("product_id"),
    analyse_key("category")
])

print("\nPRODUCT ID DISTRIBUTION")
print("-----------------------")

product_counts = df["product_id"].value_counts()

print("Unique product IDs:", len(product_counts))
print("Minimum documents:", product_counts.min())
print("Maximum documents:", product_counts.max())

print("\nCATEGORY DISTRIBUTION")
print("---------------------")

category_counts = df["category"].value_counts()

print(category_counts.to_string())

print("\nCATEGORY PERCENTAGES")

print(
    (category_counts / len(df) * 100)
    .round(2)
    .to_string()
)

print("\nPARTITION KEY COMPARISON")
print("------------------------")

print(
    results.set_index("partition_key")
    .transpose()
    .to_string()
)

# Save analysis results
results.to_csv(
    "partition_analysis.csv",
    index=False
)

print("\nConfigured partition key:",
      container.read()["partitionKey"]["paths"])

print("\nPartition analysis completed successfully")
