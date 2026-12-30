import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

JSON_PATH = Path(r"C:\MiaVenice\datoscsv\guias_limpias.json")
SUPABASE_URL = os.environ["SUPABASE_URL"].rstrip("/")
SERVICE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]


def normalizar_whatsapp(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("0039"):
        digits = digits[2:]
    if digits.startswith("39") and len(digits) in (11, 12):
        return digits
    if digits.startswith("3") and len(digits) in (9, 10):
        return f"39{digits}"
    return None


def patch_whatsapp(codigo_burv: str, whatsapp: str | None) -> int:
    query = urllib.parse.urlencode({"codigo_burv": f"eq.{codigo_burv}"})
    url = f"{SUPABASE_URL}/rest/v1/guias_oficiales?{query}"
    payload = json.dumps({"whatsapp": whatsapp}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="PATCH",
        headers={
            "apikey": SERVICE_KEY,
            "Authorization": f"Bearer {SERVICE_KEY}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.status


def main() -> None:
    guias = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    actualizados = 0
    descartados = 0

    for g in guias:
        codigo = (g.get("numero_albo") or "").strip()
        if not codigo:
            continue
        wa = normalizar_whatsapp(g.get("telefono"))
        if wa:
            actualizados += 1
        else:
            descartados += 1
        patch_whatsapp(codigo, wa)

    print(f"Listo. Con WhatsApp válido: {actualizados} | Sin móvil/descartados: {descartados}")


if __name__ == "__main__":
    main()