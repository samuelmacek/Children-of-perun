"""Download the Huawei telco alarm datasets from gCastle (MIT licence).

Dataset source: https://github.com/gcastle-hub/dataset
NeurIPS 2023 CSL competition (Causal Structure Learning from Event Sequences
and Prior Knowledge): https://gcastle-hub.github.io/csl-competition/
"""

import csv
import subprocess
from pathlib import Path


def main() -> None:
    target = Path(__file__).resolve().parents[1] / "data" / "external" / "huawei"
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "--depth", "1", "https://github.com/gcastle-hub/dataset.git", str(target)],
            check=True,
        )

    count = 0
    for path in target.glob("csl_espk/dataset_*/rca_prior.csv"):
        with path.open(encoding="utf-8", newline="") as labels:
            rows = csv.reader(labels)
            next(rows, None)
            count += sum(1 for row in rows if row)
    print(f"Found {count} labelled incidents in {target}.")


if __name__ == "__main__":
    main()
