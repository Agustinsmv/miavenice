-- ============================================================================
-- MiaVenice — Columna telefono (text) + exposición de telefono y email en RPC
-- ============================================================================
-- 1. Añade telefono (text nullable) a public.lugares sin alterar columnas previas.
-- 2. Copia a telefono los números reales que ya existían en whatsapp (opcional).
-- 3. Actualiza public.buscar_lugares_cercanos para devolver telefono y email.
-- ============================================================================

ALTER TABLE public.lugares
  ADD COLUMN IF NOT EXISTS telefono text;

UPDATE public.lugares
SET telefono = whatsapp
WHERE telefono IS NULL
  AND whatsapp IS NOT NULL
  AND trim(whatsapp) <> ''
  AND lower(trim(whatsapp)) <> 'no disponible';

DROP FUNCTION IF EXISTS public.buscar_lugares_cercanos(
  double precision,
  double precision,
  integer,
  text[],
  text
);

CREATE OR REPLACE FUNCTION public.buscar_lugares_cercanos(
  lat double precision,
  lon double precision,
  radio_metros integer DEFAULT 500,
  filtro_capas text[] DEFAULT NULL,
  filtro_publico text DEFAULT NULL
)
RETURNS TABLE (
  id bigint,
  capa text,
  publico text,
  nombre text,
  subtipo text,
  sestiere_oficial text,
  direccion text,
  distancia_metros double precision,
  latitud double precision,
  longitud double precision,
  notas_historicas text,
  notas_historicas_it text,
  notas_historicas_en text,
  enlace_reserva text,
  horario text,
  redes_sociales text,
  wikidata_qid text,
  wikipedia_it text,
  wikipedia_es text,
  wikipedia_en text,
  fuentes_externas jsonb,
  telefono text,
  email text
)
LANGUAGE sql
STABLE
AS $$
  WITH origen AS (
    SELECT ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography AS punto
  )
  SELECT
    l.id::bigint,
    l.capa::text,
    l.publico::text,
    l.nombre::text,
    l.subtipo::text,
    l.sestiere_oficial::text,
    l.direccion::text,
    ST_Distance(l.geom::geography, o.punto) AS distancia_metros,
    l.latitud::double precision,
    l.longitud::double precision,
    l.notas_historicas::text,
    l.notas_historicas_it::text,
    l.notas_historicas_en::text,
    l.enlace_reserva::text,
    l.horario::text,
    l.redes_sociales::text,
    l.wikidata_qid::text,
    l.wikipedia_it::text,
    l.wikipedia_es::text,
    l.wikipedia_en::text,
    l.fuentes_externas::jsonb,
    l.telefono::text,
    l.email::text
  FROM public.lugares l
  CROSS JOIN origen o
  WHERE l.geom IS NOT NULL
    AND ST_DWithin(l.geom::geography, o.punto, radio_metros)
    AND (
      (filtro_capas IS NULL AND l.capa <> 'alojamiento')
      OR (filtro_capas IS NOT NULL AND l.capa = ANY(filtro_capas))
    )
    AND (
      filtro_publico IS NULL
      OR l.publico = filtro_publico
      OR (filtro_publico = 'venecianos' AND l.publico IN ('todos', 'venecianos'))
    )
  ORDER BY distancia_metros ASC
  LIMIT 30;
$$;

GRANT EXECUTE ON FUNCTION public.buscar_lugares_cercanos(
  double precision,
  double precision,
  integer,
  text[],
  text
) TO anon, authenticated;
