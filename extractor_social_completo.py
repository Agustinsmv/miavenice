import requests
import pandas as pd
import time
import os

# 1. Configuración
DIRECTORIO_DESTINO = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"

columnas_platinum = [
    'Nombre', 'Categoría', 'Isla', 'Sestiere', 'Cota_Inundacion_cm',
    'Lineas_Vaporetto', 'Latitud', 'Longitud', 'Dirección', 'Fuente',
    'Subtipo', 'Enlace_Reserva', 'Sestiere_Oficial', 'WhatsApp',
    'Redes_Sociales', 'Verificado'
]

OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Coordenadas de barrido (Mestre, Chioggia y Laguna Central)
ZONAS = {
    "Mestre": "45.4600,12.2000,45.5100,12.2700",
    "Chioggia": "45.2000,12.2600,45.2300,12.3000",
    "Venezia_Laguna": "45.3800,12.2800,45.4700,12.4500" 
}

HEADERS = {
    'User-Agent': 'MiaVeniceData_Extractor/2.0 (admin@miavenice.com)'
}

def consulta_tejido_social(bbox):
    """
    Tags de OSM ampliados para incluir mercados, centros de mayores y sindicatos.
    """
    query = f"""
    [out:json][timeout:90];
    (
      /* Cívico, Vecinal y Gremios */
      nwr["office"="association"]({bbox});
      nwr["office"="ngo"]({bbox});
      nwr["office"="union"]({bbox});
      nwr["amenity"="community_centre"]({bbox});
      nwr["club"="community"]({bbox});
      
      /* Acción Social y Tercera Edad */
      nwr["amenity"="social_facility"]({bbox});
      
      /* Mercados y Mercadillos de Barrio */
      nwr["amenity"="marketplace"]({bbox});
      
      /* Sociedades Remeras y Deportivas */
      nwr["club"~"sport|water_sports|rowing"]({bbox});
      nwr["leisure"="sports_centre"]({bbox});
      nwr["leisure"="pitch"]({bbox});
    );
    out center;
    """
    return query

def extraer_tejido(bbox, zona_nombre):
    print(f"\nRastreando el Pulmón Social y Mercados en: {zona_nombre}...")
    query = consulta_tejido_social(bbox)
    
    try:
        response = requests.post(OVERPASS_URL, data={'data': query}, headers=HEADERS, timeout=60)
        response.raise_for_status()
        data = response.json()
    except Exception as e:
        print(f"  [ERROR] Fallo de conexión en {zona_nombre}: {e}")
        return []

    elementos = data.get('elements', [])
    registros = []
    
    for element in elementos:
        tags = element.get('tags', {})
        nombre = tags.get('name')
        
        # Omitimos registros sin nombre oficial
        if not nombre:
            continue
            
        lat = element.get('lat') or element.get('center', {}).get('lat')
        lon = element.get('lon') or element.get('center', {}).get('lon')
        
        if not lat or not lon:
            continue
            
        # CLASIFICACIÓN GRANULAR
        categoria = 'Tejido Cívico'
        subtipo = "Entidad Cívica"
        
        # Identificar Mercados
        if tags.get('amenity') == 'marketplace':
            categoria = 'Comercio Local / Abastecimiento'
            subtipo = "Mercado / Mercadillo"
            
        # Identificar Centros de Mayores / Acción Social
        elif tags.get('amenity') == 'social_facility':
            subtipo = "Atención Social / Centro de Mayores"
            
        # Identificar Sindicatos y ONGs
        elif tags.get('office') == 'union':
            subtipo = "Sindicato / Gremio"
        elif tags.get('office') == 'ngo':
            subtipo = "ONG"
            
        # Identificar Centros Cívicos
        elif tags.get('amenity') == 'community_centre' or tags.get('club') == 'community':
            subtipo = "Centro Cívico / Asociación Vecinal"
            
        # Identificar Deporte y Remo
        elif tags.get('club') or tags.get('leisure'):
            categoria = 'Deporte y Cultura'
            if tags.get('club') in ['water_sports', 'rowing']:
                subtipo = "Sociedad Remera / Náutica"
            else:
                subtipo = "Instalación / Club Deportivo"
            
        # Dirección
        calle = tags.get('addr:street', '')
        numero = tags.get('addr:housenumber', '')
        direccion = f"{calle} {numero}".strip() if calle else "Dirección no especificada"
        
        registros.append([
            nombre, categoria, zona_nombre, zona_nombre, "N/A", 
            "N/A", round(lat, 6), round(lon, 6), direccion, "OSM_Social_Mercados", 
            subtipo, tags.get('website', tags.get('contact:website', 'N/A')), 
            zona_nombre, tags.get('phone', tags.get('contact:phone', 'N/A')), "N/A", "SI"
        ])
        
    print(f"  -> [ÉXITO] {len(registros)} entidades/mercados localizados.")
    return registros

if __name__ == "__main__":
    print("=== EXTRACCIÓN DEL TEJIDO SOCIAL Y MERCADOS (NOIALTRI) ===")
    os.makedirs(DIRECTORIO_DESTINO, exist_ok=True)
    
    datos_totales = []
    
    for zona, bbox in ZONAS.items():
        datos_zona = extraer_tejido(bbox, zona)
        datos_totales.extend(datos_zona)
        
        if zona != list(ZONAS.keys())[-1]:
            print("  Pausa de seguridad anti-bloqueo (15s)...")
            time.sleep(15)
            
    if datos_totales:
        df_social = pd.DataFrame(datos_totales, columns=columnas_platinum)
        df_social.drop_duplicates(subset=['Latitud', 'Longitud', 'Nombre'], inplace=True)
        
        ruta_salida = os.path.join(DIRECTORIO_DESTINO, "Asociaciones_y_Mercados_PLATINUM.csv")
        df_social.to_csv(ruta_salida, index=False, encoding='utf-8-sig')
        
        print(f"\n=== OPERACIÓN COMPLETADA ===")
        print(f"Total extraído (Asociaciones, Mercados, Mayores, Remeras): {len(df_social)}")
        print(f"Archivo blindado en: {ruta_salida}")