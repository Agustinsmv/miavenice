import pandas as pd
import os
import time
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut

# --- CONFIGURACIÓN DE RUTAS ---
RAIZ = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
MAESTRO_PATH = os.path.join(RAIZ, "MIAVENICE_DATABASE_ULTIMATE_PLATINUM.csv")
CARPETA_CSV = os.path.join(RAIZ, "datoscsv")

if not os.path.exists(CARPETA_CSV):
    os.makedirs(CARPETA_CSV)

# --- REGLAS DE SEGMENTACIÓN (Rigor de Fondo) ---
REGLAS = {
    "APP_GUIAS_OFICIALES.csv": ['guida', 'guide', 'tour', 'accompagnatore', 'itinerari'],
    "APP_ALOJAMIENTO_TURISTICO.csv": ['apartment', 'hotel', 'locazione', 'b&b', 'bed and breakfast', 'hostel'],
    "APP_TRANSPORTE_PRIVADO.csv": ['stazio', 'gondola', 'taxi', 'pontile'],
    "APP_SERVICIOS_PUBLICOS.csv": ['farmacia', 'ospedale', 'comune', 'polizia', 'carabinieri', 'poste', 'ulss'],
    "APP_PATRIMONIO_CULTURAL.csv": ['museo', 'museum', 'chiesa', 'basilica', 'teatro', 'scuola grande', 'monumento'],
    "APP_GASTRONOMIA_VENECIA.csv": ['ristorante', 'trattoria', 'osteria', 'bacaro', 'cafe', 'gelateria', 'pizzeria'],
    "APP_LANDMARKS_ATRACCIONES.csv": ['ponte', 'bridge', 'piazza', 'campo', 'fondamenta', 'viewpoint'],
    "APP_SERVICIOS_AGUA.csv": ['fontanella', 'drinking_water', 'fuente', 'agua potable']
}

def pipeline_integral_venecia():
    print("=== INICIANDO PIPELINE INTEGRAL MIAVENICE.COM (V7) ===")
    
    # 1. CARGA
    df = pd.read_csv(MAESTRO_PATH, low_memory=False, dtype=str).fillna('N/A')
    
    # 2. ENRIQUECIMIENTO (Geocodificación Inversa)
    geoloc = Nominatim(user_agent="miavenice_master_pipeline")
    mask_vacios = (df['Latitud'] != 'N/A') & (df['Longitud'] != 'N/A') & ((df['Dirección'] == 'N/A') | (df['Sestiere'] == 'N/A'))
    vacios = df[mask_vacios]
    
    print(f"-> Detectados {len(vacios)} registros para enriquecimiento espacial...")
    
    for idx, row in vacios.iterrows():
        try:
            loc = geoloc.reverse((row['Latitud'], row['Longitud']), timeout=10, language='it')
            if loc and loc.raw.get('address'):
                addr = loc.raw['address']
                sestiere = addr.get('city_district', addr.get('suburb', 'N/A'))
                calle = f"{addr.get('road', 'N/A')} {addr.get('house_number', '')}".strip()
                
                df.at[idx, 'Dirección'] = calle
                df.at[idx, 'Sestiere'] = sestiere
            time.sleep(1.1) # Respeto al servidor
        except Exception:
            continue

    # 3. CONSOLIDACIÓN DEL MAESTRO
    df.to_csv(MAESTRO_PATH, index=False, encoding='utf-8-sig')
    print(f"-> Archivo Maestro actualizado y consolidado.")

    # 4. SEGMENTACIÓN QUIRÚRGICA
    df_clean = df.apply(lambda x: x.str.lower())
    for filename, keywords in REGLAS.items():
        mask = pd.Series(False, index=df.index)
        for kw in keywords:
            mask |= df_clean['Nombre'].str.contains(kw, na=False)
            mask |= df_clean['Categoría'].str.contains(kw, na=False)
            mask |= df_clean['Subtipo'].str.contains(kw, na=False)
        
        segmento = df[mask]
        segmento.to_csv(os.path.join(CARPETA_CSV, filename), index=False, encoding='utf-8-sig')
        print(f"   [GEN] {filename}: {len(segmento)} registros.")

    print("\n=== PROCESO FINALIZADO CON RIGOR ABSOLUTO ===")

if __name__ == "__main__":
    pipeline_integral_venecia()