#!/usr/bin/env python3
"""
Genera `C:\\MiaVenice\\tools\\out\\patrimonio_i18n_borrador.json` en solo lectura:
- Lee las 204 filas con `notas_historicas IS NOT NULL` de `public.lugares`
  (`capa = 'patrimonio'`, `publico = 'todos'`).
- Detecta `idioma_origen` (`es`: 131, `it`: 72 incl. 9486 y 9598, `en`: 1 = 9621).
- Conserva el texto original en su columna nativa sin retraducir y traduce
  los dos idiomas restantes con caché en disco.
- No toca las 23 filas con `notas_historicas IS NULL`.
"""

from __future__ import annotations

import json
import re
import ssl
import time
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TOOLS_DIR.parent
OUT_DIR = TOOLS_DIR / "out"
ENV_PATH = ROOT_DIR / "scripts" / ".env"
DRAFT_PATH = OUT_DIR / "patrimonio_i18n_borrador.json"
CACHE_PATH = OUT_DIR / "patrimonio_i18n_cache.json"

ES_MARKERS = {
    "el", "la", "los", "las", "un", "una", "en", "con", "por", "para", "del",
    "siglo", "iglesia", "fundada", "construida", "actualmente", "entre", "hoy",
    "fue", "como", "sobre", "su", "sus",
}
IT_MARKERS = {
    "il", "lo", "gli", "le", "un'", "una", "nel", "nella", "nello", "nei",
    "negli", "con", "per", "dal", "dalla", "secolo", "chiesa", "fondata",
    "costruita", "attualmente", "tra", "oggi", "fu", "come", "sul", "sulla",
    "della", "delle", "degli", "è", "sono",
}
EN_MARKERS = {
    "the", "and", "in", "of", "with", "for", "from", "by", "was", "were",
    "is", "are", "century", "church", "built", "founded", "located", "today",
    "which", "this", "that",
}


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def detect_lang(row_id: int, text: str) -> str:
    if row_id == 9621:
        return "en"
    if row_id in {9486, 9598}:
        return "it"
    tokens = re.findall(r"[a-zàèéìòùáéíóúñ']+", text.lower())
    es_s = sum(1 for t in tokens if t in ES_MARKERS) + (2 if any(ch in text for ch in "ñáóú¿¡") else 0)
    it_s = sum(1 for t in tokens if t in IT_MARKERS) + (2 if any(ch in text for ch in "èàù") else 0)
    en_s = sum(1 for t in tokens if t in EN_MARKERS)
    return max([("es", es_s), ("it", it_s), ("en", en_s)], key=lambda x: x[1])[0]


def translate_text(text: str, src: str, tgt: str, cache: dict[str, str], ctx: ssl.SSLContext) -> str:
    if src == tgt:
        return text
    ckey = f"{src}->{tgt}::{text}"
    if ckey in cache:
        return cache[ckey]

    url = "https://translate.googleapis.com/translate_a/single?" + urllib.parse.urlencode(
        {"client": "gtx", "sl": src, "tl": tgt, "dt": "t", "q": text}
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, context=ctx, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    translated = "".join(seg[0] for seg in data[0] if seg and seg[0]).strip()
    cache[ckey] = translated
    time.sleep(0.12)
    return translated


def main() -> None:
    env = load_env(ENV_PATH)
    sb_url = env["SUPABASE_URL"]
    sb_key = env["SUPABASE_SERVICE_ROLE_KEY"]
    ctx = ssl._create_unverified_context()

    url = (
        f"{sb_url}/rest/v1/lugares"
        f"?capa=eq.patrimonio&publico=eq.todos&notas_historicas=not.is.null"
        f"&select=id,nombre,notas_historicas&order=id.asc&limit=500"
    )
    req = urllib.request.Request(url, headers={"apikey": sb_key, "Authorization": f"Bearer {sb_key}"})
    rows = [
        r for r in json.loads(urllib.request.urlopen(req, context=ctx, timeout=20).read().decode("utf-8"))
        if str(r.get("notas_historicas") or "").strip()
    ]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache: dict[str, str] = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}

    draft: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()

    print(f"Procesando {len(rows)} filas con notas_historicas no nulas...")
    for idx, r in enumerate(rows, start=1):
        rid = r["id"]
        orig_text = str(r["notas_historicas"]).strip()
        src_lang = detect_lang(rid, orig_text)
        counts[src_lang] += 1

        note_es = orig_text if src_lang == "es" else translate_text(orig_text, src_lang, "es", cache, ctx)
        note_it = orig_text if src_lang == "it" else translate_text(orig_text, src_lang, "it", cache, ctx)
        note_en = orig_text if src_lang == "en" else translate_text(orig_text, src_lang, "en", cache, ctx)

        draft.append(
            {
                "id": rid,
                "nombre": r["nombre"],
                "idioma_origen": src_lang,
                "notas_historicas": note_es,
                "notas_historicas_it": note_it,
                "notas_historicas_en": note_en,
            }
        )

        if idx % 30 == 0 or idx == len(rows):
            CACHE_PATH.write_text(json.dumps(cache, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"  {idx}/{len(rows)}...")

    DRAFT_PATH.write_text(json.dumps(draft, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Borrador guardado en: {DRAFT_PATH} | Por idioma origen: {dict(counts)}")


if __name__ == "__main__":
    main()
