"""Exporte Kafka (local) vers le Volume Databricks, en fichiers JSON Lines.

Nécessaire avec Free Edition, qui ne peut pas joindre un Kafka sur votre PC.
Livraison "au moins une fois" : Silver doit dédupliquer sur (topic, partition, offset).
"""
import io
import json
import os
import uuid

LANDING = "/Volumes/workspace/bronze/landing"


def folder_for(topic: str, topics: dict) -> str:
    return "cdc" if topic.startswith("finops.public.") else topics[topic]


def to_record(topic, partition, offset, key, value, timestamp_ms) -> dict:
    def text(raw):
        return None if raw is None else raw.decode("utf-8", errors="replace")

    return {
        "topic": topic,
        "partition": partition,
        "offset": offset,
        "key": text(key),
        "value": text(value),
        "kafka_timestamp_ms": timestamp_ms,
    }


def main():
    from confluent_kafka import Consumer, KafkaError
    from databricks.sdk import WorkspaceClient
    from dotenv import load_dotenv

    load_dotenv()
    topics = {
        os.getenv("TOPIC_METRICS", "azure-metrics-raw"): "metrics",
        os.getenv("TOPIC_ALERTS", "azure-edge-alerts"): "alerts",
        os.getenv("TOPIC_DLQ", "azure-edge-dlq"): "dlq",
    }
    workspace = WorkspaceClient()   # lit DATABRICKS_HOST et DATABRICKS_TOKEN
    consumer = Consumer({
        "bootstrap.servers": os.getenv("KAFKA_HOST_SERVERS", "127.0.0.1:9092"),
        "group.id": "bronze-export",
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })
    consumer.subscribe(list(topics) + [r"^finops\.public\..*"])
    total, idle = 0, 0
    try:
        while idle < 3:   # s'arrête après 30 s sans message
            messages = consumer.consume(num_messages=5000, timeout=10)
            batches = {}
            for m in messages:
                if m.error():
                    if m.error().code() == KafkaError._PARTITION_EOF:
                        continue
                    raise RuntimeError(m.error())
                record = to_record(m.topic(), m.partition(), m.offset(), m.key(), m.value(), m.timestamp()[1])
                batches.setdefault(folder_for(m.topic(), topics), []).append(record)
            if not batches:
                idle += 1
                continue
            idle = 0
            for folder, records in batches.items():
                content = "\n".join(json.dumps(r) for r in records).encode()
                workspace.files.upload(f"{LANDING}/{folder}/{uuid.uuid4().hex}.json",
                                       io.BytesIO(content), overwrite=False)
                total += len(records)
            consumer.commit(asynchronous=False)   # seulement après l'envoi réussi
            print(f"{total} messages exportés")
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
