# Databricks notebook source
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from IPython.display import display

import csv
import io
import os
import hashlib
import time

from delta.tables import DeltaTable
from pyspark.sql import functions as F, Window, SparkSession

# COMMAND ----------

spark = SparkSession.builder.getOrCreate()
account = os.environ["WAREHOUSE_STORAGE_ACCOUNT"]
host = account + ".dfs.core.windows.net"
spark.conf.set("spark.sql.session.timeZone", "UTC")
def root(c):
    return f"abfss://{c}@{host}/"
raw = root("bronze") + "raw/warehouse_iot_dataset.csv"
silver = root("silver") + "records"
gold = root("gold")
print(spark.sparkContext.parallelize([1, 2]).sum())
print(spark.read.format("binaryFile").load(raw).select("length").first())

# COMMAND ----------

file = spark.read.format("binaryFile").load(raw).select("content").first()
data = bytes(file.content)
digest = hashlib.sha256(data).hexdigest()
reader = csv.reader(io.StringIO(data.decode("utf-8-sig")))
header = next(reader)
rows = [r for r in reader if r]
assert rows, "Empty CSV"
required = set("""Product_ID Warehouse_ID Section_ID Timestamp Current_Stock_Level
Stock_Capacity Temperature_C Humidity_% Order_Quantity Order_Fulfillment_Time_sec
Transport_Delay_sec Actual_Demand Target""".split())
print(header, len(rows), digest, rows[0])
assert not required.difference(header), required.difference(header)
assert len(set(header)) == len(header) and all(len(r) == len(header) for r in rows)
bronze = (spark.createDataFrame([(str(i), *r) for i, r in enumerate(rows, 1)],
["source_row"] + header)
.withColumn("source_file", F.lit(raw))
.withColumn("source_sha256", F.lit(digest))
.withColumn("publisher", F.lit("colabsss"))
.withColumn("ingest_timestamp", F.current_timestamp()))
bp = root("bronze") + "observations"
if DeltaTable.isDeltaTable(spark, bp):
    print("Bronze Delta table already exists.")
    bronze = spark.read.format("delta").load(bp)
else:
    bronze.write.format("delta").save(bp)
    print("Bronze Delta table created successfully.")

print("Bronze records:", bronze.count())

# COMMAND ----------

bronze_check = (
    spark.read
    .format("delta")
    .load(bp)
)

print("Bronze record count:", bronze_check.count())

print("Bronze column count:", len(bronze_check.columns))

print("Bronze storage path:", bp)

display(bronze_check.limit(10))

# COMMAND ----------

b = spark.read.format("delta").load(bp)
nums = ["Current_Stock_Level", "Stock_Capacity", "Temperature_C", "Humidity_%",
"Order_Quantity", "Order_Fulfillment_Time_sec", "Transport_Delay_sec", "Actual_Demand"]
s = (b.withColumnRenamed("Product_ID", "source_Product_ID")
.withColumn("record_id", F.concat_ws("-", "source_sha256", "source_row"))
.withColumn("product_id", F.trim("source_Product_ID"))
.withColumn("category", F.trim("Warehouse_ID"))
.withColumn("event_timestamp", F.expr("try_cast(Timestamp as timestamp)"))
.withColumn("target_label", F.expr("try_cast(Target as double)")))
for n in nums:
    s = s.withColumn("raw_" + n, F.col(n)).withColumn(n, F.expr(f"try_cast(`{n}` as double)"))
ok = ((F.length("product_id") > 0) & (F.length("category") > 0) &
    F.col("event_timestamp").isNotNull() & F.col("target_label").isin(0, 1))
for n in nums:
    ok = ok & (F.abs(F.col(n)) < float("inf"))
s = s.withColumn("accepted", F.coalesce(ok, F.lit(False)))
s.groupBy("accepted").count().show()
s.filter("not accepted").show(3)
print("Bronze", b.count(), "Rejected", s.filter("not accepted").count())
s = (s.filter("accepted").withColumn("target_label", F.col("target_label").cast("int"))
    .withColumn("primary_metric", F.col("Current_Stock_Level"))
    .withColumn("secondary_metric", F.col("Order_Fulfillment_Time_sec"))
    .withColumn("scd_value", F.col("primary_metric"))
    .withColumn("above_capacity", F.expr("primary_metric > Stock_Capacity"))
    .withColumn("summary_context", F.expr("""concat('Warehouse ',category,' section ',coalesce(Section_ID,'unknown'),
' stock ',primary_metric,' capacity ',Stock_Capacity,' temperature C ',Temperature_C,
' delay seconds ',Transport_Delay_sec, ' target ',target_label,
if(above_capacity,' overflow',''))""")))
assert s.count() == s.select("record_id").distinct().count() > 0
s.groupBy("category", "above_capacity", "target_label").count().show(100)
print("Silver", s.count(), "Unique", s.select("record_id").distinct().count())

if DeltaTable.isDeltaTable(spark, silver):

    print("Silver Delta table already exists.")

    s = spark.read.format("delta").load(silver)

else:

    (
        s.write
        .format("delta")
        .partitionBy("category")
        .save(silver)
    )

    print("Silver Delta table created successfully.")

print("Silver records:", s.count())

# COMMAND ----------

silver_check = (
    spark.read
    .format("delta")
    .load(silver)
)

print("Silver record count:", silver_check.count())

print("Silver storage path:", silver)

print("Silver schema:")

silver_check.printSchema()


display(
    silver_check.select(
        "record_id",
        "product_id",
        "category",
        "primary_metric",
        "secondary_metric",
        "target_label",
        "event_timestamp",
        "summary_context",
        "scd_value"
    ).limit(10)
)


display(
    silver_check.groupBy("category")
    .count()
    .orderBy("category")
)

# COMMAND ----------

s = spark.read.format("delta").load(silver)

g = s.groupBy("category", "product_id").agg(
    F.count("*").alias("records"),
    F.avg("primary_metric").alias("mean_units"),
    F.avg("secondary_metric").alias("mean_seconds"),
    F.avg("target_label").alias("positive_rate")
)

display(g.limit(20))

print("Silver records:", s.count())
print("Gold groups:", g.count())

print(
    "Total aggregated records:",
    g.agg(F.sum("records")).first()[0]
)

assert g.agg(F.sum("records")).first()[0] == s.count()

gold_path = gold + "metrics"

if DeltaTable.isDeltaTable(spark, gold_path):

    print("Gold Delta table already exists.")

    g = spark.read.format("delta").load(gold_path)

else:

    g.write.format("delta").save(gold_path)

    print("Gold Delta table created successfully.")

print("Gold groups:", g.count())

# COMMAND ----------

gold_check = (
    spark.read
    .format("delta")
    .load(gold + "metrics")
)


print("Gold groups:", gold_check.count())

print(
    "Total aggregated records:",
    gold_check.agg(F.sum("records")).first()[0]
)

print("Gold storage path:", gold + "metrics")


assert gold_check.count() == 300

assert gold_check.agg(F.sum("records")).first()[0] == 2500


display(
    gold_check.orderBy(
        "category",
        "product_id"
    ).limit(20)
)

print("Gold Delta table verified successfully.")

# COMMAND ----------

z = s.filter(
    (F.col("category") == "W1") &
    (F.col("product_id") == "P182")
)

print("Original Silver observations:")

display(
    z.select(
        "primary_metric",
        "secondary_metric",
        "target_label"
    )
)

print("Gold aggregation:")

display(
    gold_check.filter(
        (F.col("category") == "W1") &
        (F.col("product_id") == "P182")
    )
)

# COMMAND ----------

order = Window.partitionBy("product_id").orderBy(
    F.desc("event_timestamp"),
    F.desc("record_id")
)

latest = (
    s.withColumn(
        "rn",
        F.row_number().over(order)
    )
    .filter("rn = 1")
)

dim = gold + "Dim_ProductState"

base = latest.select(
    "product_id",
    "scd_value",
    F.col("event_timestamp").alias("valid_from"),
    F.lit(None).cast("timestamp").alias("valid_to"),
    F.lit(True).alias("is_current"),
    F.lit(False).alias("synthetic")
)

if DeltaTable.isDeltaTable(spark, dim):

    print("Dim_ProductState already exists.")
    print("Existing historical records preserved.")

else:

    base.write.format("delta").save(dim)

    print("Initial product dimension created successfully.")


print("Total unique products:", base.count())

print("Dimension storage path:", dim)

display(
    base.orderBy("product_id").limit(20)
)

# COMMAND ----------

changes = (
    base.orderBy("product_id")
    .limit(500)
    .select(
        "product_id",
        (F.col("scd_value") + 1).alias("new_stock"),
        F.expr(
            "valid_from + interval 1 day"
        ).alias("changed_at")
    )
)

table = DeltaTable.forPath(spark, dim)

actual = (
    changes.join(
        table.toDF().filter("is_current"),
        "product_id"
    )
    .filter(
        "new_stock <> scd_value AND changed_at > valid_from"
    )
    .select(
        "product_id",
        "new_stock",
        "changed_at"
    )
)

staged = actual.withColumn(
    "k",
    F.col("product_id")
).unionByName(
    actual.withColumn(
        "k",
        F.lit(None).cast("string")
    )
)

(
    table.alias("t")
    .merge(
        staged.alias("u"),
        "t.product_id = u.k AND t.is_current"
    )
    .whenMatchedUpdate(
        set={
            "valid_to": "u.changed_at",
            "is_current": "false"
        }
    )
    .whenNotMatchedInsert(
        values={
            "product_id": "u.product_id",
            "scd_value": "u.new_stock",
            "valid_from": "u.changed_at",
            "valid_to": "NULL",
            "is_current": "true",
            "synthetic": "true"
        }
    )
    .execute()
)


h = table.toDF()


print("Original products:", base.count())

print("Total historical records:", h.count())

print(
    "Active records:",
    h.filter("is_current").count()
)

print(
    "Expired records:",
    h.filter("NOT is_current").count()
)

print(
    "Synthetic records:",
    h.filter("synthetic").count()
)


assert h.count() == base.count() + changes.count()


assert (
    h.filter("is_current")
    .select("product_id")
    .distinct()
    .count()
    == base.count()
)

assert not (
    h.filter("is_current")
    .groupBy("product_id")
    .count()
    .filter("count <> 1")
    .take(1)
)


display(
    h.orderBy(
        "product_id",
        "valid_from"
    ).limit(20)
)

display(
    table.history(2).select(
        "version",
        "operation",
        "operationMetrics"
    )
)

# COMMAND ----------

# Verify individual product history

display(
    h.filter(
        F.col("product_id") == "P100"
    ).orderBy("valid_from")
)

# Verify validity periods

assert not h.filter(
    "is_current <> (valid_to IS NULL)"
).take(1)

# Verify Delta transaction history

display(
    table.history(2).select(
        "version",
        "operation",
        "operationMetrics"
    )
)

print("SCD Type 2 validation successful.")

# COMMAND ----------

x = s.select(
    "category",
    "Section_ID",
    "primary_metric",
    "Stock_Capacity"
)


r = (
    x.rdd
    .filter(
        lambda a: a[3] > 0
        and a[2] / a[3] < 0.25
    )
    .map(
        lambda a: ((a[0], a[1]), 1)
    )
    .reduceByKey(
        lambda a, b: a + b
    )
)

q = (
    x.filter(
        "Stock_Capacity > 0 AND "
        "try_divide(primary_metric, Stock_Capacity) < 0.25"
    )
    .groupBy(
        "category",
        "Section_ID"
    )
    .count()
)

print("RDD LINEAGE")

print(r.toDebugString().decode("utf-8"))


print("DATAFRAME EXECUTION PLAN")

q.explain(extended=True)

for i in range(3):

    start = time.perf_counter()

    rdd_result = dict(r.collect())

    middle = time.perf_counter()

    df_result = {
        (row[0], row[1]): row[2]
        for row in q.collect()
    }

    end = time.perf_counter()

    print("Run:", i + 1)

    print("RDD time:", round(middle - start, 4))

    print("DataFrame time:", round(end - middle, 4))

    print("Number of groups:", len(rdd_result))

    assert rdd_result == df_result

print("Both implementations produce identical results.")

display(
    q.orderBy("category", "Section_ID")
)

# COMMAND ----------

print("RDD LINEAGE")

print(r.toDebugString().decode("utf-8"))

# COMMAND ----------

print("DATAFRAME EXECUTION PLAN")

q.explain(extended=True)

# COMMAND ----------

def export(frame, name):

    export_path = gold + "exports/" + name

    expected_count = frame.count()

    (
        frame.coalesce(1)
        .write
        .mode("ignore")
        .option("header", True)
        .option("escape", chr(34))
        .option(
            "timestampFormat",
            "yyyy-MM-dd'T'HH:mm:ss.SSSSSSXXX"
        )
        .csv(export_path)
    )


    saved = (
        spark.read
        .option("header", True)
        .csv(export_path)
    )

    saved_count = saved.count()

    assert saved_count == expected_count, (
        f"{name}: exported record count mismatch"
    )

    assert saved.columns == frame.columns, (
        f"{name}: exported column mismatch"
    )

    print(name, saved_count, "records verified")

# Prepare historical records

history = s.orderBy(
    "event_timestamp",
    "record_id"
)


features = [
    "Warehouse_ID",
    "Section_ID",
    *nums,
    "Target"
]

# Select original observations

ml = s.orderBy(
    "event_timestamp",
    "record_id"
).limit(10000)

# Display target distribution

ml.groupBy("Target").count().show()

# Calculate chronological split boundaries

times = [
    r[0]
    for r in ml.select("event_timestamp")
    .orderBy("event_timestamp")
    .collect()
]

u = times[int(len(times) * 0.70)]

v = times[int(len(times) * 0.85)]

print("Validation and test begin:", u, v)

dt = F.col("event_timestamp")

# Verify class distribution in each split

for name, cond in [
    ("train", dt < u),
    ("validation", (dt >= u) & (dt < v)),
    ("test", dt >= v)
]:

    part = ml.filter(cond)

    print(name)

    part.groupBy("Target").count().show()

    assert part.select("Target").distinct().count() == 2

# Export historical data

export(history, "history")

# Export latest product snapshot

export(
    latest.orderBy("product_id").limit(1000),
    "snapshot"
)

# Export machine learning datasets

for name, cond in [
    ("train", dt < u),
    ("validation", (dt >= u) & (dt < v)),
    ("test", dt >= v)
]:

    export(
        ml.filter(cond).select(*features),
        name
    )

print("All five datasets exported successfully.")
