# Tâche 2 : transport et ingestion

Copier le contenu de ce dossier à la racine du projet (à côté de docker-compose.yml).

## Avant de commencer
Vérifier le nom du topic DLQ utilisé par l'edge (PowerShell) :

    Get-ChildItem edge -Recurse -File | Select-String "azure-|TOPIC"

S'il n'est pas `azure-edge-dlq`, ajouter dans `.env` : `TOPIC_DLQ=le-bon-nom`
(de même pour TOPIC_METRICS et TOPIC_ALERTS).

## Lancer en local

    pip install -r requirements.txt -r requirements-tache2.txt
    $env:COMPOSE_FILE="docker-compose.yml;docker-compose.tache2.yml"
    docker compose up -d --wait postgres
    python postgres/load_data.py
    docker compose up -d --build --wait mosquitto kafka
    docker compose up kafka-init
    docker compose up -d --wait connect
    python debezium/register_connector.py
    docker compose up -d --build edge
    docker compose up -d spark
    docker compose run --rm --build replayer --max-days 2

(Sous Linux/macOS : `export COMPOSE_FILE=docker-compose.yml:docker-compose.tache2.yml`)

## Vérifier (attendre 1 à 2 minutes, le premier démarrage de Spark télécharge des paquets)

    docker compose logs --tail 50 spark
    docker compose exec spark /opt/spark/bin/spark-submit --conf spark.jars.ivy=/tmp/ivy --packages io.delta:delta-spark_2.12:3.3.2 /app/bronze_local.py --check
    pytest tests/test_tache2.py

Test CDC : modifier une ligne dans PostgreSQL, puis relancer `--check` (table cdc).

## Databricks (Free Edition)
1. Exécuter `databricks/setup_unity_catalog.sql` dans l'éditeur SQL.
2. Créer un jeton (Settings > Developer > Access tokens) et ajouter dans `.env` :
   `DATABRICKS_HOST=https://...` et `DATABRICKS_TOKEN=...` (ne jamais le committer).
3. `python databricks/export_to_volume.py`
4. Importer `databricks/bronze_ingest.py` comme notebook et l'exécuter.

## Recommencer à zéro
Le Kafka local n'a pas de volume : si son conteneur est recréé, supprimer aussi le
Bronze local et ses checkpoints, sinon des messages peuvent être ignorés.

    docker compose rm -sf spark connect kafka-init kafka
    docker volume rm azure-edge2cloud-finops_lakehouse

Le slot de réplication reste dans PostgreSQL. Le supprimer avant de réenregistrer le connecteur :

    docker compose exec postgres psql -U postgres -d finops -c "SELECT pg_drop_replication_slot('finops_slot');"
