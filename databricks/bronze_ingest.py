# Databricks notebook source
# Volume -> tables Delta Bronze (Structured Streaming + Auto Loader, checkpoints)
from pyspark.sql import functions as F

LANDING = "/Volumes/workspace/bronze/landing"
CHECKPOINTS = "/Volumes/workspace/bronze/checkpoints"
SCHEMA = "topic STRING, partition INT, offset BIGINT, key STRING, value STRING, kafka_timestamp_ms BIGINT"

# COMMAND ----------

for name in ["metrics", "alerts", "dlq", "cdc"]:
    dbutils.fs.mkdirs(f"{LANDING}/{name}")
    stream = (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "json")
        .schema(SCHEMA)
        .load(f"{LANDING}/{name}")
        .withColumn("kafka_timestamp", F.timestamp_millis("kafka_timestamp_ms"))
        .drop("kafka_timestamp_ms")
        .withColumn("source_file", F.col("_metadata.file_path"))
        .withColumn("ingested_at", F.current_timestamp())
    )
    query = (
        stream.writeStream
        .option("checkpointLocation", f"{CHECKPOINTS}/{name}")
        .trigger(availableNow=True)   # seul mode adapté au serverless
        .toTable(f"workspace.bronze.{name}")
    )
    query.awaitTermination()

# COMMAND ----------

for name in ["metrics", "alerts", "dlq", "cdc"]:
    print(name, spark.table(f"workspace.bronze.{name}").count())
