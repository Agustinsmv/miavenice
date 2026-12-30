-- ============================================================================
-- MiaVenice — Columna fuentes_externas (jsonb) en public.patere
-- ============================================================================
-- Añade fuentes_externas (jsonb nullable) sin alterar ninguna columna existente.
-- ============================================================================

ALTER TABLE public.patere
  ADD COLUMN IF NOT EXISTS fuentes_externas jsonb;
