# A6 — Finanziamenti e progetti PNRR

Due carrier, `pnrrFunding` e `pnrrConcluded`, sulla fotografia regionale del **19 novembre 2026** (decisione di Ema, 29/11/2026; prima 25 settembre 2026). `2026` è soltanto un alias di quella data: importi cumulati censiti, non flussi annuali. Valori ricalcolati da `scripts/pnrr_toscana_benchmark.py` sul CSV ufficiale; i 22 interventi fisici hanno le stesse fasi del 25 settembre.

## Perimetro e attribuzione

Snapshot versionato `data/source-snapshots/pnrr-toscana-2026-11-19.json`: 101 record selezionati, ID progetto globalmente unici; area PNRR o PNRR-PNC, PNC puro escluso, forma giuridica Comune. L'attribuzione segue **soggetto_attuatore**, non `codistat` o ubicazione. Sei progetti del Comune di Viareggio hanno localizzazione Camaiore; un progetto del Comune di Stazzema ha localizzazione Sarteano. Il portafoglio non misura tutti i progetti ubicati nel territorio, né tutti gli attuatori pubblici/privati.

Il replay riguarda i 101 record normalizzati congelati. Il CSV originario di 45.762 righe non è congelato integralmente: il relativo SHA documentale è riportato, senza dichiarare un replay originale o una nuova verifica live. Hash dei byte, fingerprint dell'intero oggetto e delle definizioni pubbliche sono verificati anche dopo cache. Il blocco `perTown` riepiloga i valori calcolati dal generatore: è fingerprintato, ma i valori correnti si ricalcolano dai record.

## Viste e rapporti

| Carrier | Dimensione | Unità / significato |
|---|---|---|
| pnrrFunding | total | euro PNRR censiti / residenti |
| pnrrFunding | nativeRatio | stesso valore con componenti e pooling delle somme |
| pnrrFunding | fundingEuro | somma `importo_finanziato_pnrr`, euro nominali |
| pnrrConcluded | total | progetti macrofase ReGiS 5 / progetti selezionati × 100 |
| pnrrConcluded | nativeRatio | stesso valore con conteggi e pooling delle somme |
| pnrrConcluded | concludedProjects | conteggio progetti macrofase ReGiS 5 |
| pnrrConcluded | selectedProjects | conteggio progetti nel portafoglio |

Tutte le viste ammettono consultazione, confronto e rango descrittivo sui sette Comuni. Non sostituiscono valori numerici con formattazioni UI arrotondate. Le somme degli importi sono calcolate in Decimal al centesimo. I residenti sono il carrier Istat POSAS **1 gennaio 2026**, con fingerprint separato e date distinte: denominatore pubblico verificato, nessun nuovo replay dei file POSAS originari in questo adapter.

Pooling solo `nativeRatio`, entro la stessa fotografia: euro / residenti oppure progetti in macrofase 5 / progetti selezionati. 36.683.107,64 € / 158.520 residenti = 231,40996492556144 €/residente; 81 / 101 × 100 = 80,19801980198021%. La media semplice dei tassi comunali non è il valore Versilia. ID globalmente unici e assegnazione esclusiva all'attuatore attestano l'additività, non il campo geografico di localizzazione.

## Stato e limiti

La definizione usa esclusivamente `fase_avanzamento_da_regis == '5. conclusione'`. Al 19 novembre `fase_avanzamento_da_monitoraggio_progetti` dà gli stessi conteggi per i sette Comuni (al 25 settembre Viareggio aveva 18 contro 19). Quattro progetti in macrofase 5 riportano `COLLAUDO avviata`. Macrofase, collaudo, chiusura effettiva e apertura di un servizio restano distinti. Finanziamento censito non è erogazione, pagamento, spesa sostenuta, costo totale o cofinanziamento.

Nessuna storia del portafoglio omogenea congelata: serie, variazioni, trend e differenze temporali rifiutati. Il confronto Toscana (stesso CSV, tutti i 273 Comuni toscani come soggetti attuatori: 351,84 €/residente, 80,81% conclusi; Italia non disponibile) è pubblicato in `meta.benchmark` da `pnrr-toscana-benchmark-2026-11-19.json`, ma `benchmark_gap` resta rifiutato in Chiedi. Anomalie e associazioni con altri carrier non revisionati rifiutati. Il riferimento Versilia è verificato come aggregato nativo; l'operazione `benchmark_gap` resta fuori dal lotto. Nessuna lettura di efficienza, efficacia o priorità inferita dai ranghi.

## Verifiche

Ancore indipendenti in centesimi, conteggi e residenti per sette Comuni; 49 osservazioni, 28 componenti, quattro aggregazioni (tutti / Camaiore e Massarosa, due carrier). Replay separato dei 101 record, casi di localizzazione diversa, divergenza delle fasi, collaudi avviati, puntatori ai record/catalogo e attacchi a byte, cache, hash, identità, definizioni, importi, fasi, residenti e riepiloghi. 134 domande aggiunte preservando integralmente le 3.188 precedenti. Report derivati in `reports/a6-pnrr/`; prestazioni descrittive, senza soglie portabili. Quick locale completo prima della pubblicazione; Full completo locale e CI Quick→Full/A3 sullo stesso albero prima della prontezza al merge del proprietario.
