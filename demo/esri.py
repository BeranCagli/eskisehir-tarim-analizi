"""Esri World Imagery karolarını indirip UTM 10 m ızgarasına yeniden örnekler.

Yalnızca değerlendirme için: RGB modelinin "gerçek uydu haritası ekran görüntüsü" üzerindeki
başarısını ölçmek (eğitimde kullanılmaz). Karolar diskte önbelleklenir.
"""
import io
import math
import time
import urllib.request

import numpy as np
from PIL import Image
from rasterio.transform import Affine
from rasterio.warp import Resampling, reproject, transform_bounds

import config

URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
CACHE = config.DATA_DIR / "esri_cache"
HALF = 20037508.342789244


def lonlat_to_tile(lon, lat, z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return int(x), int(y)


def get_tile(z, x, y):
    path = CACHE / str(z) / f"{x}_{y}.jpg"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(URL.format(z=z, x=x, y=y), headers={"User-Agent": "ogu-dl-course-project"})
        for attempt in range(3):
            try:
                path.write_bytes(urllib.request.urlopen(req, timeout=20).read())
                break
            except OSError:
                time.sleep(2 * (attempt + 1))
        else:
            raise RuntimeError(f"Esri karosu indirilemedi: {z}/{x}/{y}")
    return np.asarray(Image.open(path).convert("RGB"))


def fetch_utm(x0, y0, width_px, height_px, zoom=15, pixel_size=config.PIXEL_SIZE):
    """UTM'de sol üst köşesi (x0, y0) olan ızgara penceresi (varsayılan 10 m) için Esri RGB (H, W, 3) uint8."""
    x1, y1 = x0 + width_px * pixel_size, y0 - height_px * pixel_size
    w, s, e, n = transform_bounds(config.CRS, "EPSG:4326", x0, y1, x1, y0)
    tx0, ty0 = lonlat_to_tile(w, n, zoom)
    tx1, ty1 = lonlat_to_tile(e, s, zoom)
    rows = [np.concatenate([get_tile(zoom, tx, ty) for tx in range(tx0, tx1 + 1)], 1) for ty in range(ty0, ty1 + 1)]
    merc = np.concatenate(rows, 0)
    res = 2 * HALF / 256 / 2 ** zoom
    src_tf = Affine(res, 0, -HALF + tx0 * 256 * res, 0, -res, HALF - ty0 * 256 * res)
    dst_tf = Affine(pixel_size, 0, x0, 0, -pixel_size, y0)
    out = np.zeros((3, height_px, width_px), np.uint8)
    for b in range(3):
        # average: ~3.7 m'lik pikseller 10 m'ye ortalanarak inilir (Sentinel-2'nin piksel boyutu)
        reproject(merc[..., b], out[b], src_transform=src_tf, src_crs="EPSG:3857",
                  dst_transform=dst_tf, dst_crs=config.CRS, resampling=Resampling.average)
    return out.transpose(1, 2, 0)
