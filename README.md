# Eskişehir Tarım Arazisi Analizi

Sentinel-2 uydu görüntülerinden derin öğrenme ile arazi kullanımı haritası ve gelecek sezon bitki yeşilliği (maksimum NDVI) tahmini. Sonuçlar bir web uygulamasında gösterilir.

**Intro to Deep Learning** dönem projesi · Eskişehir Osmangazi Üniversitesi, Aralık 2026
Beran Çağlı (152120231074) · Buğra Ayrancı (152120221055)

![Uygulama](figures/fig8_demo_alan_analizi.png)

- Sunum: [docs/Sunum.pptx](docs/Sunum.pptx)
- Kısa rapor: [docs/Rapor_3_sayfa.pdf](docs/Rapor_3_sayfa.pdf)
- Ayrıntılı rapor: [docs/Proje_Raporu.pdf](docs/Proje_Raporu.pdf)

## Modeller

Üçü de ResNet-34 kodlayıcılı U-Net'tir ve PyTorch ile eğitildi.

| Model | Girdi | Çıktı | Kod |
|---|---|---|---|
| Arazi modeli | 22 kanal (ilkbahar + yaz, 10'ar bant ve NDVI) | 8 arazi sınıfı | `dl/train_unet.py` |
| Verim modeli | Son iki yılın görüntüsü (44 kanal) | Gelecek sezon maksimum NDVI | `dl/train_fusion.py` |
| Ekran görüntüsü modeli | 3 renk kanalı | 8 arazi sınıfı | `dl/train_rgb.py` |

## Sonuçlar

Elle etiketlenmiş 154 test noktasında 8 sınıf doğruluğu:

| Yöntem | Doğruluk | %95 aralık |
|---|---|---|
| Random Forest | %57 | 49–65 |
| Zayıf etiketin kendisi | %64 | 56–71 |
| **U-Net** | **%67** | 59–74 |

Verim modeli, eğitimde görülmeyen 2024–2025 yıllarında tarım piksellerinde R² 0,61 ve ortalama 0,120 NDVI hata verdi ("geçen yılla aynı" varsayımının hatası 0,233). Eğitim bölgesi dışında doğruluk Konya'da %65, Çukurova'da %35.

## Klasörler

| Klasör | İçerik |
|---|---|
| `pipeline/` | Google Earth Engine'den veri indirme, zayıf etiket üretimi |
| `dl/` | Veri yükleyici, model eğitimi, değerlendirme |
| `demo/` | FastAPI + Leaflet web uygulaması |
| `tools/` | Elle etiketleme arayüzü, rapor görselleri |
| `data/` | Karo bölmesi, normalizasyon değerleri, elle etiketler |
| `runs/`, `results/` | Eğitim kayıtları ve ölçümler |
| `docs/`, `figures/` | Sunum, raporlar ve görseller |

## Kurulum ve çalıştırma

Python 3.13 ve CUDA destekli bir ekran kartıyla denendi (RTX 4060, 8 GB).

```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
pip install -r requirements.txt
```

Uydu verisi (yaklaşık 3 GB) ve eğitilmiş model ağırlıkları boyutları nedeniyle depoda yoktur; aşağıdaki adımlarla yeniden üretilir. Veri indirmek için ücretsiz bir Google Earth Engine hesabı gerekir: `earthengine authenticate` ile giriş yapıp `config.py` içindeki `GEE_PROJECT` değerini kendi projenizle değiştirin.

```bash
python -m pipeline.export_tiles
python -m pipeline.build_labels --years 2019 2020 2021 2022 2023 2024 2025
python -m dl.data --years 2019 2020 2021 2022 2023 2024 2025
python -m dl.train_unet --name unet_r34_v2
python -m dl.train_fusion --inputs image --init-from unet_r34_v2
python -m dl.train_fusion --inputs image2 --init-from unet_r34_v2 --train-years 2021 2022 2023
python -m dl.train_rgb
python -m demo.precompute
python -m demo.app
```

Uygulama http://localhost:8000 adresinde açılır.

## Veri kaynakları

Sentinel-2 (Copernicus), Dynamic World (Google), Copernicus DEM, CHIRPS, ERA5-Land ve SoilGrids; Google Earth Engine üzerinden. Harita altlığı ve `demo/samples/` içindeki ekran görüntüleri: Esri World Imagery.
