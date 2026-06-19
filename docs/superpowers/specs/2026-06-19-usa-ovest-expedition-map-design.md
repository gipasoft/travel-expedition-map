# USA Ovest Expedition Map - Design Specification

## Obiettivo

Creare una pipeline Python riproducibile che importi il file Google My Maps
`USA Ovest - Ottobre 2026.kmz` e produca un poster cartografico A2 orizzontale
in stile expedition map editoriale. La consegna comprende SVG modificabile, PDF
pronto per la stampa e PNG ad alta risoluzione.

## Dati di partenza

Il KMZ verificato contiene:

- 57 Placemark;
- 54 Point;
- 3 LineString;
- 7 cartelle tematiche o di percorso;
- nessuna MultiGeometry.

Le cartelle comprendono tre segmenti di itinerario e raccolte dedicate a parchi,
scenic drive, trekking e hotel. Il file originale resta immutato; la pipeline ne
estrae una copia di lavoro nella directory dei dati generati.

## Requisiti editoriali

- Formato: A2 orizzontale, 594 x 420 mm.
- Lingua: italiano; i nomi propri ufficiali possono restare in inglese.
- Periodo: 7-28 ottobre 2026, 22 giorni inclusivi.
- Statistiche: circa 5000 km, 4 stati, 7 National Parks + Monument Valley Tribal Park, 21 pernottamenti.
- Direzione visiva: Expedition classica.
- Palette: fondo avorio, territorio sabbia e verde-grigio, itinerario rosso
  mattone, tappe principali gialle, pannello laterale antracite.
- Area mappa: circa 76% della larghezza.
- Pannello laterale: circa 24% della larghezza.

## Tappe principali

Le tappe sono numerate in questo ordine invariabile:

1. Los Angeles
2. Joshua Tree
3. Kingman
4. Grand Canyon
5. Monument Valley
6. Page
7. Bryce
8. Zion
9. Las Vegas
10. Death Valley
11. Bridgeport / Lee Vining
12. Yosemite
13. Sequoia
14. San Francisco
15. Big Sur / Morro Bay
16. Los Angeles

La pipeline associa ogni tappa al Point KMZ più pertinente. Per una tappa senza
un Point esatto, usa coordinate esplicite e documentate nel file di configurazione.
L'origine della coordinata, `kmz` oppure `config`, compare nel report dei dati.



## Landmark in evidenza

- Golden Gate Bridge
- Alcatraz
- Bixby Bridge
- McWay Falls
- Horseshoe Bend
- Antelope Canyon
- Sphere Las Vegas
- Half Dome
- General Sherman Tree

## Architettura

### Parser KMZ

`kmz_parser` apre l'archivio senza modificare l'originale, individua il KML e
restituisce un modello strutturato di cartelle, Placemark, geometrie, descrizioni
e riferimenti di stile. Il parser supporta Point e LineString e registra come
errore esplicito ogni geometria non gestita.

### Classificazione

`classifier` assegna ogni punto a una delle categorie:

- pernottamenti;
- parchi;
- trekking;
- viewpoint;
- scenic drive;
- citta.

La cartella di origine ha precedenza. Regole nominali configurabili completano la
classificazione dei punti non organizzati in una cartella tematica. I duplicati
geografici restano nel dataset sorgente, ma vengono consolidati nel livello
grafico per evitare simboli sovrapposti. Il report conserva tutti i riferimenti
agli elementi originali.

### Dati cartografici

`geodata` prepara una base reale da Natural Earth e OpenStreetMap, limitata a
California, Nevada, Arizona e Utah e a un margine sufficiente intorno al viaggio.
La base comprende almeno confini statali, costa, principali corpi idrici, rete
stradale selezionata e centri abitati rilevanti. L'hillshade e fortemente
raccomandato; dati, percorso, simboli, confini, testi e interfaccia editoriale
restano vettoriali.

Le attribuzioni richieste dalle fonti compaiono nel margine inferiore output poster.

### Proiezione e misure

Tutti i dati vengono trasformati da WGS84 a USA Contiguous Albers Equal Area,
EPSG:5070, prima del layout. La proiezione mantiene una rappresentazione regionale
coerente dei quattro stati. La distanza del percorso viene calcolata in modo
geodetico sui vertici originali WGS84 e registrata nel report. Il testo editoriale
resta `circa 5000 km`, come richiesto.

### Composizione SVG

`layout` genera direttamente un SVG con `viewBox` stabile e dimensioni fisiche A2.
I gruppi principali hanno ID leggibili per facilitarne la modifica:

- `basemap`;
- `terrain`;
- `route`;
- `secondary-points`;
- `numbered-stops`;
- `labels`;
- `sidebar`;
- `timeline`;
- `legend`;
- `attribution`.

Il percorso usa una linea rosso mattone con bordo chiaro. Le 16 tappe usano
cerchi gialli numerati. Le sei categorie secondarie hanno simboli distinti e una
legenda coerente. Le etichette vengono posizionate con una strategia automatica
di riduzione delle collisioni e con override manuali nel file di configurazione,
rispettando la seguente priorita:

#### Priorita etichette

1. National Parks
2. Main itinerary stops
3. Scenic landmarks
4. Hotels

### Pannello e timeline

Il pannello antracite contiene titolo, sottotitolo, date, cinque statistiche,
legenda e note cartografiche. La timeline sintetica e disposta su due righe e
mostra le 16 tappe in sequenza tra il 7 e il 28 ottobre.

#### Date puntuali

07 Los Angeles
09 Joshua Tree
11 Grand Canyon
13 Monument Valley
14 Page
15 Bryce
16 Zion
17 Las Vegas
18 Death Valley
20 Yosemite
22 Sequoia
23 San Francisco
26 Big Sur
27 Los Angeles

### Esportazione

`export` conserva l'SVG come formato master e produce:

- `output/usa-ovest-expedition-map.svg`;
- `output/usa-ovest-expedition-map-a2.pdf`;
- `output/usa-ovest-expedition-map-a3.pdf`;
- `output/usa-ovest-expedition-map.png`;
- `output/usa-ovest-expedition-map-web.png`.

Il PDF mantiene la pagina A2. Il PNG viene renderizzato ad alta risoluzione per
anteprima e stampa, con dimensione definita nella configurazione. I font aperti
scelti per il progetto vengono incorporati o convertiti in modo compatibile con
gli strumenti di esportazione, senza dipendere da font proprietari.

## Configurazione e tracciabilita

Un file di configurazione leggibile contiene palette, sorgenti, ordine delle
tappe, coordinate di fallback, alias di classificazione, label override e
parametri di esportazione. La pipeline produce inoltre:

- un CSV con tutti i punti e la categoria assegnata;
- un JSON con geometrie normalizzate, provenienza e diagnostica;
- un riepilogo delle coordinate di fallback e delle regole applicate.

## Gestione degli errori

La generazione si interrompe con un messaggio chiaro quando:

- il KMZ o il KML interno non e leggibile;
- i conteggi attesi cambiano senza aggiornare la configurazione;
- una coordinata non e valida o cade fuori dall'area prevista;
- manca una delle 16 tappe principali;
- una risorsa cartografica richiesta non e disponibile;
- un formato di output non puo essere prodotto.

Una cache locale rende ripetibili le generazioni successive. La modalita offline
funziona dopo il primo recupero completo dei dati cartografici.

## Verifica

I test automatici coprono:

- conteggi di 57 Placemark, 54 Point e 3 LineString;
- parsing delle coordinate KML;
- precedenza e fallback delle regole di classificazione;
- consolidamento grafico dei duplicati;
- ordine e presenza delle 16 tappe;
- trasformazione EPSG:5070 e limiti geografici;
- calcolo geodetico della distanza;
- dimensioni fisiche e gruppi obbligatori dell'SVG;
- creazione valida di SVG, PDF e PNG.

La verifica finale comprende il render del poster e un controllo visivo di
ritagli, sovrapposizioni, contrasto, leggibilita delle etichette e gerarchia del
pannello. Il PDF viene controllato per dimensione pagina A2 e il PNG per
risoluzione attesa.

## Fuori ambito

- Modifica del KMZ originale.
- Ricostruzione di un calendario giornaliero non presente nei dati.
- Navigazione turn-by-turn o ottimizzazione stradale dell'itinerario.
- Pubblicazione web interattiva della mappa.
