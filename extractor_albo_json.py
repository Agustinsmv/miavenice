import requests
import re
import json
import pandas as pd
import os

# 1. Configuración
DIRECTORIO_DESTINO = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
URL_BASE = "https://www.comune.venezia.it/it/content/pubblicazioni-albo-associazioni"

# Simulamos navegador para evitar bloqueos
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36'
}

columnas_platinum = [
    'Nombre', 'Categoría', 'Isla', 'Sestiere', 'Cota_Inundacion_cm',
    'Lineas_Vaporetto', 'Latitud', 'Longitud', 'Dirección', 'Fuente',
    'Subtipo', 'Enlace_Reserva', 'Sestiere_Oficial', 'WhatsApp',
    'Redes_Sociales', 'Verificado'
]

def extraer_matriz_oculta():
    print("=== INICIANDO EXTRACCIÓN PROFUNDA DE JAVASCRIPT (JSON) ===")
    os.makedirs(DIRECTORIO_DESTINO, exist_ok=True)
    
    try:
        print(f"Conectando a {URL_BASE}...")
        respuesta = requests.get(URL_BASE, headers=HEADERS, timeout=30)
        respuesta.raise_for_status()
        html = respuesta.text
        
        print("Analizando el código fuente en busca de la matriz 'tableData'...")
        
        # Expresión regular para capturar absolutamente todo lo que hay dentro de los corchetes [] de la variable
        match = re.search(r'var tableData\s*=\s*(\[.*?\]);', html, re.DOTALL | re.IGNORECASE)
        
        if not match:
            print("[ERROR CRÍTICO] No se encontró la variable JavaScript en el código fuente.")
            return
            
        # Extraemos el texto JSON y lo convertimos a un diccionario nativo de Python
        json_crudo = match.group(1)
        datos_oficiales = json.loads(json_crudo)
        
        total_registros = len(datos_oficiales)
        print(f"\n¡BINGO! Se han interceptado {total_registros} registros oficiales en la memoria interna.")
        print("Inyectando datos en la estructura PLATINUM...")
        
        registros_procesados = []
        
        for item in datos_oficiales:
            nombre = str(item.get("denominazione", "")).strip()
            if not nombre or nombre == 'None':
                continue
                
            # Limpieza y clasificación
            attivita = str(item.get("attivita", "Tejido Cívico")).strip()
            categoria = attivita.split(". ")[-1] if ". " in attivita else attivita
            
            municipalita = str(item.get("municipalita", "Venezia")).title()
            indirizzo = str(item.get("indirizzo", "Dirección no detallada")).strip()
            scopo = str(item.get("scopo", "Asociación")).strip()
            email = str(item.get("email", "N/A")).strip()
            sito = str(item.get("sito", "N/A")).strip()
            
            # Verificamos si la asociación ha cerrado legalmente
            cessazione = item.get("dataCessazione")
            estado_legal = "SI (Activa)" if not cessazione else f"CESSATA el {cessazione}"
            
            registros_procesados.append([
                nombre, 
                categoria, 
                municipalita, 
                municipalita, 
                "N/A", # Cota inundación
                "N/A", # Vaporetto
                "N/A", # Latitud (Se cruzará luego con OSM)
                "N/A", # Longitud (Se cruzará luego con OSM)
                indirizzo, 
                "Albo_Comunale_Web_JS", 
                scopo[:150], # Limitamos la longitud de la descripción
                sito, 
                municipalita, 
                "N/A", 
                email if email != 'None' else "N/A", 
                estado_legal
            ])
            
        # Guardado del archivo definitivo
        df = pd.DataFrame(registros_procesados, columns=columnas_platinum)
        
        # Opcional: Filtrar para quedarnos solo con las activas (descomentar la siguiente línea si lo deseas)
        # df = df[df['Verificado'] == "SI (Activa)"]
        
        ruta_salida = os.path.join(DIRECTORIO_DESTINO, "Albo_Oficial_Completo_PLATINUM.csv")
        df.to_csv(ruta_salida, index=False, encoding='utf-8-sig')
        
        print("\n=== ÉXITO ABSOLUTO ===")
        print(f"Archivo maestro generado con {len(df)} asociaciones gubernamentales.")
        print(f"Ruta: {ruta_salida}")
        
    except Exception as e:
        print(f"\n[ERROR TÉCNICO] Ocurrió un fallo durante el proceso: {e}")

if __name__ == "__main__":
    extraer_matriz_oculta()