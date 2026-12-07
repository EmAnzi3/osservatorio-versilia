#!/usr/bin/env python3
"""Estende le evidenze A3.2 della tranche audit-15 senza duplicare il catalogo pubblico."""
from __future__ import annotations

import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "scripts" / "apply_enrichment_evidence_audit14.py"

ns = runpy.run_path(str(BASE))
AVAILABLE = ns["AVAILABLE"]
UNAVAILABLE = ns["UNAVAILABLE"]
NOT_APPLICABLE = ns["NOT_APPLICABLE"]
EVIDENCE = ns["EVIDENCE"]
METRIC_EVIDENCE = ns["METRIC_EVIDENCE"]


def _annotation(state: str, evidence: str, source_reference: str = "") -> dict:
    item = {"state": state, "evidence": evidence}
    if source_reference:
        item["sourceReference"] = source_reference
    return item


def _add_profile(profile_id: str, dimension: str, state: str, evidence: str, reference: str) -> None:
    dimensions = EVIDENCE.setdefault(profile_id, {})
    if dimension in dimensions:
        raise RuntimeError(f"A3.2 audit-15: dimensione già definita: {profile_id}/{dimension}")
    dimensions[dimension] = _annotation(state, evidence, reference)


def _add_metric(metric_id: str, dimension: str, state: str, evidence: str, reference: str = "") -> None:
    dimensions = METRIC_EVIDENCE.setdefault(metric_id, {})
    if dimension in dimensions:
        raise RuntimeError(f"A3.2 audit-15: override già definito: {metric_id}/{dimension}")
    dimensions[dimension] = _annotation(state, evidence, reference)


def _revise_metric(metric_id: str, dimension: str, state: str, evidence: str, reference: str) -> None:
    """Rivede una voce «disponibile» dopo la verifica alla fonte: ammessa solo da AVAILABLE a uno stato
    di chiusura, con nuova evidenza e riferimento; l'evidenza precedente resta registrata."""
    current = METRIC_EVIDENCE.get(metric_id, {}).get(dimension)
    if current is None or current.get("state") != AVAILABLE or state not in (UNAVAILABLE, NOT_APPLICABLE) or not reference:
        raise RuntimeError(f"A3.2 audit-15: revisione non ammessa: {metric_id}/{dimension} ({(current or {}).get('state')} → {state})")
    revised = _annotation(state, evidence, reference)
    revised["previousEvidence"] = current.get("evidence", "")
    METRIC_EVIDENCE[metric_id][dimension] = revised


# MIMIT — prezzi carburanti.
# Il Ministero pubblica il dataset quotidiano e un archivio storico trimestrale
# dei prezzi dalle estrazioni 2015 in avanti; l'anagrafica degli impianti contiene
# gli elementi territoriali necessari alle aggregazioni. Il prezzo e' gia' una
# misura unitaria euro/litro o euro/kg, non un conteggio da normalizzare.
MIMIT_FUEL_REF = "https://www.mimit.gov.it/it/open-data/elenco-dataset/carburanti-prezzi-praticati-e-anagrafica-degli-impianti"
MIMIT_FUEL_ARCHIVE_REF = "https://www.mimit.gov.it/it/open-data/elenco-dataset/carburanti-archivio-prezzi"
_add_profile(
    "mimit-fuel-daily",
    "serie_storica",
    AVAILABLE,
    "Il MIMIT pubblica un archivio storico dei prezzi praticati, organizzato per trimestre, con estrazioni disponibili dal 2015; una serie temporale omogenea puo' quindi essere ricostruita dalla fonte ufficiale.",
    MIMIT_FUEL_ARCHIVE_REF,
)
_add_profile(
    "mimit-fuel-daily",
    "dettaglio_territoriale",
    AVAILABLE,
    "Il dataset ufficiale abbina i prezzi all'anagrafica degli impianti; l'anagrafica contiene localizzazione e identificativo dell'impianto, consentendo aggregazioni territoriali piu' fini del Comune.",
    MIMIT_FUEL_REF,
)
_add_profile(
    "mimit-fuel-daily",
    "benchmark_toscana_italia",
    AVAILABLE,
    "Il dataset MIMIT copre gli impianti sul territorio nazionale; i prezzi possono quindi essere aggregati in modo coerente per Toscana e Italia.",
    MIMIT_FUEL_REF,
)
for dimension, evidence in (
    ("sesso", "La metrica descrive prezzi praticati da impianti di distribuzione; il sesso delle persone non e' una dimensione semantica del prezzo."),
    ("eta", "La metrica descrive prezzi praticati da impianti di distribuzione; l'eta' delle persone non e' una dimensione semantica del prezzo."),
    ("assoluto_normalizzato", "Il prezzo e' gia' una misura unitaria espressa in euro per litro o euro per kg; non esiste una coppia assoluto/normalizzato semanticamente equivalente della stessa metrica."),
    ("numeratore_denominatore", "Il prezzo unitario pubblicato e' una misura osservata e non un rapporto statistico ricostruito da numeratore e denominatore territoriali."),
):
    _add_metric("fuelPrices", dimension, NOT_APPLICABLE, evidence)


# Istat — principali statistiche geografiche sui Comuni.
# Superficie e quota altimetrica sono caratteristiche fisiche; la densita'
# pubblicata da OV deriva invece da popolazione/superficie e la pagina geografica
# Istat non offre disaggregazioni della densita' per sesso o classe di eta'.
ISTAT_GEO_REF = "https://www.istat.it/classificazione/principali-statistiche-geografiche-sui-comuni/"
_add_metric(
    "municipalSurface",
    "assoluto_normalizzato",
    NOT_APPLICABLE,
    "La superficie comunale e' una misura fisica in kmq; non ha una coppia assoluto/normalizzato della stessa grandezza geografica.",
)
for dimension, evidence in (
    ("sesso", "La fonte geografica Istat pubblica superficie e classificazioni territoriali, non una densita' comunale disaggregata per sesso."),
    ("eta", "La fonte geografica Istat pubblica superficie e classificazioni territoriali, non una densita' comunale disaggregata per classi di eta'."),
):
    _add_metric("populationDensity", dimension, UNAVAILABLE, evidence, ISTAT_GEO_REF)
_add_metric(
    "populationDensity",
    "assoluto_normalizzato",
    NOT_APPLICABLE,
    "La densita' e' gia' una misura normalizzata per superficie; l'assoluto corrispondente e' la popolazione, che appartiene a una fonte demografica distinta e non alla stessa metrica geografica.",
)
_add_metric(
    "altitudeProfile",
    "serie_storica",
    NOT_APPLICABLE,
    "Il profilo altimetrico comunale descrive una caratteristica fisica del territorio e non un fenomeno osservato periodicamente nel tempo.",
)
_add_metric(
    "altitudeProfile",
    "assoluto_normalizzato",
    NOT_APPLICABLE,
    "Quota minima, media e massima sono misure fisiche in metri; non esiste una coppia assoluto/normalizzato semanticamente equivalente.",
)


# Istat — geografie funzionali e classificazioni territoriali.
# Le classificazioni sono diffuse a livello comunale e hanno edizioni storiche
# confrontabili (es. SLL dal 1981, FUA/DEGURBA 2011-2021). La linea costiera e le
# classi di comune costiero sono anch'esse territorialmente dettagliate.
ISTAT_FUNCTIONAL_REF = "https://www.istat.it/comunicato-stampa/geografie-funzionali-per-lanalisi-territoriale/"
ISTAT_SLL_REF = "https://www.istat.it/comunicato-stampa/la-nuova-geografia-dei-sistemi-locali-del-lavoro-anno-2021/"
ISTAT_COAST_REF = ISTAT_GEO_REF
_add_metric(
    "territorialClassification",
    "serie_storica",
    AVAILABLE,
    "Istat documenta l'evoluzione dei Sistemi locali del lavoro dal 1981 e diffonde aggiornamenti delle geografie funzionali e del grado di urbanizzazione; il confronto tra edizioni ufficiali e' quindi disponibile.",
    ISTAT_SLL_REF,
)
_add_metric(
    "territorialClassification",
    "dettaglio_territoriale",
    AVAILABLE,
    "Le geografie funzionali sono diffuse con tavole e file geografici basati sulla geografia comunale e assegnano le classificazioni ai singoli Comuni.",
    ISTAT_FUNCTIONAL_REF,
)
_add_metric(
    "territorialClassification",
    "assoluto_normalizzato",
    NOT_APPLICABLE,
    "La metrica e' una classificazione categoriale del territorio e non una misura quantitativa con forma assoluta e normalizzata.",
)
_add_metric(
    "statisticalCoastlineLength",
    "dettaglio_territoriale",
    AVAILABLE,
    "Istat pubblica le principali statistiche geografiche e la classificazione dei Comuni costieri a livello comunale, consentendo dettaglio territoriale coerente.",
    ISTAT_COAST_REF,
)
_add_metric(
    "statisticalCoastlineLength",
    "assoluto_normalizzato",
    UNAVAILABLE,
    "La fonte Istat pubblica la lunghezza/statistica territoriale e le classificazioni costiere, ma non una misura normalizzata equivalente della lunghezza di costa per popolazione o superficie.",
    ISTAT_COAST_REF,
)
_add_metric(
    "statisticalCoastlineLength",
    "categorie_specifiche",
    AVAILABLE,
    "Le statistiche geografiche Istat distinguono i Comuni e le zone costiere attraverso classificazioni territoriali ufficiali, utilizzabili come categorie specifiche della lettura costiera.",
    ISTAT_COAST_REF,
)
# La serie storica della lunghezza statistica della costa resta aperta: le
# edizioni delle classificazioni non dimostrano una serie omogenea della misura.


# Regione Toscana — Piani delle Attivita' di Bonifica.
# La Giunta approva i PAB annualmente; gli allegati ufficiali forniscono numero e
# valore programmato degli interventi. Non esiste nella fonte una normalizzazione
# territoriale omogenea, ne' una frequenza infra-annuale della stessa grandezza.
PAB_REF = "https://www.regione.toscana.it/-/manutenzione-del-reticolo-idrografico-piani-delle-attivit%C3%A0-dei-consorzi-di-bonifica"
_add_profile(
    "regione-toscana-pab-annual",
    "serie_storica",
    AVAILABLE,
    "I Piani delle Attivita' di Bonifica sono approvati annualmente dalla Giunta regionale; le diverse annualita' ufficiali consentono di ricostruire una serie dei valori programmati.",
    PAB_REF,
)
_add_profile(
    "regione-toscana-pab-annual",
    "assoluto_normalizzato",
    UNAVAILABLE,
    "Gli allegati PAB pubblicano interventi e importi programmati ma non una misura normalizzata equivalente per abitante, superficie o lunghezza del reticolo.",
    PAB_REF,
)
_add_profile(
    "regione-toscana-pab-annual",
    "frequenza_infra_annuale",
    UNAVAILABLE,
    "Il PAB e' approvato su base annuale; la fonte non pubblica osservazioni mensili, trimestrali o semestrali omogenee del numero o valore programmato.",
    PAB_REF,
)


# Regione Toscana — GTFS del trasporto pubblico programmato.
# Il dataset e' aggiornato continuativamente ma rappresenta il servizio corrente:
# non espone una serie storica ufficiale degli snapshot. Per le metriche OV per
# 1.000 abitanti, il feed fornisce il numeratore ma non il denominatore demografico.
GTFS_REF = "https://dati.toscana.it/dataset/rt-oraritb"
_add_profile(
    "regione-toscana-gtfs-scheduled",
    "serie_storica",
    UNAVAILABLE,
    "Il dataset GTFS ufficiale e' in continuo aggiornamento e pubblica corse, fermate, calendari e orari del servizio programmato corrente; non espone un archivio storico omogeneo degli snapshot del feed.",
    GTFS_REF,
)
for metric_id in ("scheduledTplTripsPer1000", "activeTplAccessPoints"):
    _add_metric(
        metric_id,
        "numeratore_denominatore",
        UNAVAILABLE,
        "Il GTFS fornisce il numeratore operativo (corse o punti di accesso), ma non la popolazione residente usata da OV come denominatore della normalizzazione per 1.000 abitanti.",
        GTFS_REF,
    )


# Ministero del Lavoro — RUNTS.
# Il registro nazionale permette ricerca per Comune e sezione e pubblica liste
# datate degli enti iscritti/cancellati. E' un registro corrente, senza archivio
# storico ufficiale equivalente; non pubblica normalizzazioni per popolazione.
RUNTS_REF = "https://servizi.lavoro.gov.it/runts/it-it/Ricerca-enti"
RUNTS_LIST_REF = "https://servizi.lavoro.gov.it/runts/it-it/Lista-enti"
_add_profile(
    "runts-continuous",
    "serie_storica",
    UNAVAILABLE,
    "Il RUNTS pubblica lo stato corrente del registro e liste datate degli enti, ma non un archivio storico omogeneo degli snapshot del registro da cui ricostruire una serie temporale ufficiale.",
    RUNTS_LIST_REF,
)
_add_profile(
    "runts-continuous",
    "dettaglio_territoriale",
    AVAILABLE,
    "La ricerca pubblica RUNTS consente di filtrare gli enti per Comune e di consultare la sezione/tipologia dell'ente.",
    RUNTS_REF,
)
_add_profile(
    "runts-continuous",
    "benchmark_toscana_italia",
    AVAILABLE,
    "Il RUNTS e' un registro nazionale; le liste ufficiali degli enti consentono aggregazioni coerenti per Toscana e Italia.",
    RUNTS_LIST_REF,
)
_add_profile(
    "runts-continuous",
    "assoluto_normalizzato",
    UNAVAILABLE,
    "Il registro pubblica enti e relative informazioni amministrative ma non una misura normalizzata equivalente del numero di enti per popolazione o altra base territoriale.",
    RUNTS_REF,
)
_add_profile(
    "runts-continuous",
    "frequenza_infra_annuale",
    AVAILABLE,
    "Le liste pubbliche RUNTS sono aggiornate e datate nel corso dell'anno; il registro e' operativo continuativamente, quindi la dimensione infra-annuale e' disponibile alla fonte.",
    RUNTS_LIST_REF,
)
for dimension, evidence in (
    ("sesso", "La metrica conta enti del Terzo settore iscritti al registro; il sesso delle persone non e' una dimensione semantica del conteggio di enti."),
    ("eta", "La metrica conta enti del Terzo settore iscritti al registro; l'eta' delle persone non e' una dimensione semantica del conteggio di enti."),
    ("numeratore_denominatore", "La metrica e' un conteggio di enti iscritti e non e' definita come rapporto, quota o tasso."),
):
    _add_metric("thirdSector", dimension, NOT_APPLICABLE, evidence)


# MIM — Anagrafe dell'Edilizia Scolastica (verifica del 26/11/2026, PR #666 chiusa).
# I file 2020/21–2024/25 esistono con lo stesso tracciato, ma dal 2021/22 al 2024/25
# riportano gli stessi edifici e le stesse risposte nei 7 Comuni per tutti e cinque i
# dataset; l'unica variazione 2020/21→2021/22 deriva dalla compilazione dei campi.
# Una serie pubblicata suggerirebbe cambiamenti inesistenti: storico non disponibile.
MIM_BUILDINGS_REF = "https://dati.istruzione.it/opendata/opendata/catalogo/elements1/leaf/?datasetId=DS0171EDICONSICUREZZASTA2021"
for metric_id in (
    "schoolBuildingSafetyDocs",
    "schoolBuildingAccessibility",
    "schoolBuildingFacilities",
    "schoolBuildingAge",
    "schoolBuildingTransport",
):
    _add_metric(metric_id, "serie_storica", UNAVAILABLE,
                "Il MIM pubblica l'anagrafe dell'edilizia per gli anni scolastici dal 2020/21, ma dal 2021/22 al 2024/25 i file riportano "
                "gli stessi edifici e le stesse risposte nei sette Comuni; la sola differenza con il 2020/21 dipende dalla compilazione dei campi. "
                "Non esiste quindi una serie che descriva cambiamenti reali.", MIM_BUILDINGS_REF)

# Istat — Capacità degli esercizi ricettivi (verifica del 27/11/2026). Dal 2025 la rilevazione
# diffonde regolarmente anche gli «altri alloggi privati» (circolare Istat 2025, categoria C.2):
# a Massarosa i posti letto passano da 868 (2024) a 2.734 (2025), gli esercizi da 52 a 364.
# La serie 2002–2024 non è omogenea con il valore pubblicato 2025.
ISTAT_CAPACITY_REF = "https://www.istat.it/fascicoloSidi/2012/Circolare_Capacit%C3%A0%20degli%20esercizi%20ricettivi_2025.pdf"
for metric_id in ("tourismBeds", "tourismBedsPer1000", "tourismStructuresPer1000"):
    # tourismBeds ha già un'evidenza di metrica «disponibile» (si rivede); le densità sono classificate dal profilo (override nuovo)
    (_revise_metric if "serie_storica" in METRIC_EVIDENCE.get(metric_id, {}) else _add_metric)(metric_id, "serie_storica", UNAVAILABLE,
                "Dal 2025 Istat include nella diffusione regolare gli «altri alloggi privati» (categoria C.2): posti letto ed esercizi "
                "comunali cambiano di perimetro (Massarosa: 868 posti letto nel 2024, 2.734 nel 2025). Gli anni 2002–2024 non sono "
                "confrontabili con il valore pubblicato e la serie omogenea parte dal 2025.", ISTAT_CAPACITY_REF)

# AGCOM — famiglie raggiunte e non raggiunte da FTTH (verifica del 28/11/2026, lotto 4). Le edizioni trimestrali
# confrontabili (stessa base di famiglie residenti, marzo–ottobre 2026) non riportano mai `famiglie_ftth` per
# Forte dei Marmi: una serie comunale 7/7 dei conteggi non esiste alla fonte. Le coperture percentuali hanno la serie.
AGCOM_REPORT_REF = "https://geo.agcom.it/reportistica/report.js"
for metric_id in ("ftthReachedHouseholds", "ftthUnreachedHouseholds"):
    (_revise_metric if "serie_storica" in METRIC_EVIDENCE.get(metric_id, {}) else _add_metric)(metric_id, "serie_storica", UNAVAILABLE,
                "Nelle edizioni trimestrali AGCOM confrontabili (stessa base di famiglie residenti, da marzo 2026) il CSV comunale "
                "non riporta le famiglie raggiunte da FTTH per Forte dei Marmi in nessuna edizione; una serie comunale completa dei "
                "conteggi non esiste alla fonte. Le coperture percentuali DESI ed entro 20 m hanno la serie.", AGCOM_REPORT_REF)

# Confronto Toscana/Italia dei conteggi di famiglie raggiunte/non raggiunte (decisione di Ema, 28/11/2026): un numero
# assoluto di famiglie dipende solo dalla dimensione del territorio; la lettura confrontabile è la copertura percentuale,
# già confrontata con Toscana e Italia in `ftthCoverageDesi` e `ftthCoverage20m`.
for metric_id in ("ftthReachedHouseholds", "ftthUnreachedHouseholds"):
    (_revise_metric if "benchmark_toscana_italia" in METRIC_EVIDENCE.get(metric_id, {}) else _add_metric)(metric_id, "benchmark_toscana_italia", NOT_APPLICABLE,
                "Il valore è un conteggio assoluto di famiglie: un confronto con il totale toscano o italiano misurerebbe solo la diversa "
                "dimensione dei territori. La lettura confrontabile è la quota di famiglie raggiunte, pubblicata con il confronto "
                "Toscana/Italia negli indicatori di copertura FTTH DESI ed entro 20 m.", AGCOM_REPORT_REF)

# Occupati che lavorano fuori dal Comune, confronto Toscana/Italia (decisione di Ema, 28/11/2026: classificare). Letto tutto
# il file Istat DCSS_ISTR_LAV_PEN_2 (17.683.842 righe): gli spostamenti giornalieri (RP_COM_DAY) esistono solo per il
# 2018 e il 2019. Il 2021 pubblicato non torna né da quel file (Massarosa 2019: 5.453 / 7.733 = 70,5% per lavoro) né dalla
# matrice di pendolarismo 2021 (uscite / (interni + uscite) = 71,4% contro 62,9%). Senza la regola dei valori comunali
# un confronto omogeneo non si può costruire; uno del 2018/2019 o dalla matrice non sarebbe equivalente.
COMMUTING_FILE_REF = ("https://esploradati.istat.it/databrowser/DWL/PERMPOP/MUN/DCSS_ISTR_LAV_PEN_2%20-%20Istruzione%2C%20lavoro"
                      "%20e%20spostamenti%20per%20studio%20o%20lavoro%20-%20intero%20ds.csv.zip")
(_revise_metric if "benchmark_toscana_italia" in METRIC_EVIDENCE.get("outsideMunicipality", {}) else _add_metric)(
    "outsideMunicipality", "benchmark_toscana_italia", UNAVAILABLE,
    "Il file censuario Istat completo (17.683.842 righe) pubblica gli spostamenti giornalieri per Comune, Toscana e Italia "
    "solo per il 2018 e il 2019; le quote 2021 pubblicate non si riproducono né da quei due anni né dalla matrice di "
    "pendolarismo 2021 (Massarosa 71,4% contro 62,9%). Un confronto con la stessa regola dei valori comunali non è "
    "costruibile dalle fonti pubbliche.", COMMUTING_FILE_REF)

# Istat — Indice di fragilità comunale (verifica del 30/11/2026, lotto 6). Il flusso DF_COMP_FRA_IND_MUNICIPAL_02 diffonde le
# edizioni 2018, 2019, 2021 e 2022, ma il tempo di accesso ai servizi essenziali ha lo stesso valore in tutte (riferimento
# 2019, campo DATA_REF_PERIOD): non è una serie. Decili dell'IFC e ventili delle componenti sono posizioni nella graduatoria
# dei Comuni italiani: per costruzione ogni classe raccoglie la stessa quota di Comuni italiani, e un decile «medio» della
# Toscana o dell'Italia non è una misura.
IFC_FLOW_REF = "https://esploradati.istat.it/SDMXWS/rest/data/DF_COMP_FRA_IND_MUNICIPAL_02/all?startPeriod=2015"
(_revise_metric if "serie_storica" in METRIC_EVIDENCE.get("essentialServicesAccessibility", {}) else _add_metric)(
    "essentialServicesAccessibility", "serie_storica", UNAVAILABLE,
    "Il flusso Istat dell'IFC diffonde le edizioni 2018, 2019, 2021 e 2022, ma il tempo di accesso ai servizi essenziali è "
    "lo stesso in tutte per ogni Comune (riferimento 2019 dichiarato in DATA_REF_PERIOD): le ripetizioni non descrivono un "
    "cambiamento e una serie non esiste alla fonte.", IFC_FLOW_REF)
for metric_id in ("municipalFragility", "lowProductivityEmployment"):
    (_revise_metric if "benchmark_toscana_italia" in METRIC_EVIDENCE.get(metric_id, {}) else _add_metric)(
        metric_id, "benchmark_toscana_italia", NOT_APPLICABLE,
        "Il valore è una classe della graduatoria dei Comuni italiani (decile dell'IFC o ventile della componente): per "
        "costruzione ogni classe contiene la stessa quota di Comuni italiani e una classe media della Toscana o dell'Italia "
        "non è una misura confrontabile.", IFC_FLOW_REF)

# Lotto 6, PMO del Consorzio di Bonifica Toscana Nord (decisione di Ema, 1 dicembre 2026): il layer operativo pubblica solo
# lo stato corrente degli interventi del piano in corso. Le date di inizio e fine sono attributi di quello stato, non una
# serie pubblicata: gli stati precedenti non sono archiviati alla fonte e ricostruirli vorrebbe dire dedurli.
PMO_REF = "https://cbtoscananord.it/comunicazione/pmo-manutenzione-mappa-navigabile/"
for metric_id in ("pabCompletedOperationalGrossValue", "pabInProgressOperationalGrossValue",
                  "pabInterventionsCompleted", "pabInterventionsInProgress"):
    (_revise_metric if "serie_storica" in METRIC_EVIDENCE.get(metric_id, {}) else _add_metric)(
        metric_id, "serie_storica", UNAVAILABLE,
        "Il PMO pubblica soltanto lo stato corrente degli interventi del piano in corso; le date di inizio e fine sono "
        "attributi di quello stato e la fonte non archivia gli stati precedenti, quindi una serie dell'indicatore non esiste "
        "alla fonte.", PMO_REF)

# Lotto 10, costa protetta (verifica del 6/12/2026): le tabelle ISPRA «Costa protetta» (2000, 2006, 2020) sono solo
# nazionali e regionali; nel Portale Coste solo il servizio 2020 contiene lo strato delle opere di difesa, quelli del
# 2000 e del 2006 no. Una serie comunale non si può costruire dalla fonte.
ISPRA_PROTECTED_REF = "https://indicatoriambientali.isprambiente.it/it/coste/costa-protetta"
(_revise_metric if "serie_storica" in METRIC_EVIDENCE.get("rigidDefenceProtectedCoast", {}) else _add_metric)(
    "rigidDefenceProtectedCoast", "serie_storica", UNAVAILABLE,
    "Le tabelle ISPRA della costa protetta (2000, 2006, 2020) sono pubblicate solo per regione e per l'Italia; nel "
    "Portale Coste lo strato delle opere di difesa esiste solo nel servizio 2020, non in quelli del 2000 e del 2006. "
    "Una serie comunale non esiste alla fonte.", ISPRA_PROTECTED_REF)

# Lotto 9, PAB (verifica del 5/12/2026): le lunghezze degli interventi vengono dagli export del portale del Consorzio
# (solo anno in corso); l'Allegato A-1 dei PAB riporta codici e importi ma non lunghezze, e gli allegati 2024 e
# precedenti sono oscurati dalla Regione.
PAB_REF = "https://www.regione.toscana.it/-/manutenzione-del-reticolo-idrografico-piani-delle-attivita-di-bonifica"
(_revise_metric if "serie_storica" in METRIC_EVIDENCE.get("pabProgrammedInterventionLength", {}) else _add_metric)(
    "pabProgrammedInterventionLength", "serie_storica", UNAVAILABLE,
    "Le lunghezze degli interventi sono pubblicate solo dal portale del Consorzio 1 Toscana Nord per il piano in corso; "
    "l'Allegato A-1 dei PAB (2025 e 2026) riporta codici e importi ma non lunghezze, e gli allegati del 2024 e precedenti "
    "sono oscurati dalla Regione. Una serie delle lunghezze non esiste alla fonte.", PAB_REF)

# Lotto 11, produzione estrattiva (decisione di Ema, 6/12/2026): metri cubi estratti nei soli bacini apuani attribuiti
# a Seravezza e Stazzema (2/7 Comuni con dato); un totale toscano o un rapporto sulla superficie misurerebbe la
# geografia dei bacini, non un livello confrontabile.
PRC_MONITOR_REF = "https://www.regione.toscana.it/it/-/monitoraggio-del-piano-regionale-cave"
(_revise_metric if "benchmark_toscana_italia" in METRIC_EVIDENCE.get("extractiveProduction", {}) else _add_metric)(
    "extractiveProduction", "benchmark_toscana_italia", NOT_APPLICABLE,
    "Il valore è il volume estratto nei bacini attribuiti dal PRC a Seravezza e Stazzema (dato per 2 Comuni su 7): un "
    "totale toscano o un volume per superficie misurerebbero la distribuzione dei bacini estrattivi, non un livello "
    "confrontabile. Il confronto Toscana è pubblicato per i siti RTCave e per le superfici del PRC.", PRC_MONITOR_REF)

# Lotto 11, classificazione territoriale (decisione di Ema, 6/12/2026): DEGURBA, litoraneità e zona costiera sono
# classi del singolo Comune; non esiste una classe media della Toscana o dell'Italia.
GEO_FUNC_REF = "https://www.istat.it/comunicato-stampa/geografie-funzionali-per-lanalisi-territoriale/"
(_revise_metric if "benchmark_toscana_italia" in METRIC_EVIDENCE.get("territorialClassification", {}) else _add_metric)(
    "territorialClassification", "benchmark_toscana_italia", NOT_APPLICABLE,
    "Grado di urbanizzazione, litoraneità e zona costiera sono classi attribuite al singolo Comune: una classe media "
    "della Toscana o dell'Italia non è una misura confrontabile.", GEO_FUNC_REF)

# Lotto 11, reticolo di gestione (verifica del 6/12/2026): la Regione mette a disposizione soltanto lo shapefile del
# reticolo vigente (DCRT 24/2025, «infrastruttura_rev25»); gli aggiornamenti precedenti (DCRT 101/2016, 28/2020,
# 103/2022, 25/2024) sono pubblicati solo come delibere in PDF, senza geometrie scaricabili.
RETICULUM_REF = "https://www.regione.toscana.it/-/reticolo-idrografico-e-di-gestione"
(_revise_metric if "serie_storica" in METRIC_EVIDENCE.get("managedReticulumLength", {}) else _add_metric)(
    "managedReticulumLength", "serie_storica", UNAVAILABLE,
    "La Regione pubblica in formato geografico soltanto il reticolo vigente (DCRT 24/2025); le versioni precedenti "
    "(DCRT 101/2016, 28/2020, 103/2022, 25/2024) sono disponibili solo come delibere in PDF, senza geometrie. Una serie "
    "delle lunghezze con la stessa regola non si può costruire dalla fonte.", RETICULUM_REF)

# Lotto 11, superficie comunale (verifica del 6/12/2026): Istat pubblica le superfici comunali calcolate sulle Basi
# territoriali del censimento 2021 (riferimento 31/12/2021). Le superfici precedenti derivano da un'altra base
# cartografica (Massarosa 68,27 km² nei file LAU Eurostat 2014–2019, 68,25 km² oggi) e i sette Comuni non hanno avuto
# variazioni di confine: una serie misurerebbe solo il cambio di base cartografica.
ISTAT_GEO_REF = "https://www.istat.it/classificazione/principali-statistiche-geografiche-sui-comuni/"
(_revise_metric if "serie_storica" in METRIC_EVIDENCE.get("municipalSurface", {}) else _add_metric)(
    "municipalSurface", "serie_storica", UNAVAILABLE,
    "Istat pubblica la superficie comunale calcolata sulle Basi territoriali del censimento 2021 (riferimento 31/12/2021). "
    "Le superfici delle edizioni precedenti derivano da un'altra base cartografica e i sette Comuni non hanno avuto "
    "variazioni di confine: le differenze tra gli anni sono solo di misura, quindi una serie che descriva cambiamenti "
    "reali non esiste alla fonte.", ISTAT_GEO_REF)

# Lotto 12, colonnine (verifica del 7/12/2026): fra i 22 livelli ArcGIS pubblici della PUN, `Comuni_Italiani` ha un solo
# conteggio per Comune (data corrente) e `Installazioni_storico` è solo nazionale. Una serie comunale non esiste.
PUN_REF = "https://www.piattaformaunicanazionale.it/territory-idr"
(_revise_metric if "serie_storica" in METRIC_EVIDENCE.get("evPoints", {}) else _add_metric)(
    "evPoints", "serie_storica", UNAVAILABLE,
    "La Piattaforma Unica Nazionale pubblica i punti di ricarica per Comune solo alla data corrente (livello "
    "`Comuni_Italiani`, un unico campo di conteggio); lo storico delle installazioni (`Installazioni_storico`) è "
    "nazionale e nessuno dei livelli pubblici ha date per Comune. Una serie comunale non esiste alla fonte.", PUN_REF)

# Lotto 12, OMI (decisione di Ema, 7/12/2026): l'Agenzia pubblica quotazioni per zona e per Comune, nessuna media
# regionale o nazionale; la consultazione regge a fatica i sette Comuni dai runner (2 semestri in 50 minuti).
OMI_REF = "https://www.agenziaentrate.gov.it/portale/web/guest/schede/fabbricatiterreni/omi/banche-dati/quotazioni-immobiliari"
(_revise_metric if "benchmark_toscana_italia" in METRIC_EVIDENCE.get("omiResidential", {}) else _add_metric)(
    "omiResidential", "benchmark_toscana_italia", UNAVAILABLE,
    "L'Agenzia delle Entrate pubblica le quotazioni OMI per zona e per Comune, senza un valore medio regionale o "
    "nazionale. Un riferimento Toscana con la stessa regola dei Comuni richiederebbe le zone di tutti i 273 Comuni, "
    "e la consultazione pubblica non consente di acquisirle in modo riproducibile.", OMI_REF)

# Lotto 12, PAB (decisione di Ema, 7/12/2026): numero di interventi e valore programmato sono quantità assolute del
# piano di un Consorzio di bonifica attribuite al Comune; senza una normalizzazione non c'è un livello confrontabile.
for metric_id in ("pabProgrammedInterventions", "pabProgrammedMaintenanceValue"):
    (_revise_metric if "benchmark_toscana_italia" in METRIC_EVIDENCE.get(metric_id, {}) else _add_metric)(
        metric_id, "benchmark_toscana_italia", NOT_APPLICABLE,
        "Interventi e importi programmati sono quantità assolute del Piano delle attività di bonifica del Consorzio 1 "
        "Toscana Nord attribuite ai sette Comuni: un totale toscano dei sei Consorzi misurerebbe la dimensione dei "
        "comprensori, non un livello confrontabile con il singolo Comune.", PAB_REF)

# Lotto 12, famiglie coabitanti (sonda del bot, 7/12/2026): nei dati per sezione di censimento la variabile «Famiglie
# residenti coabitanti» (PF9) esiste solo nel file 2023; il tracciato 2021 si ferma a PF8 e nel 2011 PF9 è «Componenti
# delle famiglie residenti di 6 e oltre componenti». Una serie con la stessa definizione non esiste alla fonte.
CENSUS_SECTIONS_REF = "https://www.istat.it/notizia/dati-per-sezioni-di-censimento/"
(_revise_metric if "serie_storica" in METRIC_EVIDENCE.get("cohabitingHouseholds", {}) else _add_metric)(
    "cohabitingHouseholds", "serie_storica", UNAVAILABLE,
    "Nei dati Istat per sezione di censimento la variabile «Famiglie residenti coabitanti» è pubblicata solo per il "
    "2023: il tracciato 2021 non la contiene e nel 2011 lo stesso codice (PF9) indica i componenti delle famiglie con 6 "
    "e più componenti. Una serie comunale con la stessa definizione non esiste alla fonte.", CENSUS_SECTIONS_REF)

# Lotto 12, TARI della famiglia tipo (verifica del 7/12/2026, decisione di Ema): la sola stima pubblica con la stessa
# famiglia (3 componenti, 100 m²) è dell'ARERA, Relazione annuale 2025, vol. 1, fig. 6.41: anno 2023, senza TEFA, panel
# di 1.535 ambiti tariffari (35% della popolazione italiana, 55% nel Centro), dati per macroarea e Italia, non per regione.
ARERA_TARI_REF = "https://www.arera.it/fileadmin/allegati/relaz_ann/25/VOLUME_1_definitivo.pdf"
(_revise_metric if "benchmark_toscana_italia" in METRIC_EVIDENCE.get("tariStandardHousehold", {}) else _add_metric)(
    "tariStandardHousehold", "benchmark_toscana_italia", UNAVAILABLE,
    "Non esiste una stima ufficiale della TARI della famiglia tipo per Toscana e Italia con copertura di almeno il 90% dei "
    "residenti. La stima più vicina (ARERA, Relazione annuale 2025, fig. 6.41) usa la stessa famiglia di 3 componenti in "
    "100 m², ma è riferita al 2023, esclude la TEFA, copre il 35% della popolazione italiana e non ha dettaglio regionale; "
    "le medie Cittadinanzattiva riguardano solo i capoluoghi.", ARERA_TARI_REF)


# Lotto 13, agricoltura (decisioni di Ema, 7/12/2026). Ricambio e conduzione: nel 2010 i capi azienda sono pubblicati in
# classi quinquennali (fino a 39 anni), nel 2020 fino a 40; nel 2010 il sesso è quello del capo azienda, nel 2020 quello
# del conduttore. Diversificazione e modernizzazione: nel 2010 non esistono gli investimenti in innovazione e le
# attività connesse non sono pubblicate per Comune (le tavole regionali si fermano alla provincia).
AGRI_2010_REF = "https://esploradati.istat.it/databrowser/DWL/censtatv5db/Agricoltura/DICA_CAPOAZ-data.zip"
RT_AGRI_2010_REF = ("http://www.regione.toscana.it/documents/10180/479267/Censimento%20agricoltura%202010%20tavole%20dati/"
                    "0234a63a-2749-4537-8cef-e3e88f4d11ef")
(_revise_metric if "serie_storica" in METRIC_EVIDENCE.get("agriculturalRenewalAndLeadership", {}) else _add_metric)(
    "agriculturalRenewalAndLeadership", "serie_storica", UNAVAILABLE,
    "Il censimento 2010 non ha le stesse letture del 2020: l'età del capo azienda è pubblicata in classi quinquennali "
    "(fino a 39 anni, non fino a 40) e il sesso è quello del capo azienda, non del conduttore. Un secondo punto con la "
    "stessa definizione non esiste alla fonte.", AGRI_2010_REF)
(_revise_metric if "serie_storica" in METRIC_EVIDENCE.get("agriculturalDiversificationAndModernization", {}) else _add_metric)(
    "agriculturalDiversificationAndModernization", "serie_storica", UNAVAILABLE,
    "Nel censimento 2010 gli investimenti finalizzati all'innovazione non sono rilevati e le aziende con attività "
    "connesse non sono pubblicate per Comune (le tavole della Regione Toscana si fermano alla provincia): le tre letture "
    "non hanno un secondo punto comunale confrontabile.", RT_AGRI_2010_REF)

def main() -> None:
    ns["main"]()


if __name__ == "__main__":
    main()
