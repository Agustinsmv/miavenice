import pandas as pd
import os
import glob

# 1. Configuración Estricta de Rutas
DIRECTORIO_RAIZ = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
CARPETA_SALIDA = os.path.join(DIRECTORIO_RAIZ, "datoscsv")

if not os.path.exists(CARPETA_SALIDA):
    os.makedirs(CARPETA_SALIDA)

def cargar_seguro(ruta):
    """Módulo de contingencia para lectura de CSV históricos"""
    try:
        return pd.read_csv(ruta, encoding='utf-8', on_bad_lines='skip', low_memory=False, dtype=str)
    except:
        try:
            return pd.read_csv(ruta, encoding='latin1', on_bad_lines='skip', low_memory=False, dtype=str)
        except:
            return pd.DataFrame()

def rescate_historico_guias():
    print("=== INICIANDO PROTOCOLO DE RESCATE: GUÍAS TURÍSTICOS OFICIALES ===")
    os.chdir(DIRECTORIO_RAIZ)
    
    todos_los_csv = glob.glob("*.csv")
    lista_guias = []
    
    print(f"-> Escaneando {len(todos_los_csv)} archivos históricos en busca de profesionales...")

    for archivo in todos_los_csv:
        df = cargar_seguro(archivo)
        if df.empty: continue
            
        # Normalizamos nombres de columnas para la búsqueda
        cols_lower = {col: str(col).lower().strip() for col in df.columns}
        col_nombre = next((c for c, c_l in cols_lower.items() if 'nombre' in c_l or 'name' in c_l or 'denominazione' in c_l), None)
        col_cat = next((c for c, c_l in cols_lower.items() if 'categor' in c_l or 'tipo' in c_l or 'profesion' in c_l), None)
        
        if not col_nombre: continue

        # Creamos copias en minúscula para el filtro sin alterar el original
        serie_nombre = df[col_nombre].astype(str).str.lower()
        serie_cat = df[col_cat].astype(str).str.lower() if col_cat else pd.Series([''] * len(df))

        # EL FILTRO DE RIGOR: Buscamos la terminología exacta de las bases oficiales
        mask = (
            serie_nombre.str.contains('guida|tour guide|accompagnatore', na=False) |
            serie_cat.str.contains('guida|tour guide|accompagnatore turistico|professioni turistiche', na=False)
        )
        
        df_filtrado = df[mask].copy()
        
        if not df_filtrado.empty:
            print(f"  [+] Encontrados {len(df_filtrado)} posibles guías en: {archivo}")
            # Homogeneizamos las columnas mínimas para no perder datos
            df_filtrado['Nombre_Final'] = df_filtrado[col_nombre]
            lista_guias.append(df_filtrado)

    if not lista_guias:
        print("\n[ERROR CRÍTICO] No se ha encontrado el rastro de los guías en ningún archivo local.")
        return

    # Fusión de todos los guías encontrados en la historia del proyecto
    df_guias_master = pd.concat(lista_guias, ignore_index=True)
    
    # Deduplicación por nombre estricto (para eliminar los que salgan repetidos de varios archivos)
    df_guias_master['nombre_clean'] = df_guias_master['Nombre_Final'].astype(str).str.lower().str.strip()
    df_guias_master.drop_duplicates(subset=['nombre_clean'], keep='first', inplace=True)
    
    # Construcción del archivo final de salida, manteniendo la estructura limpia
    df_export = pd.DataFrame()
    df_export['Nombre'] = df_guias_master['Nombre_Final']
    
    # Rescate de columnas de contacto si existen en el dataframe fusionado
    for col_buscada, nombre_final in [('email', 'Email'), ('telefono', 'Telefono'), ('whatsapp', 'WhatsApp'), ('web', 'Web'), ('lingue', 'Idiomas')]:
        col_real = next((c for c in df_guias_master.columns if col_buscada in str(c).lower()), None)
        df_export[nombre_final] = df_guias_master[col_real] if col_real else 'N/A'

    df_export.fillna('N/A', inplace=True)
    
    ruta_salida = os.path.join(CARPETA_SALIDA, "APP_GUIAS_OFICIALES.csv")
    df_export.to_csv(ruta_salida, index=False, encoding='utf-8-sig')

    print("\n=======================================================")
    print("          INFORME DE RESCATE: GUÍAS OFICIALES          ")
    print("=======================================================")
    print(f"Total Guías Únicos Recuperados: {len(df_export)}")
    print(f"Archivo guardado en: {ruta_salida}")
    print("=======================================================")

if __name__ == "__main__":
    rescate_historico_guias()