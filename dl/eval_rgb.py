"""RGB modelinin değerlendirmesi: 22 kanallı U-Net ile karşılaştırma ve gerçek uydu haritası testi.

Yöntemler:
  s2_22ch   : Modül 1 U-Net v2 (Sentinel-2, 20 bant + NDVI)
  rgb_s2    : RGB modeli, Sentinel-2'nin RGB bantlarından (yaz)
  rgb_esri  : RGB modeli, Esri World Imagery ekran görüntüsü (10 m'ye indirilmiş; çekim tarihi bilinmiyor)
  rgb_esri_cn: aynısı, renk normalizasyonu (kanal ortalama/std'si eğitim dağılımına eşlenir) ile
Ölçütler: elle etiketlenmiş test noktalarında doğruluk (8 ve birleşik 6 sınıf) + test karolarında
zayıf etikete göre mIoU.

Kullanım:
    python -m dl.eval_rgb --year 2025
"""
import argparse
import json
from collections import defaultdict

import numpy as np
import torch

import config
from demo.esri import fetch_utm
from dl.data import Normalizer, paths, read
from dl.eval_manual import MERGED, NamedConfusion, merge
from dl.metrics import ConfusionMatrix
from dl.predict import load_model, predict_tile
from dl.train_rgb import build_model, match_colors, rgb_ref_stats, rgb_to_input, s2_to_rgb8
from dl.train_unet import RUNS_DIR

METHODS = ["s2_22ch", "rgb_s2", "rgb_esri", "rgb_esri_cn"]


@torch.no_grad()
def predict_rgb(model, rgb8, device):
    x = torch.from_numpy(rgb_to_input(rgb8))[None].to(device)
    with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
        return model(x).argmax(1)[0].cpu().numpy().astype(np.uint8)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--s2-run", default="unet_r34_v2")
    parser.add_argument("--rgb-run", default="unet_rgb")
    parser.add_argument("--zoom", type=int, default=15)
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    norm = Normalizer()
    s2_model = load_model(args.s2_run, device)
    rgb_model = build_model(pretrained=False).to(device).eval()
    rgb_model.load_state_dict(torch.load(RUNS_DIR / args.rgb_run / "best.pt", map_location=device)["model"])
    ref = rgb_ref_stats()

    # elle etiketler: eval_manual'daki test yarısı (ana setin tek id'leri + ek setler)
    by_tile = defaultdict(list)
    for set_dir in sorted((config.DATA_DIR / "manual").glob(f"{args.year}*")):
        if not (set_dir / "labels.json").exists():
            continue
        points = {p["id"]: p for p in json.loads((set_dir / "points.json").read_text())["points"]}
        for k, truth in json.loads((set_dir / "labels.json").read_text()).items():
            is_dev = set_dir.name == str(args.year) and int(k) % 2 == 0
            if truth != "belirsiz" and not is_dev:
                by_tile[points[int(k)]["tile"]].append((points[int(k)], truth))

    tiles = json.loads((config.DATA_DIR / "splits.json").read_text())["test"]
    full = {m: NamedConfusion(config.CLASSES) for m in METHODS}
    merged = {m: NamedConfusion(MERGED) for m in METHODS}
    weak_cm = {m: ConfusionMatrix() for m in METHODS}
    for tile in tiles:
        row, col = (int(v[1:]) for v in tile.split("_"))
        x0 = config.GRID_X0 + col * config.TILE_PX * config.PIXEL_SIZE
        y0 = config.GRID_Y0 - row * config.TILE_PX * config.PIXEL_SIZE
        esri = fetch_utm(x0, y0, config.TILE_PX, config.TILE_PX, args.zoom)
        preds = {"s2_22ch": predict_tile(s2_model, norm, args.year, tile, device),
                 "rgb_s2": predict_rgb(rgb_model, s2_to_rgb8(read(paths(args.year, tile)["s2"])), device),
                 "rgb_esri": predict_rgb(rgb_model, esri, device),
                 "rgb_esri_cn": predict_rgb(rgb_model, match_colors(esri, ref), device)}
        weak = read(paths(args.year, tile)["label"])[0]
        for m, p in preds.items():
            weak_cm[m].update(p[None], weak[None])
            for pt, truth in by_tile.get(tile, []):
                name = config.CLASSES[p[pt["row"], pt["col"]]]
                full[m].add(name, truth)
                merged[m].add(merge(name), merge(truth))
        print(f"{tile} tamam", flush=True)

    lines = [f"RGB değerlendirmesi ({args.year}, test karoları; Esri görüntüsünün çekim tarihi bilinmiyor)", "",
             f"{'yöntem':<11} {'nokta':>6} {'doğr.8':>7} {'doğr.6':>7} {'mIoU(zayıf)':>12}  " +
             " ".join(f"{c[:6]:>6}" for c in config.CLASSES)]
    for m in METHODS:
        s, s6, w = full[m].summary(), merged[m].summary(), weak_cm[m].scores()
        lines.append(f"{m:<11} {s['n']:6d} {s['acc']:7.3f} {s6['acc']:7.3f} {w['miou']:12.3f}  " +
                     " ".join(f"{s['f1'][c]:6.2f}" for c in config.CLASSES))
    report = "\n".join(lines)
    print(report)
    (config.ROOT / "results" / f"rgb_eval_{args.year}.txt").write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
