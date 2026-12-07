"""Spending forecast (next day / week / month) with a small LSTM.

The model is trained with PyTorch by models/forecast/train.py, and its weights are
exported to lstm_weights.json next to this file. Inference here is pure Python
(no numpy / torch), so the backend image does not need any extra packages.

Backend contract (see backend/app/ml/forecaster.py):
    forecast(user_id, period, history=[(date, daily_expense_total), ...])
    -> {"predicted_amount": float, "daily": [float, ...], "model": str}
history is zero-filled, oldest first, normally the last 120 days.
If anything goes wrong (no history, missing weights) an exception is raised and the
backend falls back to its baseline.
"""
import json
import math
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

WEIGHTS_PATH = Path(__file__).with_name("lstm_weights.json")

SEQ_LEN = 60      # days of history the LSTM reads
HORIZON = 30      # days it predicts in one shot
MAX_RATIO = 15.0  # clip for single-day spikes (e.g. buying a laptop)
MAX_LOG_ADJ = 1.5  # the LSTM can scale the 30-day mean by e^-1.5 .. e^1.5 per day
PERIOD_DAYS = {"day": 1, "week": 7, "month": 30}


# ---------- features (shared with train.py) ----------

def day_features(d: date) -> list[float]:
    """Calendar features of one day: weekday and day-of-month as sin/cos."""
    dow = 2 * math.pi * d.weekday() / 7
    dom = 2 * math.pi * (d.day - 1) / 31
    return [math.sin(dow), math.cos(dow), math.sin(dom), math.cos(dom)]


def make_inputs(values: list[float], last_day: date):
    """Turn the last SEQ_LEN daily totals into model inputs.

    Returns (scale, sequence, extra): the amounts are divided by scale (the mean of the
    window) so one model works for small and large spenders.
    """
    values = [float(v) for v in values[-SEQ_LEN:]]
    if len(values) < SEQ_LEN:  # new user: pad the start with their own average
        fill = sum(values) / len(values) if values else 0.0
        values = [fill] * (SEQ_LEN - len(values)) + values
    scale = sum(values) / SEQ_LEN
    if scale <= 0:
        return 0.0, None, None
    first = last_day - timedelta(days=SEQ_LEN - 1)
    seq = []
    for i, v in enumerate(values):
        seq.append([min(v / scale, MAX_RATIO)] + day_features(first + timedelta(days=i)))
    m7 = sum(values[-7:]) / 7 / scale
    m30 = sum(values[-30:]) / 30 / scale
    return scale, seq, [m7, m30] + day_features(last_day + timedelta(days=1))


# ---------- pure-Python LSTM forward pass ----------

def _sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def _matvec(m, v):
    return [sum(a * b for a, b in zip(row, v)) for row in m]


@lru_cache(maxsize=1)
def load_weights() -> dict:
    with open(WEIGHTS_PATH, encoding="utf-8") as f:
        return json.load(f)


def predict_ratios(seq, extra, w: dict) -> list[float]:
    """Run the LSTM (PyTorch gate order i, f, g, o) and the linear head.

    The head gives a correction factor on top of the 30-day mean:
    ratio_k = m30 * exp(MAX_LOG_ADJ * tanh(out_k)), so an untrained model equals the
    baseline and the factor stays within [e^-1.5, e^1.5].
    """
    hid = w["hidden"]
    w_ih, w_hh = w["w_ih"], w["w_hh"]
    bias = [a + b for a, b in zip(w["b_ih"], w["b_hh"])]
    h = [0.0] * hid
    c = [0.0] * hid
    for x in seq:
        gx = _matvec(w_ih, x)
        gh = _matvec(w_hh, h)
        g = [a + b + bb for a, b, bb in zip(gx, gh, bias)]
        for j in range(hid):
            i_g = _sigmoid(g[j])
            f_g = _sigmoid(g[hid + j])
            c_g = math.tanh(g[2 * hid + j])
            o_g = _sigmoid(g[3 * hid + j])
            c[j] = f_g * c[j] + i_g * c_g
            h[j] = o_g * math.tanh(c[j])
    z = h + list(extra)
    out = _matvec(w["head_w"], z)
    m30 = extra[1]
    return [m30 * math.exp(MAX_LOG_ADJ * math.tanh(o + b)) for o, b in zip(out, w["head_b"])]


def predict_daily(values: list[float], last_day: date, w: dict | None = None) -> list[float]:
    """Predicted spending for each of the next HORIZON days (UZS)."""
    w = w or load_weights()
    scale, seq, extra = make_inputs(values, last_day)
    if seq is None:
        return [0.0] * HORIZON
    return [r * scale for r in predict_ratios(seq, extra, w)]


# ---------- backend entry point ----------

def forecast(user_id: int, period: str, history=None) -> dict:
    if period not in PERIOD_DAYS:
        raise ValueError(f"unknown period {period!r}")
    if not history:
        raise ValueError("forecast() needs the user's daily history")
    w = load_weights()
    last_day = history[-1][0]
    daily = predict_daily([v for _, v in history], last_day, w)[:PERIOD_DAYS[period]]
    return {
        "predicted_amount": round(sum(daily), 2),
        "daily": [round(v, 2) for v in daily],
        "model": w.get("name", "lstm"),
    }
