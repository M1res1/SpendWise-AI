"""
Build the categorizer's train / val / test files from the team dataset.

    python data/generate.py                      # (repo root) -> data/transactions.csv
    python data/make_labeling_sample.py          # (repo root) -> data/for_labeling.csv
    python models/categorizer/prepare_data.py    # -> models/categorizer/data/

Rules (so the test score is honest):
- test = the rows in for_labeling.csv (the set Rustam checked by hand); none of their texts
  appear in train or val;
- duplicates (ignoring case) are removed; big classes are capped at 400 rows;
- val is 15% per class, split by template (same text with the numbers removed), so one
  template is never in both train and val;
- rare classes in train are upsampled to 150 rows.
Writes train/val/test_provisional as .csv (for experiments/) and .jsonl (chat format for train.py).
"""
import argparse
import json
import os
import re

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
p = argparse.ArgumentParser()
p.add_argument("--transactions", default=os.path.join(ROOT, "data", "transactions.csv"))
p.add_argument("--test", default=os.path.join(ROOT, "data", "for_labeling.csv"))
p.add_argument("--out", default=os.path.join(HERE, "data"))
args = p.parse_args()

CATS = ["food", "transport", "bills", "shopping", "health", "education", "entertainment",
        "transfer", "other"]
SYSTEM = ("You categorize bank/payment transaction descriptions from Uzbekistan (Uzbek, Russian "
          "or mixed). Answer with exactly one category: " + ", ".join(CATS) + ".")
CAP, VAL_SHARE, MIN_ROWS = 400, 0.15, 150
rng = np.random.default_rng(42)


def clean(s):
    return re.sub(r"\s+", " ", str(s)).strip()


def template(s):  # "Korzinka #12" and "Korzinka #7" are the same template
    return re.sub(r"\s+", " ", re.sub(r"#\s*\d+", "", s.lower())).strip(" :-")


t = pd.read_csv(args.transactions)
lab = pd.read_csv(args.test)
t["description"] = t.description.map(clean)
lab["description"] = lab.description.map(clean)

# train/val pool: everything except texts that are in the test set
pool = t.copy()
pool["text"] = pool.description
pool["key"] = pool.text.map(template)
pool = pool[~pool.text.str.lower().isin(set(lab.description.str.lower()))]
pool["tl"] = pool.text.str.lower()
pool = pool.drop_duplicates("tl")
pool = pool.sample(frac=1, random_state=42)
pool = pool.groupby("category", group_keys=False).head(CAP)

# val split by template, per class
pool["split"] = "train"
for c, g in pool.groupby("category"):
    keys = sorted(g.key.unique())
    rng.shuffle(keys)
    sizes, n, val_keys = g.key.value_counts(), 0, []
    for k in keys:
        if n >= VAL_SHARE * len(g):
            break
        val_keys.append(k)
        n += sizes[k]
    pool.loc[(pool.category == c) & (pool.key.isin(val_keys)), "split"] = "val"

cols = ["text", "category"]
train = pool[pool.split == "train"][cols].copy()
val = pool[pool.split == "val"][cols].copy()
parts = [train.assign(is_upsampled=False)]
for c, g in train.groupby("category"):
    if len(g) < MIN_ROWS:
        parts.append(g.sample(MIN_ROWS - len(g), replace=True, random_state=1)
                     .assign(is_upsampled=True))
train = pd.concat(parts).sample(frac=1, random_state=7).reset_index(drop=True)
val = val.sample(frac=1, random_state=7).reset_index(drop=True)
test = (lab[["id", "description"]].rename(columns={"description": "text"})
        .merge(t[["id", "category"]].rename(columns={"category": "auto_category"}), on="id"))


def write_jsonl(df, path, label_col):
    with open(path, "w", encoding="utf-8") as f:
        for _, r in df.iterrows():
            msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": r.text},
                    {"role": "assistant", "content": r[label_col]}]
            f.write(json.dumps({"messages": msgs}, ensure_ascii=False) + "\n")


os.makedirs(args.out, exist_ok=True)
for name, df, label_col in [("train", train, "category"), ("val", val, "category"),
                            ("test_provisional", test, "auto_category")]:
    df.to_csv(os.path.join(args.out, f"{name}.csv"), index=False)
    write_jsonl(df, os.path.join(args.out, f"{name}.jsonl"), label_col)
with open(os.path.join(args.out, "labels.json"), "w", encoding="utf-8") as f:
    json.dump({"categories": CATS, "system_prompt": SYSTEM}, f, ensure_ascii=False, indent=2)

stats = pd.DataFrame({"train_unique": train[~train.is_upsampled].category.value_counts(),
                      "train_total": train.category.value_counts(),
                      "val": val.category.value_counts(),
                      "test": test.auto_category.value_counts()}).reindex(CATS)
print(stats.fillna(0).astype(int))
print("Saved to", os.path.abspath(args.out))
