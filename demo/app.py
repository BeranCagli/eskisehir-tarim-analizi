"""Demo sunucusu.

Çalıştırma:
    python -m demo.app
    -> tarayıcıda http://localhost:8000
"""
import re

import uvicorn
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import config
from demo.analysis import CACHE, Store
from demo.live import LiveModels, photo_info
from demo.remote import analyze_point

STATIC = config.ROOT / "demo" / "static"
SAMPLES = config.ROOT / "demo" / "samples"

app = FastAPI(title="Eskişehir Tarım Arazisi Analizi")
store = Store()
live = LiveModels()


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/meta")
def meta():
    m = store.meta
    return {"years": m["years"], "forecast_year": m["forecast_year"], "classes": m["classes"],
            "colors": m["colors"], "overlays": m["overlays"],
            "samples": sorted(p.name for p in SAMPLES.iterdir() if p.suffix.lower() in (".tif", ".jpg", ".png"))}


@app.post("/api/analyze")
def analyze(geojson: dict):
    result = store.analyze(geojson.get("geometry", geojson))
    return JSONResponse(result, status_code=400 if "error" in result else 200)


@app.post("/api/upload")
async def upload(file: UploadFile = File(...), width_km: float | None = Form(None), color_norm: bool = Form(False)):
    data = await file.read()
    camera, loc = photo_info(data)
    if loc:  # konumlu fotoğraf: pikselleri değil, o konumun uydu verisini analiz et
        result = analyze_point(live, store, *loc)
        if "error" not in result:
            result["notes"].insert(0, "Fotoğraftaki GPS konumu kullanıldı; analiz o noktanın Sentinel-2 verisiyle yapıldı.")
    elif camera:
        result = {"error": "Bu bir kamera fotoğrafı (yerden çekilmiş görünüyor) ve konum bilgisi yok. Model yalnızca "
                           "yukarıdan çekilmiş uydu görüntülerini anlar. Haritada noktayı seçin ya da koordinat girin."}
    else:
        result = live.analyze_upload(data, width_km, color_norm)
    return JSONResponse(result, status_code=400 if "error" in result else 200)


@app.post("/api/locate")
def locate(body: dict):
    try:
        lat, lon = float(body["lat"]), float(body["lon"])
    except (KeyError, TypeError, ValueError):
        return JSONResponse({"error": "Geçerli bir enlem/boylam girin."}, status_code=400)
    result = analyze_point(live, store, lat, lon, body.get("year"))
    return JSONResponse(result, status_code=400 if "error" in result else 200)


@app.get("/api/sample/{name}")
def sample(name: str, color_norm: bool = False):
    path = SAMPLES / name
    if path.parent != SAMPLES or not path.exists():
        return JSONResponse({"error": "örnek bulunamadı"}, status_code=404)
    m = re.search(r"_(\d+(?:\.\d+)?)km", name)  # örnek dosya adındaki genişlik, ör. ..._5.12km.jpg
    result = live.analyze_upload(path.read_bytes(), float(m.group(1)) if m else None, color_norm)
    return JSONResponse(result, status_code=400 if "error" in result else 200)


app.mount("/overlays", StaticFiles(directory=CACHE), name="overlays")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
