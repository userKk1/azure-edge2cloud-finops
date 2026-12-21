import os
from pathlib import Path

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
KAFKA_SERVERS = os.getenv("KAFKA_SERVERS", "localhost:9092")
KAFKA_TOPIC = os.getenv("KAFKA_TOPIC", "azure-metrics-raw")      # agrégats
ALERT_TOPIC = os.getenv("ALERT_TOPIC", "azure-edge-alerts")      # anomalies détectées
STATE_DIR = Path(os.getenv("STATE_DIR", "edge_state"))

# colonnes de telemetry_2026_MM.csv
PERCENT_COLS = ["cpu_pct", "mem_pct", "disk_used_pct"]
POSITIVE_COLS = ["disk_iops", "net_in_kbps", "net_out_kbps"]

WINDOWS = {"5min": 300}
MAX_LATENESS = 46 * 60   # les retards injectés vont jusqu'à 45 min
STUCK_REPEATS = 3        # répétitions exactes de CPU et RAM avant de signaler
IDLE_SECONDS = 10        # silence après lequel les fenêtres ouvertes sont fermées