import re
import json
import pandas as pd
import os

# 1. Configuración de rutas
DIRECTORIO = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
ARCHIVO_HTML = "albo.html"
ARCHIVO_SALIDA = "Albo_Oficial_Completo_PLATINUM.csv"

# 2. Estructura maestra
columnas_platinum = [
    'Nombre', 'Categoría', 'Isla', 'Sestiere', 'Cota_Inundacion_cm',
    'Lineas_Vaporetto', 'Latitud', 'Longitud', 'Dirección', 'Fuente',
    'Subtipo', 'Enlace_Reserva', 'Sestiere_Oficial', 'WhatsApp',
    'Redes_Sociales', 'Verificado'
]

def procesar_archivo_local():
    print("=== INICIANDO EXTRACCIÓN DESDE ARCHIVO LOCAL (OFFLINE) ===")
    ruta_html = os.path.join(DIRECTORIO, ARCHIVO_HTML)
    
    if not os.path.exists(ruta_html):
        print(f"[ERROR CRÍTICO] No se encuentra el archivo {ARCHIVO_HTML} en la ruta:\n{ruta_html}")
        return

    # Leemos el archivo físico
    print("-> Leyendo el archivo HTML...")
    try:
        with open(ruta_html, 'r', encoding='utf-8', errors='ignore') as f:
            html = f.read()
    except Exception as e:
        print(f"[ERROR] Fallo al leer el archivo: {e}")
        return

    print("-> Buscando la matriz de datos oculta (JSON)...")
    
    # Expresión regular robusta (ignora espacios y saltos de línea hasta el punto y coma)
    match = re.search(r'var\s+tableData\s*=\s*(\[.*?\])\s*;', html, re.DOTALL | re.IGNORECASE)
    
    if not match:
        print("[ERROR CRÍTICO] No se encontró la matriz en el archivo local.")
        print("Solución: Asegúrate de que el archivo se guardó correctamente. Puedes abrir 'albo.html' con el Bloc de notas y buscar el texto 'var tableData =' para comprobar si está ahí.")
        return
        
    json_crudo = match.group(1)
    
    try:
        datos_oficiales = json.loads(json_crudo)
    except json.JSONDecodeError as e:
        print(f"[ERROR] El bloque de datos está corrupto y no se puede descifrar: {e}")
        return

    print(f"\n¡BINGO! Se han extraído {len(datos_oficiales)} registros oficiales del Ayuntamiento.")
    print("-> Inyectando datos en la estructura PLATINUM y filtrando las entidades cerradas...")
    
    registros_procesados = []
    for item in datos_oficiales:
        nombre = str(item.get("denominazione", "")).strip()
        if not nombre or nombre.lower() == 'none':
            continue
            
        # Limpieza de categorías burocráticas
        attivita = str(item.get("attivita", "Tejido Cívico")).strip()
        categoria = attivita.split(". ")[-1] if ". " in attivita else attivita
        if categoria.lower() == 'none' or not categoria: 
            categoria = "Tejido Cívico"
        
        municipalita = str(item.get("municipalita", "Venezia")).title()
        if municipalita.lower() == 'none' or not municipalita: 
            municipalita = "Venezia/Laguna"
        
        indirizzo = str(item.get("indirizzo", "Dirección no detallada")).strip()
        if indirizzo.lower() == 'none' or not indirizzo: 
            indirizzo = "Dirección no detallada"
            
        scopo = str(item.get("scopo", "Asociación")).strip()
        if scopo.lower() == 'none' or not scopo: 
            scopo = "Entidad Cívica"
            
        email = str(item.get("email", "N/A")).strip()
        sito = str(item.get("sito", "N/A")).strip()
        
        # Filtro de estado legal (Comprobamos si fue dada de baja)
        cessazione = item.get("dataCessazione")
        estado_legal = "SI (Activa)" if not cessazione else f"CESSATA el {cessazione}"
        
        registros_procesados.append([
            nombre, categoria, municipalita, municipalita, "N/A", "N/A", 
            "N/A", "N/A", indirizzo, "Albo_Comunale_Local", 
            scopo[:150], sito if sito.lower() != 'none' else "N/A", 
            municipalita, "N/A", email if email.lower() != 'none' else "N/A", 
            estado_legal
        ])
        
    df = pd.DataFrame(registros_procesados, columns=columnas_platinum)
    
    # Nos quedamos estrictamente con las asociaciones que NO han cerrado
    df_activas = df[df['Verificado'] == "SI (Activa)"]
    
    ruta_salida = os.path.join(DIRECTORIO, ARCHIVO_SALIDA)
    df_activas.to_csv(ruta_salida, index=False, encoding='utf-8-sig')
    
    print("\n=== ÉXITO ABSOLUTO ===")
    print(f"Archivo guardado con {len(df_activas)} asociaciones ACTIVAS reales.")
    print(f"Ruta: {ruta_salida}")

if __name__ == "__main__":
    procesar_archivo_local()