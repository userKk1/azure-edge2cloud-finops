#azure-edge2cloud-finops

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
python generator/generate_data.py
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

## Recommencer à zéro avant un nouveau rejeu

```powershell
docker compose rm -sf edge
docker volume rm azure-edge2cloud-finops_edge_state
docker compose up -d edge
```

Les anciens messages restent dans Kafka tant que son conteneur n'est pas supprimé.

## Arrêter

```powershell
docker compose down
```
