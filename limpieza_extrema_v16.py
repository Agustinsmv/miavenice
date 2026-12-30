import pandas as pd
import os
import re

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

def limpieza_extrema_v16():
    print("=======================================================")
    print("      INICIANDO CIRUGÍA DE LIMPIEZA EXTREMA (V16)      ")
    print("      (Fusión de Números Huérfanos y Nombres Genéricos)")
    print("=======================================================")
    
    try:
        df = pd.read_csv(MAESTRO_PATH, low_memory=False, dtype=str).fillna('N/A')
    except Exception as e:
        print(f"[ERROR CRÍTICO] No se pudo leer el archivo Maestro: {e}")
        return

    print(f"-> Maestro cargado: {len(df)} registros.")

    # 1. EXPRESIONES REGULARES FORENSES
    # Atrapa celdas que SOLO contengan números (y opcionalmente una letra, ej: 15A)
    patron_numero_aislado = re.compile(r'^\s*(\d+[A-Za-z]?)\s*$', re.IGNORECASE)
    
    # Atrapa celdas que digan "Venecia", "Venezia", "Venezia, Italia", ignorando espacios
    patron_solo_venecia = re.compile(r'^\s*(venezia|venecia)[\s,italia]*$', re.IGNORECASE)
    
    corregidos_numeros = 0
    corregidos_venecia = 0
    
    for idx, row in df.iterrows():
        direccion_actual = str(row['Dirección']).strip()
        sestiere_actual = str(row['Sestiere']).strip()
        
        # Verificamos que el Sestiere sea un dato válido para poder fusionarlo
        sestiere_valido = sestiere_actual not in ['N/A', '', 'No disponible', 'Sestiere desconocido']
        
        # CASO 1: Número Huérfano
        match_num = patron_numero_aislado.match(direccion_actual)
        if match_num and sestiere_valido:
            numero = match_num.group(1)
            direccion_legal = f"{sestiere_actual} {numero}"
            df.at[idx, 'Dirección'] = direccion_legal
            corregidos_numeros += 1
            continue # Pasamos al siguiente registro
            
        # CASO 2: "Venecia" Genérico
        match_ven = patron_solo_venecia.match(direccion_actual)
        if match_ven:
            if sestiere_valido:
                direccion_legal = f"Ubicación en {sestiere_actual} (Sin número cívico)"
            else:
                direccion_legal = "Coordenada sin dirección postal"
            
            df.at[idx, 'Dirección'] = direccion_legal
            corregidos_venecia += 1

    print(f"\n-> Cirugía finalizada:")
    print(f"   [✔] {corregidos_numeros} números huérfanos ensamblados con su Sestiere.")
    print(f"   [✔] {corregidos_venecia} etiquetas genéricas de 'Venecia' purgadas.")
    
    if (corregidos_numeros + corregidos_venecia) > 0:
        print("\n-> Consolidando Maestro en el disco duro...")
        df.to_csv(MAESTRO_PATH, index=False, encoding='utf-8-sig')

        # 2. SEGMENTACIÓN QUIRÚRGICA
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
    print("      PURGA DE METADATOS INÚTILES FINALIZADA           ")
    print("=======================================================")

if __name__ == "__main__":
    limpieza_extrema_v16()