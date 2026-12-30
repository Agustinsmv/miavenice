import requests
import json
import os

# 1. Directorio destino específico (Zona de Cuarentena/Supervisión)
DIRECTORIO_DESTINO = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia\dat_venecia"

# API oficial CKAN del Comune di Venezia
CKAN_URL = "https://dati.venezia.it/api/3/action/package_search"

# Diccionario con los términos exactos de los catálogos
catalogos_objetivo = {
    "Asociaciones_Oficiales": "albo-comunale-delle-associazioni",
    "Numeros_Civici_Coordenadas": "numeri-civici",
    "Farmacias": "farmacie",
    "Mercados": "mercati",
    "Sedes_Comunales": "sedi-comunali",
    "Transporte_Paradas": "fermate-del-trasporto-pubblico"
}

def descargar_datos_comune():
    print(f"--- PROTOCOLO DE EXTRACCIÓN GUBERNAMENTAL ---")
    
    # 2. Creación segura de la carpeta de destino
    try:
        os.makedirs(DIRECTORIO_DESTINO, exist_ok=True)
        print(f"Directorio de supervisión verificado/creado en: {DIRECTORIO_DESTINO}\n")
    except Exception as e:
        print(f"Error crítico al crear la carpeta: {e}")
        return

    print("Iniciando conexión directa con la API CKAN...\n")
    
    for nombre_archivo, query in catalogos_objetivo.items():
        print(f"Buscando catálogo: {query}...")
        try:
            # Consultamos la base de datos del Ayuntamiento
            response = requests.get(f"{CKAN_URL}?q={query}", timeout=20)
            response.raise_for_status()
            data = response.json()
            
            if data.get("success") and data["result"]["results"]:
                # Tomamos el registro oficial
                dataset = data["result"]["results"][0]
                recursos = dataset.get("resources", [])
                
                # Buscamos específicamente el enlace al archivo CSV
                csv_url = None
                for res in recursos:
                    if res.get("format", "").upper() == "CSV":
                        csv_url = res.get("url")
                        break
                
                # Si existe el CSV, lo descargamos en la ruta específica
                if csv_url:
                    print(f"  -> Archivo CSV localizado. Descargando...")
                    csv_response = requests.get(csv_url)
                    
                    # 3. Guardado en la ruta absoluta especificada
                    nombre_final = f"Comune_{nombre_archivo}.csv"
                    ruta_completa = os.path.join(DIRECTORIO_DESTINO, nombre_final)
                    
                    with open(ruta_completa, "wb") as f:
                        f.write(csv_response.content)
                    print(f"  [ÉXITO] Guardado: {nombre_final}\n")
                else:
                    print(f"  [AVISO] No se encontró formato CSV público.\n")
            else:
                print(f"  [AVISO] No se encontraron resultados.\n")
                
        except Exception as e:
            print(f"  [ERROR TÉCNICO] Fallo en la conexión: {e}\n")

    print(f"--- EXTRACCIÓN FINALIZADA ---")
    print(f"Puedes revisar los archivos en: {DIRECTORIO_DESTINO}")

if __name__ == "__main__":
    descargar_datos_comune()