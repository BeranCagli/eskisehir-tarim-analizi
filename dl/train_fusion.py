"""Modül 3: görüntü + çevresel veri füzyonu ile gelecek sezon verimlilik tahmini.

Görev: t-1 yılının Sentinel-2 görüntüsü + statik çevresel katmanlar -> t yılının maksimum NDVI'ı.
Aynı yılın görüntüsü kullanılmaz; max NDVI o görüntüden neredeyse doğrudan hesaplanabildiği için
bu sızıntı olurdu. Böylece model "gelecek sezon bu arazi ne kadar yeşil/verimli olacak" sorusunu
öğrenir (ör. Eskişehir'deki buğday-nadas dönüşümünü).

Girdi varyantları (ablation):
  env    : yalnızca 12 çevresel kanal
  image  : yalnızca 22 görüntü kanalı (t-1)
  fusion : 22 + 12 kanal (erken füzyon)
  image2 : t-1 ve t-2 görüntüleri (44 kanal); hedef yıllar t-2 verisi olan yıllarla sınırlı
image/fusion'ın encoder'ı Modül 1 U-Net'inden (--init-from) başlatılabilir.
Taban çizgileri: "geçen yılla aynı" (persistence) ve eğitim ortalaması.

Kullanım:
    python -m dl.train_fusion --inputs fusion --init-from unet_r34_v2 --epochs 25
"""
import argparse
import csv
import json
import random
import time

import numpy as np
import segmentation_models_pytorch as smp
import torch
from rasterio.windows import Window
from torch.utils.data import DataLoader

import config
from dl.data import ENV_CHANNELS, IN_CHANNELS, Normalizer, paths, read
from dl.train_unet import RUNS_DIR, seed_everything

CROP_IDX = [config.CLASSES.index(c) for c in ("sulu_tarim", "kuru_tarim", "nadas")]
NODATA = -0.99  # export'ta gözlemsiz pikseller -1 ile dolduruldu


def year_pairs(years):
    return [(y - 1, y) for y in years]


class FusionDataset:
    def __init__(self, split, target_years, inputs, crop=256, train=False, samples_per_tile=16):
        tiles = json.loads((config.DATA_DIR / "splits.json").read_text())[split]
        need_prev2 = inputs == "image2"
        self.items = [(prev, cur, t) for prev, cur in year_pairs(target_years) for t in tiles
                      if paths(prev, t)["s2"].exists() and paths(cur, t)["maxndvi"].exists()
                      and (not need_prev2 or paths(prev - 1, t)["s2"].exists())]
        self.inputs, self.crop, self.train = inputs, crop, train
        self.samples_per_tile = samples_per_tile
        self.norm = Normalizer()
        per_side = config.TILE_PX // crop
        self.eval_offsets = [(r * crop, c * crop) for r in range(per_side) for c in range(per_side)]

    def __len__(self):
        return len(self.items) * (self.samples_per_tile if self.train else len(self.eval_offsets))

    def __getitem__(self, idx):
        if self.train:
            prev, cur, tile = self.items[idx // self.samples_per_tile]
            r0, c0 = (random.randint(0, config.TILE_PX - self.crop) for _ in range(2))
        else:
            prev, cur, tile = self.items[idx // len(self.eval_offsets)]
            r0, c0 = self.eval_offsets[idx % len(self.eval_offsets)]
        win = Window(c0, r0, self.crop, self.crop)

        parts = []
        if self.inputs in ("image", "fusion", "image2"):
            parts.append(self.norm.image(read(paths(prev, tile)["s2"], win)))
        if self.inputs == "image2":  # t-2: buğday-nadas iki yıllık döngüsü
            parts.append(self.norm.image(read(paths(prev - 1, tile)["s2"], win)))
        if self.inputs in ("env", "fusion"):
            parts.append(self.norm.env(read(paths(prev, tile)["env"], win)))
        arrays = {
            "x": np.concatenate(parts),
            "target": read(paths(cur, tile)["maxndvi"], win)[0].astype(np.float32),
            "prev": read(paths(prev, tile)["maxndvi"], win)[0].astype(np.float32),
            "prev_label": read(paths(prev, tile)["label"], win)[0].astype(np.int64),
        }
        if self.train:
            k, flip = random.randint(0, 3), random.random() < 0.5
            for key, a in arrays.items():
                a = np.rot90(a, k, axes=(-2, -1))
                arrays[key] = np.flip(a, -1) if flip else a
        return {k: torch.from_numpy(np.ascontiguousarray(v)) for k, v in arrays.items()}


def in_channels(inputs):
    return {"env": ENV_CHANNELS, "image": IN_CHANNELS, "fusion": IN_CHANNELS + ENV_CHANNELS,
            "image2": 2 * IN_CHANNELS}[inputs]


def build_model(inputs, init_from=None):
    model = smp.Unet("resnet34", encoder_weights=None if init_from else "imagenet",
                     in_channels=in_channels(inputs), classes=1)
    if init_from and inputs != "env":
        src = torch.load(RUNS_DIR / init_from / "best.pt", map_location="cpu")["model"]
        state = model.state_dict()
        for k, v in src.items():
            if k.startswith("segmentation_head"):
                continue  # sınıflandırma başlığı regresyona uymaz
            if k == "encoder.conv1.weight" and v.shape != state[k].shape:
                w = torch.zeros_like(state[k])
                w[:, :v.shape[1]] = v  # görüntü kanalları Modül 1'den, çevresel kanallar sıfırdan
                state[k] = w
            else:
                state[k] = v
        model.load_state_dict(state)
    return model


@torch.no_grad()
def predict_tta(model, x, device):
    """Tahmin: girdinin 8 yönünün (döndürme + ayna) piksel bazında ortancası, [-1, 1]'e sınırlı.

    image2 modeli bazı sulu alanlarda daire biçimli, ızgara desenli sapmalar üretiyor (ham değer 3'ü aşabiliyor).
    Sapmanın yeri yöne göre değiştiği için ortanca onu eler. Doğrulama tarım MAE'si: 0.1057 -> 0.1037.
    x: (kanal, H, W) numpy, H ve W 32'nin katı.
    """
    x = torch.from_numpy(x)[None].to(device)
    preds = []
    for k in range(4):
        for flip in (False, True):
            v = torch.rot90(x, k, (2, 3))
            v = v.flip(3) if flip else v
            with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
                p = model(v)[:, 0].float()
            p = p.flip(2) if flip else p
            preds.append(torch.rot90(p, -k, (1, 2))[0])
    # 8 değerin ortancası: ortadaki ikisinin ortalaması (torch.median alttakini alırdı)
    s = torch.stack(preds).sort(0).values
    return ((s[3] + s[4]) / 2).clamp(-1, 1).cpu().numpy()


class RegressionStats:
    """Toplam ve tarım pikselleri için MAE / RMSE / R²; aynı piksellerde persistence tabanı."""

    def __init__(self):
        self.acc = {g: {"n": 0, "abs": 0.0, "sq": 0.0, "sum_t": 0.0, "sum_t2": 0.0,
                        "p_abs": 0.0, "p_sq": 0.0} for g in ("tum", "tarim")}

    def update(self, pred, target, prev, prev_label):
        valid = (target > NODATA) & (prev > NODATA)
        groups = {"tum": valid, "tarim": valid & np.isin(prev_label, CROP_IDX)}
        for g, m in groups.items():
            t, p, q = target[m].astype(np.float64), pred[m].astype(np.float64), prev[m].astype(np.float64)
            a = self.acc[g]
            a["n"] += t.size
            a["abs"] += np.abs(p - t).sum()
            a["sq"] += ((p - t) ** 2).sum()
            a["sum_t"] += t.sum()
            a["sum_t2"] += (t ** 2).sum()
            a["p_abs"] += np.abs(q - t).sum()
            a["p_sq"] += ((q - t) ** 2).sum()

    def scores(self):
        out = {}
        for g, a in self.acc.items():
            n = max(a["n"], 1)
            var = a["sum_t2"] / n - (a["sum_t"] / n) ** 2
            out[g] = {"n": a["n"], "mae": a["abs"] / n, "rmse": np.sqrt(a["sq"] / n),
                      "r2": 1 - (a["sq"] / n) / var,
                      "persist_mae": a["p_abs"] / n, "persist_r2": 1 - (a["p_sq"] / n) / var}
        return out


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    stats = RegressionStats()
    for b in loader:
        with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
            pred = model(b["x"].to(device, non_blocking=True))[:, 0].float()
        pred = pred.clamp(-1, 1)  # NDVI'ın fiziksel aralığı; erken füzyon yeni yıllarda uç değer üretebiliyor
        stats.update(pred.cpu().numpy(), b["target"].numpy(), b["prev"].numpy(), b["prev_label"].numpy())
    return stats.scores()


def masked_l1(pred, target, prev):
    valid = (target > NODATA) & (prev > NODATA)
    return (pred - target).abs()[valid].mean()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", choices=["env", "image", "fusion", "image2"], required=True)
    parser.add_argument("--init-from", default=None, help="Modül 1 koşusu (ör. unet_r34_v2)")
    parser.add_argument("--name", default=None)
    parser.add_argument("--train-years", type=int, nargs="+", default=[2020, 2021, 2022, 2023],
                        help="hedef yıllar t (girdi t-1)")
    parser.add_argument("--future-years", type=int, nargs="+", default=[2024, 2025])
    parser.add_argument("--epochs", type=int, default=25)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--max-steps", type=int, default=0)
    parser.add_argument("--eval-only", action="store_true", help="eğitmeden mevcut best.pt'yi test et")
    args = parser.parse_args()

    name = args.name or f"fusion_{args.inputs}" + ("_m1init" if args.init_from else "")
    seed_everything(config.SPLIT_SEED)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    run_dir = RUNS_DIR / name
    run_dir.mkdir(parents=True, exist_ok=True)
    kw = dict(batch_size=args.batch_size, num_workers=args.workers, pin_memory=True,
              persistent_workers=args.workers > 0)
    if args.eval_only:
        model = build_model(args.inputs).to(device)
        test(model, run_dir, name, args, device, kw)
        return
    (run_dir / "args.json").write_text(json.dumps(vars(args), indent=2))

    train_dl = DataLoader(FusionDataset("train", args.train_years, args.inputs, train=True),
                          shuffle=True, drop_last=True, **kw)
    val_dl = DataLoader(FusionDataset("val", args.train_years, args.inputs), **kw)

    model = build_model(args.inputs, args.init_from).to(device)
    steps = min(len(train_dl), args.max_steps) if args.max_steps else len(train_dl)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=args.lr, pct_start=0.1, total_steps=args.epochs * steps)
    scaler = torch.amp.GradScaler(enabled=device.type == "cuda")

    with open(run_dir / "log.csv", "w", newline="") as f:
        csv.writer(f).writerow(["epoch", "train_l1", "val_mae", "val_r2", "val_tarim_mae", "seconds"])
    best = float("inf")
    for epoch in range(1, args.epochs + 1):
        model.train()
        t0, total, n = time.time(), 0.0, 0
        for step, b in enumerate(train_dl):
            if step >= steps:
                break
            x = b["x"].to(device, non_blocking=True)
            with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
                pred = model(x)[:, 0]
            loss = masked_l1(pred.float(), b["target"].to(device), b["prev"].to(device))
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            sched.step()
            total, n = total + loss.item(), n + 1

        s = evaluate(model, val_dl, device)
        secs = time.time() - t0
        print(f"epoch {epoch:3d} | L1 {total / n:.4f} | val MAE {s['tum']['mae']:.4f} R² {s['tum']['r2']:.3f} "
              f"| tarım MAE {s['tarim']['mae']:.4f} | {secs:.0f}s", flush=True)
        with open(run_dir / "log.csv", "a", newline="") as f:
            csv.writer(f).writerow([epoch, round(total / n, 5), round(s["tum"]["mae"], 5),
                                    round(s["tum"]["r2"], 4), round(s["tarim"]["mae"], 5), round(secs, 1)])
        if s["tum"]["mae"] < best:
            best = float(s["tum"]["mae"])
            torch.save({"model": model.state_dict(), "inputs": args.inputs, "epoch": epoch,
                        "val_mae": best}, run_dir / "best.pt")
    test(model, run_dir, name, args, device, kw)


def test(model, run_dir, name, args, device, kw):
    model.load_state_dict(torch.load(run_dir / "best.pt", map_location=device)["model"])
    results = {}
    for label, years in (("test_spatial", args.train_years), ("test_future", args.future_years)):
        s = evaluate(model, DataLoader(FusionDataset("test", years, args.inputs), **kw), device)
        results[label] = s
        for g in ("tum", "tarim"):
            r = s[g]
            print(f"{name} | {label} | {g:<5} MAE {r['mae']:.4f} RMSE {r['rmse']:.4f} R² {r['r2']:.3f} "
                  f"| persistence MAE {r['persist_mae']:.4f} R² {r['persist_r2']:.3f} | n={r['n']}")
    (run_dir / "results.json").write_text(json.dumps(results, indent=2, default=float))


if __name__ == "__main__":
    main()
