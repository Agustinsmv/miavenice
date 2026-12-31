/**
 * Modal de Ayuda contextual trilingüe (ES / IT / EN) para todas las páginas de MiaVenice.
 * Se inyecta automáticamente en `.header-actions` y responde al cambio de idioma.
 */

import { getCurrentLang } from "./i18n.js";

const UI_LABELS = {
  es: {
    btn: "? Ayuda",
    aria: "Abrir ayuda de esta página",
    close: "Cerrar",
    secConsult: "Qué puedes consultar",
    secDo: "Qué puedes hacer",
    secGet: "Qué puedes conseguir",
  },
  it: {
    btn: "? Aiuto",
    aria: "Apri guida di questa pagina",
    close: "Chiudi",
    secConsult: "Cosa puoi consultare",
    secDo: "Cosa puoi fare",
    secGet: "Cosa puoi ottenere",
  },
  en: {
    btn: "? Help",
    aria: "Open help for this page",
    close: "Close",
    secConsult: "What you can check",
    secDo: "What you can do",
    secGet: "What you can get",
  },
  vec: {
    btn: "? Ajùto",
    aria: "Verzi l'ajùto de sta pàjina",
    close: "Sara",
    secConsult: "Cosa te połi consultar",
    secDo: "Cosa te połi far",
    secGet: "Cosa te połi otegner",
  },
};

const HELP_CONTENT = {
  welcome: {
    es: {
      title: "Bienvenida y Selector de Perfil",
      consult: [
        "Dos modos adaptados a tus necesidades: Turista (monumentos, museos, alojamientos, guías) y Noialtri (supermercados, mercados, servicios públicos, asociaciones y patrimonio menudo).",
        "Accesos directos a Mareas, Vaporetto, Servicios útiles, Alojamientos y Guías oficiales.",
      ],
      do: [
        "Elige tu idioma (ES, IT, EN, VEC) y pulsa «Entrar como Turista» o «Entrar como Noialtri».",
        "En cualquier página podrás pulsar «Inicio / Perfil» en la cabecera para volver aquí y cambiar de perfil.",
      ],
      get: [
        "Un mapa limpio con solo las capas útiles para tu perfil, sin ruido innecesario.",
      ],
    },
    it: {
      title: "Benvenuto e Scelta del Profilo",
      consult: [
        "Due modalità dedicate: Turista (monumenti, musei, alloggi, guide) e Noialtri (supermercati, mercati, servizi pubblici, associazioni e patrimonio diffuso).",
        "Accessi rapidi a Maree, Vaporetto, Servizi utili, Alloggi e Guide ufficiali.",
      ],
      do: [
        "Scegli la lingua (ES, IT, EN, VEC) e premi «Entra come Turista» o «Entra come Noialtri».",
        "In qualsiasi pagina puoi premere «Home / Profilo» nella barra superiore per cambiare profilo.",
      ],
      get: [
        "Una mappa ordinata con i livelli più adatti al tuo profilo.",
      ],
    },
    en: {
      title: "Welcome & Profile Selector",
      consult: [
        "Two tailored modes: Tourist (landmarks, museums, stays, guides) and Noialtri (supermarkets, markets, public services, associations and hidden local heritage).",
        "Quick shortcuts to Tides, Vaporetto, Useful Services, Lodging and Official Guides.",
      ],
      do: [
        "Pick your language (ES, IT, EN, VEC) and click «Enter as Tourist» or «Enter as Noialtri».",
        "Use «Home / Profile» in the top bar of any page to return here and switch profiles anytime.",
      ],
      get: [
        "A clean map showing the layers most relevant to your profile.",
      ],
    },
    vec: {
      title: "Benvegnùo e Sielta del Profiło",
      consult: [
        "Do modalità dedicà: Turista (monumenti, muxèi, ałogi, guide) e Noialtri (supermarcà, marcà, servìsi pùblichi, asosiasion e patrimònio menùo).",
        "Acesi ràpidi a Maree, Vaporetto, Servìsi ùtiłi, Ałogi e Guide ufìçiałi.",
      ],
      do: [
        "Çerni ła to łéngua (ES, IT, EN, VEC) e struca «Entra cofà Turista» o «Entra cofà Noialtri».",
        "In calsiasi pàjina te połi strucar «Inìsio / Profiło» in alto par tornar cuà e canbiar profiło.",
      ],
      get: [
        "Na mapa ordenà co i łivełi pì giusti par el to profiło.",
      ],
    },
  },

  index: {
    es: {
      title: "Mapa Cívico y Radar de Venecia",
      consult: [
        "Más de 17.800 puntos geolocalizados: Patrimonio, Campi, Puentes, Corti, Páteras, Altares, Pozos, Scuole, Campanili, Jardines, Squeri, Relojes, Palacios Tassini, Gastronomía, Comercio y Agua.",
        "Lectura en vivo de marea (Punta della Salute) y avisos de servicio/huelga ACTV.",
        "Límites de los 118 sestieri e islas (capa Sestieri / Barrios) y polígonos de canales.",
      ],
      do: [
        "Mueve el pin granate, busca una calle o pulsa «Buscar cerca de mí» para explorar por radio (10 m a 2.000 m) o activa «Mapa completo».",
        "Filtra por perfil (Turista / Noialtri) y combina múltiples etiquetas o subfiltros.",
        "Pulsa «¿Cómo llegar?» en cualquier ficha para calcular rutas a pie y en vaporetto (con transbordos) y guárdalas en «Rutas».",
      ],
      get: [
        "Alternativas de trayecto ordenadas por tiempo, paradas intermedias clicables con próximas salidas GTFS.",
        "Enlaces directos a Wikipedia, Conoscere Venezia y fotografías históricas (Paolo Monti / Wikimedia Commons).",
      ],
    },
    it: {
      title: "Mappa Civica e Radar di Venezia",
      consult: [
        "Oltre 17.800 punti geolocalizzati: Patrimonio, Campi, Ponti, Corti, Patere, Altari, Pozzi, Scuole, Campanili, Giardini, Squeri, Orologi, Palazzi Tassini, Gastronomia, Commercio e Acqua.",
        "Livello della marea in tempo reale (Punta della Salute) e avvisi di servizio/sciopero ACTV.",
        "Confini dei 118 sestieri e isole (livello Sestieri / Quartieri) e canali.",
      ],
      do: [
        "Sposta il pin granata, cerca una calle o premi «Cerca vicino a me» per esplorare per raggio (10–2.000 m) oppure attiva «Mappa completa».",
        "Filtra per profilo (Turista / Noialtri) e combina più categorie.",
        "Premi «Come arrivare?» in qualsiasi scheda per calcolare percorsi a piedi e in vaporetto (con cambi) e salvali in «Percorsi».",
      ],
      get: [
        "Alternative di percorso ordinate per durata, fermate intermedie cliccabili con prossime partenze GTFS.",
        "Link diretti a Wikipedia, Conoscere Venezia e foto storiche (Paolo Monti / Wikimedia Commons).",
      ],
    },
    en: {
      title: "Civic Map & Venice Radar",
      consult: [
        "Over 17,800 geolocated places: Heritage, Campi, Bridges, Corti, Paterae, Altars, Wells, Scuole, Bell Towers, Gardens, Squeri, Clocks, Tassini Palaces, Dining, Shops and Water.",
        "Live tide reading (Punta della Salute) and ACTV service/strike alerts.",
        "Boundaries of 118 sestieri & islands (Sestieri / Districts layer) and canals.",
      ],
      do: [
        "Drag the maroon pin, search a street or tap «Search near me» to explore by radius (10–2,000 m), or switch to «Full map».",
        "Filter by profile (Tourist / Noialtri) and combine multiple layer chips.",
        "Tap «Directions» on any place to compute walking + vaporetto routes (with transfers) and save them in «Routes».",
      ],
      get: [
        "Route options sorted by travel time, with clickable intermediate stops showing next GTFS departures.",
        "Direct links to Wikipedia, Conoscere Venezia and historical photos (Paolo Monti / Wikimedia Commons).",
      ],
    },
    vec: {
      title: "Mapa Sìvica e Radar de Venesia",
      consult: [
        "Pì de 17.800 ponti geołocałixà: Patrimònio, Canpi, Ponti, Corti, Pàtere, Altari, Posi, Scuòłe, Canpaniłi, Zardini, Squeri, Rełogi, Pałasi Tassini, Gastronomìa, Comerçio e Àcua.",
        "Łetura in tenpo reałe de ła marea (Punta de ła Sałute) e avixi de servìsio/siòparo ACTV.",
        "Confini dei 118 sestieri e ìxołe (łivèo Sestieri / Contrà) e canałi.",
      ],
      do: [
        "Sposta el pin granata, çerca na całesèła o struca «Çerca visin a mi» par esploràr par rajo (10–2.000 m) o ativa «Mapa conpleta».",
        "Filtra par profiło (Turista / Noialtri) e conbina pì categorie.",
        "Struca «Come rivàrghe?» su calsiasi scheda par calcołar percorsi a pié e in vaporetto (co canbi) e sàrvałi in «Percorsi».",
      ],
      get: [
        "Alternative de percorso ordenà par tenpo, co fermade intermedie clicàbiłi e pròsime parténse GTFS.",
        "Łink direti a Wikipedia, Conoscere Venezia e foto stòriche (Paolo Monti / Wikimedia Commons).",
      ],
    },
  },

  mareas: {
    es: {
      title: "Mareas y Simulador de Acqua Alta",
      consult: [
        "Lecturas en vivo de las 14 estaciones mareográficas del CPSM en toda la laguna (en cm ZMPS).",
        "Tendencia horaria orientativa a 48 horas (Open-Meteo Marine calibrada con Punta Salute).",
        "39 zonas y campi clave con su cota orientativa (DTM 5 m de la Regione del Veneto).",
      ],
      do: [
        "Mueve el deslizador de marea (0 a +165 cm) o usa los botones rápidos (+80, +100, +110, +120, +140, +160).",
        "Haz clic en cualquier punto horario de la gráfica de previsión 48 h para simular ese momento en el mapa.",
        "Pulsa cualquier zona del listado para centrar el mapa y ver su margen sobre el agua.",
      ],
      get: [
        "Porcentaje orientativo de superficie ciudadana afectada según la escala oficial CPSM.",
        "Acceso directo al portal oficial del CPSM y al Atlante delle Passerelle.",
      ],
    },
    it: {
      title: "Maree e Simulatore Acqua Alta",
      consult: [
        "Letture in tempo reale delle 14 stazioni mareografiche CPSM in tutta la laguna (in cm ZMPS).",
        "Tendenza oraria indicativa a 48 ore (Open-Meteo Marine calibrata su Punta Salute).",
        "39 zone e campi chiave con la relativa quota indicativa (DTM 5 m Regione del Veneto).",
      ],
      do: [
        "Muovi il cursore della marea (0 a +165 cm) o usa i pulsanti rapidi (+80, +100, +110, +120, +140, +160).",
        "Clicca qualsiasi ora sul grafico di previsione 48 h per simulare quel livello sulla mappa.",
        "Seleziona una zona dall'elenco per centrare la mappa e vedere il margine rispetto all'acqua.",
      ],
      get: [
        "Percentuale indicativa di superficie cittadina allagata secondo la scala ufficiale CPSM.",
        "Collegamento diretto al portale ufficiale CPSM e all'Atlante delle Passerelle.",
      ],
    },
    en: {
      title: "Tides & Acqua Alta Simulator",
      consult: [
        "Live readings from all 14 CPSM lagoon tide stations (in cm ZMPS).",
        "Indicative 48-hour hourly forecast trend (Open-Meteo Marine calibrated to Punta Salute).",
        "39 key campi and areas with indicative ground elevation (5m Veneto DTM).",
      ],
      do: [
        "Drag the tide slider (0 to +165 cm) or use quick presets (+80, +100, +110, +120, +140, +160).",
        "Click any hour on the 48h forecast chart to simulate that exact level on the map.",
        "Click any area in the list to fly there and inspect its margin above water.",
      ],
      get: [
        "Estimated % of Venice pedestrian area affected according to the official CPSM scale.",
        "Direct links to the official CPSM portal and Atlante delle Passerelle.",
      ],
    },
    vec: {
      title: "Maree e Simuładór de Àcua Alta",
      consult: [
        "Łeture in tenpo reałe de łe 14 stasion mareogràfiche CPSM in tuta ła łaguna (in cm ZMPS).",
        "Tendensa orària indicativa a 48 ore (Open-Meteo Marine całibrà su Punta Sałute).",
        "39 zone e canpi ciave co ła so cuòta indicativa (DTM 5 m Regione del Veneto).",
      ],
      do: [
        "Sposta el cursór de ła marea (0 a +165 cm) o dòpara i botoni ràpidi (+80, +100, +110, +120, +140, +160).",
        "Struca na ora su ła gràfica de previxion 48 ore par simułar chel łivèo su ła mapa.",
        "Struca na zona da ła łista par sentrar ła mapa e védar el màrxene sora l'àcua.",
      ],
      get: [
        "Persentuałe indicativa de superfìsie sitadina ałagà segondo ła scała ufìçial CPSM.",
        "Aceso direto al portałe ufìçial CPSM e a l'Atlante de łe Paserełe.",
      ],
    },
  },

  vaporetto: {
    es: {
      title: "Líneas y Embarcaderos de Vaporetto",
      consult: [
        "Las 22 líneas de navegación ACTV y sus 152 embarcaderos en Venecia y la laguna.",
        "Trazado completo de cada línea, paradas anteriores/siguientes y próximas salidas reales (GTFS).",
      ],
      do: [
        "Selecciona una línea arriba para ver su recorrido exacto y sus paradas.",
        "Pulsa cualquier embarcadero para ver todas las líneas que paran allí y sus próximas salidas.",
        "Haz clic en el nombre de una parada dentro del popup para aislar ese tramo y ver sus conexiones.",
      ],
      get: [
        "Horarios actualizados de salida por línea y destino según el día (L-V, Sáb, Dom).",
        "Navegación rápida entre paradas contiguas sin salir del mapa.",
      ],
    },
    it: {
      title: "Linee e Fermate del Vaporetto",
      consult: [
        "Tutte le 22 linee di navigazione ACTV e i 152 imbarcaderi di Venezia e laguna.",
        "Tracciato completo di ogni linea, fermate adiacenti e prossime partenze (GTFS).",
      ],
      do: [
        "Seleziona una linea in alto per visualizzare percorso e fermate.",
        "Clicca un imbarcadero per vedere tutte le linee in transito e le prossime partenze.",
        "Clicca il nome della fermata nel popup per isolare la tratta.",
      ],
      get: [
        "Orari di partenza aggiornati per linea e direzione in base al giorno (Feriale, Sab, Dom).",
        "Passaggio rapido tra fermate adiacenti direttamente sulla mappa.",
      ],
    },
    en: {
      title: "Vaporetto Lines & Piers",
      consult: [
        "All 22 ACTV water-bus lines and 152 piers across Venice and the lagoon.",
        "Full route geometry, previous/next stops, and upcoming departures (GTFS).",
      ],
      do: [
        "Select a line chip at the top to highlight its route and piers.",
        "Click any pier marker to inspect all stopping lines and next departures.",
        "Click a stop name inside the popup to focus on its corridor.",
      ],
      get: [
        "Up-to-date departure times by line and destination (Weekday, Sat, Sun).",
        "Seamless jumping between adjacent stops on the map.",
      ],
    },
    vec: {
      title: "Łìnee e Fermade del Vaporetto",
      consult: [
        "Tute łe 22 łìnee de navigasion ACTV e i 152 inbarcaderi de Venesia e łaguna.",
        "Tracià conpleto de ogni łìnea, fermade visine e pròsime parténse (GTFS).",
      ],
      do: [
        "Çerni na łìnea in alto par védar el percorso e łe fermade.",
        "Struca un inbarcadero par védar tute łe łìnee che pasa e łe pròsime parténse.",
        "Struca el nome de na fermada drento al popup par ixołar ła trata.",
      ],
      get: [
        "Orari de parténsa axornà par łìnea e diresion segondo el dì (Łun-Ven, Sàb, Dom).",
        "Pasajo ràpido tra fermade visine direto su ła mapa.",
      ],
    },
  },

  servicios: {
    es: {
      title: "Servicios Útiles en Venecia",
      consult: [
        "Directorio cívico completo: farmacias, fuentes de agua potable, baños Veritas, puntos de reciclaje, puentes accesibles PMR, correos, cajeros, consignas, lavanderías, DAE y Wi-Fi.",
        "Conteo en vivo de servicios disponibles según zona y filtros activos.",
      ],
      do: [
        "Filtra por zona (Centro histórico, Islas, Tierra firme) y activa una o varias categorías a la vez.",
        "Usa «Mi posición / 100 m», «Colocar aquí» o «GPS» para ver solo lo que tienes a menos de 100 m.",
        "Pulsa «Cómo llegar» en cualquier servicio para trazar la ruta a pie hasta allí.",
      ],
      get: [
        "Ruta a pie con distancia en metros y minutos estimados.",
        "Horarios, acceso PMR, tarifas de baños/traghetti y copia rápida de coordenadas.",
      ],
    },
    it: {
      title: "Servizi Utili a Venezia",
      consult: [
        "Elenco civico completo: farmacie, fontanelle, bagni Veritas, raccolta rifiuti, ponti accessibili, poste, bancomat, depositi bagagli, lavanderie, DAE e Wi-Fi.",
        "Conteggio aggiornato dei servizi disponibili per zona e categoria.",
      ],
      do: [
        "Filtra per zona (Centro storico, Isole, Terraferma) e seleziona una o più categorie.",
        "Usa «La mia posizione / 100 m», «Posiziona qui» o «GPS» per filtrare entro 100 metri.",
        "Premi «Indicazioni» nel popup per tracciare il percorso a piedi.",
      ],
      get: [
        "Percorso pedonale con distanza in metri e minuti stimati.",
        "Orari, accessibilità PMR, tariffe e copia rapida delle coordinate.",
      ],
    },
    en: {
      title: "Useful Services in Venice",
      consult: [
        "Complete civic directory: pharmacies, drinking fountains, Veritas restrooms, recycling, accessible bridges, post offices, ATMs, luggage storage, laundries, AEDs and Wi-Fi.",
        "Live count of matching services by area and category.",
      ],
      do: [
        "Filter by area (Historic Center, Islands, Mainland) and toggle multiple categories.",
        "Use «My position / 100 m», «Place here» or «GPS» to see services within 100 meters.",
        "Tap «Directions» in any popup to draw a walking path.",
      ],
      get: [
        "Walking route with distance in meters and estimated minutes.",
        "Opening hours, accessibility info, fares and one-click coordinate copy.",
      ],
    },
    vec: {
      title: "Servìsi Ùtiłi a Venesia",
      consult: [
        "Łista sìvica conpleta: farmasìe, fontanełe, bagni Veritas, riciçlo, ponti acesìbiłi, poste, bancomat, depòxiti bagaji, łavanderìe, DAE e Wi-Fi.",
        "Contegio in tenpo reałe dei servìsi disponìbiłi par zona e categorìa.",
      ],
      do: [
        "Filtra par zona (Sentro stòrico, Ìxołe, Teraferma) e ativa una o pì categorìe.",
        "Dòpara «Ła me poxision / 100 m», «Meti cuà» o «GPS» par védar soło cuèło che xe entro 100 metri.",
        "Struca «Come rivàrghe» inte el popup par traciàr el percorso a pié.",
      ],
      get: [
        "Percorso a pié co distansa in metri e minuti stimà.",
        "Orari, acesibiłità PMR, tarife e copia ràpida de łe coordinate.",
      ],
    },
  },

  alojamientos: {
    es: {
      title: "Mapa Completo de Alojamientos",
      consult: [
        "Más de 8.800 alojamientos clasificados por tipo: Hoteles, Hostales, Apartamentos, B&B / Huéspedes y Camping.",
        "Clasificación oficial del Comune di Venezia (estrellas, habitaciones y plazas) en los hoteles verificados del centro histórico.",
      ],
      do: [
        "Busca cualquier alojamiento por su nombre o palabra clave en toda la base de datos (sin límite de distancia).",
        "Filtra por zona o por tipo de alojamiento, o usa «Mi posición / 100 m» y «Colocar aquí» para fijar tu punto de partida.",
        "Pulsa «¿Cómo llegar?» en la ficha de cualquier alojamiento para calcular la ruta completa (a pie + vaporetto).",
      ],
      get: [
        "Rutas intermodales completas hasta la puerta del hotel desde tu ubicación.",
        "Acceso directo a web oficial, teléfono y email cuando están disponibles.",
      ],
    },
    it: {
      title: "Mappa Completa degli Alloggi",
      consult: [
        "Oltre 8.800 strutture classificate per tipologia: Hotel, Ostelli, Appartamenti, B&B / Affittacamere e Camping.",
        "Classificazione ufficiale del Comune di Venezia (stelle, camere e posti letto) sugli alberghi censiti.",
      ],
      do: [
        "Cerca qualsiasi struttura per nome o parola chiave su tutto il database.",
        "Filtra per zona o tipologia, oppure usa «La mia posizione / 100 m» e «Posiziona qui» per impostare la partenza.",
        "Premi «Come arrivare?» nella scheda per calcolare il percorso completo (a piedi + vaporetto).",
      ],
      get: [
        "Percorsi intermodali completi fino all'ingresso dell'alloggio.",
        "Link diretti a sito web, telefono ed email quando disponibili.",
      ],
    },
    en: {
      title: "Full Lodging Map",
      consult: [
        "Over 8,800 accommodations grouped by type: Hotels, Hostels, Apartments, B&B / Guesthouses and Camping.",
        "Official City of Venice classification (stars, rooms and capacity) on matched historic-center hotels.",
      ],
      do: [
        "Search any accommodation by name or keyword across the entire database.",
        "Filter by area or lodging type, or use «My position / 100 m» and «Place here» to set your starting point.",
        "Tap «Directions» in any lodging popup to launch full walking + vaporetto routing.",
      ],
      get: [
        "Complete intermodal routes right to the hotel doorstep from your position.",
        "Direct website, phone and email links where available.",
      ],
    },
    vec: {
      title: "Mapa Conpleta dei Ałogi",
      consult: [
        "Pì de 8.800 struture clasificà par tipo: Hotel, Ostełi, Apartamenti, B&B / Afìtacàmere e Canpegi.",
        "Clasificasion ufìçial del Comun de Venesia (stełe, càmare e posti łeto) sui alberghi verificà.",
      ],
      do: [
        "Çerca calsiasi ałogio par nome o paroła ciave su tuto el database.",
        "Filtra par zona o tipo de ałogio, o dòpara «Ła me poxision / 100 m» e «Meti cuà» par fisar ła parténsa.",
        "Struca «Come rivàrghe» inte ła scheda par calcołar el percorso conpleto (a pié + vaporetto).",
      ],
      get: [
        "Percorsi intermodałi conpleti fin a ła porta de l'ałogio.",
        "Łink direti a sito web, tełèfono e email co i xe disponìbiłi.",
      ],
    },
  },

  guias: {
    es: {
      title: "Guías Turísticos Oficiales",
      consult: [
        "Directorio oficial de guías turísticos habilitados de Venecia (Albo Regionale del Véneto).",
        "Idiomas hablados por cada guía, código BURV y datos de contacto público.",
      ],
      do: [
        "Busca por nombre, apellido o código BURV.",
        "Filtra por el idioma en el que necesitas la visita guiada.",
      ],
      get: [
        "Copia directa del correo electrónico con un clic o contacto por WhatsApp/teléfono cuando está disponible.",
      ],
    },
    it: {
      title: "Guide Turistiche Ufficiali",
      consult: [
        "Elenco ufficiale delle guide turistiche abilitate di Venezia (Albo Regionale del Veneto).",
        "Lingue parlate, codice BURV e contatti pubblici.",
      ],
      do: [
        "Cerca per nome, cognome o codice BURV.",
        "Filtra per la lingua della visita guidata.",
      ],
      get: [
        "Copia rapida dell'email o contatto diretto WhatsApp/telefono se disponibile.",
      ],
    },
    en: {
      title: "Official Tour Guides",
      consult: [
        "Official directory of licensed Venice tour guides (Veneto Regional Registry).",
        "Spoken languages, BURV license code and public contact details.",
      ],
      do: [
        "Search by name or BURV code.",
        "Filter by your preferred tour language.",
      ],
      get: [
        "One-click email copy or direct WhatsApp/phone contact where available.",
      ],
    },
    vec: {
      title: "Guide Turìstiche Ufìçiałi",
      consult: [
        "Łista ufìçial de łe guide turìstiche abiłità de Venesia (Albo Regionałe del Veneto).",
        "Łéngue parlà, còdeze BURV e contati pùblichi.",
      ],
      do: [
        "Çerca par nome, cognome o còdeze BURV.",
        "Filtra par ła łéngua de ła vìxita guidà.",
      ],
      get: [
        "Copia ràpida de l'email o contato direto WhatsApp/tełèfono co el xe disponìbiłe.",
      ],
    },
  },
};

function detectPageKey() {
  const fromBody = document.body?.dataset?.page;
  if (fromBody && HELP_CONTENT[fromBody]) return fromBody;
  const path = (window.location.pathname || "").toLowerCase();
  if (path.includes("mareas")) return "mareas";
  if (path.includes("vaporetto")) return "vaporetto";
  if (path.includes("servicios")) return "servicios";
  if (path.includes("alojamientos")) return "alojamientos";
  if (path.includes("guias")) return "guias";
  return "index";
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function ensureModalDom() {
  let modal = document.getElementById("mv-help-modal");
  if (modal) return modal;

  modal = document.createElement("div");
  modal.id = "mv-help-modal";
  modal.className = "mv-help-backdrop";
  modal.hidden = true;
  modal.setAttribute("role", "dialog");
  modal.setAttribute("aria-modal", "true");
  modal.setAttribute("aria-labelledby", "mv-help-title");
  modal.innerHTML = `
    <div class="mv-help-dialog">
      <div class="mv-help-header">
        <h2 id="mv-help-title" class="mv-help-title"></h2>
        <button type="button" id="mv-help-close" class="mv-help-close" aria-label="Cerrar">×</button>
      </div>
      <div id="mv-help-body" class="mv-help-body"></div>
    </div>
  `;
  document.body.appendChild(modal);

  modal.addEventListener("click", (e) => {
    if (e.target === modal) modal.hidden = true;
  });
  modal.querySelector("#mv-help-close")?.addEventListener("click", () => {
    modal.hidden = true;
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !modal.hidden) modal.hidden = true;
  });
  return modal;
}

function renderHelpContent() {
  const lang = getCurrentLang();
  const ui = UI_LABELS[lang] || UI_LABELS.es;
  const pageKey = detectPageKey();
  const data = HELP_CONTENT[pageKey]?.[lang] || HELP_CONTENT[pageKey]?.es || HELP_CONTENT.index.es;

  const btn = document.getElementById("mv-help-btn");
  if (btn) {
    btn.textContent = ui.btn;
    btn.setAttribute("aria-label", ui.aria);
  }

  const titleEl = document.getElementById("mv-help-title");
  const bodyEl = document.getElementById("mv-help-body");
  const closeEl = document.getElementById("mv-help-close");
  if (closeEl) closeEl.setAttribute("aria-label", ui.close);
  if (titleEl) titleEl.textContent = data.title;
  if (!bodyEl) return;

  const renderSection = (heading, items) => `
    <section class="mv-help-section">
      <h3>${escapeHtml(heading)}</h3>
      <ul>${items.map((txt) => `<li>${escapeHtml(txt)}</li>`).join("")}</ul>
    </section>
  `;

  bodyEl.innerHTML =
    renderSection(ui.secConsult, data.consult) +
    renderSection(ui.secDo, data.do) +
    renderSection(ui.secGet, data.get);
}

export function initHelpModal() {
  const actions = document.querySelector(".header-actions");
  if (!actions || document.getElementById("mv-help-btn")) {
    renderHelpContent();
    return;
  }

  ensureModalDom();

  const btn = document.createElement("button");
  btn.type = "button";
  btn.id = "mv-help-btn";
  btn.className = "header-link mv-help-btn";

  const langSwitcher = actions.querySelector(".lang-switcher");
  if (langSwitcher) {
    actions.insertBefore(btn, langSwitcher);
  } else {
    actions.appendChild(btn);
  }

  btn.addEventListener("click", () => {
    renderHelpContent();
    const modal = ensureModalDom();
    modal.hidden = false;
  });

  // Actualizar texto del botón y modal cuando el usuario cambie ES / IT / EN
  actions.querySelectorAll(".lang-btn[data-lang]").forEach((lBtn) => {
    lBtn.addEventListener("click", () => {
      setTimeout(renderHelpContent, 0);
    });
  });

  renderHelpContent();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initHelpModal);
} else {
  initHelpModal();
}
