"""Izgaradaki her karo için GEE katmanlarını GeoTIFF olarak indirir.

Kullanım:
    python -m pipeline.export_tiles --years 2024 2025
    python -m pipeline.export_tiles            # config.YEARS içindeki tüm yıllar

Çıktı:
    data/raw/static/env_r{row}_c{col}.tif
    data/raw/{yıl}/s2_r{row}_c{col}.tif        (20 bant, int16)
    data/raw/{yıl}/maxndvi_r{row}_c{col}.tif   (1 bant, float32)
    data/raw/{yıl}/dw_r{row}_c{col}.tif        (1 bant, uint8)
    data/splits.json
"""
import argparse
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import ee

import config
from pipeline import gee_layers


def tile_grid():
    for row in range(config.GRID_ROWS):
        for col in range(config.GRID_COLS):
            yield row, col


def tile_origin(row, col):
    size = config.TILE_PX * config.PIXEL_SIZE
    return config.GRID_X0 + col * size, config.GRID_Y0 - row * size


def grid_region():
    """Tüm ızgarayı kapsayan dikdörtgen (filterBounds için)."""
    size = config.TILE_PX * config.PIXEL_SIZE
    x1 = config.GRID_X0 + config.GRID_COLS * size
    y1 = config.GRID_Y0 - config.GRID_ROWS * size
    return ee.Geometry.Rectangle([config.GRID_X0, y1, x1, config.GRID_Y0],
                                 proj=config.CRS, geodesic=False)


def make_splits():
    """Karoları rastgele ama tekrarlanabilir şekilde train/val/test'e ayırır.
    Ayrım karo düzeyinde (5.12 km) yapılır; böylece komşu patch'ler farklı setlere sızmaz."""
    path = config.DATA_DIR / "splits.json"
    if path.exists():
        return json.loads(path.read_text())
    tiles = [f"r{r}_c{c}" for r, c in tile_grid()]
    random.Random(config.SPLIT_SEED).shuffle(tiles)
    n_train = round(len(tiles) * config.SPLIT_RATIOS["train"])
    n_val = round(len(tiles) * config.SPLIT_RATIOS["val"])
    splits = {"train": sorted(tiles[:n_train]),
              "val": sorted(tiles[n_train:n_train + n_val]),
              "test": sorted(tiles[n_train + n_val:])}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(splits, indent=2))
    return splits


def download_tile(image, row, col, out_path, retries=4):
    if out_path.exists():
        return "skip"
    x0, y0 = tile_origin(row, col)
    request = {
        "expression": image,
        "fileFormat": "GEO_TIFF",
        "grid": {
            "dimensions": {"width": config.TILE_PX, "height": config.TILE_PX},
            "affineTransform": {"scaleX": config.PIXEL_SIZE, "shearX": 0, "translateX": x0,
                                "shearY": 0, "scaleY": -config.PIXEL_SIZE, "translateY": y0},
            "crsCode": config.CRS,
        },
    }
    for attempt in range(retries):
        try:
            data = ee.data.computePixels(request)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = out_path.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(out_path)
            return "ok"
        except ee.EEException as e:
            if attempt == retries - 1:
                raise
            wait = 2 ** attempt * 5
            print(f"  {out_path.name}: {e} -> {wait}s sonra tekrar")
            time.sleep(wait)


def run_jobs(jobs, workers):
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(download_tile, img, r, c, p): p for img, r, c, p in jobs}
        for fut in as_completed(futures):
            done += 1
            path = futures[fut]
            try:
                status = fut.result()
            except Exception as e:  # noqa: BLE001 - bir karo hatası diğerlerini durdurmasın
                status = f"HATA: {e}"
            print(f"[{done}/{len(jobs)}] {path.parent.name}/{path.name}: {status}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", type=int, nargs="+", default=config.YEARS)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    ee.Initialize(project=config.GEE_PROJECT)
    splits = make_splits()
    print({k: len(v) for k, v in splits.items()})

    region = grid_region()
    jobs = []
    for year in args.years:
        layers = {"s2": gee_layers.s2_seasonal(region, year),
                  "maxndvi": gee_layers.max_ndvi(region, year),
                  "dw": gee_layers.dynamic_world(region, year)}
        for name, img in layers.items():
            jobs += [(img, r, c, config.RAW_DIR / str(year) / f"{name}_r{r}_c{c}.tif")
                     for r, c in tile_grid()]
    # Statik katman en yavaşı; yıllık katmanları bekletmesin diye sona konuldu.
    env = gee_layers.static_env()
    jobs += [(env, r, c, config.RAW_DIR / "static" / f"env_r{r}_c{c}.tif") for r, c in tile_grid()]

    run_jobs(jobs, args.workers)


if __name__ == "__main__":
    main()
