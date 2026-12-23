"""Seçilen alan için istatistikler ve rapor metni.

Sayılar modellerden (Modül 1 segmentasyon, Modül 3 tahmin) ve çevresel katmanlardan gelir.
Uygunluk yorumu ve ürün önerileri ise şeffaf kurallardır (DL çıktısı değildir); raporda öyle belirtilir.
"""
import json

import numpy as np
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import Affine
from shapely.geometry import shape
from shapely.ops import transform as shp_transform

import config

CACHE = config.ROOT / "demo" / "cache"
CROPS = ("sulu_tarim", "kuru_tarim", "nadas")
NAMES = {"su": "Su", "orman": "Orman / ağaçlık", "mera_kirac": "Mera / kıraç", "yerlesim": "Yerleşim",
         "ciplak": "Çıplak alan", "sulu_tarim": "Sulu tarım", "kuru_tarim": "Kuru tarım", "nadas": "Nadas"}
PX_HA = config.PIXEL_SIZE ** 2 / 10_000
MAX_AREA_HA = 50_000
MIN_CROP_PX = 500  # 5 ha: bundan az tarım pikseliyle oran ve tahmin raporlanmaz


class Store:
    def __init__(self):
        self.meta = json.loads((CACHE / "meta.json").read_text())
        self.years = self.meta["years"]
        self.fyear = self.meta["forecast_year"]
        self.seg = {y: np.load(CACHE / f"seg_{y}.npy", mmap_mode="r") for y in self.years}
        self.ndvi = {y: np.load(CACHE / f"ndvi_{y}.npy", mmap_mode="r") for y in self.years}
        self.forecast = np.load(CACHE / f"forecast_{self.fyear}.npy")
        self.env = np.load(CACHE / "env.npy")
        self.transform = Affine(*self.meta["transform"])
        self.to_utm = Transformer.from_crs("EPSG:4326", config.CRS, always_xy=True).transform
        self.crop_idx = [config.CLASSES.index(c) for c in CROPS]
        last = self.seg[self.years[-1]]
        crop = np.isin(last, self.crop_idx)
        # bölge geneli tarım pikseli tahmin dağılımı (yüzdelik sıralama için)
        self.region_fc = np.sort(self.forecast[crop].astype(np.float32)[::7])

    def window_mask(self, geojson):
        geom = shp_transform(self.to_utm, shape(geojson))
        H, W = self.meta["shape"]
        inv = ~self.transform
        xs, ys = zip(*[inv * (x, y) for x, y in geom.envelope.exterior.coords])
        c0, c1 = max(int(min(xs)), 0), min(int(np.ceil(max(xs))), W)
        r0, r1 = max(int(min(ys)), 0), min(int(np.ceil(max(ys))), H)
        if c0 >= c1 or r0 >= r1:
            return None, None
        win_tf = self.transform * Affine.translation(c0, r0)
        mask = rasterize([(geom, 1)], out_shape=(r1 - r0, c1 - c0), transform=win_tf, dtype=np.uint8).astype(bool)
        return (slice(r0, r1), slice(c0, c1)), mask

    def analyze(self, geojson):
        win, mask = self.window_mask(geojson)
        if win is None or mask.sum() == 0:
            return {"error": "Seçilen alan çalışma bölgesinin (Eskişehir merkez, 43×30 km) dışında."}
        area_ha = float(mask.sum() * PX_HA)
        if area_ha > MAX_AREA_HA:
            return {"error": f"Alan çok büyük ({area_ha:,.0f} ha). En fazla {MAX_AREA_HA:,} ha seçin."}

        seg = {y: np.asarray(self.seg[y][win])[mask] for y in self.years}
        ndvi = {y: np.asarray(self.ndvi[y][win])[mask].astype(np.float32) for y in self.years}
        fc = self.forecast[win][mask].astype(np.float32)
        rows, cols = np.nonzero(mask)
        step = self.meta["env_step"]
        er, ec = (rows + win[0].start) // step, (cols + win[1].start) // step
        env = {b: float(np.nanmean(self.env[i, er, ec])) if np.isfinite(self.env[i, er, ec]).any() else None
               for i, b in enumerate(self.meta["env_bands"])}
        return summarize(seg, ndvi, fc, env, area_ha, self.fyear, self.region_fc)


def summarize(seg, ndvi, fc, env, area_ha, forecast_year, region_fc):
    """Yıl -> piksel dizileri (seg, ndvi), son yıldan yapılan tahmin (fc) ve çevre ortalamalarından
    arayüzün gösterdiği sonuç sözlüğünü ve raporu üretir. Bölge içi analiz ve canlı konum analizi ortak kullanır."""
    years = sorted(seg)
    last = years[-1]
    crop_idx = [config.CLASSES.index(c) for c in CROPS]
    n_cls = len(config.CLASSES)
    shares = {y: (np.bincount(s, minlength=n_cls) / s.size) for y, s in seg.items()}

    crop_last = np.isin(seg[last], crop_idx)
    fc_crop = fc[crop_last]
    forecast = None
    if fc_crop.size >= MIN_CROP_PX:
        m = float(fc_crop.mean())
        now = ndvi[last][crop_last & (ndvi[last] > -0.99)]
        forecast = {"mean": m, "p10": float(np.percentile(fc_crop, 10)), "p90": float(np.percentile(fc_crop, 90)),
                    "percentile": float(np.searchsorted(region_fc, m) / region_fc.size * 100),
                    "now_mean": float(now.mean()) if now.size else m}

    # buğday-nadas dönüşümü: ardışık yıllarda ekili <-> nadas geçişi yapan tarım pikselleri
    nadas = config.CLASSES.index("nadas")
    sown = [config.CLASSES.index("sulu_tarim"), config.CLASSES.index("kuru_tarim")]
    switches, crop_px = [], []
    for a, b in zip(years[:-1], years[1:]):
        both = np.isin(seg[a], crop_idx) & np.isin(seg[b], crop_idx)
        sw = both & (((seg[a] == nadas) & np.isin(seg[b], sown)) | (np.isin(seg[a], sown) & (seg[b] == nadas)))
        switches.append(sw.sum())
        crop_px.append(both.sum())
    rotation = float(sum(switches) / sum(crop_px)) if sum(crop_px) >= MIN_CROP_PX else None

    def crop_ndvi(y):
        m = np.isin(seg[y], crop_idx) & (ndvi[y] > -0.99)
        return float(ndvi[y][m].mean()) if m.any() else None

    result = {
        "area_ha": area_ha,
        "year": last,
        "forecast_year": forecast_year,
        "classes": [{"key": c, "name": NAMES[c], "color": config.CLASS_COLORS[i], "share": float(shares[last][i]),
                     "ha": float(shares[last][i] * area_ha)} for i, c in enumerate(config.CLASSES)],
        "trend": {"years": years,
                  "crop_share": [float(shares[y][crop_idx].sum()) for y in years],
                  "sulu_share": [float(shares[y][config.CLASSES.index("sulu_tarim")]) for y in years],
                  "nadas_share": [float(shares[y][nadas]) for y in years],
                  "crop_ndvi": [crop_ndvi(y) for y in years]},
        "forecast": forecast,
        "rotation": rotation,
        "env": env,
    }
    result["report"] = report(result)
    return result


def env_readable(env):
    g = lambda k, f=1: None if env.get(k) is None else env[k] / f
    return {"elev": g("DEM"), "slope": g("slope"), "precip": g("precip_mm"), "t_jan": g("temp_jan_c"),
            "t_jul": g("temp_jul_c"), "clay": g("clay", 10), "sand": g("sand", 10), "ph": g("ph_x10", 10),
            "soc": g("soc", 10)}


def report(r):
    """Kural tabanlı Türkçe rapor. Her paragraf hangi kaynağa dayandığını belli eder."""
    e = env_readable(r["env"])
    cls = {c["key"]: c for c in r["classes"]}
    crop_share = sum(cls[c]["share"] for c in CROPS)
    out = []

    top = sorted(r["classes"], key=lambda c: -c["share"])[:3]
    parts = ", ".join(f"%{c['share'] * 100:.0f} {c['name'].lower()}" for c in top if c["share"] >= 0.02)
    ha = f"{r['area_ha']:,.0f}".replace(",", ".")  # Türkçe binlik ayırıcı
    out.append(f"**Arazi kullanımı ({r['year']}, U-Net):** Seçilen {ha} hektarlık alanın {parts}. "
               f"Toplam tarım alanı %{crop_share * 100:.0f} "
               f"(sulu %{cls['sulu_tarim']['share'] * 100:.0f}, kuru %{cls['kuru_tarim']['share'] * 100:.0f}, "
               f"nadas %{cls['nadas']['share'] * 100:.0f}).")

    t = r["trend"]["crop_share"]
    delta = (t[-1] - t[0]) * 100
    trend_txt = ("Tarım alanı payında belirgin bir değişim yok" if abs(delta) < 3 else
                 f"Tarım alanı payı {abs(delta):.0f} puan {'arttı' if delta > 0 else 'azaldı'}")
    rot = r["rotation"]
    if rot is None:
        rot_txt = "Ekili–nadas dönüşümünü yorumlamak için alanda yeterli tarım arazisi yok."
    else:
        rot_txt = (f"Ardışık yıllarda tarım piksellerinin %{rot * 100:.0f}'i ekili ile nadas arasında yer değiştirdi. " +
                   ("Tarlaların önemli bir kısmı yıllar arasında ekili ↔ nadas arasında gidip geliyor; bu, "
                    "buğday-nadas münavebesinin tipik izi." if rot > 0.25 else
                    "Ekili-nadas geçişi az; tarlalar çoğunlukla her yıl ekiliyor ya da sulanıyor."))
    out.append(f"**Yıllar içinde ({r['trend']['years'][0]}–{r['year']}):** {trend_txt}. {rot_txt}")

    f = r["forecast"]
    if f:
        level = ("bölgenin en verimli tarlaları arasında" if f["percentile"] >= 75 else
                 "bölge ortalamasının üstünde" if f["percentile"] >= 60 else
                 "bölge ortalaması civarında" if f["percentile"] >= 40 else
                 "bölge ortalamasının altında" if f["percentile"] >= 25 else "bölgenin en düşük verimli tarlaları arasında")
        out.append(f"**{r['forecast_year']} verimlilik tahmini (Modül 3):** Model, {r['year'] - 1} ve {r['year']} görüntülerinden bu alandaki "
                   f"tarlaların gelecek sezon en yüksek NDVI'ını ortalama {f['mean']:.2f} olarak tahmin ediyor "
                   f"(bu yıl ölçülen: {f['now_mean']:.2f}; tarlaların %80'i {f['p10']:.2f}–{f['p90']:.2f} arasında). "
                   f"Bu değer {level} (yüzdelik {f['percentile']:.0f}). "
                   f"Modelin tipik hatası ±0.12 NDVI'dır (görülmemiş yıllarda).")
    else:
        out.append("**Verimlilik tahmini:** Seçilen alanda tarım arazisi bulunmadığı için verim tahmini yapılmadı.")

    if e["slope"] is not None:
        slope = e["slope"]
        slope_txt = ("düz, mekanizasyona çok uygun" if slope < 3 else "hafif eğimli, tarıma uygun" if slope < 8
                     else "eğimli; erozyona karşı kontur sürüm önerilir" if slope < 15
                     else "dik; tarla tarımı yerine mera veya ağaçlandırma daha uygun")
        climate = (f"Uzun yıllar yağış ortalaması {e['precip']:.0f} mm (yarı kurak); ocak {e['t_jan']:.1f} °C, "
                   f"temmuz {e['t_jul']:.1f} °C.") if e["precip"] else ""
        soil = ""
        if e["ph"]:
            ph_txt = "nötr" if e["ph"] < 7.4 else "hafif alkali" if e["ph"] < 8 else "alkali"
            texture = "ağır killi (su tutar, işlemesi zor)" if e["clay"] > 40 else "kumlu (su tutması zayıf)" if e["sand"] > 55 else "tınlı/dengeli"
            soil = (f" Toprak (SoilGrids, 0–5 cm): pH {e['ph']:.1f} ({ph_txt}), kil %{e['clay']:.0f}, kum %{e['sand']:.0f}, "
                    f"organik karbon {e['soc']:.0f} g/kg → {texture}.")
        out.append(f"**Arazi ve iklim:** Ortalama yükseklik {e['elev']:.0f} m, eğim {slope:.1f}° ({slope_txt}). {climate}{soil}")

    sulu_ratio = cls["sulu_tarim"]["share"] / crop_share if crop_share > 0 else 0
    if e["slope"] is not None and e["slope"] >= 15:
        rec = "Dik eğim nedeniyle tarla tarımı önerilmez; mera ıslahı veya ağaçlandırma düşünülebilir."
    elif crop_share < 0.1:
        rec = ("Alan ağırlıklı olarak tarım dışı. Tarıma açılması düşünülüyorsa önce toprak derinliği ve "
               "su kaynağı yerinde incelenmeli.")
    elif sulu_ratio > 0.3:
        rec = ("Sulama imkânı olan tarlalar ağırlıkta: şeker pancarı, silajlık mısır, ayçiçeği ve yonca bölge için "
               "uygun seçenekler. Kuru kısımlarda buğday/arpa sürdürülebilir.")
    else:
        rec = ("Kuru tarım ağırlıklı: kışlık buğday ve arpa ana ürünler. Nadas yerine nohut veya mercimek gibi "
               "baklagiller ekmek toprağa azot kazandırır ve nadas yılını değerlendirir.")
    out.append(f"**Öneri (kural tabanlı):** {rec}")
    out.append("_Not: Arazi kullanımı modeli elle etiketlenmiş test noktalarında %67 doğrulukta (8 sınıf). Öneriler "
               "genel agronomik kurallardır; ekim kararı için yerinde toprak analizi gerekir._")
    return out
