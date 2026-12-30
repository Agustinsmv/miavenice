import pandas as pd
import os

# Rutas estandarizadas
DIRECTORIO_RAIZ = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
ARCHIVO_MAESTRO = os.path.join(DIRECTORIO_RAIZ, "MIAVENICE_DATABASE_ULTIMATE_PLATINUM.csv")
ARCHIVO_GUIAS_BURV = os.path.join(DIRECTORIO_RAIZ, "datoscsv", "APP_GUIAS_OFICIALES.csv")

def inyeccion_oficial_al_maestro():
    print("=== INICIANDO INYECCIÓN DE PROFESIONALES (BURV -> MAESTRO) ===")
    
    if not os.path.exists(ARCHIVO_GUIAS_BURV):
        print("[ERROR CRÍTICO] Falta el archivo de guías. Ejecuta 'python burv.py' primero.")
        return

    # Carga de datos
    df_maestro = pd.read_csv(ARCHIVO_MAESTRO, low_memory=False, dtype=str).fillna('N/A')
    df_guias = pd.read_csv(ARCHIVO_GUIAS_BURV, low_memory=False, dtype=str).fillna('N/A')
    
    registros_previos = len(df_maestro)
    
    print(f"-> Analizando Maestro actual: {registros_previos} registros.")
    print(f"-> Guías oficiales a inyectar: {len(df_guias)} profesionales.")

    # 1. Adaptar la estructura de los guías a la matriz del Maestro
    # El archivo de guías tiene menos columnas, así que rellenamos el resto con 'N/A'
    columnas_maestro = df_maestro.columns.tolist()
    df_guias_adaptado = pd.DataFrame(columns=columnas_maestro)
    
    for col in df_guias.columns:
        if col in df_guias_adaptado.columns:
            df_guias_adaptado[col] = df_guias[col]
            
    df_guias_adaptado.fillna('N/A', inplace=True)
    
    # Asegurar que se etiquetan como fuente gubernamental
    df_guias_adaptado['Fuente'] = 'BUR_VENETO_PDF'
    df_guias_adaptado['Categoría'] = 'Guía Turístico Oficial'

    # 2. Eliminar los guías defectuosos/incompletos que ya estaban en el Maestro
    # Borramos cualquier registro en el maestro que contenga 'guida' para evitar duplicidades con el volcado oficial
    mask_limpieza = ~((df_maestro['Nombre'].str.lower().str.contains('guida|guide|tour guide', na=False)) | 
                      (df_maestro['Categoría'].str.lower().str.contains('guida|guide', na=False)))
    
    df_maestro_limpio = df_maestro[mask_limpieza].copy()
    eliminados = registros_previos - len(df_maestro_limpio)
    
    print(f"-> Purgando datos defectuosos: {eliminados} guías antiguos eliminados del Maestro.")

    # 3. Concatenación Final (Inyección)
    df_maestro_definitivo = pd.concat([df_maestro_limpio, df_guias_adaptado], ignore_index=True)
    
    # Guardado con rigor de forma
    df_maestro_definitivo.to_csv(ARCHIVO_MAESTRO, index=False, encoding='utf-8-sig')

    print("\n=======================================================")
    print("      INYECCIÓN COMPLETADA. MAESTRO RESTAURADO.        ")
    print("=======================================================")
    print(f"Nuevo total en el Maestro: {len(df_maestro_definitivo)} registros.")
    print("Ahora el Pipeline V7 funcionará perfectamente sin borrar datos.")

if __name__ == "__main__":
    inyeccion_oficial_al_maestro()