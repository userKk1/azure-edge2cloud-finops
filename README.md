# azure-edge2cloud-finops

## Récupérer le projet

```powershell
git clone https://github.com/userKk1/azure-edge2cloud-finops.git
pip install -r requirements.txt
```

Créer le fichier `.env` à la racine :

```env
POSTGRES_PASSWORD=finops
POSTGRES_DB=finops
DATABASE_URL=postgresql://postgres:finops@localhost:5432/finops
```

## Préparer les données (si `data/` n'est pas dans le dépôt)

```powershell
python generator/generate_telemetry.py
python generator/generate_billing.py
```

## PostgreSQL

```powershell
docker compose up -d --wait postgres
python postgres/load_data.py
```

## Mosquitto, Kafka et edge

```powershell
docker compose up -d --build --wait mosquitto kafka
docker compose up -d --build edge
docker compose ps
```

## Envoyer 2 jours de données

```powershell
docker compose run --rm --build replayer --max-days 2
```

## Vérifier

```powershell
docker compose logs -f edge
```

`Ctrl+C` quitte l'affichage.

Agrégats :

```powershell
docker compose exec kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:19092 --topic azure-metrics-raw --from-beginning --max-messages 5
```

Alertes :

```powershell
docker compose exec kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:19092 --topic azure-edge-alerts --from-beginning --max-messages 5
```

## Transport et ingestion (Kafka, Debezium, Spark, Databricks)

```
edge ──> Kafka ──> Spark Streaming ──> Bronze (Delta)
PostgreSQL ──> Debezium ──> Kafka ──┘
```

| Topic Kafka | Contenu |
|---|---|
| `azure-metrics-raw` | agrégats |
| `azure-edge-alerts` | anomalies |
| `azure-edge-dlq` | données rejetées par l'edge (`edge_state/dlq.jsonl`) |
| `finops.public.*` | changements PostgreSQL (Debezium) |

### Lancer toute la chaîne

```powershell
pip install -r requirements.txt -r requirements-tache2.txt
$env:COMPOSE_FILE="docker-compose.yml;docker-compose.tache2.yml;docker-compose.dlq.yml"
docker compose up -d --wait postgres
python postgres/load_data.py
docker compose up -d --build --wait mosquitto kafka
docker compose up kafka-init
docker compose up -d --wait connect
python debezium/register_connector.py
docker compose up -d --build edge
docker compose up -d spark dlq-forwarder
docker compose run --rm --build replayer --max-days 2
```

Vérifier le Bronze local (après quelques minutes) :

```powershell
docker compose exec spark /opt/spark/bin/spark-submit --conf spark.jars.ivy=/tmp/ivy --packages io.delta:delta-spark_2.12:3.3.2 /app/bronze_local.py --check
```

Résultat obtenu avec 2 jours de données : metrics 11464, alerts 1898, dlq 147, cdc 22119.

### Databricks (Free Edition)

1. Exécuter `databricks/setup_unity_catalog.sql` dans le SQL Editor.
2. Créer un jeton avec le scope `all-apis`, puis ajouter dans `.env` :

```env
DATABRICKS_HOST=https://<workspace>.cloud.databricks.com
DATABRICKS_TOKEN=<jeton>
```

3. Exporter Kafka vers le volume : `python databricks/export_to_volume.py`
4. Importer `databricks/bronze_ingest.py` comme notebook, puis **Run all**.

### Si le port 5432 est bloqué (Windows)

Dans `docker-compose.yml`, utiliser `127.0.0.1:15432:5432`, et dans `.env` le port `15432`. Ne pas committer ce changement.

## Arrêter

```powershell
$env:COMPOSE_FILE="docker-compose.yml;docker-compose.tache2.yml;docker-compose.dlq.yml"
docker compose stop
```

Relancer avec `docker compose start`.

## Recommencer à zéro

Cette commande supprime les conteneurs et **tous les volumes**, y compris la base PostgreSQL.
Elle efface aussi les checkpoints locaux. Les tables Databricks ne sont pas touchées.

```powershell
$env:COMPOSE_FILE="docker-compose.yml;docker-compose.tache2.yml;docker-compose.dlq.yml"
docker compose down -v
Remove-Item -Recurse -Force edge_state
```
