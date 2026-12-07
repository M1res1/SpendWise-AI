#!/usr/bin/env python3
"""Train and evaluate the spending-forecast LSTM.

Needs: numpy, torch, matplotlib (training only; the backend needs none of them).

    python data/generate.py                 # makes data/transactions.csv
    python models/forecast/train.py         # trains, evaluates, writes results

Writes, next to this file:
    lstm_weights.json        weights for forecast.py (pure-Python inference)
    results/metrics.json     MAE / RMSE per period for every model
    results/RESULTS.md       the same as a table
    results/pred_vs_actual.png, results/error_by_period.png

Evaluation is a time split: the last TEST_DAYS days of every user are never seen in
training. A forecast is made from every day in that block (origin), and its day / week /
month totals are compared with what the user really spent.
"""
import argparse
import csv
import json
import math
import random
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import matplotlib
import numpy as np
import torch
from torch import nn

import forecast as fc

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
TEST_DAYS = 60   # held-out block at the end of each user's history
VAL_DAYS = 45    # block before the test block, used only to pick the best epoch
HIDDEN = 32
PERIODS = {"day": 1, "week": 7, "month": 30}


# ---------- data ----------

def load_daily(csv_path: Path) -> dict[int, tuple[date, list[float]]]:
    """user_id -> (first_day, zero-filled daily expense totals)."""
    by_user = defaultdict(lambda: defaultdict(float))
    first, last = {}, {}
    with open(csv_path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            uid, d = int(r["user_id"]), date.fromisoformat(r["date"])
            first[uid] = min(first.get(uid, d), d)
            last[uid] = max(last.get(uid, d), d)
            if r["type"] == "expense":
                by_user[uid][d] += float(r["amount"])
    out = {}
    for uid in sorted(first):
        n = (last[uid] - first[uid]).days + 1
        out[uid] = (first[uid],
                    [by_user[uid].get(first[uid] + timedelta(days=i), 0.0) for i in range(n)])
    return out


def windows(series, first_day, origins):
    """Build model inputs for forecast origins (index of the last observed day)."""
    xs, extras, ys, scales, meta = [], [], [], [], []
    for t in origins:
        last_day = first_day + timedelta(days=t)
        scale, seq, extra = fc.make_inputs(series[:t + 1], last_day)
        if seq is None:
            continue
        xs.append(seq)
        extras.append(extra)
        ys.append([v / scale for v in series[t + 1:t + 1 + fc.HORIZON]])
        scales.append(scale)
        meta.append((t, last_day))
    return xs, extras, ys, scales, meta


def split(data):
    """Time split per user:  | train targets | val targets | test targets |."""
    train, val, test = defaultdict(list), defaultdict(list), defaultdict(list)
    for uid, (first_day, s) in data.items():
        n = len(s)
        cutoff = n - TEST_DAYS          # index of the first test day
        vcut = cutoff - VAL_DAYS        # index of the first validation day
        # an origin t uses days ..t as input and predicts t+1 .. t+HORIZON
        tr = range(fc.SEQ_LEN - 1, vcut - fc.HORIZON)
        va = range(max(fc.SEQ_LEN - 1, vcut - 1), cutoff - fc.HORIZON)
        te = range(cutoff - 1, n - fc.HORIZON)
        for part, origins in ((train, tr), (val, va), (test, te)):
            xs, ex, ys, sc, meta = windows(s, first_day, origins)
            part["x"] += xs
            part["extra"] += ex
            part["y"] += ys
            part["scale"] += sc
            part["meta"] += [(uid,) + m for m in meta]
    return train, val, test


# ---------- model ----------

class LSTMForecaster(nn.Module):
    def __init__(self, n_in, n_extra, hidden=HIDDEN, horizon=fc.HORIZON):
        super().__init__()
        self.lstm = nn.LSTM(n_in, hidden, batch_first=True)
        self.head = nn.Linear(hidden + n_extra, horizon)
        nn.init.zeros_(self.head.weight)  # start exactly at the 30-day-mean baseline
        nn.init.zeros_(self.head.bias)

    def forward(self, x, extra):
        _, (h, _) = self.lstm(x)
        adj = torch.tanh(self.head(torch.cat([h[-1], extra], dim=1))) * fc.MAX_LOG_ADJ
        return extra[:, 1:2] * torch.exp(adj)  # m30 * correction


def loss_fn(pred, y):
    """Robust (Huber) error per day plus absolute error of week and month totals.

    Daily spending has rare huge purchases; squared error would chase them.
    """
    daily = nn.functional.huber_loss(pred, y, delta=1.0)
    week = (pred[:, :7].sum(1) - y[:, :7].sum(1)).abs().mean() / 7
    month = (pred.sum(1) - y.sum(1)).abs().mean() / 30
    return daily + week + month


def _tensors(part):
    return (torch.tensor(part["x"], dtype=torch.float32),
            torch.tensor(part["extra"], dtype=torch.float32),
            torch.tensor(part["y"], dtype=torch.float32))


def train_model(train, valid, epochs, seed):
    torch.manual_seed(seed)
    random.seed(seed)
    x, e, y = _tensors(train)
    vx, ve, vy = _tensors(valid)
    tr = list(range(len(x)))
    model = LSTMForecaster(x.shape[2], e.shape[1])
    opt = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-4)
    with torch.no_grad():
        best = loss_fn(model(vx, ve), vy).item()
    best_state = {k: t.clone() for k, t in model.state_dict().items()}
    print(f"baseline val loss {best:.4f}")
    for ep in range(epochs):
        model.train()
        random.shuffle(tr)
        for i in range(0, len(tr), 128):
            b = tr[i:i + 128]
            opt.zero_grad()
            loss = loss_fn(model(x[b], e[b]), y[b])
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
        model.eval()
        with torch.no_grad():
            v = loss_fn(model(vx, ve), vy).item()
        if v < best:
            best, best_state = v, {k: t.clone() for k, t in model.state_dict().items()}
        if ep % 5 == 0 or ep == epochs - 1:
            print(f"epoch {ep:3d}  val loss {v:.4f}  best {best:.4f}")
    model.load_state_dict(best_state)
    return model


def export(model, path: Path):
    sd = {k: v.detach().numpy().round(6).tolist() for k, v in model.state_dict().items()}
    w = {
        "name": f"lstm-h{HIDDEN}",
        "hidden": HIDDEN,
        "seq_len": fc.SEQ_LEN,
        "horizon": fc.HORIZON,
        "w_ih": sd["lstm.weight_ih_l0"], "w_hh": sd["lstm.weight_hh_l0"],
        "b_ih": sd["lstm.bias_ih_l0"], "b_hh": sd["lstm.bias_hh_l0"],
        "head_w": sd["head.weight"], "head_b": sd["head.bias"],
    }
    path.write_text(json.dumps(w, separators=(",", ":")), encoding="utf-8")
    return w


# ---------- baselines ----------

def baseline_mean30(series, t):
    """What the backend does today: average of the last 30 days, flat."""
    w = series[max(0, t - 29):t + 1]
    m = sum(w) / len(w)
    return [m] * fc.HORIZON


def baseline_weekday(series, t, weeks=4):
    """Seasonal naive: each future day = mean of the same weekday in the last 4 weeks."""
    out = []
    for k in range(1, fc.HORIZON + 1):
        same = [series[t + k - 7 * j] for j in range(1, weeks + 1) if 0 <= t + k - 7 * j <= t]
        same = same or [series[t]]
        out.append(sum(same) / len(same))
    return out


# ---------- evaluation ----------

def metrics(preds, actuals):
    res = {}
    for p, days in PERIODS.items():
        err = [sum(pr[:days]) - sum(ac[:days]) for pr, ac in zip(preds, actuals)]
        tot = [sum(ac[:days]) for ac in actuals]
        mae = sum(abs(e) for e in err) / len(err)
        rmse = math.sqrt(sum(e * e for e in err) / len(err))
        res[p] = {"MAE": round(mae), "RMSE": round(rmse),
                  "WAPE_%": round(100 * sum(abs(e) for e in err) / sum(tot), 1)}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(REPO / "data" / "transactions.csv"))
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    data = load_daily(Path(args.data))
    train, valid, test = split(data)
    print(f"users={len(data)} windows: train={len(train['x'])} val={len(valid['x'])} "
          f"test={len(test['x'])}")

    model = train_model(train, valid, args.epochs, args.seed)
    w = export(model, HERE / "lstm_weights.json")

    # LSTM predictions with the exported pure-Python code (exactly what the backend runs)
    lstm_preds, b30, bwd, actual = [], [], [], []
    for (uid, t, last_day), y, scale in zip(test["meta"], test["y"], test["scale"]):
        s = data[uid][1]
        lstm_preds.append(fc.predict_daily(s[:t + 1], last_day, w))
        b30.append(baseline_mean30(s, t))
        bwd.append(baseline_weekday(s, t))
        actual.append([v * scale for v in y])

    # sanity check: pure Python == PyTorch
    with torch.no_grad():
        tp = model(torch.tensor(test["x"][:5], dtype=torch.float32),
                   torch.tensor(test["extra"][:5], dtype=torch.float32)).numpy()
    tp = tp * np.array(test["scale"][:5])[:, None]
    gap = float(np.abs(tp - np.array(lstm_preds[:5])).max())
    print(f"max |torch - pure python| = {gap:.4f} UZS")
    assert gap < 1.0

    results = {
        "baseline-mean30": metrics(b30, actual),
        "seasonal-weekday4": metrics(bwd, actual),
        w["name"]: metrics(lstm_preds, actual),
    }
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    info = {"test_days_per_user": TEST_DAYS, "test_windows": len(actual),
            "train_windows": len(train["x"]), "val_windows": len(valid["x"]),
            "users": len(data),
            "seq_len": fc.SEQ_LEN, "hidden": HIDDEN, "epochs": args.epochs,
            "seed": args.seed}
    (out / "metrics.json").write_text(json.dumps({"setup": info, "results": results},
                                                 indent=2), encoding="utf-8")
    write_markdown(out / "RESULTS.md", results, info, w["name"])
    plot_pred_vs_actual(out / "pred_vs_actual.png", data, test, lstm_preds, b30, actual)
    plot_errors(out / "error_by_period.png", results)
    print(json.dumps(results, indent=2))


def write_markdown(path, results, info, name):
    base = results["baseline-mean30"]
    lines = ["# Forecast model results", "",
             f"Model: **{name}** (1-layer LSTM, hidden={info['hidden']}, reads the last "
             f"{info['seq_len']} days, predicts the next 30 days at once as a per-day "
             "correction of the 30-day mean).", "",
             f"Data: synthetic dataset, {info['users']} users. Time split: the last "
             f"{info['test_days_per_user']} days of every user are held out "
             f"({info['train_windows']} training windows, {info['test_windows']} test "
             "forecasts). The block before it is used only to pick the best epoch. "
             "Amounts are in UZS.", "",
             "| Model | Period | MAE | RMSE | WAPE | MAE vs baseline |",
             "|---|---|---:|---:|---:|---:|"]
    for m, res in results.items():
        for p in PERIODS:
            r = res[p]
            gain = 100 * (base[p]["MAE"] - r["MAE"]) / base[p]["MAE"]
            lines.append(f"| {m} | {p} | {r['MAE']:,} | {r['RMSE']:,} | {r['WAPE_%']}% | "
                         f"{gain:+.1f}% |")
    lines += ["", "WAPE = sum of absolute errors / sum of actual spending.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def plot_pred_vs_actual(path, data, test, lstm_preds, b30, actual):
    """Left: one user, 7-day forecasts rolled over the test block.
    Right: predicted vs actual monthly totals for all test forecasts."""
    uid = test["meta"][0][0]
    rows = [i for i, m in enumerate(test["meta"]) if m[0] == uid]
    fig, ax = plt.subplots(1, 2, figsize=(14, 5))
    first_day, s = data[uid]
    t0 = test["meta"][rows[0]][1]
    days = [first_day + timedelta(days=t0 + 1 + k) for k in range(fc.HORIZON)]
    ax[0].plot(days, actual[rows[0]], "o-", color="#333", label="actual daily spending")
    ax[0].plot(days, lstm_preds[rows[0]], "-", color="#2a6fdb", lw=2, label="LSTM forecast")
    ax[0].plot(days, b30[rows[0]], "--", color="#e07b39", label="baseline-mean30")
    ax[0].set_title(f"User {uid}: 30-day forecast from {days[0] - timedelta(days=1)}")
    ax[0].set_ylabel("UZS per day")
    ax[0].legend()
    ax[0].tick_params(axis="x", rotation=30)

    a = np.array([sum(v) for v in actual]) / 1e6
    p = np.array([sum(v) for v in lstm_preds]) / 1e6
    b = np.array([sum(v) for v in b30]) / 1e6
    ax[1].scatter(a, b, s=6, alpha=0.3, color="#e07b39", label="baseline-mean30")
    ax[1].scatter(a, p, s=6, alpha=0.4, color="#2a6fdb", label="LSTM")
    lim = [0, max(a.max(), p.max(), b.max()) * 1.05]
    ax[1].plot(lim, lim, "k--", lw=1, label="perfect")
    ax[1].set_xlim(lim)
    ax[1].set_ylim(lim)
    ax[1].set_xlabel("actual next-30-day spending (mln UZS)")
    ax[1].set_ylabel("predicted (mln UZS)")
    ax[1].set_title("Monthly total: predicted vs actual (all test forecasts)")
    ax[1].legend()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_errors(path, results):
    fig, ax = plt.subplots(1, 3, figsize=(13, 4))
    names = list(results)
    colors = ["#e07b39", "#9a9a9a", "#2a6fdb"]
    for i, p in enumerate(PERIODS):
        vals = [results[m][p]["MAE"] / 1e3 for m in names]
        ax[i].bar(names, vals, color=colors)
        ax[i].set_title(f"{p}: MAE (thousand UZS)")
        ax[i].tick_params(axis="x", rotation=20)
        for j, v in enumerate(vals):
            ax[i].text(j, v, f"{v:,.0f}", ha="center", va="bottom")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    main()
