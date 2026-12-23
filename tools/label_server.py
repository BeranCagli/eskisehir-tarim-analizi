"""Elle etiketleme arayüzü için küçük yerel sunucu (yalnızca standart kütüphane).

Kullanım:
    python -m tools.label_server --year 2025
    python -m tools.label_server --dir data/manual_remote/konya     (genelleme testi)
    -> tarayıcıda http://localhost:8765
Etiketler her tıklamada data/manual/{yıl}/labels.json dosyasına kaydedilir.
"""
import argparse
import json
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

import config

HTML = Path(__file__).parent / "label.html"


def make_handler(year, set_name="", manual_dir=None):
    manual_dir = manual_dir or config.DATA_DIR / "manual" / (f"{year}_{set_name}" if set_name else str(year))
    labels_path = manual_dir / "labels.json"

    class Handler(SimpleHTTPRequestHandler):
        def _json(self, obj):
            body = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                body = HTML.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/api/state":
                labels = json.loads(labels_path.read_text()) if labels_path.exists() else {}
                points = json.loads((manual_dir / "points.json").read_text())["points"]
                self._json({"classes": config.CLASSES, "colors": config.CLASS_COLORS,
                            "points": points, "labels": labels, "year": year})
            elif self.path.startswith("/chips/"):
                path = manual_dir / "chips" / Path(self.path).name
                if not path.exists():
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.end_headers()
                self.wfile.write(path.read_bytes())
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path != "/api/label":
                self.send_error(404)
                return
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            labels = json.loads(labels_path.read_text()) if labels_path.exists() else {}
            if data.get("label") is None:
                labels.pop(str(data["id"]), None)
            else:
                labels[str(data["id"])] = data["label"]
            labels_path.write_text(json.dumps(labels, indent=1))
            self._json({"ok": True, "count": len(labels)})

        def log_message(self, *args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--set", default="", help="ek set adı (ör. tarim)")
    parser.add_argument("--dir", default=None, help="nokta klasörü (ör. data/manual_remote/konya); verilirse --set yok sayılır")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    print(f"Etiketleme arayüzü: http://localhost:{args.port}")
    manual_dir = config.ROOT / args.dir if args.dir else None
    HTTPServer(("127.0.0.1", args.port), make_handler(args.year, args.set, manual_dir)).serve_forever()


if __name__ == "__main__":
    main()
