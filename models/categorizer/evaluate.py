"""
Accuracy of the trained adapter on val and test.

Usage:
    python evaluate.py                     # val.jsonl + test_provisional.jsonl
    python evaluate.py --files data/test_gold.jsonl   # after Rustam's labels are done
Writes errors_<file>.csv so you can look at the mistakes.
"""
import argparse
import json
import os
import time

import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

from categorize import CATEGORIES, categorize_batch

p = argparse.ArgumentParser()
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
p.add_argument("--files", nargs="+",
               default=[os.path.join(DATA, f) for f in ("val.jsonl", "test_provisional.jsonl")])
args = p.parse_args()

summary = []
for path in args.files:
    if not os.path.exists(path):
        print("skip (not found):", path)
        continue
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    texts = [r["messages"][1]["content"] for r in rows]
    gold = [r["messages"][2]["content"] for r in rows]
    t0 = time.time()
    pred = categorize_batch(texts)
    secs = time.time() - t0
    acc = accuracy_score(gold, pred)
    name = os.path.basename(path)
    print(f"\n===== {name}: {len(rows)} rows, accuracy = {acc:.1%}  ({secs:.0f}s) =====")
    print(classification_report(gold, pred, labels=CATEGORIES, digits=3, zero_division=0))
    cm = pd.DataFrame(confusion_matrix(gold, pred, labels=CATEGORIES),
                      index=[f"true_{c}" for c in CATEGORIES], columns=CATEGORIES)
    print(cm.to_string())
    err = pd.DataFrame({"text": texts, "gold": gold, "pred": pred})
    err[err.gold != err.pred].to_csv(f"errors_{name.replace('.jsonl', '')}.csv",
                                    index=False, encoding="utf-8-sig")
    summary.append((name, len(rows), acc))

print("\nSUMMARY")
for name, n, acc in summary:
    print(f"  {name:28} n={n:5}  accuracy={acc:.1%}")
