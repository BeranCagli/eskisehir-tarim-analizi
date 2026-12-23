// Sunumu üretir: node docs/sunum/build_sunum.js  (pptxgenjs gerekir) -> docs/Sunum.pptx
const path = require("path"), pptxgen = require("pptxgenjs");
const G = f => path.join(__dirname, "gorseller", f), F = f => path.join(__dirname, "..", "..", "figures", f);
const OUT = path.join(__dirname, "..", "Sunum.pptx");
const THEME = { name: "Tarla", headFontFace: "Calibri", bodyFontFace: "Calibri", colors: {
  dk1: "1B241E", lt1: "FFFFFF", dk2: "1F3D2B", lt2: "EEF3EE", accent1: "2F7D4F", accent2: "E0962E", accent3: "8A958D",
  accent4: "8C5310", accent5: "419BDF", accent6: "C4281B", hlink: "2F7D4F", folHlink: "1F3D2B" } };
const pres = new pptxgen(); const C = pres.SchemeColor, S = pres.ShapeType;
pres.layout = "LAYOUT_WIDE"; pres.theme = { headFontFace: "Calibri", bodyFontFace: "Calibri" };
pres.title = "Uydu görüntülerinden tarım arazisi analizi"; pres.author = "Beran Çağlı, Buğra Ayrancı";
const ph = (name, type, x, y, w, h, o) => ({ placeholder: { options: { name, type, x, y, w, h, margin: 0, ...o }, text: "" } });
pres.defineSlideMaster({ title: "Kapak", background: { color: C.text2 }, objects: [
  ph("title", "title", 0.6, 1.55, 6.6, 2.3, { fontSize: 42, bold: true, color: C.background1, valign: "top", align: "left" }),
  ph("sub", "body", 0.6, 4.0, 6.5, 0.9, { fontSize: 19, color: C.background2, valign: "top" })] });
pres.defineSlideMaster({ title: "Icerik", background: { color: C.background1 },
  slideNumber: { x: 12.35, y: 7.02, w: 0.5, h: 0.3, fontSize: 11, color: C.accent3, align: "right" }, objects: [
  ph("title", "title", 0.6, 0.4, 12.1, 0.75, { fontSize: 32, bold: true, color: C.text2, valign: "middle", align: "left" })] });

const slide = (title, notes, section) => { const s = pres.addSlide({ masterName: "Icerik", sectionTitle: section }); s.addText(title, { placeholder: "title" }); s.addNotes(notes); return s; };
const text = (s, t, x, y, w, h, o = {}) => s.addText(t, { x, y, w, h, isTextBox: true, margin: 0, fontSize: 16, color: C.text1, valign: "top", ...o });
const img = (s, p, x, y, w, h, alt, o = {}) => s.addImage({ path: p, x, y, w, h, altText: alt, ...o });
const LEG = [["Su", "419BDF"], ["Orman / ağaçlık", "397D49"], ["Mera / kıraç", "DFC35A"], ["Yerleşim", "C4281B"], ["Çıplak alan", "A59B8F"], ["Sulu tarım", "1A9850"], ["Kuru tarım", "E49635"], ["Nadas", "8C510A"]];
function legend(s, x, y, cols, cw, rh = 0.3) { LEG.forEach(([n, c], i) => { const col = i % cols, lx = x + (Array.isArray(cw) ? cw.slice(0, col).reduce((a, b) => a + b, 0) : col * cw), ly = y + Math.floor(i / cols) * rh;
  s.addShape(S.rect, { x: lx, y: ly + 0.05, w: 0.18, h: 0.18, fill: { color: c }, line: { color: c } }); text(s, n, lx + 0.26, ly, (Array.isArray(cw) ? cw[col] : cw) - 0.3, 0.28, { fontSize: 13, valign: "middle" }); }); }
// numaralı açıklama satırları
function steps(s, items, x, y, w, gap) { items.forEach(([h, b], i) => { const yy = y + i * gap;
  s.addText(String(i + 1), { shape: S.ellipse, x, y: yy, w: 0.46, h: 0.46, fill: { color: C.accent1 }, color: C.background1, bold: true, fontSize: 16, align: "center", valign: "middle", margin: 0 });
  text(s, h, x + 0.62, yy + 0.04, w - 0.62, 0.38, { bold: true, fontSize: 18, color: C.text2 }); text(s, b, x + 0.62, yy + 0.46, w - 0.62, gap - 0.55, { fontSize: 15 }); }); }
const arrow = (s, x, y, w, h, o = {}) => s.addShape(S.line, { x, y, w, h, line: { color: C.accent3, width: 2, endArrowType: "triangle" }, ...o });
const axis = { catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt", catAxisLabelFontSize: 13, catAxisLabelColor: C.text1, dataLabelFontSize: 14, dataLabelColor: C.text1,
  valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false, showValue: true, dataLabelPosition: "outEnd", valAxisMinVal: 0 };

// 1
pres.addSection({ title: "Uygulama" });
let s = pres.addSlide({ masterName: "Kapak", sectionTitle: "Uygulama" });
s.addText("Uydu görüntülerinden derin öğrenme ile tarım arazisi analizi", { placeholder: "title" });
s.addText("Eskişehir için arazi kullanımı haritası, gelecek sezon tahmini ve etkileşimli uygulama", { placeholder: "sub" });
text(s, "Intro to Deep Learning", 0.6, 0.6, 6, 0.4, { fontSize: 18, bold: true, color: C.accent2 });
text(s, [{ text: "Beran Çağlı  ·  152120231074", options: { breakLine: true } }, { text: "Buğra Ayrancı  ·  152120221055" }], 0.6, 5.85, 6, 0.85, { fontSize: 18, color: C.background1, paraSpaceAfter: 4 });
img(s, G("area_rgb.jpg"), 7.7, 0, 5.63, 3.75, "Eskişehir çevresinin 2025 yazı uydu görüntüsü"); img(s, G("area_seg.png"), 7.7, 3.75, 5.63, 3.75, "Aynı alanın modelin ürettiği arazi kullanımı haritası");
s.addNotes("Merhaba, biz Beran Çağlı ve Buğra Ayrancı. Projemiz, ücretsiz uydu görüntülerine bakıp bir arazinin ne için kullanıldığını söyleyen ve gelecek sezon ne kadar yeşil olacağını tahmin eden bir derin öğrenme uygulaması.\n\nSağ üstte Eskişehir'in 2025 yazındaki uydu görüntüsü, altta aynı alan için modelimizin çizdiği harita var. Kırmızı yerleşim, yeşil sulu tarım, turuncu kuru tarım.");

// 2
s = slide("Uygulama iki soruya cevap veriyor", "Uydu bize yalnızca bir görüntü verir. Uygulama bu görüntüden iki şey çıkarıyor.\n\nBirincisi: her 10 metrelik karede ne var? Sulu tarla mı, kuru tarla mı, nadas mı, orman mı?\n\nİkincisi: buradaki tarlalar gelecek sezon ne kadar yeşil olacak? Yeşilliği NDVI adlı bir ölçüyle ifade ediyoruz. NDVI 0'a yakınsa toprak çıplak, 1'e yakınsa bitki örtüsü yoğun demektir. Verim diye buna diyoruz; hasadın ton miktarı değil, onunla ilişkili bir gösterge.\n\nGörüntüler Eskişehir'in doğusundaki sulu ovadan.", "Uygulama");
[["ova_rgb.png", "Girdi: uydu görüntüsü", "Sentinel-2, ücretsiz. Bir piksel 10 × 10 metre."], ["ova_seg.png", "Burada ne var?", "Model her pikseli 8 arazi sınıfından birine atar."], ["ova_forecast.png", "Gelecek sezon ne kadar yeşil olacak?", "Koyu yeşil: yoğun bitki beklenen tarla. Beyaz: tarla değil."]].forEach(([f, h, b], i) => {
  const x = 0.6 + i * 4.2; img(s, G(f), x, 1.45, 3.7, 3.7, h); if (i) arrow(s, x - 0.43, 3.3, 0.36, 0);
  text(s, h, x, 5.28, 3.8, 0.38, { bold: true, fontSize: 18, color: C.text2 }); text(s, b, x, 5.68, 3.7, 0.6); });
legend(s, 0.6, 6.6, 8, [0.75, 1.75, 1.55, 1.3, 1.45, 1.4, 1.4, 1.2]);

// 3
s = slide("Alan analizi: haritada bir alan çiz, raporunu al", "CANLI DEMO 1: http://localhost:8000 açık olsun. 'Örnek: Doğu sulu ovası' düğmesine tıklayın, sonra yıl kaydırıcısını oynatın.\n\nKullanıcı haritada bir dikdörtgen çiziyor. Yaklaşık bir saniyede alanın yüzde kaçının sulu, kuru ya da nadas olduğu, 2019'dan bugüne nasıl değiştiği ve 2026 tahmini geliyor.\n\nBu örnekte 1.619 hektarın %71'i sulu tarım. 2026 tahmini 0,83; bölgedeki tarlaların %79'undan yüksek.\n\nPanelin altında Türkçe bir rapor da var. Rapordaki ürün önerileri modelden değil, yazdığımız kurallardan geliyor.", "Uygulama");
img(s, F("fig8_demo_alan_analizi.png"), 0.6, 1.4, 8.6, 5.16, "Uygulamada seçilen alanın analizi", { shadow: { type: "outer", color: "000000", opacity: 0.25, blur: 6, offset: 2, angle: 90 } });
steps(s, [["Alanı seç", "Dikdörtgen veya çokgen çiz, ya da örnek düğmesine tıkla."], ["Dağılımı gör", "Bu örnekte 1.619 hektarın %71'i sulu tarım."], ["Geleceğe bak", "2026 tahmini 0,83. Bölgedeki tarlaların %79'undan yüksek."]], 9.6, 1.5, 3.2, 1.7);
text(s, "2019–2025 için yıl yıl izlenebilir", 0.6, 6.68, 8, 0.3, { fontSize: 14 });

// 4
s = slide("Dünyada konum: herhangi bir nokta için canlı analiz", "CANLI DEMO 2: 'Dünyada konum' sekmesinde 'Konya Ovası' düğmesi anında açılır, çünkü sonucu kayıtlı. Yeni bir nokta seçerseniz yaklaşık 20 saniye sürer ve internet gerekir.\n\nSeçilen noktanın çevresindeki 5'e 5 kilometrelik alanın son üç yılı Google Earth Engine'den o anda çekiliyor ve aynı modeller çalışıyor.\n\nÖrnekte Konya var. Model burayı eğitimde hiç görmedi. Ortadaki gri alan gerçekten çıplak arazi; çevresindeki tarlaları sulu ve kuru diye ayırıyor.\n\nEğitim bölgesinden uzaklaşınca uygulama kullanıcıyı uyarıyor.", "Uygulama");
img(s, F("fig12_demo_dunyada_konum.png"), 4.13, 1.4, 8.6, 5.16, "Konya'da bir nokta için canlı analiz", { shadow: { type: "outer", color: "000000", opacity: 0.25, blur: 6, offset: 2, angle: 90 } });
steps(s, [["Noktayı seç", "Haritaya tıkla veya koordinat yaz."], ["Uydu verisi gelsin", "5 × 5 km'lik alanın son 3 yılı canlı çekilir, yaklaşık 20 saniye."], ["Uyarıyı oku", "Eğitim bölgesinden uzaksa uygulama bunu söyler."]], 0.6, 1.5, 3.2, 1.7);
text(s, "Örnek: Konya, eğitim bölgesinden 293 km uzakta", 4.13, 6.68, 8, 0.3, { fontSize: 14 });

// 5
s = slide("Görüntü yükle: ekran görüntüsü bile yeterli", "CANLI DEMO 3: 'Görüntü yükle' sekmesinde 'uydu_ekran_goruntusu_r4_c4' örneğine tıklayın. Çıkan görüntüye tıklayınca tam ekran açılıyor; sağ ok tuşuyla sınıf haritasına ve yan yana görünüme geçin.\n\nSolda sıradan bir uydu haritası ekran görüntüsü var, sağda modelin cevabı. Göl, köy ve tarlalar seçilebiliyor. Göl kıyısında ve bazı tarlalarda hatalar da görülüyor.\n\nBu yol daha az doğru, çünkü ekran görüntüsünde kızılötesi bilgi yok. Aynı nedenle buradan verim tahmini yapmıyoruz.\n\nYerden çekilmiş fotoğrafı model anlamaz. Fotoğrafta GPS varsa o konumun uydu verisini analiz ediyoruz, yoksa konum istiyoruz.", "Uygulama");
img(s, G("up_rgb.png"), 0.6, 1.4, 4.2, 4.2, "Yüklenen uydu haritası ekran görüntüsü"); img(s, G("up_seg.png"), 5.05, 1.4, 4.2, 4.2, "Modelin arazi kullanımı çıktısı");
text(s, "Yüklenen ekran görüntüsü", 0.6, 5.68, 4.2, 0.35, { bold: true, color: C.text2 }); text(s, "Modelin cevabı", 5.05, 5.68, 4.2, 0.35, { bold: true, color: C.text2 });
legend(s, 0.6, 6.25, 4, 2.15);
[["Ekran görüntüsü (JPG, PNG)", "Arazi sınıfları çıkar. Verim tahmini yapılmaz, çünkü kızılötesi bilgi yoktur."], ["Sentinel-2 dosyası (20 bant)", "Arazi sınıfları ve gelecek sezon tahmini birlikte çıkar."], ["Telefon fotoğrafı", "GPS varsa o konumun uydu verisi analiz edilir. Yoksa konum istenir."]].forEach(([h, b], i) => {
  s.addShape(S.roundRect, { x: 9.65, y: 1.4 + i * 1.75, w: 3.08, h: 1.6, rectRadius: 0.08, fill: { color: C.background2 }, line: { color: C.background2 } });
  text(s, h, 9.82, 1.5 + i * 1.75, 2.8, 0.35, { bold: true, color: C.text2 }); text(s, b, 9.82, 1.86 + i * 1.75, 2.78, 1.1, { fontSize: 15 }); });

// 6
pres.addSection({ title: "Nasıl çalışıyor" });
s = slide("Arka planda üç ayrı derin öğrenme modeli var", "Koyu yeşil kutular derin öğrenme modellerimiz. Diğerleri veri, etiket ve uygulama.\n\nModeli eğitmek için her pikselin doğru cevabı gerekiyordu; milyonlarca pikseli elle etiketlemek mümkün değil. Bu yüzden Google'ın Dynamic World haritasını aldık, 'ekin' sınıfını mevsimsel yeşilliğe göre sulu, kuru ve nadas diye kendimiz ayırdık. Buna zayıf etiket deniyor: otomatik ama kusurlu.\n\nMantığı şu: buğday ilkbaharda yeşil, yazın sarı. Mısır ve pancar yazın yeşil. Nadas ikisinde de boş.\n\nVerim modeli zayıf etiketle değil, uydunun gerçekten ölçtüğü NDVI ile eğitildi. Kodlayıcısı ise arazi modelinden aktarıldı.\n\nEğitim 2019–2023 yılları ve 38 karo ile yapıldı. 2024–2025'i yalnızca test için ayırdık.", "Nasıl çalışıyor");
const box = (x, y, w, h, t, b, dl) => { s.addShape(S.roundRect, { x, y, w, h, rectRadius: 0.08, fill: { color: dl ? C.text2 : C.background2 }, line: { color: dl ? C.text2 : C.background2 } });
  text(s, t, x + 0.18, y + 0.13, w - 0.36, 0.38, { bold: true, fontSize: 17, color: dl ? C.background1 : C.text2 }); text(s, b, x + 0.18, y + 0.54, w - 0.36, h - 0.62, { fontSize: 14, color: dl ? C.background1 : C.text1 }); };
box(0.6, 3.05, 2.6, 1.35, "Uydu verisi", "Sentinel-2, 2019–2025\n46 × 31 km Eskişehir"); box(3.75, 3.05, 2.6, 1.35, "Otomatik etiket", "Dynamic World + mevsimsel yeşillik kuralı");
box(6.9, 1.4, 3.0, 1.2, "Ekran görüntüsü modeli", "3 renk kanalı → 8 sınıf", 1); box(6.9, 3.05, 3.0, 1.2, "Arazi modeli", "22 kanal → 8 sınıf", 1); box(6.9, 4.95, 3.0, 1.35, "Verim modeli", "Son 2 yılın görüntüsü → gelecek sezon NDVI", 1);
box(10.45, 3.05, 2.28, 1.35, "Uygulama", "Harita, grafikler ve Türkçe rapor");
arrow(s, 3.25, 3.72, 0.45, 0); arrow(s, 6.4, 3.72, 0.45, 0); arrow(s, 6.4, 2.35, 0.45, 0.85, { flipV: true }); arrow(s, 9.95, 3.72, 0.45, 0); arrow(s, 9.95, 2.35, 0.45, 0.95); arrow(s, 9.95, 4.3, 0.45, 1.05, { flipV: true }); arrow(s, 7.3, 4.3, 0, 0.58); text(s, "öğrendikleri aktarılır", 7.45, 4.43, 2.5, 0.3, { fontSize: 14 });
s.addShape(S.line, { x: 1.9, y: 4.42, w: 0, h: 1.2, line: { color: C.accent3, width: 2 } }); arrow(s, 1.9, 5.62, 4.95, 0); text(s, "ölçülen NDVI ve görüntüler", 2.1, 5.29, 4.4, 0.3, { fontSize: 14 });
s.addShape(S.rect, { x: 0.6, y: 6.5, w: 0.25, h: 0.25, fill: { color: C.text2 }, line: { color: C.text2 } }); text(s, "derin öğrenme modeli (PyTorch ile kendi verimizde eğitildi)", 0.97, 6.46, 7, 0.33, { fontSize: 14, valign: "middle" });

// 7
s = slide("U-Net: önce özetle, sonra ayrıntıyı geri kazan", "Üç modelin de mimarisi U-Net. Bir fotoğrafa tek etiket vermek yerine her piksele ayrı etiket veriyor; buna anlamsal segmentasyon deniyor.\n\nSol taraf kodlayıcı: görüntüyü küçültürken 'burada tarla deseni var' gibi genel bilgiyi öğreniyor. Bunun için ResNet-34 kullandık.\n\nSağ taraf kod çözücü: haritayı tekrar tam boyuta büyütüyor.\n\nKesikli oklar atlama bağlantıları. Küçülürken kaybolan tarla sınırlarını doğrudan karşı tarafa taşıyor.\n\nResNet-34 ImageNet'te önceden eğitilmişti; buna transfer öğrenme deniyor. Az veriyle iyi sonuç almamızı sağladı. Kayıp fonksiyonu ağırlıklı cross-entropy ile Dice'ın toplamı.\n\nEğitim RTX 4060 dizüstü ekran kartında yaklaşık 55 dakika sürdü.", "Nasıl çalışıyor");
const ys = [1.6, 3.1, 4.35], hs = [1.3, 1.05, 0.8], xl = [2.2, 2.75, 3.3], xr = [6.15, 5.55, 4.95];
img(s, G("ova_rgb.png"), 0.6, 1.6, 1.3, 1.3, "Girdi görüntüsü"); img(s, G("ova_seg.png"), 7.15, 1.6, 1.3, 1.3, "Çıktı haritası");
text(s, "Girdi: 22 kanal", 0.6, 2.97, 1.6, 0.3, { fontSize: 13 }); text(s, "Çıktı: 8 sınıf", 7.15, 2.97, 1.6, 0.3, { fontSize: 13 });
ys.forEach((y, i) => { [xl[i], xr[i]].forEach((x, k) => s.addShape(S.roundRect, { x, y, w: 0.45, h: hs[i], rectRadius: 0.05, fill: { color: k ? C.accent2 : C.accent1 }, line: { color: k ? C.accent2 : C.accent1 } }));
  s.addShape(S.line, { x: xl[i] + 0.52, y: y + hs[i] / 2, w: xr[i] - xl[i] - 0.6, h: 0, line: { color: C.accent3, width: 2, dashType: "dash", endArrowType: "triangle" } }); });
s.addShape(S.roundRect, { x: 4.0, y: 5.55, w: 0.7, h: 0.5, rectRadius: 0.05, fill: { color: C.text2 }, line: { color: C.text2 } });
[[xl[0] + 0.22, 2.95, 0.55, 0.12], [xl[1] + 0.22, 4.2, 0.55, 0.12], [xl[2] + 0.22, 5.2, 0.62, 0.32]].forEach(([x, y, w, h]) => arrow(s, x, y, w, h));
[[4.68, 5.2, 0.5, 0.32], [5.2, 4.2, 0.55, 0.12], [5.8, 2.95, 0.55, 0.12]].forEach(([x, y, w, h]) => arrow(s, x, y, w, h, { flipV: true }));
arrow(s, 1.93, 2.25, 0.24, 0); arrow(s, 6.65, 2.25, 0.45, 0);
text(s, "Kodlayıcı küçültür", 0.6, 4.35, 2.4, 0.35, { bold: true, color: C.accent1 }); text(s, "Kod çözücü büyütür", 6.15, 4.35, 2.4, 0.35, { bold: true, color: C.accent4 }); text(s, "atlama bağlantısı", 3.3, 1.88, 2.4, 0.3, { fontSize: 14, align: "center" });
text(s, "24,5 milyon parametre  ·  38 eğitim karosu  ·  5 yıl  ·  yaklaşık 55 dk eğitim", 0.6, 6.5, 8.2, 0.35, { fontSize: 15, color: C.text2, bold: true });
steps(s, [["Her piksele bir etiket", "Tek fotoğrafa tek cevap değil, harita üretir."], ["Sınırlar korunur", "Atlama bağlantıları tarla kenarlarını taşır."], ["Transfer öğrenme", "Kodlayıcı (ResNet-34) ImageNet'te önceden eğitildi."]], 9.1, 1.6, 3.65, 1.6);

// 8
pres.addSection({ title: "Sonuçlar" });
s = slide("Arazi modeli, piksel tabanlı yöntemden 10 puan daha doğru", "Başarıyı otomatik etiketle değil, elle etiketlediğimiz 154 test noktasıyla ölçtük. Modelin otomatik etiketle uyumu yüksek çıkıyor ama o etiketin kendisi de hatalı.\n\nU-Net %67 doğru. Aynı etiketlerle eğitilen Random Forest %57. Fark 9,7 puan ve istatistiksel olarak anlamlı: %95 aralığı 3,2 ile 16,9 puan arasında. Random Forest piksele tek başına bakıyor, U-Net komşularını da görüyor.\n\nOtomatik etiketin kendisinden 3 puan iyiyiz ama bu fark anlamlı değil; 154 nokta bunu kanıtlamaya yetmiyor.\n\nSağdaki grafikte sınıflar var. Su, sulu tarım ve orman iyi. Mera, yerleşim ve çıplak alan zayıf; bunları elle etiketlerken biz de zorlandık.", "Sonuçlar");
text(s, "Doğruluk, 8 sınıf (%)", 0.6, 1.4, 5.5, 0.35, { bold: true, fontSize: 18, color: C.text2 });
s.addChart(pres.ChartType.bar, [{ name: "Doğruluk (%)", labels: ["Random Forest", "Otomatik etiket", "U-Net (bizim model)"], values: [57.1, 63.6, 66.9] }], { x: 0.5, y: 1.8, w: 5.6, h: 3.7, barDir: "col", barGapWidthPct: 60, chartColors: [THEME.colors.accent3, THEME.colors.accent3, THEME.colors.accent1], valAxisMaxVal: 80, dataLabelFormatCode: "0", altText: "Yöntemlerin doğruluğu", ...axis });
text(s, "Sınıf bazında başarı (F1, 1 = kusursuz)", 6.9, 1.4, 5.8, 0.35, { bold: true, fontSize: 18, color: C.text2 });
s.addChart(pres.ChartType.bar, [{ name: "F1", labels: ["Çıplak alan", "Yerleşim", "Mera / kıraç", "Kuru tarım", "Nadas", "Orman", "Sulu tarım", "Su"], values: [0.38, 0.39, 0.42, 0.70, 0.73, 0.84, 0.85, 0.87] }], { x: 6.8, y: 1.8, w: 5.9, h: 3.9, barDir: "bar", barGapWidthPct: 45, chartColors: [THEME.colors.accent2, THEME.colors.accent2, THEME.colors.accent2, ...Array(5).fill(THEME.colors.accent1)], valAxisMaxVal: 1, dataLabelFormatCode: "0.00", altText: "Sınıf bazında F1", ...axis });
text(s, "Elle etiketlenmiş 154 test noktası, 2025. U-Net için %95 güven aralığı %59–74.", 0.6, 5.85, 5.6, 0.6, { fontSize: 14 });
text(s, "Zayıf sınıfları elle ayırmak da zor: seyrek otlu mera ile çıplak arazi birbirine çok benziyor.", 6.9, 5.85, 5.8, 0.6, { fontSize: 14 });

// 9
s = slide("Verim modeli, tahmin hatasını yarıya indiriyor", "Burada soru şu: gelecek sezon hangi tarla yeşil olacak?\n\nEn basit tahmin 'geçen yıl neyse bu yıl da o'. Eskişehir'de bu kötü çalışıyor, çünkü buğday tarlaları bir yıl ekilip ertesi yıl nadasa bırakılıyor.\n\nSoldaki örnekte ilk görüntü 2024, ortadaki modelin 2025 tahmini, sağdaki 2025'te gerçekten ölçülen. Model bazı tarlaların yer değiştireceğini öngörüyor ama görüntüsü daha bulanık, yani her tarlada emin değil.\n\nModele iki yıl önceki görüntüyü de verince hata 0,133'ten 0,120'ye indi. Mantıklı, çünkü nadas iki yıllık bir döngü.\n\nİklim, toprak ve eğim verisini de denedik; sonucu iyileştirmedi.\n\nBu sayılar modelin eğitimde hiç görmediği 2024 ve 2025 yıllarından.", "Sonuçlar");
[["fc_prev.png", "2024: ölçülen"], ["fc_pred.png", "2025: modelin tahmini"], ["fc_true.png", "2025: gerçekte ölçülen"]].forEach(([f, c], i) => { img(s, G(f), 0.6 + i * 2.5, 1.85, 2.3, 2.3, c); text(s, c, 0.6 + i * 2.5, 4.22, 2.4, 0.35, { fontSize: 14, bold: true, color: C.text2 }); });
text(s, "Bir test karosu, 5 × 5 km. Koyu yeşil: yoğun bitki.", 0.6, 1.42, 7.2, 0.32, { fontSize: 14 });
text(s, "Tarlalar bir yıl ekilip ertesi yıl nadasa bırakılıyor. Bu yüzden \"geçen yılla aynı\" demek yanıltıyor. Model son iki yıla bakarak bu dönüşümün bir kısmını yakalıyor.", 0.6, 4.85, 7.2, 1.0, { fontSize: 17 });
text(s, "Tarlalar arasındaki farkın %61'ini açıklıyor (R² 0,61)", 0.6, 6.0, 7.2, 0.4, { fontSize: 18, bold: true, color: C.accent1 });
text(s, "Ortalama hata (NDVI, düşük = iyi)", 8.3, 1.4, 4.5, 0.35, { bold: true, fontSize: 18, color: C.text2 });
s.addChart(pres.ChartType.bar, [{ name: "Ortalama hata", labels: ["Geçen yılla aynı", "Model: son 1 yıl", "Model: son 2 yıl"], values: [0.233, 0.133, 0.120] }], { x: 8.2, y: 1.8, w: 4.6, h: 4.0, barDir: "col", barGapWidthPct: 60, chartColors: [THEME.colors.accent3, THEME.colors.accent3, THEME.colors.accent1], valAxisMaxVal: 0.27, dataLabelFormatCode: "0.000", altText: "Tahmin hatası karşılaştırması", ...axis });
text(s, "Eğitimde görülmeyen 2024–2025 yılları, yalnızca tarlalar", 8.3, 5.9, 4.5, 0.5, { fontSize: 14 });

// 10
s = slide("Benzer iklimde çalışıyor, farklı iklimde yanılıyor", "Son olarak: başka yerde çalışıyor mu? Eğitimde hiç kullanmadığımız iki bölgede 43'er noktayı elle etiketledik.\n\nKonya'da doğruluk %65, Eskişehir'e yakın. İklim ve tarım takvimi benzer.\n\nÇukurova'da %35'e düştü. Orada tarlalar yılda iki ürünle hem ilkbaharda hem yazın yeşil. Model Eskişehir'de bu deseni yalnızca ağaçlarda gördüğü için tarlaları orman sanıyor.\n\nNokta sayısı az, bu yüzden aralıklar geniş: Konya %51–79, Çukurova %21–49.\n\nVerimi NDVI ile ölçüyoruz; gerçek hasat verisiyle henüz karşılaştırmadık.\n\nSonraki adımlar: farklı iklimlerden eğitim verisi, aylık görüntü serisi ve hasat verisiyle doğrulama.\n\nTeşekkür ederiz, sorularınızı alabiliriz.", "Sonuçlar");
text(s, "Doğruluk, 8 sınıf (%)", 0.6, 1.4, 5.5, 0.35, { bold: true, fontSize: 18, color: C.text2 });
s.addChart(pres.ChartType.bar, [{ name: "Doğruluk (%)", labels: ["Eskişehir (eğitim bölgesi)", "Konya", "Çukurova"], values: [66.9, 65.1, 34.9] }], { x: 0.5, y: 1.8, w: 5.6, h: 4.1, barDir: "col", barGapWidthPct: 60, chartColors: [THEME.colors.accent1, THEME.colors.accent1, THEME.colors.accent2], valAxisMaxVal: 80, dataLabelFormatCode: "0", altText: "Bölgelere göre doğruluk", ...axis });
text(s, "Elle etiketli noktalar: Eskişehir 154, Konya 43, Çukurova 43", 0.6, 6.1, 5.6, 0.35, { fontSize: 14 });
[["Neden Çukurova'da yanılıyor?", "Yılda iki ürün alınan tarlalar iki mevsim de yeşil. Model bunları ağaçlık sanıyor."], ["Bilinen sınırlar", "Verimi yeşillikle ölçüyoruz, hasat miktarıyla doğrulamadık. Eğitim verisi tek bölgeden."], ["Sıradaki adımlar", "Farklı iklimlerden eğitim verisi, aylık görüntü serisi ve gerçek hasat verisiyle doğrulama."]].forEach(([h, b], i) => {
  const y = 1.4 + i * 1.7; s.addShape(S.roundRect, { x: 6.9, y, w: 5.83, h: 1.5, rectRadius: 0.08, fill: { color: C.background2 }, line: { color: C.background2 } });
  text(s, h, 7.15, y + 0.15, 5.3, 0.38, { bold: true, fontSize: 18, color: C.text2 }); text(s, b, 7.15, y + 0.57, 5.35, 0.85, { fontSize: 16 }); });

(async () => { await pres.writeFile({ fileName: OUT }); if (process.env.APPLY_THEME) await require(process.env.APPLY_THEME).applyTheme(OUT, THEME); console.log("yazıldı", OUT); })();
