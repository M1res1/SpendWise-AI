"""
SpendWise categorizer: categorize(text) -> one of 9 categories.

The backend loads it automatically (backend/app/ml/categorizer.py imports
models/categorizer/categorize.py). If torch or the adapter is missing, or the model
fails, the backend falls back to keyword rules.

Use it directly:
    from categorize import categorize, categorize_batch
    categorize("Korzinka non sut")              # -> "food"
    categorize_batch(["Payme Beeline", "Yandex Go"])  # -> ["bills", "transport"]

The model loads once, on the first call (about 10-20 s). Works on GPU or CPU
(CPU is slower: roughly 0.3-1 s per text).
Set SPENDWISE_ADAPTER to the adapter folder if it is not ./adapter next to this file.
"""
import json
import os
import re
import threading

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

ADAPTER_DIR = os.environ.get(
    "SPENDWISE_ADAPTER", os.path.join(os.path.dirname(os.path.abspath(__file__)), "adapter"))

with open(os.path.join(ADAPTER_DIR, "spendwise_labels.json"), encoding="utf-8") as f:
    _CFG = json.load(f)
CATEGORIES = _CFG["categories"]
SYSTEM_PROMPT = _CFG["system_prompt"]
BASE_MODEL = _CFG.get("base_model", "Qwen/Qwen2.5-1.5B-Instruct")
FALLBACK = "other"

_model = _tok = None
_lock = threading.Lock()


def _load():
    global _model, _tok
    with _lock:
        if _model is not None:
            return
        # cuda (NVIDIA) > mps (Apple Silicon GPU) > cpu. float16 halves memory (~3 GB
        # instead of ~6 GB), which matters on 8 GB laptops; CPU stays float32.
        if torch.cuda.is_available():
            device = "cuda"
        elif torch.backends.mps.is_available():
            device = "mps"
        else:
            device = "cpu"
        dtype = torch.float32 if device == "cpu" else torch.float16
        tok = AutoTokenizer.from_pretrained(ADAPTER_DIR)
        tok.padding_side = "left"          # needed for batched generation
        if tok.pad_token is None:
            tok.pad_token = tok.eos_token
        base = AutoModelForCausalLM.from_pretrained(BASE_MODEL, torch_dtype=dtype)
        model = PeftModel.from_pretrained(base, ADAPTER_DIR)
        model = model.merge_and_unload().to(device).eval()
        _tok, _model = tok, model


def _to_category(raw: str) -> str:
    """Map the model's raw answer to exactly one known category (else 'other')."""
    words = re.findall(r"[a-z]+", raw.lower())
    for w in words:
        if w in CATEGORIES:
            return w
    return FALLBACK


@torch.inference_mode()
def categorize_batch(texts, batch_size=32):
    _load()
    out = []
    for i in range(0, len(texts), batch_size):
        chunk = [str(t or "").strip() for t in texts[i:i + batch_size]]
        prompts = [_tok.apply_chat_template(
            [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": t}],
            tokenize=False, add_generation_prompt=True) for t in chunk]
        enc = _tok(prompts, return_tensors="pt", padding=True, add_special_tokens=False,
                   return_token_type_ids=False).to(_model.device)
        gen = _model.generate(**enc, max_new_tokens=5, do_sample=False,
                              pad_token_id=_tok.pad_token_id)
        answers = _tok.batch_decode(gen[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)
        out += [_to_category(a) if t else FALLBACK for a, t in zip(answers, chunk)]
    return out


def categorize(text: str) -> str:
    """Return exactly one of CATEGORIES for a transaction description.
    Errors are raised on purpose: the backend catches them and uses its keyword rules."""
    return categorize_batch([text])[0]


if __name__ == "__main__":
    import sys
    for t in (sys.argv[1:] or ["Korzinka non sut", "Yandex Go taksi", "Payme Beeline",
                               "Uzcard перевод Алишер", "Аптека Дори-Дармон"]):
        print(f"{t!r:35} -> {categorize(t)}")
