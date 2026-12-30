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

# [NUEVO] Matriz Forense de Valores Nulos
VALORES_NULOS = [
    'N/A', 'n/a', '', 'nan', 'NaN', 'None', 'none',
    'No disponible', 'no disponible',
    'Dirección no especificada', 'dirección no especificada',
    'Direccion no especificada', 'direccion no especificada',
    'Sestiere no especificado', 'sestiere no especificado'
]

def pipeline_integral_v12():
    print("=======================================================")
    print("      INICIANDO PIPELINE DE GEOCODIFICACIÓN V12        ")
    print("=======================================================")
    
    # 1. CARGA DEL MAESTRO
    try:
        # Cargamos todo como string para evitar errores de tipado de pandas
        df = pd.read_csv(MAESTRO_PATH, low_memory=False, dtype=str)
        df = df.fillna('N/A')
    except Exception as e:
        print(f"[ERROR CRÍTICO] No se pudo leer el archivo Maestro: {e}")
        return

    print(f"-> Maestro cargado: {len(df)} registros.")

    # 2. IDENTIFICACIÓN DE VACÍOS (Filtro Robusto de Nulos)
    # Limpiamos espacios en blanco de los extremos para evitar falsos positivos
    dir_clean = df['Dirección'].astype(str).str.strip()
    ses_clean = df['Sestiere'].astype(str).str.strip()
    lat_clean = df['Latitud'].astype(str).str.strip()
    lon_clean = df['Longitud'].astype(str).str.strip()

    mask_vacios = (
        (lat_clean != '') & (~lat_clean.isin(VALORES_NULOS)) &
        (lon_clean != '') & (~lon_clean.isin(VALORES_NULOS)) &
        (
            (dir_clean.isin(VALORES_NULOS)) | 
            (ses_clean.isin(VALORES_NULOS))
        )
    )
    
    indices_a_procesar = df[mask_vacios].index.tolist()
    total_a_procesar = len(indices_a_procesar)
    
    if total_a_procesar == 0:
        print("-> [INFO] No hay registros que necesiten geocodificación.")
    else:
        print(f"-> Detectados {total_a_procesar} registros que requieren consulta al satélite.\n")
        
        geoloc = Nominatim(user_agent="miavenice_core_engine_v12", timeout=10)
        procesados_exito = 0
        
        for i, idx in enumerate(indices_a_procesar, 1):
            nombre = df.at[idx, 'Nombre']
            lat_str = str(df.at[idx, 'Latitud']).strip()
            lon_str = str(df.at[idx, 'Longitud']).strip()
            
            try:
                lat_val = float(lat_str)
                lon_val = float(lon_str)
            except ValueError:
                continue
                
            try:
                ubicacion = geoloc.reverse((lat_val, lon_val), language='it')
                
                if ubicacion and ubicacion.raw.get('address'):
                    addr = ubicacion.raw['address']
                    
                    sestiere_hallado = addr.get('city_district', addr.get('suburb', addr.get('neighbourhood', 'N/A')))
                    calle_hallada = addr.get('road', addr.get('pedestrian', addr.get('footway', 'N/A')))
                    num_hallado = addr.get('house_number', '')
                    
                    direccion_completa = f"{calle_hallada} {num_hallado}".strip()
                    
                    # Sobrescribimos el valor falso por la dirección real
                    df.at[idx, 'Sestiere'] = sestiere_hallado
                    df.at[idx, 'Dirección'] = direccion_completa
                    
                    print(f"[{i}/{total_a_procesar}] [ÉXITO] {nombre} -> {sestiere_hallado} | {direccion_completa}")
                    procesados_exito += 1
                    
            except (GeocoderTimedOut, GeocoderServiceError):
                print(f"[{i}/{total_a_procesar}] [TIMEOUT] El servidor OSM rechazó la conexión.")
            except Exception as e:
                pass
            
            time.sleep(1.2)
            
            # Autoguardado cada 50 registros por seguridad
            if i % 50 == 0:
                print(f"\n   [>> AUTOGUARDADO] Salvando progreso... ({i}/{total_a_procesar})")
                df.to_csv(MAESTRO_PATH, index=False, encoding='utf-8-sig')

        # Guardado final tras geocodificar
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
    print("      PROCESO FINALIZADO CON RIGOR ABSOLUTO            ")
    print("=======================================================")

if __name__ == "__main__":
    pipeline_integral_v12()