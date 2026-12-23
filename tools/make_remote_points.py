"""Eğitim bölgesi dışındaki (Konya, Çukurova) karolardan elle etiketleme noktaları üretir: genelleme testi.

Karolar demo/remote.py ile canlı çekilir (önbelleğe alınır). Noktalar Dynamic World sınıflarına göre
tabakalı seçilir (modelimizden bağımsız olsun diye); Dynamic World etiketi etiketleme ekranında
gösterilmez, yalnızca değerlendirmede karşılaştırma için meta.json'a yazılır.

Kullanım:
    python -m tools.make_remote_points
    python -m tools.label_server --dir data/manual_remote/konya
Çıktı: data/manual_remote/{bölge}/points.json, chips/, meta.json
"""
import json

import numpy as np
from pyproj import Transformer

import config
from demo.remote import compute, fetch, _init_ee
from pipeline import gee_layers
from tools.make_label_points import HALF, chip_images

YEAR = 2025
OUT = config.DATA_DIR / "manual_remote"
REGIONS = {
    "konya": [(37.65, 32.85), (37.75, 33.30), (37.85, 32.60)],
    "cukurova": [(36.75, 35.30), (37.00, 35.15), (36.85, 35.75)],
}
# Dynamic World sınıfı -> karo başına örnek sayısı (tarım alt sınıfları asıl ilgi alanı)
PER_DW = {4: 9, 1: 2, 2: 1, 5: 1, 6: 2, 7: 2, 0: 1}


def dw_tile(crs, x0, y0):
    import ee
    size = config.TILE_PX * config.PIXEL_SIZE
    region = ee.Geometry.Rectangle([x0, y0 - size, x0 + size, y0], proj=crs, geodesic=False)
    return compute(gee_layers.dynamic_world(region, YEAR), crs, x0, y0)[0]


def main():
    _init_ee()
    rng = np.random.default_rng(config.SPLIT_SEED)
    for region, centers in REGIONS.items():
        out_dir = OUT / region
        if (out_dir / "points.json").exists():
            print(f"{out_dir} zaten var, atlanıyor")
            continue
        (out_dir / "chips").mkdir(parents=True, exist_ok=True)
        points, meta = [], {}
        for lat, lon in centers:
            d = fetch(lat, lon, YEAR)
            crs, x0, y0 = d["_tile"]
            key = f"{crs.split(':')[1]}_{x0}_{y0}_{YEAR}"
            dw = dw_tile(crs, x0, y0)
            inner = np.zeros_like(dw, bool)
            inner[HALF:-HALF, HALF:-HALF] = True
            to_wgs = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
            for cls, n in PER_DW.items():
                rr, cc = np.nonzero((dw == cls) & inner)
                for i in rng.permutation(len(rr))[:n]:
                    points.append((key, int(rr[i]), int(cc[i]), d["s2_2025"], to_wgs, x0, y0, int(cls)))
        records = []
        for pid, j in enumerate(rng.permutation(len(points))):
            key, r, c, s2, to_wgs, x0, y0, cls = points[j]
            for kind, img in chip_images(s2, r, c).items():
                img.save(out_dir / "chips" / f"{pid:04d}_{kind}.png")
            lon, lat = to_wgs.transform(x0 + (c + 0.5) * config.PIXEL_SIZE, y0 - (r + 0.5) * config.PIXEL_SIZE)
            records.append({"id": pid, "tile": key, "row": r, "col": c, "lon": round(lon, 6), "lat": round(lat, 6)})
            meta[str(pid)] = {"dw": cls}
        (out_dir / "points.json").write_text(json.dumps({"year": YEAR, "set": region, "points": records}, indent=1))
        (out_dir / "meta.json").write_text(json.dumps(meta))
        print(f"{region}: {len(records)} nokta -> {out_dir}")


if __name__ == "__main__":
    main()
