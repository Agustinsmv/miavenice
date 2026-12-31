-- Enriquecimiento de museos y sedes museísticas en public.lugares
-- Añade web oficial (enlace_reserva), Wikipedia (it/es/en), notas históricas (ES/IT/EN) y corrige sestiere.
BEGIN;

-- 1. Museos de islas y tierra firme ya existentes (añadir Wikipedia y completar)
UPDATE public.lugares SET
  wikipedia_it = COALESCE(wikipedia_it, 'https://it.wikipedia.org/wiki/Museo_del_vetro_(Murano)'),
  wikipedia_en = COALESCE(wikipedia_en, 'https://en.wikipedia.org/wiki/Murano_Glass_Museum'),
  wikipedia_es = COALESCE(wikipedia_es, 'https://es.wikipedia.org/wiki/Museo_del_Vidrio_de_Murano'),
  enlace_reserva = COALESCE(enlace_reserva, 'https://museovetro.visitmuve.it/')
WHERE lower(nombre) = 'museo del vetro' AND subtipo = 'Museo';

UPDATE public.lugares SET
  wikipedia_it = COALESCE(wikipedia_it, 'https://it.wikipedia.org/wiki/Museo_del_merletto'),
  wikipedia_en = COALESCE(wikipedia_en, 'https://en.wikipedia.org/wiki/Lace_Museum,_Burano'),
  enlace_reserva = COALESCE(enlace_reserva, 'https://museomerletto.visitmuve.it/')
WHERE id = 9522;

UPDATE public.lugares SET
  wikipedia_it = COALESCE(wikipedia_it, 'https://it.wikipedia.org/wiki/Museo_provinciale_di_Torcello'),
  wikipedia_en = COALESCE(wikipedia_en, 'https://en.wikipedia.org/wiki/Museo_di_Torcello'),
  enlace_reserva = COALESCE(enlace_reserva, 'https://museoditorcello.cittametropolitana.ve.it/')
WHERE id IN (9504, 18471);

UPDATE public.lugares SET
  wikipedia_it = COALESCE(wikipedia_it, 'https://it.wikipedia.org/wiki/M9_(museo)'),
  wikipedia_en = COALESCE(wikipedia_en, 'https://en.wikipedia.org/wiki/M9_Museum'),
  enlace_reserva = COALESCE(enlace_reserva, 'https://www.m9museum.it/')
WHERE id IN (9462, 9495);

-- 2. Sedes y museos nuevos pendientes de enriquecimiento
UPDATE public.lugares SET
  sestiere = 'Santa Croce',
  direccion = COALESCE(direccion, 'Ca'' Corner della Regina, Santa Croce 2215, 30135 Venezia'),
  enlace_reserva = 'https://www.fondazioneprada.org',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Ca%27_Corner_della_Regina',
  wikipedia_en = 'https://en.wikipedia.org/wiki/Ca%27_Corner_della_Regina',
  notas_historicas = 'Sede veneciana de la Fondazione Prada en el palacio barroco Ca'' Corner della Regina junto al Gran Canal, dedicada a exposiciones de arte contemporáneo.',
  notas_historicas_it = 'Sede veneziana della Fondazione Prada nello storico palazzo barocco Ca'' Corner della Regina sul Canal Grande, dedicata all''arte contemporanea.',
  notas_historicas_en = 'Venetian venue of Fondazione Prada inside the Baroque Ca'' Corner della Regina on the Grand Canal, hosting contemporary art exhibitions.'
WHERE id = 18839;

UPDATE public.lugares SET
  sestiere = 'Castello',
  direccion = COALESCE(direccion, 'Viale Trento, Castello, 30122 Venezia'),
  enlace_reserva = 'https://www.labiennale.org',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Giardini_della_Biennale',
  wikipedia_en = 'https://en.wikipedia.org/wiki/Giardini_della_Biennale',
  wikipedia_es = 'https://es.wikipedia.org/wiki/Giardini_della_Biennale',
  notas_historicas = 'Recinto histórico de la Bienal de Venecia desde 1895, con 29 pabellones nacionales proyectados por arquitectos como Carlo Scarpa, Alvar Aalto o Josef Hoffmann.',
  notas_historicas_it = 'Storica area espositiva della Biennale di Venezia dal 1895, con 29 padiglioni nazionali progettati da maestri come Carlo Scarpa e Alvar Aalto.',
  notas_historicas_en = 'Historic Venice Biennale park since 1895, featuring 29 national pavilions designed by architects including Carlo Scarpa and Alvar Aalto.'
WHERE id = 18843;

UPDATE public.lugares SET
  sestiere = 'Castello',
  direccion = COALESCE(direccion, 'Campo della Tana, Castello 2169/F, 30122 Venezia'),
  enlace_reserva = 'https://www.labiennale.org',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Arsenale_di_Venezia',
  wikipedia_en = 'https://en.wikipedia.org/wiki/Venetian_Arsenal',
  wikipedia_es = 'https://es.wikipedia.org/wiki/Arsenal_de_Venecia',
  notas_historicas = 'Antiguos astilleros de la Serenísima (Corderie y Artiglierie), hoy sede principal de las exposiciones internacionales de Arte y Arquitectura de la Bienal de Venecia.',
  notas_historicas_it = 'Antichi cantieri navali della Serenissima (Corderie e Artiglierie), oggi sede principale delle mostre di Arte e Architettura della Biennale di Venezia.',
  notas_historicas_en = 'Historic shipyards of the Venetian Republic (Corderie and Artiglierie), now a primary exhibition venue for the Venice Art and Architecture Biennales.'
WHERE id = 18846;

UPDATE public.lugares SET
  sestiere = 'San Marco',
  direccion = COALESCE(direccion, 'Procuratie Vecchie, Piazza San Marco 105, 30124 Venezia'),
  enlace_reserva = 'https://www.thehumansafetynet.org',
  notas_historicas = 'Casa de The Human Safety Net en las Procuratie Vecchie, restauradas por David Chipperfield. Acoge la exposición interactiva «A World of Potential».',
  notas_historicas_it = 'Casa di The Human Safety Net alle Procuratie Vecchie, restaurate da David Chipperfield, con la mostra interattiva «A World of Potential».',
  notas_historicas_en = 'Home of The Human Safety Net inside the Procuratie Vecchie restored by David Chipperfield, featuring the interactive exhibition «A World of Potential».'
WHERE id = 18844;

UPDATE public.lugares SET
  sestiere = 'San Marco',
  direccion = COALESCE(direccion, 'Palazzo Loredan, Campo Santo Stefano, San Marco 2945, 30124 Venezia'),
  enlace_reserva = 'https://www.istitutoveneto.it',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Istituto_Veneto_di_Scienze,_Lettere_ed_Arti',
  wikipedia_en = 'https://en.wikipedia.org/wiki/Istituto_Veneto_di_Scienze,_Lettere_ed_Arti',
  notas_historicas = 'Institución académica fundada en 1838 con sede en el Palazzo Loredan y Palazzo Cavalli-Franchetti, dedicada a la investigación científica, cultural y exposiciones.',
  notas_historicas_it = 'Istituzione accademica fondata nel 1838 con sede a Palazzo Loredan e Palazzo Cavalli-Franchetti, attiva nella ricerca scientifica e nelle mostre.',
  notas_historicas_en = 'Learned society founded in 1838 housed in Palazzo Loredan and Palazzo Cavalli-Franchetti, hosting scientific research and cultural exhibitions.'
WHERE id = 18845;

UPDATE public.lugares SET
  sestiere = 'San Giorgio Maggiore',
  isla = 'San Giorgio Maggiore',
  direccion = COALESCE(direccion, 'Isola di San Giorgio Maggiore, 30124 Venezia'),
  enlace_reserva = 'https://lestanzedellafotografia.it',
  notas_historicas = 'Centro expositivo en la isla de San Giorgio Maggiore (iniciativa conjunta de Marsilio Arte y Fondazione Giorgio Cini) dedicado a la fotografía internacional.',
  notas_historicas_it = 'Centro espositivo sull''isola di San Giorgio Maggiore (Marsilio Arte e Fondazione Giorgio Cini) interamente dedicato alla fotografia.',
  notas_historicas_en = 'Exhibition center on the island of San Giorgio Maggiore (Marsilio Arte and Fondazione Giorgio Cini) dedicated to international photography.'
WHERE id = 18847;

UPDATE public.lugares SET
  sestiere = 'San Marco',
  direccion = COALESCE(direccion, 'Piazza San Marco, 101 (Procuratie Vecchie), 30124 Venezia'),
  enlace_reserva = 'https://www.fondoambiente.it/luoghi/negozio-olivetti',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Negozio_Olivetti_(Venezia)',
  wikipedia_en = 'https://en.wikipedia.org/wiki/Negozio_Olivetti',
  notas_historicas = 'Obra maestra de arquitectura moderna proyectada por Carlo Scarpa (1957–1958) en la Piazza San Marco como escaparate para Olivetti, hoy museo gestionado por el FAI.',
  notas_historicas_it = 'Capolavoro di architettura moderna progettato da Carlo Scarpa (1957–1958) in Piazza San Marco per Olivetti, oggi bene museale gestito dal FAI.',
  notas_historicas_en = 'Masterpiece of modern architecture designed by Carlo Scarpa (1957–1958) on St. Mark''s Square for Olivetti, now preserved as a museum by FAI.'
WHERE id = 18863;

UPDATE public.lugares SET
  sestiere = 'San Marco',
  direccion = COALESCE(direccion, 'Piazza San Marco, 71/C, 30124 Venezia'),
  enlace_reserva = 'https://www.bevilacqualamasa.it',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Fondazione_Bevilacqua_La_Masa',
  notas_historicas = 'Institución cívica fundada en 1898 por Felicita Bevilacqua La Masa para apoyar a jóvenes artistas y el arte contemporáneo en Piazza San Marco y Palazzetto Tito.',
  notas_historicas_it = 'Istituzione civica fondata nel 1898 da Felicita Bevilacqua La Masa per sostenere i giovani artisti e l''arte contemporanea tra Piazza San Marco e Palazzetto Tito.',
  notas_historicas_en = 'Civic art foundation established in 1898 by Felicita Bevilacqua La Masa to promote emerging artists and contemporary art in Venice.'
WHERE id = 18864;

UPDATE public.lugares SET
  sestiere = 'Cannaregio',
  direccion = COALESCE(direccion, 'Campo dei Gesuiti, Cannaregio 4905, 30121 Venezia'),
  enlace_reserva = 'https://www.gioiellinascostidivenezia.it',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Oratorio_dei_Crociferi',
  notas_historicas = 'Pequeño oratorio renacentista frente a los Gesuiti, decorado íntegramente por el célebre ciclo pictórico de Palma il Giovane (1583–1592).',
  notas_historicas_it = 'Gioiello rinascimentale davanti ai Gesuiti, interamente decorato dal celebre ciclo pittorico di Palma il Giovane (1583–1592).',
  notas_historicas_en = 'Renaissance oratory opposite the Gesuiti church, famous for its intact pictorial cycle by Palma il Giovane (1583–1592).'
WHERE id = 18865;

UPDATE public.lugares SET
  sestiere = 'Cannaregio',
  direccion = COALESCE(direccion, 'Riva del Carbon, San Marco 4793 / Cannaregio'),
  enlace_reserva = 'https://www.palazzobembo.org',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Palazzo_Bembo',
  wikipedia_en = 'https://en.wikipedia.org/wiki/Palazzo_Bembo',
  notas_historicas = 'Palacio gótico junto al Puente de Rialto, antigua residencia de Pietro Bembo y actual sede de exposiciones durante la Bienal de Venecia.',
  notas_historicas_it = 'Palazzo gotico presso il Ponte di Rialto, storica dimora di Pietro Bembo e oggi sede espositiva durante la Biennale di Venezia.',
  notas_historicas_en = 'Gothic palace near the Rialto Bridge, historic home of Pietro Bembo and an exhibition venue during the Venice Biennale.'
WHERE id = 18866;

UPDATE public.lugares SET
  sestiere = 'Cannaregio',
  direccion = COALESCE(direccion, 'Fondamenta Diedo, Cannaregio 2386, 30121 Venezia'),
  enlace_reserva = 'https://www.berggruen.org',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Palazzo_Diedo',
  notas_historicas = 'Palacio del siglo XVIII atribuido a Andrea Tirali en Cannaregio, restaurado como espacio de arte contemporáneo y residencias artísticas (Berggruen Arts & Culture).',
  notas_historicas_it = 'Palazzo settecentesco attribuito ad Andrea Tirali a Cannaregio, restaurato come spazio d''arte contemporanea e residenze d''artista.',
  notas_historicas_en = '18th-century palace attributed to Andrea Tirali in Cannaregio, restored as a contemporary art center and artist residency.'
WHERE id = 18867;

UPDATE public.lugares SET
  sestiere = 'Dorsoduro',
  direccion = COALESCE(direccion, 'Campo San Vio, Dorsoduro 864, 30123 Venezia'),
  enlace_reserva = 'https://www.cini.it',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Palazzo_Loredan_Cini',
  notas_historicas = 'Casa-museo de Vittorio Cini junto al Gran Canal, con colecciones de pintura toscana y ferrarese del Renacimiento, marfiles, esmaltes y artes decorativas.',
  notas_historicas_it = 'Casa-museo di Vittorio Cini sul Canal Grande, con raccolte di pittura toscana e ferrarese del Rinascimento, avori, smalti e arti decorative.',
  notas_historicas_en = 'Vittorio Cini''s historic residence on the Grand Canal, displaying Renaissance Tuscan and Ferrarese paintings, ivories and decorative arts.'
WHERE id = 18871;

UPDATE public.lugares SET
  sestiere = 'Cannaregio',
  direccion = COALESCE(direccion, 'Fondamenta delle Erbe, Cannaregio 6099, 30121 Venezia'),
  wikipedia_it = 'https://it.wikipedia.org/wiki/Palazzo_Soranzo_Van_Axel',
  wikipedia_en = 'https://en.wikipedia.org/wiki/Palazzo_Soranzo_Van_Axel',
  notas_historicas = 'Palacio gótico tardío del siglo XV en Cannaregio con dos patios interiores y una rara puerta de madera tallada original, sede ocasional de exposiciones.',
  notas_historicas_it = 'Palazzo tardogotico quattrocentesco a Cannaregio con due corti interne e un raro portone ligneo intagliato originale, sede di mostre.',
  notas_historicas_en = 'Late-15th-century Gothic palace in Cannaregio with two courtyards and a rare original carved wooden portal, hosting cultural exhibitions.'
WHERE id = 18873;

UPDATE public.lugares SET
  sestiere = 'San Marco',
  direccion = COALESCE(direccion, 'Campo San Maurizio, San Marco 2668, 30124 Venezia'),
  enlace_reserva = 'https://www.palazzozaguri.it',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Palazzo_Zaguri',
  notas_historicas = 'Palacio gótico del siglo XIV en Campo San Maurizio, vinculado a Giacomo Casanova y hoy sede de grandes exposiciones temáticas.',
  notas_historicas_it = 'Palazzo gotico trecentesco in Campo San Maurizio, legato alla figura di Giacomo Casanova e oggi sede di grandi mostre.',
  notas_historicas_en = '14th-century Gothic palace in Campo San Maurizio, historically linked to Giacomo Casanova and now a venue for major exhibitions.'
WHERE id = 18874;

UPDATE public.lugares SET
  sestiere = 'Castello',
  direccion = COALESCE(direccion, 'Campo Santi Giovanni e Paolo, Castello 6777, 30122 Venezia'),
  enlace_reserva = 'https://www.scuolagrandesanmarco.it',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Scuola_Grande_di_San_Marco',
  wikipedia_en = 'https://en.wikipedia.org/wiki/Scuola_Grande_di_San_Marco',
  wikipedia_es = 'https://es.wikipedia.org/wiki/Scuola_Grande_di_San_Marco',
  notas_historicas = 'Célebre fachada renacentista de Pietro Lombardo y Mauro Codussi. Alberga el Museo de Historia de la Medicina y una biblioteca médica histórica.',
  notas_historicas_it = 'Celebre facciata rinascimentale di Pietro Lombardo e Mauro Codussi; ospita il Museo di Storia della Medicina e l''antica biblioteca medica.',
  notas_historicas_en = 'Iconic Renaissance facade by Pietro Lombardo and Mauro Codussi, housing the Museum of the History of Medicine and historic medical library.'
WHERE id = 18877;

UPDATE public.lugares SET
  sestiere = 'San Polo',
  direccion = COALESCE(direccion, 'Campo San Rocco, San Polo 3052, 30125 Venezia'),
  enlace_reserva = 'https://www.scuolagrandesanrocco.org',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Scuola_Grande_di_San_Rocco',
  wikipedia_en = 'https://en.wikipedia.org/wiki/Scuola_Grande_di_San_Rocco',
  wikipedia_es = 'https://es.wikipedia.org/wiki/Scuola_Grande_di_San_Rocco',
  notas_historicas = 'Conocida como la «Capilla Sixtina» de Venecia por el monumental ciclo de más de 60 pinturas de Jacopo Tintoretto (1564–1588) en sus salas.',
  notas_historicas_it = 'Definita la «Cappella Sistina» di Venezia per il monumentale ciclo di oltre 60 teleri dipinti da Jacopo Tintoretto (1564–1588).',
  notas_historicas_en = 'Known as the «Sistine Chapel» of Venice for Jacopo Tintoretto''s monumental cycle of over 60 paintings (1564–1588).'
WHERE id = 18878;

UPDATE public.lugares SET
  sestiere = 'Castello',
  direccion = COALESCE(direccion, 'Calle dei Furlani, Castello 3259/A, 30122 Venezia'),
  enlace_reserva = 'https://www.scuoladalmatavenezia.com',
  wikipedia_it = 'https://it.wikipedia.org/wiki/Scuola_di_San_Giorgio_degli_Schiavoni',
  wikipedia_en = 'https://en.wikipedia.org/wiki/Scuola_di_San_Giorgio_degli_Schiavoni',
  wikipedia_es = 'https://es.wikipedia.org/wiki/Scuola_di_San_Giorgio_degli_Schiavoni',
  notas_historicas = 'Cofradía dálmata fundada en 1451 que conserva in situ el célebre ciclo de teleri de Vittore Carpaccio sobre San Jorge, San Trifón y San Jerónimo.',
  notas_historicas_it = 'Confraternita dalmata fondata nel 1451 che custodisce in situ il celebre ciclo di teleri di Vittore Carpaccio (1502–1507).',
  notas_historicas_en = 'Dalmatian confraternity founded in 1451, preserving Vittore Carpaccio''s celebrated canvas cycle of St. George and St. Jerome in situ.'
WHERE id = 18879;

COMMIT;
