"""Yalnızca RGB görüntüyle arazi kullanımı segmentasyonu (fotoğraf / ekran görüntüsü yükleme için).

Sentinel-2'nin kırmızı-yeşil-mavi bantları 8 bitlik "ekran görüntüsü" gibi işlenip eğitilir.
Yüklenen görüntüler farklı kaynaklardan (Google/Esri uydu haritası, JPEG) geleceği için
renk, parlaklık, gamma, bulanıklık, JPEG sıkıştırma ve ölçek augment'leri uygulanır.
Mevsim de rastgele (ilkbahar/yaz) seçilir; yüklenen görüntünün mevsimi bilinmez.
Etiketler Modül 1'deki v2 zayıf etiketleridir. Multispektral modele göre beklenen kayıp, raporda
"RGB'ye karşı 22 kanal" ablation'ı olarak verilir.

Kullanım:
    python -m dl.train_rgb --epochs 30
"""
import argparse
import csv
import io
import json
import random
import time

import numpy as np
import segmentation_models_pytorch as smp
import torch
import torch.nn.functional as F
from PIL import Image, ImageFilter
from rasterio.windows import Window
from torch.utils.data import DataLoader

import config
from dl.data import available_items, paths, read
from dl.train_unet import RUNS_DIR, class_weights, evaluate, seed_everything

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], np.float32)[:, None, None]
IMAGENET_STD = np.array([0.229, 0.224, 0.225], np.float32)[:, None, None]
SEASON_OFFSET = {"spring": 0, "summer": len(config.S2_BANDS)}


def s2_to_rgb8(s2, season="summer", vmax=3000.0, gamma=1.0, gains=(1, 1, 1)):
    """Ham S2 dizisinden (20, H, W) 8 bitlik RGB (H, W, 3)."""
    b = {name: i for i, name in enumerate(config.S2_BANDS)}
    off = SEASON_OFFSET[season]
    rgb = np.stack([s2[off + b[k]] * g for k, g in zip(("B4", "B3", "B2"), gains)], -1).astype(np.float32)
    rgb = np.clip(rgb / vmax, 0, 1) ** gamma
    return (rgb * 255).astype(np.uint8)


def rgb_to_input(rgb8):
    """8 bitlik RGB (H, W, 3) -> ImageNet normalize edilmiş (3, H, W) float32."""
    x = rgb8.astype(np.float32).transpose(2, 0, 1) / 255
    return ((x - IMAGENET_MEAN) / IMAGENET_STD).astype(np.float32)


RGB_REF_PATH = config.DATA_DIR / "rgb_ref_stats.json"


def rgb_ref_stats(years=(2019, 2020, 2021, 2022, 2023)):
    """Eğitim karolarının (yaz, varsayılan germe) 8 bit RGB kanal ortalaması/std'si; diske önbelleklenir."""
    if RGB_REF_PATH.exists():
        return json.loads(RGB_REF_PATH.read_text())
    vals = np.concatenate([s2_to_rgb8(read(paths(y, t)["s2"]))[::8, ::8].reshape(-1, 3)
                           for y, t in available_items("train", list(years))]).astype(np.float32)
    stats = {"mean": vals.mean(0).tolist(), "std": vals.std(0).tolist()}
    RGB_REF_PATH.write_text(json.dumps(stats))
    return stats


def match_colors(rgb8, ref):
    """Kanal bazında ortalama/std eşleme: farklı kaynaktan gelen görüntüyü eğitim renk dağılımına yaklaştırır."""
    a = rgb8.astype(np.float32).reshape(-1, 3)
    out = (a - a.mean(0)) / np.maximum(a.std(0), 1) * np.array(ref["std"]) + np.array(ref["mean"])
    return np.clip(out, 0, 255).astype(np.uint8).reshape(rgb8.shape)


def photo_augment(rgb8):
    """Ekran görüntüsü / fotoğraf benzeri bozulmalar."""
    img = Image.fromarray(rgb8)
    if random.random() < 0.3:
        img = img.filter(ImageFilter.GaussianBlur(random.uniform(0.3, 1.2)))
    if random.random() < 0.5:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=random.randint(35, 95))
        img = Image.open(buf).convert("RGB")
    a = np.asarray(img).astype(np.float32)
    if random.random() < 0.5:  # doygunluk
        gray = a.mean(-1, keepdims=True)
        a = gray + (a - gray) * random.uniform(0.6, 1.5)
    return np.clip(a, 0, 255).astype(np.uint8)


class RGBDataset:
    def __init__(self, split, years, crop=256, train=False, samples_per_tile=16):
        self.items = available_items(split, years)
        self.crop, self.train, self.samples_per_tile = crop, train, samples_per_tile
        per_side = config.TILE_PX // crop
        self.eval_offsets = [(r * crop, c * crop) for r in range(per_side) for c in range(per_side)]

    def __len__(self):
        return len(self.items) * (self.samples_per_tile if self.train else len(self.eval_offsets))

    def __getitem__(self, idx):
        if not self.train:
            year, tile = self.items[idx // len(self.eval_offsets)]
            r0, c0 = self.eval_offsets[idx % len(self.eval_offsets)]
            win = Window(c0, r0, self.crop, self.crop)
            rgb = s2_to_rgb8(read(paths(year, tile)["s2"], win))
            label = read(paths(year, tile)["label"], win)[0].astype(np.int64)
            return {"image": torch.from_numpy(rgb_to_input(rgb)), "label": torch.from_numpy(label)}

        year, tile = self.items[idx // self.samples_per_tile]
        # ölçek augment: 0.7x-1.4x alan okunup crop boyutuna getirilir (yüklenen görüntünün ölçeği tam bilinmez)
        size = min(int(self.crop * random.uniform(0.7, 1.4)), config.TILE_PX)
        r0, c0 = (random.randint(0, config.TILE_PX - size) for _ in range(2))
        win = Window(c0, r0, size, size)
        rgb = s2_to_rgb8(read(paths(year, tile)["s2"], win), random.choice(["spring", "summer"]),
                         vmax=random.uniform(2000, 4200), gamma=random.uniform(0.7, 1.4),
                         gains=[random.uniform(0.85, 1.15) for _ in range(3)])
        rgb = photo_augment(rgb)
        x = torch.from_numpy(rgb_to_input(rgb))[None]
        y = torch.from_numpy(read(paths(year, tile)["label"], win)[0].astype(np.int64))[None, None].float()
        x = F.interpolate(x, size=(self.crop, self.crop), mode="bilinear", align_corners=False)[0]
        y = F.interpolate(y, size=(self.crop, self.crop), mode="nearest")[0, 0].long()
        k, flip = random.randint(0, 3), random.random() < 0.5
        x, y = torch.rot90(x, k, (-2, -1)), torch.rot90(y, k, (-2, -1))
        if flip:
            x, y = x.flip(-1), y.flip(-1)
        return {"image": x.contiguous(), "label": y.contiguous()}


def build_model(pretrained=True):
    return smp.Unet("resnet34", encoder_weights="imagenet" if pretrained else None,
                    in_channels=3, classes=len(config.CLASSES))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="unet_rgb")
    parser.add_argument("--train-years", type=int, nargs="+", default=[2019, 2020, 2021, 2022, 2023])
    parser.add_argument("--future-years", type=int, nargs="+", default=[2024, 2025])
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=5e-4)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--max-steps", type=int, default=0)
    args = parser.parse_args()

    seed_everything(config.SPLIT_SEED)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    run_dir = RUNS_DIR / args.name
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "args.json").write_text(json.dumps(vars(args), indent=2))

    kw = dict(batch_size=args.batch_size, num_workers=args.workers, pin_memory=True,
              persistent_workers=args.workers > 0)
    train_dl = DataLoader(RGBDataset("train", args.train_years, train=True), shuffle=True, drop_last=True, **kw)
    val_dl = DataLoader(RGBDataset("val", args.train_years), **kw)

    model = build_model().to(device)
    ce = torch.nn.CrossEntropyLoss(weight=class_weights(args.train_years).to(device), ignore_index=config.IGNORE_INDEX)
    dice = smp.losses.DiceLoss("multiclass", ignore_index=config.IGNORE_INDEX)
    steps = min(len(train_dl), args.max_steps) if args.max_steps else len(train_dl)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=args.lr, pct_start=0.1, total_steps=args.epochs * steps)
    scaler = torch.amp.GradScaler(enabled=device.type == "cuda")

    with open(run_dir / "log.csv", "w", newline="") as f:
        csv.writer(f).writerow(["epoch", "train_loss", "val_miou", "val_acc", "seconds"])
    best = -1.0
    for epoch in range(1, args.epochs + 1):
        model.train()
        t0, total, n = time.time(), 0.0, 0
        for step, b in enumerate(train_dl):
            if step >= steps:
                break
            x, y = b["image"].to(device, non_blocking=True), b["label"].to(device, non_blocking=True)
            with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
                logits = model(x)
                loss = ce(logits, y) + dice(logits, y)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            sched.step()
            total, n = total + loss.item(), n + 1

        s = evaluate(model, val_dl, device).scores()
        secs = time.time() - t0
        print(f"epoch {epoch:3d} | loss {total / n:.4f} | val mIoU {s['miou']:.4f} acc {s['overall_acc']:.4f} | {secs:.0f}s",
              flush=True)
        with open(run_dir / "log.csv", "a", newline="") as f:
            csv.writer(f).writerow([epoch, round(total / n, 5), round(s["miou"], 5), round(s["overall_acc"], 5), round(secs, 1)])
        if s["miou"] > best:
            best = float(s["miou"])
            torch.save({"model": model.state_dict(), "epoch": epoch, "val_miou": best}, run_dir / "best.pt")

    model.load_state_dict(torch.load(run_dir / "best.pt", map_location=device)["model"])
    results = {}
    for label, years in (("test_spatial", args.train_years), ("test_future", args.future_years)):
        cm = evaluate(model, DataLoader(RGBDataset("test", years), **kw), device)
        title = f"U-Net RGB | {label} {years}"
        print(cm.report(title))
        (run_dir / f"{label}.txt").write_text(cm.report(title), encoding="utf-8")
        results[label] = cm.scores()
    (run_dir / "results.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
