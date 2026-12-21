"""Quarantaine sur disque. Rejouer : python edge/dlq.py --rejouer"""
import json
import sys

import config

PATH = config.STATE_DIR / "dlq.jsonl"


def write(topic, payload, reason):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    with PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"topic": topic, "reason": reason, "payload": payload}) + "\n")


def replay():
    import paho.mqtt.publish as publish

    done = PATH.with_suffix(".rejoue")
    PATH.replace(done)   # les nouveaux rejets iront dans un fichier neuf
    items = [json.loads(line) for line in done.read_text(encoding="utf-8").splitlines()]
    publish.multiple([{"topic": i["topic"], "payload": i["payload"], "qos": 1} for i in items],
                     hostname=config.MQTT_HOST, port=config.MQTT_PORT)
    print(f"{len(items)} messages rejoués")


if __name__ == "__main__" and "--rejouer" in sys.argv:
    replay()
