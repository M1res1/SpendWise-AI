# Forecast model results

Model: **lstm-h32** (1-layer LSTM, hidden=32, reads the last 60 days, predicts the next 30 days at once as a per-day correction of the 30-day mean).

Data: synthetic dataset, 50 users. Time split: the last 60 days of every user are held out (3297 training windows, 1550 test forecasts). The block before it is used only to pick the best epoch. Amounts are in UZS.

| Model | Period | MAE | RMSE | WAPE | MAE vs baseline |
|---|---|---:|---:|---:|---:|
| baseline-mean30 | day | 139,165 | 213,783 | 82.8% | +0.0% |
| baseline-mean30 | week | 430,252 | 594,085 | 36.2% | +0.0% |
| baseline-mean30 | month | 1,254,427 | 1,779,422 | 23.2% | +0.0% |
| seasonal-weekday4 | day | 152,705 | 239,765 | 90.8% | -9.7% |
| seasonal-weekday4 | week | 435,532 | 601,685 | 36.6% | -1.2% |
| seasonal-weekday4 | month | 1,418,029 | 1,942,114 | 26.3% | -13.0% |
| lstm-h32 | day | 135,671 | 212,132 | 80.7% | +2.5% |
| lstm-h32 | week | 408,954 | 583,658 | 34.4% | +5.0% |
| lstm-h32 | month | 1,191,143 | 1,632,470 | 22.1% | +5.0% |

WAPE = sum of absolute errors / sum of actual spending.
