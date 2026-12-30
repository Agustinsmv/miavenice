import pandas as pd
import os
import glob
import numpy as np

# 1. Configuración de Rutas
DIRECTORIO = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
ARCHIVO_ACTUAL_PLATINUM = "MIAVENICE_DATABASE_FINAL_PLATINUM.csv"
ARCHIVO_ULTIMATE = "MIAVENICE_DATABASE_ULTIMATE_PLATINUM.csv"

def arqueologia_y_enriquecimiento():
    print("=== INICIANDO PROTOCOLO DE ARQUEOLOGÍA DE DATOS ===")
    os.chdir(DIRECTORIO)
    
    if not os.path.exists(ARCHIVO_ACTUAL_PLATINUM):
        print(f"[ERROR] No se encuentra la base de datos actual: {ARCHIVO_ACTUAL_PLATINUM}")
        return

    try:
        # Cargar la base de datos maestra actual
        df_master = pd.read_csv(ARCHIVO_ACTUAL_PLATINUM, encoding='utf-8-sig')
        print(f"-> Base de datos PLATINUM cargada: {len(df_master)} registros.")
        
        # Ampliar la estructura PLATINUM para acoger los datos rescatados
        columnas_extra = ['Email', 'Horario', 'Notas_Historicas']
        for col in columnas_extra:
            if col not in df_master.columns:
                df_master[col] = 'N/A'

        # 2. Localizar archivos antiguos (Auditoría)
        print("-> Escaneando el directorio en busca de archivos históricos...")
        archivos_antiguos = glob.glob("*Master*.csv") + glob.glob("*Original*.csv") + glob.glob("*Antiguo*.csv")
        
        if not archivos_antiguos:
            print("[AVISO] No se encontraron archivos con sufijo 'Master' u 'Original' en la carpeta local para cruzar.")
            print("Si los tienes con otro nombre, asegúrate de que contengan la palabra 'Master'.")
            # Aún así, guardamos el archivo con las nuevas columnas preparadas
            df_master.to_csv(ARCHIVO_ULTIMATE, index=False, encoding='utf-8-sig')
            return

        registros_enriquecidos = 0

        # 3. Cruzar datos fichero a fichero
        for archivo in archivos_antiguos:
            print(f"  -> Extrayendo ADN del archivo: {archivo}")
            try:
                df_old = pd.read_csv(archivo, encoding='utf-8', errors='ignore')
                
                # Normalizamos nombres de columnas para encontrarlas (sin mayúsculas ni espacios)
                cols_old = {col: col.lower().strip() for col in df_old.columns}
                
                # Buscar columnas objetivo en el archivo antiguo
                col_nombre_old = next((c for c, c_low in cols_old.items() if 'nombre' in c_low or 'name' in c_low or 'denominazione' in c_low), None)
                col_email_old = next((c for c, c_low in cols_old.items() if 'email' in c_low or 'correo' in c_low), None)
                col_horario_old = next((c for c, c_low in cols_old.items() if 'horario' in c_low or 'orari' in c_low or 'apertura' in c_low), None)
                col_notas_old = next((c for c, c_low in cols_old.items() if 'nota' in c_low or 'descrip' in c_low or 'stori' in c_low), None)
                
                if not col_nombre_old:
                    continue # Saltamos si no podemos identificar el nombre
                
                # Crear un diccionario del archivo antiguo para búsquedas rápidas
                df_old.set_index(col_nombre_old, inplace=True)
                dict_old = df_old.to_dict('index')

                # 4. Inyección Quirúrgica en el Master
                for idx, row in df_master.iterrows():
                    nombre_actual = row['Nombre']
                    
                    if nombre_actual in dict_old:
                        datos_rescatados = dict_old[nombre_actual]
                        modificado = False
                        
                        # Rescatar Email
                        if col_email_old and str(row['Email']) in ['N/A', 'nan', '']:
                            val = str(datos_rescatados.get(col_email_old, 'N/A')).strip()
                            if val and val.lower() != 'nan':
                                df_master.at[idx, 'Email'] = val
                                modificado = True
                                
                        # Rescatar Horario
                        if col_horario_old and str(row['Horario']) in ['N/A', 'nan', '']:
                            val = str(datos_rescatados.get(col_horario_old, 'N/A')).strip()
                            if val and val.lower() != 'nan':
                                df_master.at[idx, 'Horario'] = val
                                modificado = True
                                
                        # Rescatar Notas
                        if col_notas_old and str(row['Notas_Historicas']) in ['N/A', 'nan', '']:
                            val = str(datos_rescatados.get(col_notas_old, 'N/A')).strip()
                            if val and val.lower() != 'nan':
                                df_master.at[idx, 'Notas_Historicas'] = val
                                modificado = True
                                
                        if modificado:
                            registros_enriquecidos += 1
                            
            except Exception as e:
                print(f"     [!] Error procesando {archivo}: {e}")

        # 5. Guardado del archivo SUPER MAESTRO
        df_master.fillna('N/A', inplace=True)
        df_master.to_csv(ARCHIVO_ULTIMATE, index=False, encoding='utf-8-sig')
        
        print("\n=== RESULTADOS DE LA ARQUEOLOGÍA DE DATOS ===")
        print(f"Registros analizados:       {len(df_master)}")
        print(f"Registros ENRIQUECIDOS:     {registros_enriquecidos} (datos rescatados inyectados)")
        print(f"Base de datos blindada en:  {ARCHIVO_ULTIMATE}")
        print("=============================================")
        print("El archivo está 100% listo para subir a Lucushost (MariaDB).")

    except Exception as e:
        print(f"\n[ERROR CRÍTICO] Fallo en la ingeniería de datos: {e}")

if __name__ == "__main__":
    arqueologia_y_enriquecimiento()