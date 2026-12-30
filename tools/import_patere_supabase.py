import csv
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

CSV_PATH = Path(r"C:\MiaVenice\Documentos\patere_final_supabase.csv")
BATCH_SIZE = 100

COLUMNS = [
    "ck_id",
    "pvid",
    "rizzi_code",
    "wiki_friendly_title",
    "lat_num",
    "lng_num",
    "coord_origen",
    "coord_aproximada",
    "coord_nota",
    "sestiere",
    "parish",
    "street",
    "street_address",
    "location_italian",
    "subtype",
    "material",
    "approximate_year",
    "diameter_cm",
    "general_subject",
    "specific_subject",
    "description_italian",
    "additional_notes_italian",
    "bibliography_italian",
    "texto_limpio_ficha",
    "image_url",
    "image_url_segura",
    "image_url_estado",
    "missing_in_1987",
    "missing_in_2000",
    "desaparecida_en_2000",
    "texto_con_incidencias",
]


def parse_bool(value, default=False):
    if value is None:
        return default
    s = str(value).strip().lower()
    if s in {"true", "1", "t", "yes", "y"}:
        return True
    if s in {"false", "0", "f", "no", "n", ""}:
        return False
    return default


def parse_float(value):
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    return float(s)


def clean_str(value):
    if value is None:
        return None
    s = str(value).strip()
    return s if s != "" else None


def normalize_row(raw_row):
    # Soporta cabecera PVID o pvid sin depender de mayúsculas
    lower_map = {k.strip().lower(): v for k, v in raw_row.items() if k is not None}

    ck_id = clean_str(lower_map.get("ck_id"))
    lat_num = parse_float(lower_map.get("lat_num"))
    lng_num = parse_float(lower_map.get("lng_num"))
    if not ck_id or lat_num is None or lng_num is None:
        return None

    row = {
        "ck_id": ck_id,
        "pvid": clean_str(lower_map.get("pvid")),
        "rizzi_code": clean_str(lower_map.get("rizzi_code")),
        "wiki_friendly_title": clean_str(lower_map.get("wiki_friendly_title")),
        "lat_num": lat_num,
        "lng_num": lng_num,
        "coord_origen": clean_str(lower_map.get("coord_origen")) or "original",
        "coord_aproximada": parse_bool(lower_map.get("coord_aproximada"), False),
        "coord_nota": clean_str(lower_map.get("coord_nota")),
        "sestiere": clean_str(lower_map.get("sestiere")),
        "parish": clean_str(lower_map.get("parish")),
        "street": clean_str(lower_map.get("street")),
        "street_address": clean_str(lower_map.get("street_address")),
        "location_italian": clean_str(lower_map.get("location_italian")),
        "subtype": clean_str(lower_map.get("subtype")),
        "material": clean_str(lower_map.get("material")),
        "approximate_year": clean_str(lower_map.get("approximate_year")),
        "diameter_cm": clean_str(lower_map.get("diameter_cm")),
        "general_subject": clean_str(lower_map.get("general_subject")),
        "specific_subject": clean_str(lower_map.get("specific_subject")),
        "description_italian": clean_str(lower_map.get("description_italian")),
        "additional_notes_italian": clean_str(lower_map.get("additional_notes_italian")),
        "bibliography_italian": clean_str(lower_map.get("bibliography_italian")),
        "texto_limpio_ficha": clean_str(lower_map.get("texto_limpio_ficha")),
        "image_url": clean_str(lower_map.get("image_url")),
        "image_url_segura": clean_str(lower_map.get("image_url_segura")),
        "image_url_estado": clean_str(lower_map.get("image_url_estado")),
        "missing_in_1987": parse_bool(lower_map.get("missing_in_1987"), False),
        "missing_in_2000": clean_str(lower_map.get("missing_in_2000")),
        "desaparecida_en_2000": parse_bool(lower_map.get("desaparecida_en_2000"), False),
        "texto_con_incidencias": parse_bool(lower_map.get("texto_con_incidencias"), False),
    }
    return {col: row[col] for col in COLUMNS}


def post_batch(supabase_url, service_key, batch):
    endpoint = f"{supabase_url.rstrip('/')}/rest/v1/patere?on_conflict=ck_id"
    payload = json.dumps(batch, ensure_ascii=False).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=payload,
        method="POST",
        headers={
            "apikey": service_key,
            "Authorization": f"Bearer {service_key}",
            "Content-Type": "application/json; charset=utf-8",
            "Prefer": "resolution=merge-duplicates,return=minimal",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} en lote: {body}") from exc


def main():
    supabase_url = os.environ.get("SUPABASE_URL", "").strip()
    service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()

    if not supabase_url or not service_key:
        print("Faltan SUPABASE_URL o SUPABASE_SERVICE_ROLE_KEY en el entorno.", file=sys.stderr)
        sys.exit(1)

    if not CSV_PATH.exists():
        print(f"No encuentro el fichero: {CSV_PATH}", file=sys.stderr)
        sys.exit(1)

    rows = []
    skipped = 0
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for raw in reader:
            norm = normalize_row(raw)
            if norm is None:
                skipped += 1
                continue
            rows.append(norm)

    print(f"Filas válidas preparadas: {len(rows)} (omitidas: {skipped})")

    uploaded = 0
    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i : i + BATCH_SIZE]
        status = post_batch(supabase_url, service_key, batch)
        uploaded += len(batch)
        print(f"Lote {i // BATCH_SIZE + 1}: {len(batch)} filas -> HTTP {status} (acumulado: {uploaded})")

    print("Importación terminada.")


if __name__ == "__main__":
    main()