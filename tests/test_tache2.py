import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "databricks"), str(ROOT / "debezium")]

from export_to_volume import folder_for, to_record
from register_connector import build_config


def test_routage_des_topics():
    topics = {"azure-edge-dlq": "dlq"}
    assert folder_for("azure-edge-dlq", topics) == "dlq"
    assert folder_for("finops.public.budgets", topics) == "cdc"


def test_message_brut_conserve():
    record = to_record("t", 0, 5, None, b"pas du json {", 1000)
    assert record["value"] == "pas du json {" and record["key"] is None


def test_config_debezium():
    config = build_config("secret")
    assert config["plugin.name"] == "pgoutput"
    assert config["database.password"] == "secret"
