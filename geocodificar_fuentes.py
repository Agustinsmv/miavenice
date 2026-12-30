import pandas as pd
import os
import time
try:
    from geopy.geocoders import Nominatim
    from geopy.exc import GeocoderTimedOut
except ImportError:
    print("[ERROR] Falta la librería geopy. Ejecuta: python -m pip install --user geopy")
    exit()

DIRECTORIO_RAIZ = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
ARCHIVO_MAESTRO = os.path.join(DIRECTORIO_RAIZ, "MIAVENICE_DATABASE_ULTIMATE_PLATINUM.csv")
CARPETA_SALIDA = os.path.join(DIRECTORIO_RAIZ, "datoscsv")

if not os.path.exists(CARPETA_SALIDA):
    os.makedirs(CARPETA_SALIDA)

def aislar_y_geocodificar():
    print("=== INICIANDO EXTRACCIÓN Y GEOCODIFICACIÓN INVERSA ===")
    
    # 1. Cargar y aislar las fuentes de agua
    df = pd.read_csv(ARCHIVO_MAESTRO, low_memory=False, dtype=str).fillna('N/A')
    df_clean = df.apply(lambda x: x.str.lower())
    
    mask_agua = (df_clean['Categoría'].str.contains('drinking_water|fontanella|fuente', na=False) |
                 df_clean['Subtipo'].str.contains('drinking_water|water_point', na=False) |
                 df_clean['Nombre'].str.contains('fontanella|agua potable', na=False))
    
    df_fuentes = df[mask_agua].copy()
    print(f"-> Aisladas {len(df_fuentes)} fuentes de agua potable.")
    
    if df_fuentes.empty:
        print("[ERROR] No se detectaron fuentes en el archivo maestro.")
        return

    # 2. Configurar el motor de Geocodificación
    geolocalizador = Nominatim(user_agent="miavenice_etl_engine_v1")
    
    # Preparamos las nuevas columnas
    direcciones_calculadas = []
    sestieri_calculados = []
    
    print("-> Consultando a los satélites (1 segundo de pausa por registro por seguridad API)...")
    
    for indice, fila in df_fuentes.iterrows():
        lat = str(fila['Latitud']).strip()
        lon = str(fila['Longitud']).strip()
        
        direccion_final = "Desconocida"
        sestiere_final = fila.get('Sestiere', 'N/A')
        
        if lat != 'N/A' and lon != 'N/A' and lat != 'nan':
            try:
                # Petición de Geocodificación Inversa
                ubicacion = geolocalizador.reverse((lat, lon), timeout=10, language='it')
                
                if ubicacion and ubicacion.raw.get('address'):
                    dir_raw = ubicacion.raw['address']
                    
                    # Rescate del Sestiere (Suele venir como city_district, suburb o neighbourhood)
                    sestiere_final = dir_raw.get('city_district', dir_raw.get('suburb', dir_raw.get('neighbourhood', sestiere_final)))
                    
                    # Construcción de la dirección (Calle + Número si existe)
                    calle = dir_raw.get('road', dir_raw.get('pedestrian', 'Ubicación sin calle'))
                    numero = dir_raw.get('house_number', '')
                    direccion_final = f"{calle} {numero}".strip()
                    
            except Exception as e:
                print(f"  [AVISO] Timeout en coordenadas {lat}, {lon}")
        
        direcciones_calculadas.append(direccion_final)
        sestieri_calculados.append(sestiere_final)
        time.sleep(1.1) # Respeto de rate limit estricto
        
    # 3. Aplicar los nuevos datos al DataFrame
    df_fuentes['Dirección_Geocodificada'] = direcciones_calculadas
    df_fuentes['Sestiere_Geocodificado'] = sestieri_calculados
    
    # 4. Limpiar forma y guardar
    columnas_finales = ['Nombre', 'Categoría', 'Latitud', 'Longitud', 'Dirección_Geocodificada', 'Sestiere_Geocodificado']
    # Mantener columnas originales si existen, pero priorizar las nuevas
    columnas_guardar = [c for c in columnas_finales if c in df_fuentes.columns]
    
    ruta_salida = os.path.join(CARPETA_SALIDA, "APP_SERVICIOS_AGUA.csv")
    df_fuentes[columnas_guardar].to_csv(ruta_salida, index=False, encoding='utf-8-sig')
    
    print("\n=======================================================")
    print("      GEOCODIFICACIÓN COMPLETADA CON ÉXITO             ")
    print("=======================================================")
    print(f"Archivo guardado en: {ruta_salida}")

if __name__ == "__main__":
    aislar_y_geocodificar()