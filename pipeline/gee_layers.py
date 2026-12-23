"""Earth Engine'de indirilecek katmanları oluşturan fonksiyonlar."""
import ee

import config


def _s2_masked(region, start, end):
    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
          .filterBounds(region)
          .filterDate(start, end))
    cs = ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED")
    return (s2.linkCollection(cs, ["cs_cdf"])
            .map(lambda img: img.updateMask(img.select("cs_cdf").gte(config.CLOUD_SCORE_MIN))))


def s2_seasonal(region, year):
    """İlkbahar ve yaz median kompozitleri, int16, bant adları '<mevsim>_<bant>'."""
    images = []
    for season, (start, end) in config.SEASONS.items():
        comp = (_s2_masked(region, f"{year}-{start}", f"{year}-{end}")
                .select(config.S2_BANDS).median())
        images.append(comp.rename([f"{season}_{b}" for b in config.S2_BANDS]))
    return ee.Image.cat(images).unmask(0).toInt16()


def max_ndvi(region, year):
    """Büyüme sezonu boyunca piksel bazında maksimum NDVI (Modül 3 hedefi)."""
    start, end = config.GROWING_SEASON
    ndvi = (_s2_masked(region, f"{year}-{start}", f"{year}-{end}")
            .map(lambda img: img.normalizedDifference(["B8", "B4"]).rename("max_ndvi")))
    return ndvi.max().unmask(-1).toFloat()


def dynamic_world(region, year):
    """Büyüme sezonundaki en sık Dynamic World sınıfı (uint8)."""
    start, end = config.GROWING_SEASON
    return (ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1")
            .filterBounds(region)
            .filterDate(f"{year}-{start}", f"{year}-{end}")
            .select("label").mode()
            .rename("dw_label").unmask(255).toUint8())


def static_env():
    """Yıllara göre değişmeyen çevresel katmanlar (float32)."""
    dem = (ee.ImageCollection("COPERNICUS/DEM/GLO30_2024_1").select("DEM").mosaic()
           .setDefaultProjection("EPSG:4326", None, 30))
    terrain = ee.Terrain.products(dem).select(["DEM", "slope", "aspect"])

    # 1995-2024 ortalamaları. CHIRPS'in 5 günlük (pentad) toplamları günlük verinin
    # toplamıyla aynı sonucu verir ama ~5 kat daha az görüntü işlenir.
    precip = (ee.ImageCollection("UCSB-CHG/CHIRPS/PENTAD")
              .filterDate("1995-01-01", "2025-01-01")
              .select("precipitation").sum().divide(30).rename("precip_mm"))
    era5 = (ee.ImageCollection("ECMWF/ERA5_LAND/MONTHLY_AGGR")
            .filterDate("1995-01-01", "2025-01-01"))
    temp_mean = era5.select("temperature_2m").mean().subtract(273.15).rename("temp_mean_c")
    temp_jan = (era5.filter(ee.Filter.calendarRange(1, 1, "month"))
                .select("temperature_2m").mean().subtract(273.15).rename("temp_jan_c"))
    temp_jul = (era5.filter(ee.Filter.calendarRange(7, 7, "month"))
                .select("temperature_2m").mean().subtract(273.15).rename("temp_jul_c"))

    soil = ee.Image.cat([
        ee.Image("projects/soilgrids-isric/clay_mean").select("clay_0-5cm_mean").rename("clay"),
        ee.Image("projects/soilgrids-isric/sand_mean").select("sand_0-5cm_mean").rename("sand"),
        ee.Image("projects/soilgrids-isric/phh2o_mean").select("phh2o_0-5cm_mean").rename("ph_x10"),
        ee.Image("projects/soilgrids-isric/soc_mean").select("soc_0-5cm_mean").rename("soc"),
    ])

    return ee.Image.cat([terrain, precip, temp_mean, temp_jan, temp_jul, soil]).toFloat()
