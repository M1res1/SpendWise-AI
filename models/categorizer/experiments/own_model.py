"""Our own neural network, written from scratch in PyTorch (no pretrained weights).

Two small architectures over CHARACTERS (good for typos and mixed Uzbek/Russian):
  cnn   : char embedding -> 4 parallel 1D convolutions (width 2,3,4,5) -> max-pool -> dropout -> linear
  bilstm: char embedding -> 2-layer bidirectional LSTM -> mean+max pool -> dropout -> linear
Everything here is our code: vocabulary, encoding, model, training loop, early stopping.
PyTorch is only used for tensors, layers and autograd.

Run:  python own_model.py              (both architectures)
      python own_model.py --arch cnn   (one)
Saves results/own_<arch>.pt
"""
import argparse
import os
import random
import time

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from common import CATEGORIES, RESULTS, file_mb, load, score

p = argparse.ArgumentParser()
p.add_argument("--arch", choices=["cnn", "bilstm", "both"], default="both")
p.add_argument("--epochs", type=int, default=25)
p.add_argument("--max_len", type=int, default=64)
args = p.parse_args()

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
LABEL2ID = {c: i for i, c in enumerate(CATEGORIES)}


def seed_all(s=42):
    random.seed(s)
    np.random.seed(s)
    torch.manual_seed(s)


# ---------- text -> numbers (our own character vocabulary) ----------
class CharVocab:
    PAD, UNK = 0, 1

    def __init__(self, texts, min_count=2):
        counts = {}
        for t in texts:
            for ch in t.lower():
                counts[ch] = counts.get(ch, 0) + 1
        chars = sorted(c for c, n in counts.items() if n >= min_count)
        self.stoi = {c: i + 2 for i, c in enumerate(chars)}

    def __len__(self):
        return len(self.stoi) + 2

    def encode(self, texts, max_len):
        out = torch.zeros(len(texts), max_len, dtype=torch.long)
        for i, t in enumerate(texts):
            ids = [self.stoi.get(ch, self.UNK) for ch in t.lower()[:max_len]]
            out[i, :len(ids)] = torch.tensor(ids)
        return out


# ---------- models ----------
class CharCNN(nn.Module):
    def __init__(self, vocab_size, n_classes, emb=48, filters=96, widths=(2, 3, 4, 5), drop=0.4):
        super().__init__()
        self.emb = nn.Embedding(vocab_size, emb, padding_idx=0)
        self.convs = nn.ModuleList(nn.Conv1d(emb, filters, w, padding=w // 2) for w in widths)
        self.drop = nn.Dropout(drop)
        self.out = nn.Linear(filters * len(widths), n_classes)

    def forward(self, x):
        mask = (x != 0).unsqueeze(1)                      # ignore padding when pooling
        h = self.emb(x).transpose(1, 2)                   # (batch, emb, len)
        pooled = []
        for conv in self.convs:
            c = F.relu(conv(h))[:, :, :x.size(1)]
            c = c.masked_fill(~mask, -1e4)
            pooled.append(c.max(dim=2).values)
        return self.out(self.drop(torch.cat(pooled, dim=1)))


class CharBiLSTM(nn.Module):
    def __init__(self, vocab_size, n_classes, emb=48, hidden=96, drop=0.4):
        super().__init__()
        self.emb = nn.Embedding(vocab_size, emb, padding_idx=0)
        self.lstm = nn.LSTM(emb, hidden, num_layers=2, batch_first=True,
                            bidirectional=True, dropout=0.2)
        self.drop = nn.Dropout(drop)
        self.out = nn.Linear(4 * hidden, n_classes)

    def forward(self, x):
        mask = (x != 0).unsqueeze(2).float()
        h, _ = self.lstm(self.emb(x))
        mean = (h * mask).sum(1) / mask.sum(1).clamp(min=1)
        mx = h.masked_fill(mask == 0, -1e4).max(1).values
        return self.out(self.drop(torch.cat([mean, mx], dim=1)))


# ---------- training loop (ours) ----------
def augment(text):
    """Random typo noise so the model does not memorise exact spellings."""
    chars = list(text)
    for _ in range(random.randint(0, 2)):
        if len(chars) < 4:
            break
        i = random.randrange(len(chars) - 1)
        op = random.random()
        if op < 0.33:
            chars[i], chars[i + 1] = chars[i + 1], chars[i]     # swap
        elif op < 0.66:
            del chars[i]                                         # drop
        else:
            chars.insert(i, chars[i])                            # double
    return "".join(chars)


def predict_fn(model, vocab):
    @torch.no_grad()
    def predict(texts):
        model.eval()
        preds = []
        for i in range(0, len(texts), 256):
            x = vocab.encode(texts[i:i + 256], args.max_len).to(DEVICE)
            preds += model(x).argmax(1).tolist()
        return [CATEGORIES[k] for k in preds]
    return predict


def train(arch):
    seed_all()
    Xtr, ytr = load("train")
    Xva, yva = load("val")
    vocab = CharVocab(Xtr)
    model = (CharCNN if arch == "cnn" else CharBiLSTM)(len(vocab), len(CATEGORIES)).to(DEVICE)
    n_params = sum(p.numel() for p in model.parameters())
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    y_all = torch.tensor([LABEL2ID[c] for c in ytr])
    predict = predict_fn(model, vocab)
    best_acc, best_state, patience = -1, None, 0
    t0 = time.time()
    for epoch in range(1, args.epochs + 1):
        model.train()
        order = torch.randperm(len(Xtr))
        total = 0.0
        for i in range(0, len(order), 32):
            idx = order[i:i + 32]
            x = vocab.encode([augment(Xtr[j]) for j in idx], args.max_len).to(DEVICE)
            loss = F.cross_entropy(model(x), y_all[idx].to(DEVICE), label_smoothing=0.05)
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            total += loss.item() * len(idx)
        val_acc = np.mean([a == b for a, b in zip(predict(Xva), yva)])
        print(f"  [{arch}] epoch {epoch:2}  loss {total / len(Xtr):.3f}  val acc {val_acc:.3f}")
        if val_acc > best_acc:                                   # early stopping on val
            best_acc, patience = val_acc, 0
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
        else:
            patience += 1
            if patience >= 5:
                break
    train_sec = time.time() - t0
    model.load_state_dict(best_state)
    path = os.path.join(RESULTS, f"own_{arch}.pt")
    torch.save({"state": best_state, "vocab": vocab.stoi, "arch": arch,
                "categories": CATEGORIES, "max_len": args.max_len}, path)
    name = "Own char-CNN (PyTorch, scratch)" if arch == "cnn" else "Own char-BiLSTM (PyTorch, scratch)"
    score(predict, f"own_{arch}",
          dict(model=name, family="own neural net", built_by="team (from scratch)",
               params=n_params, size_mb=round(file_mb(path), 2),
               train_sec=round(train_sec, 1), device=DEVICE))


if __name__ == "__main__":
    os.makedirs(RESULTS, exist_ok=True)
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    for a in (["cnn", "bilstm"] if args.arch == "both" else [args.arch]):
        train(a)
