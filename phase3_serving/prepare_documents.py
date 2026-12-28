import json
import pandas as pd
from pathlib import Path

# Define file paths
BASE_DIR = Path(__file__).resolve().parent
SOURCE_FILE = BASE_DIR.parent / "data" / "snapshot.csv"
OUTPUT_FILE = BASE_DIR / "products.json"


def prepare_documents():

    # Load Phase 1 product snapshot
    df = pd.read_csv(SOURCE_FILE)

    required_fields = [
        "product_id",
        "category",
        "primary_metric",
        "secondary_metric",
        "target_label"
    ]

    # Validate source dataset
    assert len(df) == 100
    assert df["product_id"].nunique() == 100
    assert df[required_fields].isnull().sum().sum() == 0
    assert df["target_label"].isin([0, 1]).all()

    documents = []

    # Convert each product into a JSON document
    for row in df.itertuples(index=False):

        document = {
            "id": str(row.product_id),
            "product_id": str(row.product_id),
            "category": str(row.category),
            "primary_metric": float(row.primary_metric),
            "secondary_metric": float(row.secondary_metric),
            "target_label": int(row.target_label)
        }

        documents.append(document)

    # Validate document identifiers
    assert len(documents) == 100

    assert len({
        doc["id"] for doc in documents
    }) == 100

    assert all(
        len(doc) == 6 for doc in documents
    )

    # Save prepared JSON documents
    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(
            documents,
            file,
            indent=4,
            allow_nan=False
        )

    print("COSMOS DB DOCUMENT PREPARATION")
    print("--------------------------------")

    print("Documents created:", len(documents))
    print("Fields per document:", len(documents[0]))
    print("Unique document IDs:",
          len({doc["id"] for doc in documents}))

    print("\nFIRST THREE DOCUMENTS")

    for document in documents[:3]:
        print(json.dumps(document, indent=4))

    print("\nOutput file:", OUTPUT_FILE)
    print("Document preparation successful")

    return documents


if __name__ == "__main__":
    prepare_documents()
