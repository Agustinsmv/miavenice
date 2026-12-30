import os
import requests
import zipfile
import io
import pandas as pd
import re
from email.utils import parsedate_to_datetime

# =======================================================
# 1. CONFIGURACIÓN DEL ENTORNO DE PRODUCCIÓN
# =======================================================
DIRECTORIO_RAIZ = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
CARPETA_CSV = os.path.join(DIRECTORIO_RAIZ, "datoscsv")

if not os.path.exists(CARPETA_CSV):
    os.makedirs(CARPETA_CSV)

# Directorio abierto oficial de ACTV (Vaporettos)
URL_NAVIGAZIONE = "https://actv.avmspa.it/sites/default/files/attachments/opendata/navigazione/"
HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}

def motor_ingesta_gtfs():
    print("=======================================================")
    print("      INICIANDO MOTOR DE INGESTA GTFS (AVM/ACTV)       ")
    print("=======================================================")
    
    try:
        # 2. EXPLORACIÓN CRONOLÓGICA DEL SERVIDOR ITALIANO
        print("-> Conectando al servidor corporativo de AVM...")
        res_dir = requests.get(URL_NAVIGAZIONE, headers=HEADERS, timeout=15)
        res_dir.raise_for_status()
        
        # Extraer enlaces .zip brutos
        enlaces = re.findall(r'href="([^"]+\.zip)"', res_dir.text)
        archivos = list(set([e.split('/')[-1] for e in enlaces]))
        
        if not archivos:
            print("[ERROR CRÍTICO] El servidor no expone archivos ZIP en este momento.")
            return

        print(f"-> Detectados {len(archivos)} paquetes históricos. Consultando metadatos temporales...")
        
        metadatos = []
        for arc in archivos:
            url_arc = URL_NAVIGAZIONE + arc
            try:
                head_res = requests.head(url_arc, headers=HEADERS, timeout=5)
                fecha_str = head_res.headers.get('Last-Modified')
                if fecha_str:
                    fecha_obj = parsedate_to_datetime(fecha_str)
                    metadatos.append({'archivo': arc, 'url': url_arc, 'fecha': fecha_obj})
            except Exception:
                continue

        # Ordenar por fecha y seleccionar el más reciente
        metadatos.sort(key=lambda x: x['fecha'], reverse=True)
        paquete_actual = metadatos[0]
        
        print(f"\n[¡OBJETIVO FINAJDO!] Paquete más reciente: {paquete_actual['archivo']}")
        print(f"Fecha de modificación oficial: {paquete_actual['fecha'].strftime('%Y-%m-%d %H:%M:%S')}")
        
        # 3. DESCARGA Y EXTRACCIÓN QUIRÚRGICA
        print("\n-> Descargando y extrayendo en memoria (solo stops.txt y routes.txt)...")
        res_zip = requests.get(paquete_actual['url'], headers=HEADERS, timeout=30)
        res_zip.raise_for_status()
        
        with zipfile.ZipFile(io.BytesIO(res_zip.content)) as z:
            # Extraer Paradas (Imbarcaderos)
            with z.open('stops.txt') as f_stops:
                df_stops = pd.read_csv(f_stops)
            
            # Extraer Líneas
            with z.open('routes.txt') as f_routes:
                df_routes = pd.read_csv(f_routes)

        # 4. LIMPIEZA Y PREPARACIÓN PARA MARIADB
        print("-> Formateando matrices para la base de datos...")
        
        # Limpieza de Paradas (Solo necesitamos ID, Nombre, Lat y Lon)
        cols_stops = ['stop_id', 'stop_name', 'stop_lat', 'stop_lon']
        df_stops_clean = df_stops[cols_stops].copy()
        
        # Limpieza de Rutas (Solo necesitamos ID, Nombre Corto y Color)
        cols_routes = ['route_id', 'route_short_name', 'route_long_name', 'route_color']
        # Si route_color no existe en el feed, lo creamos vacío para no romper la tabla SQL
        if 'route_color' not in df_routes.columns:
            df_routes['route_color'] = 'FFFFFF'
            
        df_routes_clean = df_routes[cols_routes].copy()

        # 5. VOLCADO A LA CARPETA DE DESPLIEGUE
        ruta_stops = os.path.join(CARPETA_CSV, "GTFS_VAPORETTO_STOPS.csv")
        ruta_routes = os.path.join(CARPETA_CSV, "GTFS_VAPORETTO_ROUTES.csv")
        
        df_stops_clean.to_csv(ruta_stops, index=False, encoding='utf-8-sig')
        df_routes_clean.to_csv(ruta_routes, index=False, encoding='utf-8-sig')

        print("\n=======================================================")
        print("      INGESTA GTFS COMPLETADA CON ÉXITO                ")
        print("=======================================================")
        print(f"  [✔] {len(df_stops_clean)} Embarcaderos mapeados y guardados.")
        print(f"  [✔] {len(df_routes_clean)} Líneas de navegación registradas.")
        print("=======================================================")

    except Exception as e:
        print(f"\n[FALLO DE INGESTA] El motor encontró un error no recuperable: {str(e)}")

if __name__ == "__main__":
    motor_ingesta_gtfs()