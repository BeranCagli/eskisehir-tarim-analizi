"""Eğitim bölgesi dışındaki elle etiketli noktalarda (Konya, Çukurova) genelleme testi.

U-Net v2'yi Dynamic World ile karşılaştırır: 8 sınıf (yalnızca U-Net) ve birleşik 6 sınıf (tarım tek sınıf).
Karolar demo/remote.py önbelleğinden (data/remote_cache) okunur.

Kullanım:
    python -m dl.eval_remote
"""
import json

import numpy as np
import torch

import config
from dl.data import Normalizer
from dl.eval_manual import MERGED, NamedConfusion, dw_name, merge
from dl.predict import load_model

DIR = config.DATA_DIR / "manual_remote"
CACHE = config.DATA_DIR / "remote_cache"


@torch.no_grad()
def predict(model, norm, s2, device):
    x = torch.from_numpy(norm.image(s2))[None].to(device)
    with torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
        return model(x).argmax(1)[0].cpu().numpy()


def bootstrap_ci(correct, rng, n=2000):
    a = np.array(correct, float)
    boots = a[rng.integers(0, len(a), (n, len(a)))].mean(1)
    return a.mean(), *np.percentile(boots, [2.5, 97.5])


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, norm = load_model("unet_r34_v2", device), Normalizer()
    rng = np.random.default_rng(config.SPLIT_SEED)
    lines = ["Genelleme testi: eğitim bölgesi dışı, elle etiketli noktalar (2025)", ""]
    for region_dir in sorted(p for p in DIR.iterdir() if (p / "labels.json").exists()):
        points = {p["id"]: p for p in json.loads((region_dir / "points.json").read_text())["points"]}
        labels = json.loads((region_dir / "labels.json").read_text())
        meta = json.loads((region_dir / "meta.json").read_text())
        preds, full, merged_u, merged_dw = {}, NamedConfusion(config.CLASSES), NamedConfusion(MERGED), NamedConfusion(MERGED)
        c8, c6, cdw = [], [], []
        for pid, truth in labels.items():
            if truth == "belirsiz":
                continue
            p = points[int(pid)]
            if p["tile"] not in preds:
                preds[p["tile"]] = predict(model, norm, np.load(CACHE / f"{p['tile']}.npz")["s2_2025"], device)
            pred = config.CLASSES[preds[p["tile"]][p["row"], p["col"]]]
            dw = dw_name(meta[pid]["dw"])
            full.add(pred, truth)
            merged_u.add(merge(pred), merge(truth))
            merged_dw.add(dw, merge(truth))
            c8.append(pred == truth)
            c6.append(merge(pred) == merge(truth))
            cdw.append(dw == merge(truth))
        s = full.summary()
        lines.append(f"== {region_dir.name}: {len(c8)} nokta")
        for name, corr in (("U-Net 8 sınıf", c8), ("U-Net 6 sınıf", c6), ("Dynamic World 6 sınıf", cdw)):
            m, lo, hi = bootstrap_ci(corr, rng)
            lines.append(f"  {name:<22} {m:.3f} [{lo:.3f}, {hi:.3f}]")
        lines.append("  U-Net sınıf F1: " + ", ".join(f"{c} {v:.2f}" for c, v in s["f1"].items() if not np.isnan(v)))
        lines.append("")
    report = "\n".join(lines)
    print(report)
    (config.ROOT / "results" / "remote_eval_2025.txt").write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
