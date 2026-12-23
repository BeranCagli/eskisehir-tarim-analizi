"""Elle etiketlenmiş noktalarla bağımsız değerlendirme.

Karşılaştırılanlar: zayıf etiket (eğitimde kullanılan), Dynamic World, Random Forest, U-Net.
Dynamic World tarımı alt sınıflara ayırmadığı için ayrıca "birleşik" düzeyde de raporlanır
(sulu/kuru/nadas -> tarim).

Kullanım:
    python -m dl.eval_manual --year 2025 --run unet_r34 --rf results/rf_train2019-2020-2021-2022-2023.joblib
"""
import argparse
import json
from collections import defaultdict

import joblib
import numpy as np
import torch

import config
from dl.data import Normalizer, paths, read
from dl.metrics import ConfusionMatrix
from dl.predict import load_model, predict_tile
from pipeline.build_labels import DW_TO_CLASS

CROP_CLASSES = ("sulu_tarim", "kuru_tarim", "nadas")
MERGED = ["su", "orman", "mera_kirac", "yerlesim", "ciplak", "tarim"]


def merge(name):
    return "tarim" if name in CROP_CLASSES else name


def dw_name(v):
    return "tarim" if v == 4 else DW_TO_CLASS.get(int(v))


class NamedConfusion:
    def __init__(self, names):
        self.names = names
        self.mat = np.zeros((len(names), len(names)), dtype=np.int64)

    def add(self, pred, truth):
        if pred in self.names:
            self.mat[self.names.index(truth), self.names.index(pred)] += 1
        else:  # tahmin yok (ör. zayıf etiketin yok saydığı piksel) -> doğruluğa yanlış olarak girer
            self.missing = getattr(self, "missing", 0) + 1

    def summary(self):
        n = self.mat.sum() + getattr(self, "missing", 0)
        tp = np.diag(self.mat)
        with np.errstate(invalid="ignore", divide="ignore"):
            f1 = 2 * tp / (self.mat.sum(0) + self.mat.sum(1))
        present = self.mat.sum(1) > 0
        return {"n": int(n), "acc": tp.sum() / n, "macro_f1": float(np.nanmean(f1[present])),
                "f1": dict(zip(self.names, np.round(f1, 3).tolist()))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--runs", nargs="+", default=["unet_r34"], help="karşılaştırılacak U-Net koşuları")
    parser.add_argument("--weak", nargs="+", default=["labels"], help="data/ altındaki etiket klasörleri")
    parser.add_argument("--rf", default="results/rf_train2019-2020-2021-2022-2023.joblib")
    parser.add_argument("--half", choices=["all", "dev", "test"], default="all",
                        help="dev = ana setin çift id'leri (kural tasarımında bakıldı); "
                             "test = ana setin tek id'leri + ek setler (hiç bakılmadı)")
    args = parser.parse_args()

    def in_half(set_dir, pid):
        is_dev = set_dir.name == str(args.year) and pid % 2 == 0
        return args.half == "all" or (args.half == "dev") == is_dev

    labels, by_tile = {}, defaultdict(list)
    for set_dir in sorted((config.DATA_DIR / "manual").glob(f"{args.year}*")):
        if not (set_dir / "labels.json").exists():
            continue
        points = {p["id"]: p for p in json.loads((set_dir / "points.json").read_text())["points"]}
        for k, truth in json.loads((set_dir / "labels.json").read_text()).items():
            if truth != "belirsiz" and in_half(set_dir, int(k)):
                labels[(set_dir.name, int(k))] = truth
                by_tile[points[int(k)]["tile"]].append((points[int(k)], truth))

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    unets, norm = {run: load_model(run, device) for run in args.runs}, Normalizer()
    rf = joblib.load(config.ROOT / args.rf)

    methods = [f"weak:{w}" for w in args.weak] + ["rf"] + [f"unet:{r}" for r in args.runs]
    full = {m: NamedConfusion(config.CLASSES) for m in methods}
    merged = {m: NamedConfusion(MERGED) for m in ["dw"] + methods}
    correct = defaultdict(list)  # bootstrap için nokta bazında doğru/yanlış (8 sınıf)
    for tile, items in by_tile.items():
        p = paths(args.year, tile)
        weak = {w: read(config.DATA_DIR / w / str(args.year) / f"label_{tile}.tif")[0] for w in args.weak}
        dw = read(config.RAW_DIR / str(args.year) / f"dw_{tile}.tif")[0]
        unet_pred = {r: predict_tile(m, norm, args.year, tile, device) for r, m in unets.items()}
        x = norm.image(read(p["s2"]))
        for pt, truth in items:
            r, c = pt["row"], pt["col"]
            preds = {f"weak:{w}": int(a[r, c]) for w, a in weak.items()}
            preds["rf"] = int(rf.predict(x[:, r, c][None])[0])
            preds.update({f"unet:{k}": int(a[r, c]) for k, a in unet_pred.items()})
            names = {k: config.CLASSES[v] if v < len(config.CLASSES) else None for k, v in preds.items()}
            for m in full:
                full[m].add(names[m], truth)
                correct[m].append(names[m] == truth)
                merged[m].add(merge(names[m]) if names[m] else None, merge(truth))
            merged["dw"].add(dw_name(dw[r, c]), merge(truth))

    width = max(len(m) for m in merged) + 1
    lines = [f"Elle etiketlenmiş nokta sayısı: {len(labels)} (yıl {args.year}, yarı: {args.half}, 'emin değilim' hariç)", "",
             "8 sınıf (weak = eğitimde kullanılan otomatik etiket; etiketlemediği nokta yanlış sayılır):",
             f"{'yöntem':<{width}} {'doğruluk':>9} {'makro F1':>9}  " + " ".join(f"{c[:6]:>6}" for c in config.CLASSES)]
    for m, cm in full.items():
        s = cm.summary()
        lines.append(f"{m:<{width}} {s['acc']:9.3f} {s['macro_f1']:9.3f}  " + " ".join(f"{s['f1'][c]:6.2f}" for c in config.CLASSES))
    lines += ["", "Birleşik 6 sınıf (tarım tek sınıf, Dynamic World ile adil karşılaştırma):",
              f"{'yöntem':<{width}} {'doğruluk':>9} {'makro F1':>9}"]
    for m, cm in merged.items():
        s = cm.summary()
        lines.append(f"{m:<{width}} {s['acc']:9.3f} {s['macro_f1']:9.3f}")
    # Eşleştirilmiş bootstrap: aynı nokta örneklemi tüm yöntemlere uygulanır
    rng = np.random.default_rng(config.SPLIT_SEED)
    acc = {m: np.array(v, dtype=float) for m, v in correct.items()}
    n = len(next(iter(acc.values())))
    idx = rng.integers(0, n, size=(2000, n))
    ref = methods[-1]
    lines += ["", f"8 sınıf doğruluk, %95 bootstrap aralığı ve '{ref}' ile fark (2000 tekrar, eşleştirilmiş):",
              f"{'yöntem':<{width}} {'doğruluk':>9} {'%95 aralık':>15} {'fark':>7} {'fark %95 aralık':>17}"]
    for m, a in acc.items():
        boots = a[idx].mean(1)
        diff = acc[ref][idx].mean(1) - boots
        lo, hi = np.percentile(boots, [2.5, 97.5])
        dlo, dhi = np.percentile(diff, [2.5, 97.5])
        diff_txt = "" if m == ref else f"{acc[ref].mean() - a.mean():+7.3f} [{dlo:+.3f}, {dhi:+.3f}]"
        lines.append(f"{m:<{width}} {a.mean():9.3f} [{lo:.3f}, {hi:.3f}] {diff_txt}")

    report = "\n".join(lines)
    print(report)
    (config.ROOT / "results" / f"manual_eval_{args.year}_{args.half}.txt").write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
