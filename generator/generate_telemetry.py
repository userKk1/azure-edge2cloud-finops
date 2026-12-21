#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Usage
-----
    python generate_novatech_telemetry.py                  # 12 mois -> ./output
    python generate_novatech_telemetry.py --months 3       # janvier à mars seulement
    python generate_novatech_telemetry.py --outdir /data/iot
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import math
import os
import uuid
from calendar import monthrange
from collections import namedtuple

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------- #
# Paramètres globaux
# --------------------------------------------------------------------------- #
SEED = 42
YEAR = 2026
COMPANY = "Novatech Retail & Supply"
AR_PHI = 0.85
MINUTES_PER_YEAR = 365 * 1440
SOURCE = "illustratif"              # origine des tarifs (non contractuels)

ANOMALY_RATE = 0.03                 # ~3 % des lignes théoriques touchées
ANOMALY_WEIGHTS = {                 # répartition du budget d'anomalies
    "stuck": 0.35, "gap": 0.25, "delay": 0.20, "corrupt": 0.10, "duplicate": 0.10,
}

# --------------------------------------------------------------------------- #
# Données de référence entreprise
# --------------------------------------------------------------------------- #
# (departement_id, nom, code_centre_cout, responsable_id)
DEPARTMENTS = [
    ("DEPT-MKT", "Marketing", "CC-1001", "USR-001"),
    ("DEPT-FIN", "Finance",   "CC-1002", "USR-003"),
    ("DEPT-RD",  "R&D",       "CC-1003", "USR-005"),
    ("DEPT-OPS", "IT-Ops",    "CC-1004", "USR-007"),
    ("DEPT-RH",  "RH",        "CC-1005", "USR-009"),
]
# (utilisateur_id, prenom, nom, departement_id, role)
USERS = [
    ("USR-001", "Camille", "Lefèvre", "DEPT-MKT", "Directrice Marketing"),
    ("USR-002", "Hugo",    "Marchand", "DEPT-MKT", "Responsable Digital"),
    ("USR-003", "Sophie",  "Bernard",  "DEPT-FIN", "Directrice Financière"),
    ("USR-004", "Karim",   "Benali",   "DEPT-FIN", "Contrôleur de gestion"),
    ("USR-005", "Thomas",  "Garnier",  "DEPT-RD",  "Directeur R&D"),
    ("USR-006", "Inès",    "Roussel",  "DEPT-RD",  "Ingénieure Data"),
    ("USR-007", "Nicolas", "Faure",    "DEPT-OPS", "Responsable IT-Ops"),
    ("USR-008", "Léa",     "Moreau",   "DEPT-OPS", "Ingénieure Cloud"),
    ("USR-009", "Julien",  "Petit",    "DEPT-RH",  "Directeur RH"),
    ("USR-010", "Marie",   "Girard",   "DEPT-RH",  "Gestionnaire SIRH"),
]
# SKU -> (vCPU, RAM GB, famille, prix horaire PayAsYouGo Linux de base westeurope, USD)
SKUS = {
    "Standard_D2s_v5":  (2,  8,  "General Purpose",  0.096),
    "Standard_D4s_v5":  (4,  16, "General Purpose",  0.192),
    "Standard_D8s_v5":  (8,  32, "General Purpose",  0.384),
    "Standard_D16s_v5": (16, 64, "General Purpose",  0.768),
    "Standard_E4s_v5":  (4,  32, "Memory Optimized", 0.252),
    "Standard_E8s_v5":  (8,  64, "Memory Optimized", 0.416),
}
REGIONS = {"westeurope": 1.00, "northeurope": 0.96, "francecentral": 1.12}   # multiplicateurs
WINDOWS_PER_VCPU = 0.046                                                     # surcoût licence / vCPU / h
PRICING = {"PayAsYouGo": 0.00, "Reserved_1Year": 0.35, "Spot": 0.75}         # remises
# palier -> (taille GB, type, IOPS max, débit MB/s, prix mensuel USD)
DISKS = {
    "P10-128GB": (128,  "Premium SSD",  500,  100, 19.71),
    "P20-512GB": (512,  "Premium SSD",  2300, 150, 73.22),
    "P30-1TB":   (1024, "Premium SSD",  5000, 200, 135.17),
    "P40-2TB":   (2048, "Premium SSD",  7500, 250, 259.05),
    "E10-128GB": (128,  "Standard SSD", 500,  60,  9.60),
}

VM = namedtuple("VM", "vm_id nom dept region sku disk profile os model env service created owner")
VMS = [VM(*t) for t in [
    ("vm-0001", "mkt-site-ecommerce-01", "DEPT-MKT", "westeurope",    "Standard_D2s_v5",  "P20-512GB", "marketing",       "Linux",   "Reserved_1Year", "prod", "Site e-commerce",      "2025-02-10", "USR-001"),
    ("vm-0002", "fin-compta-01",         "DEPT-FIN", "francecentral", "Standard_D2s_v5",  "P10-128GB", "finance",         "Windows", "Reserved_1Year", "prod", "Comptabilité",         "2025-01-20", "USR-003"),
    ("vm-0003", "rd-ml-cluster-01",      "DEPT-RD",  "northeurope",   "Standard_D16s_v5", "P30-1TB",   "rnd",             "Linux",   "Reserved_1Year", "prod", "Cluster ML",           "2025-01-27", "USR-005"),
    ("vm-0004", "ops-integration-01",    "DEPT-OPS", "westeurope",    "Standard_D16s_v5", "P30-1TB",   "zombie",          "Linux",   "PayAsYouGo",     "dev",  "Serveur d'intégration","2024-06-05", "USR-007"),
    ("vm-0005", "rh-portail-01",         "DEPT-RH",  "francecentral", "Standard_D2s_v5",  "E10-128GB", "hr",              "Windows", "PayAsYouGo",     "prod", "Portail RH",           "2025-04-01", "USR-009"),
    ("vm-0006", "mkt-analytics-01",      "DEPT-MKT", "northeurope",   "Standard_E4s_v5",  "P20-512GB", "marketing",       "Linux",   "Reserved_1Year", "prod", "Analytics campagnes",  "2025-03-15", "USR-002"),
    ("vm-0007", "fin-erp-01",            "DEPT-FIN", "westeurope",    "Standard_D4s_v5",  "P20-512GB", "finance",         "Windows", "Reserved_1Year", "prod", "ERP Finance",          "2024-11-18", "USR-004"),
    ("vm-0008", "rd-simulation-01",      "DEPT-RD",  "francecentral", "Standard_E8s_v5",  "P40-2TB",   "rnd",             "Linux",   "PayAsYouGo",     "prod", "Simulation",           "2025-05-22", "USR-005"),
    ("vm-0009", "rd-test-platform-01",   "DEPT-RD",  "northeurope",   "Standard_D16s_v5", "P30-1TB",   "zombie",          "Linux",   "PayAsYouGo",     "test", "Plateforme de tests",  "2024-09-09", "USR-006"),
    ("vm-0010", "ops-k8s-master-01",     "DEPT-OPS", "westeurope",    "Standard_D8s_v5",  "P20-512GB", "steady",          "Linux",   "Reserved_1Year", "prod", "Orchestration conteneurs", "2025-01-08", "USR-008"),
    ("vm-0011", "mkt-landing-pages-01",  "DEPT-MKT", "francecentral", "Standard_D2s_v5",  "E10-128GB", "marketing",       "Linux",   "PayAsYouGo",     "prod", "Landing pages",        "2025-06-02", "USR-001"),
    ("vm-0012", "ops-api-gateway-01",    "DEPT-OPS", "northeurope",   "Standard_D2s_v5",  "P10-128GB", "overloaded",      "Linux",   "PayAsYouGo",     "prod", "Passerelle API",       "2025-07-14", "USR-007"),
    ("vm-0013", "fin-reporting-01",      "DEPT-FIN", "westeurope",    "Standard_D4s_v5",  "P10-128GB", "finance",         "Windows", "Reserved_1Year", "prod", "Reporting",            "2025-02-03", "USR-003"),
    ("vm-0014", "rh-paie-01",            "DEPT-RH",  "francecentral", "Standard_D2s_v5",  "E10-128GB", "hr",              "Windows", "PayAsYouGo",     "prod", "Paie",                 "2025-08-19", "USR-010"),
    ("vm-0015", "rh-recrutement-01",     "DEPT-RH",  "northeurope",   "Standard_D2s_v5",  "P10-128GB", "hr",              "Linux",   "PayAsYouGo",     "test", "Recrutement",          "2025-09-01", "USR-009"),
    ("vm-0016", "mkt-crm-01",            "DEPT-MKT", "westeurope",    "Standard_D2s_v5",  "P20-512GB", "marketing",       "Linux",   "Reserved_1Year", "prod", "CRM marketing",        "2025-03-03", "USR-002"),
    ("vm-0017", "fin-budget-proto-01",   "DEPT-FIN", "francecentral", "Standard_D2s_v5",  "E10-128GB", "finance",         "Linux",   "PayAsYouGo",     "dev",  "Prototype budget",     "2025-10-06", "USR-004"),
    ("vm-0018", "rd-batch-compute-01",   "DEPT-RD",  "westeurope",    "Standard_D16s_v5", "P40-2TB",   "rnd",             "Linux",   "Spot",           "prod", "Batch de calcul",      "2025-04-28", "USR-006"),
    ("vm-0019", "ops-datawarehouse-01",  "DEPT-OPS", "northeurope",   "Standard_E8s_v5",  "P30-1TB",   "surdimensionnee", "Linux",   "Reserved_1Year", "prod", "Entrepôt de données",  "2024-12-02", "USR-008"),
    ("vm-0020", "rh-intranet-01",        "DEPT-RH",  "westeurope",    "Standard_D2s_v5",  "P10-128GB", "hr",              "Windows", "PayAsYouGo",     "prod", "Intranet",             "2025-05-12", "USR-010"),
]]

VM_IDS = [v.vm_id for v in VMS]
NV = len(VMS)
VM_ARR = np.array(VM_IDS)
PROFILES = [v.profile for v in VMS]
VCPUS = np.array([SKUS[v.sku][0] for v in VMS], dtype=float)
IOPS_LIMIT = np.array([DISKS[v.disk][2] for v in VMS], dtype=float)


# --------------------------------------------------------------------------- #
# A. Tables d'entreprise PostgreSQL
# --------------------------------------------------------------------------- #
def hourly_price(sku: str, region: str, os_name: str, model: str) -> float:
    vcpu, _, _, base = SKUS[sku]
    price = base * REGIONS[region] + (WINDOWS_PER_VCPU * vcpu if os_name == "Windows" else 0.0)
    return round(price * (1.0 - PRICING[model]), 4)


def write_enterprise_tables(outdir: str) -> None:
    outdir = os.path.join(outdir, "entreprise")
    os.makedirs(outdir, exist_ok=True)

    def save(name, rows, cols):
        pd.DataFrame(rows, columns=cols).to_csv(
            os.path.join(outdir, name), index=False, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")

    def email(prenom, nom):
        s = f"{prenom}.{nom}".lower()
        for a, b in (("è", "e"), ("é", "e"), ("ï", "i"), ("ë", "e"), (" ", "")):
            s = s.replace(a, b)
        return s + "@novatech-rs.example"

    save("departements.csv", DEPARTMENTS,
         ["departement_id", "nom", "code_centre_cout", "responsable_id"])
    save("utilisateurs.csv",
         [(u[0], u[1], u[2], email(u[1], u[2]), u[3], u[4]) for u in USERS],
         ["utilisateur_id", "prenom", "nom", "email", "departement_id", "role"])
    save("catalogue_sku.csv",
         [(k, v[0], v[1], v[2]) for k, v in SKUS.items()],
         ["sku", "vcpu", "ram_gb", "famille"])

    tarifs = []
    for sku in SKUS:
        for region in REGIONS:
            for os_name in ("Linux", "Windows"):
                for model, disc in PRICING.items():
                    tarifs.append((sku, region, os_name, model, int(round(disc * 100)),
                                   hourly_price(sku, region, os_name, model), "USD", SOURCE))
    save("tarifs_vms.csv", tarifs,
         ["sku", "region", "os", "modele_tarification", "remise_pct",
          "prix_horaire_usd", "devise", "source"])

    save("paliers_disque.csv",
         [(k, v[0], v[1], v[2], v[3]) for k, v in DISKS.items()],
         ["palier_disque", "taille_gb", "type", "iops_max", "throughput_mbps"])
    save("tarifs_disque.csv",
         [(k, v[4], "USD", SOURCE) for k, v in DISKS.items()],
         ["palier_disque", "prix_mensuel_usd", "devise", "source"])

    save("vms.csv",
         [(v.vm_id, v.nom, v.service, v.sku, v.region, v.os, v.model, v.disk, v.env,
           v.dept, v.owner, v.created, None) for v in VMS],
         ["vm_id", "nom", "service", "sku", "region", "os", "modele_tarification",
          "palier_disque", "environnement", "departement_id", "proprietaire_id",
          "date_creation", "date_suppression"])

    # Budgets : coût mensuel estimé du parc du département (VM 24/7 + disque) + marge de 15 %
    budgets, bid = [], 0
    for dept_id, *_ in DEPARTMENTS:
        mine = [v for v in VMS if v.dept == dept_id]
        for month in range(1, 13):
            hours = monthrange(YEAR, month)[1] * 24
            cost = sum(hours * hourly_price(v.sku, v.region, v.os, v.model) + DISKS[v.disk][4]
                       for v in mine)
            budget = math.ceil(cost * 1.15 / 50) * 50
            bid += 1
            budgets.append((f"BUD-{bid:03d}", dept_id, YEAR, month, budget, 80,
                            round(budget * 0.80, 2), "USD"))
    save("budgets.csv", budgets,
         ["budget_id", "departement_id", "annee", "mois", "budget_usd",
          "seuil_alerte_pct", "seuil_alerte_usd", "devise"])


# --------------------------------------------------------------------------- #
# Paramètres statiques de simulation par VM
# --------------------------------------------------------------------------- #
def build_vm_params(rng: np.random.Generator) -> dict:
    p = {
        "scale": rng.uniform(0.90, 1.10, NV),
        "mem_base": rng.uniform(20, 45, NV),
        "mem_coef": rng.uniform(0.25, 0.50, NV),
        "disk_base": rng.uniform(35, 70, NV),
        "disk_growth": rng.uniform(2, 8, NV),
        "io_coef": rng.uniform(0.6, 1.4, NV),
        "net_coef": rng.uniform(0.5, 1.5, NV),
        "net_ratio": rng.uniform(0.35, 0.70, NV),
        "sig_floor": 0.004 * VCPUS,          # plancher de l'écart-type d'innovation (vCPU)
        "lo": np.zeros(NV),                  # borne basse de la demande (réflexion)
        "hi": 1.3 * VCPUS,                   # borne haute de la demande (saturation)
    }
    for j, prof in enumerate(PROFILES):
        if prof == "zombie":                 # demande < 0.4 vCPU, mem_base ~ U(9, 14)
            p["mem_base"][j] = rng.uniform(9, 14)
            p["sig_floor"][j], p["lo"][j], p["hi"][j] = 0.006, 0.01, 0.38
        elif prof == "overloaded":           # demande >= 1.9 vCPU en permanence
            p["mem_base"][j] = rng.uniform(62, 70)
            p["mem_coef"][j] = 0.25
            p["lo"][j], p["hi"][j] = 1.90, 2.60
        elif prof == "surdimensionnee":      # charge faible et stable sur un gros SKU
            p["sig_floor"][j] = 0.02
    return p


# --------------------------------------------------------------------------- #
# Demande cible par profil (vectorisée sur un mois)
# --------------------------------------------------------------------------- #
def add_rnd_batches(T, month, n, rng):
    """R&D : 2 à 5 batchs par VM et par jour ouvré (07h-21h, 30-180 min, charge U(0.75, 0.85))."""
    first_dow = dt.date(YEAR, month, 1).weekday()
    for j, prof in enumerate(PROFILES):
        if prof != "rnd":
            continue
        for day in range(n // 1440):
            if (first_dow + day) % 7 >= 5:
                continue
            for _ in range(int(rng.integers(2, 6))):
                start = day * 1440 + int(rng.integers(7 * 60, 21 * 60 + 1))
                dur = int(rng.integers(30, 181))
                level = rng.uniform(0.75, 0.85) * VCPUS[j]
                end = min(start + dur, n)
                T[start:end, j] = np.maximum(T[start:end, j], level)


def add_random_spikes(T, rng):
    """~1 pic impulsionnel / semaine / VM (hors zombies) : 15-60 min, multiplicateur U(1.4, 2.0)."""
    n = T.shape[0]
    weeks = n / (7 * 1440)
    for j, prof in enumerate(PROFILES):
        if prof == "zombie":
            continue
        for _ in range(int(rng.poisson(weeks))):
            s = int(rng.integers(0, n - 60))
            L = int(rng.integers(15, 61))
            T[s:s + L, j] *= rng.uniform(1.4, 2.0)


def month_targets(month: int, n: int, params: dict, rng: np.random.Generator) -> np.ndarray:
    """Demande cible (n, NV) en vCPU pour chaque minute du mois."""
    i = np.arange(n)
    hour = (i % 1440) / 60.0
    dom = i // 1440 + 1
    dim = monthrange(YEAR, month)[1]
    dow = (dt.date(YEAR, month, 1).weekday() + i // 1440) % 7
    wk = dow < 5
    office = ((hour >= 8) & (hour < 18) & wk).astype(float)

    T = np.empty((n, NV))
    for j, v in enumerate(VMS):
        prof, vc, s = v.profile, VCPUS[j], params["scale"][j]
        if prof == "marketing":
            std = 0.30 + 0.30 * office                                   # charge standard (vCPU)
            if month == 12:                                              # 1-24 décembre
                std = np.where(dom <= 24, 0.55 + 0.30 * office, std)
            if month == 11:
                peak = (dom >= 20) & (dom <= 27)                         # Black Friday
            elif month == 7:
                peak = dom <= 14                                         # Soldes
            else:
                peak = np.zeros(n, bool)
            T[:, j] = np.where(peak, vc * (0.70 + 0.20 * office), std) * s
        elif prof == "finance":                                          # 15-20 %, clôture = 3 derniers jours
            T[:, j] = np.where(dom >= dim - 2, 0.80 + 0.15 * office,
                               0.15 + 0.05 * office) * vc * s
        elif prof == "rnd":                                              # base 0.20 / 0.02 vCPU + batchs
            T[:, j] = np.where(wk, 0.20, 0.02)
        elif prof == "hr":                                               # bureau seulement, rien en août
            T[:, j] = 0.015 if month == 8 else np.where(office > 0, 0.02 + 0.18 * office, 0.015)
        elif prof == "steady":                                           # IT-Ops modérée 24/7
            T[:, j] = (0.40 + 0.10 * office) * vc * s
        elif prof == "overloaded":
            T[:, j] = 1.9 + 0.3 * office
        elif prof == "surdimensionnee":
            T[:, j] = 0.9 + 0.5 * office
        elif prof == "zombie":
            T[:, j] = 0.18 + 0.04 * office                               # < 0.4 vCPU

    add_rnd_batches(T, month, n, rng)
    add_random_spikes(T, rng)
    return T


# --------------------------------------------------------------------------- #
# Simulation AR(1) (état reporté d'un mois à l'autre)
# --------------------------------------------------------------------------- #
def simulate_month(T, N, MN, state, params):
    """val(t) = 0.85*val(t-1) + 0.15*cible + sigma*N(0,1), borne basse par réflexion."""
    n = T.shape[0]
    D = np.empty((n, NV))
    M = np.empty((n, NV))
    d, m = state["d"], state["m"]
    lo, hi, floor = params["lo"], params["hi"], params["sig_floor"]
    mb, mc = params["mem_base"], params["mem_coef"]
    for i in range(n):
        d = AR_PHI * d + (1 - AR_PHI) * T[i] + N[i] * (floor + 0.02 * T[i])
        d = np.where(d < lo, 2 * lo - d, d)          # réflexion : évite un plancher plat
        d = np.minimum(np.maximum(d, lo), hi)
        cpu = np.minimum(100.0, 100.0 * d / VCPUS)
        m = np.clip(0.98 * m + 0.02 * (mb + mc * cpu) + MN[i], 2.0, 99.0)
        D[i], M[i] = d, m
    state["d"], state["m"] = d, m
    return D, M


# --------------------------------------------------------------------------- #
# Injection d'anomalies
# --------------------------------------------------------------------------- #
def inject_anomalies(rng, n, cpu, mem):
    """Modifie cpu/mem en place. Retourne masques et métadonnées par ligne."""
    shape = (n, NV)
    total = n * NV
    claimed = np.zeros(shape, bool)          # évite le chevauchement d'anomalies
    masks = {k: np.zeros(shape, bool)
             for k in ("stuck", "gap", "corrupt_cpu", "corrupt_mem", "dup")}
    stuck_len = np.zeros(shape, np.int16)
    gap_len = np.zeros(shape, np.int16)
    delay_min = np.zeros(shape, np.int16)

    def claim(j, s, L):
        if claimed[s:s + L, j].any():
            return False
        claimed[s:s + L, j] = True
        return True

    def run(kind, draw_len, apply):
        target = int(round(ANOMALY_RATE * ANOMALY_WEIGHTS[kind] * total))
        done = tries = 0
        while done < target and tries < 50 * target + 1000:
            tries += 1
            L = draw_len()
            if L >= n:
                continue
            j = int(rng.integers(NV))
            s = int(rng.integers(0, n - L + 1))
            if claim(j, s, L):
                done += apply(j, s, L)

    def a_stuck(j, s, L):                    # la 1re ligne ancre la valeur figée
        cpu[s + 1:s + L, j] = cpu[s, j]
        mem[s + 1:s + L, j] = mem[s, j]
        masks["stuck"][s + 1:s + L, j] = True
        stuck_len[s + 1:s + L, j] = L
        return L - 1

    def a_gap(j, s, L):
        masks["gap"][s:s + L, j] = True
        gap_len[s:s + L, j] = L
        return L

    def a_delay(j, s, L):
        delay_min[s:s + L, j] = rng.integers(10, 46, size=L)
        return L

    def a_corrupt(j, s, L):
        k = int(rng.integers(3))
        if k == 0:
            cpu[s, j] = -20.0; masks["corrupt_cpu"][s, j] = True
        elif k == 1:
            cpu[s, j] = 170.0; masks["corrupt_cpu"][s, j] = True
        else:
            mem[s, j] = np.nan; masks["corrupt_mem"][s, j] = True
        return 1

    def a_dup(j, s, L):
        masks["dup"][s, j] = True
        return 1

    run("stuck", lambda: int(rng.integers(30, 121)), a_stuck)
    run("gap", lambda: int(rng.integers(5, 16)), a_gap)
    run("delay", lambda: int(rng.integers(1, 11)), a_delay)
    run("corrupt", lambda: 1, a_corrupt)
    run("duplicate", lambda: 1, a_dup)
    return masks, stuck_len, gap_len, delay_min


# --------------------------------------------------------------------------- #
# Utilitaires d'écriture
# --------------------------------------------------------------------------- #
def iso_z(a) -> np.ndarray:
    """datetime64 -> chaîne ISO 8601 avec suffixe Z."""
    return np.char.add(np.asarray(a).astype(str), "Z")


def make_msg_ids(seq_vec: np.ndarray) -> np.ndarray:
    """msg_id déterministe : uuid5(NAMESPACE_DNS, 'vm_id-seq_no')."""
    out = np.empty((len(seq_vec), NV), dtype=object)
    seqs = seq_vec.tolist()
    for j, vm in enumerate(VM_IDS):
        out[:, j] = [str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{vm}-{s}")) for s in seqs]
    return out


def fmt(arr) -> np.ndarray:
    return np.array([f"{x:.2f}" for x in arr], dtype=object)


def gt_frame(ctx, idx, column, orig, inj, atype, desc):
    if idx.size == 0:
        return None
    mi, vj = idx // NV, idx % NV
    return pd.DataFrame({
        "timestamp": ctx["ts_str"][mi],
        "month": ctx["label"],
        "vm_id": VM_ARR[vj],
        "seq_no": ctx["seq_vec"][mi],
        "msg_id": ctx["msg_flat"][idx],
        "column_affected": column,
        "original_value": orig,
        "injected_value": inj,
        "anomaly_type": atype,
        "description": desc,
    })


def build_gt(ctx, masks, stuck_len, gap_len, delay_min,
             cpu_clean, mem_clean, cpu, mem, emit_clean, emit_final):
    frames = []
    cc, mc_, c, m = cpu_clean.ravel(), mem_clean.ravel(), cpu.ravel(), mem.ravel()

    # a) Valeurs figées (CPU et RAM consignés séparément, uniquement si la valeur a changé)
    for name, clean, inj in (("cpu_pct", cc, c), ("mem_pct", mc_, m)):
        idx = np.flatnonzero(masks["stuck"].ravel() & (clean != inj))
        L = stuck_len.ravel()[idx]
        frames.append(gt_frame(
            ctx, idx, name, fmt(clean[idx]), fmt(inj[idx]), "STUCK_METRIC",
            [f"{name} figé à {v:.2f} pendant {l} min (capteur bloqué)"
             for v, l in zip(inj[idx], L)]))

    # b) Trous de séquence (messages supprimés du flux)
    idx = np.flatnonzero(masks["gap"].ravel())
    L = gap_len.ravel()[idx]
    frames.append(gt_frame(
        ctx, idx, "ALL", "message_present", "message_missing", "SEQUENCE_GAP",
        [f"Message absent, trou de {l} min consécutives (panne réseau/VM)" for l in L]))

    # c) Retards de transmission
    idx = np.flatnonzero(delay_min.ravel() > 0)
    d = delay_min.ravel()[idx]
    frames.append(gt_frame(
        ctx, idx, "emit_ts", iso_z(emit_clean.ravel()[idx]),
        iso_z(emit_final.ravel()[idx]), "DELAYED_TRANSMISSION",
        [f"emit_ts décalé de {x} min par rapport à event_ts" for x in d]))

    # d) Valeurs hors plage / nulles
    idx = np.flatnonzero(masks["corrupt_cpu"].ravel())
    frames.append(gt_frame(
        ctx, idx, "cpu_pct", fmt(cc[idx]), fmt(c[idx]), "OUT_OF_RANGE",
        [f"cpu_pct hors plage ({v:.0f} %)" for v in c[idx]]))
    idx = np.flatnonzero(masks["corrupt_mem"].ravel())
    frames.append(gt_frame(
        ctx, idx, "mem_pct", fmt(mc_[idx]), np.full(idx.size, "NULL", dtype=object),
        "NULL_VALUE", "mem_pct manquant (NULL)"))

    # e) Doublons stricts
    idx = np.flatnonzero(masks["dup"].ravel())
    frames.append(gt_frame(
        ctx, idx, "msg_id,seq_no", "1 émission", "2 émissions", "DUPLICATE",
        "Ligne ré-émise à l'identique (même msg_id et même seq_no)"))

    frames = [f for f in frames if f is not None]
    if not frames:
        return None
    gt = pd.concat(frames, ignore_index=True)
    return gt.sort_values(["timestamp", "vm_id", "column_affected"], kind="stable")


# --------------------------------------------------------------------------- #
# Programme principal
# --------------------------------------------------------------------------- #
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--months", type=int, default=12, help="Nombre de mois à générer (1-12)")
    ap.add_argument("--outdir", default="data", help="Répertoire de sortie")
    args = ap.parse_args()
    if not 1 <= args.months <= 12:
        raise SystemExit("--months doit être compris entre 1 et 12")
    os.makedirs(args.outdir, exist_ok=True)

    enterprise_dir = os.path.join(args.outdir, "entreprise")
    iot_dir = os.path.join(args.outdir, "iot")

    os.makedirs(enterprise_dir, exist_ok=True)
    os.makedirs(iot_dir, exist_ok=True)

    rng = np.random.default_rng(SEED)
    write_enterprise_tables(args.outdir)
    params = build_vm_params(rng)

    gt_path = os.path.join(args.outdir, "anomalies_ground_truth.csv")
    if os.path.exists(gt_path):
        os.remove(gt_path)

    state = None
    start_idx = 0
    first_gt = True
    totals = {"rows": 0, "stuck": 0, "gap": 0, "delay": 0, "corrupt": 0, "dup": 0}
    cpu_sum = np.zeros(NV); cpu_min = np.full(NV, np.inf); cpu_max = np.full(NV, -np.inf)

    for month in range(1, args.months + 1):
        n = monthrange(YEAR, month)[1] * 1440
        shape = (n, NV)
        label = f"{YEAR}-{month:02d}"

        # --- axe temps --------------------------------------------------------
        ts = np.datetime64(f"{YEAR}-{month:02d}-01T00:00") + np.arange(n).astype("timedelta64[m]")
        ts_s = ts.astype("datetime64[s]")
        ts_str = iso_z(ts_s)
        seq_vec = start_idx + np.arange(n, dtype=np.int64) + 1   # continu sur l'année

        # --- données propres --------------------------------------------------
        T = month_targets(month, n, params, rng)
        if state is None:
            cpu0 = np.minimum(100.0, 100.0 * T[0] / VCPUS)
            state = {"d": T[0].copy(), "m": params["mem_base"] + params["mem_coef"] * cpu0}
        N = rng.normal(0.0, 1.0, shape)
        MN = rng.normal(0.0, 0.05, shape)
        D, M = simulate_month(T, N, MN, state, params)

        cpu = np.round(np.minimum(100.0, 100.0 * D / VCPUS), 2)
        mem = np.round(M, 2)
        gidx = (start_idx + np.arange(n, dtype=float))[:, None]
        disk = np.clip(params["disk_base"] + params["disk_growth"] * gidx / MINUTES_PER_YEAR
                       + rng.normal(0, 0.03, shape), 1.0, 99.5).round(2)
        iops = 5.0 + 0.30 * IOPS_LIMIT * (cpu / 100.0) * params["io_coef"] \
            * rng.lognormal(0.0, 0.15, shape)
        iops = np.round(np.clip(iops, 0, IOPS_LIMIT)).astype(np.int64)
        net_in = (40.0 + 80.0 * cpu * params["net_coef"]) * rng.lognormal(0.0, 0.20, shape)
        net_out = net_in * params["net_ratio"] * rng.lognormal(0.0, 0.25, shape)
        net_in, net_out = np.round(net_in, 2), np.round(net_out, 2)

        emit_clean = ts_s[:, None] + rng.integers(1, 6, size=shape).astype("timedelta64[s]")
        msg_ids = make_msg_ids(seq_vec)

        cpu_sum += cpu.sum(axis=0)
        cpu_min = np.minimum(cpu_min, cpu.min(axis=0))
        cpu_max = np.maximum(cpu_max, cpu.max(axis=0))

        # --- injection d'anomalies -------------------------------------------
        cpu_clean, mem_clean = cpu.copy(), mem.copy()
        masks, stuck_len, gap_len, delay_min = inject_anomalies(rng, n, cpu, mem)
        emit_final = emit_clean + (delay_min.astype(np.int64) * 60).astype("timedelta64[s]")

        # --- vérité terrain ---------------------------------------------------
        ctx = {"ts_str": ts_str, "seq_vec": seq_vec, "msg_flat": msg_ids.ravel(), "label": label}
        gt = build_gt(ctx, masks, stuck_len, gap_len, delay_min,
                      cpu_clean, mem_clean, cpu, mem, emit_clean, emit_final)
        if gt is not None:
            gt.to_csv(gt_path, mode="a", header=first_gt, index=False,
                      quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
            first_gt = False

        # --- assemblage du fichier mensuel (trié par emit_ts = ordre d'arrivée) ----
        keep = np.flatnonzero(~masks["gap"].ravel())
        dups = np.flatnonzero(masks["dup"].ravel())
        sel = np.concatenate([keep, dups])
        emit_flat = emit_final.ravel()
        sel = sel[np.argsort(emit_flat[sel], kind="stable")]
        mi, vj = sel // NV, sel % NV

        df = pd.DataFrame({
            "msg_id": msg_ids.ravel()[sel],
            "vm_id": VM_ARR[vj],
            "seq_no": seq_vec[mi],
            "event_ts": ts_str[mi],
            "emit_ts": iso_z(emit_flat[sel]),
            "power_state": "RUNNING",
            "schema_version": "1.0",
            "cpu_pct": cpu.ravel()[sel],
            "mem_pct": mem.ravel()[sel],
            "disk_used_pct": disk.ravel()[sel],
            "disk_iops": iops.ravel()[sel],
            "net_in_kbps": net_in.ravel()[sel],
            "net_out_kbps": net_out.ravel()[sel],
        })
        out = os.path.join(iot_dir, f"telemetry_{YEAR}_{month:02d}.csv")
        df.to_csv(out, index=False, float_format="%.2f", na_rep="",
                  quoting=csv.QUOTE_MINIMAL, lineterminator="\n")

        # --- compteurs --------------------------------------------------------
        c_stuck, c_gap = int(masks["stuck"].sum()), int(masks["gap"].sum())
        c_delay, c_dup = int((delay_min > 0).sum()), int(masks["dup"].sum())
        c_corr = int(masks["corrupt_cpu"].sum() + masks["corrupt_mem"].sum())
        totals["rows"] += n * NV
        totals["stuck"] += c_stuck; totals["gap"] += c_gap; totals["delay"] += c_delay
        totals["corrupt"] += c_corr; totals["dup"] += c_dup
        print(f"[{label}] {len(df):>8} lignes -> {os.path.basename(out)} | "
              f"stuck={c_stuck} gap={c_gap} delay={c_delay} corrupt={c_corr} dup={c_dup}")

        start_idx += n
        del df, msg_ids, T, N, MN, D, M      # libère la RAM avant le mois suivant

    # --- bilan --------------------------------------------------------------
    n_anom = sum(totals[k] for k in ("stuck", "gap", "delay", "corrupt", "dup"))
    print(f"\nTaux d'anomalies effectif : {100 * n_anom / totals['rows']:.2f} % des lignes théoriques")
    print("\nContrôle CPU (données propres, avant injection) :")
    print(f"{'vm_id':<8}{'profil':<17}{'moy %':>8}{'min %':>8}{'max %':>8}")
    minutes = totals["rows"] / NV
    for j in range(NV):
        print(f"{VM_IDS[j]:<8}{PROFILES[j]:<17}{cpu_sum[j] / minutes:>8.2f}"
              f"{cpu_min[j]:>8.2f}{cpu_max[j]:>8.2f}")


if __name__ == "__main__":
    main()