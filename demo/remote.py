"""Dünyanın herhangi bir noktası için canlı analiz.

Seçilen noktayı merkez alan 5.12 × 5.12 km'lik (512 × 512 piksel, 10 m) karo için Google Earth Engine'den
son 3 yılın Sentinel-2 mevsim görüntüleri, ölçülen maksimum NDVI ve çevresel katmanlar canlı çekilir;
22 kanallı U-Net (segmentasyon) ve Modül 3 görüntü modeli (gelecek sezon tahmini) çalıştırılır.
Sonuçlar data/remote_cache altında saklanır; aynı nokta ikinci kez anında açılır.

Kısıtlar (sonuçta uyarı olarak döner): modeller yalnızca Eskişehir'de eğitildi; mevsim pencereleri
kuzey yarımküreye göre (Nis–Haz, Tem–Ağu); bulutlu bölgelerde görüntüde boşluk kalabilir.
"""
import base64
import io
import math
from concurrent.futures import ThreadPoolExecutor

import ee
import numpy as np
from PIL import Image
from rasterio.io import MemoryFile
from rasterio.transform import Affine
from rasterio.warp import transform_bounds

import config
from demo.analysis import CROPS, summarize
from demo.precompute import ndvi_rgba
from dl.data import ENV_BANDS
from pipeline import gee_layers

CACHE = config.DATA_DIR / "remote_cache"
SIZE_PX = config.TILE_PX
N_YEARS = 3
ESKISEHIR = (39.786, 30.554)  # eğitim bölgesinin yaklaşık merkezi
_ee_ready = False


def _init_ee():
    global _ee_ready
    if not _ee_ready:
        ee.Initialize(project=config.GEE_PROJECT)
        _ee_ready = True


def utm_crs(lat, lon):
    zone = int((lon + 180) // 6) + 1
    return f"EPSG:{32600 + zone if lat >= 0 else 32700 + zone}"


def tile_for(lat, lon):
    """Noktayı merkez alan, 10 m'ye hizalı karonun CRS'i ve sol üst köşesi."""
    from pyproj import Transformer
    crs = utm_crs(lat, lon)
    x, y = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(lon, lat)
    half = SIZE_PX * config.PIXEL_SIZE / 2
    x0 = round((x - half) / config.PIXEL_SIZE) * config.PIXEL_SIZE
    y0 = round((y + half) / config.PIXEL_SIZE) * config.PIXEL_SIZE
    return crs, x0, y0


def compute(image, crs, x0, y0, factor=1):
    """Karoyu indirir. factor > 1: piksel boyutu factor×10 m'de hesaplanıp 10 m ızgaraya (en yakın komşu) büyütülür.
    Yalnızca alan ortalaması alınan katmanlar (ölçülen NDVI, çevre) için; hesap süresini factor² kat azaltır."""
    px, scale = SIZE_PX // factor, config.PIXEL_SIZE * factor
    request = {
        "expression": image,
        "fileFormat": "GEO_TIFF",
        "grid": {"dimensions": {"width": px, "height": px},
                 "affineTransform": {"scaleX": scale, "shearX": 0, "translateX": x0,
                                     "shearY": 0, "scaleY": -scale, "translateY": y0},
                 "crsCode": crs},
    }
    for attempt in range(3):
        try:
            data = ee.data.computePixels(request)
            break
        except ee.EEException:
            if attempt == 2:
                raise
    with MemoryFile(data) as mem, mem.open() as src:
        arr = src.read()
    return arr.repeat(factor, 1).repeat(factor, 2) if factor > 1 else arr


def fetch(lat, lon, year):
    """Karo verisini indirir (ya da önbellekten okur). Dönüş: dict of numpy dizileri + karo bilgisi."""
    crs, x0, y0 = tile_for(lat, lon)
    key = f"{crs.split(':')[1]}_{x0}_{y0}_{year}"
    path = CACHE / f"{key}.npz"
    if path.exists():
        d = dict(np.load(path))
    else:
        _init_ee()
        size = SIZE_PX * config.PIXEL_SIZE
        region = ee.Geometry.Rectangle([x0, y0 - size, x0 + size, y0], proj=crs, geodesic=False)
        years = list(range(year - N_YEARS + 1, year + 1))
        jobs = {f"s2_{y}": (gee_layers.s2_seasonal(region, y), 1) for y in years}  # model girdisi: tam 10 m
        jobs.update({f"ndvi_{y}": (gee_layers.max_ndvi(region, y), 4) for y in years})  # 40 m
        jobs["env"] = (gee_layers.static_env(), 16)  # 160 m; kaynakları zaten 30 m – 9 km
        with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
            futures = {k: pool.submit(compute, img, crs, x0, y0, f) for k, (img, f) in jobs.items()}
            d = {k: f.result() for k, f in futures.items()}
        CACHE.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, **d)
    d["_tile"] = (crs, x0, y0)
    return d


def analyze_point(live, store, lat, lon, year=None):
    """live: demo.live.LiveModels, store: demo.analysis.Store (yüzdelik sıralama için bölge dağılımı)."""
    year = year or config.YEARS[-1]
    if not (-60 <= lat <= 75):
        return {"error": "Sentinel-2 bu enlemde düzenli görüntü vermiyor (yalnızca 60°G – 75°K)."}
    try:
        d = fetch(lat, lon, year)
    except ee.EEException as e:
        return {"error": f"Google Earth Engine verisi alınamadı: {e}"}
    crs, x0, y0 = d["_tile"]
    years = list(range(year - N_YEARS + 1, year + 1))

    seg, ndvi, nodata = {}, {}, {}
    for y in years:
        s2 = d[f"s2_{y}"]
        empty = (s2 == 0).all(0)
        nodata[y] = float(empty.mean())
        s, _ = live.run_s2(s2)
        seg[y], ndvi[y] = s.ravel(), d[f"ndvi_{y}"][0].astype(np.float32).ravel()
        if y == year:
            seg_img, s2_last, empty_last = s, s2, empty
    fc = fc_img = live.forecast2(d[f"s2_{year}"], d[f"s2_{year - 1}"])

    env_raw = d["env"].astype(np.float32)
    env = {b: (float(np.nanmean(np.where(np.isfinite(env_raw[i]), env_raw[i], np.nan)))
               if np.isfinite(env_raw[i]).any() else None) for i, b in enumerate(ENV_BANDS)}
    area_ha = SIZE_PX ** 2 * config.PIXEL_SIZE ** 2 / 10_000
    result = summarize(seg, ndvi, fc.ravel(), env, area_ha, year + 1, store.region_fc)

    # uyarılar
    notes = []
    dist = haversine_km(lat, lon, *ESKISEHIR)
    if dist > 60:
        notes.append(f"Bu nokta eğitim bölgesinden (Eskişehir) {dist:,.0f} km uzakta. Modeller yalnızca Orta Anadolu "
                     "verisiyle eğitildi; farklı iklim ve ürünlerde sınıflar (özellikle nadas/kuru tarım) yanılabilir.")
    if lat < 0:
        notes.append("Güney yarımküre: mevsim pencereleri kuzeye göre ayarlı olduğu için sulu/kuru/nadas ayrımı "
                     "güvenilir değil.")
    elif abs(lat) < 23.5:
        notes.append("Tropik kuşak: belirgin ilkbahar/yaz ayrımı yok; tarım alt sınıfları güvenilir değil.")
    if nodata[year] > 0.05:
        notes.append(f"{year} görüntüsünün %{nodata[year] * 100:.0f}'i bulut nedeniyle boş; bu alanlarda sonuç geçersiz.")
    result["notes"] = notes
    result["report"] = [f"_Konum: {lat:.4f}, {lon:.4f} · Yüzdelikler Eskişehir bölgesi tarlalarına göredir._"] + result["report"]

    b = {name: i for i, name in enumerate(config.S2_BANDS)}
    off = len(config.S2_BANDS)
    rgb = np.stack([s2_last[off + b[k]] for k in ("B4", "B3", "B2")], -1).astype(np.float32)
    rgb = (np.clip(rgb / 3000, 0, 1) * 255).astype(np.uint8)
    colors = live.colors
    crop = np.isin(seg_img, [config.CLASSES.index(c) for c in CROPS]) & ~empty_last
    seg_rgba = np.concatenate([colors[seg_img], np.where(empty_last, 0, 220)[..., None].astype(np.uint8)], -1)
    size = SIZE_PX * config.PIXEL_SIZE
    w, s, e, n = transform_bounds(crs, "EPSG:4326", x0, y0 - size, x0 + size, y0)
    result["location"] = {"lat": lat, "lon": lon, "bounds": [[s, w], [n, e]], "crs": crs}
    result["images"] = {"rgb": png64(rgb), "seg": png64(seg_rgba), "forecast": png64(ndvi_rgba(fc_img, crop))}
    return result


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def png64(arr):
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
