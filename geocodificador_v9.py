import pandas as pd
import os
import time
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError

# =======================================================
# 1. CONFIGURACIÓN DE RUTAS Y CONSTANTES
# =======================================================
DIRECTORIO_RAIZ = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
MAESTRO_PATH = os.path.join(DIRECTORIO_RAIZ, "MIAVENICE_DATABASE_ULTIMATE_PLATINUM.csv")
CARPETA_CSV = os.path.join(DIRECTORIO_RAIZ, "datoscsv")

if not os.path.exists(CARPETA_CSV):
    os.makedirs(CARPETA_CSV)

REGLAS_SEGMENTACION = {
    "APP_GUIAS_OFICIALES.csv": ['guida', 'guide', 'tour', 'accompagnatore', 'itinerari'],
    "APP_ALOJAMIENTO_TURISTICO.csv": ['apartment', 'hotel', 'locazione', 'b&b', 'bed and breakfast', 'hostel'],
    "APP_TRANSPORTE_PRIVADO.csv": ['stazio', 'gondola', 'taxi', 'pontile'],
    "APP_SERVICIOS_PUBLICOS.csv": ['farmacia', 'ospedale', 'comune', 'polizia', 'carabinieri', 'poste', 'ulss'],
    "APP_PATRIMONIO_CULTURAL.csv": ['museo', 'museum', 'chiesa', 'basilica', 'teatro', 'scuola grande', 'monumento'],
    "APP_GASTRONOMIA_VENECIA.csv": ['ristorante', 'trattoria', 'osteria', 'bacaro', 'cafe', 'gelateria', 'pizzeria'],
    "APP_LANDMARKS_ATRACCIONES.csv": ['ponte', 'bridge', 'piazza', 'campo', 'fondamenta', 'viewpoint'],
    "APP_SERVICIOS_AGUA.csv": ['fontanella', 'drinking_water', 'fuente', 'agua potable']
}

def pipeline_integral_v9():
    print("=======================================================")
    print("      INICIANDO PIPELINE DE SEGMENTACIÓN V9            ")
    print("=======================================================")
    
    # 1. CARGA DEL MAESTRO
    try:
        df = pd.read_csv(MAESTRO_PATH, low_memory=False, dtype=str).fillna('N/A')
    except Exception as e:
        print(f"[ERROR CRÍTICO] No se pudo leer el archivo Maestro: {e}")
        return

    print(f"-> Maestro cargado y asegurado: {len(df)} registros.")

    # 2. SEGMENTACIÓN QUIRÚRGICA (CONVERSIÓN DE MINÚSCULAS CORREGIDA)
    print("\n-> Aplicando filtros de segmentación insensibles a mayúsculas...")
    
    # [CORRECCIÓN CRÍTICA] Forzamos todo a string y bajamos a minúsculas de forma segura
    df_clean = df.astype(str).apply(lambda x: x.str.lower())
    
    for filename, keywords in REGLAS_SEGMENTACION.items():
        mask = pd.Series(False, index=df.index)
        for kw in keywords:
            mask |= df_clean['Nombre'].str.contains(kw, na=False)
            mask |= df_clean['Categoría'].str.contains(kw, na=False)
            mask |= df_clean['Subtipo'].str.contains(kw, na=False)
        
        segmento = df[mask]
        ruta_salida = os.path.join(CARPETA_CSV, filename)
        segmento.to_csv(ruta_salida, index=False, encoding='utf-8-sig')
        print(f"  [✔] {filename}: {len(segmento)} registros asegurados.")

    print("\n=======================================================")
    print("      ARCHIVOS SATÉLITE RESTAURADOS CON ÉXITO          ")
    print("=======================================================")

if __name__ == "__main__":
    pipeline_integral_v9()