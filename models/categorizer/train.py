"""
SpendWise categorizer: LoRA fine-tune of Qwen2.5-Instruct (needs a GPU).

    python train.py                       # final model: Qwen2.5-1.5B, LoRA r16 -> adapter/
    python train.py --batch 8             # if you get "CUDA out of memory"
    # other settings, for the comparison table (see experiments/):
    python train.py --model Qwen/Qwen2.5-0.5B-Instruct --rank 16 --out adapters/qwen05_r16
    python train.py --model Qwen/Qwen2.5-1.5B-Instruct --rank 4  --out adapters/qwen15_r4

Reads data/train.jsonl, data/val.jsonl, data/labels.json (make them with prepare_data.py).
"""
import argparse
import json
import os
import time

import torch
from datasets import load_dataset
from peft import LoraConfig, get_peft_model
from transformers import (AutoModelForCausalLM, AutoTokenizer, Trainer,
                          TrainingArguments, DataCollatorForSeq2Seq)

p = argparse.ArgumentParser()
HERE = os.path.dirname(os.path.abspath(__file__))
p.add_argument("--data_dir", default=os.path.join(HERE, "data"))
p.add_argument("--out", default=os.path.join(HERE, "adapter"))
p.add_argument("--model", default="Qwen/Qwen2.5-1.5B-Instruct")
p.add_argument("--epochs", type=float, default=3)
p.add_argument("--batch", type=int, default=16)
p.add_argument("--lr", type=float, default=2e-4)
p.add_argument("--max_len", type=int, default=160)
p.add_argument("--rank", type=int, default=16)
p.add_argument("--alpha", type=int, default=0, help="default 2*rank")
args = p.parse_args()

assert torch.cuda.is_available(), "No GPU found. Install the CUDA version of PyTorch (GUIDE.md step 1)."
print("GPU:", torch.cuda.get_device_name(0))
bf16 = torch.cuda.is_bf16_supported()          # True on RTX 30xx/40xx, False on Colab T4
dtype = torch.bfloat16 if bf16 else torch.float16

tok = AutoTokenizer.from_pretrained(args.model)
if tok.pad_token is None:
    tok.pad_token = tok.eos_token

model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=dtype)
model.gradient_checkpointing_enable()
model.enable_input_require_grads()
model.config.use_cache = False

model = get_peft_model(model, LoraConfig(
    r=args.rank, lora_alpha=args.alpha or 2 * args.rank, lora_dropout=0.05, task_type="CAUSAL_LM",
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                    "gate_proj", "up_proj", "down_proj"]))
model.print_trainable_parameters()
if not bf16:  # fp16 training needs the trainable (LoRA) weights in fp32
    for prm in model.parameters():
        if prm.requires_grad:
            prm.data = prm.data.float()


def encode(example):
    """Tokenize one chat. Loss only on the answer (the category), not on the prompt."""
    msgs = example["messages"]
    prompt = tok.apply_chat_template(msgs[:-1], tokenize=False, add_generation_prompt=True)
    answer = msgs[-1]["content"] + tok.eos_token   # eos = <|im_end|> for Qwen2.5-Instruct
    p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    a_ids = tok(answer, add_special_tokens=False)["input_ids"]
    ids = (p_ids + a_ids)[: args.max_len]
    labels = ([-100] * len(p_ids) + a_ids)[: args.max_len]
    return {"input_ids": ids, "attention_mask": [1] * len(ids), "labels": labels}


ds = load_dataset("json", data_files={
    "train": os.path.join(args.data_dir, "train.jsonl"),
    "val": os.path.join(args.data_dir, "val.jsonl")})
ds = ds.map(encode, remove_columns=ds["train"].column_names)

targs = TrainingArguments(
    output_dir=args.out + "_checkpoints",
    num_train_epochs=args.epochs,
    per_device_train_batch_size=args.batch,
    per_device_eval_batch_size=args.batch,
    learning_rate=args.lr,
    lr_scheduler_type="cosine",
    warmup_ratio=0.05,
    weight_decay=0.0,
    logging_steps=10,
    eval_strategy="epoch",
    save_strategy="epoch",
    save_total_limit=1,
    load_best_model_at_end=True,
    metric_for_best_model="eval_loss",
    bf16=bf16, fp16=not bf16,
    report_to="none",
    dataloader_num_workers=0,    # 0 = safe on Windows
    seed=42,
)

trainer = Trainer(
    model=model, args=targs,
    train_dataset=ds["train"], eval_dataset=ds["val"],
    data_collator=DataCollatorForSeq2Seq(tok, padding=True, label_pad_token_id=-100),
)
t0 = time.time()
trainer.train()
train_sec = time.time() - t0
print(f"Training took {train_sec / 60:.1f} min")

model.save_pretrained(args.out)
tok.save_pretrained(args.out)
with open(os.path.join(args.data_dir, "labels.json"), encoding="utf-8") as f:
    labels = json.load(f)
with open(os.path.join(args.out, "spendwise_labels.json"), "w", encoding="utf-8") as f:
    json.dump({**labels, "base_model": args.model, "train_sec": round(train_sec)}, f, ensure_ascii=False, indent=2)
print("Saved adapter to", os.path.abspath(args.out))
print("Next: python evaluate.py   (or experiments/eval_llm.py --adapter", args.out, "--name <id>)")
