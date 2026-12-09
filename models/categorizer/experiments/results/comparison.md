| Model | Type | Built by | Val acc % | Test acc % | Test macro-F1 | Messy acc % | Messy macro-F1 | ms / text | Device | Params | Size MB | Train s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Majority class | baseline | team (trivial) | 17.9 | 11.1 | 2.2 | 11.1 | 2.2 | 0.0 | cpu | 0 | 0.0 | 0.0 |
| TF-IDF words + LogReg | classic ML | team, sklearn library | 98.2 | 99.7 | 99.7 | 43.9 | 48.2 | 0.01 | cpu | 36K | 0.39 | 0.8 |
| TF-IDF char 2-5 + LogReg | classic ML | team, sklearn library | 100.0 | 100.0 | 100.0 | 49.4 | 51.6 | 0.04 | cpu | 142K | 1.43 | 2.3 |
| Own char-BiLSTM (PyTorch, scratch) | own neural net | team (from scratch) | 99.4 | 99.2 | 99.2 | 25.0 | 23.7 | 0.24 | cpu | 342K | 1.38 | 21.2 |
| Own char-CNN (PyTorch, scratch) | own neural net | team (from scratch) | 100.0 | 100.0 | 100.0 | 36.7 | 37.8 | 0.11 | cpu | 72K | 0.29 | 6.1 |
| Qwen2.5-1.5B zero-shot (no training) | pretrained LLM | reused Qwen | 42.3 | 46.1 |  | 46.1 |  |  | cuda | 1.54B | 0 |  |
| Qwen2.5-1.5B + LoRA r16 | pretrained LLM | reused Qwen + our fine-tuning | 99.1 | 99.5 |  | 77.8 | 78.8 | 11.7 | cuda | 1.54B |  |  |
