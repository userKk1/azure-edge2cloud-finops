from confluent_kafka import Producer

import config


class KafkaSender:
    def __init__(self):
        self.producer = Producer({
            "bootstrap.servers": config.KAFKA_SERVERS,
            "enable.idempotence": True,
            "message.timeout.ms": 10000,
        })

    def send(self, rows):
        """rows = [(id, topic, clé, valeur)] ; renvoie les id confirmés."""
        acked = []
        for row_id, topic, key, value in rows:
            def done(err, _msg, row_id=row_id):
                if err is None:
                    acked.append(row_id)
            self.producer.produce(topic, key=key, value=value, on_delivery=done)
        self.producer.flush()
        return acked