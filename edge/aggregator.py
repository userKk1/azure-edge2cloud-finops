from datetime import datetime, timezone

import config


def p95(values):
    """95e percentile avec interpolation linéaire."""
    data = sorted(values)
    pos = 0.95 * (len(data) - 1)
    low = int(pos)
    high = min(low + 1, len(data) - 1)
    return data[low] + (data[high] - data[low]) * (pos - low)


class Aggregator:
    def __init__(self):
        self.open = {}   # (vm_id, fenêtre) -> (début, messages)

    def add(self, msg):
        """Renvoie les agrégats des fenêtres que ce message ferme."""
        closed = []
        for name, size in config.WINDOWS.items():
            key = (msg["vm_id"], name)
            start = int(msg["_ts"] // size * size)
            current = self.open.get(key)
            if current and start > current[0]:
                closed.append(self._summary(key, *current))
                current = None
            if not current:
                current = self.open[key] = (start, [])
            if start == current[0]:
                current[1].append(msg)
        return closed

    def flush(self):
        out = [self._summary(k, *v) for k, v in self.open.items()]
        self.open.clear()
        return out

    def _summary(self, key, start, msgs):
        out = {
            "vm_id": key[0],
            "window": key[1],
            "window_start": datetime.fromtimestamp(start, timezone.utc).isoformat(),
            "count": len(msgs),
            "missing": config.WINDOWS[key[1]] // 60 - len(msgs),
            "stuck": sum(m.get("_stuck", False) for m in msgs),
            "delayed": sum(m["_emit"] - m["_ts"] >= 60 for m in msgs),
        }
        for col in config.PERCENT_COLS + config.POSITIVE_COLS:
            values = [m[col] for m in msgs]
            out[col] = {
                "min": min(values),
                "max": max(values),
                "avg": round(sum(values) / len(values), 4),
                "p95": round(p95(values), 4),
            }
        return out