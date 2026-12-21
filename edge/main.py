import json
import queue
import signal
import threading
import time

import config
import dlq
from aggregator import Aggregator
from buffer import Buffer
from dedup_reorder import Reorderer
from validator import validate


class Pipeline:
    def __init__(self):
        self.reorderer = Reorderer()
        self.aggregator = Aggregator()
        self.events = []    # anomalies détectées (vm_id, seq_no, anomaly_type)
        self.previous = {}  # vm_id -> ((cpu, ram), répétitions)

    def event(self, vm_id, seq_no, kind, msg=None):
        msg = msg or {}   # pour un trou de séquence, il n'y a pas de message
        self.events.append({"vm_id": vm_id, "seq_no": seq_no, "anomaly_type": kind,
                            "msg_id": msg.get("msg_id"), "event_ts": msg.get("event_ts")})

    def handle(self, topic, payload):
        msg, reason = validate(payload)
        if reason:
            dlq.write(topic, payload, reason)
            if msg is None:
                return []
            msg["_invalid"] = True   # garde sa place dans la séquence
            self.event(msg["vm_id"], msg["seq_no"], reason, msg)
        ready, lost, anomaly = self.reorderer.push(msg)
        if anomaly:
            self.event(msg["vm_id"], msg["seq_no"], anomaly, msg)
            if anomaly == "TOO_LATE":
                dlq.write(topic, payload, anomaly)
        elif msg["_emit"] - msg["_ts"] >= 60:
            self.event(msg["vm_id"], msg["seq_no"], "DELAYED_TRANSMISSION", msg)
        return self._aggregate(ready, lost)

    def _aggregate(self, ready, lost):
        for vm_id, seq in lost:
            self.event(vm_id, seq, "SEQUENCE_GAP")
        out = []
        for msg in ready:
            if msg.get("_invalid"):
                continue
            values = (msg["cpu_pct"], msg["mem_pct"])
            last, repeats = self.previous.get(msg["vm_id"], (None, 0))
            repeats = repeats + 1 if values == last else 0
            self.previous[msg["vm_id"]] = (values, repeats)
            if repeats >= config.STUCK_REPEATS:
                msg["_stuck"] = True
                self.event(msg["vm_id"], msg["seq_no"], "STUCK_METRIC", msg)
            out += self.aggregator.add(msg)
        return out

    def flush(self):
        out = self._aggregate(*self.reorderer.flush())
        return out + self.aggregator.flush()


def save(buffer, pipeline, aggregates):
    """Met les agrégats et les alertes en file pour Kafka."""
    alerts = list(pipeline.events)
    buffer.add(config.KAFKA_TOPIC, aggregates)
    buffer.add(config.ALERT_TOPIC, alerts)
    if aggregates or alerts:
        print(f"{len(aggregates)} agrégats, {len(alerts)} alertes", flush=True)
    if pipeline.events:
        config.STATE_DIR.mkdir(parents=True, exist_ok=True)
        with (config.STATE_DIR / "events.jsonl").open("a", encoding="utf-8") as f:
            f.writelines(json.dumps(e) + "\n" for e in pipeline.events)
        pipeline.events.clear()


def forward(stop):
    from kafka_producer import KafkaSender

    buffer, sender = Buffer(), KafkaSender()
    while not stop.is_set():
        rows = buffer.read()
        acked = sender.send(rows) if rows else []
        buffer.delete(acked)
        if not acked:
            stop.wait(1)


def main():
    import paho.mqtt.client as mqtt

    inbox, stop = queue.Queue(), threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = lambda c, *_: c.subscribe("vm/+/telemetry", qos=1)
    client.on_message = lambda c, u, m: inbox.put((m.topic, m.payload.decode("utf-8", "replace")))
    client.connect(config.MQTT_HOST, config.MQTT_PORT)

    buffer, pipeline = Buffer(), Pipeline()
    sender = threading.Thread(target=forward, args=(stop,), daemon=True)
    sender.start()
    client.loop_start()

    batch, last_message, saved_at, idle = [], time.monotonic(), time.monotonic(), True
    while not stop.is_set():
        try:
            batch += pipeline.handle(*inbox.get(timeout=0.2))
            last_message, idle = time.monotonic(), False
        except queue.Empty:
            if not idle and time.monotonic() - last_message > config.IDLE_SECONDS:
                batch += pipeline.flush()
                idle = True
        if time.monotonic() - saved_at > 0.5:
            save(buffer, pipeline, batch)
            batch, saved_at = [], time.monotonic()

    client.loop_stop()
    while not inbox.empty():
        batch += pipeline.handle(*inbox.get())
    batch += pipeline.flush()
    save(buffer, pipeline, batch)
    sender.join(timeout=15)


if __name__ == "__main__":
    main()