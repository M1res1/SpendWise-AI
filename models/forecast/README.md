# Forecast model

`forecast.py` predicts a user's spending for the next **day / week / month**. The backend
calls it automatically (`backend/app/ml/forecaster.py`); if it fails, the backend falls back
to `baseline-mean30`.

- **Model:** 1-layer LSTM (hidden 32), trained with PyTorch on all users. It reads the last
  60 days of daily spending (divided by the user's own average, so it works for small and big
  spenders) plus calendar features (weekday, day of month). It predicts the next 30 days at
  once, as a per-day correction of the 30-day mean.
- **Inference:** pure Python. Weights live in `lstm_weights.json` (~130 KB), so the backend needs
  no numpy / torch.
- **Results:** [results/RESULTS.md](results/RESULTS.md), charts in `results/`.

## Retrain

```bash
python data/generate.py
pip install numpy torch matplotlib
python models/forecast/train.py        # ~1 min on CPU, overwrites weights and results/
```
