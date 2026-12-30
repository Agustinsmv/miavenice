import pandas as pd
import os

DIRECTORIO_RAIZ = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
ARCHIVO_MAESTRO = os.path.join(DIRECTORIO_RAIZ, "MIAVENICE_DATABASE_ULTIMATE_PLATINUM.csv")
CARPETA_SALIDA = os.path.join(DIRECTORIO_RAIZ, "datoscsv")

if not os.path.exists(CARPETA_SALIDA):
    os.makedirs(CARPETA_SALIDA)

def segmentacion_final_servicios():
    print("=== SEGMENTACIÓN DE SERVICIOS TURÍSTICOS Y PATRIMONIALES ===")
    
    df = pd.read_csv(ARCHIVO_MAESTRO, low_memory=False, dtype=str).fillna('N/A')
    df_clean = df.apply(lambda x: x.str.lower())

    # --- 1. PATRIMONIO Y CULTURA (Museos, Iglesias, Teatros) ---
    mask_cultura = (df_clean['Nombre'].str.contains('museo|museum|chiesa|basilica|teatro|scuola grande|monumento', na=False))
    df_cultura = df[mask_cultura][['Nombre', 'Categoría', 'Dirección', 'Horario', 'Notas_Historicas', 'Verificado']]
    df_cultura.to_csv(os.path.join(CARPETA_SALIDA, "APP_PATRIMONIO_CULTURAL.csv"), index=False, encoding='utf-8-sig')

    # --- 2. GASTRONOMÍA (Restaurantes, Bacari, Cafés) ---
    mask_gastro = (df_clean['Nombre'].str.contains('ristorante|trattoria|osteria|bacaro|cafe|gelateria', na=False))
    df_gastro = df[mask_gastro][['Nombre', 'Categoría', 'Dirección', 'WhatsApp', 'Redes_Sociales', 'Horario', 'Verificado']]
    df_gastro.to_csv(os.path.join(CARPETA_SALIDA, "APP_GASTRONOMIA_VENECIA.csv"), index=False, encoding='utf-8-sig')

    # --- 3. LANDMARKS (Puentes y Plazas) ---
    mask_land = (df_clean['Nombre'].str.contains('ponte|bridge|piazza|campo', na=False))
    df_land = df[mask_land][['Nombre', 'Categoría', 'Latitud', 'Longitud', 'Isla', 'Sestiere']]
    df_land.to_csv(os.path.join(CARPETA_SALIDA, "APP_LANDMARKS_ATRACCIONES.csv"), index=False, encoding='utf-8-sig')

    print(f"Patrimonio: {len(df_cultura)} | Gastronomía: {len(df_gastro)} | Landmarks: {len(df_land)}")

if __name__ == "__main__":
    segmentacion_final_servicios()