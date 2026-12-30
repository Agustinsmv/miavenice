import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import os

# 1. Configuración
DIRECTORIO_DESTINO = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia"
URL_BASE = "https://www.comune.venezia.it/it/content/pubblicazioni-albo-associazioni"

# Simulamos un navegador estándar para evitar el bloqueo del Ayuntamiento
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept-Language': 'it-IT,it;q=0.9,es;q=0.8'
}

def rastrear_paginador():
    print("=== INICIANDO EXTRACCIÓN AUTOMATIZADA DEL PAGINADOR ===")
    os.makedirs(DIRECTORIO_DESTINO, exist_ok=True)
    
    session = requests.Session()
    session.headers.update(HEADERS)
    
    pagina_actual = 0
    datos_totales = []
    
    # Bucle infinito que solo se romperá cuando no haya más páginas
    while True:
        url_objetivo = URL_BASE if pagina_actual == 0 else f"{URL_BASE}?page={pagina_actual}"
        
        print(f"\nRastreando Página {pagina_actual}... ({url_objetivo})")
        
        try:
            respuesta = session.get(url_objetivo, timeout=30)
            respuesta.raise_for_status()
            
            sopa = BeautifulSoup(respuesta.text, 'html.parser')
            
            # Estrategia de extracción múltiple (Tablas o Listas de nodos)
            filas_tabla = sopa.find_all('tr')
            nodos_texto = sopa.find_all('div', class_='views-row') 
            
            registros_en_pagina = 0
            
            if len(filas_tabla) > 1:
                for fila in filas_tabla[1:]: 
                    celdas = fila.find_all(['td', 'th'])
                    if celdas:
                        texto_limpio = [celda.get_text(separator=' ', strip=True) for celda in celdas]
                        datos_totales.append(texto_limpio)
                        registros_en_pagina += 1
                        
            elif nodos_texto:
                for nodo in nodos_texto:
                    texto = nodo.get_text(separator=' | ', strip=True)
                    datos_totales.append([texto])
                    registros_en_pagina += 1
            else:
                seccion_principal = sopa.find('div', class_='region-content')
                if seccion_principal:
                    parrafos = seccion_principal.find_all('p')
                    for p in parrafos:
                        texto = p.get_text(strip=True)
                        if len(texto) > 10: 
                            datos_totales.append([texto])
                            registros_en_pagina += 1
            
            print(f"  -> Extracción exitosa: {registros_en_pagina} elementos capturados.")
            
            if registros_en_pagina == 0:
                print("  [INFO] No se han detectado más registros. Fin del paginador alcanzado.")
                break
            
            boton_siguiente = sopa.find('li', class_='pager-next') or sopa.find('a', title='Vai alla pagina successiva')
            if not boton_siguiente and pagina_actual > 0:
                 print("  [INFO] Ausencia del botón 'Siguiente'. Es probable que esta sea la última página.")
            
            pagina_actual += 1
            
            time.sleep(4) 
            
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                 print("  [INFO] Error 404 detectado. El paginador no tiene más páginas de las rastreadas.")
                 break
            else:
                 print(f"  [ERROR] Excepción HTTP: {e}")
                 break
        except Exception as e:
            print(f"  [ERROR CRÍTICO] Fallo durante el análisis de la página: {e}")
            break

    # Consolidación y Guardado de los datos
    if datos_totales:
        print("\n=== CONSOLIDANDO MATERIA PRIMA ===")
        df = pd.DataFrame(datos_totales)
        df.drop_duplicates(inplace=True)
        
        ruta_final = os.path.join(DIRECTORIO_DESTINO, "Albo_Paginador_Crudo.csv")
        df.to_csv(ruta_final, index=False, encoding='utf-8-sig', header=False)
        
        print(f"Total de registros consolidados desde la web: {len(df)}")
        print(f"Archivo de materia prima generado: {ruta_final}")
    else:
        print("\n[AVISO] El script ha navegado, pero no ha logrado encontrar una estructura de texto reconocible para guardar.")

if __name__ == "__main__":
    rastrear_paginador()