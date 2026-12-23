"""Karışıklık matrisi tabanlı segmentasyon metrikleri (hem RF hem U-Net için ortak)."""
import numpy as np

import config


class ConfusionMatrix:
    def __init__(self, num_classes=len(config.CLASSES)):
        self.n = num_classes
        self.mat = np.zeros((num_classes, num_classes), dtype=np.int64)

    def update(self, pred, target):
        pred, target = np.asarray(pred).ravel(), np.asarray(target).ravel()
        keep = target != config.IGNORE_INDEX
        idx = target[keep].astype(np.int64) * self.n + pred[keep].astype(np.int64)
        self.mat += np.bincount(idx, minlength=self.n ** 2).reshape(self.n, self.n)

    def scores(self):
        tp = np.diag(self.mat).astype(np.float64)
        fp = self.mat.sum(0) - tp
        fn = self.mat.sum(1) - tp
        with np.errstate(divide="ignore", invalid="ignore"):
            iou = tp / (tp + fp + fn)
            f1 = 2 * tp / (2 * tp + fp + fn)
        present = self.mat.sum(1) > 0  # test setinde hiç olmayan sınıflar ortalamaya girmez
        return {
            "overall_acc": tp.sum() / self.mat.sum(),
            "miou": np.nanmean(iou[present]),
            "macro_f1": np.nanmean(f1[present]),
            "iou": dict(zip(config.CLASSES, iou.tolist())),
            "f1": dict(zip(config.CLASSES, f1.tolist())),
        }

    def report(self, title=""):
        s = self.scores()
        lines = [f"== {title} ==" if title else "",
                 f"Overall acc: {s['overall_acc']:.3f}   mIoU: {s['miou']:.3f}   macro F1: {s['macro_f1']:.3f}",
                 f"{'sinif':<12} {'IoU':>6} {'F1':>6} {'piksel':>10}"]
        support = self.mat.sum(1)
        for i, name in enumerate(config.CLASSES):
            lines.append(f"{name:<12} {s['iou'][name]:6.3f} {s['f1'][name]:6.3f} {support[i]:10d}")
        return "\n".join(l for l in lines if l)
