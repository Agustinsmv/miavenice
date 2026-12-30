-- ============================================================================
-- MiaVenice — Tabla aislada public.altars y política RLS de lectura pública
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.altars (
  ck_id text PRIMARY KEY,
  pvid text UNIQUE NOT NULL,
  rizzi_code text,
  wiki_friendly_title text,
  lat_num double precision,
  lng_num double precision,
  coord_origen text,
  coord_aproximada boolean NOT NULL DEFAULT false,
  coord_nota text,
  sestiere text,
  parish text,
  street text,
  street_address text,
  location_italian text,
  subtype text,
  material text,
  approximate_year text,
  height_cm text,
  width_cm text,
  general_subject text,
  specific_subject text,
  description_italian text,
  additional_notes_italian text,
  bibliography_italian text,
  texto_limpio_ficha text,
  image_url text,
  image_url_segura text,
  image_url_estado text,
  missing_in_1987 text,
  missing_in_2000 text,
  desaparecida_en_2000 boolean NOT NULL DEFAULT false,
  texto_con_incidencias boolean NOT NULL DEFAULT false,
  texto_es text,
  texto_en text,
  traduccion_estado text,
  traduccion_revisada boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_altars_sestiere ON public.altars (sestiere);
CREATE INDEX IF NOT EXISTS idx_altars_lat_lng ON public.altars (lat_num, lng_num);
CREATE INDEX IF NOT EXISTS idx_altars_traduccion_estado ON public.altars (traduccion_estado);

ALTER TABLE public.altars ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Lectura pública altars" ON public.altars;
CREATE POLICY "Lectura pública altars"
  ON public.altars
  FOR SELECT
  TO anon, authenticated
  USING (true);

GRANT SELECT ON public.altars TO anon, authenticated;
