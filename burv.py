import pandas as pd
import pdfplumber
import requests
import io
import re
import os

# 1. Configuración de Rigor
DIRECTORIO_RAIZ = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia\datoscsv"
ARCHIVO_SALIDA = os.path.join(DIRECTORIO_RAIZ, "APP_GUIAS_OFICIALES.csv")

# URL del Anexo A1 del BUR Veneto (Elenco Guide Turistiche)
URL_BURV_GUIDE = "https://bur.regione.veneto.it/BurvServices/pubblica/Download.aspx?name=Allegato_A1_475205.pdf&type=7&storico=False"

if not os.path.exists(DIRECTORIO_RAIZ):
    os.makedirs(DIRECTORIO_RAIZ)

def extraccion_oficial_regione_veneto():
    print("=== INICIANDO EXTRACCIÓN DESDE FUENTE OFICIAL (REGIONE VENETO) ===")
    print(f"-> Descargando registro oficial desde: {URL_BURV_GUIDE}")
    
    try:
        respuesta = requests.get(URL_BURV_GUIDE, timeout=30)
        respuesta.raise_for_status()
    except Exception as e:
        print(f"[ERROR CRÍTICO] Fallo de conexión con el servidor de la Región Veneto: {e}")
        return

    print("-> Analizando matriz de datos del PDF...")
    registros_guias = []
    
    # Expresiones regulares para capturar el fondo del dato con precisión
    regex_email = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
    regex_tlf = r'(?:\+39)?\s?\d{3,4}\s?\d{6,7}'

    with pdfplumber.open(io.BytesIO(respuesta.content)) as pdf:
        for pagina in pdf.pages:
            texto = pagina.extract_text()
            if not texto: continue
            
            lineas = texto.split('\n')
            guia_actual = {}
            
            for linea in lineas:
                # La estructura oficial suele contener la sigla provincial (VE) junto al nombre/idioma
                if ' VE ' in linea or linea.endswith(' VE'):
                    if guia_actual: 
                        registros_guias.append(guia_actual)
                    
                    # Limpieza básica de la línea para extraer el nombre
                    partes = linea.split(' VE ')
                    datos_personales = partes[0].strip()
                    
                    guia_actual = {
                        'Nombre': datos_personales,
                        'Categoría': 'Guía Turístico Oficial',
                        'Email': 'N/A',
                        'WhatsApp': 'N/A',
                        'Verificado': 'Sí (Albo Regionale)',
                        'Notas_Historicas': 'N/A'
                    }
                
                # Búsqueda secuencial de datos de contacto atribuidos al guía actual
                if guia_actual:
                    emails_encontrados = re.findall(regex_email, linea)
                    if emails_encontrados and guia_actual['Email'] == 'N/A':
                        guia_actual['Email'] = emails_encontrados[0]
                        
                    tlfs_encontrados = re.findall(regex_tlf, linea)
                    if tlfs_encontrados and guia_actual['WhatsApp'] == 'N/A':
                        # Filtramos números que parecen códigos postales o fechas
                        tlfs_validos = [t for t in tlfs_encontrados if len(t.replace(' ', '')) >= 9]
                        if tlfs_validos:
                            guia_actual['WhatsApp'] = tlfs_validos[0]

            if guia_actual:
                registros_guias.append(guia_actual)

    if not registros_guias:
        print("[ERROR CRÍTICO] La estructura del PDF ha cambiado o no se detectaron profesionales en Venecia (VE).")
        return

    # Consolidación de la forma de los datos
    df_guias = pd.DataFrame(registros_guias)
    
    # Deduplicación por seguridad
    df_guias['nombre_clean'] = df_guias['Nombre'].astype(str).str.lower().str.strip()
    df_guias.drop_duplicates(subset=['nombre_clean'], inplace=True)
    df_guias.drop(columns=['nombre_clean'], inplace=True)

    df_guias.to_csv(ARCHIVO_SALIDA, index=False, encoding='utf-8-sig')

    print("\n=======================================================")
    print("          INFORME DE EXTRACCIÓN ESTATAL                ")
    print("=======================================================")
    print(f"Total Guías Oficiales Extraídos: {len(df_guias)}")
    print(f"Archivo guardado en: {ARCHIVO_SALIDA}")
    print("=======================================================")

if __name__ == "__main__":
    extraccion_oficial_regione_veneto()