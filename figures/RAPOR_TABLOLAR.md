# Rapor için tablolar ve şekil açıklamaları

Görseller `python -m tools.make_figures` ile sonuç dosyalarından üretilir (sayılar elle yazılmaz).
Demo ekran görüntüleri (şekil 8–10) çalışan demodan alındı.

## Şekiller

| Dosya | Önerilen açıklama |
|---|---|
| `fig0_sistem.png` | **Şekil 1.** Sistem mimarisi. Google Earth Engine'den alınan Sentinel-2 ve çevresel veriler; Dynamic World + mevsimsel NDVI kuralıyla üretilen zayıf etiketler; Modül 1 (arazi kullanımı), Modül 3 (gelecek sezon verimi), RGB modeli ve demo. |
| `fig1_calisma_alani.png` | **Şekil 2.** Çalışma alanı (Eskişehir merkez, 46 × 31 km). Solda 2025 yaz Sentinel-2 kompoziti, sağda U-Net arazi kullanımı tahmini. Siyah kareler test, kesikli turuncu kareler doğrulama karoları; geri kalanı eğitim. |
| `fig2_ornek_tahminler.png` | **Şekil 3.** Test karolarından örnekler. İlkbahar ve yaz görüntüleri sulu/kuru tarım ve nadası ayırmak için birlikte kullanılır (ilkbaharda yeşil + yazda kuru = kuru tarım; yazın yeşil = sulu). U-Net zayıf etiketteki belirsiz (beyaz) bölgeleri de tamamlar. |
| `fig3_modul1_sonuclar.png` | **Şekil 4.** Modül 1 sonuçları. Solda elle etiketlenmiş 154 test noktasında doğruluk ve %95 bootstrap aralığı; sağda U-Net v2'nin sınıf bazında F1 değerleri. |
| `fig4_modul3_sonuclar.png` | **Şekil 5.** Modül 3: gelecek sezon maksimum NDVI tahmininde tarım piksellerindeki ortalama mutlak hata. "Geçen yılla aynı" tahmini, buğday–nadas dönüşümü yüzünden en kötü sonucu verir. |
| `fig5_verim_tahmini_ornek.png` | **Şekil 6.** Bir test karosunda 2024 görüntüsünden 2025 maksimum NDVI tahmini. Model, geçen yılın desenini kopyalamak yerine hangi tarlaların ekili/nadas olacağını kısmen öngörür (MAE 0.170 → 0.115). |
| `fig6_rgb_karsilastirma.png` | **Şekil 7.** Yalnızca RGB ile eğitilen modelin 22 kanallı modelle karşılaştırması. "Uydu haritası" satırı, eğitimde hiç görülmeyen Esri ekran görüntüleriyle test edilmiştir. |
| `fig7_bolge_trend.png` | **Şekil 8.** Bölge genelinde sulu tarım, kuru tarım ve nadas alanlarının 2019–2025 payları (U-Net tahmini). Kuru tarım ve nadas birbirinin tersine dalgalanıyor (ör. 2022). |
| `fig8_demo_alan_analizi.png` | **Şekil 9.** Demo: haritada seçilen alan için arazi kullanımı, gelecek sezon verim tahmini ve rapor. |
| `fig9_demo_goruntu_yukleme.png` | **Şekil 10.** Demo: uydu haritası ekran görüntüsü yükleyerek canlı segmentasyon. |
| `fig10_demo_verim_katmani.png` | **Şekil 11.** Demo: 2026 verim tahmini katmanı ve kuru tarım ağırlıklı bir alanın analizi. |

## Tablo 1. Veri

| Katman | Kaynak | Çözünürlük | Kullanım |
|---|---|---|---|
| Sentinel-2 L2A, ilkbahar (15 Nis–1 Haz) ve yaz (1 Tem–1 Eyl) medyan kompozit | `COPERNICUS/S2_SR_HARMONIZED` + Cloud Score+ | 10 m, 10 bant × 2 mevsim | Model girdisi |
| Büyüme sezonu maksimum NDVI (1 Nis–1 Eki) | Sentinel-2 | 10 m | Modül 3 hedefi |
| Arazi örtüsü | Dynamic World (sezon modu) | 10 m | Zayıf etiket |
| Yükseklik, eğim, bakı | Copernicus DEM GLO-30 | 30 m | Çevresel girdi |
| Yağış (1995–2024 ort.) | CHIRPS | ~5 km | Çevresel girdi |
| Sıcaklık (yıllık, Ocak, Temmuz) | ERA5-Land | ~9 km | Çevresel girdi |
| Kil, kum, pH, organik karbon (0–5 cm) | SoilGrids | 250 m | Çevresel girdi |

Alan: 46 × 31 km, 54 karo (512 × 512 piksel). Yıllar: 2019–2025. Karo düzeyinde bölme: 38 eğitim / 8 doğrulama / 8 test.

## Tablo 2. Modül 1: arazi kullanımı segmentasyonu

Elle etiketlenmiş 154 test noktası (2025). Noktalar sınıflara göre tabakalı seçildi; alan ağırlıklı doğruluk değildir.

| Yöntem | Doğruluk (8 sınıf) | %95 aralık | Doğruluk (6 sınıf, tarım birleşik) | mIoU (zayıf etikete göre, test 2024–25) |
|---|---|---|---|---|
| Dynamic World | – | – | 0.610 | – |
| Zayıf etiket v1 | 0.571 | 0.494–0.643 | 0.610 | – |
| Zayıf etiket v2 | 0.636 | 0.558–0.708 | 0.675 | – |
| Random Forest (piksel, v2 etiketleriyle) | 0.571 | 0.494–0.649 | 0.617 | 0.583 |
| U-Net v1 (v1 etiketleriyle) | 0.571 | 0.494–0.649 | 0.610 | 0.765* |
| **U-Net v2** | **0.669** | 0.591–0.740 | **0.708** | **0.776** |

\* U-Net v1'in mIoU'su kendi (v1) etiketlerine göredir; diğerleri v2 etiketlerine göre.

Eşleştirilmiş bootstrap farkları (U-Net v2 eksi diğeri):
- Random Forest'a göre +0.097 [+0.032, +0.169]. Aynı etiketlerle eğitildiler, fark uzamsal bağlamdan geliyor.
- U-Net v1'e göre +0.097 [+0.045, +0.149]. Aynı model, fark etiket kuralının düzeltilmesinden geliyor.
- Zayıf etiket v2'ye göre +0.032 [−0.013, +0.078]. Anlamlı değil.

## Tablo 3. Modül 3: gelecek sezon maksimum NDVI tahmini

Girdi t−1 yılı, hedef t yılı. Test karoları; "tarım" = t−1'de sulu/kuru/nadas olan pikseller.

| Girdi | 2020–23 tarım MAE | 2020–23 tarım R² | 2024–25 tarım MAE | 2024–25 tarım R² |
|---|---|---|---|---|
| Geçen yılla aynı (persistence) | 0.230 | −0.62 | 0.233 | −0.48 |
| Sadece çevresel (12 kanal) | 0.172 | 0.21 | 0.175 | 0.30 |
| **Sadece görüntü (Modül 1'den başlatılmış)** | **0.119** | **0.56** | **0.132** | **0.53** |
| Görüntü + çevresel (erken füzyon) | 0.119 | 0.54 | 0.139 | 0.39 |

## Tablo 4. Yalnızca RGB ile segmentasyon

Aynı 154 test noktası. Esri görüntüsünün çekim tarihi bilinmiyor (etiketler 2025).

| Yöntem | Doğruluk (8 sınıf) | Doğruluk (6 sınıf) | mIoU (zayıf etiket) |
|---|---|---|---|
| Sentinel-2, 22 kanal | 0.669 | 0.708 | 0.780 |
| RGB modeli, Sentinel-2 RGB | 0.513 | 0.636 | 0.561 |
| RGB modeli, Esri uydu haritası | 0.461 | 0.643 | 0.335 |
| RGB modeli, Esri + renk normalizasyonu | 0.390 | 0.584 | 0.264 |

## Kısıtlar (raporda belirtilmeli)

- Eğitim etiketleri otomatik (zayıf). Otomatik etikete göre ölçülen skorlar gerçek doğruluğu abartıyor (0.78 mIoU'ya karşı ~0.67 doğruluk). Bu yüzden asıl ölçüt elle etiketlenmiş noktalar.
- Elle etiketler tek kişiye ait. Etiketleyiciler arası tutarlılık ölçülmedi.
- Mera/kıraç, çıplak alan ve yerleşim sınıfları zayıf (F1 ≈ 0.4). Bu sınıfların görsel sınırları da belirsiz.
- Verim ölçütü olarak maksimum NDVI kullanıldı; gerçek hasat verisi yok.
- Ürün önerileri kural tabanlı. Model çıktısı değil.
