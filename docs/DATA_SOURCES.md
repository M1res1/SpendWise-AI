# Data sources

## Synthetic data (built by the team)
- `data/generate.py` creates Uzbek-style transactions (Payme, Click, Korzinka, Yandex Go, kommunal...) in Uzbek and Russian.
- Output: `data/transactions.csv`, `data/users.csv`. Seed 42, 50 users, 6-12 months each.

## Reused data (disclosed)
- Kaggle dataset: My Expenses Data (Tharun Prabu), Kaggle - https://www.kaggle.com/datasets/tharunprabu/my-expenses-data
- Used for: reference only, to check realistic columns and categories. Not used for training.
