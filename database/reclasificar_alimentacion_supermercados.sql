-- Reclasificacion de Supermercados y Alimentacion dentro de capa = 'comercio_turismo'
-- A Supermercados: 27 | De Tiendas y compras a Alimentacion: 3
BEGIN;

UPDATE public.lugares SET subtipo = 'Supermercados' WHERE id IN (12096,12097,12209,12260,12382,12422,18500,18507,18539,18548,18549,18559,18560,18570,18580,18585,18592,18619,18620,18724,18747,18757,18760,18773,18777,18780,18806);
UPDATE public.lugares SET subtipo = 'Alimentación' WHERE id IN (12120,12341,18418);

COMMIT;
