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

def pipeline_geocodificador_robusto():
    print("=======================================================")
    print("      INICIANDO GEOCODIFICACIÓN FORENSE V8             ")
    print("=======================================================")
    
    # 2. CARGA DEL MAESTRO CON RIGOR
    try:
        df = pd.read_csv(MAESTRO_PATH, low_memory=False, dtype=str).fillna('N/A')
    except Exception as e:
        print(f"[ERROR CRÍTICO] No se pudo leer el archivo Maestro: {e}")
        return

    registros_totales = len(df)
    print(f"-> Maestro cargado: {registros_totales} registros.")

    # 3. IDENTIFICACIÓN DE VACÍOS (Filtro estricto)
    # Tienen GPS pero carecen de Dirección o Sestiere (o están vacíos)
    mask_vacios = (
        (df['Latitud'] != 'N/A') & (df['Latitud'] != '') & (df['Latitud'].notna()) &
        (df['Longitud'] != 'N/A') & (df['Longitud'] != '') & (df['Longitud'].notna()) &
        ((df['Dirección'] == 'N/A') | (df['Dirección'] == '') | 
         (df['Sestiere'] == 'N/A') | (df['Sestiere'] == ''))
    )
    
    indices_a_procesar = df[mask_vacios].index.tolist()
    total_a_procesar = len(indices_a_procesar)
    
    if total_a_procesar == 0:
        print("-> [INFO] No hay registros que necesiten geocodificación. Todos tienen Sestiere y Dirección.")
    else:
        print(f"-> Detectados {total_a_procesar} registros que requieren consulta al satélite.\n")
        
        geoloc = Nominatim(user_agent="miavenice_core_engine_v8", timeout=10)
        procesados_exito = 0
        
        # 4. BUCLE DE EXTRACCIÓN UNO A UNO
        for i, idx in enumerate(indices_a_procesar, 1):
            nombre = df.at[idx, 'Nombre']
            lat_str = str(df.at[idx, 'Latitud']).strip()
            lon_str = str(df.at[idx, 'Longitud']).strip()
            
            try:
                # Verificación matemática para que no pete el script con textos o GPS corruptos
                lat_val = float(lat_str)
                lon_val = float(lon_str)
            except ValueError:
                print(f"[{i}/{total_a_procesar}] [DESCARTADO] {nombre} -> GPS corrupto ({lat_str}, {lon_str})")
                continue
                
            try:
                ubicacion = geoloc.reverse((lat_val, lon_val), language='it')
                
                if ubicacion and ubicacion.raw.get('address'):
                    addr = ubicacion.raw['address']
                    
                    # Lógica extractiva de toponimia veneciana
                    sestiere_hallado = addr.get('city_district', addr.get('suburb', addr.get('neighbourhood', 'N/A')))
                    calle_hallada = addr.get('road', addr.get('pedestrian', addr.get('footway', 'N/A')))
                    num_hallado = addr.get('house_number', '')
                    
                    direccion_completa = f"{calle_hallada} {num_hallado}".strip()
                    
                    # Inyección en el DataFrame en memoria
                    df.at[idx, 'Sestiere'] = sestiere_hallado
                    df.at[idx, 'Dirección'] = direccion_completa
                    
                    print(f"[{i}/{total_a_procesar}] [ÉXITO] {nombre}")
                    print(f"    -> Coordenadas: {lat_val}, {lon_val}")
                    print(f"    -> Asignado : Sestiere {sestiere_hallado} | {direccion_completa}")
                    procesados_exito += 1
                else:
                    print(f"[{i}/{total_a_procesar}] [VACÍO] {nombre} -> El satélite no devolvió toponimia.")
                    
            except (GeocoderTimedOut, GeocoderServiceError):
                print(f"[{i}/{total_a_procesar}] [TIMEOUT] {nombre} -> El servidor OSM rechazó la conexión. Ignorando...")
            except Exception as e:
                print(f"[{i}/{total_a_procesar}] [ERROR] {nombre} -> Fallo inesperado: {str(e)}")
            
            # Respeto estricto del límite de la API (1 petición por segundo)
            time.sleep(1.2)
            
            # Autoguardado de seguridad cada 50 registros procesados
            if i % 50 == 0:
                print(f"\n   [>> AUTOGUARDADO] Salvando progreso en Maestro... ({i}/{total_a_procesar})")
                df.to_csv(MAESTRO_PATH, index=False, encoding='utf-8-sig')
                print("   [>> GUARDADO OK]\n")

        # Guardado Final del Maestro
        print("\n-> Consolidando Maestro en el disco duro...")
        df.to_csv(MAESTRO_PATH, index=False, encoding='utf-8-sig')
        print(f"-> Operación finalizada: {procesados_exito} registros enriquecidos.")

    # 5. SEGMENTACIÓN DE FICHEROS SATÉLITE
    print("\n=======================================================")
    print("      REGENERANDO ARCHIVOS DE SERVICIO PARA LA APP     ")
    print("=======================================================")
    
    df_clean = df.apply(lambda x: x.str.lower() if isinstance(x, str) else x)
    
    for filename, keywords in REGLAS_SEGMENTACION.items():
        mask = pd.Series(False, index=df.index)
        for kw in keywords:
            mask |= df_clean['Nombre'].str.contains(kw, na=False)
            mask |= df_clean['Categoría'].str.contains(kw, na=False)
            mask |= df_clean['Subtipo'].str.contains(kw, na=False)
        
        segmento = df[mask]
        ruta_salida = os.path.join(CARPETA_CSV, filename)
        segmento.to_csv(ruta_salida, index=False, encoding='utf-8-sig')
        print(f"  [✔] {filename}: {len(segmento)} registros actualizados.")

    print("\n=======================================================")
    print("      PIPELINE INTEGRAL COMPLETADO SIN FISURAS         ")
    print("=======================================================")

if __name__ == "__main__":
    pipeline_geocodificador_robusto()