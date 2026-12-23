"""Demo için tüm alanın tahminlerini önceden hesaplar.

Üretilenler (demo/cache/):
  seg_{yıl}.npy        : U-Net v2 arazi kullanımı haritası (uint8, 3072x4608, UTM ızgarası)
  ndvi_{yıl}.npy       : gerçek max NDVI (float16)
  forecast_{yıl+1}.npy : Modül 3 iki yıllık görüntü modeli (yıl ve yıl-1) ile gelecek sezon max NDVI tahmini (float16)
  env.npy              : çevresel katmanlar, 4x seyreltilmiş (40 m, float32)
  overlay_*.png        : Web Mercator'a yeniden projekte edilmiş harita katmanları
  meta.json            : katman sınırları, yıllar, bölge geneli istatistikler

Kullanım:
    python -m demo.precompute
"""
import json

import numpy as np
import rasterio
import torch
from PIL import Image
from rasterio.transform import Affine
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform_bounds

import config
from dl.data import ENV_BANDS, Normalizer, paths, read
from dl.predict import load_model, predict_tile
from dl.train_fusion import build_model as build_fusion
from dl.train_fusion import predict_tta
from dl.train_unet import RUNS_DIR
from pipeline.export_tiles import tile_grid

CACHE = config.ROOT / "demo" / "cache"
SEG_RUN = "unet_r34_v2"
FORECAST_RUN = "fusion_image2_m1init"  # girdi: t-1 ve t-2 görüntüleri
H, W = config.GRID_ROWS * config.TILE_PX, config.GRID_COLS * config.TILE_PX
TRANSFORM = Affine(config.PIXEL_SIZE, 0, config.GRID_X0, 0, -config.PIXEL_SIZE, config.GRID_Y0)
ENV_STEP = 4
CROP_IDX = [config.CLASSES.index(c) for c in ("sulu_tarim", "kuru_tarim", "nadas")]


def mosaic(fn, dtype, fill=0):
    out = np.full((H, W), fill, dtype)
    for row, col in tile_grid():
        r0, c0 = row * config.TILE_PX, col * config.TILE_PX
        out[r0:r0 + config.TILE_PX, c0:c0 + config.TILE_PX] = fn(f"r{row}_c{col}")
    return out


@torch.no_grad()
def forecast_tile(model, norm, year, tile, device):
    """year ve year-1 görüntülerinden year+1 maksimum NDVI tahmini."""
    x = np.concatenate([norm.image(read(paths(y, tile)["s2"])) for y in (year, year - 1)])
    return predict_tta(model, x, device)


def ndvi_rgba(v, valid):
    """Kahverengi (düşük) -> sarı -> yeşil (yüksek) renk skalası."""
    stops = np.array([[0.0, 140, 81, 10], [0.25, 216, 179, 101], [0.45, 246, 232, 195],
                      [0.6, 128, 205, 100], [0.8, 26, 152, 80], [1.0, 0, 90, 50]])
    t = np.clip(v, 0, 1)
    rgba = np.zeros(v.shape + (4,), np.uint8)
    for ch in range(3):
        rgba[..., ch] = np.interp(t, stops[:, 0], stops[:, ch + 1])
    rgba[..., 3] = np.where(valid, 210, 0)
    return rgba


def to_mercator_png(rgba, path, scale=1, colors=None):
    """UTM ızgarasındaki RGBA görüntüyü EPSG:3857'ye çevirip PNG yazar; Leaflet sınırlarını döner.
    scale > 1 çözünürlüğü düşürür; colors verilirse palet PNG'ye sıkıştırılır (sürekli NDVI katmanları için)."""
    dst_tf, dw, dh = calculate_default_transform(config.CRS, "EPSG:3857", W, H,
                                                 *rasterio.transform.array_bounds(H, W, TRANSFORM))
    dst_tf, dw, dh = dst_tf * Affine.scale(scale), dw // scale, dh // scale
    out = np.zeros((4, dh, dw), np.uint8)
    for b in range(4):
        reproject(rgba[..., b], out[b], src_transform=TRANSFORM, src_crs=config.CRS,
                  dst_transform=dst_tf, dst_crs="EPSG:3857", resampling=Resampling.nearest)
    img = Image.fromarray(np.moveaxis(out, 0, -1))
    if colors:
        img = img.quantize(colors, method=Image.Quantize.FASTOCTREE)
    img.save(path, optimize=True)
    west, south, east, north = transform_bounds("EPSG:3857", "EPSG:4326",
                                                *rasterio.transform.array_bounds(dh, dw, dst_tf))
    return [[south, west], [north, east]]


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    norm = Normalizer()
    seg_model = load_model(SEG_RUN, device)
    fc_model = build_fusion("image2").to(device).eval()
    fc_model.load_state_dict(torch.load(RUNS_DIR / FORECAST_RUN / "best.pt", map_location=device)["model"])

    colors = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in config.CLASS_COLORS], np.uint8)
    meta = {"years": config.YEARS, "classes": config.CLASSES, "colors": config.CLASS_COLORS,
            "transform": list(TRANSFORM)[:6], "crs": config.CRS, "shape": [H, W],
            "env_bands": ENV_BANDS, "env_step": ENV_STEP, "overlays": {}, "region": {}}

    for year in config.YEARS:
        seg = mosaic(lambda t: predict_tile(seg_model, norm, year, t, device), np.uint8)
        ndvi = mosaic(lambda t: read(paths(year, t)["maxndvi"])[0], np.float16, -1)
        np.save(CACHE / f"seg_{year}.npy", seg)
        np.save(CACHE / f"ndvi_{year}.npy", ndvi)
        rgba = np.concatenate([colors[seg], np.full(seg.shape + (1,), 200, np.uint8)], -1)
        meta["overlays"][f"seg_{year}"] = to_mercator_png(rgba, CACHE / f"overlay_seg_{year}.png")
        crop = np.isin(seg, CROP_IDX) & (ndvi > -0.99)
        meta["region"][str(year)] = {"class_share": np.bincount(seg.ravel(), minlength=len(config.CLASSES))
                                     .astype(float).__truediv__(seg.size).round(4).tolist(),
                                     "crop_ndvi_mean": float(ndvi[crop].astype(np.float32).mean())}
        print(f"{year}: segmentasyon + NDVI tamam", flush=True)

    last = config.YEARS[-1]
    target = last + 1
    fc = mosaic(lambda t: forecast_tile(fc_model, norm, last, t, device), np.float16, -1)
    np.save(CACHE / f"forecast_{target}.npy", fc)
    meta["forecast_year"] = target
    seg_last = np.load(CACHE / f"seg_{last}.npy")
    crop = np.isin(seg_last, CROP_IDX)
    meta["region"]["forecast_crop_ndvi"] = np.percentile(fc[crop].astype(np.float32), [10, 25, 50, 75, 90]).tolist()
    meta["overlays"][f"forecast_{target}"] = to_mercator_png(ndvi_rgba(fc.astype(np.float32), crop),
                                                              CACHE / f"overlay_forecast_{target}.png", 2, 64)
    ndvi_last = np.load(CACHE / f"ndvi_{last}.npy").astype(np.float32)
    meta["overlays"][f"ndvi_{last}"] = to_mercator_png(ndvi_rgba(ndvi_last, ndvi_last > -0.99),
                                                       CACHE / f"overlay_ndvi_{last}.png", 2, 64)
    print(f"{target} tahmini tamam", flush=True)

    env = np.stack([mosaic(lambda t: read(paths(last, t)["env"])[b], np.float32, np.nan)[::ENV_STEP, ::ENV_STEP]
                    for b in range(len(ENV_BANDS))])
    env[~np.isfinite(env)] = np.nan
    np.save(CACHE / "env.npy", env)
    meta["region"]["env_mean"] = dict(zip(ENV_BANDS, np.nanmean(env, (1, 2)).round(2).tolist()))
    print("çevresel katmanlar:", meta["region"]["env_mean"])

    (CACHE / "meta.json").write_text(json.dumps(meta, indent=1))
    print("bitti:", CACHE)


if __name__ == "__main__":
    main()
