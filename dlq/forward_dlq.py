"""Lit dlq.jsonl (quarantaine de l'edge) et publie chaque nouvelle ligne dans Kafka.

Livraison "au moins une fois" : la position n'est enregistrée qu'après confirmation.
"""
import json
import os
import time
from pathlib import Path

SOURCE = Path(os.getenv("DLQ_FILE", "/edge_state/dlq.jsonl"))
POSITION = Path(os.getenv("POSITION_FILE", "/position/position.json"))


def new_lines(path: Path, offset: int, last: str):
    """Renvoie (lignes complètes non lues, nouvel offset, dernière ligne)."""
    if not path.exists():
        return [], offset, last
    data = path.read_bytes()
    marker = last.encode()
    if data[max(0, offset - len(marker)):offset] != marker:
        offset, last = 0, ""   # le fichier a été remplacé (rejeu de la DLQ)
    end = data.rfind(b"\n") + 1   # ignore une ligne en cours d'écriture
    if end <= offset:
        return [], offset, last
    chunk = data[offset:end].splitlines(keepends=True)
    lines = [raw.decode("utf-8").rstrip("\r\n") for raw in chunk]
    return lines, end, chunk[-1].decode("utf-8")


def main():
    from confluent_kafka import Producer

    producer = Producer({"bootstrap.servers": os.getenv("KAFKA_SERVERS", "kafka:19092")})
    topic = os.getenv("TOPIC_DLQ", "azure-edge-dlq")
    state = json.loads(POSITION.read_text()) if POSITION.exists() else {"offset": 0, "last": ""}
    while True:
        lines, offset, last = new_lines(SOURCE, state["offset"], state["last"])
        if lines:
            errors = []
            for line in lines:
                producer.produce(topic, value=line.encode(),
                                 on_delivery=lambda err, msg: err and errors.append(err))
                producer.poll(0)
            if producer.flush(30) or errors:
                raise SystemExit(f"Envoi Kafka incomplet : {errors[:1]}")
            state = {"offset": offset, "last": last}
            POSITION.write_text(json.dumps(state))
            print(f"{len(lines)} rejets envoyés dans {topic}")
        time.sleep(2)


if __name__ == "__main__":
    main()
