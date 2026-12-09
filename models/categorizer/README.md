# Categorizer (fine-tuned LLM)

Owner: Ulugbek

`categorize(text)` reads a transaction description in Uzbek, Russian or both
("Korzinka non sut", "Payme Beeline", "Перевод на карту") and returns one of 9 categories:
food, transport, bills, shopping, health, education, entertainment, transfer, other.

- **Model:** Qwen2.5-1.5B-Instruct (reused, pretrained) fine-tuned by us with LoRA
  (Hugging Face transformers + PEFT).
- **Backend:** `backend/app/ml/categorizer.py` imports `categorize.py` from this folder.
  If torch or the adapter is missing, or the model fails, the backend falls back to keyword rules.
  `GET /health` shows which one is active.
- **Weights:** the LoRA adapter (`adapter/`, about 70 MB) is not in git. Train it (below) or
  copy it from the team drive into `models/categorizer/adapter/`.

## Files

| File | What |
|---|---|
| `prepare_data.py` | builds `data/` train / val / test from the team dataset |
| `train.py` | LoRA fine-tuning, saves `adapter/` |
| `evaluate.py` | accuracy, per-class report and confusion matrix on val + test |
| `categorize.py` | `categorize(text)` and `categorize_batch(texts)` used by the backend |
| `train_colab.ipynb` | the same training on Colab / Kaggle (free T4 GPU) |
| `experiments/` | comparison with baselines and our own small networks (table below) |
| `data/labels.json` | the 9 categories and the prompt |
| `data/messy_test.csv` | 180 hard test rows written for this test (see Results) |

## Run it

Needs an NVIDIA GPU for training (we used an RTX 4060 Ti 8 GB; a Colab T4 also works).
Python 3.10-3.13. From the repo root:

```bash
python -m venv venv
venv\Scripts\activate                      # Windows  (Linux/macOS: source venv/bin/activate)
pip install torch --index-url https://download.pytorch.org/whl/cu124
pip install -r models/categorizer/requirements.txt

# 1. data
python data/generate.py
python data/make_labeling_sample.py
python models/categorizer/prepare_data.py

# 2. train (about 10-20 min, the first run downloads the 3 GB base model)
python models/categorizer/train.py          # CUDA out of memory? add --batch 8

# 3. check
python models/categorizer/evaluate.py
python models/categorizer/categorize.py "Korzinka non sut" "Yandex Go" "Payme Beeline"
```

### Use it in the app

The Docker image has no torch, so in Docker the backend uses keyword rules. To demo the
LLM, run the backend in the same venv (the database can still run in Docker):

```bash
pip install -r backend/requirements.txt
docker compose up -d db                    # only the database
cd backend
alembic upgrade head
uvicorn app.main:app                       # uses ../models and the default local database URL
```

http://localhost:8000/health should show `"categorizer": "llm"`. The first request that
needs a category loads the model (10-20 s). If you changed the database password in `.env`,
set `DATABASE_URL` too (see [backend/README.md](../../backend/README.md)).

## Training settings

LoRA r=16, alpha=32, dropout 0.05 on all attention and MLP layers. 3 epochs, lr 2e-4 cosine,
batch 16, bf16. Loss only on the answer tokens. Best epoch picked by val loss. Seed 42.

Data (`prepare_data.py`): train 1,917 rows (rare classes upsampled to 150), val 336, test 1,008.
Test = the rows Rustam checked by hand (`for_labeling.csv`); none of their texts are in train or val.
Val is split by template, so one template is never in both train and val. Rustam's labels agree
with the dataset labels on 99.5% of rows.

## Results

Every model is scored on the same sets with the same metrics.
`messy` = 180 hard rows written for this test (drafted with an AI assistant, checked by us; 20 per class) with merchants never seen in training (Havas,
Wolt, Texnomart, Uber), typos, slang, bank-style strings (`OOO KORZINKA SHOP 12`) and
Russian written in Latin letters. It tests how the model works on real-world text.

| Model | Built by | Val acc % | Test acc % | Messy acc % | Messy macro-F1 | ms / text |
|---|---|---|---|---|---|---|
| Majority class | trivial baseline | 17.9 | 11.1 | 11.1 | 2.2 | 0.0 |
| TF-IDF words + LogReg | team, scikit-learn | 98.2 | 99.7 | 43.9 | 48.2 | 0.01 (CPU) |
| TF-IDF char 2-5 + LogReg | team, scikit-learn | 100.0 | 100.0 | 49.4 | 51.6 | 0.04 (CPU) |
| Own char-BiLSTM | team, from scratch | 99.4 | 99.2 | 25.0 | 23.7 | 0.24 (CPU) |
| Own char-CNN | team, from scratch | 100.0 | 100.0 | 36.7 | 37.8 | 0.11 (CPU) |
| Qwen2.5-1.5B zero-shot | reused, no training | 42.3 | 46.1 | 46.1 | | |
| **Qwen2.5-1.5B + LoRA r16 (final)** | reused Qwen + our fine-tuning | 99.1 | 99.5 | **77.8** | **78.8** | 11.7 (GPU) |

Full table: [experiments/results/comparison.md](experiments/results/comparison.md).
How to rerun it: [experiments/README.md](experiments/README.md).

**Why the LLM:** on our own templated data every trained model scores about 99-100%, so that
test set cannot tell them apart. On the messy set the small models drop to 25-49%, because they only
know the merchants they saw in training. The fine-tuned LLM keeps 77.8%: it already knows brands
and both languages. The cost is size and speed (1.5B parameters, about 1000x slower than TF-IDF).

**Limits:** the dataset is synthetic and templated, so the 99% test scores are too optimistic.
The messy set is small (180 rows) and not real bank data. A few of its labels are judgement
calls (gym = health, rent = bills).
