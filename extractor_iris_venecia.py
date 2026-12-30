import requests
from bs4 import BeautifulSoup
import os
import urllib.parse
import time
import random
import urllib3

# Evita las advertencias si el certificado SSL del gobierno está desactualizado
urllib3.disable_warnings()

# Configuración de Rutas
URL_OBJETIVO = "https://iris.sad.ve.it/datiOpen.aspx?id_ente=c_l736"
DIRECTORIO_DESTINO = r"C:\Users\JC\Documents\Pruebas antigraviy\Venecia\dat_venecia"

# Cabeceras de un navegador real (Chrome en Windows 10)
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
    'Accept-Language': 'it-IT,it;q=0.9,es;q=0.8,en;q=0.7',
    'Connection': 'keep-alive',
    'Referer': 'https://iris.sad.ve.it/'
}

def pausa_biomimetica(min_sec, max_sec, accion=""):
    """
    Desarrollo Técnico: Genera un tiempo de latencia decimal aleatorio 
    para eludir los cortafuegos WAF (Web Application Firewall).
    """
    espera = random.uniform(min_sec, max_sec)
    mensaje = f"    [MODO SEGURO] Esperando {espera:.2f} segundos antes de {accion}..." if accion else f"    [MODO SEGURO] Pausa de {espera:.2f} segundos..."
    print(mensaje)
    time.sleep(espera)

def volcado_lento_sad():
    print("=== INICIANDO EXTRACCIÓN GUBERNAMENTAL (MODO ANTI-BAN) ===")
    os.makedirs(DIRECTORIO_DESTINO, exist_ok=True)
    
    # Usamos una sesión para simular una navegación continua
    session = requests.Session()
    session.headers.update(HEADERS)
    
    try:
        print(f"\nConectando al índice oficial: {URL_OBJETIVO}")
        respuesta = session.get(URL_OBJETIVO, verify=False, timeout=30)
        respuesta.raise_for_status()
        
        sopa = BeautifulSoup(respuesta.text, 'html.parser')
        enlaces = sopa.find_all('a', href=True)
        
        archivos_a_descargar = []
        for enlace in enlaces:
            href = enlace['href']
            texto_enlace = enlace.get_text(strip=True)
            
            # Buscamos archivos de datos, ignorando enlaces de navegación web
            if any(ext in href.lower() for ext in ['.csv', '.zip', '.shp', '.xls', '.xlsx']):
                archivos_a_descargar.append((href, texto_enlace))
        
        total_archivos = len(archivos_a_descargar)
        if total_archivos == 0:
            print("\n[!] No se encontraron archivos de datos en esta página.")
            return

        print(f"Se han identificado {total_archivos} conjuntos de datos. Planificando descargas...\n")
        
        # Pausa inicial antes de empezar a pedir archivos
        pausa_biomimetica(4, 8, "iniciar el ciclo de descargas")
        
        descargas_exitosas = 0
        
        for i, (href, texto_enlace) in enumerate(archivos_a_descargar, 1):
            url_descarga = urllib.parse.urljoin(URL_OBJETIVO, href)
            
            # Limpieza exhaustiva del nombre del archivo para evitar errores de escritura en Windows
            extension = href.split('.')[-1].split('?')[0] 
            nombre_base = texto_enlace if texto_enlace else href.split('/')[-1].split('.')[0]
            
            caracteres_invalidos = '<>:"/\\|?*'
            for char in caracteres_invalidos:
                nombre_base = nombre_base.replace(char, '_')
                
            nombre_archivo = f"{nombre_base}.{extension}"
            ruta_completa = os.path.join(DIRECTORIO_DESTINO, nombre_archivo)
            
            print(f"\n[{i}/{total_archivos}] Evaluando: {nombre_archivo}")
            
            # --- EL NÚCLEO DEL ANTI-BAN: Pausa prolongada e impredecible ---
            pausa_biomimetica(6, 14, f"descargar el archivo")
            
            try:
                # Descarga por streaming en fragmentos de 8KB
                res_archivo = session.get(url_descarga, verify=False, stream=True, timeout=60)
                res_archivo.raise_for_status()
                
                with open(ruta_completa, 'wb') as f:
                    for chunk in res_archivo.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                
                descargas_exitosas += 1
                print(f"  -> [OK] Archivo depositado en zona de cuarentena.")
                
            except Exception as e:
                print(f"  -> [ERROR] Fallo en la descarga de {nombre_archivo}: {e}")
                # Si un archivo falla (ej. enlace roto), pausamos aún más para no activar alarmas
                pausa_biomimetica(15, 25, "recuperar la conexión tras un fallo")
                
        print(f"\n=== PROTOCOLO COMPLETADO ===")
        print(f"Archivos extraídos y asegurados: {descargas_exitosas} de {total_archivos}")
        print(f"Ruta de cuarentena: {DIRECTORIO_DESTINO}")
        
    except Exception as e:
        print(f"\n[ERROR CRÍTICO TÉCNICO] Fallo general al acceder a la web matriz: {e}")

if __name__ == "__main__":
    volcado_lento_sad()