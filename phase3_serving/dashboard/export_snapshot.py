from pathlib import Path
import pandas as pd

data = Path(__file__).resolve().parents[2] / "data"
snapshot = pd.read_csv(data / "snapshot.csv")
fields = ["product_id", "category", "primary_metric", "secondary_metric", "target_label"]
products = snapshot[fields].copy()
products.insert(0, "id", products["product_id"])
if products.isna().any().any() or not products["id"].is_unique:
    raise ValueError("Expected complete rows with a unique ID per product")
output = data / "gold_snapshot.parquet"
products.to_parquet(output, engine="pyarrow", index=False)
print(f"Exported {len(products)} products to {output}")
