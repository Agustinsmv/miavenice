-- Limpieza de enlaces de Airbnb rotos (HTTP 404 / 410) en public.lugares
-- Total comprobados: 8416 | Rotos (404/410): 19
BEGIN;

UPDATE public.lugares SET enlace_reserva = NULL WHERE id IN (385,387,388,391,400,401,406,410,411,422,425,431,435,437,438,461,464,472,476);

COMMIT;
