"""Modül 1: arazi kullanımı segmentasyonu için U-Net eğitimi.

Varsayılan deney: train karoları 2019-2023 ile eğitim, val karoları 2019-2023 ile model seçimi.
Test iki ayrı şekilde raporlanır:
  - test karoları, 2019-2023  (yalnızca mekânsal genelleme)
  - test karoları, 2024-2025  (mekânsal + zamansal genelleme)

Kullanım:
    python -m dl.train_unet --epochs 40
    python -m dl.train_unet --epochs 1 --name smoke   # hızlı deneme
"""
import argparse
import csv
import json
import random
import time

import numpy as np
import segmentation_models_pytorch as smp
import torch
from torch.utils.data import DataLoader

import config
from dl.data import IN_CHANNELS, TileDataset, available_items, paths, read
from dl.metrics import ConfusionMatrix

RUNS_DIR = config.ROOT / "runs"


def seed_everything(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def class_weights(years):
    """Medyan frekans dengelemesinin karekökü: nadir sınıflar (su) öne çıkar ama aşırı değil."""
    counts = np.zeros(len(config.CLASSES), dtype=np.int64)
    for year, tile in available_items("train", years):
        lab = read(paths(year, tile)["label"])[0, ::4, ::4]
        counts += np.bincount(lab[lab != config.IGNORE_INDEX], minlength=len(config.CLASSES))
    freq = counts / counts.sum()
    w = np.sqrt(np.median(freq) / np.maximum(freq, 1e-6))
    return torch.tensor(w / w.mean(), dtype=torch.float32)


def build_model(encoder, pretrained=True):
    return smp.Unet(encoder_name=encoder, encoder_weights="imagenet" if pretrained else None,
                    in_channels=IN_CHANNELS, classes=len(config.CLASSES))


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    cm = ConfusionMatrix()
    for batch in loader:
        with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
            logits = model(batch["image"].to(device, non_blocking=True))
        cm.update(logits.argmax(1).cpu().numpy(), batch["label"].numpy())
    return cm


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="unet_r34")
    parser.add_argument("--encoder", default="resnet34")
    parser.add_argument("--no-pretrained", action="store_true")
    parser.add_argument("--train-years", type=int, nargs="+", default=[2019, 2020, 2021, 2022, 2023])
    parser.add_argument("--future-years", type=int, nargs="+", default=[2024, 2025])
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=5e-4)
    parser.add_argument("--samples-per-tile", type=int, default=16)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--max-steps", type=int, default=0, help="epoch başına adım sınırı (deneme için)")
    args = parser.parse_args()

    seed_everything(config.SPLIT_SEED)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    run_dir = RUNS_DIR / args.name
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "args.json").write_text(json.dumps(vars(args), indent=2))

    loader_kw = dict(batch_size=args.batch_size, num_workers=args.workers,
                     pin_memory=True, persistent_workers=args.workers > 0)
    train_dl = DataLoader(TileDataset("train", args.train_years, train=True,
                                      samples_per_tile=args.samples_per_tile),
                          shuffle=True, drop_last=True, **loader_kw)
    val_dl = DataLoader(TileDataset("val", args.train_years), **loader_kw)

    model = build_model(args.encoder, not args.no_pretrained).to(device)
    weights = class_weights(args.train_years).to(device)
    print("Sınıf ağırlıkları:", dict(zip(config.CLASSES, weights.cpu().numpy().round(2))))
    ce = torch.nn.CrossEntropyLoss(weight=weights, ignore_index=config.IGNORE_INDEX)
    dice = smp.losses.DiceLoss("multiclass", ignore_index=config.IGNORE_INDEX)

    steps_per_epoch = min(len(train_dl), args.max_steps) if args.max_steps else len(train_dl)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.OneCycleLR(optimizer, max_lr=args.lr, pct_start=0.1,
                                                    total_steps=args.epochs * steps_per_epoch)
    scaler = torch.amp.GradScaler(enabled=device.type == "cuda")

    log_path = run_dir / "log.csv"
    with open(log_path, "w", newline="") as f:
        csv.writer(f).writerow(["epoch", "train_loss", "val_miou", "val_acc", "seconds"])

    best = -1.0
    for epoch in range(1, args.epochs + 1):
        model.train()
        t0, total, n = time.time(), 0.0, 0
        for step, batch in enumerate(train_dl):
            if step >= steps_per_epoch:
                break
            x = batch["image"].to(device, non_blocking=True)
            y = batch["label"].to(device, non_blocking=True)
            with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
                logits = model(x)
                loss = ce(logits, y) + dice(logits, y)
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            scheduler.step()
            total += loss.item()
            n += 1

        s = evaluate(model, val_dl, device).scores()
        secs = time.time() - t0
        print(f"epoch {epoch:3d} | loss {total / n:.4f} | val mIoU {s['miou']:.4f} acc {s['overall_acc']:.4f} | {secs:.0f}s",
              flush=True)
        with open(log_path, "a", newline="") as f:
            csv.writer(f).writerow([epoch, round(total / n, 5), round(s["miou"], 5),
                                    round(s["overall_acc"], 5), round(secs, 1)])
        if s["miou"] > best:
            best = float(s["miou"])
            torch.save({"model": model.state_dict(), "encoder": args.encoder, "epoch": epoch,
                        "val_miou": best}, run_dir / "best.pt")

    # En iyi model ile test
    ckpt = torch.load(run_dir / "best.pt", map_location=device)
    model.load_state_dict(ckpt["model"])
    print(f"\nEn iyi epoch: {ckpt['epoch']} (val mIoU {ckpt['val_miou']:.4f})")
    results = {}
    for label, years in (("test_spatial", args.train_years), ("test_future", args.future_years)):
        cm = evaluate(model, DataLoader(TileDataset("test", years), **loader_kw), device)
        title = f"U-Net {args.encoder} | {label} {years}"
        print(cm.report(title))
        (run_dir / f"{label}.txt").write_text(cm.report(title), encoding="utf-8")
        results[label] = cm.scores()
    (run_dir / "results.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
