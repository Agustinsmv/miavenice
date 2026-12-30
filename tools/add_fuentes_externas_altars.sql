-- ============================================================================
-- MiaVenice — Columna fuentes_externas (jsonb) en public.altars
-- ============================================================================
-- Añade fuentes_externas (jsonb nullable) sin alterar ninguna columna existente.
-- ============================================================================

ALTER TABLE public.altars
  ADD COLUMN IF NOT EXISTS fuentes_externas jsonb;
