"""Balanced sample of transactions for manual labeling (category column removed)."""
import csv
import random

random.seed(42)
with open("data/transactions.csv", newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

by_cat = {}
for r in rows:
    by_cat.setdefault(r["category"], []).append(r)

sample = []
for cat, items in sorted(by_cat.items()):
    sample += random.sample(items, min(len(items), 112))
random.shuffle(sample)

fields = ["id", "user_id", "date", "amount", "type", "description"]
with open("data/for_labeling.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows(sample)
print("rows for labeling:", len(sample))
