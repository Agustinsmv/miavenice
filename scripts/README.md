# Scripts ETL y automatización

Esta carpeta contiene `inyector_supabase.py` para actualizar en vivo las tablas `public.mareas_tiempo_real` y `public.alertas_sciopero` en Supabase.

## Configuración

1. Copia `.env.example` como `.env` dentro de esta carpeta (`scripts/.env`).
2. Rellena `SUPABASE_URL` y `SUPABASE_SERVICE_ROLE_KEY` (archivo excluido por `.gitignore`).

## Uso

- Probar descarga sin escribir en Supabase (`--dry-run`):

```powershell
python C:\MiaVenice\scripts\inyector_supabase.py --dry-run
```

- Ejecutar actualización real en Supabase:

```powershell
python C:\MiaVenice\scripts\inyector_supabase.py
```

- O mediante el lanzador PowerShell (útil para el Programador de tareas de Windows cada 10–15 min):

```powershell
powershell -ExecutionPolicy Bypass -File C:\MiaVenice\scripts\ejecutar_inyector.ps1
```
