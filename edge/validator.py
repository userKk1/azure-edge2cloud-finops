import json
import math
from datetime import datetime, timezone

import config


def _epoch(value):
    ts = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return (ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)).timestamp()


def validate(payload):
    """Renvoie (message, None), (message, raison) ou (None, raison) s'il est inexploitable."""
    try:
        msg = json.loads(payload)
        assert isinstance(msg, dict)
    except (ValueError, AssertionError):
        return None, "json_invalide"
    if not msg.get("vm_id") or not msg.get("msg_id"):
        return None, "identifiant_absent"
    if type(msg.get("seq_no")) is not int:
        return None, "seq_no_invalide"
    try:
        msg["_ts"] = _epoch(msg.get("event_ts"))
        msg["_emit"] = _epoch(msg.get("emit_ts"))
    except ValueError:
        return None, "horodatage_invalide"
    for col in config.PERCENT_COLS + config.POSITIVE_COLS:
        value = msg.get(col)
        if value is None:
            return msg, "NULL_VALUE"
        if type(value) not in (int, float) or not math.isfinite(value):
            return msg, "NOT_A_NUMBER"
        if value < 0 or (col in config.PERCENT_COLS and value > 100):
            return msg, "OUT_OF_RANGE"
    return msg, None