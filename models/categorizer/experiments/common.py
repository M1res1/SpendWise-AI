"""Shared helpers: load the data splits, score a model, save one results row."""
import json
import os
import time

import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")   # models/categorizer/data
RESULTS = os.path.join(HERE, "results")
CATEGORIES = json.load(open(os.path.join(DATA, "labels.json"), encoding="utf-8"))["categories"]

# test sets every model is scored on (same rows, same metrics)
TEST_SETS = {
    "test": "test_provisional.csv",   # 1,008 rows from our dataset (same templates as train)
    "messy": "messy_test.csv",        # 180 hand-written rows: new merchants, typos, slang
}


def load(name):
    """Return (texts, labels) for train / val / test / messy."""
    file = {"train": "train.csv", "val": "val.csv", **TEST_SETS}.get(name, name)
    df = pd.read_csv(os.path.join(DATA, file))
    label_col = "category" if "category" in df else "auto_category"
    return df["text"].astype(str).tolist(), df[label_col].tolist()


def score(predict_fn, name, info):
    """Run predict_fn(list_of_texts) -> list_of_labels on val + every test set.
    info: dict with model, family, built_by, params, size_mb, train_sec, device."""
    row = dict(info)
    for split in ["val", *TEST_SETS]:
        X, y = load(split)
        t0 = time.time()
        pred = predict_fn(X)
        secs = time.time() - t0
        row[f"{split}_acc"] = round(100 * accuracy_score(y, pred), 1)
        row[f"{split}_macroF1"] = round(100 * f1_score(y, pred, labels=CATEGORIES,
                                                      average="macro", zero_division=0), 1)
        if split == "test":
            row["ms_per_text"] = round(1000 * secs / len(X), 2)
        if split == "messy":  # keep mistakes on the hard set for the report
            err = pd.DataFrame({"text": X, "gold": y, "pred": pred})
            err[err.gold != err.pred].to_csv(os.path.join(RESULTS, f"errors_messy_{name}.csv"),
                                            index=False, encoding="utf-8-sig")
    os.makedirs(RESULTS, exist_ok=True)
    pd.DataFrame([row]).to_csv(os.path.join(RESULTS, f"row_{name}.csv"), index=False)
    print(f"{info['model']:38} val {row['val_acc']:5.1f}  test {row['test_acc']:5.1f}  "
          f"messy {row['messy_acc']:5.1f} (macro-F1 {row['messy_macroF1']:.1f})")
    return row


def file_mb(path):
    if os.path.isdir(path):
        return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(path) for f in fs) / 1e6
    return os.path.getsize(path) / 1e6
