import pandas as pd
import os
import glob

# 1. Configuración de Rutas y Estructura
DIRECTORIO = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
ARCHIVO_SALIDA = "MIAVENICE_DATABASE_ULTIMATE_PLATINUM.csv"

columnas_platinum = [
    'Nombre', 'Categoría', 'Isla', 'Sestiere', 'Cota_Inundacion_cm',
    'Lineas_Vaporetto', 'Latitud', 'Longitud', 'Dirección', 'Fuente',
    'Subtipo', 'Enlace_Reserva', 'Sestiere_Oficial', 'WhatsApp',
    'Redes_Sociales', 'Verificado', 'Email', 'Horario', 'Notas_Historicas'
]

def cargar_seguro(ruta):
    """
    Desarrollo Técnico: Módulo de contingencia para lectura de CSV. 
    Intenta decodificar en UTF-8 y, si falla por caracteres corruptos, utiliza Latin-1.
    Ignora las líneas rotas mediante on_bad_lines sin interrumpir el flujo.
    """
    try:
        return pd.read_csv(ruta, encoding='utf-8', on_bad_lines='skip')
    except TypeError:
        try:
            return pd.read_csv(ruta, encoding='utf-8', error_bad_lines=False)
        except:
            return pd.DataFrame()
    except UnicodeDecodeError:
        try:
            return pd.read_csv(ruta, encoding='latin1', on_bad_lines='skip')
        except:
            return pd.DataFrame()
    except Exception as e:
        print(f"     [!] Imposible leer la estructura de: {ruta}. Error: {e}")
        return pd.DataFrame()

def motor_omnipotente_v3():
    print("=== INICIANDO MOTOR ETL V3: FUSIÓN MAESTRA Y ARQUEOLOGÍA BLINDADA ===")
    os.chdir(DIRECTORIO)
    
    todos_los_csv = glob.glob("*.csv")
    if ARCHIVO_SALIDA in todos_los_csv:
        todos_los_csv.remove(ARCHIVO_SALIDA)
        
    lista_dfs_base = []
    
    # --- FASE 1: RECUPERACIÓN DE LA ESTRUCTURA GEOGRÁFICA COMPLETA ---
    print("\n[FASE 1] Cargando y unificando el tejido de Venecia, Islas y Tierra Firme...")
    
    archivos_estructurados = [f for f in todos_los_csv if any(k in f.upper() for k in ['REAL', 'ALBO', 'DATABASE', 'LAGUNA', 'MASTER', 'PLATINUM', 'UNIVERSAL'])]
    
    for archivo in archivos_estructurados:
        df_temp = cargar_seguro(archivo)
        if not df_temp.empty and 'Nombre' in df_temp.columns:
            lista_dfs_base.append(df_temp)
            print(f"  -> Capa integrada: {archivo} ({len(df_temp)} registros)")
            
    if not lista_dfs_base:
        print("[ERROR CRÍTICO] No hay archivos base para unificar.")
        return
        
    df_master = pd.concat(lista_dfs_base, ignore_index=True)
    
    # Preparación de las métricas adicionales de la base de datos
    for col in ['Email', 'Horario', 'Notas_Historicas']:
        if col not in df_master.columns:
            df_master[col] = 'N/A'
            
    # Deduplicación Absoluta Maestra
    print("\n[FASE 2] Limpiando duplicados y priorizando coordenadas GPS (OSM)...")
    df_master['nombre_clean'] = df_master['Nombre'].astype(str).str.lower().str.strip()
    
    df_master['tiene_gps'] = df_master['Latitud'].apply(lambda x: 0 if pd.isna(x) or str(x).strip() in ['N/A', 'nan', 'None', ''] else 1)
    df_master.sort_values(by=['tiene_gps', 'Verificado'], ascending=[False, False], inplace=True)
    
    df_master.drop_duplicates(subset=['nombre_clean'], keep='first', inplace=True)
    df_master.drop(columns=['tiene_gps'], inplace=True)
    
    print(f"  [RESULTADO FASE 2] Tejido unificado. Registros únicos: {len(df_master)}")

    # --- FASE 3: ARQUEOLOGÍA PROFUNDA Y RESOLUCIÓN DE COLISIONES ---
    print("\n[FASE 3] Iniciando escaneo de ADN en todos los archivos históricos (Rescate de datos)...")
    
    celdas_rescatadas = 0
    
    for archivo in todos_los_csv:
        df_old = cargar_seguro(archivo)
        if df_old.empty: continue
            
        cols_lower = {col: str(col).lower().strip() for col in df_old.columns}
        col_nombre = next((c for c, c_l in cols_lower.items() if 'nombre' in c_l or 'name' in c_l or 'denominazione' in c_l), None)
        
        if not col_nombre: continue
        
        col_email = next((c for c, c_l in cols_lower.items() if 'email' in c_l or 'correo' in c_l), None)
        col_horario = next((c for c, c_l in cols_lower.items() if 'horario' in c_l or 'orari' in c_l or 'apertura' in c_l), None)
        col_notas = next((c for c, c_l in cols_lower.items() if 'nota' in c_l or 'descrip' in c_l or 'stori' in c_l), None)
        
        if not col_email and not col_horario and not col_notas:
            continue
            
        print(f"  -> Extrayendo metadatos de: {archivo}")
        
        # --- DESARROLLO DEL BLINDAJE TÉCNICO CONTRA EL VALUE_ERROR ---
        # 1. Creamos la clave de búsqueda normalizada.
        df_old['key_busqueda'] = df_old[col_nombre].astype(str).str.lower().str.strip()
        
        # 2. Eliminamos los duplicados internos del archivo histórico ANTES de indexarlo.
        # Esto previene el error "DataFrame index must be unique for orient='index'"
        df_old.drop_duplicates(subset=['key_busqueda'], keep='first', inplace=True)
        
        # 3. Establecemos el índice y convertimos a diccionario de forma segura.
        df_old.set_index('key_busqueda', inplace=True)
        dict_old = df_old.to_dict('index')
        
        # Inyección quirúrgica iterativa en el Master
        for idx, row in df_master.iterrows():
            k = row['nombre_clean']
            if k in dict_old:
                datos = dict_old[k]
                
                # Inyección del componente Email
                if col_email and str(row['Email']) in ['N/A', 'nan', 'None', '']:
                    val = str(datos.get(col_email, 'N/A')).strip()
                    if val and val.lower() not in ['nan', 'n/a', 'none', '']:
                        df_master.at[idx, 'Email'] = val
                        celdas_rescatadas += 1
                        
                # Inyección del componente Horario
                if col_horario and str(row['Horario']) in ['N/A', 'nan', 'None', '']:
                    val = str(datos.get(col_horario, 'N/A')).strip()
                    if val and val.lower() not in ['nan', 'n/a', 'none', '']:
                        df_master.at[idx, 'Horario'] = val
                        celdas_rescatadas += 1
                        
                # Inyección del componente Notas Históricas
                if col_notas and str(row['Notas_Historicas']) in ['N/A', 'nan', 'None', '']:
                    val = str(datos.get(col_notas, 'N/A')).strip()
                    if val and val.lower() not in ['nan', 'n/a', 'none', '']:
                        df_master.at[idx, 'Notas_Historicas'] = val
                        celdas_rescatadas += 1

    # --- FASE 4: BLINDAJE SQL PARA MARIADB E INSERCIÓN FINAL ---
    print("\n[FASE 4] Aplicando Formato PLATINUM y prevención de errores de base de datos...")
    df_master.drop(columns=['nombre_clean'], inplace=True)
    
    df_master = df_master.astype(object)
    df_master.fillna('N/A', inplace=True)
    
    df_export = pd.DataFrame(columns=columnas_platinum)
    for col in columnas_platinum:
        if col in df_master.columns:
            df_export[col] = df_master[col]
        else:
            df_export[col] = 'N/A'

    df_export.to_csv(ARCHIVO_SALIDA, index=False, encoding='utf-8-sig')

    print("\n=======================================================")
    print("          INFORME TÉCNICO DEFINITIVO (MARIADB)         ")
    print("=======================================================")
    print(f"Total Registros Finales:          {len(df_export)}")
    print(f"Celdas Enriquecidas (Rescatadas): {celdas_rescatadas}")
    print("Calidad Estructural SQL:          100% (Sin Nulos)")
    print(f"Archivo Maestro Definitivo:       {ARCHIVO_SALIDA}")
    print("=======================================================")

if __name__ == "__main__":
    motor_omnipotente_v3()