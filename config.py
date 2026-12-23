"""Projenin ortak ayarları."""
from pathlib import Path

GEE_PROJECT = "temporal-works-479913-h3"

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
LABEL_DIR = DATA_DIR / "labels"

# Izgara: UTM 36N, 10 m piksel, 512x512 px karolar (5.12 km).
# Sol üst köşe Eskişehir alanını [30.30, 39.65, 30.80, 39.92] kapsayacak şekilde seçildi.
CRS = "EPSG:32636"
PIXEL_SIZE = 10
TILE_PX = 512
GRID_X0 = 268_000
GRID_Y0 = 4_421_600
GRID_COLS = 9
GRID_ROWS = 6

YEARS = list(range(2019, 2026))
SPLIT_SEED = 42
SPLIT_RATIOS = {"train": 0.70, "val": 0.15, "test": 0.15}

# Sentinel-2 bantları (10 m ve 20 m), iki mevsimlik kompozit: ilkbahar + yaz.
S2_BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
SEASONS = {
    "spring": ("04-15", "06-01"),  # kışlık hububat yeşil
    "summer": ("07-01", "09-01"),  # hububat hasat edilmiş, sulu ürünler yeşil
}
GROWING_SEASON = ("04-01", "10-01")  # max NDVI hedefi için
CLOUD_SCORE_MIN = 0.6

# Dynamic World sınıf indeksleri
DW_CLASSES = ["water", "trees", "grass", "flooded_vegetation", "crops",
              "shrub_and_scrub", "built", "bare", "snow_and_ice"]

# Projenin sınıf şeması
CLASSES = ["su", "orman", "mera_kirac", "yerlesim", "ciplak",
           "sulu_tarim", "kuru_tarim", "nadas"]
CLASS_COLORS = ["#419bdf", "#397d49", "#dfc35a", "#c4281b", "#a59b8f",
                "#1a9850", "#e49635", "#8c510a"]
IGNORE_INDEX = 255
