"""Elle etiketleme için test karolarından nokta örnekler ve her nokta için görüntü parçaları üretir.

Noktalar zayıf etiket sınıflarına göre tabakalı seçilir (her sınıftan eşit sayıda) ama
etiketleme ekranında zayıf etiket GÖSTERİLMEZ, böylece etiketleyen kişi etkilenmez.

Kullanım:
    python -m tools.make_label_points --year 2025 --per-class 50
    python -m tools.make_label_points --year 2025 --set tarim --classes sulu_tarim kuru_tarim nadas --per-class 20
Çıktı:
    data/manual/{yıl}[_{set}]/points.json
    data/manual/{yıl}[_{set}]/chips/{id}_{spring|summer|false}.png
"""
import argparse
import json

import numpy as np
import rasterio
from PIL import Image
from pyproj import Transformer

import config
from dl.data import available_items, paths

HALF = 24      # 48x48 px = 480 m çevre
ZOOM = 5
MIN_DIST_PX = 10  # ek setlerde önceki noktalara bu mesafeden yakın aday alınmaz


def manual_dir(year, set_name=""):
    return config.DATA_DIR / "manual" / (f"{year}_{set_name}" if set_name else str(year))


def existing_points(year):
    """Bu yıl için daha önce üretilmiş tüm setlerdeki noktalar (tile -> [(row, col)])."""
    taken = {}
    for path in (config.DATA_DIR / "manual").glob(f"{year}*/points.json"):
        for p in json.loads(path.read_text())["points"]:
            taken.setdefault(p["tile"], []).append((p["row"], p["col"]))
    return taken


def stretch(bands, vmax):
    return (np.clip(bands.astype(np.float32) / vmax, 0, 1) * 255).astype(np.uint8)


def chip_images(s2, r, c):
    b = {name: i for i, name in enumerate(config.S2_BANDS)}
    n = len(config.S2_BANDS)
    win = s2[:, r - HALF:r + HALF, c - HALF:c + HALF]
    rgb = lambda off, bands, vmax: stretch(np.stack([win[off + b[x]] for x in bands], -1), vmax)
    images = {"spring": rgb(0, ["B4", "B3", "B2"], 2500),
              "summer": rgb(n, ["B4", "B3", "B2"], 3000),
              "false": rgb(n, ["B8", "B4", "B3"], 4500)}   # yaz, yakın kızılötesi: yeşil bitki kırmızı görünür
    return {k: Image.fromarray(v).resize((2 * HALF * ZOOM,) * 2, Image.NEAREST) for k, v in images.items()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--per-class", type=int, default=50)
    parser.add_argument("--set", default="", help="ek set adı (ör. tarim); boşsa ana set")
    parser.add_argument("--classes", nargs="+", default=config.CLASSES, choices=config.CLASSES)
    args = parser.parse_args()

    rng = np.random.default_rng(config.SPLIT_SEED + (1 if args.set else 0))
    out_dir = manual_dir(args.year, args.set)
    if (out_dir / "points.json").exists():
        raise SystemExit(f"{out_dir} zaten var; mevcut etiketler bozulmasın diye üzerine yazılmıyor")
    chip_dir = out_dir / "chips"
    chip_dir.mkdir(parents=True, exist_ok=True)
    to_wgs = Transformer.from_crs(config.CRS, "EPSG:4326", always_xy=True)
    taken = existing_points(args.year)

    def far_from_taken(tile, r, c):
        return all(max(abs(r - tr), abs(c - tc)) >= MIN_DIST_PX for tr, tc in taken.get(tile, []))

    # Tüm test karolarındaki aday pikselleri sınıflara göre topla
    candidates = {config.CLASSES.index(name): [] for name in args.classes}
    for year, tile in available_items("test", [args.year]):
        with rasterio.open(paths(year, tile)["label"]) as src:
            lab = src.read(1)
        inner = lab[HALF:-HALF, HALF:-HALF]
        for c in candidates:
            rr, cc = np.nonzero(inner == c)
            for i in rng.choice(len(rr), min(len(rr), 400), replace=False) if len(rr) else []:
                r, col = rr[i] + HALF, cc[i] + HALF
                if far_from_taken(tile, r, col):
                    candidates[c].append((tile, r, col))

    points = []
    for c, cands in candidates.items():
        for i in rng.permutation(len(cands))[:args.per_class]:
            points.append(cands[i])
    order = rng.permutation(len(points))

    s2_cache, records = {}, []
    for pid, i in enumerate(order):
        tile, r, c = points[i]
        if tile not in s2_cache:
            with rasterio.open(paths(args.year, tile)["s2"]) as src:
                s2_cache[tile] = (src.read(), src.transform)
        s2, transform = s2_cache[tile]
        for kind, img in chip_images(s2, r, c).items():
            img.save(chip_dir / f"{pid:04d}_{kind}.png")
        x, y = transform * (c + 0.5, r + 0.5)
        lon, lat = to_wgs.transform(x, y)
        records.append({"id": pid, "tile": tile, "row": int(r), "col": int(c),
                        "lon": round(lon, 6), "lat": round(lat, 6)})

    (out_dir / "points.json").write_text(json.dumps({"year": args.year, "set": args.set, "points": records}, indent=1))
    print(f"{len(records)} nokta yazıldı: {out_dir}")


if __name__ == "__main__":
    main()
