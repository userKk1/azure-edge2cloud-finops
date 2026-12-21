
-- ============================================================================
-- Schéma PostgreSQL pour "FinOps AI Platform" (Novatech)
-- ============================================================================

-- 1. Table Utilisateurs
CREATE TABLE IF NOT EXISTS utilisateurs (
    utilisateur_id TEXT PRIMARY KEY,
    prenom TEXT NOT NULL,
    nom TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    departement_id TEXT NOT NULL,
    role TEXT NOT NULL
);

-- 2. Table Départements
CREATE TABLE IF NOT EXISTS departements (
    departement_id TEXT PRIMARY KEY,
    nom TEXT NOT NULL,
    code_centre_cout TEXT NOT NULL,
    responsable_id TEXT REFERENCES utilisateurs(utilisateur_id)
);

-- Résolution de la référence circulaire
ALTER TABLE utilisateurs
ADD CONSTRAINT fk_utilisateurs_departements
FOREIGN KEY (departement_id)
REFERENCES departements(departement_id);

-- 3. Catalogue des SKUs (VMs)
CREATE TABLE IF NOT EXISTS catalogue_sku (
    sku TEXT PRIMARY KEY,
    vcpu INTEGER NOT NULL CHECK (vcpu > 0),
    ram_gb NUMERIC NOT NULL CHECK (ram_gb > 0),
    famille TEXT NOT NULL
);

-- 4. Grille Tarifaire VMs
CREATE TABLE IF NOT EXISTS tarifs_vms (
    sku TEXT NOT NULL REFERENCES catalogue_sku(sku),
    region TEXT NOT NULL,
    os TEXT NOT NULL,
    modele_tarification TEXT NOT NULL,
    remise_pct NUMERIC NOT NULL DEFAULT 0,
    prix_horaire_usd NUMERIC(12,6) NOT NULL
        CHECK (prix_horaire_usd >= 0),
    devise TEXT NOT NULL DEFAULT 'USD',
    source TEXT NOT NULL DEFAULT 'illustratif',
    PRIMARY KEY (sku, region, os, modele_tarification)
);

-- 5. Paliers & Tarifs Disques
CREATE TABLE IF NOT EXISTS paliers_disque (
    palier_disque TEXT PRIMARY KEY,
    taille_gb INTEGER NOT NULL CHECK (taille_gb > 0),
    type TEXT NOT NULL,
    iops_max INTEGER NOT NULL,
    throughput_mbps INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS tarifs_disque (
    palier_disque TEXT PRIMARY KEY
        REFERENCES paliers_disque(palier_disque),
    prix_mensuel_usd NUMERIC(12,4) NOT NULL
        CHECK (prix_mensuel_usd >= 0),
    devise TEXT NOT NULL DEFAULT 'USD',
    source TEXT NOT NULL DEFAULT 'illustratif'
);

-- 6. Inventaire des VMs
CREATE TABLE IF NOT EXISTS vms (
    vm_id TEXT PRIMARY KEY,
    nom TEXT NOT NULL,
    service TEXT NOT NULL,
    sku TEXT NOT NULL REFERENCES catalogue_sku(sku),
    region TEXT NOT NULL,
    os TEXT NOT NULL,
    modele_tarification TEXT NOT NULL,
    palier_disque TEXT REFERENCES paliers_disque(palier_disque),
    environnement TEXT NOT NULL,
    departement_id TEXT NOT NULL REFERENCES departements(departement_id),
    proprietaire_id TEXT REFERENCES utilisateurs(utilisateur_id),
    date_creation DATE NOT NULL,
    date_suppression DATE
);

-- 7. Budgets Départementaux (Mensuels)
CREATE TABLE IF NOT EXISTS budgets (
    budget_id TEXT PRIMARY KEY,
    departement_id TEXT NOT NULL REFERENCES departements(departement_id),
    annee INTEGER NOT NULL,
    mois INTEGER NOT NULL CHECK (mois BETWEEN 1 AND 12),
    budget_usd NUMERIC(14,2) NOT NULL,
    seuil_alerte_pct NUMERIC NOT NULL DEFAULT 80,
    seuil_alerte_usd NUMERIC(14,2) NOT NULL,
    devise TEXT NOT NULL DEFAULT 'USD',
    UNIQUE (departement_id, annee, mois)
);

-- 8. Facturation Normalisée FOCUS 1.0 (35 colonnes)
CREATE TABLE IF NOT EXISTS lignes_focus (
    ligne_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    billed_cost NUMERIC(14,6) NOT NULL,
    billing_account_id TEXT NOT NULL,
    billing_account_name TEXT NOT NULL,
    billing_currency TEXT NOT NULL,
    billing_period_start TIMESTAMPTZ NOT NULL,
    billing_period_end TIMESTAMPTZ NOT NULL,
    charge_category TEXT NOT NULL,
    charge_description TEXT NOT NULL,
    charge_frequency TEXT NOT NULL,
    charge_period_start TIMESTAMPTZ NOT NULL,
    charge_period_end TIMESTAMPTZ NOT NULL,
    consumed_quantity NUMERIC(14,4) NOT NULL,
    consumed_unit TEXT NOT NULL,
    contracted_cost NUMERIC(14,6) NOT NULL,
    effective_cost NUMERIC(14,6) NOT NULL,
    list_cost NUMERIC(14,6) NOT NULL,
    list_unit_price NUMERIC(14,6) NOT NULL,
    pricing_category TEXT NOT NULL,
    pricing_quantity NUMERIC(14,4) NOT NULL,
    pricing_unit TEXT NOT NULL,
    provider_name TEXT NOT NULL,
    region_id TEXT NOT NULL,
    region_name TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    resource_name TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    service_category TEXT NOT NULL,
    service_name TEXT NOT NULL,
    sku_id TEXT NOT NULL,
    sub_account_id TEXT NOT NULL REFERENCES departements(departement_id),
    sub_account_name TEXT NOT NULL,
    tags JSONB,
    x_vm_id TEXT REFERENCES vms(vm_id),
    x_environnement TEXT NOT NULL
);