"""Score a Qwen model (reused pretrained LLM) on the same val / test / messy sets.

Run on your PC (GPU), from this folder:
  python eval_llm.py --adapter ../adapter --name qwen15_r16           # the final model
  python eval_llm.py --zero_shot --base Qwen/Qwen2.5-1.5B-Instruct --name qwen15_zeroshot   # no fine-tuning
  python eval_llm.py --adapter ../adapters/qwen05_r16 --name qwen05_r16   # after train.py --rank/--model
"""
import argparse
import json
import os
import re

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

from common import CATEGORIES, DATA, file_mb, score

p = argparse.ArgumentParser()
p.add_argument("--adapter", help="folder with the LoRA adapter")
p.add_argument("--zero_shot", action="store_true", help="base model only, no fine-tuning")
p.add_argument("--base", help="base model (default: the one saved with the adapter)")
p.add_argument("--name", required=True, help="short id for the results file")
p.add_argument("--batch", type=int, default=32)
args = p.parse_args()
assert args.adapter or args.zero_shot, "give --adapter <folder> or --zero_shot"

SYSTEM = json.load(open(os.path.join(DATA, "labels.json"), encoding="utf-8"))["system_prompt"]
device = "cuda" if torch.cuda.is_available() else "cpu"
dtype = torch.float16 if device == "cuda" else torch.float32

cfg = {}
if args.adapter:
    cfg = json.load(open(os.path.join(args.adapter, "spendwise_labels.json"), encoding="utf-8"))
    rank = json.load(open(os.path.join(args.adapter, "adapter_config.json")))["r"]
base = args.base or cfg.get("base_model", "Qwen/Qwen2.5-1.5B-Instruct")
tok = AutoTokenizer.from_pretrained(args.adapter or base)
tok.padding_side = "left"
if tok.pad_token is None:
    tok.pad_token = tok.eos_token
model = AutoModelForCausalLM.from_pretrained(base, dtype=dtype)
n_params = sum(p.numel() for p in model.parameters())
if args.adapter:
    model = PeftModel.from_pretrained(model, args.adapter).merge_and_unload()
model = model.to(device).eval()


def to_cat(raw):
    for w in re.findall(r"[a-z]+", raw.lower()):
        if w in CATEGORIES:
            return w
    return "other"


@torch.inference_mode()
def predict(texts):
    out = []
    for i in range(0, len(texts), args.batch):
        chunk = texts[i:i + args.batch]
        prompts = [tok.apply_chat_template([{"role": "system", "content": SYSTEM},
                                            {"role": "user", "content": t}],
                                           tokenize=False, add_generation_prompt=True) for t in chunk]
        enc = tok(prompts, return_tensors="pt", padding=True, add_special_tokens=False,
                  return_token_type_ids=False).to(device)
        gen = model.generate(**enc, max_new_tokens=5, do_sample=False, pad_token_id=tok.pad_token_id)
        out += [to_cat(a) for a in tok.batch_decode(gen[:, enc["input_ids"].shape[1]:],
                                                    skip_special_tokens=True)]
    return out


size = (base.split("/")[-1].split("-")[1] if "-" in base else base)  # e.g. 1.5B
if args.zero_shot:
    label, size_mb = f"Qwen2.5-{size} zero-shot (no training)", 0
else:
    label, size_mb = f"Qwen2.5-{size} + LoRA r{rank}", round(file_mb(args.adapter), 1)
score(predict, args.name,
      dict(model=label, family="pretrained LLM", built_by="reused Qwen + our fine-tuning"
           if not args.zero_shot else "reused Qwen",
           params=n_params, size_mb=size_mb, train_sec=cfg.get("train_sec", ""), device=device))
print("size_mb = adapter only; the base model is downloaded separately (~1 GB for 0.5B, ~3 GB for 1.5B)")
