"""Huawei alarm storms with the engine's status guard (diag_ok / diag_wrong / undetermined)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
from drhouse.core.engine import Engine
from drhouse.core.status import investigation_status
from drhouse.data.huawei_alarms import list_cases, load_case

rows = []
for c in list_cases():
    ds, kb = load_case(c)
    eng = Engine(ds, kb); inv = eng.run()
    rows.append({"case": c, "net": c.split("_")[0], "truth": ds.truth["cause"], "verdict": inv.verdict,
                 "status": investigation_status(eng, inv)["status"]})
df = pd.DataFrame(rows)
df["ok"] = df.verdict == df.truth
diag = df.status.isin(["DIAGNOSED", "MULTIPLE"])
df["diag_ok"], df["diag_wrong"], df["undet"] = diag & df.ok, diag & ~df.ok, df.status == "UNDETERMINED"
out = Path(__file__).resolve().parents[1] / "data" / "eval_1129" / "huawei_status.csv"
df.to_csv(out, index=False)
s = df.groupby("net")[["ok", "diag_ok", "diag_wrong", "undet"]].mean()
s.loc["ALL"] = df[["ok", "diag_ok", "diag_wrong", "undet"]].mean()
print(s.round(3).to_string()); print("n =", len(df)); print(df.status.value_counts().to_dict())
