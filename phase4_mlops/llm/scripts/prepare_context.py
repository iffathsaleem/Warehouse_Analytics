import csv
import json
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]

config = json.loads(
    (ROOT / "config/settings.json").read_text()
)

source = ROOT.parent.parent / "data" / "history.csv"

with source.open(encoding="utf-8-sig") as f:
    rows = [
        r for r in csv.DictReader(f)
        if r["Warehouse_ID"] == config["warehouse_id"]
        and r["accepted"].lower() == "true"
    ]

rows.sort(key=lambda r: r["event_timestamp"])
rows = rows[-config["record_limit"]:]

if len(rows) != 10:
    raise ValueError("Expected exactly 10 records")

records = []

for r in rows:
    stock = int(float(r["Current_Stock_Level"]))
    demand = int(float(r["Actual_Demand"]))
    capacity = int(float(r["Stock_Capacity"]))

    records.append({
        "product_id": r["product_id"],
        "event_timestamp": r["event_timestamp"],
        "Current_Stock_Level": stock,
        "Stock_Capacity": capacity,
        "Temperature_C": float(r["Temperature_C"]),
        "Transport_Delay_sec": float(r["Transport_Delay_sec"]),
        "Actual_Demand": demand,
        "inventory_status": (
            "shortage" if demand > stock else "sufficient"
        ),
        "shortage_units": max(0, demand - stock),
        "above_capacity": stock > capacity
    })

shortages = [
    r for r in records if r["shortage_units"] > 0
]

context = {
    "warehouse_id": config["warehouse_id"],
    "record_count": len(records),
    "selection": "Latest 10 accepted historical records",
    "records": records,
    "aggregates": {
        "average_stock": round(mean(
            r["Current_Stock_Level"] for r in records), 2),
        "average_capacity": round(mean(
            r["Stock_Capacity"] for r in records), 2),
        "average_temperature_c": round(mean(
            r["Temperature_C"] for r in records), 2),
        "average_delay_seconds": round(mean(
            r["Transport_Delay_sec"] for r in records), 2),
        "shortage_count": len(shortages),
        "sufficient_count": len(records) - len(shortages),
        "shortage_products": [
            r["product_id"] for r in shortages
        ],
        "total_shortage_units": sum(
            r["shortage_units"] for r in records),
        "above_capacity_count": sum(
            r["above_capacity"] for r in records)
    }
}

output = ROOT / "docs/summary_context.json"
output.write_text(json.dumps(context, indent=2))

print("Summary context created successfully")
print("Warehouse:", context["warehouse_id"])
print("Records:", len(records))
print(json.dumps(context["aggregates"], indent=2))
