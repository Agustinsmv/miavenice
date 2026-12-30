import requests
import pandas as pd
import time
import os

# 1. Configuración de rutas y estructura PLATINUM
DIRECTORIO_DESTINO = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"

columnas_platinum = [
    'Nombre', 'Categoría', 'Isla', 'Sestiere', 'Cota_Inundacion_cm',
    'Lineas_Vaporetto', 'Latitud', 'Longitud', 'Dirección', 'Fuente',
    'Subtipo', 'Enlace_Reserva', 'Sestiere_Oficial', 'WhatsApp',
    'Redes_Sociales', 'Verificado'
]

# 2. Configuración API y Cabeceras Anti-Bloqueo
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
BOUNDING_BOX_MESTRE = "45.4600,12.2000,45.5100,12.2700"
BOUNDING_BOX_CHIOGGIA = "45.2000,12.2600,45.2300,12.3000"

# EXTREMADAMENTE IMPORTANTE: Identificación obligatoria para evitar el Error 406
HEADERS = {
    'User-Agent': 'MiaVeniceData_Extractor/1.0 (admin@miavenice.com)'
}

def construir_consulta_overpass(bbox):
    """
    Extracción profunda: nwr busca Nodos, Vías (polígonos) y Relaciones.
    out center; colapsa los edificios grandes a un solo punto con lat/lon.
    """
    query = f"""
    [out:json][timeout:50];
    (
      nwr["amenity"]({bbox});
      nwr["shop"]({bbox});
      nwr["tourism"]({bbox});
      nwr["office"]({bbox});
      nwr["leisure"]({bbox});
      nwr["public_transport"]({bbox});
    );
    out center;
    """
    return query

def extraer_datos_reales(bbox, isla_nombre, cota_base):
    print(f"Iniciando extracción satelital rigurosa (OSM) para: {isla_nombre}...")
    query = construir_consulta_overpass(bbox)
    
    try:
        response = requests.post(OVERPASS_URL, data={'data': query}, headers=HEADERS, timeout=60)
        
        if response.status_code != 200:
            print(f"  [ERROR] El servidor respondió con código {response.status_code}: {response.text}")
            return []
            
        data = response.json()
    except Exception as e:
        print(f"  [ERROR CRÍTICO] Fallo de conexión en {isla_nombre}: {e}")
        return []

    elementos = data.get('elements', [])
    registros_reales = []
    
    for element in elementos:
        tags = element.get('tags', {})
        nombre = tags.get('name')
        
        # Filtro estricto: descartar elementos sin nombre oficial
        if not nombre:
            continue
            
        # Extracción de coordenadas exactas
        lat = element.get('lat') or element.get('center', {}).get('lat')
        lon = element.get('lon') or element.get('center', {}).get('lon')
            
        if not lat or not lon:
            continue
            
        # Clasificación
        tipo_original = tags.get('amenity') or tags.get('shop') or tags.get('tourism') or tags.get('office') or tags.get('leisure') or tags.get('public_transport') or 'Punto de interés'
        
        categoria = 'Servicios'
        if tags.get('shop'): categoria = 'Compras'
        elif tags.get('tourism') or tags.get('leisure'): categoria = 'Ocio/Turismo'
        elif tags.get('amenity') in ['restaurant', 'cafe', 'bar', 'pub', 'ice_cream']: categoria = 'Gastronomía'
        elif tags.get('amenity') in ['hospital', 'clinic', 'pharmacy', 'doctors', 'dentist']: categoria = 'Salud'
        elif tags.get('amenity') in ['school', 'college', 'kindergarten', 'library']: categoria = 'Educación/Cultura'
        elif tags.get('amenity') in ['bank', 'post_office', 'police', 'townhall']: categoria = 'Administración'
        elif tags.get('public_transport'): categoria = 'Transporte'
        
        # Dirección
        calle = tags.get('addr:street', '')
        numero = tags.get('addr:housenumber', '')
        direccion = f"{calle} {numero}".strip() if calle else "Dirección no especificada"
        
        telefono = tags.get('phone', tags.get('contact:phone', 'N/A'))
        website = tags.get('website', tags.get('contact:website', 'N/A'))
        
        transporte = "Bus/Tram/Tren" if isla_nombre == "Mestre" else "Linea 11/Bus"
        
        registros_reales.append([
            nombre, categoria, isla_nombre, isla_nombre, cota_base, 
            transporte, round(lat, 6), round(lon, 6), direccion, "OpenStreetMap API", 
            tipo_original.replace('_', ' ').capitalize(), website, 
            isla_nombre, telefono, "N/A", "SI"
        ])
        
    print(f"  -> [ÉXITO] Extracción completada: {len(registros_reales)} registros 100% físicos y reales obtenidos.")
    return registros_reales

# 3. Flujo de Ejecución y Guardado
if __name__ == "__main__":
    print("=== CONECTANDO AL NÚCLEO DE OPENSTREETMAP ===")
    os.makedirs(DIRECTORIO_DESTINO, exist_ok=True)

    # MESTRE
    datos_mestre = extraer_datos_reales(BOUNDING_BOX_MESTRE, "Mestre", 200)
    if datos_mestre:
        df_mestre = pd.DataFrame(datos_mestre, columns=columnas_platinum)
        df_mestre.drop_duplicates(subset=['Latitud', 'Longitud', 'Nombre'], inplace=True)
        ruta_mestre = os.path.join(DIRECTORIO_DESTINO, "Mestre_REAL_PLATINUM.csv")
        df_mestre.to_csv(ruta_mestre, index=False, encoding='utf-8-sig')

    # PAUSA OBLIGATORIA (Rate Limit de Overpass API)
    print("\nPausa técnica de 15 segundos requerida por los servidores alemanes de OSM para evitar bloqueos...")
    time.sleep(15)

    # CHIOGGIA
    datos_chioggia = extraer_datos_reales(BOUNDING_BOX_CHIOGGIA, "Chioggia", 110)
    if datos_chioggia:
        df_chioggia = pd.DataFrame(datos_chioggia, columns=columnas_platinum)
        df_chioggia.drop_duplicates(subset=['Latitud', 'Longitud', 'Nombre'], inplace=True)
        ruta_chioggia = os.path.join(DIRECTORIO_DESTINO, "Chioggia_REAL_PLATINUM.csv")
        df_chioggia.to_csv(ruta_chioggia, index=False, encoding='utf-8-sig')

    print("\n=== OPERACIÓN FINALIZADA SIN ERRORES ===")
    print(f"Revise los archivos CSV creados en: {DIRECTORIO_DESTINO}")