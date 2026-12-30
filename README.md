# MiaVenice

Proyecto de datos, web pública y futura app móvil para Venecia (mareas, alertas de sciopero, paradas GTFS de vaporetto, traghetti, baños Veritas y puentes accesibles).

> Nota: Los scripts Python históricos de ETL y las carpetas de datos CSV existentes en la raíz se mantienen en su ubicación original para no romper rutas existentes.

## Arquitectura

- **`web/`**: Futura web pública estática (Cloudflare Pages / Vercel) con HTML, CSS (paleta editorial veneciana) y módulos JS (`config.js`, `i18n.js`, `supabase.js`, `map.js`, `radar.js`).
- **`app/`**: Espacio reservado para la futura aplicación móvil en Flutter (`flutter create .`).
- **`database/`**: Copia de seguridad del esquema PostgreSQL + PostGIS + políticas RLS en `schema_supabase.sql`.
- **`scripts/`**: Futuro alojamiento de `inyector_supabase.py` y robots de actualización de mareas/AVM (junto con `.env.example` para credenciales).

## Probar la web en local

```bash
cd web && python -m http.server 8000
```

Luego abre `http://localhost:8000` en el navegador.
