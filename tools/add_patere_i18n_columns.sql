-- ============================================================================
-- MiaVenice — Columnas multiidioma para public.patere (sin tocar lugares/canales)
-- ============================================================================
-- Valores esperados para traduccion_estado:
--   'limpia' | 'pendiente_revision' | 'solo_it'
-- ============================================================================

ALTER TABLE public.patere
  ADD COLUMN IF NOT EXISTS texto_es text,
  ADD COLUMN IF NOT EXISTS texto_en text,
  ADD COLUMN IF NOT EXISTS traduccion_estado text,
  ADD COLUMN IF NOT EXISTS traduccion_revisada boolean NOT NULL DEFAULT false;
