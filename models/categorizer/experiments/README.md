# Categorizer experiments: model comparison

Every model is scored on the **same sets** with the **same metrics** (accuracy and macro-F1),
plus speed and size. One table comes out: `results/comparison.md`.

## Test sets (in `../data/`)

| Set | Rows | What |
|---|---|---|
| `val` | 336 | validation split (used to pick the best epoch) |
| `test` | 1,008 | `test_provisional`, rows Rustam checked by hand. Same templates as train, so it is easy |
| `messy` | 180 | hand-written hard set, 20 per class: merchants never seen in training, typos, slang, bank-style strings, Russian in Latin letters |

`messy` uses the same label rules as the dataset (salary = other, barber = other, money to or
from a person = transfer). A few rows are judgement calls (gym = health, rent = bills).

## Models

| # | Model | Script | Built by |
|---|---|---|---|
| 1 | Majority class | `baselines.py` | trivial baseline |
| 2 | TF-IDF words + Logistic Regression | `baselines.py` | team, scikit-learn (reused library) |
| 3 | TF-IDF char 2-5 + Logistic Regression | `baselines.py` | team, scikit-learn (reused library) |
| 4 | Char-CNN | `own_model.py` | **our own network, from scratch** (vocabulary, architecture, training loop, early stopping; PyTorch only for layers and autograd) |
| 5 | Char-BiLSTM | `own_model.py` | **our own network, from scratch** |
| 6 | Qwen2.5-1.5B zero-shot | `eval_llm.py` | reused pretrained LLM, no training |
| 7 | Qwen2.5-1.5B + LoRA r16 (final model) | `../train.py` + `eval_llm.py` | reused Qwen + our fine-tuning |
| 8 | optional: Qwen2.5-0.5B + LoRA r16, 1.5B + LoRA r4 | `../train.py` + `eval_llm.py` | reused Qwen + our fine-tuning |

## Run

Use the categorizer venv and make the data first (`../prepare_data.py`). From this folder:

```bash
# 1. baselines and our own networks (CPU, under 1 min)
python baselines.py
python own_model.py

# 2. LLM rows (GPU)
python eval_llm.py --adapter ../adapter --name qwen15_r16
python eval_llm.py --zero_shot --base Qwen/Qwen2.5-1.5B-Instruct --name qwen15_zeroshot

# 3. optional: other LoRA settings (10-20 min each)
python ../train.py --model Qwen/Qwen2.5-0.5B-Instruct --rank 16 --out ../adapters/qwen05_r16
python eval_llm.py --adapter ../adapters/qwen05_r16 --name qwen05_r16
python ../train.py --model Qwen/Qwen2.5-1.5B-Instruct --rank 4 --out ../adapters/qwen15_r4
python eval_llm.py --adapter ../adapters/qwen15_r4 --name qwen15_r4

# 4. the table
python make_table.py
```

Each run writes `results/row_<name>.csv`; `make_table.py` merges them into
`results/comparison.md` and `.csv`. Mistakes on the messy set go to
`results/errors_messy_<name>.csv` (examples for the error analysis).
Only `comparison.md` is kept in git; the rest is regenerated.

Notes: `ms / text` is measured on the 1,008-row test set in batches, on CPU for models 1-5 and
on GPU for the LLM rows, so the speeds are not directly comparable. `Size MB` for LLM rows is the
adapter only; the base model is about 1 GB (0.5B) or 3 GB (1.5B).
