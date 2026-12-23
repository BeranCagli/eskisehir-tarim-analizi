"""Dynamic World + mevsimsel NDVI'dan projenin sınıf şemasına zayıf etiketler üretir.

Dynamic World "crops" sınıfını üçe böler:
  sulu_tarim : ilkbaharda çıplak, yazın yeşil (yazlık ürün: pancar, mısır...)
  kuru_tarim : ilkbahar NDVI yüksek, yaz NDVI düşük (kışlık hububat, hasat edilmiş)
  nadas      : her iki mevsimde de NDVI düşük
İki mevsimde de yeşil olan pikseller (crops/grass/shrub) ağaç örtüsü kabul edilip orman olur:
Dynamic World Porsuk vadisindeki ağaç sıralarını ve bahçeleri "crops" sayıyordu (v2 düzeltmesi,
elle etiketlerin dev yarısında bulundu).
Arada kalan belirsiz pikseller IGNORE_INDEX olur ve eğitimde loss'a girmez.

Kullanım:
    python -m pipeline.build_labels --years 2025
Çıktı:
    data/labels/{yıl}/label_r{row}_c{col}.tif
    data/labels/{yıl}/preview.png   (tüm alanın etiket haritası)
"""
import argparse

import numpy as np
import rasterio
from PIL import Image

import config
from pipeline.export_tiles import tile_grid

# Eşikler: Eskişehir için NDVI haritalarına bakılarak seçildi, gerekirse ayarlanır.
SULU_SUMMER_MIN = 0.45
SULU_SPRING_MAX = 0.35   # yazlık ürün ilkbaharda henüz çıplak
TREE_SPRING_MIN = 0.40   # ağaçlar ilkbaharda da yeşil
KURU_SPRING_MIN = 0.35
KURU_SUMMER_MAX = 0.30
NADAS_MAX = 0.25

DW_TO_CLASS = {0: "su", 1: "orman", 2: "mera_kirac", 3: "su", 5: "mera_kirac",
               6: "yerlesim", 7: "ciplak", 8: "ciplak"}


def ndvi(nir, red):
    nir, red = nir.astype(np.float32), red.astype(np.float32)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = (nir - red) / (nir + red)
    return np.where((nir + red) > 0, out, np.nan)


def seasonal_ndvi(s2):
    idx = {b: i for i, b in enumerate(config.S2_BANDS)}
    n = len(config.S2_BANDS)
    spring = ndvi(s2[idx["B8"]], s2[idx["B4"]])
    summer = ndvi(s2[n + idx["B8"]], s2[n + idx["B4"]])
    return spring, summer


def make_label(s2, dw):
    cls = {name: i for i, name in enumerate(config.CLASSES)}
    label = np.full(dw.shape, config.IGNORE_INDEX, dtype=np.uint8)
    for dw_idx, name in DW_TO_CLASS.items():
        label[dw == dw_idx] = cls[name]

    spring, summer = seasonal_ndvi(s2)
    crops = dw == 4
    label[crops] = config.IGNORE_INDEX  # aşağıdaki kurallardan hiçbirine uymayan tarım pikseli belirsiz
    label[crops & (summer >= SULU_SUMMER_MIN) & (spring < SULU_SPRING_MAX)] = cls["sulu_tarim"]
    label[crops & (spring >= KURU_SPRING_MIN) & (summer < KURU_SUMMER_MAX)] = cls["kuru_tarim"]
    label[crops & (spring < NADAS_MAX) & (summer < NADAS_MAX)] = cls["nadas"]

    green_both = (spring >= TREE_SPRING_MIN) & (summer >= SULU_SUMMER_MIN)
    label[np.isin(dw, [2, 4, 5]) & green_both] = cls["orman"]

    # Eksik görüntü (bulut nedeniyle boş kompozit) olan pikselleri dışarıda bırak
    label[np.isnan(spring) | np.isnan(summer)] = config.IGNORE_INDEX
    return label


def save_preview(tiles, path, step=4):
    size = config.TILE_PX // step
    canvas = np.full((config.GRID_ROWS * size, config.GRID_COLS * size, 3), 0, dtype=np.uint8)
    colors = np.zeros((256, 3), dtype=np.uint8)
    for i, hex_color in enumerate(config.CLASS_COLORS):
        colors[i] = [int(hex_color[j:j + 2], 16) for j in (1, 3, 5)]
    for (row, col), label in tiles.items():
        canvas[row * size:(row + 1) * size, col * size:(col + 1) * size] = colors[label[::step, ::step]]
    Image.fromarray(canvas).save(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", type=int, nargs="+", default=config.YEARS)
    args = parser.parse_args()

    for year in args.years:
        out_dir = config.LABEL_DIR / str(year)
        out_dir.mkdir(parents=True, exist_ok=True)
        counts = np.zeros(256, dtype=np.int64)
        tiles = {}
        for row, col in tile_grid():
            tile = f"r{row}_c{col}"
            s2_path = config.RAW_DIR / str(year) / f"s2_{tile}.tif"
            dw_path = config.RAW_DIR / str(year) / f"dw_{tile}.tif"
            if not (s2_path.exists() and dw_path.exists()):
                print(f"{year} {tile}: eksik, atlandı")
                continue
            with rasterio.open(s2_path) as src:
                s2 = src.read()
                profile = src.profile
            with rasterio.open(dw_path) as src:
                dw = src.read(1)

            label = make_label(s2, dw)
            tiles[(row, col)] = label
            counts += np.bincount(label.ravel(), minlength=256)

            profile.update(count=1, dtype="uint8", nodata=config.IGNORE_INDEX, compress="deflate")
            with rasterio.open(out_dir / f"label_{tile}.tif", "w", **profile) as dst:
                dst.write(label, 1)

        save_preview(tiles, out_dir / "preview.png")
        total = counts.sum()
        print(f"\n{year} sınıf dağılımı ({len(tiles)} karo):")
        for i, name in enumerate(config.CLASSES):
            print(f"  {name:<12} %{100 * counts[i] / total:5.1f}")
        print(f"  {'yok_sayilan':<12} %{100 * counts[config.IGNORE_INDEX] / total:5.1f}")


if __name__ == "__main__":
    main()
