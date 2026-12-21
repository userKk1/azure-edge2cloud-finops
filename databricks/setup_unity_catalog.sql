-- À exécuter une fois dans l'éditeur SQL Databricks.
-- "workspace" est le catalogue par défaut de Free Edition.
CREATE SCHEMA IF NOT EXISTS workspace.bronze COMMENT 'Données brutes';
CREATE SCHEMA IF NOT EXISTS workspace.quarantine COMMENT 'Données rejetées (tâche 3)';
CREATE SCHEMA IF NOT EXISTS workspace.silver COMMENT 'Données nettoyées (tâche 3)';
CREATE SCHEMA IF NOT EXISTS workspace.gold COMMENT 'KPIs et prédictions (tâches 3 et 4)';
CREATE VOLUME IF NOT EXISTS workspace.bronze.landing;
CREATE VOLUME IF NOT EXISTS workspace.bronze.checkpoints;
