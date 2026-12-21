#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse, calendar, json, os
import pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument("--tables", default="data/entreprise")            # dossier des tables d'entreprise
ap.add_argument("--telemetry", default="data/iot")             # dossier des telemetry_AAAA_MM.csv (défaut : --tables)
ap.add_argument("--year", type=int, default=2026)
ap.add_argument("--months", type=int, default=12)        # nombre de mois à facturer
a = ap.parse_args()
TEL = a.telemetry or a.tables
SHARE, EGRESS = 0.35, 0.087                              # part du trafic sortant vers Internet ; USD/Go (illustratif)
ACCOUNT, COMPANY, CUR = "BA-NOVATECH-001", "Novatech Retail & Supply", "USD"
PCAT = {"PayAsYouGo": "Standard", "Reserved_1Year": "Committed", "Spot": "Dynamic"}

vms = pd.read_csv(f"{a.tables}/vms.csv")
vms["date_creation"] = pd.to_datetime(vms["date_creation"], errors="coerce")
vms["date_suppression"] = pd.to_datetime(vms["date_suppression"], errors="coerce")
tv = pd.read_csv(f"{a.tables}/tarifs_vms.csv"); td = pd.read_csv(f"{a.tables}/tarifs_disque.csv")
dept = dict(pd.read_csv(f"{a.tables}/departements.csv")[["departement_id", "nom"]].values)
price = {(r.sku, r.region, r.os, r.modele_tarification): r.prix_horaire_usd for r in tv.itertuples()}
dprice = dict(td[["palier_disque", "prix_mensuel_usd"]].values)

# Go sortants vers Internet par VM et par jour : moyenne du débit x 86 400 s (robuste aux trous), doublons retirés
eg = {}
for m in range(1, a.months + 1):
    p = f"{TEL}/telemetry_{a.year}_{m:02d}.csv"
    if not os.path.exists(p):
        print("fichier absent (bande passante = 0) :", p); continue
    t = pd.read_csv(p, usecols=["msg_id", "vm_id", "event_ts", "net_out_kbps"]).drop_duplicates("msg_id")
    t["net_out_kbps"] = pd.to_numeric(t["net_out_kbps"], errors="coerce").clip(lower=0)
    t["day"] = t["event_ts"].str[:10]
    eg.update((t.groupby(["vm_id", "day"])["net_out_kbps"].mean() * 86400 / 8 / 1e6 * SHARE).to_dict())

last = pd.Timestamp(a.year, a.months, calendar.monthrange(a.year, a.months)[1])
rows = []
for v in vms.itertuples():
    sub, subname = v.departement_id, dept.get(v.departement_id, v.departement_id)
    base = f"/subscriptions/{sub}/resourceGroups/rg-{sub.lower()}/providers/Microsoft.Compute"
    tags = json.dumps({"departement": sub, "environnement": v.environnement, "proprietaire": v.proprietaire_id},
                      ensure_ascii=False)
    p = price[(v.sku, v.region, v.os, v.modele_tarification)]
    lp = price[(v.sku, v.region, v.os, "PayAsYouGo")]
    dp = dprice[v.palier_disque]
    for d in pd.date_range(f"{a.year}-01-01", last):
        if d < v.date_creation or (pd.notna(v.date_suppression) and d > v.date_suppression):
            continue
        dim = d.days_in_month
        bps = d.strftime("%Y-%m-01T00:00:00Z"); bpe = (d.replace(day=1) + pd.offsets.MonthBegin(1)).strftime("%Y-%m-%dT00:00:00Z")
        s, e = d.strftime("%Y-%m-%dT00:00:00Z"), (d + pd.Timedelta(days=1)).strftime("%Y-%m-%dT00:00:00Z")
        gb = eg.get((v.vm_id, d.strftime("%Y-%m-%d")), 0.0)
        # (service, catégorie, type, ressource, nom, sku, description, qté conso, unité conso, qté prix, unité prix, prix liste, prix payé, catégorie de prix)
        lines = [("Virtual Machines", "Compute", "Virtual machine", f"{base}/virtualMachines/{v.nom}", v.nom, v.sku,
                  f"{v.sku} {v.os} {v.modele_tarification}", 24, "Hours", 24, "Hours", lp, p, PCAT[v.modele_tarification]),
                 ("Managed Disks", "Storage", "Disk", f"{base}/disks/{v.nom}-osdisk", f"{v.nom}-osdisk", v.palier_disque,
                  f"Managed disk {v.palier_disque}", 24, "Hours", round(1 / dim, 6), "Month", dp, dp, "Standard")]
        if gb > 0:
            lines.append(("Bandwidth", "Networking", "Virtual machine", f"{base}/virtualMachines/{v.nom}", v.nom,
                          "Internet-Egress", "Sortie Internet (part du trafic sortant)", round(gb, 3), "GB", round(gb, 3), "GB",
                          EGRESS, EGRESS, "Standard"))
        for svc, scat, rtype, rid, rname, sku, desc, cq, cu, pq, pu, lup, up, pcat in lines:
            rows.append({"billed_cost": round(up * pq, 4), "billing_account_id": ACCOUNT, "billing_account_name": COMPANY,
                         "billing_currency": CUR, "billing_period_start": bps, "billing_period_end": bpe,
                         "charge_category": "Usage", "charge_description": desc, "charge_frequency": "Usage-Based",
                         "charge_period_start": s, "charge_period_end": e, "consumed_quantity": cq, "consumed_unit": cu,
                         "contracted_cost": round(lup * pq, 4), "effective_cost": round(up * pq, 4),
                         "list_cost": round(lup * pq, 4), "list_unit_price": lup, "pricing_category": pcat,
                         "pricing_quantity": pq, "pricing_unit": pu, "provider_name": "Microsoft",
                         "region_id": v.region, "region_name": v.region, "resource_id": rid, "resource_name": rname,
                         "resource_type": rtype, "service_category": scat, "service_name": svc, "sku_id": sku,
                         "sub_account_id": sub, "sub_account_name": subname, "tags": tags,
                         "x_vm_id": v.vm_id, "x_environnement": v.environnement})

b = pd.DataFrame(rows)
out = os.path.join(a.tables, f"billing_focus_{a.year}.csv")
b.to_csv(out, index=False)
print(f"{len(b)} lignes -> {out}")
print(b.groupby("service_name")["billed_cost"].agg(["count", "sum"]).round(2).to_string())

# Contrôle : écart (%) entre coût facturé et budget, par département et par mois
b["mois"] = b["billing_period_start"].str[5:7].astype(int)
real = b.groupby(["sub_account_id", "mois"])["billed_cost"].sum().reset_index()
bud = pd.read_csv(f"{a.tables}/budgets.csv").query("annee == @a.year")
bud = bud.rename(columns={"departement_id": "sub_account_id"})[["sub_account_id", "mois", "budget_usd"]]
x = real.merge(bud, on=["sub_account_id", "mois"])
x["ecart_%"] = ((x["billed_cost"] / x["budget_usd"] - 1) * 100).round(1)
print("\nÉcart coût / budget (%) :"); print(x.pivot(index="mois", columns="sub_account_id", values="ecart_%").to_string())