import os
from pathlib import Path

DATA_DIR = Path(os.getenv("IOT_DIR", Path(__file__).resolve().parent.parent / "data" / "iot"))
FILE_PATTERN = os.getenv("IOT_PATTERN", "iot_{:02d}.csv")   # iot_01.csv ... iot_12.csv
DELIMITER = os.getenv("CSV_DELIMITER", ",")
TIME_COL = os.getenv("TIME_COL", "timestamp")               # format ISO : 2026-01-01 00:00:00
VM_COL = os.getenv("VM_COL", "vm_id")
BROKER = os.getenv("MQTT_HOST", "localhost")
PORT = int(os.getenv("MQTT_PORT", "1883"))
DAYS_PER_SECOND = float(os.getenv("DAYS_PER_SECOND", "1"))