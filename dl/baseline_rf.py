"""Piksel bazlı Random Forest baseline: U-Net ile aynı 22 kanallık girdi, uzamsal bağlam yok.

Kullanım:
    python -m dl.baseline_rf --train-years 2025 --test-years 2025
"""
import argparse
import json
import time

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier

import config
from dl.data import Normalizer, available_items, paths, read
from dl.metrics import ConfusionMatrix

RESULTS_DIR = config.ROOT / "results"


def tile_pixels(norm, year, tile, stride=1):
    p = paths(year, tile)
    x = norm.image(read(p["s2"]))[:, ::stride, ::stride]
    y = read(p["label"])[0, ::stride, ::stride]
    return x.reshape(x.shape[0], -1).T, y.ravel()


def sample_train(norm, items, per_class_per_tile, rng):
    xs, ys = [], []
    for year, tile in items:
        x, y = tile_pixels(norm, year, tile)
        for c in range(len(config.CLASSES)):
            idx = np.flatnonzero(y == c)
            if idx.size:
                pick = rng.choice(idx, min(per_class_per_tile, idx.size), replace=False)
                xs.append(x[pick])
                ys.append(y[pick])
    return np.concatenate(xs), np.concatenate(ys)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--train-years", type=int, nargs="+", default=[2025])
    parser.add_argument("--test-years", type=int, nargs="+", default=[2025])
    parser.add_argument("--per-class", type=int, default=300, help="karo başına sınıf başına piksel")
    parser.add_argument("--trees", type=int, default=200)
    parser.add_argument("--eval-stride", type=int, default=2)
    args = parser.parse_args()

    rng = np.random.default_rng(config.SPLIT_SEED)
    norm = Normalizer()

    t0 = time.time()
    x_train, y_train = sample_train(norm, available_items("train", args.train_years), args.per_class, rng)
    print(f"Eğitim örnekleri: {len(y_train)}  dağılım: {np.bincount(y_train, minlength=len(config.CLASSES))}")

    rf = RandomForestClassifier(n_estimators=args.trees, n_jobs=-1, min_samples_leaf=2,
                                class_weight="balanced_subsample", random_state=config.SPLIT_SEED)
    rf.fit(x_train, y_train)
    print(f"Eğitim süresi: {time.time() - t0:.0f}s")

    RESULTS_DIR.mkdir(exist_ok=True)
    tag = f"rf_train{'-'.join(map(str, args.train_years))}"
    joblib.dump(rf, RESULTS_DIR / f"{tag}.joblib")

    for split in ("val", "test"):
        cm = ConfusionMatrix()
        for year, tile in available_items(split, args.test_years):
            x, y = tile_pixels(norm, year, tile, args.eval_stride)
            cm.update(rf.predict(x), y)
        title = f"RF | train {args.train_years} | {split} {args.test_years}"
        print(cm.report(title))
        out = RESULTS_DIR / f"{tag}_{split}{'-'.join(map(str, args.test_years))}"
        out.with_suffix(".txt").write_text(cm.report(title), encoding="utf-8")
        out.with_suffix(".json").write_text(json.dumps(cm.scores(), indent=2))

    importance = sorted(zip(rf.feature_importances_,
                            [f"{s}_{b}" for s in config.SEASONS for b in config.S2_BANDS]
                            + ["spring_ndvi", "summer_ndvi"]), reverse=True)
    print("En önemli 8 özellik:", ", ".join(f"{n} ({v:.3f})" for v, n in importance[:8]))


if __name__ == "__main__":
    main()
