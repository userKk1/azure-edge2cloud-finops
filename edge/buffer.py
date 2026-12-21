"""Store-and-forward : les agrégats restent sur disque jusqu'à la confirmation de Kafka."""
import json
import sqlite3

import config


class Buffer:
    def __init__(self):
        """Une instance par thread."""
        config.STATE_DIR.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(config.STATE_DIR / "outbox.db", timeout=30)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS outbox "
                        "(id INTEGER PRIMARY KEY, topic TEXT, key TEXT, value TEXT)")

    def add(self, topic, items):
        with self.db:
            self.db.executemany("INSERT INTO outbox (topic, key, value) VALUES (?, ?, ?)",
                                [(topic, i["vm_id"], json.dumps(i)) for i in items])

    def read(self, limit=1000):
        return self.db.execute("SELECT id, topic, key, value FROM outbox ORDER BY id LIMIT ?",
                               (limit,)).fetchall()

    def delete(self, ids):
        with self.db:
            self.db.executemany("DELETE FROM outbox WHERE id = ?", [(i,) for i in ids])