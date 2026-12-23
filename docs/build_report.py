"""Proje raporunu (Word) üretir.

Kullanım:
    python docs/build_report.py
Çıktı: docs/Proje_Raporu.docx
Görseller figures/ klasöründen alınır (önce: python -m tools.make_figures).
"""
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "figures"
OUT = ROOT / "docs" / "Proje_Raporu.docx"

INK = RGBColor(0x1F, 0x2A, 0x24)
MUTED = RGBColor(0x55, 0x5F, 0x58)
ACCENT = RGBColor(0x2A, 0x78, 0xD6)
FONT = "Calibri"

doc = Document()
fig_no = [0]
tab_no = [0]


# ---------------- biçim ----------------
def setup():
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    for side in ("left_margin", "right_margin"):
        setattr(sec, side, Cm(2.3))
    sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.2)

    st = doc.styles
    normal = st["Normal"]
    normal.font.name, normal.font.size = FONT, Pt(11)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.15
    for name, size, before, after in (("Title", 26, 0, 6), ("Heading 1", 17, 18, 8),
                                      ("Heading 2", 13.5, 14, 6), ("Heading 3", 11.5, 10, 4)):
        s = st[name]
        s.font.name, s.font.size, s.font.bold = FONT, Pt(size), True
        s.font.color.rgb = INK if name != "Heading 3" else ACCENT
        rfonts = s.element.rPr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            s.element.rPr.append(rfonts)
        for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rfonts.set(qn(a), FONT)
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
            if rfonts.get(qn(a)) is not None:
                del rfonts.attrib[qn(a)]
        pf = s.paragraph_format
        pf.space_before, pf.space_after, pf.keep_with_next = Pt(before), Pt(after), True
    for name in ("List Bullet", "List Number"):
        st[name].font.name, st[name].font.size = FONT, Pt(11)
        st[name].paragraph_format.space_after = Pt(3)

    # sayfa numarası
    p = sec.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    for tag, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)
    run.font.size, run.font.color.rgb = Pt(9), MUTED


def rich(p, text):
    """**kalın** ve `kod` işaretli metni paragrafa ekler."""
    import re
    for part in re.split(r"(\*\*.+?\*\*|`.+?`)", text):
        if not part:
            continue
        if part.startswith("**"):
            p.add_run(part[2:-2]).bold = True
        elif part.startswith("`"):
            r = p.add_run(part[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(10)
        else:
            p.add_run(part)
    return p


def para(text, style=None, align=None, italic=False, color=None, size=None):
    p = doc.add_paragraph(style=style)
    rich(p, text)
    if align:
        p.alignment = align
    for r in p.runs:
        if italic:
            r.italic = True
        if color:
            r.font.color.rgb = color
        if size:
            r.font.size = Pt(size)
    return p


def bullets(items, numbered=False):
    for it in items:
        rich(doc.add_paragraph(style="List Number" if numbered else "List Bullet"), it)


def h(text, level):
    doc.add_heading(text, level)


def formula(text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    r.font.name, r.font.size = "Cambria Math", Pt(11.5)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(8)


def shade(cell, hex_fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), hex_fill)
    tc_pr.append(sh)


def cell_borders(cell, color="D9D6CC", size=4):
    tc_pr = cell._tc.get_or_add_tcPr()
    b = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), str(size))
        e.set(qn("w:color"), color)
        b.append(e)
    tc_pr.append(b)


def callout(title, lines, fill="EAF2FC", edge="2A78D6"):
    t = doc.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    c = t.cell(0, 0)
    shade(c, fill)
    cell_borders(c, edge, 8)
    p = c.paragraphs[0]
    r = p.add_run(title)
    r.bold = True
    r.font.color.rgb = INK
    for line in lines:
        q = c.add_paragraph()
        q.paragraph_format.space_after = Pt(3)
        rich(q, line)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def caption(prefix, counter, text):
    counter[0] += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if prefix == "Şekil" else WD_ALIGN_PARAGRAPH.LEFT
    r = p.add_run(f"{prefix} {counter[0]}. ")
    r.bold = True
    r.font.size = Pt(9.5)
    r2 = p.add_run(text)
    r2.font.size, r2.font.color.rgb = Pt(9.5), MUTED
    p.paragraph_format.space_after = Pt(10)
    return counter[0]


def figure(name, text, width=16.2):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(FIG / name), width=Cm(width))
    return caption("Şekil", fig_no, text)


def table(header, rows, widths, text, bold_rows=(), note=None):
    n = caption("Tablo", tab_no, text)
    doc.paragraphs[-1].paragraph_format.keep_with_next = True
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for k, row in enumerate(t.rows):  # başlık her sayfada tekrar etsin, satırlar bölünmesin
        tr_pr = row._tr.get_or_add_trPr()
        tr_pr.append(OxmlElement("w:cantSplit"))
        if k == 0:
            tr_pr.append(OxmlElement("w:tblHeader"))
    for j, (txt, w) in enumerate(zip(header, widths)):
        c = t.cell(0, j)
        c.width = Cm(w)
        shade(c, "2F3B35")
        cell_borders(c, "2F3B35")
        r = c.paragraphs[0].add_run(txt)
        r.bold, r.font.size, r.font.color.rgb = True, Pt(9.5), RGBColor(0xFF, 0xFF, 0xFF)
    for i, row in enumerate(rows, 1):
        for j, (txt, w) in enumerate(zip(row, widths)):
            c = t.cell(i, j)
            c.width = Cm(w)
            cell_borders(c)
            if i % 2 == 0:
                shade(c, "F6F5F1")
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(str(txt))
            r.font.size = Pt(9.5)
            if (i - 1) in bold_rows:
                r.bold = True
            if j > 0 and len(str(txt)) < 14:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if note:
        para(note, size=9, color=MUTED)
    else:
        doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return n


def page_break():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


# ---------------- içerik ----------------
def cover():
    for _ in range(5):
        doc.add_paragraph()
    para("INTRO TO DEEP LEARNING · DÖNEM PROJESİ", color=ACCENT, size=11).runs[0].bold = True
    t = doc.add_paragraph(style="Title")
    t.add_run("Uydu Görüntülerinden Derin Öğrenme ile Tarım Arazisi Analizi")
    para("Eskişehir örneği: arazi kullanımı segmentasyonu, gelecek sezon verim tahmini ve etkileşimli demo",
         color=MUTED, size=14)
    for _ in range(9):
        doc.add_paragraph()
    for line in ("Beran Çağlı · 152120231074", "Buğra Ayrancı · 152120221055",
                 "Eskişehir Osmangazi Üniversitesi", "Aralık 2026"):
        para(line, size=12)
    page_break()


def summary():
    h("Özet", 1)
    para("Bu projede, ücretsiz Sentinel-2 uydu görüntülerinden Eskişehir merkez çevresindeki (yaklaşık 46 × 31 km) "
         "tarım arazilerini analiz eden bir derin öğrenme sistemi geliştirildi. Sistem üç evrişimli sinir ağı "
         "(CNN) modelinden ve bu modelleri kullanan web tabanlı bir demodan oluşur:")
    bullets([
        "**Modül 1 – Arazi kullanımı segmentasyonu:** U-Net (ResNet-34 kodlayıcı), her 10 m'lik pikseli 8 sınıftan "
        "birine atar: su, orman, mera/kıraç, yerleşim, çıplak alan, sulu tarım, kuru tarım ve nadas.",
        "**Modül 3 – Gelecek sezon verim tahmini:** Aynı mimarinin regresyon versiyonu, geçen yılın görüntüsüne "
        "bakarak bu yılın en yüksek bitki örtüsü değerini (maksimum NDVI) piksel piksel tahmin eder.",
        "**RGB modeli:** Yalnızca renkli (RGB) görüntüyle çalışan bir U-Net; kullanıcının yüklediği uydu haritası "
        "ekran görüntülerini analiz eder.",
    ])
    para("Eğitim etiketleri elle çizilmedi; Google Dynamic World ürününden ve mevsimsel NDVI kurallarından otomatik "
         "üretildi (zayıf etiket). Modellerin gerçek başarısını ölçmek için 262 nokta elle etiketlendi.")
    para("**Ana sonuçlar:** U-Net, elle etiketlenmiş 154 test noktasında 8 sınıfta **%66.9** doğruluğa ulaştı. "
         "Aynı etiketlerle eğitilen piksel tabanlı Random Forest'tan 9.7 puan, Google Dynamic World'den "
         "(tarım tek sınıf sayıldığında) 9.8 puan daha iyi. Verim modeli tarım alanlarında \"geçen yılla aynı olur\" "
         "tahmininin hatasını yarıya indirdi (0.233 → 0.120 NDVI, R² 0.61) ve bunu eğitimde hiç görmediği "
         "2024–2025 yıllarında başardı; en büyük kazanç girdiye iki yıl önceki görüntünün eklenmesinden geldi. "
         "Çevresel verilerin (iklim, toprak, eğim) görüntüye eklenmesi ise sonucu iyileştirmedi.")
    para("**Genelleme:** Eğitimde hiç görülmemiş Konya'da doğruluk aynı düzeyde kaldı (%65); Akdeniz tipi çift "
         "ürünlü tarımın olduğu Çukurova'da ise %35'e düştü. Demo, dünyanın herhangi bir noktası için uydu verisini "
         "canlı çekip aynı analizi yapabiliyor.")


def dl_where():
    h("Projenin derin öğrenme kısmı nerede?", 1)
    para("Projede veri toplama, etiket üretme ve web arayüzü gibi derin öğrenme dışı parçalar da var. Raporu "
         "okurken hangi kısmın derin öğrenme olduğu karışmasın diye aşağıdaki tablo hazırlandı.")
    table(["Parça", "Derin öğrenme mi?", "Ne yapıyor?", "Kod dosyası"], [
        ["Veri indirme", "Hayır", "Uydu ve çevre verisini Google Earth Engine'den karolar halinde indirir",
         "pipeline/export_tiles.py"],
        ["Zayıf etiket üretimi", "Hayır (kural)", "Dynamic World + NDVI eşikleriyle eğitim etiketi üretir",
         "pipeline/build_labels.py"],
        ["Veri yükleyici", "DL altyapısı", "Normalizasyon, rastgele kırpma, veri artırma (augmentation)",
         "dl/data.py"],
        ["Modül 1: U-Net segmentasyon", "EVET", "8 sınıflı arazi kullanımı haritası", "dl/train_unet.py"],
        ["Modül 3: U-Net regresyon", "EVET", "Gelecek sezon maksimum NDVI tahmini", "dl/train_fusion.py"],
        ["RGB U-Net", "EVET", "Fotoğraf / ekran görüntüsünden segmentasyon", "dl/train_rgb.py"],
        ["Random Forest", "Hayır (klasik ML)", "Karşılaştırma için taban çizgisi", "dl/baseline_rf.py"],
        ["Değerlendirme", "DL'nin parçası", "Metrikler, elle etiketlerle test, bootstrap", "dl/eval_manual.py"],
        ["Demo ve rapor metni", "Hayır", "Model çıktılarını haritada gösterir, kural tabanlı rapor yazar",
         "demo/"],
    ], [3.6, 2.6, 6.2, 4.0], "Projenin parçaları ve hangilerinin derin öğrenme olduğu.", bold_rows=(3, 4, 5))
    figure("fig0_sistem.png", "Sistem mimarisi. Mavi kutular derin öğrenme modelleri, gri kutular veri, etiket, "
                              "değerlendirme ve uygulama katmanlarıdır.")


def intro():
    h("1. Giriş ve problem", 1)
    para("Bir arazinin ne için kullanıldığını (ekili tarla mı, nadas mı, mera mı) ve gelecek sezon ne kadar verimli "
         "olacağını bilmek; çiftçi, belediye ve tarım müdürlükleri için önemlidir. Bunu yerinde gözlemle yapmak "
         "pahalıdır. Avrupa Uzay Ajansı'nın Sentinel-2 uyduları ise dünyanın her yerini 5 günde bir, 10 m "
         "çözünürlükte ve ücretsiz olarak görüntüler.")
    para("Sorun şu ki uydu görüntüsü tek başına \"bu tarla sulu mu, nadasta mı\" sorusuna doğrudan cevap vermez. "
         "Görüntüden bu bilgiyi çıkarmak bir **örüntü tanıma** problemidir ve derin öğrenme tam bu tür "
         "problemlerde başarılıdır. Bu projede şu sorular cevaplandı:")
    bullets([
        "Bir uydu görüntüsündeki her piksel hangi arazi kullanım sınıfına ait? (Modül 1, segmentasyon)",
        "Bu yılın görüntüsüne bakarak gelecek sezon tarlaların ne kadar yeşil/verimli olacağı tahmin edilebilir mi? "
        "(Modül 3, regresyon)",
        "İklim, toprak ve eğim gibi çevresel veriler görüntüye bir şey katar mı? (Modül 3, ablation deneyi)",
        "Sadece sıradan bir renkli fotoğrafla ne kadar başarı elde edilir? (RGB modeli)",
    ])
    para("Eskişehir seçildi çünkü bölgede hem sulu tarım (Sakarya vadisi, şeker pancarı, mısır) hem kuru tarım "
         "(buğday, arpa) hem de buğday–nadas münavebesi (bir yıl ekim, bir yıl dinlenme) birlikte görülür. "
         "Bu çeşitlilik, modelin ayırt etmesi gereken zor sınıflar üretir.")


def data_section():
    h("2. Çalışma alanı ve veri", 1)
    para("Alan, UTM 36N koordinat sisteminde 10 m piksellerden oluşan bir ızgaraya bölündü: 9 × 6 = **54 karo**, "
         "her biri 512 × 512 piksel (5.12 × 5.12 km). Tüm veriler Google Earth Engine'den bu ızgaraya hizalı "
         "olarak indirildi. Yıllar: 2019–2025 (7 yıl).")
    figure("fig1_calisma_alani.png", "Çalışma alanı. Solda 2025 yaz Sentinel-2 görüntüsü, sağda U-Net'in arazi "
                                     "kullanımı tahmini. Siyah kareler test, kesikli turuncu kareler doğrulama "
                                     "karoları; geri kalanlar eğitim karolarıdır.")
    table(["Katman", "Kaynak", "Çözünürlük", "Kullanım"], [
        ["Sentinel-2, ilkbahar (15 Nis–1 Haz) ve yaz (1 Tem–1 Eyl) medyan görüntüsü", "Copernicus / GEE",
         "10 m, 10 bant × 2 mevsim", "Model girdisi"],
        ["Bulut maskesi", "Cloud Score+", "10 m", "Bulutlu pikselleri atmak"],
        ["Büyüme sezonu maksimum NDVI (1 Nis–1 Eki)", "Sentinel-2'den hesaplandı", "10 m", "Modül 3 hedefi"],
        ["Arazi örtüsü", "Google Dynamic World", "10 m", "Zayıf etiket kaynağı"],
        ["Yükseklik, eğim, bakı", "Copernicus DEM", "30 m", "Çevresel girdi"],
        ["Yağış (1995–2024 ort.)", "CHIRPS", "~5 km", "Çevresel girdi"],
        ["Sıcaklık (yıllık, Ocak, Temmuz)", "ERA5-Land", "~9 km", "Çevresel girdi"],
        ["Kil, kum, pH, organik karbon", "SoilGrids", "250 m", "Çevresel girdi"],
    ], [6.4, 3.6, 3.2, 3.2], "Kullanılan veri katmanları.")
    h("2.1 Neden iki mevsim?", 2)
    para("Tek bir yaz görüntüsünde kuru tarım tarlası (hasat edilmiş buğday) ile nadas tarlası neredeyse aynı "
         "görünür: ikisi de sarı-kahverengidir. Fark ilkbaharda ortaya çıkar: buğday ilkbaharda yeşildir, nadas "
         "değildir. Sulu tarım (mısır, pancar) ise tam tersine yazın yeşildir. Bu yüzden modele her piksel için "
         "**hem ilkbahar hem yaz** görüntüsü verildi.")
    h("2.2 Eğitim / doğrulama / test bölmesi", 2)
    para("Karolar rastgele (sabit tohum 42) üç gruba ayrıldı: **38 eğitim, 8 doğrulama, 8 test**. Bölme piksel "
         "düzeyinde değil karo düzeyinde yapıldı. Yan yana pikseller birbirine çok benzediği için, aynı karodan "
         "pikselleri hem eğitime hem teste koymak başarıyı yapay olarak yükseltirdi (veri sızıntısı). Ayrıca "
         "zamansal bir test yapıldı: modeller 2019–2023 ile eğitildi, **2024–2025** yılları hiç görülmeden "
         "test için ayrıldı.")


def labels_section():
    h("3. Etiket problemi: zayıf etiket ve elle doğrulama", 1)
    para("Derin öğrenme modelini eğitmek için her pikselin doğru sınıfını bilen bir etiket haritası gerekir. "
         "Milyonlarca pikseli elle etiketlemek imkânsız olduğu için **zayıf etiket** (weak label) yaklaşımı "
         "kullanıldı: etiketler otomatik ve kusurlu bir kaynaktan üretildi, model bu kusurlu etiketlerle eğitildi.")
    h("3.1 Zayıf etiketin üretimi", 2)
    para("Google'ın Dynamic World ürünü her piksele \"su, ağaç, çayır, ekin, yerleşim, çıplak\" gibi bir sınıf "
         "verir ama \"ekin\" sınıfını sulu, kuru ve nadas olarak ayırmaz. Bu ayrım mevsimsel NDVI ile yapıldı. "
         "NDVI (Normalize Fark Bitki İndeksi), bitkinin yakın kızılötesi ışığı güçlü yansıtıp kırmızı ışığı "
         "soğurmasından yararlanır:")
    formula("NDVI = (NIR − Kırmızı) / (NIR + Kırmızı) = (B8 − B4) / (B8 + B4)")
    para("Değer −1 ile 1 arasındadır; yoğun yeşil bitki 0.6–0.9, toprak 0.1–0.2 civarındadır. Kurallar:")
    table(["Sınıf", "Kural (Dynamic World \"ekin\" pikselleri için)", "Yorum"], [
        ["Sulu tarım", "yaz NDVI ≥ 0.45 ve ilkbahar NDVI < 0.35", "Yazın yeşil: sulanan yaz ürünü"],
        ["Kuru tarım", "ilkbahar NDVI ≥ 0.35 ve yaz NDVI < 0.30", "İlkbaharda yeşil, yazın hasat edilmiş"],
        ["Nadas", "ilkbahar ve yaz NDVI < 0.25", "Yıl boyu boş"],
        ["Orman / ağaçlık", "ilkbahar ≥ 0.40 ve yaz ≥ 0.45 (çayır/ekin/çalı)", "İki mevsim de yeşil: ağaç, bahçe"],
        ["Belirsiz (255)", "Hiçbir kurala uymayan ekin pikseli", "Eğitimde kullanılmaz"],
    ], [3.0, 7.6, 5.8], "Zayıf etiket kuralları (v2).")
    h("3.2 Elle etiketleme ve v1 → v2 düzeltmesi", 2)
    para("Zayıf etiketin ne kadar doğru olduğunu bilmeden, modelin başarısını ona göre ölçmek yanıltıcıdır. Bu "
         "yüzden test karolarından sınıflara göre dengeli seçilmiş **262 nokta**, yapılan bir etiketleme arayüzünde "
         "ilkbahar, yaz ve yalancı renk görüntülerine bakılarak elle etiketlendi (202 genel + 60 tarım ağırlıklı "
         "nokta). Noktaların bir yarısı (geliştirme) kural tasarımında incelendi, diğer yarısına (test, 154 "
         "nokta) hiç bakılmadı ve yalnızca son değerlendirmede kullanıldı.")
    para("Geliştirme yarısı önemli bir hata ortaya çıkardı: Dynamic World ağaç sıralarını ve meyve bahçelerini "
         "\"ekin\" sayıyordu, ilk kural (v1) da bunları yazın yeşil oldukları için \"sulu tarım\" yapıyordu. Elle "
         "etiketlenen noktalarda sulu tarlaların ilkbahar NDVI'ı 0.11–0.18, ağaçlıkların ise 0.44–0.83 çıktı. "
         "Bu ayrım kurala eklendi (v2, Tablo 3'teki orman satırı) ve U-Net yeniden eğitildi. Bu düzeltme tek "
         "başına test doğruluğunu **9.7 puan** artırdı.")
    callout("Neden önemli?", [
        "Zayıf etiketlere göre ölçülen skor (mIoU 0.78) modelin gerçekte ne kadar iyi olduğunu (~%67 doğruluk) "
        "çok abartıyordu. Model, etiketteki hataları da öğrendiği için etiketle uyumlu ama gerçekle uyumsuz "
        "olabiliyor. **Bağımsız, elle yapılmış bir test seti olmadan bu fark görülemezdi.**",
    ], fill="FFF6E5", edge="EDA100")


def dl_method():
    h("4. Derin öğrenme yöntemi (ayrıntılı)", 1)
    para("Bu bölüm projenin derin öğrenme çekirdeğini anlatır. Üç modelin üçü de aynı temel mimariyi (U-Net) "
         "kullanır; farkları girdi kanalları, çıktı ve kayıp fonksiyonudur.")

    h("4.1 Problem tipi: anlamsal segmentasyon", 2)
    para("Görüntü sınıflandırmada bütün görüntüye tek bir etiket verilir (\"bu bir kedi\"). **Anlamsal "
         "segmentasyonda** ise her piksele ayrı bir etiket verilir. Bir uydu karosunda aynı anda tarla, yol, köy "
         "ve orman olduğu için problem segmentasyondur. Girdi C × H × W boyutlu bir tensör, çıktı 8 × H × W "
         "boyutlu bir tensördür: her piksel için 8 sınıfın her birine ait bir skor (logit).")
    para("Neden piksel piksel klasik bir sınıflandırıcı (ör. Random Forest) yetmez? Çünkü bir pikselin sınıfı "
         "çoğu zaman komşularına bağlıdır: tarla sınırları düzgün geometrik şekillerdir, yerleşimin dokusu "
         "tarladan farklıdır. Evrişimli ağlar bu **uzamsal bağlamı** öğrenir. Deneylerde bunun katkısı ölçüldü "
         "(Bölüm 5).")

    h("4.2 Girdi temsili: 22 kanal", 2)
    para("Normal bir fotoğrafın 3 kanalı (kırmızı, yeşil, mavi) vardır. Bu projede her piksel için 22 kanal "
         "kullanıldı:")
    bullets([
        "İlkbahar görüntüsünün 10 bandı: B2 (mavi), B3 (yeşil), B4 (kırmızı), B5–B7 (kırmızı kenar), "
        "B8 ve B8A (yakın kızılötesi), B11–B12 (kısa dalga kızılötesi).",
        "Yaz görüntüsünün aynı 10 bandı.",
        "İlkbahar NDVI ve yaz NDVI (önceden hesaplanmış 2 kanal).",
    ])
    para("Her bant, eğitim karolarından hesaplanan ortalama ve standart sapmayla normalize edildi "
         "(z-skor: x′ = (x − μ) / σ). Normalizasyon, farklı ölçekteki bantların eğitimi dengesizleştirmesini "
         "önler. Kızılötesi bantlar insan gözünün göremediği bilgiyi taşır: bitki sağlığı (B8), su içeriği "
         "(B11, B12). Bölüm 5.4'teki RGB deneyi bu bantların katkısını ölçer.")

    h("4.3 Mimari: U-Net ve ResNet-34 kodlayıcı", 2)
    para("U-Net, 2015'te biyomedikal görüntü segmentasyonu için önerilen ve uydu görüntülerinde de standart hale "
         "gelen bir mimaridir. Adını \"U\" şeklinden alır ve üç parçadan oluşur:")
    bullets([
        "**Kodlayıcı (encoder):** Görüntüyü adım adım küçültürken (512 → 256 → … → 16 piksel) kanal sayısını "
        "artırır (64 → 512). Erken katmanlar kenar ve doku gibi basit özellikleri, derin katmanlar \"tarla "
        "deseni\", \"yerleşim dokusu\" gibi soyut özellikleri öğrenir. Burada kodlayıcı olarak **ResNet-34** "
        "kullanıldı: 34 katmanlı, artık bağlantılı (residual) bir CNN.",
        "**Kod çözücü (decoder):** Küçülmüş özellik haritasını tekrar orijinal boyuta büyütür "
        "(upsampling + evrişim).",
        "**Atlama bağlantıları (skip connections):** Kodlayıcının her seviyesindeki özellik haritası, kod "
        "çözücünün aynı boyuttaki seviyesine doğrudan eklenir. Böylece küçültme sırasında kaybolan ince "
        "ayrıntılar (tarla sınırları) geri kazanılır. U-Net'i keskin sınırlı haritalar üretmekte başarılı yapan "
        "budur.",
    ])
    para("Son katman 1 × 1 evrişimdir ve her piksel için 8 sınıf skoru üretir. Tahmin edilen sınıf, en yüksek "
         "skorlu sınıftır (argmax). Model toplam **24.5 milyon** parametreye sahiptir; bunların 21.3 milyonu "
         "kodlayıcıdadır. Uygulamada `segmentation_models_pytorch` kütüphanesi ve PyTorch kullanıldı.")
    para("**Artık bağlantı (residual) neden?** Derin ağlarda gradyan geriye yayılırken küçülür ve ilk katmanlar "
         "öğrenemez. ResNet blokları girdiyi çıktıya doğrudan ekler (y = F(x) + x); gradyan bu \"kısa yoldan\" "
         "kayıpsız akar.")

    h("4.4 Transfer öğrenme", 2)
    para("Kodlayıcı rastgele değil, **ImageNet** (1.2 milyon doğal fotoğraf) üzerinde önceden eğitilmiş "
         "ağırlıklarla başlatıldı. Kenar, köşe ve doku algılayan ilk katmanlar uydu görüntülerinde de işe yarar; "
         "böylece yalnızca 38 eğitim karosuyla iyi bir model eğitilebildi. ImageNet modelinin ilk katmanı 3 kanal "
         "bekler; 22 kanallı girdi için ilk katmanın ağırlıkları RGB ağırlıklarından türetilerek genişletildi, "
         "diğer tüm katmanlar olduğu gibi aktarıldı.")
    para("Modül 3'te ikinci bir transfer yapıldı: verim modelinin kodlayıcısı ImageNet'ten değil, **Modül 1'de "
         "eğitilmiş segmentasyon modelinden** başlatıldı. Arazi kullanımını tanımayı zaten öğrenmiş bir kodlayıcı, "
         "verim tahmini için iyi bir başlangıç noktasıdır.")

    h("4.5 Kayıp fonksiyonu", 2)
    para("Segmentasyon modeli iki kaybın toplamıyla eğitildi:")
    formula("L = L_CE + L_Dice")
    para("**Ağırlıklı çapraz entropi (cross-entropy).** Her piksel için doğru sınıfın olasılığının negatif "
         "logaritması; sınıflandırmanın standart kaybı:")
    formula("L_CE = − (1/N) Σᵢ w(yᵢ) · log pᵢ(yᵢ)")
    para("Burada pᵢ(yᵢ), softmax sonrası i. pikselin doğru sınıfa ait olasılığıdır. Sınıflar dengesiz olduğu için "
         "(su piksellerin %0.1'i, kuru tarım %25'i) nadir sınıflara daha yüksek ağırlık w verildi: "
         "w_c = √(medyan frekans / f_c). Karekök, nadir sınıfları öne çıkarırken ağırlıkların aşırı büyümesini "
         "önler. Belirsiz (255) etiketli pikseller kayba hiç katılmaz (ignore_index).")
    para("**Dice kaybı.** Tahmin ile etiketin örtüşmesini doğrudan ölçer ve küçük sınıfların kaybolmasını engeller:")
    formula("L_Dice = 1 − (2 Σ p·g + ε) / (Σ p + Σ g + ε)")
    para("Verim modelinde (Modül 3) çıktı bir sınıf değil sürekli bir sayı (NDVI) olduğu için **L1 kaybı** "
         "(ortalama mutlak hata) kullanıldı: L = (1/N) Σ |ŷ − y|. L1, aykırı değerlere L2'den (kare hata) daha "
         "dayanıklıdır. Gözlemi olmayan (bulutlu) pikseller kayıptan çıkarıldı.")

    h("4.6 Eğitim ayrıntıları", 2)
    table(["Ayar", "Değer", "Açıklama"], [
        ["Optimizasyon", "AdamW", "Adam + ayrık ağırlık azaltma (weight decay 1e-4)"],
        ["Öğrenme oranı", "5e-4 (Modül 3: 3e-4)", "OneCycle: ilk %10'da ısınma, sonra kosinüsle azalma"],
        ["Batch boyutu", "16", "8 GB GPU belleğine sığacak şekilde"],
        ["Epoch", "40 (Modül 3: 25, RGB: 30)", "En iyi model doğrulama skoruna göre seçildi"],
        ["Girdi boyutu", "256 × 256 kırpma", "Her epoch'ta her karodan 16 rastgele kırpma"],
        ["Veri artırma", "90° döndürme, yatay çevirme", "Uydu görüntüsünde yön anlamsız olduğu için güvenli"],
        ["Karışık hassasiyet", "FP16 (AMP)", "Bellek ve süre tasarrufu"],
        ["Donanım", "RTX 4060 Laptop, 8 GB", "Bir epoch ≈ 80 sn, tüm eğitim ≈ 55 dk"],
        ["Model seçimi", "Doğrulama mIoU (Modül 3: MAE)", "Test seti hiçbir seçimde kullanılmadı"],
    ], [3.6, 4.4, 8.4], "Eğitim ayarları.")
    para("Bir epoch'ta 38 karo × 5 yıl × 16 kırpma = 3040 örnek görülür. Rastgele kırpma ve döndürme sayesinde "
         "model aynı görüntüyü iki kez birebir aynı şekilde görmez; bu, az veriyle aşırı öğrenmeyi (overfitting) "
         "azaltır. Segmentasyon modelinin en iyi epoch'u 22 oldu (doğrulama mIoU 0.755).")

    h("4.7 Modül 3: gelecek sezon verim tahmini", 2)
    para("Verimi doğrudan ölçen bir veri (hasat miktarı) piksel düzeyinde yoktur. Bu yüzden verimin yaygın bir "
         "uzaktan algılama göstergesi olan **büyüme sezonu maksimum NDVI'ı** hedef olarak kullanıldı.")
    para("İlk akla gelen tasarım (aynı yılın görüntüsünden aynı yılın NDVI'ını tahmin etmek) bir **veri "
         "sızıntısı** olurdu: maksimum NDVI aynı görüntünün bantlarından neredeyse doğrudan hesaplanabildiği için "
         "model hiçbir şey öğrenmeden yüksek skor alırdı. Bu yüzden görev şöyle kuruldu:")
    formula("Girdi: t−1 yılının görüntüsü (+ çevresel katmanlar)   →   Çıktı: t yılının maksimum NDVI haritası")
    para("Bu, gerçek bir tahmin problemidir ve tarımsal olarak da anlamlıdır: \"Bu tarla gelecek sezon ne kadar "
         "yeşil olacak?\". Eskişehir'deki buğday–nadas münavebesi yüzünden bu yıl yeşil olan tarla gelecek yıl "
         "büyük olasılıkla boştur. \"Geçen yılla aynı olur\" (persistence) tahmini bu yüzden tarım alanlarında "
         "ortalamayı tahmin etmekten bile kötüdür (R² = −0.5). Modelin bu dönüşümü öğrenmesi beklenir.")
    para("Mimari aynı U-Net'tir; son katman 8 sınıf yerine **1 sürekli değer** üretir. Tahminler NDVI'ın "
         "fiziksel aralığı olan [−1, 1]'e sınırlandı (bu sınır olmadan birleşik model yeni yıllarda piksellerin "
         "%1'inde −8 ile +15 gibi anlamsız değerler üretiyordu).")
    para("**Uygulamadaki tahmin:** İki yıllık model bazı sulu alanlarda daire biçimli yerel sapmalar üretiyordu. Demo bu "
         "yüzden görüntünün 8 yönü (döndürme ve ayna) için alınan tahminlerin ortancasını kullanır; bu, doğrulama "
         "hatasını da 0.1057'den 0.1037'ye indirdi. Tablolardaki test sonuçları tek yönlü tahminle ölçülmüştür.")
    para("**Ablation deneyi:** Çevresel verinin katkısını ölçmek için aynı model üç farklı girdiyle eğitildi:")
    bullets([
        "Sadece çevresel veri (12 kanal: yükseklik, eğim, bakı, yağış, 3 sıcaklık, 4 toprak özelliği, eksik toprak "
        "maskesi)",
        "Sadece görüntü (22 kanal, kodlayıcı Modül 1'den)",
        "Görüntü + çevresel (34 kanal, erken füzyon: kanallar girişte birleştirildi)",
        "Görüntü t−1 + t−2 (44 kanal): geçen yılın ve iki yıl önceki yılın görüntüleri birlikte. Buğday–nadas "
        "münavebesi iki yıllık bir döngü olduğu için eklendi; son modelde kullanılan girdi budur.",
    ])

    h("4.8 RGB modeli: fotoğraftan analiz", 2)
    para("Kullanıcının elinde çoğu zaman 20 bantlı uydu verisi değil, bir harita uygulamasından alınmış renkli "
         "ekran görüntüsü olur. Bunun için Sentinel-2'nin yalnızca kırmızı, yeşil, mavi bantlarıyla ayrı bir U-Net "
         "eğitildi. Ekran görüntüleri farklı kaynaklardan gelip farklı renk ve sıkıştırma özelliklerine sahip "
         "olacağı için eğitimde güçlü veri artırma uygulandı:")
    bullets([
        "Parlaklık, kontrast, gamma ve kanal bazında renk değişimi; doygunluk değişimi",
        "JPEG sıkıştırma (kalite 35–95) ve bulanıklaştırma",
        "Ölçek değişimi (0.7×–1.4×): kullanıcının verdiği ölçek tam doğru olmayabilir",
        "Rastgele mevsim (ilkbahar ya da yaz): yüklenen görüntünün mevsimi bilinmez",
    ])
    para("Bu model ImageNet ağırlıklarıyla başlatıldı (3 kanal olduğu için ilk katman olduğu gibi kullanılabildi). "
         "Demo, yüklenen görüntüyü kullanıcının girdiği genişliğe göre 10 m/piksele ölçekleyip bu modele verir.")


def results():
    h("5. Deneyler ve sonuçlar", 1)
    h("5.1 Değerlendirme ölçütleri", 2)
    bullets([
        "**Doğruluk (accuracy):** Doğru sınıflanan test noktalarının oranı.",
        "**IoU (Intersection over Union):** Bir sınıf için tahmin ile gerçeğin kesişim alanı / birleşim alanı. "
        "**mIoU** tüm sınıfların ortalamasıdır; segmentasyonun standart ölçütüdür.",
        "**F1:** Kesinlik (precision) ve duyarlılığın (recall) harmonik ortalaması; sınıf bazında başarıyı gösterir.",
        "**MAE ve R²:** Regresyon için ortalama mutlak hata ve açıklanan varyans oranı.",
        "**Bootstrap güven aralığı:** 154 noktadan 2000 kez yeniden örnekleme yapılarak doğruluğun %95 aralığı ve "
        "iki yöntem arasındaki farkın anlamlı olup olmadığı hesaplandı (eşleştirilmiş: her tekrarda iki yönteme "
        "aynı noktalar verilir).",
    ])
    h("5.2 Modül 1: arazi kullanımı", 2)
    table(["Yöntem", "Doğruluk (8 sınıf)", "%95 aralık", "Doğruluk (6 sınıf)"], [
        ["Google Dynamic World", "–", "–", "0.610"],
        ["Zayıf etiket v1", "0.571", "0.494–0.643", "0.610"],
        ["Zayıf etiket v2", "0.636", "0.558–0.708", "0.675"],
        ["Random Forest (piksel)", "0.571", "0.494–0.649", "0.617"],
        ["U-Net v1 (v1 etiketleri)", "0.571", "0.494–0.649", "0.610"],
        ["U-Net v2", "0.669", "0.591–0.740", "0.708"],
    ], [5.6, 3.6, 3.6, 3.6], "Elle etiketlenmiş 154 test noktasında sonuçlar (2025). 6 sınıf: sulu/kuru/nadas tek "
                             "\"tarım\" sınıfı sayılır; Dynamic World ile adil karşılaştırma içindir.",
          bold_rows=(5,))
    figure("fig3_modul1_sonuclar.png", "Solda yöntemlerin doğruluğu ve %95 bootstrap aralıkları; sağda U-Net v2'nin "
                                       "sınıf bazında F1 değerleri.")
    para("**Yorumlar:**")
    bullets([
        "**Uzamsal bağlamın katkısı:** Aynı (v2) etiketlerle eğitilen U-Net, piksel piksel çalışan Random "
        "Forest'tan **+9.7 puan** daha iyi (fark aralığı +3.2…+16.9, sıfırı içermiyor → anlamlı). Fark yalnızca "
        "CNN'in komşu pikselleri kullanmasından geliyor.",
        "**Etiket kalitesinin katkısı:** Aynı mimari, düzeltilmiş etiketlerle **+9.7 puan** daha iyi (U-Net v1 → v2, "
        "aralık +4.5…+14.9). Derin öğrenmede veri/etiket kalitesi en az mimari kadar önemli.",
        "**Model, eğitildiği etiketten iyi mi?** U-Net v2, kendi eğitim etiketinden 3.2 puan iyi ama aralık sıfırı "
        "içeriyor (−1.3…+7.8): bir eğilim var, 154 noktayla kanıtlanamıyor. Olası açıklama: model gürültülü "
        "etiketlerin çoğunluk desenini öğrenip tekil hataları düzeltiyor.",
        "**Güçlü ve zayıf sınıflar:** Su (F1 0.87), sulu tarım (0.85) ve orman (0.84) iyi; mera/kıraç, yerleşim ve "
        "çıplak alan zayıf (~0.4). Bu üç sınıfın görsel sınırları elle etiketlerken de belirsizdi (seyrek bitkili "
        "mera ile çıplak arazi, köy ile çevresi).",
        "Zayıf etikete göre ölçülen mIoU 0.78 iken gerçek doğruluk 0.67: otomatik etikete göre ölçmek başarıyı "
        "abartıyor.",
    ])
    figure("fig2_ornek_tahminler.png", "Test karolarından üç örnek. İlkbahar ve yaz görüntüleri birlikte "
                                       "kullanılarak sulu/kuru tarım ve nadas ayrılır. Zayıf etikette beyaz alanlar "
                                       "belirsiz piksellerdir; U-Net bu alanları da tamamlar.")
    para("Zamansal genelleme: modelin zayıf etikete göre mIoU'su eğitim yıllarındaki test karolarında 0.786, hiç "
         "görmediği 2024–2025 yıllarında 0.776. Yani model yeni yıllara neredeyse kayıpsız genelleniyor.")

    h("5.3 Modül 3: verim tahmini", 2)
    table(["Girdi", "Eğitim yılları (t)", "2024–25 MAE", "2024–25 R²"], [
        ["Geçen yılla aynı (persistence)", "–", "0.233", "−0.48"],
        ["Sadece çevresel", "2020–23", "0.175", "0.30"],
        ["Sadece görüntü (t−1)", "2020–23", "0.132", "0.53"],
        ["Görüntü (t−1) + çevresel", "2020–23", "0.139", "0.39"],
        ["Sadece görüntü (t−1)", "2021–23", "0.133", "0.52"],
        ["Görüntü t−1 + t−2", "2021–23", "0.120", "0.61"],
    ], [6.4, 3.4, 3.3, 3.3], "Tarım piksellerinde gelecek sezon maksimum NDVI tahmini (test karoları, hiç görülmemiş "
                             "2024–2025 yılları).", bold_rows=(5,),
          note="t−2 görüntüsü 2019'dan başladığı için iki yıllık model 2021–23 hedef yıllarıyla eğitildi. Adil "
               "karşılaştırma için tek yıllık model de aynı yıllarla yeniden eğitildi (5. satır). Aynı yıllarda "
               "2021–23 test karolarında da fark benzer: MAE 0.121 → 0.102, R² 0.53 → 0.65.")
    figure("fig4_modul3_sonuclar.png", "Hiç görülmemiş 2024–2025 yıllarında tarım piksellerinde hata ve R². "
                                       "Mavi: seçilen model (t−1 + t−2 görüntüsü).")
    bullets([
        "Görüntü modeli, \"geçen yılla aynı\" tahmininin hatasını **yarıya** indiriyor (0.233 → 0.132). Model, "
        "ekili–nadas dönüşümünü öğrenmiş.",
        "**İki yıl önceki görüntüyü eklemek** sonucu belirgin biçimde iyileştiriyor: R² 0.52 → **0.61**, MAE "
        "0.133 → **0.120**. Buğday–nadas münavebesi iki yıllık bir döngü olduğu için iki yıl önce ekili olan tarlanın "
        "bu yıl ne olacağı daha iyi tahmin ediliyor. Demo bu modeli kullanıyor.",
        "Çevresel veri tek başına persistence'tan iyi (yağış ve eğim genel verimlilik düzeyini taşıyor) ama "
        "görüntünün üstüne **bir şey katmıyor**; gelecek yıllarda birleşik model daha kötü (R² 0.53 → 0.39).",
        "Olası neden: çevresel katmanlar yıldan yıla değişmiyor ve yalnızca 38 eğitim karosu var. Model, "
        "\"bu konumda NDVI şu kadardır\" şeklinde konum ezberine kayıyor ve yeni yıllara genellenemiyor. Bu bir "
        "negatif sonuçtur ve raporlanması bilimsel olarak değerlidir.",
        "Yıldan yıla değişen bir iklim bilgisi olarak **kış yağışı** (Ekim–Mart, CHIRPS) de incelendi ama eklenmedi: "
        "yıllar arası fark küçük (189–270 mm), bölgenin ortalama NDVI'ıyla tutarlı bir ilişkisi yok (en kurak "
        "kışlardan 2023 en yeşil yıl oldu) ve yalnızca 3 eğitim yılıyla böyle bir yıl düzeyi etkinin öğrenilmesi "
        "mümkün değil.",
    ])
    figure("fig5_verim_tahmini_ornek.png", "Bir test karosunda 2023–2024 görüntülerinden 2025 tahmini. Persistence "
                                           "geçen yılın desenini aynen kopyalar; model hangi tarlaların "
                                           "değişeceğini kısmen öngörür (MAE 0.170 → 0.109).", width=16.5)

    h("5.4 Sadece RGB ile ne kaybediliyor?", 2)
    figure("fig6_rgb_karsilastirma.png", "RGB modelinin 22 kanallı modelle karşılaştırması. \"Uydu haritası\": "
                                         "eğitimde hiç görülmeyen Esri ekran görüntüleriyle test.", width=14.5)
    bullets([
        "Kızılötesi bantları çıkarmak 8 sınıfta **16 puan** kaybettiriyor (0.67 → 0.51). En çok su, kuru tarım ve "
        "nadas etkileniyor. Bu, multispektral verinin değerini sayısal olarak gösteriyor.",
        "Hiç görülmemiş kaynaktan gelen ekran görüntülerinde, tarım tek sınıf sayıldığında doğruluk 0.64; bu "
        "Google'ın kendi Sentinel-2 ürünü Dynamic World'den (0.61) düşük değil.",
        "Renkleri eğitim dağılımına eşleyen basit bir normalizasyon beklenenin tersine sonucu kötüleştirdi "
        "(0.46 → 0.39); demoda kapalı.",
    ])
    h("5.5 Bölge geneli eğilim", 2)
    figure("fig7_bolge_trend.png", "Bölge genelinde tarım alt sınıflarının 2019–2025 payları (U-Net tahmini). "
                                   "Kuru tarım ve nadas birbirinin tersine dalgalanıyor.", width=13.5)
    para("Kuru tarım payının düştüğü 2022'de nadas payı yükseliyor. Bu, münavebe ve yağış koşullarıyla uyumlu bir "
         "desen. Bu grafik doğrudan model çıktılarından üretildi; ayrıca doğrulanmadığı için kesin bir yorum "
         "değil, örnek bir uygulama olarak sunulmuştur.")

    h("5.6 Eğitim bölgesi dışında genelleme", 2)
    para("Modelin yalnızca Eskişehir'i ezberleyip ezberlemediğini görmek için hiç eğitimde kullanılmamış iki bölgede "
         "test yapıldı. Her bölgede 3 karo (5 × 5 km) Google Earth Engine'den canlı çekildi; noktalar modelimizden "
         "bağımsız olsun diye Dynamic World sınıflarına göre tabakalı seçildi ve elle etiketlendi (toplam 93 nokta).")
    table(["Bölge", "Nokta", "U-Net 8 sınıf", "%95 aralık", "U-Net 6 sınıf", "Dynamic World 6 sınıf"], [
        ["Eskişehir (eğitim bölgesi)", "154", "0.67", "0.59–0.74", "0.71", "0.61"],
        ["Konya (benzer iklim)", "43", "0.65", "0.51–0.79", "0.70", "0.77"],
        ["Çukurova (Akdeniz, çift ürün)", "43", "0.35", "0.21–0.49", "0.37", "0.44"],
    ], [4.6, 1.5, 2.4, 2.6, 2.4, 2.9], "Eğitim bölgesi dışında elle etiketli noktalarda doğruluk (2025).",
          note="Çukurova'da 7 nokta \"belirsiz\" işaretlendi (çoğu sera; sınıf şemasında sera yok).")
    figure("fig11_genelleme.png", "Eğitim bölgesi dışında genelleme. Hata çubukları %95 bootstrap aralığıdır.",
           width=13.5)
    bullets([
        "**Benzer iklimde (Konya) doğruluk düşmüyor:** 0.65, Eskişehir'deki 0.67 ile aynı düzeyde. Model bölgeyi "
        "ezberlememiş, Orta Anadolu tarımının genel desenini öğrenmiş.",
        "**Farklı tarım takviminde (Çukurova) model çöküyor:** 0.35. İki mevsim de yeşil olan sulu tarlalar (yılda iki "
        "ürün) \"orman\" sanılıyor; çünkü Eskişehir'de bu desen yalnızca ağaçlıklarda görülüyor. Seyrek narenciye "
        "bahçeleri ise nadas ya da mera sanılıyor. Google'ın Dynamic World ürünü de burada zayıf (0.44).",
        "Sonuç: tek bölgede eğitilen bir model, sınıfları tanımlayan kuralların (mevsim takvimi) aynı olduğu yerlere "
        "taşınabiliyor. Farklı iklim kuşakları için o bölgelerden eğitim verisi gerekir.",
    ])


def demo_section():
    h("6. Demo uygulaması", 1)
    para("Modeller, tarayıcıda çalışan bir web uygulamasıyla kullanılabilir hale getirildi (FastAPI arka uç, "
         "Leaflet harita). Bütün alanın 7 yıllık tahminleri önceden hesaplandığı için alan analizi yaklaşık 1 "
         "saniyede biter; yüklenen görüntüler ise canlı olarak modelden geçirilir.")
    figure("fig8_demo_alan_analizi.png", "Alan analizi: haritada seçilen alanın arazi kullanımı, 2026 verim "
                                         "tahmini ve otomatik rapor.")
    bullets([
        "**Alan analizi:** Haritada dikdörtgen ya da çokgen çizilir. Sonuç: sınıf dağılımı (hektar), 2019–2025 "
        "tarım trendi, ekili–nadas dönüşüm oranı, 2026 verim tahmini ve bölgedeki yüzdelik sırası, yükseklik, "
        "eğim, iklim ve toprak bilgisi, Türkçe rapor.",
        "**Harita katmanları:** Yıl kaydırıcılı arazi kullanımı, 2026 verim tahmini, 2025 ölçülen NDVI.",
        "**Dünyada konum:** Haritada dünyanın herhangi bir noktası seçilir ya da koordinat girilir. O noktanın "
        "çevresindeki 5 × 5 km için son 3 yılın Sentinel-2 görüntüleri Google Earth Engine'den canlı çekilir "
        "(~20 sn) ve aynı modeller çalıştırılır. Eğitim bölgesinden uzak noktalarda kullanıcı uyarılır.",
        "**Görüntü yükleme:** 20 bantlı Sentinel-2 dosyası (segmentasyon + verim tahmini) ya da sıradan JPG/PNG "
        "ekran görüntüsü (RGB modeli ile segmentasyon). Telefon fotoğrafında GPS bilgisi varsa fotoğrafın "
        "pikselleri yerine o konumun uydu verisi analiz edilir; GPS'siz kamera fotoğrafı (yerden çekilmiş) "
        "modele verilmez, kullanıcıdan konum istenir.",
    ])
    figure("fig12_demo_dunyada_konum.png", "Dünyada konum: eğitim bölgesinin 293 km dışındaki Konya'da bir nokta için "
                                           "canlı çekilen uydu verisiyle analiz. Model tarlaları ve tuzlu çıplak "
                                           "araziyi ayırıyor; kullanıcı eğitim bölgesinin dışında olduğu konusunda "
                                           "uyarılıyor.")
    figure("fig9_demo_goruntu_yukleme.png", "Görüntü yükleme: bir uydu haritası ekran görüntüsü üzerinde canlı "
                                            "segmentasyon.")
    para("Rapordaki sayılar modellerden gelir; ürün önerileri (\"sulama imkânı olan tarlalarda şeker pancarı, "
         "mısır\" gibi) ise genel agronomik kurallardır ve uygulamada da açıkça \"kural tabanlı\" olarak "
         "işaretlenmiştir.")


def limits():
    h("7. Kısıtlar", 1)
    bullets([
        "Eğitim etiketleri otomatik ve kusurludur; model bu kusurların bir kısmını öğrenmiş olabilir.",
        "Elle etiketler tek kişi tarafından yapıldı; etiketleyiciler arası tutarlılık ölçülmedi. 154 test noktası "
        "küçük bir örneklemdir, bu yüzden tüm sonuçlar güven aralıklarıyla verildi.",
        "Test noktaları sınıflara göre dengeli seçildi; bulunan doğruluk alan ağırlıklı doğruluk değildir.",
        "Verim için maksimum NDVI kullanıldı; gerçek hasat verisiyle doğrulanmadı.",
        "Eğitim verisi tek bir bölgeden (Eskişehir). Benzer iklimde (Konya) çalışıyor, Akdeniz tipi çift ürünlü "
        "tarımda (Çukurova) çalışmıyor; sınıf şemasında sera yok.",
        "RGB modelinin test edildiği ekran görüntülerinin çekim tarihi bilinmiyor; tarım alt sınıfları yıldan yıla "
        "değiştiği için 8 sınıflı sonuç kötümser olabilir.",
    ])
    h("8. Gelecek çalışmalar", 1)
    bullets([
        "Yıl içindeki tüm gözlemleri kullanan zaman serisi modelleri (LSTM, Temporal CNN, Transformer) ile ürün tipi "
        "tahmini (planlanan Modül 2).",
        "Uzaktan algılama temel modellerinin (ör. Prithvi-EO) U-Net ile karşılaştırılması.",
        "Çevresel verinin geç füzyonla (ayrı bir dal) eklenmesi; konum ezberini önlemek için daha fazla bölge.",
        "TÜİK veya il tarım müdürlüğü hasat verileriyle verim modelinin doğrulanması.",
    ])
    h("9. Sonuç", 1)
    para("Ücretsiz uydu verisi ve tek bir dizüstü bilgisayar GPU'su ile, bir ilin tarım arazilerini 10 m "
         "çözünürlükte haritalayan ve gelecek sezon verimini tahmin eden bir derin öğrenme sistemi kuruldu. "
         "Deneyler dört şeyi gösterdi: (1) U-Net'in uzamsal bağlamı kullanması piksel tabanlı yönteme göre anlamlı "
         "bir iyileşme sağlıyor; (2) etiket kalitesi, mimari kadar belirleyici ve otomatik etikete göre ölçülen "
         "başarı bağımsız bir test olmadan yanıltıcı; (3) son iki yılın görüntüsü gelecek sezonun bitki örtüsünü "
         "tahmin etmekte güçlü bir sinyal (R² 0.61), statik çevresel veri ise bu ölçekte ek katkı sağlamıyor; "
         "(4) model benzer iklimdeki yeni bir bölgeye (Konya) taşınabiliyor, farklı tarım takvimine (Çukurova) "
         "taşınamıyor.")


def appendix():
    page_break()
    h("Ek A. Terimler sözlüğü", 1)
    terms = [
        ("CNN (evrişimli sinir ağı)", "Görüntü üzerinde küçük filtreler kaydırarak (evrişim) özellik çıkaran sinir ağı."),
        ("Segmentasyon", "Görüntünün her pikseline bir sınıf atama."),
        ("U-Net", "Kodlayıcı + kod çözücü + atlama bağlantılarından oluşan segmentasyon mimarisi."),
        ("Kodlayıcı / kod çözücü", "Görüntüyü küçülterek özellik çıkaran / tekrar büyüterek harita üreten kısımlar."),
        ("ResNet-34", "34 katmanlı, artık bağlantılı CNN; burada U-Net'in kodlayıcısı."),
        ("Transfer öğrenme", "Başka bir veride önceden eğitilmiş ağırlıklarla başlamak."),
        ("Logit / softmax", "Sınıf skorları / bu skorları olasılığa çeviren fonksiyon."),
        ("Epoch", "Eğitim verisinin bir kez baştan sona geçilmesi."),
        ("Batch", "Ağırlıklar güncellenmeden önce birlikte işlenen örnek grubu."),
        ("Overfitting", "Modelin eğitim verisini ezberleyip yeni veride kötüleşmesi."),
        ("Veri artırma", "Eğitim görüntülerini döndürme, çevirme vb. ile çeşitlendirme."),
        ("Zayıf etiket", "Otomatik ve kusurlu kaynaktan üretilen eğitim etiketi."),
        ("Ablation", "Bir bileşeni çıkarıp/ekleyip katkısını ölçen deney."),
        ("Veri sızıntısı", "Test bilgisinin eğitime dolaylı yoldan karışması; başarıyı yapay olarak yükseltir."),
        ("NDVI", "Bitki örtüsü indeksi, (NIR − Kırmızı) / (NIR + Kırmızı)."),
        ("Persistence", "\"Geçen yılla aynı olur\" diyen basit taban çizgisi tahmini."),
        ("mIoU", "Sınıf bazında kesişim/birleşim oranlarının ortalaması."),
        ("Bootstrap", "Örneklemden tekrar tekrar yeniden örnekleme ile belirsizlik hesaplama."),
    ]
    table(["Terim", "Anlamı"], [list(t) for t in terms], [4.6, 11.8], "Raporda geçen terimler.")

    h("Ek B. Sunumda anlatım için kısa rehber", 1)
    para("Hocanın sorabileceği sorular ve kısa cevapları:")
    qa = [
        ("Projenin derin öğrenme kısmı nedir?",
         "Üç U-Net modeli: arazi kullanımı segmentasyonu (8 sınıf), gelecek sezon NDVI regresyonu ve RGB "
         "segmentasyonu. Hepsi PyTorch ile kendi verimizde eğitildi."),
        ("Neden U-Net?",
         "Piksel düzeyinde çıktı gerekiyor; atlama bağlantıları tarla sınırlarını keskin tutuyor; az veriyle "
         "transfer öğrenmeyle iyi çalışıyor."),
        ("Etiketleri nereden buldun?",
         "Dynamic World + mevsimsel NDVI kuralları ile otomatik ürettim; 262 noktayı elle etiketleyerek doğruladım."),
        ("Model gerçekten öğreniyor mu, yoksa etiketi mi kopyalıyor?",
         "Elle etiketlerde model, aynı etiketlerle eğitilen Random Forest'tan anlamlı biçimde iyi; zayıf etiketten "
         "de biraz iyi (anlamlı değil)."),
        ("Verim tahmininde neden aynı yılın görüntüsünü kullanmadın?",
         "Maksimum NDVI aynı görüntüden hesaplanabildiği için sızıntı olurdu; t−1 → t gerçek bir tahmin problemi."),
        ("Çevresel veri neden işe yaramadı?",
         "Yıldan yıla değişmiyor ve 38 karo var; model konum ezberine kayıyor. Gelecek yıllarda bu yüzden kötüleşiyor."),
        ("Başarı yeterli mi?",
         "8 sınıfta %67, tarım tek sınıf sayıldığında %71; Google Dynamic World'ün %61'inden iyi. Zayıf sınıflar "
         "(mera, çıplak, yerleşim) belirsiz sınıflar."),
        ("Başka bir yerde çalışır mı?",
         "Demo dünyanın her yerinden uydu verisini canlı çekebiliyor. Elle test ettim: Konya'da %65 (Eskişehir'le "
         "aynı), Çukurova'da %35. Farklı tarım takvimi olan bölgeler için o bölgelerden eğitim verisi gerekir."),
        ("Bir tarla fotoğrafından verimi ölçebiliyor mu?",
         "Yerden çekilmiş fotoğraftan hayır; verim için kızılötesi bant ve zaman içindeki uydu verisi gerekiyor. "
         "Fotoğrafta GPS varsa sistem o konumun uydu verisini çekip analiz ediyor."),
    ]
    for q, a in qa:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.keep_with_next = True
        r = p.add_run("S: " + q)
        r.bold = True
        para("C: " + a).paragraph_format.left_indent = Cm(0.6)

    h("Ek C. Kodun çalıştırılması", 1)
    steps = [
        "`python -m pipeline.export_tiles --years 2019 … 2025` · Google Earth Engine'den veri indirme",
        "`python -m pipeline.build_labels --years …` · Zayıf etiketlerin üretimi",
        "`python -m dl.train_unet --name unet_r34_v2` · Modül 1 eğitimi",
        "`python -m dl.train_fusion --inputs image2 --init-from unet_r34_v2 --train-years 2021 2022 2023` · "
        "Modül 3 eğitimi (t−1 + t−2)",
        "`python -m dl.train_rgb` · RGB modeli eğitimi",
        "`python -m dl.eval_manual --half test …` · Elle etiketlerle değerlendirme",
        "`python -m tools.make_remote_points` ve `python -m dl.eval_remote` · Konya/Çukurova genelleme testi",
        "`python -m demo.precompute` ve `python -m demo.app` · Demo (http://localhost:8000)",
    ]
    bullets(steps, numbered=True)


def main():
    setup()
    cover()
    summary()
    dl_where()
    intro()
    data_section()
    labels_section()
    page_break()
    dl_method()
    page_break()
    results()
    demo_section()
    limits()
    appendix()
    OUT.parent.mkdir(exist_ok=True)
    doc.save(OUT)
    print("yazıldı:", OUT)


if __name__ == "__main__":
    main()
