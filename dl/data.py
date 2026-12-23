"""Karo GeoTIFF'lerini okuyan ortak yardımcılar ve PyTorch Dataset'i.

Model girdisi (22 kanal): 20 Sentinel-2 bandı (ilkbahar + yaz, normalize) + ilkbahar/yaz NDVI.
Çevresel girdi (12 kanal): 11 statik katman (normalize) + toprak verisi eksik maskesi.
"""
import json
import random

import numpy as np
import rasterio
from rasterio.windows import Window

import config

ENV_BANDS = ["DEM", "slope", "aspect", "precip_mm", "temp_mean_c", "temp_jan_c", "temp_jul_c",
             "clay", "sand", "ph_x10", "soc"]
SOIL_IDX = [ENV_BANDS.index(b) for b in ("clay", "sand", "ph_x10", "soc")]
STATS_PATH = config.DATA_DIR / "norm_stats.json"
N_S2 = 2 * len(config.S2_BANDS)
IN_CHANNELS = N_S2 + 2
ENV_CHANNELS = len(ENV_BANDS) + 1


def paths(year, tile):
    raw = config.RAW_DIR / str(year)
    return {"s2": raw / f"s2_{tile}.tif",
            "maxndvi": raw / f"maxndvi_{tile}.tif",
            "env": config.RAW_DIR / "static" / f"env_{tile}.tif",
            "label": config.LABEL_DIR / str(year) / f"label_{tile}.tif"}


def available_items(split, years):
    tiles = json.loads((config.DATA_DIR / "splits.json").read_text())[split]
    return [(y, t) for y in years for t in tiles
            if all(p.exists() for p in paths(y, t).values())]


def read(path, window=None):
    with rasterio.open(path) as src:
        return src.read(window=window)


def ndvi_channels(s2):
    """Ham (normalize edilmemiş) S2 dizisinden ilkbahar ve yaz NDVI'ı."""
    b = {name: i for i, name in enumerate(config.S2_BANDS)}
    n = len(config.S2_BANDS)
    out = []
    for offset in (0, n):
        nir = s2[offset + b["B8"]].astype(np.float32)
        red = s2[offset + b["B4"]].astype(np.float32)
        denom = nir + red
        out.append(np.where(denom > 0, (nir - red) / np.maximum(denom, 1), 0))
    return np.stack(out)


def compute_norm_stats(years, step=8):
    """Train karolarından bant bazında ortalama/std. Sonuç diske kaydedilir."""
    items = available_items("train", years)
    s2_vals, env_vals = [], []
    for year, tile in items:
        p = paths(year, tile)
        s2_vals.append(read(p["s2"])[:, ::step, ::step].reshape(N_S2, -1).astype(np.float32))
    for tile in sorted({t for _, t in items}):
        env_vals.append(read(paths(items[0][0], tile)["env"])[:, ::step, ::step].reshape(len(ENV_BANDS), -1))
    s2_all = np.concatenate(s2_vals, axis=1)
    env_all = np.concatenate(env_vals, axis=1)
    env_all = np.where(np.isfinite(env_all), env_all, np.nan)
    stats = {"years": years,
             "s2_mean": s2_all.mean(1).tolist(), "s2_std": s2_all.std(1).tolist(),
             "env_mean": np.nanmean(env_all, 1).tolist(),
             "env_std": np.maximum(np.nanstd(env_all, 1), 1e-6).tolist()}
    STATS_PATH.write_text(json.dumps(stats, indent=2))
    return stats


def load_norm_stats():
    return json.loads(STATS_PATH.read_text())


class Normalizer:
    def __init__(self, stats=None):
        stats = stats or load_norm_stats()
        self.s2_mean = np.array(stats["s2_mean"], np.float32)[:, None, None]
        self.s2_std = np.array(stats["s2_std"], np.float32)[:, None, None]
        self.env_mean = np.array(stats["env_mean"], np.float32)[:, None, None]
        self.env_std = np.array(stats["env_std"], np.float32)[:, None, None]

    def image(self, s2_raw):
        s2 = (s2_raw.astype(np.float32) - self.s2_mean) / self.s2_std
        return np.concatenate([s2, ndvi_channels(s2_raw)]).astype(np.float32)

    def env(self, env_raw):
        """Eksik toprak verisi (SoilGrids şehirlerde boş) ortalamayla doldurulur
        ve ayrı bir maske kanalıyla modele bildirilir."""
        env = env_raw.astype(np.float32)
        missing = ~np.isfinite(env[SOIL_IDX]).all(0, keepdims=True)
        env = np.where(np.isfinite(env), env, self.env_mean)
        env = (env - self.env_mean) / self.env_std
        return np.concatenate([env, missing.astype(np.float32)]).astype(np.float32)


class TileDataset:
    """train=True: her karodan rastgele crop + flip/rot90 augment.
    train=False: her karo sabit ve örtüşmeyen crop'lara bölünür (tekrarlanabilir değerlendirme)."""

    def __init__(self, split, years, crop=256, train=False, samples_per_tile=16, use_env=False):
        self.items = available_items(split, years)
        if not self.items:
            raise ValueError(f"{split} {years} için veri bulunamadı")
        self.crop, self.train, self.use_env = crop, train, use_env
        self.samples_per_tile = samples_per_tile
        self.norm = Normalizer()
        per_side = config.TILE_PX // crop
        self.eval_offsets = [(r * crop, c * crop) for r in range(per_side) for c in range(per_side)]

    def __len__(self):
        k = self.samples_per_tile if self.train else len(self.eval_offsets)
        return len(self.items) * k

    def __getitem__(self, idx):
        import torch

        if self.train:
            year, tile = self.items[idx // self.samples_per_tile]
            max_off = config.TILE_PX - self.crop
            r0, c0 = random.randint(0, max_off), random.randint(0, max_off)
        else:
            year, tile = self.items[idx // len(self.eval_offsets)]
            r0, c0 = self.eval_offsets[idx % len(self.eval_offsets)]
        win = Window(c0, r0, self.crop, self.crop)
        p = paths(year, tile)

        arrays = {"image": self.norm.image(read(p["s2"], win)),
                  "label": read(p["label"], win)[0].astype(np.int64),
                  "maxndvi": read(p["maxndvi"], win)[0].astype(np.float32)}
        if self.use_env:
            arrays["env"] = self.norm.env(read(p["env"], win))

        if self.train:
            k = random.randint(0, 3)
            flip = random.random() < 0.5
            for key, a in arrays.items():
                a = np.rot90(a, k, axes=(-2, -1))
                arrays[key] = np.flip(a, -1) if flip else a

        sample = {k: torch.from_numpy(np.ascontiguousarray(v)) for k, v in arrays.items()}
        sample["meta"] = f"{year}/{tile}/{r0}_{c0}"
        return sample


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Normalizasyon istatistiklerini hesaplar")
    parser.add_argument("--years", type=int, nargs="+", default=config.YEARS)
    args = parser.parse_args()
    stats = compute_norm_stats(args.years)
    print(f"{STATS_PATH} yazıldı ({len(available_items('train', args.years))} train karo-yıl)")
    for name, m, s in zip(ENV_BANDS, stats["env_mean"], stats["env_std"]):
        print(f"  {name:<12} ortalama {m:9.2f}  std {s:8.2f}")
