import json
import math

import paho.mqtt.client as mqtt

import config

TEXT_COLS = {config.VM_COL, config.TIME_COL, "msg_id"}


def to_message(row):
    """Ligne CSV -> (topic, JSON). Les valeurs aberrantes sont conservées."""
    data = {}
    for key, value in row.items():
        if value in ("", None):
            data[key] = None
            continue
        if key not in TEXT_COLS:
            try:
                number = float(value)
                if math.isfinite(number):
                    value = int(number) if value.lstrip("-").isdigit() else number
            except (TypeError, ValueError):
                pass
        data[key] = value
    vm = str(row.get(config.VM_COL) or "")
    if not vm or any(c in vm for c in "/+#"):
        vm = "unknown"
    return f"vm/{vm}/telemetry", json.dumps(data, ensure_ascii=False)


class Publisher:
    def __init__(self):
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.max_inflight_messages_set(1000)
        self.client.connect(config.BROKER, config.PORT)
        self.client.loop_start()
        self.pending = []

    def send(self, row):
        topic, payload = to_message(row)
        self.pending.append(self.client.publish(topic, payload, qos=1))

    def flush(self):
        """Attend que le broker confirme tous les messages envoyés."""
        for info in self.pending:
            info.wait_for_publish(timeout=60)
            if not info.is_published():
                raise RuntimeError("Le broker ne confirme plus les messages")
        self.pending.clear()

    def close(self):
        self.flush()
        self.client.disconnect()
        self.client.loop_stop()