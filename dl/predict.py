"""Eğitilmiş U-Net ile karo tahmini ve tüm alanın tahmin haritası.

Kullanım:
    python -m dl.predict --run unet_r34 --year 2025
Çıktı:
    runs/{run}/pred_{yıl}/pred_r{row}_c{col}.tif
    runs/{run}/pred_{yıl}/preview.png
"""
import argparse

import numpy as np
import rasterio
import torch

import config
from dl.data import Normalizer, paths, read
from dl.train_unet import RUNS_DIR, build_model
from pipeline.build_labels import save_preview
from pipeline.export_tiles import tile_grid


def load_model(run, device):
    ckpt = torch.load(RUNS_DIR / run / "best.pt", map_location=device)
    model = build_model(ckpt["encoder"], pretrained=False).to(device).eval()
    model.load_state_dict(ckpt["model"])
    return model


@torch.no_grad()
def predict_tile(model, norm, year, tile, device):
    x = torch.from_numpy(norm.image(read(paths(year, tile)["s2"])))[None].to(device)
    with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
        logits = model(x)
    return logits.argmax(1)[0].cpu().numpy().astype(np.uint8)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="unet_r34")
    parser.add_argument("--year", type=int, default=2025)
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, norm = load_model(args.run, device), Normalizer()
    out_dir = RUNS_DIR / args.run / f"pred_{args.year}"
    out_dir.mkdir(parents=True, exist_ok=True)

    tiles = {}
    for row, col in tile_grid():
        tile = f"r{row}_c{col}"
        pred = predict_tile(model, norm, args.year, tile, device)
        tiles[(row, col)] = pred
        with rasterio.open(paths(args.year, tile)["s2"]) as src:
            profile = src.profile
        profile.update(count=1, dtype="uint8", nodata=None, compress="deflate")
        with rasterio.open(out_dir / f"pred_{tile}.tif", "w", **profile) as dst:
            dst.write(pred, 1)
    save_preview(tiles, out_dir / "preview.png")
    print(f"Tahmin haritası: {out_dir / 'preview.png'}")


if __name__ == "__main__":
    main()
