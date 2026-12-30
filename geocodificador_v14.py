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
    "APP_GUIAS_OFICIALES.csv": ['guida turistica', 'tour guide', 'accompagnatore turistico', 'bur_veneto'],
    "APP_ALOJAMIENTO_TURISTICO.csv": ['apartment', 'hotel', 'locazione', 'b&b', 'bed and breakfast', 'hostel', 'guest_house'],
    "APP_TRANSPORTE_PRIVADO.csv": ['stazio', 'gondola', 'taxi acqueo', 'pontile taxi'],
    "APP_SERVICIOS_PUBLICOS.csv": ['farmacia', 'ospedale', 'polizia', 'carabinieri', 'poste', 'ulss', 'municipio', 'townhall'],
    "APP_PATRIMONIO_CULTURAL.csv": ['museo', 'museum', 'chiesa', 'basilica', 'teatro', 'scuola grande', 'monumentostorico'],
    "APP_GASTRONOMIA_VENECIA.csv": ['ristorante', 'trattoria', 'osteria', 'bacaro', 'cafe', 'gelateria', 'pizzeria'],
    "APP_LANDMARKS_ATRACCIONES.csv": ['ponte', 'bridge', 'piazza', 'campo', 'fondamenta', 'viewpoint'],
    "APP_SERVICIOS_AGUA.csv": ['fontanella', 'drinking_water', 'fuente', 'agua potable']
}

VALORES_NULOS = [
    'N/A', 'n/a', '', 'nan', 'NaN', 'None', 'none',
    'No disponible', 'no disponible',
    'Dirección no especificada', 'dirección no especificada',
    'Sestiere no especificado', 'sestiere no especificado'
]

def pipeline_geocodificacion_directa_v14():
    print("=======================================================")
    print("      INICIANDO GEOCODIFICACIÓN DIRECTA V14            ")
    print("      (Conversión de Dirección a Coordenadas GPS)      ")
    print("=======================================================")
    
    try:
        df = pd.read_csv(MAESTRO_PATH, low_memory=False, dtype=str)
        df = df.fillna('N/A')
    except Exception as e:
        print(f"[ERROR CRÍTICO] No se pudo leer el archivo Maestro: {e}")
        return

    print(f"-> Maestro cargado: {len(df)} registros.")

    # 1. IDENTIFICACIÓN DE VACÍOS ESPACIALES (Faltan Lat/Lon pero HAY Dirección)
    lat_clean = df['Latitud'].astype(str).str.strip()
    lon_clean = df['Longitud'].astype(str).str.strip()
    dir_clean = df['Dirección'].astype(str).str.strip()
    ses_clean = df['Sestiere'].astype(str).str.strip()

    mask_sin_gps = (
        (lat_clean.isin(VALORES_NULOS) | lon_clean.isin(VALORES_NULOS)) &
        (~dir_clean.isin(VALORES_NULOS))
    )
    
    indices_a_procesar = df[mask_sin_gps].index.tolist()
    total_a_procesar = len(indices_a_procesar)
    
    if total_a_procesar == 0:
        print("-> [INFO] Integridad espacial perfecta. No hay registros sin GPS con dirección conocida.")
    else:
        print(f"-> Detectados {total_a_procesar} registros que requieren cálculo de coordenadas.\n")
        
        # Aumentamos el timeout para búsquedas de texto complejas
        geoloc = Nominatim(user_agent="miavenice_forward_engine_v14", timeout=15)
        procesados_exito = 0
        
        for i, idx in enumerate(indices_a_procesar, 1):
            nombre = df.at[idx, 'Nombre']
            direccion = df.at[idx, 'Dirección']
            sestiere = df.at[idx, 'Sestiere']
            
            # Construimos la query blindada para Venecia
            query_busqueda = f"{direccion}, "
            if sestiere not in VALORES_NULOS and "desconocido" not in sestiere.lower():
                query_busqueda += f"{sestiere}, "
            query_busqueda += "Venezia, Italia"
            
            try:
                # Ejecutamos Geocodificación Directa
                ubicacion = geoloc.geocode(query_busqueda, exactly_one=True)
                
                if ubicacion:
                    df.at[idx, 'Latitud'] = str(ubicacion.latitude)
                    df.at[idx, 'Longitud'] = str(ubicacion.longitude)
                    
                    print(f"[{i}/{total_a_procesar}] [ÉXITO] {nombre}")
                    print(f"    Query: {query_busqueda}")
                    print(f"    GPS Asignado: {ubicacion.latitude}, {ubicacion.longitude}")
                    procesados_exito += 1
                else:
                    # Intento secundario: Sin el Sestiere por si confunde al motor
                    query_secundaria = f"{direccion}, Venezia, Italia"
                    ubicacion_sec = geoloc.geocode(query_secundaria, exactly_one=True)
                    if ubicacion_sec:
                        df.at[idx, 'Latitud'] = str(ubicacion_sec.latitude)
                        df.at[idx, 'Longitud'] = str(ubicacion_sec.longitude)
                        print(f"[{i}/{total_a_procesar}] [ÉXITO SECUNDARIO] {nombre} -> {ubicacion_sec.latitude}, {ubicacion_sec.longitude}")
                        procesados_exito += 1
                        
                    else:
                        print(f"[{i}/{total_a_procesar}] [VACÍO] {nombre} -> Satélite no encuentra la calle: {query_busqueda}")
                    
            except (GeocoderTimedOut, GeocoderServiceError):
                print(f"[{i}/{total_a_procesar}] [TIMEOUT] Salto por saturación del servidor.")
            except Exception as e:
                print(f"[{i}/{total_a_procesar}] [ERROR] {str(e)}")
            
            # Respeto estricto a las políticas de uso de OpenStreetMap
            time.sleep(1.5)
            
            # Autoguardado de seguridad
            if i % 30 == 0:
                print(f"\n   [>> AUTOGUARDADO] Salvando coordenadas... ({i}/{total_a_procesar})")
                df.to_csv(MAESTRO_PATH, index=False, encoding='utf-8-sig')

        print("\n-> Consolidando Maestro en el disco duro...")
        df.to_csv(MAESTRO_PATH, index=False, encoding='utf-8-sig')

    # 3. SEGMENTACIÓN QUIRÚRGICA
    print("\n=======================================================")
    print("      REGENERANDO ARCHIVOS SATÉLITE (CSVs)             ")
    print("=======================================================")
    
    df_clean = df.astype(str).apply(lambda x: x.str.lower())
    
    for filename, keywords in REGLAS_SEGMENTACION.items():
        mask = pd.Series(False, index=df.index)
        for kw in keywords:
            mask |= df_clean['Nombre'].str.contains(kw, na=False)
            mask |= df_clean['Categoría'].str.contains(kw, na=False)
            mask |= df_clean['Subtipo'].str.contains(kw, na=False)
            if 'Fuente' in df_clean.columns:
                mask |= df_clean['Fuente'].str.contains(kw, na=False)
        
        segmento = df[mask]
        ruta_salida = os.path.join(CARPETA_CSV, filename)
        segmento.to_csv(ruta_salida, index=False, encoding='utf-8-sig')
        print(f"  [✔] {filename}: {len(segmento)} registros asegurados.")

    print("\n=======================================================")
    print("      GEOCODIFICACIÓN DIRECTA FINALIZADA               ")
    print("=======================================================")

if __name__ == "__main__":
    pipeline_geocodificacion_directa_v14()