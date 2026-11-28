"""Scenario 3: sudden churn spike among residential customers.

mode="hidden"  -> a nightly dunning job ran on a stale balance table and sent a false
                  "service will be suspended" SMS to one billing cycle; customers left.
mode="obvious" -> a competitor's 50 % discount pulls away price-sensitive customers.
Misleading data in both modes: exit-survey reason defaults to "cena" (price),
a competitor campaign and an old price-increase notice exist anyway.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ...core.events import Dataset, Source
from .common import START, duplicate_random, fmt

DAYS = 40
EVENT_DAY = 20
N = 3000


def generate(mode: str = "hidden", noise: float = 0.3, seed: int = 0) -> Dataset:
    rng = np.random.default_rng(seed)
    hidden = mode == "hidden"
    cust = pd.DataFrame({
        "customer_id": [f"K{100000 + i}" for i in range(N)],
        "segment": rng.choice(["standard", "price_sensitive", "family"], N, p=[0.5, 0.25, 0.25]),
        "region": rng.choice(["Bratislava", "Trnava", "Nitra", "Žilina"], N, p=[0.4, 0.2, 0.2, 0.2]),
        "bill_cycle": rng.choice(["C1", "C2", "C3", "C4"], N),
        "tariff_changed": rng.random(N) < 0.3,
    })

    sms, churn = [], []
    # routine SMS traffic
    for d in range(DAYS):
        day = START + pd.Timedelta(days=d)
        for cid in cust.customer_id.sample(int(60 + 80 * noise), random_state=int(rng.integers(1e9))):
            sms.append((day + pd.Timedelta(hours=float(rng.uniform(8, 20))), cid, str(rng.choice(["INVOICE_READY", "PROMO_DATA", "PAYMENT_OK"]))))
    jobs = []
    for d in range(DAYS):
        day = START + pd.Timedelta(days=d)
        jobs.append((day + pd.Timedelta(hours=1, minutes=50), "DUNNING_RUN", "OK", "processed"))
        jobs.append((day + pd.Timedelta(hours=3), "INVOICE_BATCH", "OK", "processed"))
    if hidden:
        jobs.append((START + pd.Timedelta(days=EVENT_DAY, hours=1, minutes=55), "DUNNING_RUN C3", "WARN", "balance snapshot stale (replica lag 26h)"))
        victims = cust[cust.bill_cycle == "C3"].customer_id.to_numpy()
        t_sms = START + pd.Timedelta(days=EVENT_DAY, hours=2, minutes=13)
        for cid in victims:
            sms.append((t_sms + pd.Timedelta(seconds=float(rng.uniform(0, 1800))), cid, "SUSPENSION_NOTICE"))
            if rng.random() < 0.22:
                churn.append((t_sms + pd.Timedelta(hours=float(rng.gamma(2, 14))), cid))
    else:
        ps = cust[cust.segment == "price_sensitive"].customer_id.to_numpy()
        for cid in ps:
            if rng.random() < 0.18:
                churn.append((START + pd.Timedelta(days=EVENT_DAY, hours=float(rng.uniform(0, 24 * 12))), cid))
    # baseline churn
    for cid in cust.customer_id:
        if rng.random() < 0.035:
            churn.append((START + pd.Timedelta(days=float(rng.uniform(0, DAYS))), cid))
    ch = pd.DataFrame(churn, columns=["churn_time", "customer_id"]).drop_duplicates("customer_id").sort_values("churn_time")
    ch = ch[ch.churn_time < START + pd.Timedelta(days=DAYS)]
    # exit survey: "cena" is the pre-selected default -> misleading
    ch["exit_reason"] = rng.choice(["cena", "kvalita siete", "zákaznícky servis", "iné"], len(ch), p=[0.58, 0.14, 0.14, 0.14])
    ch = duplicate_random(ch.reset_index(drop=True), 0.05 * noise, rng)
    ch["churn_time"] = fmt(ch["churn_time"])

    sm = pd.DataFrame(sms, columns=["time", "customer_id", "template"]).sort_values("time")
    sm["time"] = fmt(sm["time"])
    jb = pd.DataFrame(jobs, columns=["time", "job", "status", "note"]).sort_values("time")
    jb["text"] = jb["job"] + " " + jb["status"] + " " + jb["note"]
    jb["time"] = fmt(jb["time"])
    market = pd.DataFrame([
        (START + pd.Timedelta(days=EVENT_DAY - 2), "Konkurent A", "Akcia: 50 % zľava na 6 mesiacov pre nových zákazníkov"),
        (START + pd.Timedelta(days=8), "Konkurent B", "Nová TV ponuka"),
    ], columns=["date", "competitor", "description"])
    market["date"] = market["date"].dt.strftime("%Y-%m-%d")
    tariff = pd.DataFrame([(START + pd.Timedelta(days=5), "Oznámenie o úprave cien (+1,50 EUR) pre vybrané tarify")], columns=["date", "description"])
    tariff["date"] = tariff["date"].dt.strftime("%Y-%m-%d")

    tables = {"churn": ch, "customers": cust, "sms_log": sm, "billing_jobs": jb, "market": market, "tariff_notices": tariff}
    sources = {
        "crm": Source("crm", "CRM: churn & exit survey, customer base", ["churn", "customers"], 0.8, time_cols={"churn": "churn_time"},
                      description="Exit survey reason has a pre-selected default (cena)."),
        "sms": Source("sms", "SMS gateway log", ["sms_log"], 0.95, time_cols={"sms_log": "time"}),
        "billing": Source("billing", "Billing job scheduler", ["billing_jobs"], 0.9, time_cols={"billing_jobs": "time"}),
        "market": Source("market", "Market intelligence", ["market", "tariff_notices"], 0.7, time_cols={"market": "date", "tariff_notices": "date"}),
    }
    truth = {"cause": "false_suspension" if hidden else "competitor_price", "mode": mode, "noise": noise, "seed": seed,
             "explanation": "A dunning run on a stale balance table sent false suspension SMS to billing cycle C3." if hidden
             else "Competitor discount pulled away price-sensitive customers."}
    meta = {
        "title": "Sudden churn spike among residential customers",
        "symptom_summary": "Hundreds of customers cancelled within days. The exit survey says 'price' and a competitor just launched a discount.",
        "dedup": {"churn": ["customer_id"]},
        "timeline": {
            "billing_jobs": {"time": "time", "entity": "job", "kind": "status", "detail": ["note"]},
            "market": {"time": "date", "entity": "competitor", "kind": "market", "detail": ["description"]},
            "tariff_notices": {"time": "date", "entity": "", "kind": "tariff notice", "detail": ["description"]},
        },
    }
    return Dataset("churn_sms", "churn_spike", tables, sources, truth=truth, meta=meta)
