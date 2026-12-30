import os
import requests
import zipfile
import io
import pandas as pd

DIRECTORIO_RAIZ = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
CARPETA_GTFS = os.path.join(DIRECTORIO_RAIZ, "gtfs_vaporetto")

# Nueva URL directa del servidor corporativo de ACTV/AVM
GTFS_URL = "https://actv.avmspa.it/sites/default/files/attachments/opendata/navigazione.zip"
ARCHIVO_LOCAL_ZIP = os.path.join(DIRECTORIO_RAIZ, "navigazione.zip")

if not os.path.exists(CARPETA_GTFS):
    os.makedirs(CARPETA_GTFS)

def auditar_transporte_acuatico():
    print("=== INICIANDO DESCARGA Y AUDITORÍA: RED DE VAPORETTO (V2) ===")
    
    zip_procesable = None

    # Intento 1: Descarga directa
    print(f"-> Intentando conexión con el servidor AVM: {GTFS_URL}")
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        respuesta = requests.get(GTFS_URL, headers=headers, timeout=15)
        
        if respuesta.status_code == 200:
            print("  [OK] Descarga automática exitosa.")
            zip_procesable = io.BytesIO(respuesta.content)
        else:
            print(f"  [AVISO] El servidor denegó la descarga automática (Error {respuesta.status_code}).")
    except Exception as e:
        print(f"  [AVISO] Fallo de conexión directa: {e}")

    # Intento 2: Búsqueda de archivo manual (Fallback)
    if not zip_procesable:
        print("\n[MODO MANUAL ACTIVADO]")
        print("El servidor de ACTV está bloqueando scripts. Para mantener el rigor, por favor:")
        print(f"1. Pega este enlace en tu navegador web: {GTFS_URL}")
        print("2. Descarga el archivo 'navigazione.zip'.")
        print(f"3. Guárdalo exactamente en esta carpeta: {DIRECTORIO_RAIZ}")
        input("Pulsa ENTER cuando hayas dejado el archivo ZIP en la carpeta...")
        
        if os.path.exists(ARCHIVO_LOCAL_ZIP):
            zip_procesable = ARCHIVO_LOCAL_ZIP
        else:
            print(f"[ERROR CRÍTICO] No se encuentra el archivo en {ARCHIVO_LOCAL_ZIP}. Abortando.")
            return

    # Extracción y Auditoría
    print("\n-> Extrayendo y analizando datos GTFS...")
    try:
        with zipfile.ZipFile(zip_procesable) as zip_ref:
            zip_ref.extractall(CARPETA_GTFS)
            
        # Análisis de los archivos extraídos
        df_rutas = pd.read_csv(os.path.join(CARPETA_GTFS, "routes.txt"))
        df_paradas = pd.read_csv(os.path.join(CARPETA_GTFS, "stops.txt"))
        df_viajes = pd.read_csv(os.path.join(CARPETA_GTFS, "trips.txt"))
        
        print(f"\n  [✔] LÍNEAS OPERATIVAS: {len(df_rutas)} líneas (Ej: {', '.join(df_rutas['route_short_name'].dropna().head(4).astype(str).tolist())})")
        print(f"  [✔] EMBARCADEROS: {len(df_paradas)} paradas con GPS")
        print(f"  [✔] FRECUENCIAS: {len(df_viajes)} viajes programados")
        
        print("\n=======================================================")
        print("    AUDITORÍA COMPLETADA. DATOS DE VAPORETTO ASEGURADOS. ")
        print("=======================================================")
        
    except Exception as e:
        print(f"[ERROR CRÍTICO] Los datos están corruptos o el formato ha cambiado: {e}")

if __name__ == "__main__":
    auditar_transporte_acuatico()