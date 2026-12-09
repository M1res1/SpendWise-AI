"""Collect every results/row_*.csv into one comparison table (CSV + Markdown).
Run:  python make_table.py
"""
import glob
import os

import pandas as pd

from common import RESULTS

order = ["baseline", "classic ML", "own neural net", "pretrained LLM"]
df = pd.concat([pd.read_csv(f) for f in glob.glob(os.path.join(RESULTS, "row_*.csv"))])
df["_o"] = df.family.map({f: i for i, f in enumerate(order)})
df = df.sort_values(["_o", "messy_acc"]).drop(columns="_o")
cols = ["model", "family", "built_by", "val_acc", "test_acc", "test_macroF1", "messy_acc",
        "messy_macroF1", "ms_per_text", "device", "params", "size_mb", "train_sec"]
df = df[cols]
df.to_csv(os.path.join(RESULTS, "comparison.csv"), index=False)


def fmt_params(n):
    n = float(n)
    return "0" if n == 0 else f"{n / 1e9:.2f}B" if n >= 1e9 else f"{n / 1e6:.2f}M" if n >= 1e6 else f"{n / 1e3:.0f}K"


md = df.copy()
md["params"] = md.params.map(fmt_params)
md = md.fillna("")
header = ["Model", "Type", "Built by", "Val acc %", "Test acc %", "Test macro-F1", "Messy acc %",
          "Messy macro-F1", "ms / text", "Device", "Params", "Size MB", "Train s"]
lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in md.itertuples(index=False)]
table = "\n".join(lines)
open(os.path.join(RESULTS, "comparison.md"), "w", encoding="utf-8").write(table + "\n")
print(table)
