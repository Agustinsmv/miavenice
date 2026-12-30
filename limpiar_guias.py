import csv
import json
import re
from pathlib import Path

src = Path(r"C:\MiaVenice\datoscsv\APP_GUIAS_OFICIALES.csv")
out_json = Path(r"C:\MiaVenice\datoscsv\guias_limpias.json")
out_csv = Path(r"C:\MiaVenice\datoscsv\guias_limpias.csv")

IDIOMAS_CONOCIDOS = [
    "Spagnolo", "Inglese", "Francese", "Tedesco", "Giapponese",
    "Russo", "Serbo-croato", "Serbo", "Cinese", "Arabo", "Portoghese",
    "Italiano", "Olandese", "Polacco", "Coreano", "Greco",
    "Turco", "Rumeno", "Ucraino", "Danese", "Svedese", "Ungherese",
]

# Acepta siglas de provincia veneta al final (VE, PD, TV, BL, VI, VR, RO) con comas/espacios
prov_re = re.compile(r"(?:\s*,?\s*\b(?:VE|PD|TV|BL|VI|VR|RO)\b)+[\s,]*$")
idiomas_group = "|".join(re.escape(i) for i in IDIOMAS_CONOCIDOS)
patron_idiomas = re.compile(
    rf"\b({idiomas_group})(?:\s*,\s*(?:{idiomas_group}))*\s*$",
    re.IGNORECASE,
)
num_prefix_re = re.compile(r"^(\d{3,4})\s+(.+)$")
email_re = re.compile(r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})$")


def reparar_texto(val: str) -> str:
    val = (val or "").strip()
    if not val or val.upper() == "N/A":
        return ""
    if "Ã" in val or "Â" in val:
        for encoding in ("cp1252", "latin-1"):
            try:
                fixed = val.encode(encoding).decode("utf-8")
                if "Ã" not in fixed and "Â" not in fixed:
                    val = fixed
                    break
            except UnicodeError:
                continue
    return val.replace("SÃ­", "Sí").replace("SÃ\xad", "Sí")


def limpiar_email_y_tel(whatsapp: str, email_raw: str):
    tel = reparar_texto(whatsapp)
    email = reparar_texto(email_raw).strip()

    m = email_re.search(email)
    if not m:
        return tel or None, None

    cand = m.group(1)
    if tel:
        tel_digits = re.sub(r"\D", "", tel)
        if tel_digits and cand.startswith(tel_digits):
            cand = cand[len(tel_digits):]
    else:
        m_pref = re.match(r"^(\d{6,15})([A-Za-z].+)$", cand)
        if m_pref:
            tel, cand = m_pref.group(1), m_pref.group(2)

    return tel or None, cand or None


rows = []
with src.open("r", encoding="utf-8-sig", newline="") as f:
    for row in csv.DictReader(f):
        raw_nombre = reparar_texto(row.get("Nombre", ""))
        m_num = num_prefix_re.match(raw_nombre)
        numero_albo = m_num.group(1) if m_num else None
        cuerpo = m_num.group(2).strip() if m_num else raw_nombre

        # 1. Quitar provincias venetas al final (VE, PD, TV, BL...)
        cuerpo = prov_re.sub("", cuerpo).strip(" ,;-")

        # 2. Separar idiomas desde el final
        m_idiomas = patron_idiomas.search(cuerpo)
        if m_idiomas:
            idiomas_txt = m_idiomas.group(0)
            nombre = cuerpo[: m_idiomas.start()].strip(" ,;-")
            idiomas = [i.strip().capitalize() for i in idiomas_txt.split(",") if i.strip()]
        else:
            nombre = cuerpo
            idiomas = []

        telefono, email = limpiar_email_y_tel(row.get("WhatsApp", ""), row.get("Email", ""))
        verificado = reparar_texto(row.get("Verificado", "")) or None
        fuente = reparar_texto(row.get("Fuente", "")) or "BUR_VENETO_PDF"

        rows.append({
            "numero_albo": numero_albo,
            "nombre": nombre,
            "idiomas_raw": ", ".join(idiomas) or None,
            "idiomas": idiomas,
            "telefono": telefono,
            "email": email,
            "verificado": verificado,
            "fuente": fuente,
        })

out_json.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

with out_csv.open("w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(
        f,
        fieldnames=["numero_albo", "nombre", "idiomas_raw", "idiomas", "telefono", "email", "verificado", "fuente"],
    )
    writer.writeheader()
    for r in rows:
        item = dict(r)
        item["idiomas"] = "{" + ",".join(f'"{x}"' for x in r["idiomas"]) + "}"
        writer.writerow(item)

sin_idioma = sum(1 for r in rows if not r["idiomas"])
print(f"Procesados {len(rows)} guías. Sin idioma detectado: {sin_idioma}.")