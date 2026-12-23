"""Her karo ve hedef yıl t için kış yağışı: 1 Ekim (t-1) – 1 Nisan (t) CHIRPS toplamı (mm).

Statik iklim ortalamalarının aksine yıldan yıla değişir (kurak / yağışlı kış); Modül 3'e
"Nisan'da yapılan tahmin" bilgisi olarak eklenir. CHIRPS ~5 km çözünürlüklü olduğundan karo
başına tek değer (karo ortalaması) yeterlidir.

Kullanım:
    python -m pipeline.winter_rain
Çıktı: data/winter_rain.json  {"2021": {"r0_c0": 312.4, ...}, ...}
"""
import json

import ee

import config
from pipeline.export_tiles import tile_grid, tile_origin

OUT = config.DATA_DIR / "winter_rain.json"


def tile_features():
    size = config.TILE_PX * config.PIXEL_SIZE
    feats = []
    for r, c in tile_grid():
        x0, y0 = tile_origin(r, c)
        geom = ee.Geometry.Rectangle([x0, y0 - size, x0 + size, y0], proj=config.CRS, geodesic=False)
        feats.append(ee.Feature(geom, {"tile": f"r{r}_c{c}"}))
    return ee.FeatureCollection(feats)


def winter_rain(year):
    return (ee.ImageCollection("UCSB-CHG/CHIRPS/PENTAD")
            .filterDate(f"{year - 1}-10-01", f"{year}-04-01")
            .select("precipitation").sum())


def main():
    ee.Initialize(project=config.GEE_PROJECT)
    tiles = tile_features()
    out = {}
    for year in range(config.YEARS[0] + 1, config.YEARS[-1] + 1):
        fc = winter_rain(year).reduceRegions(tiles, ee.Reducer.mean(), scale=5000)
        out[str(year)] = {f["properties"]["tile"]: round(f["properties"]["mean"], 1)
                          for f in fc.getInfo()["features"]}
        vals = list(out[str(year)].values())
        print(f"{year}: ort {sum(vals) / len(vals):.0f} mm (min {min(vals):.0f}, maks {max(vals):.0f})", flush=True)
    OUT.write_text(json.dumps(out, indent=1))
    print("yazıldı:", OUT)


if __name__ == "__main__":
    main()
