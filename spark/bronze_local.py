"""Kafka -> Bronze (Delta) avec checkpoints.  Option --check : compte les lignes."""
import os
import sys

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

BASE = "/lakehouse/bronze"
CHECKPOINTS = "/lakehouse/checkpoints"

spark = (
    SparkSession.builder.appName("finops-bronze")
    .master("local[2]")
    .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
    .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
    .config("spark.sql.shuffle.partitions", "4")
    .getOrCreate()
)
spark.sparkContext.setLogLevel("WARN")

# table Bronze -> (option d'abonnement Kafka, valeur)
SOURCES = {
    "metrics": ("subscribe", os.getenv("TOPIC_METRICS", "azure-metrics-raw")),
    "alerts": ("subscribe", os.getenv("TOPIC_ALERTS", "azure-edge-alerts")),
    "dlq": ("subscribe", os.getenv("TOPIC_DLQ", "azure-edge-dlq")),
    "cdc": ("subscribePattern", r"finops\.public\..*"),
}

if "--check" in sys.argv:
    for name in SOURCES:
        try:
            df = spark.read.format("delta").load(f"{BASE}/{name}")
            print(f"\n=== {name} : {df.count()} lignes")
            df.select("topic", "offset", "value").show(3, truncate=100)
        except Exception as error:
            print(f"\n=== {name} : pas encore de table ({type(error).__name__})")
    sys.exit(0)

for name, (option, topics) in SOURCES.items():
    stream = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", os.getenv("KAFKA_SERVERS", "kafka:19092"))
        .option(option, topics)
        .option("startingOffsets", "earliest")
        .option("failOnDataLoss", "false")   # développement : le Kafka local n'a pas de volume
        .load()
    )
    # Bronze = données brutes, aucune transformation métier
    bronze = stream.select(
        "topic",
        "partition",
        "offset",
        F.col("key").cast("string").alias("key"),
        F.col("value").cast("string").alias("value"),
        F.col("timestamp").alias("kafka_timestamp"),
        F.current_timestamp().alias("ingested_at"),
        F.current_date().alias("ingestion_date"),
    )
    (
        bronze.writeStream.format("delta")
        .queryName(f"bronze_{name}")
        .option("checkpointLocation", f"{CHECKPOINTS}/{name}")
        .partitionBy("ingestion_date")
        .trigger(processingTime="10 seconds")
        .start(f"{BASE}/{name}")
    )

spark.streams.awaitAnyTermination()
