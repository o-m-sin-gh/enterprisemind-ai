"""Fine-tune a small transformer for intent classification, written out explicitly:
tokenise (with attention masks) → batches → forward → cross-entropy → AdamW step →
linear warm-up/decay schedule → evaluate macro-F1 on dev each epoch → keep the best
checkpoint (early stopping)."""

from __future__ import annotations

import json
import random
import time
from pathlib import Path

import numpy as np

from enterprisemind.intent.dataset import LABELS


def finetune(
    train_texts: list[str],
    train_labels: list[str],
    dev_texts: list[str],
    dev_labels: list[str],
    out_dir: Path,
    base_model: str = "distilbert/distilbert-base-uncased",
    epochs: int = 6,
    lr: float = 5e-5,
    batch_size: int = 16,
    max_length: int = 64,
    weight_decay: float = 0.01,
    warmup: float = 0.1,
    patience: int = 2,
    seed: int = 13,
) -> dict:
    import torch
    from sklearn.metrics import f1_score
    from transformers import (
        AutoModelForSequenceClassification,
        AutoTokenizer,
        get_linear_schedule_with_warmup,
    )

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    tok = AutoTokenizer.from_pretrained(base_model)
    model = AutoModelForSequenceClassification.from_pretrained(
        base_model,
        num_labels=len(LABELS),
        id2label=dict(enumerate(LABELS)),
        label2id={label: i for i, label in enumerate(LABELS)},
    )
    y_train = torch.tensor([LABELS.index(x) for x in train_labels])
    enc = tok(
        train_texts, padding=True, truncation=True, max_length=max_length, return_tensors="pt"
    )
    n = len(train_texts)
    steps_per_epoch = (n + batch_size - 1) // batch_size
    total = steps_per_epoch * epochs
    no_decay = ("bias", "LayerNorm.weight")
    params = [
        {"params": [p for nm, p in model.named_parameters() if not nm.endswith(no_decay)],
         "weight_decay": weight_decay},
        {"params": [p for nm, p in model.named_parameters() if nm.endswith(no_decay)],
         "weight_decay": 0.0},
    ]  # fmt: skip
    opt = torch.optim.AdamW(params, lr=lr)
    sched = get_linear_schedule_with_warmup(opt, int(warmup * total), total)
    loss_fn = torch.nn.CrossEntropyLoss()

    def dev_f1() -> float:
        model.eval()
        preds = []
        with torch.no_grad():
            for i in range(0, len(dev_texts), 64):
                e = tok(dev_texts[i : i + 64], padding=True, truncation=True,
                        max_length=max_length, return_tensors="pt")  # fmt: skip
                preds += model(**e).logits.argmax(-1).tolist()
        model.train()
        return f1_score([LABELS.index(x) for x in dev_labels], preds, average="macro")

    history, best, bad = [], -1.0, 0
    t0 = time.perf_counter()
    model.train()
    for epoch in range(1, epochs + 1):
        perm = torch.randperm(n)
        running = 0.0
        for s in range(steps_per_epoch):
            idx = perm[s * batch_size : (s + 1) * batch_size]
            logits = model(
                input_ids=enc["input_ids"][idx], attention_mask=enc["attention_mask"][idx]
            ).logits
            loss = loss_fn(logits, y_train[idx])
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            running += loss.item()
        f1 = dev_f1()
        history.append({"epoch": epoch, "train_loss": round(running / steps_per_epoch, 4),
                        "dev_macro_f1": round(f1, 4)})  # fmt: skip
        print(
            f"epoch {epoch}: loss {running / steps_per_epoch:.4f} dev macro-F1 {f1:.4f}", flush=True
        )
        if f1 > best:
            best, bad = f1, 0
            model.save_pretrained(out_dir)
            tok.save_pretrained(out_dir)
        else:
            bad += 1
            if bad >= patience:
                break
    info = {
        "name": "distilbert",
        "labels": LABELS,
        "base_model": base_model,
        "best_dev_macro_f1": round(best, 4),
        "history": history,
        "train_seconds": round(time.perf_counter() - t0, 1),
        "hyperparameters": {"epochs": epochs, "lr": lr, "batch_size": batch_size,
                            "max_length": max_length, "weight_decay": weight_decay,
                            "warmup": warmup, "patience": patience, "seed": seed},
    }  # fmt: skip
    (out_dir / "meta.json").write_text(json.dumps(info, indent=2))
    return info
