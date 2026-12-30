"""Descarga el GTFS oficial de navegación de ACTV (`actv_nav.zip`),
actualiza `C:\\MiaVenice\\vaporeto\\` si hay una versión nueva y regenera
`C:\\MiaVenice\\web\\data\\vaporetto_horarios.json`.

Uso:
    python C:\\MiaVenice\\tools\\update_gtfs.py
    python C:\\MiaVenice\\tools\\update_gtfs.py --force
"""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import requests

GTFS_URL = "https://actv.avmspa.it/sites/default/files/attachments/opendata/navigazione/actv_nav.zip"
ROOT_DIR = Path(__file__).resolve().parents[1]
GTFS_DIR = ROOT_DIR / "vaporeto"
META_FILE = GTFS_DIR / ".gtfs_meta.json"
BUILD_HORARIOS = ROOT_DIR / "tools" / "build_vaporetto_horarios.py"
HEADERS = {"User-Agent": "MiaVenice-ETL/1.0"}


def read_meta() -> dict:
    if META_FILE.exists():
        try:
            return json.loads(META_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def main() -> None:
    parser = argparse.ArgumentParser(description="Actualizador automático de GTFS ACTV")
    parser.add_argument("--force", action="store_true", help="Fuerza descarga aunque no haya cambios")
    args = parser.parse_args()

    head = requests.head(GTFS_URL, headers=HEADERS, timeout=15, allow_redirects=True)
    head.raise_for_status()
    etag = head.headers.get("ETag", "")
    last_mod = head.headers.get("Last-Modified", "")
    size = head.headers.get("Content-Length", "")

    prev = read_meta()
    if not args.force and prev.get("etag") == etag and prev.get("last_modified") == last_mod and etag:
        print(f"[update_gtfs] Sin cambios en ACTV (Last-Modified: {last_mod}).")
        return

    print(f"[update_gtfs] Descargando actv_nav.zip ({size or '?'} bytes)...")
    resp = requests.get(GTFS_URL, headers=HEADERS, timeout=60)
    resp.raise_for_status()

    GTFS_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        zf.extractall(GTFS_DIR)

    META_FILE.write_text(
        json.dumps({"etag": etag, "last_modified": last_mod, "size": len(resp.content)}, indent=2),
        encoding="utf-8",
    )

    feed_info = GTFS_DIR / "feed_info.txt"
    if feed_info.exists():
        lines = feed_info.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        if len(lines) >= 2:
            print(f"[update_gtfs] feed_info.txt -> {lines[1]}")

    subprocess.run([sys.executable, str(BUILD_HORARIOS)], check=True)
    print("[update_gtfs] Actualización completada.")


if __name__ == "__main__":
    main()
