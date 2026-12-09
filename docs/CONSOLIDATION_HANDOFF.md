# Consolidamento Osservatorio Versilia — handoff operativo

## Patrimonio immobiliare dei Comuni per stato d'uso (MEF 2024, 9 dicembre 2026)

- Nuovo indicatore `municipalPropertyUse` (tema Bilanci, sezione equilibri), composizione `distribution`: quote dei beni posseduti dal Comune per stato d'uso (non utilizzati, in uso diretto, dati a terzi, inutilizzabili, in ristrutturazione, stato d'uso mancante), numero dei beni come riepilogo, confronto Toscana e Italia. Materializzato in build da `materialize_municipal_property.py` (contratto di materializzazione aggiornato); 229 indicatori.
- Snapshot `mef-immobili-comunali-2024.json` da `mef_public_property.py` (il sito del Dipartimento dell'Economia risponde dal container): 20 archivi regionali di beni e detenzioni a favore di terzi, beni posseduti e contratti dei sette Comuni riconciliati con il file di adempimento (che nel 2024 è in Windows-1252 e ha la colonna «Numero detenzioni a terzi»).
- Compilazione non uniforme fra Comuni (Viareggio 1.083 beni su 3.401 senza stato d'uso): mostrare sempre tutte le categorie, mai la sola quota dei non utilizzati.
- Etichette «In uso diretto» e «Stato d'uso mancante» scelte per Chiedi: l'interprete conta «non» come parola e «utilizzati» richiamava l'uso diretto.
- Controllo mensile del periodo `mef_immobili` (pagine «dati_immobili_AAAA»), voce nel monitor, classificazione A3, adattatore A6 (`municipal_property#1–2`), conteggi a 229 in README e nei contratti A3 e Salute.
## Fabbisogni standard per funzione (OpenCivitas 2023, 9 dicembre 2026)

- «Spesa vs fabbisogno standard» e «Servizi vs livello standard» diventano profili `securityMeasures` con selettore «Funzione»: totale + amministrazione, polizia locale, istruzione, viabilità e territorio, rifiuti, sociale e asili nido; `byPart` Toscana/Italia per funzione (`opencivitas_needs.add_functions`, chiamata da `build_metrics` quando esiste `opencivitas-funzioni-AAAA.json`).
- Snapshot `opencivitas-funzioni-2023.json` (`opencivitas_functions.py`, comando `opencivitas-functions --year --dir`): il portale OpenCivitas va in timeout dai runner del bot dopo pochi download, mentre dal browser di Ema funziona. I sei CSV e l'anagrafica 2023 sono stati scaricati da Ema dai link ufficiali (`OFFICIAL_2023`) e lo snapshot è stato calcolato in locale. Per il prossimo anno conviene ripetere così, oppure far scaricare al bot un file per esecuzione.
- Controlli: anagrafica enti identica a quella del totale (sha256); spesa storica = somma delle sei funzioni per 7/7 Comuni. La spesa standard del totale è riproporzionata a parte: la somma delle funzioni ne differisce dell'1,5–2,5% (scarti in `reconciliation`, limite di plausibilità 5%).
- «Amministrazione generale» ha lo stesso DIFF_OUT_PERC del totale (7/7): esclusa dalla lettura dei servizi (`SERVICE_EXCLUDED`).
- A6: `semantic_query_standard_needs_adapters.validated` ricostruisce anche le parti per funzione (pin `standard_needs#3` sullo snapshot per funzione); Chiedi interroga solo il totale.

## Suolo: superfici artificiali per uso e aree sensibili (PR #716, 9 dicembre 2026)

- «Uso e copertura del suolo»: nove classi UCS del gruppo 1 come categorie di livello `artificial` (gruppo «Superfici artificiali per uso»), letture % del territorio, «% del costruito» (`builtPct`, classi al 100%) ed ettari; `byPart` Toscana per `chiave` e `chiave:built`. Il verde urbano UCS (`urban_green_cartographic`) passa al gruppo artificiale con la stessa chiave. Modulo `ucs_artificial_classes` in `materialize_closure_benchmarks`; JS in `territorio_ucs_runtime_helpers.js`, `refine_territorio_ucs_release*.py`, `partBenchmarkKey`.
- Snapshot `ucs-artificiali-2007-2019.json` (bot `ucs-artificial`): stesso archivio UCS dello snapshot v1.36. Massarosa 2019 coincide con la tabella della VAS del Piano Strutturale (p. 161).
- «Suolo consumato»: quattro letture ISPRA (aree protette EUAP ed entro 150 m dai corpi idrici, ettari e quota del consumato); modulo `ispra_soil_sensitive`. Snapshot `ispra-suolo-aree-sensibili-2025.json` (bot `ispra-soil-sensitive`) dalla banca dati DICSIT (SNPA, servizio ArcGIS di ARPA Piemonte): la libreria ISPRA dell'archivio comunale risponde 404 dal 7 dicembre 2026. Ancore: suolo consumato dei sette Comuni uguale al pubblicato per tutte le annualità, quota Toscana/Italia uguale al confronto pubblicato.
- Chiedi non interroga ancora classi UCS artificiali e letture delle aree sensibili.

## Aggiornamento fonti di dicembre: carburanti, Terzo settore, RTCave, SISBON (8 dicembre 2026)

- Carburanti al 7/12/2026: `prezzo_alle_8.csv` e `anagrafica_impianti_attivi.csv` scaricati dal container (MIMIT raggiungibile da qui l'8/12, non dai runner), stessa estrazione; `update_fuel_prices_mimit.py` eseguito sui file locali (fetch sostituito dalla lettura), mediane ricontrollate con un calcolo indipendente. Benzina/gasolio self: Camaiore 1,899/2,195 · Forte dei Marmi 1,889/2,170 · Massarosa 1,880/2,160 · Pietrasanta 1,889/2,169 · Seravezza 1,902/2,187 · Viareggio 1,879/2,159; Stazzema n.d. Confronto `mimit-carburanti-benchmark-2026-12-07.json`: Toscana 1,889/2,169 (1.425 impianti), Italia 1,889/2,167 (20.229). Ancore di `test_semantic_energy_adapters.py` (910 celle, 130 nulle), 21 domande `energy_fuel_*` ricalcolate dai CSV dopo aver riprodotto quelle del 27/11 (`drafts/fuel1208/regen_fuel_questions.py`, fuori dal repository), stato del monitor.
- RUNTS all'8/12/2026 (decisione di Ema del 29/11: ripubblicare alla data dell'elenco): `runts_list.py` ha scaricato `20261208_iscritti_v1.0.xlsx` (155.398 codici fiscali). Versilia 477 (Camaiore 87, Massarosa 55, Seravezza 51, Viareggio 179; gli altri invariati), 3,01 ogni 1.000; Toscana 12.066 (3,30), Italia 155.398 (2,64). Adapter, test, registro, stato del monitor, 26 domande `thirdSector` (riprodotte prima con le ancore del 29/11).
- Impronte A6 ripinnate: energy#1, #3, #4; municipal_tax#1–2 (stesso file snapshot dei carburanti); road#3; third_sector#1–3.
- RTCave: il bot (`lotto11Territory`) ha riscaricato l'elenco l'8/12: file identico byte per byte a `rtcave-public-2026-12-06.json.gz.b64` (sha256 `6ef043e0…`), sette Comuni uguali alla scheda. Nessun dato cambia; output del bot scartato (duplicato), aggiornata solo l'impronta della fonte nello stato del monitor.
- Causa delle «Verifica necessaria» su RTCave, SISBON e RUNTS: il monitor confronta l'impronta corrente della fonte (contenuto o marcatori del catalogo rilasci) con quella dello stato versionato, ferma al 5/11. Aggiornate qui le impronte di RTCave, SISBON e RUNTS (`08/12/2026`, calcolata con `monthly_data_check_coverage._catalogue_check`). Ogni PR che aggiorna una fonte continua deve aggiornare anche l'impronta, altrimenti l'avviso resta.
- SISBON all'8/12/2026: nuovo aggiornatore bot `sisbon-raw` (`update_sisbon_public.freeze_raw`, flag `sisbonRaw`: il sito risponde ai runner ma non al container) congela la CSV (`sisbon-public-2026-12-08.csv.gz.b64`, sha256 `60e261c2…`, 6.017 righe); poi `update_sisbon_public.py --csv` in locale. Versilia 155 codici, 58 attivi e 97 chiusi: LU-2010 Forte dei Marmi da notifica a «200-Non contaminato» (chiuso), nuova LU-2020 Pietrasanta (notifica, attiva). Corretto anche `observedLatestPeriod` (era fermo al 29 agosto dall'aggiornamento dell'11/10 e dava «Verifica necessaria»). Confronto Toscana `sisbon-toscana-benchmark-2026-12-08.json`: 2.379 attivi e 3.622 chiusi (6,50 e 9,90 ogni 10.000), Versilia 3,66 e 6,12; stati nuovi 250 «Bonifica conclusa» e 260 «MISP conclusa» (uno ciascuno, fuori Versilia) contati tra i chiusi (confermato da Ema il 9 dicembre 2026). Adapter (155 codici), pin `remediation#1`, test UI e semantico, domanda `remediation_pooled` (58/155), road#3 ripinnata.
## Stato dei dati: controlli tenuti dopo un merge che cambia fonti (8 dicembre 2026)

- Problema: il deploy usa l'ultimo controllo fonti (light o mensile) solo se le fonti coincidono col catalogo; bastava un indirizzo cambiato da un merge per scartare il run intero e tornare allo stato versionato (5 novembre). Così il controllo mensile del 5 dicembre era già escluso, e dopo #712 anche il light del 7 dicembre.
- `scripts/source_monitor_runtime_snapshot.py` (`read_artifact`): con catalogo identico la copertura resta esatta; con catalogo cambiato il run si usa se copre almeno il 90% (`MIN_STALE_COVERAGE`) di fonti e indicatori attuali. Le fonti uscite dal catalogo si scartano; quelle nuove o cambiate restano senza prova (`uncheckedSources` nel report), quindi «Verifica necessaria» e nessuna data di controllo fino al run successivo. Le prove semantiche sui valori continuano a decadere.
- Test: `scripts/test_source_monitor_runtime_snapshot.py` (caso fonte spostata, fonte uscita, copertura insufficiente, catalogo identico con fonte mancante).

## Stato dei dati: due fonti con indirizzo cambiato (8 dicembre 2026)

- Sportelli bancari: la pagina `bancaditalia.it/statistiche/basi-dati/giava/index.html` risponde 404 (stato dei dati: «Fonte temporaneamente non verificabile»). Come fonte pubblica si usa l'applicazione GIAVA (`infostat.bancaditalia.it/GIAVAInquiry-public/ng/`), la stessa dei download già usati dal bot: `bank_branches.py` prende la pagina da `PAGE` e non dallo snapshot, che resta intatto (impronte dei pin invariate).
- RSA accreditate: `servizi.toscana.it/RT/RSA/` reindirizza (302) a `rsa.regione.toscana.it`; il cambio di reindirizzamento faceva scattare «Verifica necessaria». Indirizzo aggiornato nel catalogo, nel registro e nell'adattatore; snapshot e prove di acquisizione restano com'erano (sono la registrazione storica); conteggi invariati (gli elenchi regionali al 31 dicembre restano la fonte dei valori).
- Restano fuori: clima LaMMA/ERA5 (timeout) e concessioni demaniali (portale MIT 503), temporanei.

## Chiusura definitiva di storici e confronti: lotto 13, agricoltura (7 dicembre 2026)

- Decisioni di Ema (7/12): confronto del profilo colture come quota sulla SAU; storico di capi fino a 40 anni e di conduttrici donne non disponibile (2010: classi quinquennali fino a 39 anni e sesso del capo azienda, non del conduttore).
- Bot: sonda `lotto13-agri-probe` (`lotto13_probe.py`, righe SDMX 2020 di ITE1 e IT, archivi 2010 `censtatv5db/Agricoltura`) e aggiornatore `lotto13-agri` (`agri_lotto13.py`, flag `lotto13Agri`, a riposo). Per ogni lettura cerca fra tutte le combinazioni di dimensioni dei cinque dataflow quelle che riproducono numeratore e denominatore dei sette Comuni: univoca per capi ≤40, conduttrice donna, informatizzazione e innovazione (`istat-agricoltura-ii-benchmark-2020.json`). Informatizzazione 2010 (DICA_NOTGEN) senza righe al filtro scelto; tavole regionali 2010 solo per provincia.
- `agri_census_benchmark.py` (in `materialize_closure_benchmarks.py`) ricompone `istat-agricoltura-confronto-2020.json` dai soli file del repository. Attività connesse: numeratore HO_GAIN univoco, denominatore dei Comuni = aziende SURF_ALL 7/7, Toscana e Italia dallo snapshot del numero di aziende (52.337 e 1.133.006). Toscana/Italia: capi ≤40 8,4%/9,3%, conduttrice donna 32,6%/31,9%, attività connesse 14,8%/5,7%, informatizzate 23,4%/15,8%, innovazione 14,0%/11,0%; seminativi 68,9%/57,8% della SAU, olivo da olio 11,3%/7,8%, vite 9,0%/5,1%, prati e pascoli 8,0%/24,7%. Versilia per le colture sulla SAU localizzata dei Comuni con il dato (olive da tavola 4/7, vite 6/7).
- Gli indicatori «Ricambio e conduzione» e «Diversificazione e modernizzazione» esistono solo nella build di release (overlay Agricoltura II): `RELEASE_ONLY` li salta nelle build CI senza `OV_RELEASE_BUILD`.
- Interfaccia: `partBenchmarkMarkup` e `townPartBenchmarkMarkup` mostrano l'Italia quando la voce di `byPart` ce l'ha.
- Classificati con evidenza (audit-15): storico dei due profili compositi non disponibile.

## Chiusura definitiva di storici e confronti: lotto 12, indicatori singoli (7 dicembre 2026)

- Decisioni di Ema (7/12): confronto OMI non disponibile (nessuna media regionale o nazionale, consultazione non riproducibile per 273 Comuni); confronti PAB non applicabili (quantità assolute del piano consortile); TARI: cercare ancora, poi chiusura citando ARERA.
- Sonde del bot (`lotto12_probe.py`, flag `lotto12CensusProbe` e `lotto12AreraProbe`, a riposo): `data/source-probes/lotto12-census.json` e `lotto12-arera.json`.
- Famiglie coabitanti: PF9 «Famiglie residenti coabitanti» esiste solo nei dati per sezione 2023; il tracciato 2021 si ferma a PF8, nel 2011 PF9 = «Componenti delle famiglie residenti di 6 e oltre componenti». Storico non disponibile.
- TARI famiglia tipo: ARERA, Relazione annuale 2025, vol. 1, fig. 6.41 (pp. 520–521): stessa famiglia (3 componenti, 100 m²), Italia 311 €, Centro 332 € nel 2023, senza TEFA, panel di 1.535 ambiti (35% della popolazione, Centro 55%), nessun dato regionale. Confronto non disponibile; `materialize_tari_note.py` cita la stima nella nota. Il volume 2026 non è agli indirizzi provati.
- Colonnine: dei 22 livelli ArcGIS pubblici della PUN, `Comuni_Italiani` ha un solo conteggio corrente, `Installazioni_storico` è nazionale. Storico non disponibile.
- Classificati con evidenza (audit-15): storico di colonnine e famiglie coabitanti, confronti di OMI e TARI (non disponibili), confronti dei due indicatori PAB (non applicabili).
- Restano, in attesa di bdap-opendata (in manutenzione straordinaria il 7/12): storico e confronto delle opere pubbliche (BDAP-MOP) e storico del recupero tributario (SIOPE, flag `siopeFiscalRecoveryHistory`).

## Chiusura definitiva di storici e confronti: lotto 11, territorio e ambiente (6 dicembre 2026)

- Decisioni di Ema (6/12): reticolo e grafo in km/km²; siti RTCave per 100 km² e giacimenti PRC in % del territorio, produzione estrattiva senza confronto; bonifiche SISBON ogni 10.000 residenti; classificazione territoriale senza confronto, storico DEGURBA a due punti con lo stesso metodo; scheda RTCave aggiornata alla stessa fotografia del confronto. L'Italia non ha fonti con la stessa regola (archivi regionali): `benchmark.italy` nullo.
- Bot: `lotto11-territory` (`territory_benchmark.run`, flag `lotto11Territory`) riscarica confini Istat 2026, reticolo DCRT 24/2025, Iter.Net 4.48, strati delle aree protette, RTCave e UCS (zip con 7z, `UCS_07_19.shp`), ricalcola i sette Comuni con le funzioni di `generate_territorio_v137_snapshot` e scrive `territorio-toscana-benchmark-2026.json` solo se coincidono (3 m, 0,01 ha; UCS per Comune, anno e classe dal campo `area`). Toscana sul confine `Reg01012026_g` (22.991,8 km²): reticolo 2,89 km/km² (in gestione, tutti i comprensori, 1,57), grafo 2,94 km/km², aree tutelate 20,4%, siti RTCave 2,9 ogni 100 km², UCS 2019 artificializzato 8,6%. `lotto11-prc` (flag `lotto11Prc`): geometrie `rt_piano_cave.giacimenti.rt` (campo `var` G/GP/ACC, mappa `wmscave`) e Comuni `rt_ambamm.idcomuni.rt.poly` (stessi confini della scheda PRC, riproiettati da EPSG:6707), gate sugli ettari pubblicati entro 0,005 ha (decisione di Ema: scarti osservati fino a 0,0019 ha per la riproiezione; chiedendo EPSG:3003 al server salgono a 0,01). I flag GIS installano geopandas solo quando servono.
- RTCave al 6/12/2026 (`update_rtcave_public.py` con il file grezzo congelato del bot `rtcave-public-2026-12-06.json.gz.b64`): cambia solo TOMBACCIO (Stazzema, 09046030001), da stato assente ad «Attiva». Il confronto si applica solo se scheda e Toscana hanno la stessa fotografia (sha256).
- SISBON: `remediation_benchmark.py` sull'elenco regionale già congelato (11/10/2026): Toscana 2.349 attivi e 3.608 chiusi (stati 20, 30, 90 tra gli attivi; 14 «sostituiti» esclusi), 6,4 e 9,9 ogni 10.000 residenti; Versilia 3,7 e 6,1.
- DEGURBA: `degurba_history.py` dai file LAU Eurostat 2018 (popolazione 2011) e 2021 Census (uguale alla classificazione Istat pubblicata 7/7): classi invariate. I file 2011–2015 (metodo precedente, Viareggio «città») restano fuori.
- Interfaccia: `meta.benchmark.byPart` (lettura → Toscana, Versilia con la stessa unità, `townPart`), disegnato da `partBenchmarkMarkup` in `#compare-benchmark` secondo la lettura scelta (UCS anche per anno); unità `per100Km2`. Sulle pagine dei Comuni i profili compositi restano senza riquadro di confronto, come prima.
- Classificati con evidenza (audit-15): storico della costa protetta e della lunghezza PAB (non disponibili, lotti 9–10), storico del reticolo (solo shapefile vigente) e della superficie comunale (solo base 2021), confronti non applicabili di produzione estrattiva e classificazione territoriale.
- A6: classificazione verifica la serie contro lo snapshot (`classification#3`); estrattive alla fotografia del 6/12 (`extractive#1`, 668 record regionali); ripinnate `road_network#2` e `road#3`. Chiedi continua a rifiutare i confronti geografici di queste schede.

## Chiusura definitiva di storici e confronti: lotto 10, costa (6 dicembre 2026)

- Le tabelle degli indicatori ISPRA «Dinamica litoranea» (1950–2000, 2000–2006, 2006–2020) e «Costa protetta» (2000, 2006, 2020) sono solo nazionali o regionali (sonde `data/source-probes/ispra-*-tab*.json`).
- Portale Coste ISPRA (CC BY 4.0): FeatureServer `coste/Assetto_costiero_anno_{2000,2006,2020}`, strato 0 «linea di costa», con `cod_istat` = regione + Comune (Viareggio 9046033), `tipo_costa`, `descrizion`, dinamica (`modifica_o` nel 2006 = 2000–2006; `modifica_2006_2020` nel 2020). Sonda del bot `ispra-coast-layers` (flag `lotto10CoastProbe`, a riposo) → `data/source-probes/lotto10-ispra-assetto-<anno>.json` (tratti dei 4 Comuni costieri con attributi e geometrie in EPSG:25832).
- `shoreline_history.py` (in `materialize_annual_histories.py`): regola costa naturale bassa (`tipo_costa` 1, «Bassa»), km = `Shape__Length`, classi Erosione/Stabilità/Avanzamento. Sui tratti 2020 riproduce i km comunali 2006–2020 pubblicati (costa-mare-v123) entro 1 m per Comune e classe: è il cancello che rende confrontabile il 2000–2006 (stessa soglia di ±5 m). Snapshot `data/source-snapshots/ispra-dinamica-litoranea-comuni-2000-2020.json` (367 tratti), si rigenera con `python3 scripts/shoreline_history.py` dalle sonde.
- `shorelineDynamics`: `row.componentSeries` per lettura (Erosione/Stabile/Avanzamento), chiavi 2006 e 2020 = periodi 2000–2006 e 2006–2020; il punto 2006–2020 è il valore pubblicato. `meta.historyPeriodLabels` fa leggere al confronto a due punti i periodi al posto degli anni («Confronto tra i periodi 2000–2006 e 2006–2020»). Es. erosione Forte dei Marmi 17,1% → 7,9%, Viareggio 7,7% → 1,5%, Pietrasanta 0,0% → 0,5%.
- Adattatore A6 costa: `history_checked` confronta le letture con lo snapshot (pin `coast#4` file, `coast#5` impronta); i Comuni non costieri non possono avere serie.
- Fuori, con motivo: 1950–2000 (soglia ±25 m); costa protetta comunale (tabelle regionali, strati 2000 e 2006 senza opere di difesa: nota in `method.historyNote`). Confronti Toscana/Italia per periodo non aggiunti (2000–2006 regionale non pubblicato).

## Chiusura definitiva di storici e confronti: lotto 9, colture e PAB 2025 (5 dicembre 2026)

- La PR #695 è stata fusa con SAU e superficie irrigata; il profilo colture (commit ripreso qui) e il PAB proseguono in questa PR (#702). Snapshot colture riacquisito dal bot (schemaVersion 2, `cropsHa` uguali alla sonda); `lotto8Agriculture` di nuovo a riposo.
- PAB del Consorzio 1 Toscana Nord: `pab_a1_2025_extract.py` legge l'Allegato A-1 del PAB 2025 (DGR 483 del 15/04/2025, codprat 2025DG00000000563, `Contenuto.xml?id=5463447`, sha256 7828c9af…). Il testo del PDF non è estraibile (font Calibri ridotto senza mappa Unicode): i glifi uniF001–uniF04C sono ricondotti ai caratteri con la tabella `GLYPHS`, nessun OCR. Righe congelate in `data/source-snapshots/pab-cb1-a1-2025.json` (6.221 righe, 4.544 codici); somma = 15.355.049,56 € stampati, + 346.000 € di attività non programmata = 15.701.049,56 € dell'Allegato B. Serve PyMuPDF solo per rigenerare lo snapshot, non in CI.
- `pab_history.py` (in `materialize_annual_histories.py`): serie 2025–2026 di `pabProgrammedInterventions` (righe dell'A-1: nel 2025 i passaggi successivi sullo stesso tratto ripetono il codice, nel 2026 ogni passaggio ha un codice proprio, 5.331 codici tutti distinti) e `pabProgrammedMaintenanceValue` (somma degli importi). Es. Massarosa 482 → 464 interventi, 1.621.608,94 → 1.998.372,37 €.
- Fuori, con motivo: PAB 2024 e precedenti (allegati della DGR 360/2024 e anteriori oscurati dalla Regione per protezione dei dati personali, «oscurato in data 31-12-2024»); `pabProgrammedInterventionLength` (i metri vengono dagli export del portale del Consorzio, solo anno in corso; l'A-1 non riporta lunghezze). L'A-1 2025 sarà probabilmente oscurato a fine 2026: lo snapshot congelato è l'unica copia riproducibile.
- API atti della Regione Toscana raggiungibili dal container: ricerca `bancadati/atti/RicercaAttiG.json?oggetto=…`, dettaglio `bancadati/traspamm/atti/DettaglioAttiG.json?codprat=…`, file `bancadati/atti/Contenuto.xml?id=…`.
- Resta: MIT demanio marittimo (CSV 2022, 2021 e 2018, portale in manutenzione).

## Chiusura definitiva di storici e confronti: lotto 8 (1/n), agricoltura territoriale (censimento 2010) (5 dicembre 2026)

- `agri2010_territory.py`, aggiornatore del bot `lotto8-agriculture` (flag `lotto8Agriculture`, a riposo): due archivi Istat del censimento 2010 letti riga per riga (membro «DATA ONLY CODES»). SAU = DICA_UTILTERRUBI, ARM/AREAUTI delle unità agricole con terreni (ALA, deve coincidere con AUC), tutte le dimensioni a totale (centro aziendale e tipo di localizzazione 9): terreni attribuiti al Comune in cui si trovano, la stessa definizione della SAU 2020. Superficie irrigata = DICA_IRRIGATFG, IA per centro aziendale, possesso ALL, come l'indicatore IA 2020.
- Riscontri: SAU Italia = 12.856.048 ha pubblicati; Toscana (ITE1) entro l'1% dei 754.345 ha per centro aziendale (757.431); superficie irrigata Italia = 2.418.921 ha pubblicati. Righe lette: 23,3 milioni (UTILTERRUBI) e 12,1 milioni (IRRIGATFG).
- Serie 2010–2020 pubblicate per `agriculturalUsedArea` (es. Massarosa 1.151,9 → 1.370,6 ha; Camaiore 1.063,4 → 589,8) e `irrigatedAgriculturalArea` (Massarosa 172,9 → 241,7; Viareggio 162,2 → 95,9). Nota di metodo sulla superficie irrigata: Istat la descrive per il 2010 al netto delle aziende che irrigano solo colture protette o orti familiari; per il 2020 l'esclusione non è dichiarata, il confronto va letto con cautela.
- Profilo colture (`cropProfile`, decisione di Ema: storico per tre colture): dalle stesse righe dei totali di UTILTERRUBI seminativi (ARLAND), vite (VINEY) e prati permanenti e pascoli (PGRAPM), riscontro sulle superfici italiane pubblicate 2010 (7.009.311, 664.296, 3.434.073 ha). Serie in `row.componentSeries[<voce>]`, mai `row.series` (varrebbe per tutte le colture). Olivo da olio e olive da tavola: storico non disponibile alla fonte (nel 2010 l'olivo comunale è solo dentro le legnose agrarie esclusa la vite, PCROV). Vite di Forte dei Marmi: 2020 n.d., fuori dallo storico. `assets/ux-history.js`: `agricultureHistoryMetric` legge la coltura scelta solo per la vista storica (il valore attuale resta quello di visual-grammar), `agricultureHistoryNote` spiega olivo e n.d.; sulla pagina Comune il cambio coltura ricostruisce il riquadro (nota e pulsante «Storico» compresi).
- Verifica locale: la build vera è `scripts/build_static_brand.py` (è lì che girano i materializzatori), non `build_static.py`.
- Restano per il lotto 8: PAB (allegati dei Consorzi di bonifica), MIT demanio marittimo (CSV 2022, 2021 e 2018, portale in manutenzione).

## Chiusura definitiva di storici e confronti: lotto 7, agricoltura (censimento 2010) (3 dicembre 2026)

- I dati comunali del censimento 2010 sono solo negli archivi Istat `DWL/censtatv5db/Agricoltura/DICA_<X>-data.zip` (i flussi SDMX `DF_BULK_CAG2010_*` sono «solo file»; il 403 era sull'elenco della cartella, non sui file). Gli archivi sono grandi (NOTGEN 943 MB, UTILTERR 1,56 GB) e scaricano a ~35 MB/min: le sonde ZIP ora hanno un tempo massimo per archivio (`LARGE_DEADLINE`, stato registrato invece della scadenza del workflow) e `--member` per scorrere un solo CSV (quello con i soli codici).
- `agri2010_history.py`, aggiornatore del bot `lotto7-agriculture` (flag `lotto7Agriculture`): righe dei totali di DICA_NOTGEN. Aziende = HO per centro aziendale (stessa definizione 2020); dimensione media = ARU / (HO − HO nella classe HE_0), come ARU/FUAA del 2020. Riscontro sui totali pubblicati 2010: Toscana (ITE1, NUTS 2006) 72.686 aziende e 754.345 ha, Italia 1.620.884 e 12.856.048 ha.
- Serie 2010–2020 pubblicate per `agriculturalFarms` e `averageAgriculturalFarmSize` (es. Camaiore 778 → 319 aziende; Massarosa 3,9 → 5,2 ha per azienda).
- Fuori, con motivo: SAU territoriale (il 2020 usa la localizzazione dei terreni, NOTGEN il centro aziendale; serve UTILTERR, troppo lento per un giro del bot); superficie irrigata (IRRIGAB 2010 dà la superficie irrigabile, non quella irrigata); colture, diversificazione, ricambio (archivi non ancora letti).
- Ambiente locale: dopo il riavvio del container Playwright di sistema è 1.63 e fallisce `test_a7_static_pilot` per la CSP (`unsafe-eval`); il preflight locale gira con Playwright 1.62.0 come `requirements-ci.txt` (venv con i browser esistenti collegati).

## Chiusura definitiva di storici e confronti: lotto 6 (3/3), classificazione della balneazione (2 dicembre 2026)

- `bathing_quality_history.py`, aggiornatore del bot `lotto6c-bathing` (flag `lotto6cBathing`). Serie della quota di aree eccellenti per Comune costiero 2020–2025: 2020–2024 dal PDF ARPAT «Qualità delle aree di balneazione 2010–2024» letto con le colonne allineate (`pdf_pages(..., layout=True)`); la classe di ogni numero si ricava dalla distanza dalla cella dei km, perché le righe non hanno colonne fisse. Una pagina vale solo se aree eccellenti e aree classificate dei Comuni riproducono la riga «Totale» (e il numero di aree dichiarato dove c'è). Si conservano solo eccellenti e totale: la ripartizione tra le classi inferiori non è garantita. Il 2019 e il 2010–2018 hanno un'altra impaginazione e non entrano. Il 2025 è il valore pubblicato.
- Versilia (aree eccellenti / classificate): 2020 20/21, 2021 17/21, 2022 18/21, 2023 18/21, 2024 15/21, 2025 14/21.
- Confronto Toscana 2025 (rapporto ARPAT 2025, tabelle 26 e 27, riscontrato con la frase di sintesi): aree 257/277 (92,8%), km 605,1/620,8 (97,5%). La riga della provincia di Lucca (coincide con i 4 Comuni costieri) deve riprodurre le eccellenti 2024 del PDF storico (15) e quelle 2025 pubblicate (14).
- I km per classe non sono nel PDF storico: la parte «km di costa» non ha serie (solo `componentSeries["Aree"]`, nessuna `series` di riga, così la lettura km non eredita la serie delle aree). Il riquadro Toscana compare sulla lettura «Aree»; il valore km è nella nota.
- Chiedi: la serie della classificazione è verificata contro lo snapshot fissato (`bathing#7`/`bathing#8`); le interrogazioni sul tempo restano bloccate.
- Sonde: testo PDF con colonne allineate (`pdfLayout`, documenti fino a 20 pagine) e occorrenze dell'espressione su pagine generiche (XML/HTML) oltre il testo troncato.

## Chiusura definitiva di storici e confronti: lotto 6 (2/2), clima e PMO (1 dicembre 2026)

- PMO (decisione di Ema: «non disponibile»): i quattro indicatori del piano di manutenzione ordinaria hanno `serie_storica` SOURCE_UNAVAILABLE; il layer pubblica solo lo stato corrente e non archivia gli stati precedenti.
- Storico clima: la serie annuale per Comune (file esterni `data/meteo-clima-*.json`) è riconosciuta da A3 tramite la `seriesKey` dichiarata in `dataStorage` (`_find_declared_series`) e risulta pubblica se file, metrica e `seriesKey` arrivano al runtime clima (`_external_climate_history`).
- Clima, riferimento di contesto (decisione di Ema: Toscana e Italia «specificando che il metodo è diverso», niente elaborazione ERA5): `climate_reference.py`, aggiornatore del bot `lotto6b-environment` (flag `lotto6bEnvironment`). Legge le frasi del rapporto LaMMA «dati climatici 2025», della scheda ISPRA e del Rapporto SNPA 2025 (ogni frase univoca, intervalli di plausibilità): anomalia 2025 sul 1991–2020 Toscana +1,11 °C (min +1,10, max +1,14), Italia +1,03 °C (min +1,05, max +1,01); piogge Toscana +20% («rispetto alla media», trentennio non indicato da LaMMA), Italia +1%. Versilia = media semplice delle anomalie dei 7 Comuni sulle serie del sito (+1,27 °C; min +1,46; max +1,14; piogge +17%).
- Catalogo: `meta.contextBenchmark` (non `meta.benchmark`: non è un confronto omogeneo), disegnato da `climate-ux-v3.js` in `#compare-benchmark` con «Riferimento di contesto · metodo diverso». A3: confronto ACQUIRED e pubblico tramite `_context_benchmark`. Ripinnata `climate#1` (runtime clima); Chiedi continua a rifiutare il confronto geografico del clima.
- Sonde: il client delle sonde codifica gli URL con spazi e legge il testo dei PDF (`pdfPages`).
- Restano: classificazione balneazione (nel PDF ARPAT 2010–2024 le colonne vuote si perdono nel testo: serve l'estrazione per posizione), agricoltura 2010 (file comunale 403; tavole nazionali da verificare), geografie funzionali, confronti solo Toscana della Regione, PAB, MIT (503), storici di litorale e costa protetta.

## Chiusura definitiva di storici e confronti: lotto 6 (1/2), ambiente (1 dicembre 2026)

- Aggiornatore del bot `lotto6-environment` (flag `lotto6Environment`): quattro lettori indipendenti, ognuno salva il proprio snapshot se completo; l'errore di uno non blocca gli altri. Usa il client di `probe_source_files` (ARPAT rifiuta con 403 il client generico).
- Balneazione: `bathing_history.py`, serie 2020–2025 dei campioni non conformi (CSV ARPAT per stagione e provincia, stessa regola e deduplica del valore pubblicato; il 2025 riproduce 4/4 i conteggi pubblicati) e confronto Toscana 2025 6,58% (121 su 1.839). Le stagioni vecchie sono fogli Excel col nome .csv, a volte con un'intera riga CSV in una cella o con le virgolette dentro le celle, intestazione «data ggmmaa» e tipo «R/S» (2019): tutto gestito. L'ultima corsa ha ricevuto 403 da ARPAT, quindi la serie si ferma al 2020; un rilancio può estenderla. Chiedi verifica la serie contro lo snapshot fissato (`bathing#5/#6`); interrogazioni sul tempo ancora bloccate.
- Boscosità: `forest_benchmark.py`, foglio NAZIONALE di «Foreste in Comune» (UNCEM): 7/7 indici comunali identici, Toscana 51,99% (273/273), Italia 33,27%. Esclusi e registrati 28 Comuni senza superfici e 022165 (bosco oltre la superficie comunale); limite 1%. A3: confronto e dettaglio nazionale ACQUIRED.
- Litorale: `shoreline_benchmark.py`, ISPRA Tabella 2 (2006–2020): Toscana 18,49% in erosione, Italia 27,89%. Universo = stabile + erosione + avanzamento come per i Comuni (in Italia la «costa mobile» supera di circa 36 km la somma delle classi; registrata).
- IdroGEO: `idrogeo_benchmark.py`, API `pir` per Toscana, Italia e i 7 Comuni (verificati contro lo snapshot di fragilità): alluvione P2 Toscana 25,55%, Italia 11,47%; frana P3+P4 Toscana 4,96%, Italia 2,18%.
- IFC: accessibilità ai servizi senza serie (riferimento 2019 ripetuto); fragilità comunale e occupazione a bassa produttività senza confronto (classi di rango nazionali).
- Restano per il lotto 6 (PR 2): classificazione balneazione (PDF ARPAT 2010–2024), agricoltura 2010, geografie funzionali, confronti solo Toscana della Regione, PAB, MIT (503), storici di litorale e costa protetta, clima (decisione di Ema su ERA5), PMO (proposta «non disponibile»).

## Chiusura definitiva di storici e confronti: lotto 5 (3/3), affluenza e spesa sociale (30 novembre 2026)

- Affluenza (decisione di Ema: confronto con anteprima): `scripts/turnout_benchmark.py --zips <dir> --archive data/affluenza/...` somma elettori e votanti Eligendo di Toscana e Italia (senza Estero) per le 71 consultazioni sovracomunali dell'archivio; gli stessi file riproducono 7/7 Comuni in ogni consultazione, altrimenti lo snapshot non si scrive. Regionali solo Toscana, Comunali nessun confronto, Europee 2024 senza fuori sede (49,67% contro 49,69% ufficiale). Ancore indipendenti nei test di `test_affluenza_release.py`. A3: `voterTurnout` confronto e dettaglio territoriale ora ACQUIRED da `meta.benchmark`.
- Spesa sociale per area: `scripts/social_spending_history.py` (aggiornatore del bot `istat-social-spending-history`, Tavola Istat 10a). Nella Tavola 1.2 i totali sono in maiuscolo («TOTALE» per la Toscana, riga «TOTALE ITALIA»): servite due corse del bot per scoprirlo. Serie 2014–2022 per area (`componentSeries` part-0…6, `series` = Famiglia e minori) e confronto 2022 Toscana/Italia; 2022 identico alle quote pubblicate. Italia 2022 riscontrata con il report Istat di settembre 2025 (37,3 / 27,5 / 0,3 / 14,8 / 5,1 / 9,0 / 6,0); Toscana e celle comunali 2014–2021 senza trascrizione indipendente (solo somma 100 e ultimo anno = pubblicato). Chiedi riconosce serie e confronto ma non li interroga ancora (codici `social_area_history_not_published` / `social_area_benchmark_not_available` rimasti per non toccare i rapporti A6).
- Sonde: sezioni di censimento 2021 troppo grandi per la sonda (254 MB), PF9 non verificata; famiglie coabitanti restano senza serie. Catalogo BDAP MOP con file regionali (anche Toscana) ma risposta troncata: `publicWorks` resta senza acquisizione riproducibile.

## Radar: blocco regionale del 29 novembre, contributi alle edicole (30 novembre 2026)

Il run del 29 novembre (#680) si è fermato su `coverageHold=1` e `regionalCompleteness=fail`: «Contributi per
distribuzione e commercio al dettaglio di giornali e pubblicazioni periodiche» (Regione Toscana, BURT 25/11, scadenza
15/12) era un candidato regionale recente «con ruolo comunale esplicito» non risolto dopo 3 giorni. L'Allegato A del
decreto 25585 del 18/11/2026 ammette solo imprese iscritte al Registro delle Imprese o con Partita IVA (edicole, punti
vendita, distributori; art. 2.1) e la domanda è del legale rappresentante del richiedente (art. 4.2); i Comuni sono
citati solo come territori (Toscana diffusa, Comuni privi di edicole, contributo per Comune servito). Risolto con una
`publicationExclusions` motivata in `data/opportunity-audit-fixes-v1.json` (`auto-e96594a8380cd0eb`,
`outside_municipal_call`); il controllo di completezza regionale resta attivo.

Stesso giorno, decisione di Ema: escluso anche «Progetti semplici 2026» di cooperazione internazionale (`auto-0dbae3db5fc49b02`): capofila solo enti del Terzo settore, Comuni solo partner, contributo massimo 10.000 euro, progetti chiusi entro il 31/12/2026.
## Chiusura definitiva di storici e confronti: lotto 5 (2/3), PNRR e RUNTS (29 novembre 2026)

- PNRR (decisione di Ema: fotografia del 19/11 con confronto Toscana, Italia non disponibile): `scripts/pnrr_toscana_benchmark.py --source <CSV>` scrive `pnrr-toscana-2026-11-19.json` (101 record normalizzati dei sette Comuni, stesso formato) e `pnrr-toscana-benchmark-2026-11-19.json` (qualityGate). Il CSV regionale risponde anche dal container (98 MB, 45.762 righe). Comuni toscani dalle localizzazioni del CSV (nome più frequente per codice: una riga di Vicopisano porta il codice di Calci); 273/273 con progetti come soggetti attuatori. Toscana 351,84 €/residente (1.287.468.718,50 € / 3.659.222 residenti al 1/1/2026), 80,81% conclusi (2.960/3.663); Versilia 231,41 € e 80,20% (81/101). Il confronto si applica in build (`materialize_closure_benchmarks.py`) e controlla che il metodo pubblicato citi la stessa fotografia.
- PNRR comunale: importi identici al 25/9; conclusi Forte dei Marmi 11, Stazzema 11, Viareggio 19 (78 → 81). Le 22 opere fisiche hanno le stesse fasi. Aggiornati `materialize_pnrr_toscana_draft.py` (eseguito sul catalogo, poi `patch_pnrr_toscana_review.py` e `patch_investimenti_versilia.py`), adattatore Chiedi (periodo 2026-11-19, nota `pnrr_snapshot_20261119_population_20260101_distinct_dates`), test con ancore indipendenti (`drafts/pnrr_probe.py` fuori dal repository, stessa regola con un'altra mappatura dei nomi), browser test, data nella scheda comunale.
- RUNTS (decisione di Ema: nuova data con Toscana e Italia): `scripts/runts_list.py [--file]` scarica dalla Lista enti l'elenco «Enti iscritti (formato Excel)» (`20261129_iscritti_v1.1.xlsx`, 155.138 codici fiscali, nessuno con due sedi) e scrive `runts-public-2026-11-29.json` senza dati personali. Versilia 468 enti (Pietrasanta 68, Viareggio 175; gli altri invariati), 2,95 ogni 1.000; Toscana 12.044 (3,29), Italia 155.138 (2,63; comprese le sigle CI, OG, OT, VS). `update_runts_public.py` pubblica valori e `meta.benchmark` dopo aver ricontrollato conteggi e rapporti.
- Domande verificate: `drafts/regen_questions.py` (fuori dal repository) riproduce prima tutti i valori attesi esistenti con le ancore vecchie (78 controlli, 0 differenze), poi li sostituisce con quelle nuove; le osservazioni sono in ordine di codice, le frazioni RUNTS restano non ridotte. `benchmark_gap` resta rifiutato in Chiedi per entrambi.

## Chiusura definitiva di storici e confronti: lotto 5 (1/3), servizi (29 novembre 2026)

- RSA accreditate: `rsa_history.py`, aggiornatore `toscana-rsa-history`, snapshot `toscana-rsa-accreditate-serie.json` (elenchi PDF regionali 2022–2025 della pagina «Elenco strutture del sistema sociale integrato accreditate», righe con prima colonna «RSA - Residenza»). La lettura 2025 riproduce l'impronta `recordsSha256` congelata; `repair_dates` corregge e registra «A 18/03/2022» (Firenze 2022). Conteggi 5/0/0/2/2/0/4 in ogni anno; Chiedi accetta la serie solo se coincide (impronte health_facilities#13–14).
- Età: `posas_history.py`, aggiornatore `istat-posas-history` (flag `istatPosasHistory`), snapshot `istat-posas-eta-serie.json` (POSAS 2019–2026, 8 fasce, residenti Toscana/Italia e province). Righe di piè di pagina scartate (errore se una riga troncata sembra un Comune). Serie per fascia in `componentSeries` part-0..7; `meta.historyShareOf` = «residenti» dà la didascalia (il reddito usa «dichiaranti»).
- Sedi scolastiche: `school_sites_history.py`, aggiornatore `mim-school-sites-history` (flag `mimSchoolSitesHistory`), serie 2015/16–2026/27 e confronto 2026/27 solo ogni 1.000 residenti (`benchmark.tuscany/italy` nulli, valori in `benchmark.normalized`): Versilia 0,91, Toscana 0,87 (3.200 sedi, 273 Comuni), Italia 0,87 (escluse le province 007, 021, 022 senza anagrafe MIM; copertura 97,9% dei residenti). I contratti A3, semantico e dei contenuti accettano ora questo confronto solo per residenti.
- Ospedali (decisione di Ema: anno 2023, residenti al 1/1/2024): `hospital_history.py`, aggiornatore `salute-hospitals` (eseguito fuori dalla CI, Salute raggiungibile), snapshot `salute-posti-letto-serie.json` (file «posti letto per stabilimento» 2010–2023; strutture = coppie distinte struttura/subcodice, posti sommati). Il valore pubblicato passa al 2023; confronto solo ogni 10.000 residenti: Versilia 37,0, Toscana 32,59 (11.930/3.660.530), Italia 36,08 (212.768/58.971.230). Chiedi: periodo 2023 (2024–2026 rifiutati), impronte hospital#1–2, stato del monitor e profilo della nuova URL in `source-registry.json`.
- Prima infanzia: `infancy_history.py` legge anche i Comuni senza codice Istat (nomi) e la colonna della capienza totale; rifiuta le colonne «Pop 3-36»/«stima». Serie 2023/24–2024/25: il 2022/23 si ferma perché la colonna dei bambini 3-36 mesi manca (nel file c'è solo una stima), il 2018/19 è per ambito.
- Rimangono per il lotto 5: PNRR al 19/11 con Toscana e RUNTS alla nuova data con Toscana/Italia (PR 2, decisioni di Ema); spesa sociale per area, famiglie conviventi, opere pubbliche e confronto dell'affluenza con anteprima (PR 3).

## Chiusura definitiva di storici e confronti: lotto 4, reti (29 novembre 2026)

- Le fonti del lotto non rispondono dal container (AGCOM, PUN, MIMIT, Istat, GTFS regionale): sonde e acquisizioni passano dal bot. `probe_source_files.py`: occorrenze di un'espressione negli script JavaScript (`match`), limite di 150 MB con dimensione e inizio decompresso dei file ZIP troppo grandi (una sonda sul file Istat da 189 MB aveva fatto interrompere la corsa).
- FTTH: `ftth_history.py`, aggiornatore `agcom-ftth-history` (flag `agcomFtthHistory`), snapshot `agcom-ftth-serie.json`. Serie trimestrale per copertura DESI ed entro 20 m: 31/3, 6/7 e 5/10/2026. Si ferma al 31/12/2025 perché AGCOM cambia la base delle famiglie residenti (Camaiore 14.408 → 13.119; Massarosa 15 famiglie a dicembre); fino a settembre 2025 il CSV ha un altro tracciato. Il catalogo report.js scrive alcune date con una cifra (30/6/2025): `editions()` le legge, `audit_agcom_primary.dated_primary_candidates` no. Chiedi accetta la serie solo se coincide con lo snapshot (`history_row_matches`, impronte `connectivity#5–6`); le operazioni storiche restano chiuse. Conteggi di famiglie: serie non disponibile (Forte dei Marmi mai valorizzato), confronto non applicabile (decisione di Ema), in `apply_enrichment_evidence_audit15.py`.
- Carburanti al 27/11/2026: file MIMIT scaricati da Ema (il sito non risponde ai runner), `update_fuel_prices_mimit.py` eseguito sui file locali come il 14/11; mediane ricontrollate con un calcolo indipendente. Confronto Toscana/Italia (`fuel_benchmark.py`, `mimit-carburanti-benchmark-2026-11-27.json`): mediana degli impianti del territorio con gli stessi filtri; benzina self Toscana 1,920 (1.423 impianti), Italia 1,920 (20.304); gasolio 2,199 e 2,197. Aggiornati stato del monitor, ancore di `test_semantic_energy_adapters.py` (896 celle, 128 nulle), 21 domande `energy_fuel_*` (valori e graduatorie dai CSV); impronte energy#1, #3, #4, municipal_tax#1–2.
- Colonnine (decisione di Ema: ripubblicare dalla PUN): livelli ArcGIS pubblici `Comuni_Italiani`, `Regioni_Italiane`, `Installazioni_storico` (services-eu1.arcgis.com), al 1/10/2025; i valori pubblicati finora non sono riproducibili. I cruscotti GSE (gse-sta, hub-pun-gse) sono privati (403).
- Pendolari: file Istat «DCSS_ISTR_LAV_PEN_2 — intero ds» (189 MB, solo download). Trasporto pubblico: il GTFS del 26/8 non è più scaricabile; ricalcolo su una data nuova approvato da Ema.
- Trasporto pubblico al 2 dicembre 2026 (mercoledì con le scuole aperte; data scelta da Ema): `scripts/gtfs_tpl.py` (confini Istat, feed Autolinee Toscane e Trenitalia, nessuna dipendenza esterna), aggiornatore `tpl-gtfs --date --label` (richiesta `tplGtfs`), snapshot `mobilita-tpl-2026-12-02.json` (il 26/8 resta conservato e verificato). Controllo di metodo: stesso file Trenitalia del 26/8, corse ferroviarie del 26/8 riprodotte 7/7. Corse Versilia 1.646 (10,38 ogni 1.000), Toscana 15,28 ogni 1.000 (55.926 corse, 270/273 Comuni serviti); punti di accesso 859 (5,42 ogni 1.000), Toscana 9,09; ampiezza oraria media 16,26 h, Toscana 16,34 h (Comuni serviti). Confronto Toscana in `meta.benchmark` (media dei 273 Comuni sulla scala assoluta, `benchmark.normalized` per la scala per 1.000); la pagina Confronta usa il confronto della scala visualizzata (`benchmarkMetric` in `03.txt`). Chiedi: date `2026-12-02`, `benchmark_gap` rifiutato con `tpl_geographic_benchmark_not_reviewed`; impronte tpl#1–2, road#3; 101 domande `tpl_*` ricalcolate dalla trascrizione dello snapshot.
- Pendolari fuori Comune: confronto Toscana/Italia classificato non disponibile (decisione di Ema): il file Istat completo ha `RP_COM_DAY` solo per 2018 e 2019, i valori 2021 della matrice non si riproducono (Massarosa 71,4% contro 62,9%).

## Chiusura definitiva di storici e confronti: lotto 3, personale comunale (28 novembre 2026)

- `scripts/rgs_staff_history.py`, aggiornatore `rgs-staff-history` (flag `rgsStaffHistory`), snapshot `rgs-personale-serie.json` (serie, in build da `materialize_annual_histories.py`) e `rgs-personale-benchmark-2024.json` (confronto, in build da `materialize_closure_benchmarks.py`, che ora accetta moduli con più indicatori: `METRICS`, `BENCHMARK`, `apply_benchmark`).
- Fonte: file OpenBDAP «Dipendenti Pubblici» per Ente di ogni anno (Occupazione e Turnover, Anzianità, Assunzioni e Cessazioni per causale; 2010–2024, il 2009 non esiste) e API formazione RGS. Comuni identificati dal Codice Ente BDAP del 2024 (stesso Codice Istituzione in ogni anno). Il portale è lento e a volte chiude la connessione: i quattro file dell'anno si scaricano in parallelo. L'intestazione del file Cessazioni contiene tabulazioni («Codice Istituzi\t\tone»), ripulite in lettura.
- Corsa del bot 28/11 (identica alla prova fuori dalla CI, flag riportato a false): personale e turnover 2010–2024; struttura per età 2018–2024; formazione 2022–2024 (Forte dei Marmi senza dati RGS nel 2021 e in diversi anni precedenti: risposta vuota, non convertita in zero); dipendenti per 1.000 residenti 2019–2024 (denominatore = indicatore «Popolazione residente», che parte dal 2019; 2024 identico al pubblicato).
- Età: oltre al totale per età = personale, le fasce devono essere coerenti con l'anno prima (55+ e 40+ calano al più dei cessati e crescono al più della fascia quinquennale precedente più gli assunti; fascia assente nel file = zero, il totale è già riconciliato). Senza questa regola la serie partirebbe dal 2010, ma Viareggio 2016–2017 e Forte dei Marmi 2018 perdono più ultra55enni dei cessati. Resta un salto non escludibile con regole certe: Viareggio 55+ 9,0% nel 2020 e 43,7% nel 2021.
- Confronto 2024 (stessa corsa): 55 anni e oltre Versilia 39,6%, Toscana 40,2% (270/273 Comuni, 99,9% dei residenti; escluso Tresana, età ≠ personale), Italia 45,4% (96,7%). Turnover netto Versilia 1,1%, Toscana 1,3% (271/273), Italia 0,9% (96,9%): prima era bloccato perché i Comuni senza assunti o cessati non hanno righe per causale; ora valgono zero solo se il file Turnover dichiara zero. Formazione (media totale RGS) Versilia 1,17, Toscana 2,13, Italia 1,74: riga «Funzioni locali», perché con più comparti la riga «TOTALE» somma le medie dei comparti (in Toscana Istruzione e ricerca ha medie negative); per i sette Comuni le due righe coincidono. Copertura sui residenti dal P2 Istat 2024 congelato in `a3-rgs-staff-benchmark-2024.json` e dall'Anagrafe Enti BDAP (`export/csv/Anagrafe-Enti---Ente.csv`; il dump CKAN risponde «Cannot convert data to csv»).
- Frontend: sulla pagina Confronta le misure composite `securityMeasures` con `benchmark.part` mostrano il riquadro solo sulla lettura confrontata (`securityMeasuresBenchmarkMarkup`, solo righe aggiunte in `03.txt`). Le serie per lettura sono in `componentSeries` (chiave `selectorLabel`).

## Chiusura definitiva di storici e confronti: lotto 2 (27 novembre 2026)

- `incomeDistribution`: confronto Toscana/Italia 2024 (`income_distribution_benchmark.py`, materializzato in build da `materialize_closure_benchmarks.py`). Stesso file comunale MEF e stessa regola dei valori comunali; entrano i Comuni con al più le classi estreme oscurate, copertura dichiarata sui contribuenti (Toscana 244/273, 99,1%; Italia 5.638/7.897, 96,3%), soglia 90%. Quota «Fino a 15.000 €»: Versilia 35,7%, Toscana 30,7%, Italia 33,8%. I sette Comuni ricalcolati devono coincidere con le quote pubblicate. Aggiornatore `mef-income-distribution-benchmark` (flag `mefIncomeDistributionBenchmark`).
- `fiscalRecoveryActivity`: serie 2024–2025 verificata in locale, non ancora acquisita dal bot (vedi SIOPE sotto) (`fiscal_recovery_history.py`, file SIOPE regionale di entrata, dicembre cumulato, codici «riscossa/o/e a seguito di attività di verifica e controllo», popolazione del file; 2025 identico ai 7 valori pubblicati). Il portale non serve oggi il CSV 2023 («Cannot convert data to csv») né il 2019: la serie si ferma e si allunga da sola quando il file torna. Aggiornatore `siope-fiscal-recovery-history`, materializzato da `materialize_annual_histories.py`.
- `financialDebtProfile`: confronto Toscana/Italia sulla lettura principale (debiti da finanziamento D1 dello Stato patrimoniale passivo / popolazione P2), aggiunto a `openbdap_benchmarks.py` come `DEBT` (membro patrimoniale facoltativo per archivio; Comune coperto se ha trasmesso il passivo, nessuna voce D1 = zero). Toscana locale 272/273; 7/7 identici ai pubblicati.
- `rigidExpenditureShare` (decisione di Ema, 27/11: «pesata, con confronto»): Versilia, Toscana e Italia come media degli indicatori ufficiali 1.1 ponderata sugli accertamenti dei primi tre titoli (numeratore = indicatore × entrate correnti; `RIGID` in `openbdap_benchmarks.py`, archivi «Piano degli indicatori» per regione). Il valore Versilia passa dalla mediana (22,75%) alla media ponderata (24,8%), in build da `materialize_openbdap_benchmarks.py`. Approssimazione dichiarata per i Comuni con Fondo anticipazione DL 35/2013 (nel denominatore ufficiale, non pubblicato a parte). Toscana locale: 256 Comuni con indicatore, 30,6%.
- SIOPE: snapshot `siope-recupero-fiscale-serie.json` NON ancora acquisito dal bot. Il portale bdap-opendata ha risposto «Cannot convert data to csv» per 2025 e 2024 in due corse del bot (27/11 15:31 e 18:38 UTC, 3 tentativi a 30 s per anno) e anche da qui la sera del 27/11; la stessa mattina li serviva. Flag `siopeFiscalRecoveryHistory` riportato a false: rilanciarlo (con un nuovo `pass`) quando il CSV torna servito. Finché manca lo snapshot la serie resta non pubblicata.
- `rigidExpenditureShare`, corsa del bot 27/11 18:38: Toscana 30,00% (272/273, 99,9% dei residenti), Italia 35,96% (6.930/7.897, 91,5%); Versilia ponderata 24,80%. Prima corsa rifiutata per copertura (Toscana 87,6%, Italia 64,9%): 16 Comuni toscani (Pisa, Grosseto, Scandicci…) compilano l'1.1 solo nella colonna «al netto della Missione 13», ora letta quando è l'unica compilata (dove ci sono entrambe e non zero coincidono; lo zero nella colonna alternativa è un segnaposto e non vale); Lombardia e Veneto erano scartate intere per due Comuni fusi con valori diversi sullo stesso codice (018094, 024129), ora esclusi solo quei codici. Snapshot: `indicatorAlternateColumn`, `indicatorAmbiguousCodes`.
- `availableAdministrationResultPerResident`: confronto sbloccato rieseguendo `openbdap-benchmarks --year 2025` dopo #670 (prima bloccato da Camaiore 2025).

## Rendiconti OpenBDAP ritrasmessi (27 novembre 2026)

- Il controllo mensile verificava solo la pagina del portale OpenBDAP: un Comune che ritrasmette il rendiconto cambia l'archivio regionale, non la pagina. `scripts/openbdap_refresh.py` riscarica gli archivi toscani «Schemi di bilancio» e «Piano degli indicatori» 2019–2025, ricalcola i campi di `bilanci-v1.6.0.json` con `build_bilanci_snapshot.build_year` e applica le differenze a snapshot (`refreshLog` con vecchio/nuovo valore e impronta degli archivi) e catalogo (valore, serie, aggregato Versilia) con le formule di `update_bilanci_v160`. Passo `openbdap-refresh` nel giro mensile dopo `agcom-ftth`.
- Prima corsa (bot, 27/11): tre campi cambiati — Camaiore 2025 avanzo disponibile 0502 (−2.933.594,69 → −3.656.681,90), Seravezza 2024 avanzo 0502 (1.860.329,57 → 1.747.002,33) e impegni titolo 1 (13.072.762,62 → 13.072.722,14). Indicatori toccati: `availableAdministrationResultPerResident` (Camaiore 2025 −92 → −115 €/ab., Versilia 108,26 → 103,71), `currentExpenditureCommittedPerResident` e `currentPaymentCapacity` (solo serie 2024 di Seravezza, sotto l'arrotondamento). Ripinnata solo `road#3` (impronta dell'intero catalogo); dossier rigenerati (solo impronte); flag riportato a false.

## Chiusura definitiva di storici e confronti: lotto 1 (27 novembre 2026)

- Obiettivo deciso da Ema (27/11): nessuna coppia storico/confronto resta «disponibile non acquisita»; ogni voce è pubblicata con la regola del valore corrente o classificata con evidenza verificata alla fonte. Dopo la #668: 51 storici e 53 confronti aperti, divisi in sei lotti per fonte.
- `wasteServiceCost`: serie 2020–2024 ISPRA CTOTab (`waste_cost_history.py`, solo righe «N. di comuni» = 1; nel 2019 Camaiore non ha riga comunale).
- `tourismSeasonality`: serie 2024–2025 (`seasonality_history.py`, unici anni con la tavola comunale mensile scaricabile).
- Capacità ricettiva Istat: storico SOURCE_UNAVAILABLE (dal 2025 inclusi gli «altri alloggi privati»), con `_revise_metric` in audit-15.
- Trovato per il lotto 2: il risultato disponibile 2025 di Camaiore pubblicato (−2,93 mln, archivio OpenBDAP di agosto) differisce dall'archivio attuale (−3,66 mln, novembre); il controllo mensile sorveglia solo la pagina del portale OpenBDAP, non gli archivi dei rendiconti.

## OMI semestrale, edilizia scolastica ferma, TARI senza confronto (26 novembre 2026)

- `scripts/omi_history.py`: per Comune solo semestri consecutivi in cui l'elenco completo delle zone è uguale a quello del semestre pubblicato e le zone con la riga «Abitazioni civili» NORMALE sono quelle pubblicate (il catalogo pubblica solo queste: Viareggio ha anche R3 senza riga residenziale). Esito: Forte dei Marmi 2006-S1→2026-S1 (41 semestri), Massarosa e Seravezza 2014-S1→ (25; zone diverse nel 2013-S2), Camaiore, Pietrasanta, Stazzema, Viareggio 2024-S2→ (4; zone ridisegnate). Semestri comuni 2024-S2–2026-S1.
- La consultazione OMI limita i runner GitHub (2 semestri in 50 minuti): con l'ok di Ema (26/11) la serie è letta fuori dalla CI (`acquisitionEvidence.where`). Ripresa: snapshot `INCOMPLETE` con `partial` (semestri già letti per Comune, `allZones` sul semestre pubblicato) e `--deadline`; il materializzatore ignora uno snapshot incompleto.
- Frontend: lo storico OMI segue vendita/affitto (`componentSeries.sale/rent`).
- Edilizia scolastica: PR #666 chiusa senza fondere; anagrafe MIM identica 2021/22–2024/25 nei 7 Comuni e nei 5 dataset, variazione 2020/21 dovuta alla compilazione. `serie_storica` SOURCE_UNAVAILABLE in `apply_enrichment_evidence_audit15.py`. Il codice resta sul ramo `feat/storico-edilizia-scolastica`.
- TARI: nessuna stima ufficiale Toscana/Italia della famiglia tipo con copertura ≥90% (Cittadinanzattiva solo capoluoghi); `materialize_tari_note.py` aggiunge in build il rimando al costo del servizio ISPRA (`wasteServiceCost`). RSA: elenchi regionali 2022–2024 non trovati agli indirizzi attesi, storico rinviato.

## Fasce di reddito: serie 2012–2024 (25 novembre 2026)

- `scripts/income_distribution_history.py`: file comunali MEF «Redditi e principali variabili IRPEF» di ciascun anno (stessi archivi di `taxpayers_history`), otto classi di reddito complessivo sommate nelle quattro fasce pubblicate, denominatore = dichiaranti nelle classi valorizzate (stessa regola del 2024 pubblicato, che deve coincidere). Oscurate ammesse solo `le0` e `over120k`; con una classe intermedia oscurata il Comune resta n.d. per quell'anno (Forte dei Marmi 2023, Stazzema 2015 e 2023, elencati in `method.historyNote`). Intestazione 2014 «minore di zero euro» ammessa.
- Aggiornatore `mef-income-distribution-history` (richiesta `mefIncomeDistributionHistory`, corsa del bot), snapshot `mef-fasce-reddito-serie.json`, materializzatore `materialize_income_distribution_history.py` (dichiarato nel contratto): `componentSeries` `part-0…3`, `series` = «fino a 15.000 €».
- Frontend `assets/ux-history.js`: `historyChoiceFor` porta lo storico delle distribuzioni sulla fascia scelta (il reddito medio non ha serie: i file più vecchi non hanno il totale del reddito complessivo), nota `distributionHistoryNote`. Il grafico confronta solo anni con 7/7 valori, quindi 2015 e 2023 non compaiono.
- Chiedi: l'operazione `series` su `incomeDistribution` resta bloccata (`mef_history_not_frozen`) fino agli aggiornamenti di Chiedi.

## Storici e confronti rimasti indietro; addizionale IRPEF 2012–2025 (25 novembre 2026)

- Verifica A3 sul sito pubblicato (228 indicatori): nessun dato acquisito fuori dal sito. Storici: 137 pubblicati, 59 disponibili alla fonte e non acquisiti, 26 senza anni passati alla fonte, 6 non applicabili. Confronti Toscana/Italia: 163 pubblicati (53 solo Toscana, quasi tutti ARS), 53 disponibili non acquisiti, 12 senza dato confrontabile. Ordine deciso con Ema: storico IRPEF e fasce di reddito, confronto TARI, storico edilizia scolastica, storico RSA e OMI; aggiornamenti di Chiedi dopo.
- `scripts/irpef_history.py`: elenchi MEF annuali delle aliquote (`download.php?anno=A`, pubblicati dal 2007), stessa regola di `irpef_benchmarks.rule/amount`. Negli elenchi più vecchi si uniformano solo varianti di scrittura (`WORDING`: «aliquota ordinaria», «sino a», «superiori a»/«maggiore di», «applicabile a» ripetuto, migliaia con la virgola, simbolo €), registrate per Comune e anno in `wording`; l'anno corrente non ne deve avere. Solo anni consecutivi con 7/7 leggibili: 2012–2025 (nel 2011 Pietrasanta ha scaglioni riservati a una classe di reddito, `stoppedAt`).
- Aggiornatore `mef-irpef-history` (richiesta `mefIrpefHistory`, corsa del bot sul runner), snapshot `mef-irpef-serie.json`, materializzatore `materialize_irpef_history.py` (dichiarato in `ci/build-materialization-contract.json`): `componentSeries` per scenario, `series` = 20.000 €.
- Chiedi: l'adattatore dei tributi accetta nel catalogo costruito solo la serie uguale allo snapshot fissato (`municipal_tax#9/#10`), nel catalogo sorgente solo il 2025; le operazioni sul tempo restano bloccate (`municipal_tax_single_snapshot_no_history`) fino agli aggiornamenti di Chiedi.
- Fasce di reddito: lo storico si ricava dagli stessi archivi MEF comunali, ma il tipo `distribution` non mostra serie per parte: serve una modifica del frontend con anteprima.

## IMU seconda casa: confronto Italia in quattro gruppi di regioni (24 novembre 2026)

- Toscana: 273 Comuni in circa 25 minuti di CI (≈5,6 s a Comune). Italia (≈7.900 Comuni) in sequenza ≈12 ore, oltre il limite di 90 minuti del job.
- `imu_benchmarks.py`: prospetti letti in parallelo (`WORKERS = 8`, al massimo 8 richieste insieme al MEF) e quattro gruppi `ITALY_GROUPS` (`italia-1`…`italia-4`, circa 2.000 Comuni ciascuno), uno per corsa: richiesta `mefImuBenchmark` con `scope` del gruppo, snapshot `mef-imu-benchmark-italia-N-AAAA.json`.
- Gruppo 1: 17 minuti. Gruppi 2+3 nella stessa corsa: annullati a 90 minuti senza commit e senza log di avanzamento (in locale 16 Comuni lombardi in 12 s). Ora `read_all` usa thread daemon con scadenza `DEADLINE` (65 minuti per gruppo) e avanzamento ogni minuto nel log: un prospetto che blocca un thread non ferma la corsa, i Comuni non letti restano fuori con il motivo e pesano sulla copertura. Un gruppo per corsa. Gruppo 2 da solo (25/11): dopo ~70 Comuni nel primo minuto il MEF ha rallentato le risposte al runner (timeout URLError su 142 Comuni, ~3 Comuni al minuto; in locale nello stesso momento 16 Comuni in 19 s): 77/2062 letti in 65 minuti. Ora la corsa riprende dallo snapshot del gruppo già committato (`resumable`: stessi anno, ambito ed elenchi Istat/POSAS): tiene gli esiti definitivi (ok, missing, ambiguous) e rilegge solo gli errori. Ogni nuova corsa dello stesso gruppo si ottiene cambiando `pass` nella richiesta. Seconda corsa: stesso schema (~110 Comuni nel primo minuto, poi blocco), 188/2062. Decisione di Ema (25/11): prospetti dei gruppi 2–4 letti fuori dalla CI, dove il MEF risponde normalmente (~2 Comuni/s). Istat non è raggiungibile fuori dalla CI: il bot scarica elenco Comuni e POSAS (gruppi 3 e 4 con `deadline` 120 s nella richiesta), poi in locale `--reuse-lists` riprende elenchi, residenti e impronte dallo snapshot del gruppo e rilegge solo i prospetti MEF. `acquisitionEvidence.where` dichiara runner GitHub o lettura fuori dalla CI; `combine` continua a esigere le stesse impronte Istat/POSAS in tutti i gruppi. Esito (25/11): gruppi 2 2061/2062, 3 2103/2116, 4 1698/1733; Italia unita 1045,48 € su 7348/7399 Comuni nel perimetro IMU (99,75% dei residenti), 497 Comuni TAA/FVG esclusi, Versilia 7/7; Toscana 1060,11 €. I file dei quattro gruppi restano nel repository: sono l'ingresso di `--scope italia` e la prova di dove è stato letto ciascun gruppo. Richiesta azzerata.
- `--scope italia` non scarica nulla: `combine` unisce i quattro gruppi e rifiuta gruppi mancanti, elenchi Istat/POSAS diversi (sha256), Comuni in più gruppi, regioni diverse da quelle attese o che non coprono le venti. Scrive `mef-imu-benchmark-italia-AAAA.json`.
- Perimetro Italia (decisione di Ema, 24/11): fuori Trentino-Alto Adige e Friuli-Venezia Giulia (`NOT_IMU`, province 021, 022, 030, 031, 032, 093), che applicano IMI, IMIS e ILIA al posto dell'IMU; nel gruppo 1 erano 497 Comuni «senza prospetto» (copertura del gruppo 72%). `combine` li toglie dal denominatore, li elenca in `excluded` e si ferma se in uno di loro si legge un prospetto IMU.
- Il materializzatore aggiunge l'Italia con le stesse condizioni della Toscana (qualityGate, anno, 7 aliquote identiche alle pubblicate, copertura ≥ 90%); senza snapshot valido resta «in preparazione».

## IMU seconda casa: definizione «abitazione a disposizione» e confronto Toscana (24 novembre 2026)

- Decisioni di Ema:
  - confronto prima per la Toscana, poi per l'Italia;
  - definizione = aliquota per le «abitazioni a disposizione» (non locate né in comodato) se il prospetto la indica, altrimenti «Altri fabbricati».
- Pietrasanta ha «Abitazione a disposizione 1,14%» già nel prospetto 2026 di dicembre 2025 (ID 13466), oltre che in quello di luglio 2026 (ID 19705). Il valore pubblicato, 1,06% («Altri fabbricati»), non è quello di una seconda casa vuota.
- Forte dei Marmi, Seravezza e Stazzema: nessuna riga «a disposizione» nel prospetto 2026, resta «Altri fabbricati».
- Camaiore, Massarosa e Viareggio usano le aliquote 2025, così come il punto 2025 della serie: sonda `mefFiscalProbe [2025]` per i testi dei prospetti 2025.
- Letti i prospetti 2025 e 2026 dei sette Comuni con la nuova regola: cambia solo Pietrasanta, 1,06% → 1,14% (ID 2926 del 2025 e ID 13466/19705 del 2026, «Abitazione a disposizione»). `costi-fiscalita-2026.json` corretto, con `line` per Comune e `prior2025` per Pietrasanta. Materializzatore TARI/IMU rieseguito: media Versilia 1.105,71 €. Impronte `municipal_tax#5/#6` e 4 domande verificate di Pietrasanta aggiornate.
- `scripts/imu_benchmarks.py`: regola di lettura del prospetto standard.
  - «Abitazione a disposizione» se la riga vale per la A/2 e non ha requisiti del soggetto passivo, condizioni ulteriori o inagibilità; altrimenti «Altri fabbricati».
  - Due righe «a disposizione» diverse o un Comune fuso con aliquote differenziate rendono il prospetto ambiguo: Comune escluso.
  - Vale l'ultimo prospetto dell'anno pubblicato entro il 28/10, altrimenti quello dell'anno precedente.
- Aggiornatore `mef-imu-benchmark --year --scope` (richiesta `mefImuBenchmark`), snapshot `mef-imu-benchmark-toscana-2026.json`, materializzatore `materialize_imu_benchmark.py`: media pesata per i residenti POSAS al 1° gennaio dello stesso anno (quelli dell'anno dopo non esistono ancora: la prima corsa CI aveva avuto 404 su POSAS_2027), pubblicata solo con le sette aliquote lette identiche a quelle pubblicate e copertura ≥ 90%. Italia vuota fino allo snapshot nazionale.
- Prova locale sui 273 Comuni toscani: 272 letti; escluso Casciana Terme Lari (fuso con aliquote differenziate). 33 con «abitazione a disposizione» (es. Lastra a Signa 0,25%, Cecina 1,14%); esclusi dalla riga «a disposizione», perché riservata o condizionata, Arezzo, Fiesole, Calcinaia, Capoliveri, Greve, Firenzuola, Rosignano.

## Radar: contributi alle edicole, Comuni come condizione territoriale (24 novembre 2026)

- Run del 23/11 sera: entrata «Contributi per distribuzione e commercio al dettaglio di giornali e pubblicazioni periodiche» (Regione, scadenza 15/12). Destinatari: edicole, punti vendita e distributori; i Comuni compaiono solo come luogo («a2 limitatamente ai Comuni privi di soggetti esercenti…», «ogni Comune servito»).
- Causa: la voce sui destinatari è una sola frase (il taglio non spezza dopo una virgoletta, «…periodiche”. B)»), e «ai Comuni privi di» la rendeva comunale. `MUNICIPAL_AS_PLACE` ora comprende «ai/nei/dei Comuni privi di / sprovvisti / senza / carenti / che non hanno». Verificato sul testo reale della pagina: scartata. Versione delle regole 1.6.
- Stabilità: il 24/11 la scheda sbagliata era pubblicata, il conteggio dei 14 giorni riparte.

## Farmacie: serie 2019–2025 ogni 1.000 residenti (23 novembre 2026)

- Decisione di Ema: pubblicare la serie 2019–2025 (sonda in #654: il 31/12/2024 ricostruito dal file corrente coincide con il file di fine 2024, Comune per Comune; il 2025 con i valori pubblicati).
- `scripts/pharmacy_history.py`: sedi con codice univoco valide al 31/12 dagli intervalli di validità del file corrente (nome datato letto dalla pagina del dataset, TLS permissivo), 2025 vincolato ai conteggi di `a3-health-pharmacies-benchmark-2025.json`, 2024 confrontato col file di fine 2024 finché resta online.
- Aggiornatore `salute-pharmacies-history` (richiesta `salutePharmaciesHistory`), snapshot `data/source-snapshots/salute-farmacie-serie.json`, materializzatore `materialize_pharmacy_history.py` dopo il confronto IRPEF: tasso = sedi al 31/12/Y / residenti al 1/1/(Y+1) × 1.000, arrotondato a due decimali come il valore pubblicato.
- Audit A3: `('pharmaciesPer1000', 'serie_storica')` tolta dalle coppie attese come mancanti (ora ACQUIRED), come per la densità.
- Sedi invariate dal 2019 al 2025 (56): il tasso cambia solo con i residenti (Forte dei Marmi 0,70 → 0,76). Prima del 2019 mancano i residenti pubblicati (totale 47 nel 2014, 52 nel 2016).
- Chiedi resta sul singolo anno (`health_facilities_single_snapshot_no_history`): aggiornamento rimandato con gli altri di Chiedi. L'adattatore prima voleva le righe farmacie senza serie; ora accetta nessuna serie (catalogo sorgente) oppure esattamente quella ricostruita dallo snapshot fissato (`health_facilities#11/#12`) sui residenti pubblicati, con il 2025 uguale ai conteggi pubblicati (catalogo costruito): nessuna operazione temporale aperta.

## Farmacie: sonda CI dei file storici del Ministero della Salute (23 novembre 2026)

- Il file congelato `FRM_FARMA_5_20251231.csv` riporta per ogni farmacia solo l'ultima registrazione: ricostruire gli anni passati sottostima (Massarosa 1 farmacia nel 2017). Per la serie servono file datati di fine anno.
- Sonda `sourceProbe`: pagina del dataset sul portale storico (`idPag=5`) e sul nuovo portale, con i collegamenti `FRM_FARMA`, più quattro file di fine anno con lo stesso schema di nome (2024, 2023, 2021, 2018). Esito in `data/source-probes/salute-farmacie-*.json`. Primo giro: tutte le richieste rifiutate con «SSLV3_ALERT_HANDSHAKE_FAILURE»; `probe_source_files.fetch` ora riprova con TLS permissivo (`SECLEVEL=0`, come `LEGACYTLS` nelle sonde mensili) solo su quell'errore.
- Secondo giro: esiste `FRM_FARMA_5_20241231.csv` (56.284 righe); 2023, 2021 e 2018 danno 404. La pagina del dataset elenca solo il file corrente (`FRM_FARMA_5_20261122`, CSV/XML/JSON). Il file contiene più righe per farmacia con intervalli di validità dal 2005 (es. cambio di titolare): la storia c'è, la nota precedente va verificata. Terzo giro: righe dei sette Comuni dal file corrente e da quello 2024, per confrontare il 2024 ricostruito con il 2024 dichiarato allora.
- Esito del terzo giro (148 righe dei sette Comuni nel file del 22/11/2026, 141 in quello 2024): il 31/12/2024 ricostruito dal file corrente coincide Comune per Comune con il file 2024 (56 farmacie: Camaiore 11, Forte dei Marmi 5, Massarosa 6, Pietrasanta 9, Seravezza 4, Stazzema 1, Viareggio 20), e il 2025 coincide con i valori pubblicati. Le registrazioni chiuse restano nel file con la data di fine, dal 2005. La nota precedente («Massarosa 1 farmacia nel 2017») veniva dallo snapshot congelato con le sole sedi attive: dal file completo Massarosa ne ha 6.
- Serie ricostruibile 2014–2026 (totale: 47 nel 2014, 52 nel 2016, 56 dal 2019). Verifica incrociata possibile solo sul 2024 (unico file storico rimasto online). Per il tasso servono i residenti di ciascun anno: la serie della popolazione pubblicata copre 2019–2026. Richiesta di sonda azzerata.
- Correzione di una nota del 22/11: la pagina pubblica del Radar carica `opportunity-preview-v044.css` (anche il badge «Nuova» ha i suoi stili); il collegamento mancava solo nella mia anteprima locale.

## Radar: fonti mute e rinnovo delle prove dalla pagina ufficiale (23 novembre 2026)

- Le cinque fonti «mute» (zero segnalazioni) non sono rotte:
  - Erasmus+, CEF e Horizon sorvegliano ciascuna una sola pagina, la stessa della prova di copertura, letta con successo a ogni run, e senza novità da estrarre;
  - Ministero del Turismo: l'elenco si legge, ma pubblica solo decreti, graduatorie ed eventi;
  - CERV: pagina di programma senza bandi; i bandi CERV arrivano dal portale Funding & Tenders.
- `opportunity_evidence_renewal.renewal`, usato da `_residual_evidence_audit` (v0.4.3) e `_v044_evidence_audit`: la prova si rinnova se la fonte produce segnalazioni (`signals`) o se la pagina ufficiale della prova è stata letta con successo nel run (`evidence_page`, da `FETCH_TRACE`, URL configurato o finale). Fonte in errore o pagina non letta: nessun rinnovo. Così Erasmus+, CEF e Horizon non scadono il 6/1/2027.
- Rumore Prefetture: il 23/11 la coda interna aveva 204 voci di Prefetture di altre province (viabilità, PEC, partite, revisori). `classify_signal` le scarta come `other_prefecture` dopo le regole specifiche, salvo titoli con segni di finanziamento (bando non di gara/esame, contributi, fondi, videosorveglianza, Scuole sicure), scadenza aperta o riapertura. Lucca resta sempre. Sul run del 22/11: da 204 a 15.
- MIM enti locali: era controllata ogni 7 giorni (`checkEveryDays: 7`) e nei giorni intermedi la famiglia «education-school-infrastructure» risultava senza endpoint sano. Ora è letta ogni giorno (un bando MIM va intercettato il giorno stesso); le pagine rispondono in 2–5 secondi tranne l'elenco PN 2021-2027 (`pn20212027.istruzione.it`, timeout e 401 dal lettore), che resta `listing` per contratto: quando non risponde la fonte è «degraded» e il rapporto lo dice.
- `test_opportunity_radar_v043.py`: allineato a 38 fonti discovery (ANCI nazionale tolta in ce84d64e) e aggiunto ai due workflow del Radar, dove non girava.

## Radar: data ufficiale di pubblicazione sulle schede (22 novembre 2026, sera)

- Il 22/11 solo 9 schede su 41 avevano `published_at`. Ogni scheda mostra ora sotto il titolo «Pubblicato il … · nel Radar dal …» (`publication_line`), oppure «Data di pubblicazione non indicata dalla fonte».
- Schede automatiche: `opportunity_publication_date.publication_date` legge la data dalla pagina (JSON-LD `datePublished`, `article:published_time`, Dublin Core, poi «Data di pubblicazione» / «Pubblicato il» nel testo). Data futura, più vecchia di due anni o diciture discordanti: nessuna data. Una data della fonte strutturata prevale. Evidenza in `published_at_evidence`. Versione delle regole 1.5: tutte le schede automatiche si rileggono.
- Schede curate: `data/opportunity-publication-dates.json`, 12 date verificate il 22/11 sulle pagine ufficiali (NEB, SAI, EUCF, EUI peer review, SINFI), applicate solo dove manca la data. I programmi permanenti (ELENA, EEEF, InvestEU, CEB, Conto Termico…) restano senza data. EIT Delegate Cities: la pagina non dichiara una data.
- `detection_lag` usa la stessa data: con più date il ritardo di intercettazione diventa misurabile.
- Stile in `opportunity-preview-v04.css`, caricato dalla pagina pubblica del Radar insieme a `opportunity-preview-v044.css`.

## Radar: proroga MIM e Nidi gratis per le famiglie (22 novembre 2026, pomeriggio)

- Run delle 16:33 (dopo #647): edicole ritirata; restavano la proroga MIM «al 16 ottobre» e una scheda nuova «Nidi gratis 2026-2027 … rivolto alle famiglie».
- MIM: la rilettura (`origin: requalify`) passa la scadenza dedotta dal Radar (2028, fine lavori) come `deadline_at`, e `title_term` si applicava solo senza scadenza. Ora per le schede rilette il termine passato nel titolo prevale; una scadenza strutturata della fonte resta prevalente.
- Nidi: la voce sui destinatari («Famiglie con ISEE…») veniva letta insieme alla frase seguente sui Comuni che aderiscono alla misura (il taglio delle frasi non spezza dopo un anno, «2026-2027. Con…»), e `MUNICIPAL_AS_COLLABORATOR` la rende comunale. `PRIVATE_TITLE`: titolo «rivolto/riservato/destinato a famiglie, cittadini, imprese…» → scartato. Il taglio delle frasi dopo un anno resta da rivedere insieme alla regola «adesione».
- Versione delle regole 1.4: tutte le schede automatiche si rileggono al prossimo run. Verificato sulle 41 schede pubblicate: la nuova regola tocca solo le due sbagliate.

## Radar: pubblicazione parziale quando un gate di completezza blocca (22 novembre 2026)

- Prima: un gate fallito (copertura, completezza regionale, continuità, verifiche dirette in hold) bloccava tutto e i bandi nuovi già verificati restavano fuori finché il gate non tornava verde.
- Ora (`_apply_partial_publication` in `opportunity_daily_refresh.py`): con soli blocchi di completezza (`PARTIAL_GATES` in `opportunity_runtime_snapshot.py`) si pubblica lo stato precedente più le schede del run; la versione del run vince, ciò che il run archivia (scaduto, ritirato, assorbito) non torna. Backtest fallito o zero schede: blocco totale come prima.
- Lo snapshot dichiara `partialPublication` (blocchi, schede riprese con `partial_carryover`); il validatore daily e il seed del run successivo accettano solo un parziale dichiarato con blocchi di completezza.
- Il rapporto del run dice «PUBBLICATO IN PARTE» e la notifica dopo la pubblicazione parte sempre, con titolo «Radar pubblicato in parte». Ai fini della stabilità un run parziale conta come bloccato.

## Radar: prove di copertura rinnovate dal run (22 novembre 2026)

- Run del 22/11 bloccato con `coverageAudit=fail`: le prove manuali Sport/LIFE (`opportunity-coverage-evidence-v044.json`, verificate il 7/10) superavano i 45 giorni, anche se `pcm-sport` e `cinea-life` erano raggiunte con 6 e 4 segnalazioni.
- `_v044_evidence_audit`: una fonte raggiunta nel run (`ok` o `degraded`) che produce segnalazioni rinnova la prova (`renewedByRuntime`); una fonte muta o in errore resta scaduta e il gate resta attivo.
- Stesso blocco nella copertura residua v0.4.3 (`opportunity-coverage-evidence-v043.json`, 12 fonti, tutte al 7/10): `_residual_evidence_audit` applica la stessa regola, che rinnova 9 fonti su 12.
- Le 3 fonti mute (`eu-erasmus`, `eu-cef`, `eu-horizon`: raggiunte, zero segnalazioni) non si rinnovano dal run. Il 22/11 ho riverificato a mano le 12 pagine ufficiali e portato il file al 22/11 (ricevuta `reports/radar/coverage-revalidation-2026-11-22.json`). Le 3 mute scadono di nuovo il 6/1/2027 se nel frattempo non si sistema il loro parser (pulizia Radar, punto 2).
- Riverificate a mano anche le 2 pagine Sport/LIFE e portato `opportunity-coverage-evidence-v044.json` al 22/11: `test_opportunity_audit_gap_fixes` rigioca il Radar alla data di riferimento più recente fra i due file, che devono restare allineati.
- `test_opportunity_radar_v043.py::test_residual_sources_are_configured` (38 < 39 discovery) fallisce già su main e non gira in CI: da allineare nella pulizia.

## Serie storiche verificate e non pubblicate (22 novembre 2026)

Decisione di Ema: non pubblicare per ora. Note per i prossimi giri e per i dossier.

**Servizi per la prima infanzia** (`earlyChildhoodPotentialCapacityRate`)
- Acquisizione pronta e dormiente: `scripts/infancy_history.py`, aggiornatore CI `toscana-infancy-history`, richiesta `toscanaInfancyHistory` (false). Snapshot `data/source-snapshots/toscana-prima-infanzia-serie.json`, non materializzato.
- Serie omogenea solo 2023/24–2024/25. Dal 2022/23 indietro cambia definizione: «Pop 3-36 mesi» con decimali (Massarosa 335,5, quindi stima o media, non conteggio), numeratore con altri campi, nel 2014/15 senza codice Istat. Non vanno mescolati.
- Regola approvata da Ema: posti zero solo se nella riga «Totale servizi» e tutte le ricettività sono vuoti o zero (Seravezza e Stazzema 2023/24, elencati in `noServiceCells`). Ogni altro vuoto ferma la serie.
- **Quando riprendere:** con il file 2025/26 (stessa intestazione del 2024/25) la serie arriva a tre anni: riattivare la richiesta, poi materializzatore, motore (`CURRENT_ONLY` nel territorial adapter, come per l'intensità turistica) e anteprima.
- **Per i dossier:** fra 2023/24 e 2024/25 i posti sono invariati in 5 Comuni su 7; la quota sale soprattutto perché calano i bambini di 3–36 mesi (Camaiore 471→436, Massarosa 324→297, Seravezza 181→168, Stazzema 43→35). Unico aumento di posti: Pietrasanta 204→221. Seravezza e Stazzema restano senza servizi localizzati nel Comune.

**Edilizia scolastica** (cinque indicatori `schoolBuilding*`), PR #644 chiusa
- Riconciliazione 2024/25 perfetta (7 Comuni × 5 indicatori × tutti i campi), ma dal 2021/22 al 2024/25 l'Anagrafe MIM è identica ogni anno. Le sole differenze 2020/21→2021/22 sono completamenti di dati («non definito» → SI/NO; epoca di costruzione compilata per edifici esistenti). Una serie suggerirebbe cambiamenti mai avvenuti: **non ritentare** finché il MIM non pubblica aggiornamenti reali.
- Per i dossier: le risposte vanno lette come stato dichiarato e stabile dal 2021/22, non come esito recente di interventi.

**Farmacie per 1.000 abitanti**
- Il file ministeriale congelato contiene solo le farmacie attive, con la data dell'ultima registrazione: ricostruire il passato sottostima (Massarosa 1 farmacia nel 2017). Servono i file storici datati del Ministero della Salute, se esistono: da verificare con una sonda CI prima di ritentare.

## Confronto Toscana/Italia dell'addizionale comunale IRPEF (21 novembre 2026)

- `irpef_benchmarks.py` + aggiornatore CI `mef-irpef-benchmarks --year 2025`: elenco MEF delle aliquote di tutti i Comuni, codici catastali → Istat, residenti POSAS 1/1/2026. Stessa regola dei valori comunali; Toscana e Italia = media degli importi pesata per i residenti.
- «0*» nell'elenco definitivo = Comune senza addizionale (importo zero). Aliquote fino all'1,5% accettate (Comuni in riequilibrio). Esclusi i Comuni con regole ambigue per lo scenario (esenzioni per categoria che arrivano allo scenario, scaglioni scritti male).
- 2025: Toscana 273/273 Comuni (126,33 / 197,40 / 336,35 €), Italia 7.879–7.884 su 7.896, 99,5% dei residenti (139,10 / 216,87 / 366,51 €); 7/7 riconciliati.
- `materialize_irpef_benchmarks.py`: `meta.benchmark` sullo scenario predefinito 20.000 € e `meta.benchmarkScenarios` per i tre. Motore: `benchmark_gap` per totale e scenari (pin `municipal_tax#7/#8`); l'aliquota effettiva resta senza confronto.

## Radar: schede ritirate che la continuità rimetteva (21 novembre 2026, pomeriggio)

- Run delle 15:19: «Sostegno a edicole» ritirata dal qualificatore e rimessa da `_restore_recent_verified_continuity` come `cached_recent` (verifica di poche ore prima); la proroga MIM restava perché la versione delle regole non era cambiata e le schede non si rileggevano.
- Le schede ritirate escono dal Radar e vanno in archivio con `withdrawn_by_current_rules` / `expired_by_current_rules` (`_archive_withdrawn_auto_cards`); la continuità le riconosce e la grazia non rimette ciò che è in archivio con un motivo di ritiro.
- Le schede automatiche `cached_recent` restano del qualificatore e si rileggono. Versione delle regole 1.3: tutte le schede automatiche si rileggono al prossimo run.

## Gate browser: testo per screen reader (21 novembre 2026)

- «full» falliva a intermittenza su /chiedi/ per l'etichetta «La tua domanda» della mascotte (`.vm-sr`, 1×1 px con `clip`): nascosta per scelta, non troncata. Il controllo «testo nowrap troncato» salta ora gli elementi solo per screen reader (assoluti, 1×1, `clip: rect(0…)` o `clip-path: inset(50%)`).

## Radar: falsi positivi del 21 novembre e notizie uscite dalla coda

- Edicole («Bando in arrivo», destinatari imprese): i Comuni comparivano solo come luogo («situate nei comuni…», «per ogni Comune servito»). `MUNICIPAL_AS_PLACE` copre ora il plurale locativo.
- Proroga MIM «al 16 ottobre» pubblicata con scadenza 2028 (fine lavori): `title_term()` legge il termine nel titolo e, se è passato, la notizia è scaduta.
- «Toscana Diffusa – Interventi di riqualificazione» esclusa a torto: la Toscana diffusa (l.r. 11/2025, Allegato A DCR 10/2025) comprende Stazzema, Seravezza e la parte montana di Camaiore. `KNOWN_AREAS_WITH_VERSILIA`: un avviso riservato alla Toscana diffusa o ai Comuni montani non esclude la Versilia.
- Notizie scartate che escono dalla coda delle fonti (ICSC Sport/Cultura Missione Comune, 20/11): si rileggono dal cache, con titolo conservato o ricavato dall'indirizzo.

## Serie storica della densità abitativa (20 novembre 2026)

I residenti per km² hanno ora la serie 2019–2026 nei sette Comuni, senza nuove acquisizioni.

- Residenti al 1° gennaio di ogni anno (serie canonica della popolazione) / superficie Istat al 31 dicembre 2021, come il valore 2026. La superficie resta quella del 2021 perché i confini non sono cambiati nel periodo.
- `materialize_population_density_history.py` nell'overlay di build; l'ultimo anno deve coincidere con il valore pubblicato.
- Nel motore A6 la densità ammette serie, confronti per anno e variazioni; il confronto Toscana/Italia resta solo sul 2026 (`density_benchmark_period_not_frozen`). Le altre misure geografiche restano una sola fotografia.

## Radar: forma singola ammessa (20 novembre 2026)

- Issue #634, «Punti Digitale Facile»: l'avviso ammette i Comuni «sia in forma singola sia in partenariato», ma la scheda li indicava come partner.
- `opportunity_qualifier.single_form()`: se il testo ammette la forma singola e il partenariato non è «con i Comuni», il Comune è richiedente diretto. «In partenariato con i Comuni» resta partner.
- Versione della qualificazione 1.2: le schede automatiche già pubblicate vengono rilette al prossimo run.
- Gli importi restano fuori dalle schede automatiche, che rimandano all'avviso.
- Niente più attesa di 7 giorni sugli scarti: le pagine scartate di recente si rileggono ogni giorno, dopo le segnalazioni nuove e partendo da quelle lette da più tempo (`recheckedRejections`, `deferredRechecks` nel rapporto). Il 20/11 erano 272 pagine in attesa, 180 scartate come «non indica come presentare domanda».
- Scarti «non indica come presentare domanda» (180 il 20/11): 151 erano pagine di prefetture di altre province, ora escluse prima della lettura (`OTHER_PREFECTURE`, `otherPrefectures` nel rapporto). Una pagina «Bando in arrivo» con i Comuni fra i destinatari diventa una scheda «in arrivo» (`Decision.announced`), riletta ogni giorno finché esce l'avviso. Una notizia che riporta il termine futuro di un bando aperto ai Comuni (proroghe ICSC Sport/Cultura Missione Comune al 5/12, mancate) passa la qualificazione come gli avvisi.
- Doppioni fra fonti: la notizia ANCI Toscana del 20/11 ripeteva l'avviso regionale già in Radar dal 13/11. `_open_duplicate()`: una scheda automatica aperta con la stessa scadenza e tutte (almeno 3) le parole distintive del titolo più corto nell'altro cede il posto a quella vista per prima; va in archivio come `duplicate_of_open_call`.

## Confronti bilanci, secondo blocco: sicurezza e cassa SIOPE (20 novembre 2026)

Si applica la regola della #620: almeno il 90% dei residenti coperti, copertura dichiarata, riconciliazione 7/7 per indicatore.

- **Spesa per sicurezza (Missione 03):** aggiunta a `openbdap_benchmarks.MISSIONS`; nuovo snapshot `openbdap-benchmark-2025.json`, pin `finance#1` aggiornato.
  - Toscana 69,85 € (271/273 Comuni, 99,8% dei residenti), Italia 61,41 € (91,4%).
  - Nel motore il confronto passa dall'adapter della finanza: `distinct.scopes`/`benchmark` delegano per la sola sicurezza.
- **Incassi e saldo di cassa SIOPE:** `scripts/siope_cash_benchmarks.py`, aggiornatore solo in CI `siope-cash-benchmarks --year 2025`, snapshot `siope-cash-benchmark-2025.json` (pin `finance#2`), materializzatore `materialize_siope_cash_benchmarks.py`.
  - Toscana: 273/273 Comuni presenti in entrambi i flussi di dicembre, divisi per i residenti POSAS 1.1.2026, lo stesso denominatore dei valori comunali. Incassi 1.929,28 €, saldo −28,84 €.
  - Italia non calcolata: il flusso è pubblicato per regione.
- `materialize_openbdap_benchmarks.py` salta gli indicatori non ancora presenti nello snapshot.
- Stagionalità turistica rinviata finché non ci sarà un terzo anno di file mensili comunali (2026); oggi esistono solo 2024 e 2025.

## Serie storica dell'intensità turistica (20 novembre 2026)

Le presenze per residente hanno ora la serie 2023–2025 nei sette Comuni, senza nuove acquisizioni.

- Presenze dell'anno (Regione Toscana, al netto delle locazioni, già congelate per presenze e arrivi) / residenti POSAS al 1° gennaio dell'anno dopo, come il valore 2025.
- `materialize_tourism_intensity_history.py` nell'overlay di build. L'adapter territoriale non tratta più l'indicatore come «solo anno corrente».
- Stagionalità: i file mensili per Comune esistono per il 2024 e il 2025, non per il 2023. Da valutare in un blocco a parte.

## Serie storica delle micro unità locali (20 novembre 2026)

La quota di unità locali con meno di 10 addetti ha ora la serie 2018–2024 nei sette Comuni.

- Viene dallo stesso flusso SDMX Istat ASIA-UL del valore pubblicato (`DICA_ASIAULP_TERRIFDATA_7`): W0_9 / TOTAL × 100, a due decimali. I totali di ogni anno coincidono con la serie pubblicata delle unità locali attive e il 2024 con il valore corrente.
- `scripts/micro_units_history.py`; aggiornatore solo in CI `update_source_data.py asia-micro-units-history`, attivato dalla richiesta `asiaMicroUnitsHistory`; snapshot `istat-micro-unita-serie.json`.
- Nel motore A6 (pin `business#1`/`#2`) sono ammessi serie e confronti per anno, con numeratore e denominatore esposti; il confronto Toscana/Italia resta sul 2024.

## Serie storiche delle scuole (19 novembre 2026)

Alunni nelle scuole del Comune, alunni per classe e alunni della primaria a tempo pieno hanno ora la serie dall'a.s. 2015/16 al 2024/25 nei sette Comuni.

- Regola identica al valore pubblicato. Per ogni anno valgono le scuole statali e paritarie dell'anagrafe MIM di quell'anno (TOSCANA, LUCCA, Comune). Si contano alunni e classi di primaria e secondaria e la quota della primaria a «TEMPO PIENO», calcolata come 100 × numeratore / denominatore, nello stesso ordine del pubblicato.
- `scripts/school_history.py`; aggiornatore solo in CI `update_source_data.py mim-students-history`, attivato dalla richiesta `mimStudentsHistory`; snapshot `mim-alunni-serie.json`.
- Nel motore A6 (pin `demography_school#1`/`#2`) sono ammessi serie, variazioni, trend e confronti per anno. Le sedi scolastiche e l'edilizia restano senza storico.

## Serie storica dei contribuenti ogni 100 maggiorenni (19 novembre 2026)

L'indicatore «Contribuenti ogni 100 maggiorenni» ha ora la serie per anno d'imposta dal 2017 al 2024 nei sette Comuni.

- La regola è la stessa del valore pubblicato: contribuenti MEF dell'anno d'imposta A / residenti 18+ al 1° gennaio A+2 (Istat POSAS) × 100. La nota del metodo lo dichiara.
- `scripts/taxpayers_history.py`; aggiornatore solo in CI `update_source_data.py mef-taxpayers-history`, attivato dalla richiesta `mefTaxpayersHistory`; snapshot `mef-contribuenti-serie.json`.
- Si usano gli anni in cui entrambi i file esistono. POSAS è pubblicato dal 2019, quindi la serie parte dall'anno d'imposta 2017.
- Nel motore A6 (pin `mef#11`/`#12`) sono ammessi serie e confronti per anno. Variazioni, trend e confronto Toscana/Italia restano sul solo anno corrente.

## Serie storica del parco autovetture ACI (19 novembre 2026)

Motorizzazione e quota di auto Euro 0–3 hanno ora la serie 2018–2025 per i sette Comuni. Il 2021 manca perché ACI non lo pubblica, e la nota del metodo lo dichiara.

- `scripts/vehicles_history.py` legge il foglio «AV per comune» (dal 2024 «4 AV per Comune», con la colonna REGIONE) dagli archivi dell'Autoritratto, in formato xlsx o xls. Applica la stessa regola del valore corrente: auto al 31 dicembre su residenti al 1° gennaio successivo, arrotondamento a un decimale. L'ultimo anno deve coincidere con il valore pubblicato.
- L'acquisizione si fa solo in CI con `update_source_data.py aci-vehicles-history`, attivato dalla richiesta `aciVehiclesHistory` (`xlrd` è installato nel workflow). Scrive `data/source-snapshots/aci-autovetture-serie.json`.
- `materialize_vehicles_history.py`, nell'overlay dopo il confronto bilanci, mette la serie nelle righe comunali.
- Nel motore A6 (pin `vehicle#7`/`#8`) serie, variazioni e trend sono ammessi solo sulla vista `total`. Ogni anno viene ricalcolato dai conteggi dello snapshot; `nativeRatio` e i confronti Toscana/Italia restano sull'anno corrente.

Toscana e Italia storiche non sono incluse: gli archivi danno i conteggi, ma servirebbero i residenti di tutti i Comuni anno per anno (P2 2019–2026). È un possibile passo successivo.

## Confronto Toscana/Italia per i bilanci comunali (19 novembre 2026)

Diciotto indicatori di rendiconto hanno ora il confronto con Toscana e Italia. La regola l'ha decisa Ema il 18 novembre:

- l'aggregato si calcola sui Comuni che hanno trasmesso il rendiconto, come somma dei numeratori sulla somma dei denominatori degli stessi Comuni (popolazione Istat P2 al 1° gennaio per i valori per residente);
- il valore si pubblica solo se quei Comuni coprono almeno il 90% dei residenti, e la copertura è dichiarata nella nota;
- una missione assente dal riepilogo di un Comune vale zero.

Situazione 2025:

- Toscana: 272 Comuni su 273 (99,9%).
- Italia: 91,5%. Mancano Valle d'Aosta e Trentino (nessun archivio armonizzato) e i Comuni sardi, che usano codici diversi da quelli del P2 e sono esclusi e dichiarati.
- Protezione civile, sviluppo economico e turismo restano senza Italia, perché la copertura è sotto il 90%.
- Il risultato di amministrazione disponibile resta senza confronto: la riconciliazione 7/7 non passa, perché la fonte oggi dà per Camaiore −114,87 euro per residente contro −92,16 pubblicati. È probabilmente un rendiconto ritrasmesso, da aggiornare a parte.

Componenti:

- `scripts/openbdap_benchmarks.py`, con la riconciliazione 7/7 fatta per singolo indicatore;
- `update_source_data.py openbdap-benchmarks --year`, attivato dalla richiesta `openbdapBenchmarks`;
- lo snapshot `openbdap-benchmark-AAAA.json`;
- `materialize_openbdap_benchmarks.py`, ultimo passo dell'overlay;
- nel motore A6, `semantic_query_finance_adapters.benchmark` con pin `finance#1`, componenti native e copertura nell'evidenza.

I pagamenti SIOPE restano con la sola Toscana: l'Italia richiede i 20 flussi regionali SIOPE, da fare a parte.

## Nuovi indicatori: fabbisogni standard OpenCivitas (18 novembre 2026)

Due indicatori comunali nel tema «Bilanci e amministrazione», nuova sezione «Fabbisogni standard» dopo «Autonomia, riscossione ed equilibri». Fonte: OpenCivitas (SOSE, MEF), file «Indicatori — Totale funzioni», annualità 2023.

- `standardNeedsSpendingGap` — spesa effettiva rispetto al fabbisogno standard: (spesa storica / spesa standard − 1) × 100. Il valore Versilia e i benchmark sono calcolati sui totali in euro. In Italia lo scostamento è ≈ 0 per costruzione (+0,04%), perché la spesa standard è riproporzionata sul totale della spesa storica.
- `standardNeedsServiceGap` — servizi svolti rispetto al livello standard: lo scostamento pubblicato (DIFF_OUT_PERC_TOT), non ricalcolato. Il valore Versilia e i benchmark sono medie ponderate sulla spesa standard.
- Benchmark Toscana: 273 Comuni valutabili. Benchmark Italia: 6.548 Comuni valutabili delle regioni a statuto ordinario.

Dove vive cosa:

- `scripts/opencivitas_needs.py` contiene lettura, snapshot e definizione delle metriche. `scripts/materialize_opencivitas_needs.py` è l'ultimo passo dell'overlay di build: gli indicatori non sono nel catalogo canonico. Pubblicati 228, incorporati 224.
- Snapshot: `data/source-snapshots/opencivitas-fabbisogni-2023.json`, scritto dal workflow «Aggiorna dati dalla fonte» (`opencivitasNeeds: [anno]` in `ci/source-update-request.json`; `0` = ultima annualità). L'annualità 2023 deve ritrovare 7/7 i valori della sonda (`PROBE_2023`).
- A6: `scripts/semantic_query_standard_needs_adapters.py`, con i pin `standard_needs#1/#2` e la regressione `scripts/test_semantic_standard_needs_adapters.py`. Operazioni ammesse: confronto, graduatoria, scarto da Toscana/Italia. Serie e variazioni sono rifiutate (una sola annualità), così come la somma ponderata, la correlazione e le anomalie.
- Controllo mensile: la regola `opencivitas_tot` legge le pagine 1–12 dell'elenco open data, il cui ordine cambia (nuova chiave `also` in `release_period_probes.py`). Una nuova annualità `AAAA_Ind_TOT_01_IT.csv` dà `release_detected`.
- Dossier «I conti dei Comuni»: nuovo capitolo 3 «Rispetto al fabbisogno standard», con le componenti in euro per residente prese dalle evidenze del motore.

Prossima annualità:

1. Mettere `opencivitasNeeds: [0]` nella richiesta e aspettare il commit del bot.
2. Fare la build, poi `a6_repin.py --allow standard_needs --write`.
3. Rigenerare dossier e README, poi lanciare il preflight.

## Nuovo indicatore: sportelli bancari ogni 1.000 residenti (17 novembre 2026)

Branch `feat/sportelli-bancari`. Primo indicatore aggiunto dopo il catalogo di ottobre; segue lo
schema degli indicatori nati in build (RSA accreditate, atlante): il catalogo canonico
`data/site-data.json` resta a 181, quello effettivo passa da 225 a 226.

- Fonte: Banca d'Italia, open data GIAVA «Lista succursali banche» (storico delle sedi con date di
  operatività e validità) e «Lista località geografiche». Il servizio vuole un cookie di sessione.
- Regola (`scripts/bank_branches.py`): sede operativa al 31 dicembre nella versione valida quel giorno,
  chiave **intermediario + sede** (`ID_SEDE` si ripete fra banche: con la sola sede l'Italia 2022
  faceva 13.546 invece di ~21.000), esclusi gli uffici di rappresentanza, Stato Italia. Quality gate
  obbligatorio: Versilia 2022 identica alla serie Istat «Servizi bancari - dati comunali»
  (`117_1035_DF_DCAT_SERVBANC_COM_1`, ferma al 2022) e Italia 2022 fra 20.000 e 22.500 (20.979).
- Aggiornatore `update_source_data.py bdi-branches --year AAAA` (richiesta `"bdiBranches"`): scrive
  solo `data/source-snapshots/bdi-sportelli-bancari-AAAA.json` (serie 2018–AAAA, residenti al 1°
  gennaio successivo dal catalogo, Toscana/Italia dal benchmark demografico).
- Build: `scripts/materialize_bank_branches.py`, ultimo passo dell'overlay in `build_static_brand.py`:
  metrica `bankBranchesPer1000` (per1000, serie, benchmark Toscana/Italia), sezione «Banche e credito»
  nel tema Economia, profilo `bdi-giava-continuous` e classificazioni A3 nel registro dell'overlay.
- Controllo mensile: `ci/release-probe-coverage.json` regola `bdi_succursali` (`yearend` sul nome
  datato del CSV nell'archivio, `text: names`), con il nuovo prefisso `COOKIES ` in
  `release_period_probes.http_fetch`; stato iniziale in `data/source-monitor-state.json`.
- Motore A6: `semantic_query_bank_branches_adapters.py` (compare, rank, series, benchmark_gap; rifiuti
  per variazioni, pooling, correlazioni, anomalie), pin `bank_branches#1/#2`, regressioni
  `test_semantic_bank_branches_adapters.py` dentro `test_site_consistency.py`; letture italiane delle
  avvertenze in `limits-it.mjs`.
- Chiedi: sinonimi banche/filiali/desertificazione in `ask.mjs`; 7 domande nuove in
  `ci/chiedi-domande.json`. Sito: sinonimi in `app-parts/00.txt`, fonte in `05.txt`,
  `visual-grammar.js` (metrica funzionale).
- Dossier «Invecchiare in Versilia», capitolo «Cure e servizi vicino a casa»: sportelli con i conteggi
  dal motore (59 nel 2025, 80 nel 2018; Stazzema senza sportelli dal 2025).
- Sonde: `probe_sdmx.py` (flussi Istat, ricerca con `find`), `probe_bdi_branches.py`, CSV filtrabili
  con `match` e CSV dentro gli zip nella sonda generica. Le sonde OpenCivitas 2023 restano per il
  prossimo indicatore (fabbisogni standard).

## Dossier «Essere giovani in Versilia» (17 novembre 2026)

Branch `feat/dossier-giovani`, diciottesimo dossier in forma di relazione (slug `giovani`, tema
lavoro), fuori dal programma originario dei diciassette. Solo indicatori già pubblicati nel sito e
disponibili per tutti e sette i Comuni, con un'eccezione dichiarata (INVALSI di terza media, 4
Comuni su 7, `partial=True` come nel dossier scuola). Sei capitoli:

1. quanti sono: `ageDistribution` `age:15-19` e `age:20-34`, Versilia, Toscana e Italia;
2. il primo lavoro: `employmentRate` e `unemploymentRate` `age:15-24|sex:total` (censimento
   permanente 2024, nessun benchmark nel motore per questa fascia);
3. ragazze e ragazzi: `unemploymentRate` `age:15-24|sex:women` e `sex:men`;
4. né a scuola né al lavoro: `youthOtherStatus` con Toscana (Regione Toscana; il testo dichiara
   che non è il NEET europeo né la disoccupazione);
5. alla fine delle medie: `invalsiImplicitDispersion` e `invalsiAcademicExcellence` `view:g8`;
   la quinta superiore è esclusa (pochi istituti, studenti di altri Comuni);
6. spesa: `cultureSportMissionExpenditurePerResident` (missioni 05 e 06) con Versilia e
   `socialSpendingByUserArea` `part:families-minors`.

Esclusi: mobilità dei laureati (solo provinciale), trasferimenti di residenza per età (non
pubblicati per Comune), titoli di studio `age:9-24` (fascia non leggibile come «giovani»).
`ci/content-contract.json` elenca la nuova pagina; l'indice dei dossier cita i giovani.

## Chiedi sul telefono: pulsante accanto al campo, tastiera chiusa, Comuni dopo «a …» (17 novembre 2026)

- Dagli screenshot di Ema (telefono reale): sulla pagina Chiedi l'elenco dei suggerimenti copriva il pulsante «Chiedi» (che andava a capo sotto il campo) e le domande d'esempio.
- `#ask-form` non va più a capo: «Chiedi» sta sempre accanto al campo, l'elenco si apre sotto campo e pulsante, largo quanto entrambi.
- Su schermi touch (`pointer: coarse`) il campo perde il fuoco all'invio o alla scelta di un suggerimento: la tastiera si chiude e non copre la risposta.
- Dopo «Tasso di disoccupazione 25–64 anni a …» («scegli il Comune») il suggeritore riproponeva lo stesso invito; ora propone i sette Comuni.
- `scripts/test_chiedi_domande.py`: a 1440 e 390 px «Chiedi» è sulla riga del campo e l'elenco non lo copre; dopo «… a » i suggerimenti sono i sette Comuni.
- `scripts/test_salute_finanziaria_v129_browser.py` falliva a intermittenza in «full» (clic su «Valore attuale» intercettato dalla mascotte aperta da sola e dall'intestazione fissa): il test ora nasconde la mascotte con la sua preferenza «Non mostrare più» (`ov-mascotte-nascosta`, la mascotte ha il suo test) e porta i pulsanti al centro dello schermo prima del clic reale. Nessuna verifica tolta.

## Chiedi: «il comune più grande» per abitanti, con «Per superficie» a un clic (16 novembre 2026)

- Ema: «più grande/piccolo» senza altro dipende dal contesto, può voler dire anche superficie. Chiedi continua a leggerlo per abitanti, ma lo dice («Ho inteso «grande» come numero di abitanti.») e offre il pulsante «Per superficie», che rifà la domanda aggiungendo «per superficie».
- La nota non compare se la domanda nomina già abitanti, popolazione, superficie o territorio.
- «Il comune più grande della Versilia per superficie»: «per superficie» può stare fino a tre parole dopo «più grande» (prima non trovava nulla).
- Campo `size` nelle risposte dell'interprete, controllato da `scripts/test_chiedi_domande.py`; 4 domande nuove (245) e una verifica nel browser.

## Chiedi: «Segnala questa domanda» per le domande senza risposta (16 novembre 2026)

- Il sito è statico (GitHub Pages, CSP `connect-src 'self'`): niente registro automatico. Scelta di Ema: un link email.
- Sotto le risposte senza esito («Non ho trovato…», incrocio non rivisto, indicatore senza letture) compare «Segnala questa domanda»: `mailto:info@osservatorioversilia.it` con oggetto «Chiedi: domanda senza risposta» e nel corpo solo il testo della domanda e il motivo. Nessun indirizzo di pagina, nessun altro dato; parte solo se chi scrive la invia.
- Non compare quando Chiedi propone comunque una strada (due Comuni senza indicatore, scelta del Comune).
- `scripts/test_chiedi_domande.py` verifica destinatario, oggetto e corpo del link. Ramo sopra #612 (definizioni).
- Più avanti, se serve una raccolta automatica: un piccolo servizio esterno (es. Cloudflare Worker), CSP aggiornata e nota sulla privacy.

## Chiedi: definizioni come risposta (16 novembre 2026)

- «Cos'è…», «cosa significa/misura/indica…», «come si calcola…», «definizione di…», «cosa si intende per…», «spiegami…» → `kind: 'definition'`: la risposta è la descrizione dell'indicatore nel catalogo, con fonte, anno del dato più recente e link «Fonte e metodo». Nessun numero.
- Sotto, «Vedi il dato a <Comune>» (se nominato) e «Vedi i sette Comuni» portano al dato con l'indicatore già fissato. «Cosa significa?» dopo una risposta spiega l'indicatore precedente; da solo resta senza risposta.
- Una lettura esplicita vince sulla definizione («Cosa è cambiato nella popolazione di Viareggio?» resta una variazione); «come si calcola» non conta più come «calo».
- `presentation()` passa anche `source` e `year` del catalogo (solo presentazione).
- Il nome breve di un indicatore scritto per intero, se nessun altro indicatore lo condivide, pesa di più: «unità locali» ora trova «Unità locali attive» e non «Addetti nelle unità locali».
- `ci/chiedi-domande.json`: 19 domande nuove (241 in tutto); `scripts/test_chiedi_domande.py` verifica nel browser testo, fonte e passaggio al dato. Ramo sopra #611 (classifiche).

## Chiedi: classifiche e confronti fra Comuni (16 novembre 2026)

- Superlativi senza un solo Comune («Quale Comune ha più abitanti?», «Comune con meno disoccupati», «chi fa meglio», «graduatoria», «top», «ultimo comune») → classifica (`rank`). Con un solo Comune («A Viareggio ci sono più turisti?») resta il valore del Comune.
- Espressioni riscritte: «più/meno anziano» → indice di vecchiaia; «più popoloso», «più grande/piccolo» → popolazione; «più esteso», «più grande per superficie» → superficie comunale; «si vive di più», «longevità» → speranza di vita; «prezzo/costo delle case», «costano di più le case» → quotazioni OMI. «Differenza/e» e «contro/vs» → confronto («differenziata» non conta).
- Due o più Comuni nominati in un confronto o in una classifica: la frase li mette in primo piano nell'ordine dei valori del motore («Viareggio 60.680 abitanti, Camaiore … Valore più alto: Viareggio. Sotto, tutti e sette i Comuni.»); la conferma dice «in evidenza Viareggio e Camaiore». Senza indicatore («Viareggio contro Camaiore») Chiedi domanda su che cosa confrontarli, con otto indicatori d'uso comune.
- Numeri della frase sempre con il separatore delle migliaia (3.000, non 3000).
- `ci/chiedi-domande.json`: 22 domande nuove (222 in tutto); `scripts/test_chiedi_domande.py` verifica nel browser la frase con due Comuni e la richiesta dell'indicatore. Dettagli in `docs/A7_CHIEDI_DOMANDE.md`.

## Chiedi: i conteggi hanno il loro nome, non «unità» (15 novembre 2026)

- Segnalato da Ema sul sito: «Quanti abitanti ha Viareggio?» rispondeva «… unità». Il catalogo dichiara per i conteggi solo `unit: number|count`, che `units` traduce in «unità».
- `scripts/build_a7_explorer_preview.py`: `COUNT_NOUNS` dà il nome di ciò che si conta (abitanti, posti letto, arrivi, presenze, interventi…) ai 30 conteggi senza `unitLabel`, solo nella presentazione di Chiedi; stringa vuota per le misure che raccolgono grandezze diverse (qualità dell'acqua, atlante ATECO, classificazione territoriale). Un nuovo conteggio senza voce ferma la build. `site-data.json` non cambia.
- `explorer.mjs`, `associations.mjs`, `ask.mjs`: l'etichetta propria della misura prevale sull'unità generica (prima valeva solo se l'unità generica mancava).
- `scripts/test_chiedi_domande.py`: nessun conteggio pubblicato senza nome; risposta e tabella di «Popolazione residente a Viareggio» in «abitanti», senza «unità».

## Mascotte Versilia: invito a Chiedi da tutte le pagine (15 novembre 2026)

- `assets/mascotte.js` + `assets/mascotte.css` + `assets/mascotte/versilia-{160,320}.webp` (immagine di Ema, ripulita dai residui del ritaglio). In basso a destra, `z-index:70` (sopra intestazione 60 e barra comunale 42, sotto la ricerca 100).
- Fumetto «Ciao, sono Versilia! Cosa vuoi sapere sul nostro territorio?» con campo e due esempi; si apre da solo una volta per visita (`sessionStorage`) solo da 720 px in su e senza prendere il fuoco. ✕ ed Esc chiudono; «Non mostrare più» la nasconde (`localStorage`). Movimento ridotto: nessuna animazione; in stampa non compare.
- Telefono (sotto 720 px): il tocco sulla mascotte apre il fumetto senza aprire la tastiera (il fuoco va al fumetto, non al campo), così domanda ed esempi restano visibili; quando la tastiera è aperta `visualViewport` sposta il fumetto sopra di essa e nasconde l'avatar. Segnalato da Ema dal telefono.
- La domanda va a `chiedi/?q=…`: `ask.mjs` la pone subito e toglie `q` dall'indirizzo.
- `scripts/inject_site_mascot.py` (idempotente) la inserisce in tutte le pagine del dist, tranne Chiedi, `offline.html` e le pagine noindex: ultimo passo di `build_public_site.py` e del preflight quick dopo Percorsi. `validate_public_site.py` richiede asset e presenza in home.
- `scripts/test_site_mascot.py`: presenza unica in ogni pagina, esclusioni, peso immagini, saluto una sola volta, nessuna copertura da barre fisse (griglia di punti a più scorrimenti), Esc, domanda risposta su Chiedi, telefono senza saluto automatico e senza scorrimento orizzontale, «Non mostrare più» persistente, movimento ridotto.

## Chiedi: «Fonte» dell'Osservatorio anche per clima, affluenza e atlante (14 novembre 2026)

- I 6 indicatori senza pagina `indicatori/<slug>/` (4 andamenti del clima, atlante delle attività economiche, affluenza) avevano ancora la fonte esterna. Ora `indicator_pages` usa la stessa regola del sito: `meta.detailRoute` per le rotte dedicate, `confronta/meteo-clima/?indicatore=…` più la sezione di `meta.climateDetail` per il clima.
- `scripts/test_chiedi_domande.py` richiede una pagina esistente per tutti i 225 indicatori (prima bastava il 90%) e controlla le tre rotte dedicate.

## Chiedi: conversazione, suggeritore e fonti dell'Osservatorio (14 novembre 2026)

- Domande di seguito («e Camaiore?», «e nel tempo?», «e le donne?», «e il reddito?») con contesto visibile e «Nuovo argomento»; suggeritore in digitazione (combobox ARIA) con proposte verificate dall'interprete; refusi e nomi dei Comuni scritti male corretti.
- «Fonte» (risposta, tabelle, coppie degli incroci) porta alla pagina `indicatori/<slug>/` dell'Osservatorio; link originale nel CSV e nell'evidenza; ripiego sul link originale solo per gli indicatori senza pagina.
- Margini: il titolo e il testo di «Metti in relazione due variabili» non stanno più su una fascia bianca senza margine; risultato e avviso degli incroci sono schede con margine interno come quelle di una misura.
- `ci/chiedi-domande.json` da 70 a 200 domande (refusi, fuori catalogo, conversazioni con `after`); `scripts/test_chiedi_domande.py` verifica anche suggeritore, pagine fonte, seguito nel browser e margine minimo dei testi nei box. Dettagli in `docs/A7_CHIEDI_DOMANDE.md`.

## Stato del monitor versionato allineato al catalogo (14 novembre 2026)

- `data/source-monitor-state.json` aveva 29 `publishedPeriod` rimasti alle edizioni precedenti dopo i merge di dati (ASIA 2024, ricettività 2025, suolo e veicoli 2025, FTTH 5/10/2026, OMI 1° sem. 2026, TARI/IMU 2026, GAIA 1° sem. 2026, ERP 2025 e altri). Il sito non ne risentiva finché un run live veniva accettato, ma è il ripiego del deploy.
- Periodi riallineati al catalogo. Dove `observedLatestPeriod` coincideva con il vecchio periodo pubblicato (acqua potabile, morosità ERP) è portato al nuovo, già verificato dalla PR di aggiornamento.
- Nuovo vincolo in `scripts/test_source_monitor_runtime_snapshot.py`: ogni metrica dello stato versionato deve avere lo stesso periodo pubblicato del catalogo. Da ora una PR di dati che non aggiorna lo stato fallisce.

## Chiedi: «Fai una domanda» in italiano (14 novembre 2026)

- Nuovo riquadro in cima a Chiedi: domanda libera → interprete statico (`experiments/a7-guided-explorer/ask.mjs`, indice `scripts/a7_ask_index.py`) → selezione dell'esploratore esistente o incrocio rivisto. La risposta dice come è stata capita la domanda, dà il valore (solo dall'evidenza del motore), propone indicatori vicini e chiede il Comune se serve.
- Domande fuori catalogo: risposta esplicita «Non ho trovato…», nessuna lettura forzata.
- «Due variabili» non è più la vista iniziale: si parte da «Una misura»; i test dell'anteprima cliccano la modalità.
- Test `scripts/test_chiedi_domande.py` (63 domande con attese scritte a mano + browser 1440/390) registrato in `ci/workflow-contract.json`.
- Metodo e percorso verso un LLM: `docs/A7_CHIEDI_DOMANDE.md`.
- Incroci da 6 a 17: undici coppie scelte per pertinenza fra quelle già calcolate dal motore, ciascuna con domanda verificata e coefficiente atteso indipendente; gate di costo ora per componente. Dettagli in `docs/A7_ASSOCIATION_PERIMETER.md`, «Perimetro allargato».

## Chiedi: incroci pubblici del piano rivisto (14 novembre 2026)

- «Chiedi» offre ora «Due variabili» accanto a «Una misura»: le sei associazioni riviste il 26 ottobre (`ci/a7-association-perimeter.json`), Spearman fra i sette Comuni, con coefficiente originale, coppie, grafico, tabella con periodi e fonti e limiti.
- Il runtime pubblico include il piano (+≈40 KB gzip di risposte, +≈5 KB di manifest, entro i limiti del gate). Il sito pubblico accetta solo il piano rivisto identico; ogni altro piano resta rifiutato. `validate_explorer` rende obbligatori gli incroci nel sito pubblico.
- Testi dell'interfaccia: tolto «Anteprima» e la dicitura tecnica «nessun consenso implicito». Coefficiente mostrato a due decimali (decisione di Ema), valore completo nell'evidenza; il test verifica entrambi.
- Su schermi fino a 600 px la tabella delle coppie diventa una scheda per Comune, senza scorrimento orizzontale. Le tabelle a una misura restano scorribili (vincolo di test esistente).
- Dettagli in `docs/A7_ASSOCIATION_PERIMETER.md`, sezione «Rollout pubblico».

## Stato dati: data dell'ultimo controllo ferma dopo i merge di dati (14 novembre 2026)

- Sintomo: la pagina Stato dati mostrava come ultimo controllo il 5 novembre, nonostante i run giornalieri di «Controllo frequente fonti» riusciti dal 6 al 13 novembre.
- Causa: `scripts/source_monitor_runtime_snapshot.py` scartava ogni artifact se anche un solo `publishedPeriod` o il `catalogSha256` differivano dal catalogo al momento del deploy. Con merge di dati quasi quotidiani, ogni run risultava superato dal merge successivo e il deploy ripiegava sullo stato versionato nel repository.
- Correzione definitiva: un run con catalogo precedente resta valido per il controllo delle fonti (insieme di metriche e fonti, modalità, schema, errori e date restano vincolanti). Gli stati per metrica sono ricalcolati da `reconcile`/`build_metric_state` sul catalogo attuale, quindi una release acquisita dopo il run non resta un allarme. Le prove semantiche sui valori (`fuelMimitVerification`, `pnrrToscanaVerification`) decadono se il catalogo non è quello certificato. Il report porta `staleCatalog` con le metriche cambiate dopo il run. Un report senza `catalogSha256` è ancora rifiutato.
- Test: `scripts/test_source_monitor_runtime_snapshot.py` ora verifica l'accettazione con catalogo precedente, la data che avanza, lo stato ricalcolato e il decadimento delle prove sui valori.

## Carburanti al 12 novembre 2026 (14 novembre 2026)

`fuelPrices` era fermo al 10 ottobre: il sito MIMIT non risponde ai runner GitHub né dal container.
Ema ha scaricato dal browser `prezzo_alle_8.csv` e `anagrafica_impianti_attivi.csv` (estrazione del
12/11/2026); `scripts/update_fuel_prices_mimit.py` è stato eseguito su quei file (fetch sostituito dalla
lettura locale), senza modifiche allo script.

- Mediane self (benzina/gasolio): Camaiore 1,949/2,199 · Forte dei Marmi 1,960/2,194 · Massarosa
  1,949/2,199 · Pietrasanta 1,949/2,199 · Seravezza 1,999/2,212 · Viareggio 1,960/2,199; Stazzema n.d.
  Ricontrollate con un calcolo indipendente dai CSV.
- Aggiornati snapshot validato, storia giornaliera (6 punti), stato del monitor, ancore indipendenti di
  `test_semantic_energy_adapters.py` (882 celle, 126 nulle) e le 21 domande `energy_fuel_*` di
  `ci/semantic-verified-questions.json` (valori e graduatorie dai CSV, non dal motore).
- Pin A6: energy#1, #3, #4; municipal_tax#1, #2 (stesso file snapshot, TARI e IMU invariati); road#3.
  Dossier rigenerati.
- Le serie mensili per Comune restano a settembre 2026: servono gli archivi trimestrali MIMIT.

## Controllo mensile: falsi «periodo nuovo» su IMU 2027 e farmacie 2026 (14 novembre 2026)

Il giro di verifica sul ramo #594 segnalava ancora due periodi nuovi che alla fonte non ci sono.

- **`municipalImuStandard` (`mef_imu`):** la pagina MEF dell'anno 2027 elenca già gli archivi
  regionali, ma `toscana.zip` 2027 è vuoto (0 byte): il MEF pubblica i link prima dei dati. Il modo
  `absent` accetta ora `link` (gruppi href e periodo) con `expect`: un periodo successivo conta solo se
  il suo archivio risponde con il contenuto atteso (`PK`). Esito live: corrente, «link del 2027
  presenti ma senza dati».
- **`pharmaciesPer1000` (`salute_farmacie`):** la pagina del Ministero elenca solo il file continuo del
  giorno (`FRM_FARMA_5_20261113`), mentre l'indicatore è la fotografia al 31/12. Nuovo `kind: yearend`:
  il file datato AAAAMMGG chiude l'anno AAAA solo dal 31/12, prima vale l'anno precedente. Esito live:
  corrente (2025); il 2026 scatterà con il file del 31/12/2026.

Restano aperti nello stesso giro: `municipalIrpef` (delibere 2026, da integrare dopo il 20/12),
`fuelPrices` e concessioni demaniali (fonti non raggiungibili dai runner). Nessun dato pubblicato cambia.

## Piano regionale cave: variante 2026 (13 novembre 2026)

Il controllo mensile (#570) segnalava `extractivePlanning` per la deliberazione del Consiglio
regionale n. 81 del 6 ottobre 2026. La variante riguarda solo i giacimenti potenziali «il
Romitorino» e «Valle delle Dispense» a Castagneto Carducci (LI): in Versilia le geometrie del PRC
non cambiano.

Ema ha scelto di aggiornare l'etichetta: `PRC vigente · variante 2026`, con la nota nel
`sourceMeta` della metrica. Valori invariati. Allineati l'adapter estrattivo (`LABELS`,
`PERIODS` = `PRC-2026`, `periodBasis`), lo script v1.28, lo stato del monitor e i dossier (solo
l'hash del catalogo). Pin A6: cambia solo road#3.

## Controllo mensile: falsi «periodo nuovo» su servizi online e perdite idriche (13 novembre 2026)

Il primo giro del controllo (#570) segnalava come nuovi due periodi che alla fonte non esistono.

- **`municipalOnlineServicesAdvanced` (ind18):** il file regionale «Indicatori 2024» (aggiornato il
  7/7/2026) ripete i valori Istat ICT al 31/12/2022, identici per i 7 Comuni; Istat non ha diffuso
  una rilevazione ICT nelle PA locali successiva. La regola `rt_indicatori_comunali` leggeva l'anno
  del file. Nuova regola `rt_indicatori_ind18` con il nuovo modo `values` di
  `scripts/release_period_probes.py`: prende il file dell'edizione più recente elencato nella pagina,
  legge `ind18` per codice Istat e confronta i valori pubblicati (tolleranza 0,01 per i file
  arrotondati). Valori uguali = nessuna rilevazione nuova; valori diversi = periodo nuovo con il
  dettaglio dei Comuni; colonna o Comune assente = da verificare.
- **`waterNetworkLosses`:** il dataflow Istat `DCCV_CONSACQUA_2` ha 2020 e 2022 solo per Italia e
  ripartizioni; per i Comuni l'ultimo anno resta il 2018. La regola `istat_acqua_comuni` interrogava
  tutte le aree: ora la chiave è limitata ai 7 Comuni.

Nessun dato pubblicato cambia. Regole in `sourceChecks`: 74.





## Morosità ERP 2025 (13 novembre 2026)

- E.R.P. Lucca ha pubblicato l'estratto dell'assemblea soci del 28/04/2026 con il bilancio 2025
  (`estratto assemblea Soci Bilancio_2025.pdf`, sezione «Bilanci»). Prospetto «COMUNI EMESSO dal 1/4/2004
  al 31/12/2025 MOROSITA’ %»: le sette percentuali stampate riconciliano con gli importi (Versilia 8,32%).
- Nuovo aggiornatore `update_source_data.py erp-arrears --year AAAA` (richiesta `"erpArrears"`, giro mensile):
  scarica il PDF, legge le sette righe del prospetto, richiede intestazione dell'esercizio e percentuali
  stampate coerenti (±0,01), aggiunge l'esercizio allo snapshot (`erp-lucca-arrears-2020-AAAA.json`, con
  impronta del PDF) e ricostruisce la metrica con lo stesso `build_metric` del materializzatore, ora
  parametrico su anni e percorso (identico per lo snapshot 2020–2024).
- Adattatore A6 `semantic_query_erp_adapters`: percorso ed esercizi da catalogo e snapshot (`frozen_path`);
  test con le celle 2025 rivedute (7 percentuali, 14 importi, totale Versilia).
- Dato 2025 scritto dal workflow: coincide al centesimo con la trascrizione riveduta. Pin `erp#1/#2` sul nuovo
  snapshot e `road#3` ripinnati, richiesta `erpArrears` riportata a vuota, dossier rigenerati; domande
  verificate 3.730/3.730 invariate.

## Acqua potabile GAIA 1° semestre 2026 (12 novembre 2026)

- GAIA pubblica il 1° semestre 2026 (verificato dal browser su «MASSAROSA - Case Rosse»); il sito era al
  2° semestre 2025. `www.gaia-spa.it` non è raggiungibile dal container: aggiorna il workflow.
- Nuovo aggiornatore `update_source_data.py gaia-water --period AAAA-S1|S2` (richiesta `"gaiaWater"`):
  per ognuna delle 70 località pubblicate imposta la sessione GAIA e legge la pagina; richiede il periodo
  esatto e gli stessi 17 parametri (nome, unità, riferimento) pubblicati, copia i valori medi verbatim,
  scrive `gaia-water-quality-AAAA-SN.json` e sposta su quel file `sourceMeta.snapshot`/`method.snapshot`.
  Rifiuta semestri precedenti, pagine ancora al periodo vecchio, parametri cambiati. Nel giro mensile.
- GAIA ha cambiato il secondo codice di prelievo di 4 località (Torcigliano 07A07K13, Pietrasanta
  35A02K13, Minazzana 42A06K05, Farnocchia 44A04K02): con il codice vecchio la pagina esce senza località
  (titolo «-», tabella vuota). L'aggiornatore legge i codici dall'indice GAIA (pulsanti `btn_localita`,
  area 1), richiede lo stesso insieme di località (Comune + primo codice) e aggiorna secondo codice e URL;
  una pagina senza località è rifiutata.
- Dato 1° semestre 2026 acquisito dal workflow. In 18 località (Massarosa, Viareggio, Camaiore, Pietrasanta,
  Stazzema) GAIA pubblica il fluoruro come 100–171 nella colonna mg/L (limite 1,50; nel 2° semestre 2025
  ~0,105): verificato sulla pagina GAIA, è il dato in µg/L. Decisione di Ema: convertire. Regola generale
  `gaia_unit_fix`: valore mg/L oltre 10 volte il limite che diviso per 1.000 rientra nel limite → convertito;
  i superamenti veri e i valori incoerenti anche dopo la divisione restano. Elenco in `unitCorrections`
  dello snapshot, nota nel metodo. La conversione è stata applicata in locale con lo stesso codice ai
  valori scaricati dal workflow (richiesta `gaiaWater` riportata a vuota).
- Pin `water_quality#1/#2` sul nuovo snapshot e `road#3` ripinnati; celle fisse del test A6 (Case Rosse e
  primi nitrati per Comune) rilette dal browser sulla pagina GAIA il 13/11; 24 domande verificate
  aggiornate agli stessi valori; dossier rigenerati.
- Adattatore A6 `semantic_query_water_quality_adapters`: semestre e snapshot nativo letti dal catalogo
  (`period_of`, `native_of`), ammessi solo lo snapshot storico (fermo al 2° semestre 2025) o
  `gaia-water-quality-AAAA-SN.json`; impronte sempre nei pin `water_quality#1/#2`. Test con 3 mutazioni nuove
  (snapshot, snapshot del metodo, semestre).

## Sedi scolastiche a.s. 2026/27 e farmacie (12 novembre 2026)

- **Definizione ricostruita.** `schoolSites` pubblicato (anno «2025») coincide 7/7 con i codici scuola
  univoci dell'anagrafe MIM delle **scuole statali** a.s. 2025/26 (`SCUANAGRAFESTAT20252620250901.csv`):
  Massarosa 22, Viareggio 49, Camaiore 24, Pietrasanta 24, Seravezza 13, Forte dei Marmi 8, Stazzema 6.
  Le paritarie sono escluse. È la riconciliazione che `a3-benchmark-residual-evidence.json` dava come
  `AMBIGUOUS_OR_MISMATCH` sul 2024/25 statali+paritarie.
- Nuovo aggiornatore `update_source_data.py mim-schools --year AAAA` (richiesta `"mimSchools"`): trova
  nel catalogo MIM il file statale dell'a.s. AAAA/AA+1, conta i codici univoci per Comune (REGIONE,
  PROVINCIA, DESCRIZIONECOMUNE), Toscana e Italia, aggiorna valori, rapporto ogni 1.000 residenti al
  1° gennaio 2026, metodo e scrive `mim-school-sites-AAAA.json` con impronta del file. Rifiuta a.s.
  precedenti, righe di altri anni, codici con attributi diversi e Comuni senza sedi. Aggiunto al giro
  mensile (`NEXT_YEAR`).
- a.s. 2026/27 (dati al 01/09/2026), scritto dal workflow «Aggiorna dati dalla fonte»: cambia solo
  Viareggio 49 → 48 (Versilia 145); Toscana 3.200 e Italia 50.273 codici statali nello snapshot
  `mim-school-sites-2026.json`. Impronta `road#3` ripinnata (`a6_repin.py --allow road --write`).
- **Farmacie**: nessun aggiornamento. `pharmaciesPer1000` è la fotografia annuale al 31/12/2025 del file
  ministeriale `FRM_FARMA_5_20251231.csv`; i file mensili 2026 non la sostituiscono (scelta dichiarata
  nello snapshot). Il prossimo dato è al 31/12/2026.

## Radar: il bando aperto assorbe le schede «in arrivo» dello stesso bando (12 novembre 2026)

- Dopo #581 il sito mostrava «Fondo investimenti stradali nei piccoli Comuni 2026» aperto (ANCI Toscana,
  30/11) e, accanto, due schede «in arrivo» dello stesso fondo (MIT senza scadenza; rilancio ANCI Lombardia).
- `opportunity_qualifier.absorb_announcements`: una scheda `upcoming`/`announced_upcoming` esce quando
  un bando aperto ha almeno 4 parole distintive del titolo in comune (80% del titolo più corto,
  prime 5 lettere, escluse parole generiche come avviso/bando/comuni), gli stessi anni e, se annunciata,
  la stessa scadenza. Le schede assorbite sono in `absorbedAnnouncements` con il bando che le sostituisce.
- Chiamata dopo `_apply_publication_exclusions` nel run e nella preparazione pubblica; le schede assorbite
  vanno in `archive` con `archive_reason: superseded_by_open_call`, così la riconciliazione finale della
  continuità le riconosce (senza archivio il primo dry-run dava `continuityHold=1` sul rilancio ANCI Lombardia).

## Radar: fonte ANCI nazionale rimossa (12 novembre 2026)

- `anci-nazionale` non era leggibile dalla CI: tutti gli endpoint `anci.it` e `sistemacomunidigitali.anci.it`
  vanno in timeout o rispondono 403 (WAF) / errore TLS in IPv4; restava solo il mirror ANCI Piemonte,
  supplementare, le cui segnalazioni non potevano essere verificate sulla fonte primaria.
- Rimossa da `opportunity-discovery-v044.json` (override e registro copertura), `opportunity-sources-v03.json`,
  `opportunity-source-coverage-v03.json`, dalla diagnosi rotte di `opportunity_transport_smoke.py` e dalle
  fonti di copertura del GSE in `COVERED_WHEN_BLOCKED` (resta `mase-bandi` + `anci-toscana`).
- Test: eliminati i due casi che leggevano la configurazione reale di `anci-nazionale`; il caso sui
  successi supplementari usa ora `pcm-politiche-mare` (stesso meccanismo); il caso sintetico sul mirror resta.
- I rilanci ANCI arrivano da `anci-toscana`. La #583 (endpoint di ricerca ANCI) è chiusa senza merge.

## Radar: coda delle segnalazioni, quote separate e decisioni verificabili (11 novembre 2026)

- Stato 10/11: `discoveryQueue` 350 segnalazioni; il qualificatore ne legge al massimo 120 per run,
  ma 97 posti andavano ai topic Funding & Tenders (dati strutturati, nessuno scaricamento): restavano
  ~23 letture in rete per run e 180 segnalazioni non erano mai state lette.
- Ora i dati strutturati si decidono tutti fuori quota; le 120 letture in rete restano per le pagine.
- Il qualificatore usa un `TransportBudget` proprio (`MAX_SECONDS` + 60 s, journal
  `opportunity-qualifier-progress.jsonl`) e restituisce il tempo speso alla scadenza della scansione.
- `autoQualificationCache` conserva il motivo della decisione; le voci senza motivo (cache precedente)
  si rileggono una volta. Il run live stampa `QUALIFICA: esito · fonte · titolo · motivo`.
- `pcm-famiglia` legge anche la sottosezione `finanziamenti-avvisi-e-bandi/avvisi-e-bandi/`.
- Revisione dei 107 `QUALIFICA` non F&T del dry-run (regole generali, nessuna correzione per bando):
  - «Non possono partecipare i Comuni che hanno già ottenuto…» non è più un'esclusione dei Comuni:
    `PUBLIC_EXCLUDED` ignora l'esclusione seguita da una relativa o un requisito (che, già, con…).
    Era il motivo del rifiuto di «Fondo investimenti stradali nei piccoli Comuni 2026».
  - Limiti di popolazione nella voce dei destinatari («popolazione massima di 5.000 abitanti»,
    «fino a 50.000 abitanti», «superiore a…»): i Comuni fuori limite diventano `not_eligible`
    con i residenti Istat dell'indicatore `population` di `site-data.json`; se nessuno dei sette
    rientra la segnalazione è respinta. Le soglie sotto 500 e le età non contano.
  - Richiedenti limitati agli enti in dissesto o in riequilibrio (anche «gestione liquidatoria»,
    «organo straordinario di liquidazione»): respinti (es. comunicato DAIT
    del 10/11 sull'anticipazione del Fondo di rotazione, prima qualificato).
  - «per la formazione della graduatoria» nel titolo non è più letto come esito.
  - «dovranno essere completate entro…» è un termine di esecuzione (`EXECUTION_CUE` + completat/eseguit):
    l'avviso MIM 79378 (candidature fino al 14/10) risultava aperto per la data 31/12/2028 delle verifiche.
  - Scaduti confermati: «Fabbrica Spazi Civici» (04/11), «Prevenzione Sismica Edifici Pubblici» (01/08).
- Il job `daily production dry-run` passa da 40 a 55 minuti: con il qualificatore la scansione dura
  ~25 minuti e la build statica ~14; il run del 11/11 si è fermato al termine della build.
- Ancora da fare: fonti mancanti Pari opportunità «L'Italia delle donne» (pagina avvisi non raggiungibile
  dal container, da verificare l'URL), ANCI spazi under 35, MUSE DHC.

## Radar: rilettura quotidiana delle pagine ufficiali e `verified_at` onesto (10 novembre 2026)

Correzione sistemica dell'audit sul Radar (bandi fermi alle date dei corpora statici).

- Nuovo `scripts/opportunity_official_recheck.py`, eseguito in ogni refresh live prima
  dell'archiviazione delle scadute (hook `PRE_EXPIRY_HOOK` in `opportunity_matrix_promotions.py`,
  impostato da `opportunity_daily_refresh_audit_fixed.py`): rilegge la pagina ufficiale di ogni
  scheda pubblica, più le pagine equivalenti già registrate (`_OFFICIAL_ALTERNATE_URLS`,
  `_OFFICIAL_EVIDENCE_SETS`) e un eventuale `official_urls`.
- La rilettura usa un `TransportBudget` proprio (`RECHECK_SCAN_SECONDS` = 420 s, journal
  `opportunity-official-recheck-progress.jsonl`) tramite `run_with_own_budget`; il tempo speso è
  restituito alla scadenza della scansione. Senza isolamento consumava i 1200 s della scansione e il
  qualificatore finiva con `scan budget exhausted` → `coverageAudit=fail` (run PR dell'11/11).
- `COVERAGE AUDIT FAIL` nel log riporta anche budget di scansione, storiche non monitorate e
  copertura residua.
- Regola unica, senza correzioni per bando: il ruolo di ogni data è deciso dalla parola chiave più
  vicina che la precede (proroga, scadenza, apertura) o da un intervallo «dal … al …»/«from … to …».
  Una proroga successiva sostituisce la scadenza; una scadenza ritrovata è confermata; senza
  scadenza la scheda prende l'unica scadenza futura della pagina; una scadenza esistente non
  ritrovata cambia solo con una proroga esplicita (altrimenti scheda invariata e «non confermata»:
  il run dell'11/11 spostava «Assistenti sociali» dall'11/11 al 5/02/2027, data di un'altra fase). Apertura passata con scadenza futura → aperta; apertura futura → in arrivo.
  Una scheda già scaduta torna aperta solo con una proroga esplicita (nel run di prova la regola
  senza questo vincolo riapriva Erasmus KA120 e BETTERRENO con date di altri cicli). Le proroghe si
  leggono anche dalla pagina di sezione del sito (host + primo segmento), ma solo se il contesto
  della data nomina la scheda: così i due SAI che puntano all'avviso originale ricevono la proroga
  pubblicata sul portale.
  Sulle pagine reali: SAI prorogato al 10/12 ore 18:00, EUCF 8ª call aperta 26/10–21/12 ore 17:00,
  C3 entro il 13/11.
  Run live sulla PR: 105 schede rilette, 32 confermate, 42 aggiornate, 23 non confermate,
  8 non raggiungibili (Erasmus+ giovani, ESC, Marchio patrimonio europeo, Conto Termico/GSE con WAF).
- `verified_at` è la data dell'ultima lettura riuscita della fonte ufficiale. Se oggi la pagina non
  risponde restano i fatti e la data dell'ultima lettura (campo `official_recheck` nello snapshot);
  una scheda dei corpora statici mai riletta ha `verified_at` nullo. Il rapporto del run ha la
  sezione «Rilettura delle pagine ufficiali» con modifiche e pagine non raggiungibili.
- Le icone delle fonti nuove non bloccano più la build: un dominio senza icona registrata riceve un
  badge tipografico locale (`local-source-mark-auto`). Il run delle 14:50 del 10/11 era fallito
  per `dait.interno.gov.it`.
- Pages: un secondo tentativo di deploy dopo 90 secondi se il primo fallisce.
- Budget: scan 38 minuti (prima 30), job 113 (prima 105).
- Resta da fare (PR successiva): promozione automatica dei lead in revisione e fonti mancate
  (famiglia.governo.it «avvisi-e-bandi», ANCI, MUSE DHC, «L'Italia delle donne»).

## Deploy del sito: dipendenze prima del catalogo (10 novembre 2026)

Il deploy di `main` dopo #576 è fallito nel job `build` di `pages.yml`: lo step «Select verified
source monitor runtime state» esegue `materialize_source_monitor_snapshot.py`, che ora valida anche
la fotografia ACI in XLSX (`openpyxl`), ma girava prima di «Install build dependencies». Lo step di
installazione è stato anticipato. Stesso difetto in «Controllo frequente fonti»
(`source-monitor-light.yml`), che non installava dipendenze: ora installa `requirements-ci.txt`.
`test_source_monitor_runtime_snapshot.py` controlla l'ordine in entrambi.

## Quotazioni OMI 1° semestre 2026 (10 novembre 2026)

`omiResidential` passa dal 2° semestre 2025 al 1° semestre 2026.

- Nuovo aggiornatore `update_source_data.py omi-residential --semester AAAA-SN [--correction …]`
  (richiesta `"omiResidential"`, correzioni in `"omiResidentialCorrections"`): interroga la
  consultazione pubblica OMI (provincia LU, Comuni riconosciuti dal codice catastale), rigioca il
  semestre pubblicato e scrive il nuovo solo se il replay coincide. Regola confermata dalla fonte:
  punto medio min/max della riga «Abitazioni civili NORMALE» (vendita e locazione; la locazione del
  catalogo può essere esatta o arrotondata al decimo); zone senza quella riga escluse (Viareggio R3).
- Il replay ha trovato tre errori del catalogo, accettati come correzioni esplicite e registrati in
  `catalogCorrections` della fotografia: Viareggio D2, Seravezza E3 e la zonizzazione di Stazzema
  (fonte: B1, E7, R2; catalogo: 11 zone non più esistenti). L'aggiornatore rifiuta correzioni
  mancanti o superflue.
- Fotografia `data/source-snapshots/omi-residential-2026-S1.json` con intervalli e tutte le righe
  della fonte per entrambi i semestri. Zone 38 (prima 46).
- Versilia 1° semestre 2026: vendita media 2.393 €/m², affitto 7,34 €/m² al mese. Forte dei Marmi
  5.580 e 15,31; Stazzema 837 e 3,07.
- Adattatore e test al `2026-S1` (`2025-S2` rifiutato), note e letture in `limits-it.mjs`, pin
  `omi#1` e `road#3` (impronta del catalogo) ripinnati, 63 domande verificate aggiornate più 3
  rifiuti di `2025-S2`, dossier rigenerati. Il test dell'aggiornatore ora usa i semestri relativi
  al catalogo corrente.

## Consumo di suolo e parco veicolare 2025 (10 novembre 2026)

`landUse`, `landUseChange`, `motorization` e `pollutingCars` passano al 2025.

- Nuova sonda generica `update_source_data.py source-probe --name --url [--follow]` (richiesta
  `"sourceProbe"`): salva in `data/source-probes/` la struttura di pagine, fogli e archivi di una fonte
  raggiungibile solo dai runner GitHub. Usata per ISPRA e ACI prima di scrivere gli aggiornatori.
- `ispra-soil --year AAAA` (`"ispraSoil"`): legge dalla libreria ISPRA l'edizione completa
  `consumo_suolo_AAAA+1_Com_Prov_Reg_Naz` e ricostruisce `landUse`/`landUseChange` in
  `territorio-v137-official.json` per tutti gli anni (l'edizione 2026 rivede anche gli anni precedenti,
  di pochi centesimi di ettaro), più `a3-ispra-soil-benchmark-AAAA.json` dalle righe ufficiali
  Toscana/Italia. I fogli `_rev` non sono usati: il flusso 2025 è misurato da ISPRA sulla carta 2024
  rivista e non coincide con la differenza tra gli stock pubblicati (dichiarato nel metodo). Dove
  ISPRA ha cambiato la superficie comunale di un anno, la riga porta `municipalAreaHa`; l'adattatore
  la usa nel controllo stock/quota, senza allargare la tolleranza. Riesecuzione sullo stesso anno
  ammessa (idempotente, verificata dal bot), anno precedente rifiutato.
- Versilia 2025: 5.571,35 ha consumati, 15,63% del territorio; consumo netto 2024–25 5,31 ha
  (Massarosa −0,19 ha). Toscana 6,22% e 467,76 ha; Italia 7,19% e 9.496,95 ha.
- `aci-vehicles --year AAAA` (`"aciVehicles"`): trova l'archivio «Parco veicolare» nella pagina
  Autoritratto, ricostruisce il pannello nativo del foglio «4 AV per Comune » (stesso parser che
  riproduce esattamente l'impronta 2024) e scrive catalogo e `a3-aci-vehicle-benchmark-AAAA.json`
  con il workbook congelato. Il 2024 resta vincolato all'archivio originale.
- Versilia 2025: 703,9 autovetture ogni 1.000 residenti (denominatore sempre al 1° gennaio 2026),
  quota Euro 0–3 18,2%. Toscana 753,7 e 16,2%; Italia 709,1 e 22,6%.
- Adattatori suolo e veicoli, fan-in, materializzatore territorio e verificatore seguono l'ultima
  edizione; pin soil#2, vehicle#1–2, road#3, road_network#1/#3 ripinnati; domande verificate
  aggiornate (7 suolo, 94 veicoli; i rifiuti «anno non congelato» passano al 2026); test di
  riferimento suolo e veicoli rigenerati dalle edizioni nuove; dossier rigenerati.
- Per gli anni ACI dopo il 2024 la validazione rilegge il workbook congelato con `openpyxl`, quindi
  anche «Controllo mensile dati» (`monthly-data-refresh.yml`) ora installa `requirements-ci.txt`.

## Capacità ricettiva Istat 2025 (9 novembre 2026)

`tourismBeds`, `tourismBedsPer1000` e `tourismStructuresPer1000` passano al 2025, su decisione di Ema
(9/11/2026) nonostante il cambio di perimetro.

- Nuovo aggiornatore `update_source_data.py istat-tourism --year AAAA`: scarica l'archivio Istat
  «Capacità comunale», ricostruisce il pannello nativo dell'anno (province e Italia riconciliate,
  273 Comuni toscani) e scrive catalogo e `a3-istat-tourism-capacity-benchmark-AAAA.json`.
  Rifiuta un anno precedente al pubblicato. In PR con `"istatTourism": [AAAA]`. Il 2024 resta
  vincolato ai suoi conteggi (7.899 Comuni, Italia 5.498.773 posti letto).
- Dal 2025 Istat include gli alloggi privati non imprenditoriali: valori non confrontabili con il
  2024. Niente serie né variazioni; la serie storica dei posti letto 2002–2024 non è più esposta.
  Nell'audit A3 la coppia `tourismBeds`/`serie_storica` passa da ACQUIRED ad AVAILABLE_MISSING.
- Versilia 2025: 69.031 posti letto (34.703 nel 2024), 435,5 ogni 1.000 residenti (218,9), 42,9
  strutture ogni 1.000 residenti (5,7). Toscana 937.066 posti letto; Italia 7.687.036.
- Adattatore A6 turismo e fan-in dei benchmark sullo snapshot più recente; impronte `tourism#3–4` e
  `road#3` ripinnate; 41 domande verificate aggiornate (la serie posti letto ora è un rifiuto
  atteso); dossier rigenerati.

## TARI e IMU 2026 (9 novembre 2026)

Terzo lotto dei periodi nuovi del controllo mensile. `tariStandardHousehold` e
`municipalImuStandard` passano al 2026; `municipalIrpef` resta al 2025.

- Nuova sonda `update_source_data.py mef-fiscal-probe --year AAAA` (`scripts/probe_mef_fiscal.py`):
  sui runner GitHub scarica pagine, elenco atti e testo dei PDF IMU/TARI e il file aliquote
  IRPEF dal Portale del federalismo fiscale, in `data/source-probes/mef-fiscal-AAAA.json`. Non
  tocca il catalogo. In PR con `"mefFiscalProbe": [AAAA]` in `ci/source-update-request.json`.
- `data/source-snapshots/costi-fiscalita-2026.json`: tariffe TARI e aliquote IMU 2026 trascritte
  dai documenti, con atto e PDF per Comune; `scripts/materialize_local_taxes_2026.py` le porta nel
  catalogo (serie 2025–2026).
- TARI 2026 (3 persone, 100 m², TEFA 5%, ARERA 7,60 €): Camaiore 427,43 €, Forte dei Marmi
  480,13 €, Massarosa 544,85 €, Pietrasanta 357,43 €, Seravezza 515,61 €, Stazzema 368,82 €,
  Viareggio 430,16 €. Media 446,35 € (440,38 € nel 2025).
- IMU 2026: aliquote invariate (1,06% Forte dei Marmi, Massarosa, Pietrasanta, Stazzema; 1,14%
  Camaiore, Seravezza, Viareggio). Prospetti 2026 per 4/7; Camaiore, Massarosa e Viareggio senza
  prospetto 2026 entro il 28 ottobre: aliquote 2025 per legge (art. 1, c. 767, L. 160/2019).
- IRPEF 2026 non aggiornata: il file MEF 2026 ha la sola riga di Forte dei Marmi (conferma); le
  delibere possono essere pubblicate fino al 20 dicembre. Da rifare con la sonda dopo quella data.
- Adattatore A6 fiscalità: periodo per indicatore (2026 TARI/IMU, 2025 IRPEF); impronte
  `municipal_tax#5–6` nuove e `road#3` ripinnata; 74 domande verificate TARI/IMU al 2026;
  dossier rigenerati.

## AGCOM FTTH al 5 ottobre 2026 (8 novembre 2026)

I 4 indicatori FTTH (`ftthCoverageDesi`, `ftthCoverage20m`, `ftthReachedHouseholds`,
`ftthUnreachedHouseholds`) passano all'edizione «Consistenze rilevate al 05/10/2026 (rev. del
12/10/2026)» della Broadband Map.

- Nuovo aggiornatore `update_source_data.py agcom-ftth`: legge il catalogo datato
  `geo.agcom.it/reportistica/report.js`, prende l'edizione più recente con CSV comunale e
  valida il CSV (≥ 7.000 Comuni, 7/7 Versilia, 273 Toscana). Scrive catalogo e due snapshot per
  edizione: `agcom-ftth-AAAA-MM-GG.json` (record comunali del CSV primario) e
  `a3-agcom-benchmark-AAAA-MM-GG.json` (Toscana e Italia, media delle percentuali comunali
  ponderata per famiglie). Rifiuta un'edizione più vecchia di quella pubblicata. I conteggi
  mancanti restano mancanti (Forte dei Marmi, 6/7). Nel giro mensile; in PR con
  `"agcomFtth": true` in `ci/source-update-request.json`.
- `scripts/agcom_sources.py` sceglie l'edizione più recente; fan-in dei benchmark e adattatore
  A6 connettività ricavano periodo, etichetta, URL del CSV e copertura dei conteggi dallo snapshot.
- Valori Versilia: copertura DESI 70,9% (era 71,1%), entro 20 m 61,2% (61,4%), 46.368
  famiglie raggiunte (46.521) e 16.341 non raggiunte (16.188). Toscana 72,0% e 63,9%;
  Italia 82,9% e 74,7%. Famiglie residenti AGCOM invariate; la copertura DESI cala alla fonte a
  Camaiore, Massarosa, Pietrasanta e Seravezza.
- Domande verificate FTTH (56) al 5/10/2026; dossier rigenerati; impronte `connectivity#1–4` e
  `road#3` ripinnate.
- Ritirato il workflow «Aggiorna imprese, ATECO e banda larga» (`refresh-agid-indicators.yml`):
  rileggeva ASIA da Cruscotto Italia (fermo al 2023) e FTTH dagli shard AgID. Gli script
  `update_agid_indicators*.py` e i loro test offline restano. Il dettaglio ATECO a 2 cifre
  resta quello pubblicato (2023): un suo aggiornamento va fatto con una fonte Istat diretta.

## ASIA-UL 2024 (8 novembre 2026)

Primo periodo nuovo segnalato dal controllo mensile completo. I 6 indicatori ASIA
(`localUnits`, `localEmployees`, `employeesPerLocalUnit`, `localUnitsChange`,
`localEmployeesChange`, `microUnits`) passano al 2024 (variazioni 2018–2024). Storico
2018–2023 invariato alla fonte (verificato 7/7).

- Nuovo aggiornatore `update_source_data.py istat-asia --year AAAA`: legge il servizio SDMX
  Istat (CSV), non più Cruscotto Italia (fermo al 2023). Scrive catalogo e tre snapshot per
  anno: `istat-asia-ul-AAAA.json` (serie comunali), `a3-istat-business-benchmark-AAAA.json`
  (Toscana e Italia come somme comunali) e `a3-istat-micro-units-benchmark-AAAA.json`
  (classi dimensionali, query per area e pannello nazionale). Test offline ricostruiti dalle
  serie pubblicate. Nel giro mensile per l'anno pubblicato e il successivo; richiedibile in PR
  con `istatAsia` in `ci/source-update-request.json`.
- `scripts/asia_sources.py` sceglie lo snapshot più recente di ogni famiglia: fan-in dei
  benchmark, companion A3.5 e adattatore A6 imprese non hanno più anni scritti nel codice;
  il validatore delle micro unità prende l'anno dallo snapshot.
- Valori 2024 Versilia: 18.019 unità locali, 55.474,02 addetti, 3,08 addetti/UL,
  +8,5% unità locali e +13,0% addetti sul 2018, 94,5% micro unità. Toscana 366.076 UL.
- Domande verificate ASIA al 2024; l'associazione addetti/occupazione femminile fissa i
  periodi al 2023. Dossier Massarosa lavoro rigenerato; impronta `road#3` ripinnata.
- Il workflow «Aggiorna imprese, ATECO e banda larga» rileggeva ASIA da Cruscotto Italia
  (2018–2023): ritirato con il lotto AGCOM FTTH (sezione sopra).

## Controllo mensile completo: 225/225 (8 novembre 2026)

Il «Controllo mensile dati» ora verifica alla fonte tutti i 225 indicatori. 60 hanno un
probe dedicato che confronta periodo e valori (OpenBDAP, ARS, demografia Istat, SIOPE, RGS);
i restanti 165 hanno una verifica **del solo periodo**: `source_period` in
`scripts/release_period_probes.py`, con 73 regole (74 dal 13 novembre 2026) in `sourceChecks` di
`ci/release-probe-coverage.json`. Il rapporto lo dichiara riga per riga («verifica del solo
periodo»): un periodo uguale non garantisce valori identici alla fonte.

- Modi: `latest` (periodo più recente nella pagina o nel file, con `sourceOffset`, `graceDays`
  per le date, `baseline` quando il periodo pubblicato non è confrontabile), `next` (esiste
  l'edizione successiva?), `absent` (la fonte ha dati dopo il periodo pubblicato?), `snapshot`
  (registri continui; con `kind: year` istantanea annuale, es. PUN ricarica).
- `scripts/source_period_survey.py` resta come strumento di collaudo: scarica le pagine delle
  regole come la verifica e stampa anni e catture. Non è più nel workflow.
- Primo giro completo (8/11): 194 correnti, 28 con periodo nuovo alla fonte (vanno pubblicati
  con PR dedicate), 3 da verificare. **Carburanti MIMIT** non è raggiungibile dai runner GitHub
  (timeout costanti, dal browser si apre): la verifica resta manuale, il rapporto dà il CSV e
  l'archivio trimestrale. Il catalogo MIT delle concessioni (HTTP 500) e ARPAT balneazione
  (403 in un giro) sono intermittenti.
- Taratura con riscontri manuali di Ema: ospedali dalla pagina «strutture di ricovero pubbliche
  e equiparate» (l'edizione file 2025-01 contiene dati 2022), Banca dati imprese dalle serie
  storiche RT (ultimo anno di confronto + 1), UNCEM dalla ricerca del sito (rapporto 6/6/2026).

## Aggiornatori nel giro mensile (7 novembre 2026)

Il workflow «Aggiorna dati dalla fonte» ora gira anche ogni mese (giorno 6, 06:41 UTC, il
giorno dopo il «Controllo mensile dati») e a mano (`workflow_dispatch`), su main.
`scripts/source_update_monthly.py` esegue tutti gli aggiornatori di
`scripts/update_source_data.py`: i 7 indicatori ARS legacy e la mobilità Istat P2 per l'anno
pubblicato e per il successivo. Per ognuno scrive l'esito: aggiornato, invariato o rifiutato,
con il motivo e cosa fare (periodo nuovo → PR dedicata; anno non ancora pubblicato → nessuna
azione; fonte non raggiungibile → rilancio o `--file`; forma cambiata → verifica).

- Se i dati cambiano apre (o aggiorna) la PR in bozza `data/aggiornamento-auto-AAAA-MM`. La CI
  non parte da sola su una PR del bot: serve un commit umano, cioè il ripin A6, i dossier e le
  domande verificate, elencati nel corpo della PR.
- L'esito va nel riepilogo del run e, sul giro programmato, come commento nel «Registro controlli
  dati AAAA» con menzione.
- Il modo PR (`ci/source-update-request.json`) resta com'era.
- Test offline `scripts/test_source_update_monthly.py` nei quickChecks.

## Radar: sospensione di continuità GRANFEST (6 novembre 2026)

Dal 5 novembre ogni run del Radar si fermava su `continuityHold=1`: «Bando GRANFEST. Grandi Festival
2027» (Fondazione CR Lucca, identità `rule:coverage:auto-1a33f9260edbbf41`) era nel run precedente
ma non più qualificato. La pagina ufficiale è viva e il bando è aperto fino al 20 novembre, ma
riserva la partecipazione ai soli soggetti privati ed esclude espressamente i Comuni (rinviati a
«FUORI LUOGO – Territori in scena»); il Comune è citato solo come possibile cofinanziatore. La
prima qualificazione automatica era quindi errata e la nuova rilettura la scarta correttamente.
Risolto con una `publicationExclusions` motivata in `data/opportunity-audit-fixes-v1.json`
(`outside_municipal_call`), che toglie la scheda anche dalla continuità.

## Controllo mensile completo, lotto 3: RGS/OpenBDAP/SIOPE (6 novembre 2026)

Branch `feature/check-mensile-lotto3`. Copertura 50/225 (era 19). Nuove famiglie in
`scripts/release_period_probes.py`, tutte con confronto generico `evaluate()` (periodo, valori dei 7
Comuni, storico) e istruzioni manuali dedicate:

- `openbdap_rendiconto`: archivi Rendiconto Toscana dell'anno pubblicato, valori ricalcolati con le
  funzioni dei materializzatori; rilascio successivo = archivio `anno+1` presente (404 = non uscito).
  Famiglie: `v160` (14 indicatori, `build_bilanci_snapshot.build_year/compute_values`), `v139` (6,
  `materialize_bilanci_v139.extract_year`), `mission03` (Missione 03 / popolazione del catalogo),
  `debt_d1` (`financialDebtProfile`, misura principale PDI 10.4: voce D1 dello Stato patrimoniale
  passivo / popolazione; le parti 6.1 e 10.3 non sono ricalcolate).
- `siope_cumulative`: pacchetti BDAP cercati per titolo esatto (`package_search` con frase tra
  virgolette; `datastore_search` non disponibile), dicembre cumulato, CSV cp1252; 5 indicatori di
  cassa + `fiscalRecoveryActivity` (righe «verifica e controllo», popolazione Istat del dataset).
  Rilascio = dicembre dell'anno successivo presente per i 7 Comuni. Nota: `build_siope_history.py`
  nel repo non legge più il formato attuale dei dump (codice comune a 3 cifre, tipologia BDAP).
- `rgs_conto_annuale`: CSV `export/csv/{anno}---Dipendenti-Pubblici---…`; personale per 1.000,
  quota 55+ e turnover netto (causali «passaggi» escluse).

Prova dal vivo (5–6 novembre): tutti `current` tranne `availableAdministrationResultPerResident` di
Seravezza: OpenBDAP ha ripubblicato il Rendiconto 2025 il 3 novembre e il valore passa da 139,02 a
141,47 € per abitante (`same_period_values_differ`). Restano nel lotto 3 `publicWorks` (BDAP-MOP,
nessuno script di acquisizione nel repo) e `municipalStaffTraining` (pagina RGS HTML).

## Registro unico delle impronte A6 (6 novembre 2026)

Branch `feature/a6-registro-impronte` (sopra il lotto 1). Approvato da Ema.

- Le 201 impronte SHA-256 scritte in 40 adattatori `semantic_query_*_adapters.py` sono ora in
  `ci/a6-source-pins.json` (chiave `<adattatore>#<n>`) e lette come `a6_pins.Pin`, una stringa
  che in uso normale si confronta come prima: stessi rifiuti, stessi codici d'errore.
- `A6_REPIN=1` (solo tramite `scripts/a6_repin.py`): ogni confronto con un `Pin` annota il valore
  osservato e passa. Lo script esegue compare/series/trend/benchmark_gap/weighted_ratio su
  ogni indicatore e dimensione del catalogo effettivo; senza `--write` è una prova a secco, con
  `--write --allow modulo,...` scrive solo se cambiano impronte degli adattatori dichiarati.
  Impronte alternative (più valori ammessi): `a6_pins.matches_any`.
- Prova a secco sul catalogo attuale: 26.872 richieste, 194/201 impronte esercitate, 0 cambiate.
  Non esercitate: alternative già soddisfatte (`hospital#1`, `pnrr#3`, `pnrr#7`), `mef#3`,
  `mef#4`, `water_quality#1-2`.
- `scripts/test_a6_pins.py` (quickCheck): nessuna impronta nel codice, registro e codice
  allineati, semantica normale e di ri-registrazione.
- Restano congelati nel codice i **periodi** (es. `'2024'` strade, data RTCave): vanno trattati
  famiglia per famiglia insieme ai lotti del controllo mensile.

## Controllo mensile completo, lotto 1: ARS (5 novembre 2026)

Branch `feature/check-mensile-completo` (sopra `feature/aggiorna-cave-ars`). Obiettivo deciso da
Ema: ogni mese **tutti** i 225 indicatori devono avere una verifica del periodo alla fonte; lo
stato «fonte controllata, periodo non confermabile» non è un esito accettabile. Il merge resta
sempre di Ema.

- `ci/release-probe-coverage.json`: una voce per ognuno dei 225 indicatori, con `probe` (come si
  legge il periodo) oppure `pendingLot` (lotto che lo introdurrà). `maxPending` può solo scendere.
  Lotti: 1 ARS (19, fatto), 2 Istat (71), 3 OpenBDAP/RGS/SIOPE (33), 4 Regione Toscana e
  regionali (48), 5 MEF/MIM/INVALSI (23), 6 altre fonti (31).
- `scripts/release_period_probes.py`: per ogni indicatore coperto scarica la fonte (ARS: 300 s,
  3 tentativi, un download per export), legge l'ultimo periodo comune ai 7 Comuni e confronta
  periodo, valori pubblicati (Comuni + Versilia) e storico. Esiti: `current`,
  `release_detected`, `verification_required` con motivo (`source_unreachable`,
  `structure_changed`, `same_period_values_differ`, `history_revised`, …). Se la fonte non si
  scarica, l'esito porta `manualAction` con link, cosa salvare, dove caricarlo e il comando
  `--metric … --file …` che chiude il controllo.
- `monthly_data_check_status.py` esegue i probe nel run live, applica gli esiti allo stato
  dell'indicatore (prevalgono sulla sola raggiungibilità) e aggiunge al resoconto le sezioni
  «Verifica dei periodi alla fonte», «Azioni manuali» e «Revisioni dello storico».
- `scripts/test_release_period_probes.py` (quickCheck): copertura 225/225 delle voci, ratchet di
  `maxPending` e casi sintetici per tutti gli esiti.

Prossimo: lotto trasversale (adattatori A6 congelati → controlli sul contenuto; domande
verificate rigenerate dall'aggiornatore), poi lotti 2–6.

## Aggiornamento dati dalla verifica dei periodi (6 novembre 2026)

Branch `data/aggiornamento-2026-11`. Tre casi trovati dalla verifica dei periodi alla fonte
(lotto 2, #563):

- **Seravezza, parte disponibile 2025** (voce 0502, OpenBDAP ripubblicato il 3/11):
  1.721.163,36 → 1.751.574,45 € (139,02 → 141,47 €/ab.; Versilia 108,07 → 108,26). Unica voce
  2025 cambiata ricalcolando tutto il rendiconto con `build_bilanci_snapshot.build_year`.
- **Ricoveri ARS 1332, 2021–2025**: ARS ha completato l'ultimo periodo (ricoveri fuori Toscana);
  periodi precedenti identici. Applicato da `update_source_data.py ars-legacy`. Per 1.000:
  Massarosa 62,64 → 63,28, Viareggio 63,98 → 64,60, Camaiore 63,34 → 63,93, Pietrasanta
  62,66 → 63,47, Seravezza 63,41 → 64,15, Forte dei Marmi 59,67 → 61,08, Stazzema
  62,65 → 63,12, Zona Versilia 62,63 → 63,31, Toscana 61,07 → 61,80.
- **Mobilità residenziale 2025** (Istat P2 Comuni): anno successivo al 2024 pubblicato.
  Applicato da `update_source_data.py istat-mobility`; benchmark in
  `a3-istat-demography-mobility-benchmark-2025.json`; l'adattatore demografia legge l'anno
  dallo snapshot invece del 2024 scritto nel codice. Saldi 2025 per 1.000 (interno / estero /
  totale): Versilia 3,24 / 2,36 / 5,60; Toscana 0,87 / 6,03 / 6,90; Italia 0 / 5,02 / 5,02.
  Tassi ricontrollati sulla popolazione media P02 già congelata.
- **Domande verificate**: i tre saldi dei trasferimenti passano al 2025 (Massarosa
  73/63/136 eventi su media 21.794). Il rifiuto «cittadinanza vs trasferimenti» ora fissa i
  periodi (stock 2025, eventi 2024): con la stessa etichetta 2025 il motore calcolerebbe
  l'associazione con avvertenze, ma questo allargherebbe il perimetro A7 degli incroci e
  richiede una revisione esplicita, non fatta qui.
- **Gate Salute v1.40**: `canonical-quick` (25) e `preview` (30), che eseguono entrambi il preflight
  rapido, passano a 60 minuti. Il preflight rapido sui
  runner GitHub ora richiede circa 40 minuti (38 in Pages, 41 nel gate Bilanci sullo stesso
  commit), e il limite a 25 lo annullava anche su PR già fuse. Nessun controllo è cambiato.
  Arrivato finalmente al `preview`, il gate falliva su un'asserzione rimasta a «Aggiornato 14
  settembre 2026»: dal 25 ottobre (c9736bd) la homepage scrive «Catalogo al 14 settembre 2026».
  L'asserzione ora controlla il testo attuale, con la stessa data esatta.
  `canonical-full` (preflight completo) è stato annullato due volte di fila al limite di 60
  minuti (prima finiva in 48–54). I tre job che eseguono un preflight (`canonical-quick`,
  `canonical-full`, `preview`) passano quindi a 120 minuti. Nessun controllo è cambiato.

Nuovo `scripts/update_source_data.py` (aggiornatori con `--file`/`--dry-run`, test offline
`test_update_source_data.py` nei quickChecks) e workflow «Aggiorna dati dalla fonte»
(`source-data-update.yml`): su PR verso main esegue gli aggiornatori elencati in
`ci/source-update-request.json` sui runner GitHub e committa solo sul ramo della PR. I push del
bot non avviano la CI: dopo il suo commit va fatto un push (impronta `road#3` con
`a6_repin.py --allow road --write`, dossier rigenerati, preflight).

## Aggiornamento dati RTCave e ARS (5 novembre 2026)

Branch `feature/aggiorna-cave-ars`, sopra `fix/data-check-2026-11` (#555). File sorgente scaricati a
mano il 5 novembre, impronte identiche alla sonda mensile.

- **RTCave**: nuovo `scripts/update_rtcave_public.py` (solo `rtcave` e la scheda
  `extractiveSites`; verifica che la scheda pubblicata coincida con lo snapshot prima di
  scrivere). Snapshot `attivita-estrattive-v128.json` con `rtcave.retrievedAt`
  2026-11-05 (produzione e PRC invariati), 667 record regionali, 90 in Versilia; attivi 16,
  sospesi 4. Adattatore A6 `semantic_query_extractive_adapters.py` riallineato (data, SHA, 667).
- **ARS mortalità** (1438, 1499, 1327, 1606): periodo 2014–2023 aggiunto in coda, storico
  2002–2011 … 2013–2022 invariato (verificato). `materialize_salute_v140.py` ora espone
  `indicator_from_csv`; `EXPECTED_SHA`/`EXPECTED_PERIODS` aggiornati. Mortalità complessiva:
  catalogo, benchmark Toscana 829,96 e serie legacy A3.5.
- **ARS speranza di vita** (1290): serie 2008–2023; l'export rivede alcuni valori 2014–2020
  (Stazzema fino a +0,78 anni, maschi 2016), adottati. Il nome del file snapshot resta
  `ars-life-expectancy-1290-2008-2022.json` per non toccare il workflow dedicato.
  Materializzatore parametrico (`YEARS`, `--zip`, `--retrieved`).
- Snapshot demografico ARS rigenerato per i cinque indicatori.
- `semantic_query_road_adapters.py`: `CANONICAL_HASH` è l'impronta dell'intero
  `data/site-data.json`; va aggiornato a ogni modifica del catalogo.
- Domande verificate `ars_mortality_window_gap`/`ars_mortality_endpoint_refused` portate al
  2014–2023 (108,203); resoconti del programma dossier rigenerati (solo impronte).

## Controllo dati 2026-11: verifiche manuali RTCave e ARS (5 novembre 2026)

Branch `fix/data-check-2026-11`, costruito sulla PR automatica #552 (stato del monitor e
`reports/data-checks/2026-11.md`). La #552 da sola rompeva `test_attivita_estrattive_v128.py`:
RTCave aveva cambiato contenuto e il controllo metteva `extractiveSites` in
`verification_required` senza verifica registrata. Verifiche fatte su file scaricati a mano
(impronte identiche a quelle della sonda mensile):

- RTCave: 667 record regionali (erano 666), 90 in Versilia; un solo record versiliese cambiato,
  `id_cava` 402 «La Noce del Cardoso» (Stazzema) da Sospesa ad Attiva;
- ARS, 11 export: nessuna revisione dei valori pubblicati; periodo nuovo per `mortalityAll`,
  `mortalityCancer`, `mortalityCirculatory`, `mortalityRespiratory` (2014–2023) e
  `lifeExpectancy` (2023); gli altri 6 invariati per il perimetro pubblicato.

In `data/source-monitor-state.json` i sei indicatori passano a `release_detected` con
`releaseEvidence`/`verificationEvidence` (fonte, impronta, metodo, esito); il prossimo controllo
li conserva finché il periodo pubblicato resta lo stesso. Nessun valore pubblicato cambia.
Aggiornare i dati richiede una PR separata: per le cave la fotografia
`attivita-estrattive-v128.json` è vincolata dall’adattatore A6
`semantic_query_extractive_adapters.py` (SHA RTCave, 666 record, data 2 settembre 2026), che non
va toccato senza decisione esplicita.

## Dossier «Partecipazione e cultura in Versilia» (5 novembre 2026)

Branch `feature/dossier-partecipazione`, diciassettesimo dossier in forma di relazione (slug
`partecipazione`, tema comunita), scheda `partecipazione` di
`ci/territorial-dossier-program.json`, con tutti i sette `metricRefs`; completa il programma
dei dossier. Sei capitoli:

1. quanto si vota: `voterTurnout` `family:*|nativeRatio` per l’ultima elezione di ciascuna
   famiglia (politiche Camera, europee, regionali, referendum), Versilia ponderata;
2. il voto nel tempo: per ogni elezione politica ed europea della serie, un `weighted_ratio`
   Versilia con `periods` esplicito (riquadro con tabella), nessuna variazione calcolata;
3. biblioteche: prestiti per abitante, utenti ogni 100 abitanti e ore di apertura con Toscana
   (`allowPartial`: Massarosa e Stazzema non pubblicati);
4. spesa per cultura, sport e giovani 2025 con Versilia (nessun benchmark nel motore);
5. associazioni: `thirdSector` come nel dossier welfare;
6. percorsi: `slowMobilityRoutes`, solo Comuni.

`period_label` legge i periodi elettorali («elezioni europee del 9 giugno 2024»). Nuove fonti
con nome pubblico: Eligendo in `SOURCE_NAMES`, monitoraggio regionale delle biblioteche in
`SOURCE_BY_METRIC` (l’URL di dati.toscana.it avrebbe dato un nome sbagliato).

## Dossier «Personale e servizi digitali dei Comuni» (5 novembre 2026)

Branch `feature/dossier-capacita`, sedicesimo dossier in forma di relazione (slug `capacita`,
tema bilanci), scheda `capacita` di `ci/territorial-dossier-program.json`, con tutti i sei
`metricRefs` più `ftthCoverage20m`. Sei capitoli:

1. dipendenti: `municipalEmployeesPer1000` ogni 1.000 abitanti con Toscana e Versilia, e numero;
2. età: `municipalStaffAgeStructure` 55 anni e più e sotto i 40, Versilia ponderata;
3. assunzioni e uscite: `municipalStaffTurnover` saldo % con Versilia, assunzioni e cessazioni;
4. formazione: `municipalStaffTraining` media per dipendente con la media Versilia pubblicata
   dalla RGS (scope `versilia`) e giornate totali; nuova unità `daysPerEmployee`;
5. servizi online: `municipalOnlineServicesAdvanced` 2022 con Toscana;
6. fibra: `ftthCoverageDesi` e `ftthCoverage20m` con Toscana e Italia (il motore non aggrega
   le percentuali arrotondate AGCOM, quindi niente Versilia).

Nome della fonte corretto: i CSV BDAP «Dipendenti Pubblici» sono il conto annuale del
personale, non i rendiconti dei Comuni. La nuova voce in `SOURCE_NAMES` vale anche per il
dossier bilanci, che usa le stesse metriche. Nessun giudizio su produttività o qualità del
lavoro dai tassi.

## Dossier «Energia e transizione in Versilia» (5 novembre 2026)

Branch `feature/dossier-energia`, quindicesimo dossier in forma di relazione (slug `energia`,
tema ambiente), scheda `energia` di `ci/territorial-dossier-program.json`. Dossier breve
concordato con Ema: la scheda ha tre `metricRefs` e la domanda su edifici, rinnovabili e CER è
`not_determinable`. Quattro capitoli:

1. carburanti: `fuelPrices` `fuel:benzina` e `fuel:gasolio` al 10 ottobre 2026
   (`allowPartial`: Stazzema non ha distributori attivi), più le serie `monthly:*` per Comune
   da gennaio 2022: il testo riporta valori pubblicati di gennaio e settembre 2026 e il mese
   più caro della serie, senza variazioni calcolate (il motore rifiuta `relative_change`);
   nuova unità `eurliter`, nome pubblico MIMIT in `SOURCE_NAMES`;
2. colonnine: `evPoints` 2026, solo Comuni (pooling non rivisto);
3. auto: `motorization` e `pollutingCars` `nativeRatio` con Toscana, Italia e Versilia;
4. redditi bassi: `incomeDistribution` `macro:0` e `band:0to10k`, come contesto e non come
   misura di povertà energetica.

Colonnine e auto sono anche nel dossier mobilità e i redditi nel dossier redditi; qui servono
come contesto della transizione. «Cosa non sappiamo» elenca consumi, bollette, produzione
rinnovabile, classi energetiche, povertà energetica e dati per le CER.

## Dossier «Suolo, boschi e agricoltura in Versilia» (5 novembre 2026)

Branch `feature/dossier-suolo`, quattordicesimo dossier in forma di relazione (slug `suolo`,
tema ambiente), scheda `suolo` di `ci/territorial-dossier-program.json`, con tutti i nove
`metricRefs` più `agriculturalFarms` e `averageAgriculturalFarmSize`. Sette capitoli:

1. suolo consumato: `landUse` 2024 in % con Toscana, Italia e Versilia, e `view:sqmPerResident`
   (nuova unità `sqm`);
2. consumo dell’ultimo anno: `landUseChange` lordo e netto 2024 in ettari (nuova unità
   `hectares`), solo Comuni: il motore non aggrega i flussi;
3. com’è fatto il territorio: `landCoverProfile` UCS 2019, macroclassi artificiali, agricole,
   boschi e seminaturali, zone umide e acque, mai sommate fra loro;
4. boschi: `forestCoverIndex` (Foreste in Comune, CFI 2020 aggiornata 2024), % e ettari;
5. aree protette: `protectedNaturalAreas` totale (unione geometrica) e Natura 2000;
6. agricoltura: SAU sulla superficie (`view:normalized`), ettari, aziende, dimensione media con
   Toscana e Italia (nuova unità `haPerFarm`), seminativi, olivi da olio, prati e pascoli
   (`VINEY` escluso: copertura parziale);
7. chi guida le aziende: capi azienda fino a 40 anni e conduttrici donne con Versilia
   ponderata, biologico 2024 con Toscana (nessun aggregato Versilia).

Fonti con nome pubblico per metrica in `SOURCE_BY_METRIC`, perché gli URL regionali generici
corrisponderebbero a fonti sbagliate. Suolo consumato ISPRA, UCS e carta forestale sono fonti
distinte e il testo non le confronta; superficie tutelata non misura lo stato della biodiversità.

Nello stesso branch: `scripts/build_static.py` apre una scheda nuova ogni 25 rotte nel
prerender (`PRERENDER_PAGE_BATCH`). Con una sola scheda per tutte le 198 rotte Chromium
superava i 5,5 GB e veniva terminato dal kernel nei container con limite di 5,8 GB (due
preflight falliti su pagine diverse). Ogni rotta era già una navigazione completa, quindi
l’HTML prerenderizzato non cambia.

## Dossier «Il welfare in Versilia» (4 novembre 2026)

Branch `feature/dossier-welfare`, tredicesimo dossier in forma di relazione (slug `welfare`,
tema comunita), scheda `welfare` di `ci/territorial-dossier-program.json`, con tutti i sei
`metricRefs`. Sei capitoli, 593 risposte del motore in tutto il generatore:

1. fragilità: `municipalFragility` (decili IFC 2022 e classi 2018-2021). È ordinale e il motore
   ammette solo `compare` e `series` (una richiesta per Comune): nuovi `Engine.ordinal` e
   `Engine.ordinal_history`, unità `decile`, grafico `decile_chart` su scala fissa 1-10 in
   ordine alfabetico, senza graduatoria, medie né variazioni;
2. spesa sociale: `socialSpendingPerResident` 2022 con Toscana e Italia (niente valore
   Versilia: denominatori nativi non disponibili);
3. a chi va: `socialSpendingByUserArea` per famiglie e minori, disabilità, anziani, povertà;
   immigrati, dipendenze e multiutenza restano fuori dai grafici (quote piccole o nulle);
4. disabilità: `disability064Per1000` 2024 con Toscana, nuova unità `per1000young`;
5. stranieri: `foreignResidents` 2025 con Toscana, Italia e Versilia ponderata, più i conteggi;
6. Terzo settore: `thirdSector` `nativeRatio` (Versilia ponderata) e `registeredEntities`,
   nuova unità `per1000dec`; sedi legali, non servizi erogati.

Nuove fonti con nome pubblico: RUNTS in `SOURCE_NAMES`; IFC e indicatori regionali della
disabilità in `SOURCE_BY_METRIC`. Seguendo la scheda: nessuna graduatoria politica dalla
fragilità o dalla spesa, e la spesa non misura bisogno né qualità dei servizi.

## Dossier «I redditi in Versilia» (4 novembre 2026)

Branch `feature/dossier-redditi`, dodicesimo dossier in forma di relazione (slug `redditi`,
tema economia), scheda `redditi` di `ci/territorial-dossier-program.json`. Sette capitoli,
tutti su dati MEF del periodo d’imposta 2024:

1. quanto si dichiara: reddito imponibile medio con Toscana e Italia (il motore non
   calcola un `weighted_ratio` Versilia per `income`, quindi nessun valore Versilia);
2. redditi e prezzi: `incomeVsInflation` 2016-2024 con Toscana e Italia (NIC nazionale);
3. redditi bassi: `incomeDistribution` `macro:0` (fino a 15.000 €) e `band:0to10k`, Versilia
   ponderata;
4. redditi alti: `macro:3` (oltre 55.000 €); la fascia centrale è il complemento a 100 delle
   due macro-fasce esclusive, dichiarato nel testo;
5. fonti: `incomeSourceProfile` lavoro dipendente (unica fonte con benchmark), autonomo e
   fabbricati; le medie valgono per chi dichiara quella fonte e non si sommano;
6. pensioni: `pensionIncomeShare` con Toscana e Italia e pensione media dichiarata;
7. contribuenti: `taxpayersAdultPopulationRate` (periodo ibrido MEF 2024 · residenti 2026),
   nuova unità `per100adult` («ogni 100 residenti maggiorenni» nel CSV).

Le fasce oltre 120.000 € e l’impresa in contabilità ordinaria hanno celle MEF vuote in alcuni
Comuni e restano fuori. Seguendo la scheda: il reddito dichiarato non è il reddito
disponibile della famiglia e un reddito basso non prova un bisogno.

## Dossier «La salute in Versilia» (4 novembre 2026)

Branch `feature/dossier-salute`, undicesimo dossier in forma di relazione (slug `salute`,
tema salute), scheda `sanita` di `ci/territorial-dossier-program.json`. Sette capitoli,
517 risposte del motore in tutto il generatore:

1. quanto si vive: speranza di vita 2022 e mortalità per tutte le cause 2013-2022
   (tassi standardizzati ARS), con Toscana e zona Versilia ARS;
2. cause: mortalità per tumori e per malattie del sistema circolatorio 2013-2022;
3. malattie croniche: almeno una cronicità (solo zona Versilia: il motore non certifica
   il benchmark Toscana per `chronicTotal`), diabete e ipertensione 2025;
4. pronto soccorso e ricoveri: accessi 2025 e residenti ricoverati 2021-2025 (solo zona
   Versilia per i ricoveri, stessa ragione);
5. 118: 75° percentile 2024 con la sola Toscana, nessun valore Versilia (la mediana dei
   sette Comuni non è ufficiale);
6. visite ed esami: visite delle sette specialità PSR e diagnostica per immagini 2025;
7. servizi: strutture di ricovero e RSA accreditate 2025 (somma dei sette Comuni, solo
   nel testo), farmacie ogni 1.000 abitanti con Toscana e Italia, minuti dal polo IFC 2019.

Per le misure ARS il valore «Versilia» è il benchmark ufficiale della zona (scope
`versilia` di `benchmark_gap`), non un `weighted_ratio`: il metodo lo dichiara. Nuove unità
`per100k`, `per100res` (accessi ogni 100 abitanti, distinta da `per100` che nel CSV vale
«ogni 100 persone di 15-64 anni») e `minutes`. `SOURCE_BY_METRIC` dà un nome pubblico a
118, strutture di ricovero, RSA accreditate e accessibilità IFC: il nome per URL
assegnava alle RSA la fonte del movimento turistico e al 118 quella sull’ICT.
Seguendo la scheda: utilizzo non è accessibilità, una struttura censita non è capacità,
nessuna lettura clinica né causale.

## Dossier «Investimenti e opere in Versilia» (4 novembre 2026)

Branch `feature/dossier-investimenti`, decimo dossier in forma di relazione (slug
`investimenti`, tema comunità), ultimo della terna ambiente-demografia-investimenti.
Cinque capitoli, 460 risposte del motore in tutto il generatore:

1. PNRR: fondi dei progetti con il Comune soggetto attuatore (fotografia Regione
   Toscana 25 settembre 2026), per abitante (`nativeRatio`, valore Versilia) e in euro;
2. avanzamento: quota e numero dei progetti in fase ReGiS «conclusione» (stato
   amministrativo, non collaudo né apertura);
3. opere: valore delle opere monitorate BDAP-MOP per abitante (stock, non spesa annua);
4. bilanci: impegni del titolo 2 e pagamenti SIOPE in conto capitale 2025, rimando al
   dossier bilanci;
5. fossi e canali: PAB 2026 del Consorzio 1 Toscana Nord (interventi e valore
   programmati) e quota registrata come conclusa nel portale al 31 agosto 2026; nessuna
   somma fra Comuni, rimando al dossier ambiente.

Nessun confronto con Toscana o Italia: il motore non ne certifica per questi indicatori.
Seguendo `ci/territorial-dossier-program.json` (scheda investimenti): finanziato,
impegnato, pagato e concluso restano distinti e non si sommano; nessun effetto attribuito
alle opere. Nuovo `SOURCE_BY_METRIC`: `publicWorks` condivide l’URL OpenBDAP con le misure
di rendiconto, quindi il nome pubblico della fonte segue l’indicatore. Il nome della fonte
dei pagamenti in conto capitale diventa «SIOPE — Pagamenti dei Comuni (open data BDAP)»
anche nel dossier bilanci.

## Dossier «Chi vive in Versilia» (4 novembre 2026)

Branch `feature/dossier-demografia`, nono dossier in forma di relazione (slug
`demografia`, tema popolazione), dopo ambiente; poi investimenti. Sei capitoli, 431
risposte del motore in tutto il generatore:

1. quanti siamo: residenti 2026 (totale Versilia = somma dei sette Comuni, dichiarata
   nel metodo) e variazione 2019-2026 con Toscana e Italia;
2. nascite: nati e morti ogni 1.000 abitanti 2025 (provvisori) e saldo naturale, con
   rimando al dossier anziani che usa lo stesso saldo;
3. chi arriva e chi parte: saldo dei trasferimenti 2024 totale, con l’Italia e con
   l’estero; arrivati e partiti interni solo nel testo (eccezione Forte dei Marmi);
4. stranieri: quota e numero dei residenti con cittadinanza straniera 2025;
5. giovani: quote 0-14 e 20-34 anni 2026;
6. famiglie: componenti medi e famiglie unipersonali 2023 (censimento permanente;
   nessun valore Versilia, il motore non lo calcola), rimando al dossier casa.

Seguendo `ci/territorial-dossier-program.json` (scheda demografia): saldo naturale e
mobilità restano flussi distinti, in periodi propri, mai sommati né usati per previsioni;
la cittadinanza non è descritta come luogo di nascita. Unità `rate1000` per nati e morti
(senza segno), `per1000s` per i saldi.

## Dossier «Ambiente e rischi in Versilia» (3 novembre 2026)

Branch `feature/dossier-ambiente`, ottavo dossier in forma di relazione, scelto dal
proprietario come primo dopo bilanci e mobilità (poi demografia e investimenti).
Sette capitoli, 361 risposte del motore in tutto il generatore:

1. alluvioni: residenti in pericolosità media (P2) ed elevata (P3), mappa ISPRA 2020,
   censimento 2011; scenari annidati, non sommati;
2. frane: residenti e territorio in pericolosità elevata e molto elevata (P3+P4),
   mappa 2024, censimento 2021;
3. clima: temperatura e pioggia 2025, delta OLS 1975-2025 (LaMMA/ERA5-Land); nessun
   valore Versilia né confronto con Toscana, che il motore rifiuta;
4. costa: dinamica della riva 2006-2020 e costa protetta da opere rigide (quattro
   Comuni costieri, `partial=True`; confronto con Toscana e Italia solo per le opere);
5. mare: aree di balneazione eccellenti 2022-2025, campioni di routine fuori limite
   2025 (non i campioni suppletivi, mirati), Bandiere Blu 2026 solo nel testo;
6. rifiuti e acqua: raccolta differenziata e rifiuti per abitante 2024, perdite
   idriche 2018; rimando al dossier bilanci per costo del servizio e TARI;
7. bonifiche: procedimenti SISBON aperti e totali.

Seguendo `ci/territorial-dossier-program.json` (scheda ambiente): pericolosità ed
esposizione distinte dal rischio, nessuna previsione per edificio, protezione rigida e
procedimento chiuso non descritti come efficacia o risanamento. Consumo di suolo e
agricoltura restano per il dossier «suolo».

Altre modifiche:
- `SOURCE_NAMES`: le voci specifiche (IdroGEO, LaMMA, ISPRA coste, ARPAT
  balneazione, FEE, catasto rifiuti per la produzione, censimento Istat delle
  acque, SISBON) stanno in testa, perché vince la prima corrispondenza;
- unità `celsius`, `celsiusdelta`, `mm`, `kg`; funzione `sul()` per «sull’87,8%»;
- frasi che citano montagna e quota solo se i valori estremi sono di Stazzema o
  Seravezza;
- `ci/content-contract.json`: `dossier/ambiente/index.html`; indice dei dossier
  aggiornato.

## Radar 2.0 — le schede automatiche si rileggono quando cambiano le regole (3 novembre 2026)

Branch `fix/radar-rilettura-schede-auto`: dopo il merge della #536 il run del 3/11 ha tenuto pubblicata GranFest (Fondazione CR Lucca), qualificata il 2/11 con le regole precedenti su una frase che cita il Comune solo come possibile finanziatore. Causa: `apply()` riportava le schede `auto_qualified` dei giorni precedenti fino alla scadenza senza rileggerle. Ora `VERSION` del qualificatore è `1.1` e una scheda con `auto_qualification_version` diversa torna in lettura per prima, anche se scartata di recente: se le regole attuali la qualificano viene ricostruita, se la respingono o è scaduta esce (conteggio `withdrawn`, «ritirate perché non superano più le regole» nel rapporto del run), se la pagina non si legge in quel run resta com'era. Ogni futura modifica alle regole di ammissibilità deve alzare `VERSION`. Test: `test_cards_from_older_rules_are_reread` (fallisce senza la correzione).


## Radar 2.0 — icone fonte per tutti i domini ufficiali (2 novembre 2026)

Branch `fix/radar-icona-anci-abruzzo`: il Radar del 2/11 su main non si pubblicava (`build_static_brand.py`: «Icone fonte incomplete: 161/162», scheda ANCI Abruzzo «Avviso MIM vulnerabilità sismica»). `materialize_opportunity_release_favicons.py` copre ora tutti i domini di `OFFICIAL_SUFFIXES` del qualificatore: alias ai favicon versionati (Sviluppo Toscana, Fondazione CR Lucca, GSE) e source-mark locali (ANCI, ANCI Toscana, ANCI Abruzzo, Invitalia, CDP, Italia Domani, Interreg Europe, URBACT, Interreg Marittimo). Il test `test_every_official_qualifier_host_has_a_source_icon` fallisce se si aggiunge un dominio ufficiale senza icona.
## Dossier «I conti dei Comuni» (2 novembre 2026)

Branch `feature/dossier-bilanci`, settimo dossier in forma di relazione e ultimo dei
due prioritari (dopo la mobilità). Sette capitoli dai rendiconti 2025 (OpenBDAP),
da SIOPE, dalle delibere MEF 2025 su addizionale IRPEF e TARI, dal costo ISPRA dei
rifiuti 2024, dal Conto annuale RGS 2024 e dall'indicatore regionale sui servizi
online (Istat ICT 2022):

1. entrate e riscossione;
2. spesa corrente, sociale e scuola;
3. investimenti impegnati e pagati;
4. risultato disponibile e spese rigide;
5. debito e interessi;
6. IRPEF e TARI su casi tipo, costo dei rifiuti;
7. personale e servizi online.

Gli aggregati Versilia sono quelli che il motore calcola (`weighted_ratio`).
Per spese rigide, risultato del Piano degli indicatori, TARI e IRPEF il motore non
ammette aggregati, quindi il testo cita solo i valori comunali. Toscana compare solo
dove il motore ha il confronto: dipendenti, servizi online, costo dei rifiuti.

Seguendo `ci/territorial-dossier-program.json` (scheda bilanci), il testo:
- non calcola margini disponibili;
- non equipara la spesa ai servizi ricevuti;
- avverte che i valori per residente dei Comuni turistici sono gonfiati da chi non
  vi risiede.

Altre modifiche:
- nuova funzione `money()` e unità `eurc`, per gli euro con i centesimi solo quando
  servono (IRPEF di Camaiore 144,50);
- l'articolo si apostrofa anche davanti a 1 («l'1,7%»);
- nuovi nomi di fonte: SIOPE, Conto annuale, BDAP open data, delibere MEF, ISPRA,
  indicatori comunali regionali.

## Abitare in terracotta (2 novembre 2026)

Branch `feature/abitare-terracotta`, su richiesta del proprietario. Il viola di
Abitare (#6d5ca6) era quasi identico a quello di Istruzione (#7357a8, distanza
percettiva ΔE 6). Nuova palette DS2 di Abitare: accento #8e5a46, scuro #734637,
fondo #fbf4f1, linea #e6d3ca. Contrasto sul bianco 5,7:1; ΔE minimo dagli altri
temi 23 (Sicurezza). Una terracotta più accesa (#b5653f) sarebbe finita a ΔE 8
da Sicurezza e 15 da Demografia ed è stata scartata. File toccati: fidelity.css
(tema, pillole del contesto, pilota municipale), dossier-report.css,
secondary-pages-ui.css (card della home, ora coerente col marrone delle icone).
Le baseline visive (golden lock tematico e municipale, visual-regression
themes) si aggiornano in una PR successiva secondo docs/A5_GOLDEN_MASTERS.md.

## Dossier «Muoversi in Versilia» e icone dei temi (1° novembre 2026)

Branch `feature/dossier-mobilita`, su richiesta del proprietario (proseguire con
gli altri dossier; alla pubblicazione icone e colori dei temi del sito). Sesto
dossier in forma di relazione, primo dei due prioritari rimasti (poi bilanci e
servizi): occupati che lavorano fuori Comune e pendolari in uscita e in entrata,
corse di autobus e treni, ampiezza della giornata di servizio e fermate (GTFS,
un giorno feriale d’estate), automobili ed Euro 0-3, punti di ricarica, fibra
fino all’edificio (AGCOM), percorsi a piedi e in bici. Saldo e autocontenimento
restano nel dossier lavoro, con rimando. Nessun aggregato Versilia dove il
motore lo rifiuta (TPL, veicoli, ricarica, fibra, percorsi). Le date dei periodi
(`AAAA-MM-GG`) sono scritte per esteso; lo zero prende l’articolo «lo»; la fonte
GTFS ha un nome proprio prima della regola generica `dati.toscana.it`, che
l’avrebbe chiamata «servizi per la prima infanzia».

Icone e colori: ogni dossier e ogni scheda dell’indice portano l’icona del tema
del sito (tracciati letti da `themeSvgPaths` in `assets/app-parts/00.txt`, non
duplicati) e la palette DS2 delle pagine tematiche (`--ds-theme-accent`); il
turismo usa il colore di Economia con un’icona propria (ombrellone). Barre,
riquadri e numeri del dossier prendono il colore del tema.

## Workflow superati — primo lotto (1° novembre 2026)

Branch `chore/retire-obsolete-workflows`, su decisione del proprietario (pulizia
caso per caso). Ritirati `invalsi-v138-preview` e `biometria-comune-preview`:
anteprime di rilasci già in produzione, ultimo run il 13/9 fallito. I loro gate
di sorgente (`test_invalsi_v138.py`, `test_biometria_comune_release.py`, offline,
meno di un secondo) passano ora nei quickChecks canonici, quindi la copertura
non cala. Restano attivi, con motivazione: le acquisizioni
`meteo-poc`, `climate-minmax-extend` e `probe-istat-lavoro-istruzione` sono
l'unica via documentata per rigenerare quei dati; lo shadow
`opportunity-radar-daily-v2-shadow` esce con la fase 2 del Radar insieme a
`opportunity-radar-v044-ci`, che ne esegue il test.

## Radar 2.0 — coda interna letta dal qualificatore (2 novembre 2026)

- Origine: audit indipendente del 2 novembre. FUORILUOGO (Fondazione CR Lucca, Comuni richiedenti diretti, scadenza 11/12/2026) era stato trovato ma restava in `reviewQueue` con «Manca una regola documentale v0.2.1»: il qualificatore automatico leggeva solo `discoveryQueue`.
- Ora `opportunity_qualifier.apply` legge anche le schede in `reviewQueue` delle fonti primarie (`review_candidates`), con le stesse regole generali e l'etichetta «Requisiti da confermare»; le schede pubblicate escono dalla coda interna. Escluse le prefetture (`REVIEW_EXCLUDED_SOURCES`), che hanno filtri dedicati.
- Nessun doppione delle schede curate con titolo diverso: se almeno l'80% delle parole significative del titolo in coda compare in un titolo pubblicato della stessa fonte, la scheda è saltata (caso BELLA LÌ).
- Prova sul vivo dalla coda del 2/11: oltre a FUORILUOGO si sblocca «Contributi agli enti locali per lo sviluppo di progettualità sui dati» (Regione Toscana, Comuni toscani, a sportello dal 22/10). Concorsi, selezioni di personale e bandi per imprese restano scartati.
- Due correzioni emerse dalla prova: «beni comuni», «spazi comuni» e simili non valgono come Comuni richiedenti; le sezioni «Varianti/Esecutivi» non sono avvisi.
- SRA31: nessun difetto, la proroga al 13/11 era già nello snapshot del 2/11 ore 07:36; l'audit aveva letto la pagina del 30/10.
- GSE: resta «bloccata e coperta» (firewall sui server della CI); nessuna modifica in questa PR.
- Correzione dopo il primo giro reale (#533): GranFest 2027 era pubblicato come partnership, ma la scheda dice «riservata a soli soggetti privati» (il Comune compariva solo fra i possibili finanziatori). Il bando regionale sui dati era già pubblicato con altro titolo e il controllo dei doppioni lo ha saltato correttamente.

## Radar 2.0 — chi può candidarsi si legge nella voce dei destinatari (2 novembre 2026)

- Decisione del proprietario: la voce dei destinatari del bando è l'unica base per stabilire se il Comune può candidarsi. Niente più ricerca della parola «Comune» in tutta la pagina.
- `find_beneficiaries` legge prima la scheda, poi i documenti: voci «Beneficiari», «Soggetti ammessi/beneficiari/richiedenti…», «Chi può partecipare», «Possono presentare domanda…», «Domanda presentata da», «Requisiti di ammissibilità», «Eligible applicants». Decide la prima voce sui richiedenti; «Destinatari» da solo può indicare il pubblico delle attività (cittadini, scuole) e quindi include ma non esclude.
- Prevalgono sempre «riservata a soli soggetti privati» e l'esclusione espressa degli enti pubblici. Il Comune come finanziatore, patrocinatore o luogo del progetto non è un richiedente. Contano anche «enti pubblici», «soggetti pubblici o privati», «enti di diritto pubblico» e l'etichetta regionale «Destinatari: Enti».
- Nessuna voce trovata: la scheda resta in coda, non si pubblica. La scheda pubblicata cita la voce.
- I topic UE (`strict_municipal`) mantengono le regole dedicate EU_LEAD/EU_PARTNER.
- Seconda decisione del proprietario: resta fuori solo il bando in cui il Comune non c'entra in alcun modo. Se può partecipare in qualsiasi forma (richiedente, partner, consorzio, associazione, collaborazione con accordo) il bando va bene. Nel qualificatore la prima frase della voce decide chi presenta; le frasi successive contano se ammettono il Comune (`LATER_ADMISSION`, `LIST_ITEM_PUBLIC`) o lo fanno collaborare (`MUNICIPAL_AS_COLLABORATOR`, ruolo partner); patrocinio, sostegno, parere o nulla osta del Comune non sono partecipazione (`MUNICIPAL_AS_SUPPORTER`). Le schede curate Pro Loco (Comune partner con accordo formalizzato) e Spreco alimentare (Comune partner operativo) restano quindi valide.
- Prova sulla coda live del 2/11 (282 segnalazioni lette): escono servizio civile regionale (destinatari: giovani 18-29 anni) e una pagina indice «Avvisi pubblici e premi»; entra Sport e Salute «Fabbrica Spazi Civici» come partnership («al partenariato possono aggiungersi anche enti pubblici»). Sui 58 pubblicati nessun cambio.

## Lancio di «Chiedi» e «Dossier» (31 ottobre 2026)

Branch `feature/launch-chiedi-dossier`, su decisione del proprietario: nel menu
principale «Dossier» e «Chiedi» dopo «Comuni» (contratto `HEADER_LINK_LABELS`,
coerenza, fixture e browser test aggiornati; voce attiva calcolata dal percorso);
in home un riquadro dopo i Temi con i link a `/dossier/` e `/chiedi/`. Dossier e
indice senza `noindex` e registrati nella sitemap da `build_dossier_reports.py`;
`/chiedi/` era già indicizzabile. `materialize_opportunity_public_shell.py`
riconosce la voce Opportunità già materializzata anche con le nuove voci. Su
mobile, sotto 440 px, l’header mostra solo il marchio OV senza la scritta
(prima sotto 380 px), così «Opportunità» resta visibile nel menu; fra 701 e
940 px il menu scorre in orizzontale come su mobile (con 8 voci l’header
sforava di ~60 px a 768). `test_site_chrome_browser.py` verifica la scritta
nascosta sotto 440 px invece di misurarne la geometria.

## Radar 2.0 — fonti bloccate ma coperte (31 ottobre 2026)

Branch `fix/radar-gse-blocked-covered`: il GSE blocca la CI con il firewall;
se MASE, ANCI o ANCI Toscana rispondono, il rapporto lo elenca fra le «Fonti
bloccate ma coperte» invece che fra quelle da riparare (`COVERED_WHEN_BLOCKED`
in `opportunity_qualifier.py`). Dettagli in `docs/RADAR_2.md`.

## Radar 2.0 — correzioni del qualificatore (31 ottobre 2026)

Branch `fix/radar-qualifier-eu-topics`: il primo run di produzione del
qualificatore non ha pubblicato nulla. L'anno nel codice di un topic UE non lo
scarta più se la scadenza strutturata è futura; un'autorità pubblica locale nel
consorzio come beneficiaria vale come partecipazione da partner. Dettagli in
`docs/RADAR_2.md`. Fase 2 (pipeline unica) ancora da fare.

## Radar 2.0 — qualificazione automatica (31 ottobre 2026)

Branch `feature/radar-discovery-overhaul`, presa in carico su richiesta del
proprietario dopo l’issue #511 (CERV-DAPHNE aperti a luglio, rilevati a fine
ottobre). Diagnosi e piano in `docs/RADAR_2.md`. Questa fase: qualificazione
automatica delle segnalazioni con etichetta «Requisiti da confermare»
(`opportunity_qualifier.py`), fonte UE dall’interfaccia ufficiale Funding &
Tenders (`opportunity_eu_calls.py`), fonti da riparare, ritardo di rilevazione nel
rapporto e rapporto come commento sulle PR del Radar. Fase 2: pipeline unica al
posto dei sette strati.

## A7.5.6 — riorganizzazione di «Chiedi» (30 ottobre 2026)

Branch `feature/a7-chiedi-reorg`. Su decisione del proprietario `/chiedi/` non
pubblica più le domande guidate del pilota (offerta educativa, percorsi
Massarosa): la pagina è hero, esploratore e rimando a `/dossier/`.
`build_a7_public_page.py` genera la pagina senza rilascio del pilota;
`validate_public_site.py` richiede esploratore e link ai dossier; ritirati
`a7_public_release.py`, `a7_education_editorial.py`,
`test_a7_education_editorial.py` e `verify_public_page`. Il pilota resta
verificato come esperimento. Dopo la revisione dell’anteprima resta il lancio.

## A7.5.5 — riuso dei risultati di «Chiedi» (30 ottobre 2026)

Branch `feature/a7-reuse-export`. Ogni risultato dell’esploratore offre: «Copia
il link» (indicatore, dettaglio, domanda, Comune e riferimento nel frammento
`#esplora&…`, letto una sola volta e poi rimosso dall’indirizzo), «Scarica i dati
(CSV)» con i valori esatti delle risposte A6 (separatore `;`, virgola decimale) e
la riga del risultato nativo, «Stampa o salva in PDF» con una copia del solo
risultato. Nessun nuovo calcolo nel browser. Restano A7.5.6 (riorganizzazione
della pagina) e il lancio di «Chiedi» e «Dossier» in navigazione.

## Dossier — pagina indice (29 ottobre 2026)

`dist/dossier/index.html`: una scheda per dossier con tema, presentazione, primo
dato della sintesi, link a pagina, PDF e CSV; il percorso di ogni dossier porta
all’indice. Tutte le pagine restano `noindex` e fuori da menu e sitemap: il
lancio (menu, home, indicizzazione) insieme a «Chiedi» richiede l’approvazione
del proprietario.

## Dossier come relazione — «Crescere in Versilia» (29 ottobre 2026)

Quinto dossier `dist/dossier/scuola/`: posti nei servizi per la prima infanzia,
tempo pieno e alunni per classe, età degli edifici e mense, INVALSI di quinta
primaria (copertura parziale dichiarata: Stazzema non pubblicato), adulti con
almeno il diploma, spesa comunale per l’istruzione. Il generatore accetta misure
a copertura parziale (`allowPartial`), con nota nel grafico e frase per Comune.
Restano la pagina indice `/dossier/` e il lancio.

## Dossier come relazione — «Invecchiare in Versilia» (29 ottobre 2026)

Quarto dossier `dist/dossier/anziani/`: indice di vecchiaia e sua variazione,
anziani per 100 persone in età da lavoro, grandi anziani (85+), saldo naturale e
variazione della popolazione, speranza di vita (ARS), assistenza domiciliare e
farmacie, spesa sociale dei Comuni. Costruito sopra il ramo del turismo (#501).

## Dossier come relazione — «La Versilia dei turisti» (29 ottobre 2026)

Terzo dossier `dist/dossier/turismo/`: presenze e intensità turistica,
variazione delle presenze fra il primo e l’ultimo anno disponibili (una
`relative_change` A6 per Comune), permanenza e turisti residenti all’estero,
stagionalità, posti letto e strutture, spesa comunale per il turismo. Il
generatore aggiunge le misure di variazione per Comune e i nomi pubblici di
Regione Toscana e OpenBDAP; il gate abbina ogni grafico alla sua misura.

## Dossier come relazione — «Lavorare in Versilia» (28 ottobre 2026)

Formato approvato dal proprietario con la #495 (casa). Secondo dossier
`dist/dossier/lavoro/`: occupazione e disoccupazione 25-64 anni, giovani e donne,
addetti e dimensione delle imprese, pendolari 2021, retribuzioni e valore
aggiunto, redditi da lavoro e pensioni. Il generatore ora gestisce valori negativi
(saldo pendolare), nomi delle fonti per tipo di rilevazione e articoli italiani
davanti alle cifre. Chiuse su decisione del proprietario le PR superate #494, #443,
#338 e #117. Pagine ancora `noindex` e fuori dal menu; manca una pagina indice
`/dossier/` prima del lancio.

## Dossier come relazione — prototipo «Abitare in Versilia» (27 ottobre 2026)

Il proprietario ha respinto i dossier come elenco di evidenze (#494, in pausa):
un dossier deve dare valore al dato, in forma di relazione divulgativa
(riferimenti Openpolis, ONS, Dove vanno i nostri soldi), senza rimandi a
GitHub né JSON scaricabili. Scelte: tema «Casa e affitti», punto di vista
«Versilia + scegli il tuo Comune», tono divulgativo. Branch
`feature/dossier-report-casa`: `scripts/build_dossier_reports.py` genera
`dist/dossier/casa/` (sintesi, sei capitoli con domanda, grafici, «Perché
conta», versione per Comune, «Cosa non sappiamo», fonti e note), un PDF della
versione Versilia e un CSV per Excel. Ogni cifra viene da una risposta calcolata
dal motore A6; le frasi sono modelli fissi senza cause. Pagina `noindex` e fuori
dalla navigazione fino all’approvazione. Gate `test_dossier_reports.py`. Prossimo
passo: revisione del proprietario, poi estensione agli altri temi.

## A7 — perimetro della prima versione e valori fuori scala (26 ottobre 2026)

Decisione del proprietario: la prima versione guidata di «Chiedi» comprende le
domande su una misura, il riuso delle analisi (CSV/PDF) e il consolidamento; gli
incroci (A7.5.4) sono rinviati. Il lancio in navigazione avviene solo a
perimetro completo. Branch `feature/a7-outlier-values`, base main #489: espone
l’operazione A6 `anomaly` come «Valori fuori scala fra i sette Comuni»
(profilo `outliers`, regola di Tukey, interfaccia v8). 515 viste ammesse, 503
calcolate. Metodo `A7_OUTLIER_VALUES.md`. Con questo incremento tutte le
operazioni su una misura ammesse da A6 sono presentate, salvo 9 viste con
riferimento «Versilia», escluse per scelta. Restano A7.5.5 riuso e A7.5.6
consolidamento.

## A7.5.4 — perimetro degli incroci misurato e rivisto (26 ottobre 2026)

Branch `feature/a7-association-perimeter`, base main #488. Delle 202
associazioni fra le domande verificate A6, 6 sono calcolate e 196 rifiutate
(175 per coppia non rivista congiuntamente). Il costo non è il vincolo: 32
componenti aggiungono +0,10% di gzip al runtime pubblico completo. Decisione del
proprietario: perimetro = le 6 associazioni calcolabili, con motivi in italiano
come nuove richieste esatte dai risultati invariati. Piano
`ci/a7-association-perimeter.json`, gate `test_a7_association_perimeter.py` nei
controlli sul catalogo effettivo, metodo `A7_ASSOCIATION_PERIMETER.md`.
Nessun rollout: il divieto `public=True, associations=True` resta invariato.
Prossimo passo, da approvare: rollout pubblico del solo piano rivisto.

## Main verificata il 24 ottobre 2026 — #476 integrata e pubblicata

Merge del proprietario `d5c8fc2870869a23b3fe0640428e682931503655`, albero
`4c1c060d5328b5b17ebf1164bd56f7ce12582473`, identico alla head #476
`cb5af9084f9435f695d96be4bf308c571f552d52`. Nessun merge/deploy dell’assistente.
Pubblicazione: Pages push `40092635164` (#4238) SUCCESS, reporter live
`40094663950` SUCCESS. Questa verifica legge soltanto gli esiti pubblici dei run:
log, job Quick→Full della PR e A3 non sono stati riletti in questa sessione e
non vengono attestati qui. L’anteprima degli incroci resta opt-in e isolata.

Prossimo incremento A7.5.4: misura e revisione del perimetro preparato degli
incroci prima di qualunque rollout pubblico. La misura richiede la build
pubblica completa (`public_dist_required`) e quindi Chromium: va eseguita con
Quick/Full locali ordinari, non stimata. Restano invariati i divieti
`public=True, associations=True`, whitelist di domande e coppie scelte dal
coefficiente.

## Main precedente — #474 integrata e pubblicata

Merge del proprietario `c5386a38f4a5c490b0e10e0bfa1ca50d20c77a1c`, albero
`7a2afdac9b425cf6b52686325a3a226ae1510a1b`, identico alla head #474
`7c766b417215da9a41deb6aa157e12ffbe8425be`. Nessun merge/deploy dell’assistente.
CI Quick→Full effettivo nello stesso run `40032825527`, job `120685009917`
e `120698490944`, SUCCESS; A3 `40032825514`, job `120685007265`, SUCCESS.
Checkout effettivo `6d24726c` con il medesimo albero. Quick e Full locali
ordinari eseguiti PASS; il Full termina il 23 ottobre alle 23:34 UTC.
La conservazione del suo log è incompleta: ricevuta e rapporti disponibili,
quattro log completi su cinque. Non è un’attestazione archivistica completa;
limite e tentativi distinti nella #474, senza trasferimento di verdi.
Evidenze #474 `A7_EXPLICIT_ASSOCIATIONS_e6d52b0_evidenze.zip`, SHA256
`958c9cfeb9f8e706b92db512c7b80eb39cf39aceed345e99230ce64cdb2324c9`.

Pubblicazione verificata separatamente: Pages push `40070233147`, build
`120801890630` e deploy `120806424596` SUCCESS. Reporter `40071753266`, job
`120806501424` SUCCESS; checkout effettivo del merge nei log build/live.
Integrità Chiedi asset/hash, `ov-public-routes` e `ov-pages-live` PASS;
log live SHA256 `b9e998ad7e2d6a69e02c03cb5dbca3e34ed5044b2a65d537ce8b0200b7e26cec`.
Quick/Full skipped del push non sono nuovi gate. Il reporter è un campione
live di disponibilità/integrità, non certifica tutte le richieste numeriche.

A6 DONE: 225/225 adapter, 3.727 casi indipendenti, 35 letture e due riepiloghi,
Atlante 20.325 unità locali native, 40 golden e Camaiore congelata. A7
IN_PROGRESS. La #473 espone la tendenza nativa; la #474 integra il trasporto
opzionale dei piani di associazione, senza abilitarli nella build pubblica.
Ultima misura approvata dei profili pubblici: 50.523 richieste,
28.422 computed / 22.101 rifiuti, 127.146.205 byte gzip. Misura di trasporto,
non nuovi casi numerici indipendenti. Nessuna promozione in navigazione.

## Incremento integrato con la #476 — anteprima degli incroci guidati

Branch `feature/a7-guided-pair-selection`, base main #474. A7.5.4 resta aperta.
`build_a7_explorer_preview.py --associations` aggiunge nella stessa pagina due
variabili, asse, metodo, motivo/copertura, risultato e coppie originali A6.
Selezioni derivate dal piano ancorato, nomi/unità dal catalogo canonico:
nessuna whitelist di domande o coppia scelta dal coefficiente. Il grafico
proietta soltanto le coppie native; tabelle e fonti conservano periodi e unità.
Nessun coefficiente sostitutivo nei rifiuti, consenso esplicito e revoca dei
risultati superati durante il fetch. Metodo `A7_GUIDED_ASSOCIATION_PREVIEW.md`.

È un’opzione isolata: `public=True, associations=True` è vietato. Default,
materializzatore pubblico e interfaccia v6 restano invariati; soltanto questa
anteprima usa v7 e i due nuovi asset. Prima del rollout restano misura e
revisione del perimetro preparato. Non è interrogabilità universale né un
ampliamento automatico del runtime. Il motivo non viene riscritto: una modifica
richiede un’altra richiesta esatta e la sua materializzazione originale A6.

Il gate di trasporto esistente verifica anche la UI sulla shell canonica,
1440/390/320 px, parità nativa, selettori invertiti, rifiuto temporale A6,
testo ostile, consenso, cache, guasti/ripresa e selezione superata. Gli otto
casi originali del lettore conservano il proprio budget; tredici casi UI in
runtime separato, comprese omissioni di asse/metodo in gruppi sparsi e
allineamento delle coppie agli estremi etichettati delle scale; grafico
leggibile su colonne strette con scorrimento da tastiera e caratteri effettivi
controllati dopo la scala SVG. La prova preliminare del componente non certifica la pagina
completa. Preview reale, Quick/Full locali ordinari e CI Quick→Full/A3 richiesti
sul nuovo candidato; nessun verde della #474 trasferito. Evidenze nella PR.

Restano incroci pubblici, perimetro generale, riuso/CSV/PDF e consolidamento.
Dossier e Radar separati; nessuna acquisizione, modifica di adapter/dati/golden,
modello esterno, backend o costo ricorrente. Merge e deploy restano del proprietario.
