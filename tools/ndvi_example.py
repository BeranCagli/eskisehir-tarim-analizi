"""Sınıfların tipik kırmızı/yakın kızılötesi yansıması ve NDVI'ı (eğitim karoları, zayıf etiketler).

Kullanım: python -m tools.ndvi_example  -> results/ndvi_ornek.json (sunumdaki NDVI slaytı okur)
"""
import json

import numpy as np

import config
from dl.data import ndvi_channels, paths, read

YEAR = 2023
SCALE = 10_000  # Sentinel-2 yansıma ölçeği


def main():
    tiles = json.loads((config.DATA_DIR / "splits.json").read_text())["train"]
    n, red, nir = len(config.S2_BANDS), config.S2_BANDS.index("B4"), config.S2_BANDS.index("B8")
    vals = {c: [] for c in ("sulu_tarim", "kuru_tarim", "nadas", "orman")}
    for t in tiles:
        p = paths(YEAR, t)
        s2, label = read(p["s2"]), read(p["label"])[0]
        stack = np.concatenate([s2[[red, nir, n + red, n + nir]] / SCALE, ndvi_channels(s2)])
        for c in vals:
            vals[c].append(stack[:, label == config.CLASSES.index(c)])
    keys = ("ilkbahar_kirmizi", "ilkbahar_nir", "yaz_kirmizi", "yaz_nir", "ilkbahar_ndvi", "yaz_ndvi")
    out = {"yil": YEAR, "not": "piksel ortancası, eğitim karoları"}
    for c, v in vals.items():
        out[c] = dict(zip(keys, np.median(np.concatenate(v, 1), axis=1).round(3).tolist()))
    path = config.ROOT / "results" / "ndvi_ornek.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
