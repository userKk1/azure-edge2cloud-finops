"""Enregistre (ou met à jour) le connecteur CDC PostgreSQL, puis affiche son état."""
import json
import os
import time
import urllib.request

CONNECT_URL = os.getenv("CONNECT_URL", "http://localhost:8083")
NAME = "finops-postgres"


def build_config(password: str) -> dict:
    return {
        "connector.class": "io.debezium.connector.postgresql.PostgresConnector",
        "tasks.max": "1",
        "database.hostname": "postgres",
        "database.port": "5432",
        "database.user": "postgres",
        "database.password": password,
        "database.dbname": "finops",
        "topic.prefix": "finops",             # topics : finops.<schema>.<table>
        "schema.include.list": "public",
        "plugin.name": "pgoutput",
        "slot.name": "finops_slot",
        "publication.autocreate.mode": "filtered",
        "snapshot.mode": "initial",           # copie les données existantes, puis suit les changements
        "decimal.handling.mode": "string",    # tarifs et budgets lisibles et exacts
        "key.converter": "org.apache.kafka.connect.json.JsonConverter",
        "key.converter.schemas.enable": "false",
        "value.converter": "org.apache.kafka.connect.json.JsonConverter",
        "value.converter.schemas.enable": "false",
        "topic.creation.default.replication.factor": "1",
        "topic.creation.default.partitions": "1",
    }


def call(method: str, path: str, body=None):
    request = urllib.request.Request(
        CONNECT_URL + path,
        data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    call("PUT", f"/connectors/{NAME}/config", build_config(os.getenv("POSTGRES_PASSWORD", "finops")))
    for _ in range(20):
        time.sleep(3)
        try:
            status = call("GET", f"/connectors/{NAME}/status")
        except OSError:
            continue
        states = [status["connector"]["state"]] + [t["state"] for t in status["tasks"]]
        if status["tasks"] and all(s == "RUNNING" for s in states):
            print("Connecteur RUNNING")
            break
        if "FAILED" in states:
            raise SystemExit(json.dumps(status, indent=2))
    else:
        raise SystemExit("Le connecteur n'est pas RUNNING : docker compose logs connect")
