"""Canlı konum analizinin hızlı testi: python -m demo.test_remote [lat lon]"""
import sys
import time

from demo.analysis import Store
from demo.live import LiveModels
from demo.remote import analyze_point

lat, lon = (float(sys.argv[1]), float(sys.argv[2])) if len(sys.argv) > 2 else (39.80, 30.69)
live, store = LiveModels(), Store()
t0 = time.time()
r = analyze_point(live, store, lat, lon)
if "error" in r:
    print("HATA:", r["error"])
    sys.exit(1)
print(f"{time.time() - t0:.1f}s | " + ", ".join(f"{c['key']} {c['share']:.2f}" for c in r["classes"] if c["share"] > 0.02))
print("tahmin:", r["forecast"] and {k: round(v, 3) for k, v in r["forecast"].items()})
print("notlar:", r["notes"])
print("\n".join(r["report"][:3]))
