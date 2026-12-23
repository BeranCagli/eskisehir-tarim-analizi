"""Yüklenen görüntüde canlı inference.

İki yol:
  1) 20 bantlı Sentinel-2 GeoTIFF (projedeki export formatı: ilkbahar + yaz B2..B12, x10000)
     -> 22 kanallı U-Net segmentasyon + gelecek sezon verim tahmini.
  2) Sıradan RGB görüntü (JPG/PNG, uydu haritası ekran görüntüsü, 3 bantlı GeoTIFF)
     -> RGB U-Net ile yalnızca segmentasyon. Görüntü önce 10 m/piksele ölçeklenir
        (kullanıcı görüntünün genişliğini km olarak verir) ve isteğe bağlı renk normalizasyonu uygulanır.
        Yakın kızılötesi bant olmadığı için verim tahmini yapılmaz.
"""
import base64
import io

import numpy as np
import rasterio
import torch
from PIL import Image
from rasterio.io import MemoryFile
from rasterio.warp import transform_bounds

import config
from demo.analysis import CROPS, NAMES
from demo.precompute import ndvi_rgba
from dl.data import N_S2, Normalizer
from dl.predict import load_model
from dl.train_fusion import build_model as build_fusion
from dl.train_fusion import predict_tta
from dl.train_rgb import build_model as build_rgb
from dl.train_rgb import match_colors, rgb_ref_stats, rgb_to_input
from dl.train_unet import RUNS_DIR

MAX_PX = 2048
MIN_PX = 64
Image.MAX_IMAGE_PIXELS = 50_000_000


class LiveModels:
    def __init__(self, seg_run="unet_r34_v2", forecast_run="fusion_image_m1init",
                 forecast2_run="fusion_image2_m1init", rgb_run="unet_rgb"):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.norm = Normalizer()
        self.seg = load_model(seg_run, self.device)
        # tek yıllık görüntü (yüklenen dosya) için t-1 modeli; iki yıl varsa (konum analizi) daha iyi olan t-1 + t-2 modeli
        self.fc = build_fusion("image").to(self.device).eval()
        self.fc.load_state_dict(torch.load(RUNS_DIR / forecast_run / "best.pt", map_location=self.device)["model"])
        self.fc2 = build_fusion("image2").to(self.device).eval()
        self.fc2.load_state_dict(torch.load(RUNS_DIR / forecast2_run / "best.pt", map_location=self.device)["model"])
        self.rgb = build_rgb(pretrained=False).to(self.device).eval()
        self.rgb.load_state_dict(torch.load(RUNS_DIR / rgb_run / "best.pt", map_location=self.device)["model"])
        self.rgb_ref = rgb_ref_stats()
        self.colors = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in config.CLASS_COLORS], np.uint8)

    def _pad(self, x):
        h, w = x.shape[1:]
        x = np.pad(x, ((0, 0), (0, (-h) % 32), (0, (-w) % 32)), mode="reflect")
        return torch.from_numpy(x)[None].to(self.device), h, w

    @torch.no_grad()
    def run_s2(self, s2):
        x, h, w = self._pad(self.norm.image(s2))
        with torch.autocast(self.device.type, dtype=torch.float16, enabled=self.device.type == "cuda"):
            seg = self.seg(x).argmax(1)[0, :h, :w].cpu().numpy().astype(np.uint8)
            fc = self.fc(x)[0, 0, :h, :w].float().clamp(-1, 1).cpu().numpy()
        return seg, fc

    @torch.no_grad()
    def forecast2(self, s2_t1, s2_t2):
        """t-1 ve t-2 görüntülerinden gelecek sezon maksimum NDVI."""
        x, h, w = self._pad(np.concatenate([self.norm.image(s2_t1), self.norm.image(s2_t2)]))
        return predict_tta(self.fc2, x[0].cpu().numpy(), self.device)[:h, :w]

    @torch.no_grad()
    def run_rgb(self, rgb8):
        x, h, w = self._pad(rgb_to_input(rgb8))
        with torch.autocast(self.device.type, dtype=torch.float16, enabled=self.device.type == "cuda"):
            return self.rgb(x).argmax(1)[0, :h, :w].cpu().numpy().astype(np.uint8)

    def analyze_upload(self, data, width_km=None, color_norm=False):
        try:
            with MemoryFile(data) as mem, mem.open() as src:
                count, shape, crs, src_bounds = src.count, (src.height, src.width), src.crs, src.bounds
                arr = src.read() if count == N_S2 and max(shape) <= MAX_PX else None
                if count in (3, 4):
                    arr = src.read([1, 2, 3])
        except rasterio.errors.RasterioIOError:
            count = None
        if count not in (3, 4, N_S2):  # paletli PNG, gri tonlu vb.: Pillow ile RGB'ye çevir
            try:
                arr = np.asarray(Image.open(io.BytesIO(data)).convert("RGB")).transpose(2, 0, 1)
                count, crs = 3, None
            except OSError:
                return {"error": "Dosya okunamadı. JPG, PNG ya da GeoTIFF yükleyin."}
        bounds = None
        if crs:
            w_, s_, e_, n_ = transform_bounds(crs, "EPSG:4326", *src_bounds)
            bounds = [[s_, w_], [n_, e_]]

        if count == N_S2:
            if arr is None:
                return {"error": f"Görüntü çok büyük ({shape[1]}×{shape[0]}). En fazla {MAX_PX} piksel."}
            return self._s2_result(arr, bounds)
        return self._rgb_result(arr, width_km, color_norm, bounds)

    def _s2_result(self, s2, bounds):
        seg, fc = self.run_s2(s2)
        crop = np.isin(seg, [config.CLASSES.index(c) for c in CROPS])
        b = {name: i for i, name in enumerate(config.S2_BANDS)}
        off = len(config.S2_BANDS)
        rgb = np.stack([s2[off + b[k]] for k in ("B4", "B3", "B2")], -1).astype(np.float32)
        rgb = (np.clip(rgb / 3000, 0, 1) * 255).astype(np.uint8)
        out = self._common(seg, rgb, bounds, "Sentinel-2 (20 bant) · 22 kanallı U-Net")
        out["forecast_crop_mean"] = float(fc[crop].mean()) if crop.any() else None
        out["images"]["forecast"] = png64(ndvi_rgba(fc, crop))
        return out

    def _rgb_result(self, arr, width_km, color_norm, bounds):
        rgb = arr.transpose(1, 2, 0)
        if rgb.dtype != np.uint8:  # 16 bitlik GeoTIFF vb.
            rgb = (np.clip(rgb / np.percentile(rgb, 99.5), 0, 1) * 255).astype(np.uint8)
        h, w = rgb.shape[:2]
        m_per_px = width_km * 1000 / w if width_km else config.PIXEL_SIZE
        scale = m_per_px / config.PIXEL_SIZE
        nw, nh = round(w * scale), round(h * scale)
        if min(nw, nh) < MIN_PX:
            return {"error": f"Görüntü 10 m/piksele indirildiğinde çok küçük kalıyor ({nw}×{nh}). "
                             f"Daha geniş bir alan yükleyin (en az ~{MIN_PX * 10 / 1000:.1f} km)."}
        if max(nw, nh) > MAX_PX:
            return {"error": f"Alan çok büyük ({nw * 10 / 1000:.0f} km genişlik). En fazla {MAX_PX * 10 / 1000:.0f} km."}
        if (nw, nh) != (w, h):
            rgb = np.asarray(Image.fromarray(rgb).resize((nw, nh), Image.BOX if scale < 1 else Image.BILINEAR))
        if color_norm:
            rgb = match_colors(rgb, self.rgb_ref)
        seg = self.run_rgb(rgb)
        out = self._common(seg, rgb, bounds, "RGB görüntü · RGB U-Net (yalnızca arazi kullanımı)")
        out["scale_note"] = (f"Görüntü {w}×{h} px, piksel başına {m_per_px:.1f} m varsayıldı → "
                             f"{nw}×{nh} px (10 m) olarak işlendi" + (", renkler normalize edildi." if color_norm else "."))
        out["forecast_crop_mean"] = None
        return out

    def _common(self, seg, rgb, bounds, mode):
        shares = np.bincount(seg.ravel(), minlength=len(config.CLASSES)) / seg.size
        return {
            "mode": mode,
            "size": [int(seg.shape[1]), int(seg.shape[0])],
            "area_ha": seg.size * config.PIXEL_SIZE ** 2 / 10_000,
            "bounds": bounds,
            "classes": [{"key": c, "name": NAMES[c], "color": config.CLASS_COLORS[i], "share": float(shares[i])}
                        for i, c in enumerate(config.CLASSES)],
            "images": {"rgb": png64(rgb), "seg": png64(self.colors[seg])},
        }


def photo_info(data):
    """Fotoğrafın EXIF'inden (kamera ile çekildi mi, GPS konumu). Ekran görüntüleri ve uydu indirmelerinde EXIF
    kamera bilgisi olmaz; telefon/fotoğraf makinesi fotoğraflarında olur (yerden çekilmiş görüntü sayılır)."""
    try:
        exif = Image.open(io.BytesIO(data)).getexif()
    except OSError:
        return False, None
    camera = bool(exif.get(271) or exif.get(272))  # Make, Model
    gps = exif.get_ifd(0x8825)
    try:
        def deg(v, ref):
            d = float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
            return -d if ref in ("S", "W") else d
        loc = (deg(gps[2], gps.get(1, "N")), deg(gps[4], gps.get(3, "E")))
    except (KeyError, TypeError, IndexError, ZeroDivisionError):
        loc = None
    return camera, loc


def png64(arr):
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
