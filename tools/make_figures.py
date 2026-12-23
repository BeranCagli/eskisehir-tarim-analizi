"""Rapor ve sunum görselleri. Tüm sayılar sonuç dosyalarından okunur (elle yazılmaz).

Kullanım:
    python -m tools.make_figures
Çıktı: figures/*.png (200 dpi)
"""
import json
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from matplotlib.colors import ListedColormap
from matplotlib.patches import FancyBboxPatch, Patch

import config
from demo.analysis import NAMES
from dl.data import Normalizer, paths, read
from dl.train_fusion import build_model as build_fusion
from dl.train_fusion import predict_tta
from dl.train_rgb import s2_to_rgb8
from dl.train_unet import RUNS_DIR

OUT = config.ROOT / "figures"
CACHE = config.ROOT / "demo" / "cache"
RESULTS = config.ROOT / "results"

# Görsel dil: tek vurgu rengi (bizim yöntem), diğerleri gri; metin koyu/ikincil gri
ACCENT, ACCENT2, ACCENT3 = "#2a78d6", "#eb6834", "#1baf7a"
MUTED, INK, INK2, GRID = "#b8b6ae", "#0b0b0b", "#52514e", "#e4e2dc"
CLASS_CMAP = ListedColormap(config.CLASS_COLORS)
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": INK2,
    "axes.edgecolor": GRID, "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
    "axes.spines.right": False, "axes.titleweight": "bold", "axes.titlesize": 11, "axes.titlelocation": "left",
    "figure.facecolor": "white", "savefig.facecolor": "white", "savefig.bbox": "tight", "savefig.dpi": 200,
})


def save(fig, name):
    fig.savefig(OUT / name)
    plt.close(fig)
    print("yazıldı:", name)


def class_legend(ax, loc="lower center", ncol=4, **kw):
    handles = [Patch(color=c, label=NAMES[k]) for k, c in zip(config.CLASSES, config.CLASS_COLORS)]
    ax.legend(handles=handles, loc=loc, ncol=ncol, frameon=False, fontsize=9, **kw)


def mosaic_rgb(year, step=4):
    rows = []
    for r in range(config.GRID_ROWS):
        rows.append(np.concatenate([s2_to_rgb8(read(paths(year, f"r{r}_c{c}")["s2"])[:, ::step, ::step])
                                    for c in range(config.GRID_COLS)], 1))
    return np.concatenate(rows, 0)


# ---------- sonuç dosyalarını okuma ----------
def parse_table(path, section_start, n_values, skip=2):
    """'yöntem  sayı sayı ...' satırlarını {yöntem: [ondalıklı sayılar]} olarak okur.
    section_start'ın geçtiği satırdan sonra `skip` satır (başlıklar) atlanır."""
    text = path.read_text(encoding="utf-8")
    text = text[text.index(section_start):]
    out = {}
    for line in text.splitlines()[skip:]:
        if not line.strip():
            break
        name, *rest = line.split()
        nums = [float(x) for x in re.findall(r"[-+]?\d+\.\d+", " ".join(rest))]
        out[name] = nums[:n_values]
    return out


# ---------- şekiller ----------
def fig_system():
    fig, ax = plt.subplots(figsize=(11, 4.1))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 4.1)
    ax.axis("off")
    boxes = [  # x, y, başlık, açıklama, derin öğrenme mi
        (0.1, 1.5, "Google Earth Engine", "Sentinel-2 (2019–2025)\nDynamic World", False),
        (2.95, 1.5, "Zayıf etiket", "Dynamic World +\nmevsimsel NDVI kuralı", False),
        (5.8, 2.9, "RGB U-Net", "ekran görüntüsü → 8 sınıf", True),
        (5.8, 1.5, "Modül 1 · U-Net", "22 kanal → 8 sınıf\narazi kullanımı", True),
        (5.8, 0.1, "Modül 3 · U-Net", "son 2 yılın görüntüsü →\ngelecek sezon max NDVI", True),
        (8.75, 1.5, "Demo", "alan seç · konum seç\ngörüntü yükle · rapor", False),
    ]
    for x, y, title, body, dl in boxes:
        ax.add_patch(FancyBboxPatch((x, y), 2.1, 1.0, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    fc="#eaf2fc" if dl else "#f4f3ef", ec=ACCENT if dl else MUTED, lw=1.2))
        ax.text(x + 1.05, y + 0.77, title, ha="center", va="center", weight="bold", fontsize=9.5)
        ax.text(x + 1.05, y + 0.33, body, ha="center", va="center", fontsize=8.5, color=INK2, linespacing=1.3)
    arrow = dict(arrowstyle="-|>", color=INK2, lw=1)
    for a, b in [((2.25, 2.0), (2.9, 2.0)), ((5.1, 2.0), (5.75, 2.0)), ((5.1, 2.3), (5.75, 3.2)), ((6.85, 1.45), (6.85, 1.17)),
                 ((7.95, 2.0), (8.7, 2.0)), ((7.95, 3.3), (8.7, 2.4)), ((7.95, 0.7), (8.7, 1.6))]:
        ax.annotate("", b, a, arrowprops=arrow)
    ax.plot([1.15, 1.15], [1.45, 0.6], color=INK2, lw=1)
    ax.annotate("", (5.75, 0.6), (1.15, 0.6), arrowprops=arrow)
    ax.text(3.45, 0.68, "ölçülen NDVI (hedef) ve görüntüler", fontsize=8.5, color=INK2, ha="center")
    ax.text(6.95, 1.31, "kodlayıcı aktarımı", fontsize=8, color=INK2, va="center")
    save(fig, "fig0_sistem.png")


def fig_area():
    rgb = mosaic_rgb(config.YEARS[-1])
    seg = np.load(CACHE / f"seg_{config.YEARS[-1]}.npy")[::4, ::4]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    axes[0].imshow(rgb)
    axes[0].set_title(f"Sentinel-2 yaz kompoziti, {config.YEARS[-1]}")
    axes[1].imshow(seg, cmap=CLASS_CMAP, vmin=0, vmax=len(config.CLASSES) - 1, interpolation="nearest")
    axes[1].set_title("U-Net arazi kullanımı tahmini")
    tiles = json.loads((config.DATA_DIR / "splits.json").read_text())
    for split, color in (("val", ACCENT2), ("test", INK)):
        for t in tiles[split]:
            r, c = (int(v[1:]) for v in t.split("_"))
            for ax in axes:
                ax.add_patch(plt.Rectangle((c * 128, r * 128), 128, 128, fill=False, ec=color, lw=1.1,
                                           ls="-" if split == "test" else "--"))
    for ax in axes:
        ax.set_xticks([])
        ax.set_yticks([])
    class_legend(axes[1], loc="upper center", bbox_to_anchor=(0.5, -0.02))
    axes[0].legend(handles=[Patch(fill=False, ec=INK, label="test karosu"),
                            Patch(fill=False, ec=ACCENT2, ls="--", label="doğrulama karosu")],
                   loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=2, frameon=False, fontsize=9)
    fig.suptitle("Çalışma alanı: Eskişehir merkez, 46 × 31 km (54 karo, 10 m piksel)", x=0.01, ha="left", weight="bold")
    save(fig, "fig1_calisma_alani.png")


def fig_examples(year=2025, n=3, crop=192):
    tiles = json.loads((config.DATA_DIR / "splits.json").read_text())["test"]
    seg_all = np.load(CACHE / f"seg_{year}.npy")
    cands = []
    for t in tiles:
        r, c = (int(v[1:]) for v in t.split("_"))
        for r0 in range(0, 512 - crop + 1, 64):
            for c0 in range(0, 512 - crop + 1, 64):
                s = seg_all[r * 512 + r0:r * 512 + r0 + crop, c * 512 + c0:c * 512 + c0 + crop]
                p = np.bincount(s.ravel(), minlength=8) / s.size
                ent = -(p[p > 0] * np.log(p[p > 0])).sum()
                cands.append((ent, t, r0, c0))
    cands.sort(reverse=True)
    picked, used = [], set()
    for ent, t, r0, c0 in cands:
        if t not in used:
            picked.append((t, r0, c0))
            used.add(t)
        if len(picked) == n:
            break

    cols = ["İlkbahar RGB", "Yaz RGB", "Yaz yalancı renk\n(NIR-kırmızı-yeşil)", "Zayıf etiket (eğitim)", "U-Net tahmini"]
    fig, axes = plt.subplots(n, 5, figsize=(13, 2.75 * n))
    b = {k: i for i, k in enumerate(config.S2_BANDS)}
    off = len(config.S2_BANDS)
    for i, (t, r0, c0) in enumerate(picked):
        s2 = read(paths(year, t)["s2"])[:, r0:r0 + crop, c0:c0 + crop]
        lab = read(paths(year, t)["label"])[0, r0:r0 + crop, c0:c0 + crop]
        r, c = (int(v[1:]) for v in t.split("_"))
        pred = seg_all[r * 512 + r0:r * 512 + r0 + crop, c * 512 + c0:c * 512 + c0 + crop]
        false = np.stack([s2[off + b[k]] for k in ("B8", "B4", "B3")], -1) / np.array([4500, 3000, 3000])
        lab_rgba = CLASS_CMAP(np.where(lab == config.IGNORE_INDEX, 0, lab) / 7)
        lab_rgba[lab == config.IGNORE_INDEX] = [1, 1, 1, 1]
        images = [s2_to_rgb8(s2, "spring", 2500), s2_to_rgb8(s2), np.clip(false, 0, 1), lab_rgba,
                  CLASS_CMAP(pred / 7)]
        for j, img in enumerate(images):
            ax = axes[i, j]
            ax.imshow(img, interpolation="nearest")
            ax.set_xticks([])
            ax.set_yticks([])
            if i == 0:
                ax.set_title(cols[j], fontsize=9.5, loc="center")
        axes[i, 0].set_ylabel(f"{t}\n{crop * 10 / 1000:.1f} km", fontsize=9)
    class_legend(axes[-1, 2], loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=8)
    fig.text(0.01, -0.01, "Zayıf etikette beyaz: belirsiz piksel (eğitimde kullanılmadı). Örnekler test karolarından.",
             fontsize=8.5, color=INK2)
    fig.suptitle(f"Örnek tahminler, {year}", x=0.01, ha="left", weight="bold")
    save(fig, "fig2_ornek_tahminler.png")


def fig_module1():
    path = RESULTS / "manual_eval_2025_test.txt"
    boot = parse_table(path, "8 sınıf doğruluk, %95", 3)
    full = parse_table(path, "8 sınıf (weak", 10)
    names = {"weak:labels_v1": "Zayıf etiket v1", "weak:labels": "Zayıf etiket v2", "rf": "Random Forest",
             "unet:unet_r34": "U-Net v1", "unet:unet_r34_v2": "U-Net v2"}
    keys = list(names)
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(12, 3.6), gridspec_kw={"width_ratios": [1.1, 1]})
    for i, k in enumerate(keys):
        acc, lo, hi = boot[k]
        color = ACCENT if k == keys[-1] else MUTED
        ax.barh(i, acc, color=color, height=0.55)
        ax.errorbar(acc, i, xerr=[[acc - lo], [hi - acc]], fmt="none", ecolor=INK2, capsize=3, lw=1)
        ax.text(hi + 0.01, i, f"{acc:.2f}", va="center", fontsize=9, color=INK)
    ax.set_yticks(range(len(keys)), [names[k] for k in keys])
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.set_xlabel("Doğruluk (8 sınıf), %95 bootstrap aralığı")
    ax.set_title("Elle etiketlenmiş 154 test noktasında doğruluk")
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_axisbelow(True)

    f1 = full["unet:unet_r34_v2"][2:]
    order = np.argsort(f1)[::-1]
    ax2.bar(range(8), np.array(f1)[order], color=ACCENT, width=0.6)
    for x, v in enumerate(np.array(f1)[order]):
        ax2.text(x, v + 0.02, f"{v:.2f}", ha="center", fontsize=8.5)
    ax2.set_xticks(range(8), [NAMES[config.CLASSES[i]].replace(" / ", "/").replace(" ", "\n").replace("/", "/\n")
                              for i in order], fontsize=8.5)
    ax2.set_ylim(0, 1)
    ax2.set_ylabel("F1")
    ax2.set_title("U-Net v2: sınıf bazında F1")
    ax2.grid(axis="y", color=GRID, lw=0.6)
    ax2.set_axisbelow(True)
    fig.suptitle("Modül 1: arazi kullanımı segmentasyonu", x=0.01, ha="left", weight="bold", y=1.03)
    save(fig, "fig3_modul1_sonuclar.png")


def fig_module3():
    # Yalnızca 2024–2025 (görülmemiş yıllar): beş modelin aynı test yıllarında değerlendirildiği tek dönem.
    runs = {"Sadece\nçevresel": "fusion_env", "Sadece\ngörüntü\n(t−1)": "fusion_image_m1init",
            "Görüntü\n(t−1) +\nçevresel": "fusion_fusion_m1init", "Görüntü\nt−1 + t−2": "fusion_image2_m1init"}
    res = {k: json.loads((RUNS_DIR / v / "results.json").read_text())["test_future"]["tarim"] for k, v in runs.items()}
    first = next(iter(res.values()))
    labels = ["Geçen yılla\naynı\n(persistence)"] + list(runs)
    metrics = (("mae", "persist_mae", "Ortalama mutlak hata (düşük = iyi)"), ("r2", "persist_r2", "R² (yüksek = iyi)"))
    fig, axes = plt.subplots(1, 2, figsize=(12, 3.6))
    for ax, (key, pkey, title) in zip(axes, metrics):
        vals = [first[pkey]] + [r[key] for r in res.values()]
        colors = [MUTED] * 4 + [ACCENT]
        ax.bar(range(5), vals, color=colors, width=0.6)
        for x, v in enumerate(vals):
            ax.text(x, v + (0.004 if key == "mae" else (0.03 if v >= 0 else -0.09)), f"{v:.2f}" if key == "r2" else f"{v:.3f}",
                    ha="center", fontsize=9)
        ax.axhline(0, color=INK2, lw=0.8)
        ax.set_xticks(range(5), labels, fontsize=8.3)
        ax.set_title(title, fontsize=10)
        ax.grid(axis="y", color=GRID, lw=0.6)
        ax.set_axisbelow(True)
    axes[1].set_ylim(-0.65, 0.8)
    fig.suptitle("Modül 3: gelecek sezon max NDVI tahmini · tarım pikselleri · test karoları, 2024–2025 (görülmemiş yıllar)",
                 x=0.01, ha="left", weight="bold", y=1.04)
    save(fig, "fig4_modul3_sonuclar.png")


def fig_generalization():
    text = (RESULTS / "remote_eval_2025.txt").read_text(encoding="utf-8")
    manual = parse_table(RESULTS / "manual_eval_2025_test.txt", "8 sınıf doğruluk, %95", 3)["unet:unet_r34_v2"]
    dw_esk = parse_table(RESULTS / "manual_eval_2025_test.txt", "Birleşik 6 sınıf", 2)["dw"][0]
    rows = {"Eskişehir\n(eğitim bölgesi)": (manual[0], manual[1], manual[2], dw_esk)}
    for region, label in (("konya", "Konya\n(benzer iklim)"), ("cukurova", "Çukurova\n(Akdeniz, çift ürün)")):
        block = text[text.index(f"== {region}"):]
        u8 = [float(x) for x in re.findall(r"[-+]?\d+\.\d+", block.splitlines()[1])]
        dw = float(re.findall(r"\d+\.\d+", block.splitlines()[3])[0])
        rows[label] = (u8[0], u8[1], u8[2], dw)
    fig, ax = plt.subplots(figsize=(8.5, 3.6))
    w = 0.36
    for i, (label, (acc, lo, hi, dw)) in enumerate(rows.items()):
        ax.bar(i - w / 2 - 0.01, acc, w, color=ACCENT, label="U-Net, 8 sınıf" if i == 0 else None)
        ax.errorbar(i - w / 2 - 0.01, acc, yerr=[[acc - lo], [hi - acc]], fmt="none", ecolor=INK2, capsize=3, lw=1)
        ax.bar(i + w / 2 + 0.01, dw, w, color=MUTED, label="Dynamic World, 6 sınıf" if i == 0 else None)
        ax.text(i - w / 2 - 0.01, hi + 0.02, f"{acc:.2f}", ha="center", fontsize=9)
        ax.text(i + w / 2 + 0.01, dw + 0.02, f"{dw:.2f}", ha="center", fontsize=9)
    ax.set_xticks(range(len(rows)), list(rows), fontsize=9)
    ax.set_ylim(0, 1)
    ax.set_ylabel("Doğruluk (elle etiketli noktalar)")
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, fontsize=9)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.set_title("Eğitim bölgesi dışında genelleme", pad=24)
    save(fig, "fig11_genelleme.png")


@torch.no_grad()
def fig_forecast_example(tile="r4_c4", year=2025):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = build_fusion("image2").to(device).eval()
    model.load_state_dict(torch.load(RUNS_DIR / "fusion_image2_m1init" / "best.pt", map_location=device)["model"])
    norm = Normalizer()
    x = np.concatenate([norm.image(read(paths(y, tile)["s2"])) for y in (year - 1, year - 2)])
    pred = predict_tta(model, x, device)
    prev = read(paths(year - 1, tile)["maxndvi"])[0]
    true = read(paths(year, tile)["maxndvi"])[0]
    valid = (prev > -0.99) & (true > -0.99)
    panels = [(prev, f"{year - 1} ölçülen\n(= persistence tahmini)"), (pred, f"Model tahmini, {year}\n({year - 2}–{year - 1} görüntülerinden)"),
              (true, f"{year} ölçülen\n(gerçek)")]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.4))
    for ax, (arr, title) in zip(axes, panels):
        im = ax.imshow(np.where(valid, arr, np.nan), cmap="Greens", vmin=0, vmax=0.9)
        ax.set_title(title, fontsize=10, loc="center")
        ax.set_xticks([])
        ax.set_yticks([])
    mae_p = np.abs(prev - true)[valid].mean()
    mae_m = np.abs(pred - true)[valid].mean()
    axes[0].set_xlabel(f"hata (MAE) {mae_p:.3f}", fontsize=9.5)
    axes[1].set_xlabel(f"hata (MAE) {mae_m:.3f}", fontsize=9.5)
    cb = fig.colorbar(im, ax=axes, fraction=0.025, pad=0.02)
    cb.set_label("max NDVI")
    fig.suptitle(f"Örnek: test karosu {tile} (5.1 × 5.1 km). Tarlaların bir kısmı ekili ↔ nadas arasında yer değiştiriyor; "
                 "model bu değişimi kısmen öngörüyor", x=0.01, ha="left", weight="bold", fontsize=10.5)
    save(fig, "fig5_verim_tahmini_ornek.png")


def fig_rgb():
    path = RESULTS / "rgb_eval_2025.txt"
    t = parse_table(path, "yöntem", 3, skip=1)
    names = {"s2_22ch": "Sentinel-2\n22 kanal", "rgb_s2": "RGB modeli\nSentinel-2 RGB",
             "rgb_esri": "RGB modeli\nuydu haritası", "rgb_esri_cn": "RGB modeli\nuydu haritası\n+ renk norm."}
    rows = {k: (v[0], v[1]) for k, v in t.items() if k in names}  # doğr8, doğr6 (nokta sayısı tamsayı, okunmaz)
    fig, ax = plt.subplots(figsize=(9, 3.6))
    w = 0.36
    for i, k in enumerate(names):
        a8, a6 = rows[k]
        ax.bar(i - w / 2 - 0.01, a8, w, color=ACCENT, label="8 sınıf" if i == 0 else None)
        ax.bar(i + w / 2 + 0.01, a6, w, color=ACCENT2, label="Tarım tek sınıf (6)" if i == 0 else None)
        box = dict(fc="white", ec="none", pad=0.6)  # Dynamic World çizgisi etiketlerin arkasında kalsın
        ax.text(i - w / 2 - 0.01, a8 + 0.015, f"{a8:.2f}", ha="center", fontsize=8.5, bbox=box, zorder=4)
        ax.text(i + w / 2 + 0.01, a6 + 0.015, f"{a6:.2f}", ha="center", fontsize=8.5, bbox=box, zorder=4)
    dw = parse_table(RESULTS / "manual_eval_2025_test.txt", "Birleşik 6 sınıf", 2)["dw"][0]
    ax.axhline(dw, color=INK2, lw=1, ls=(0, (4, 3)), label=f"Dynamic World, 6 sınıf ({dw:.2f})")
    ax.set_xticks(range(len(names)), list(names.values()), fontsize=8.5)
    ax.set_ylim(0, 0.85)
    ax.set_ylabel("Doğruluk (154 test noktası)")
    ax.legend(frameon=False, loc="lower left", fontsize=9, bbox_to_anchor=(0, 1.0), ncol=3)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.set_title("Sadece RGB ile ne kaybediliyor?", pad=26)
    save(fig, "fig6_rgb_karsilastirma.png")


def fig_trend():
    meta = json.loads((CACHE / "meta.json").read_text())
    years = meta["years"]
    series = [("sulu_tarim", ACCENT, -0.9), ("kuru_tarim", ACCENT2, 0), ("nadas", ACCENT3, 0.9)]  # uç etiket kaydırma
    fig, ax = plt.subplots(figsize=(8, 3.4))
    for key, color, dy in series:
        i = config.CLASSES.index(key)
        v = [meta["region"][str(y)]["class_share"][i] * 100 for y in years]
        ax.plot(years, v, color=color, lw=2, marker="o", ms=5, label=NAMES[key])
        ax.text(years[-1] + 0.15, v[-1] + dy, NAMES[key], va="center", fontsize=9, color=INK)
    ax.set_xlim(years[0] - 0.3, years[-1] + 1.0)
    ax.set_xticks(years)
    ax.set_ylim(0, 32)
    ax.set_ylabel("Alan payı (%)")
    ax.legend(frameon=False, fontsize=9, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.set_title("Bölge geneli tarım alt sınıfları, 2019–2025 (U-Net tahmini)", pad=24)
    save(fig, "fig7_bolge_trend.png")


def main():
    OUT.mkdir(exist_ok=True)
    fig_system()
    fig_area()
    fig_examples()
    fig_module1()
    fig_module3()
    fig_forecast_example()
    fig_rgb()
    fig_trend()
    fig_generalization()


if __name__ == "__main__":
    main()
