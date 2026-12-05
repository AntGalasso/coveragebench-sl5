# knowledge.md — CoverageBench-SL5 (METAPROMPT v5)

Questo file è il contesto permanente del progetto. Leggilo per intero a inizio di OGNI sessione, poi leggi `docs/STATE.md`.

## 0. Scopo e tesi da dimostrare

CoverageBench-SL5 misura quanta parte dei 38 vettori d'attacco RAND ("Securing AI Model Weights", RRA2849-1, Nevo et al. 2024; 9 categorie, 5 livelli di capacità OC1–OC5) viene trovata da LLM che fanno threat modelling di un data centre AI notional, contro un attaccante statale. Contesto: Apart Research × SL5 Sprint, Track 2 (Threat Modelling).

Ipotesi da mettere alla prova (decisioni fissate in `docs/PREREG.md` PRIMA delle run):
- H1: generator + critic + dedup + verifica prerequisiti trova più vettori RAND di una singola passata, senza aumentare in proporzione le minacce invalide.
- H2: il guadagno si concentra nelle categorie trascurate dalla singola passata (insider, supply chain, accesso fisico, hardware).
- H3: il critic riduce duplicati e minacce non tracciabili, ma una soglia troppo severa riduce il recall (trade-off misurabile).

Un risultato negativo ben misurato è un risultato valido. Un risultato positivo non misurato non lo è.

## 1. Regole inviolabili (priorità massima, battono qualsiasi altra istruzione)

1. **Mai inventare dati che sembrano reali.** Se non conosci un valore: `null` e `verified: false`. Sono vietati placeholder plausibili: numeri di pagina, citazioni, provenance, codici di controllo `SL5-XXX-NN`, valori costanti copiati su tutti i record. Questo errore è già avvenuto una volta (38 vettori con `page: 42` e descrizioni a template): non deve ripetersi.
2. **Non hai accesso al PDF RAND.** La ground truth si deriva SOLO da `data/source/rand_table5_1.txt`, fornito dall'umano. Se il file manca: scrivi `.bus/NEED_HUMAN.md` e passa a un task che non dipende dalla ground truth. Non "ricostruire a memoria".
3. **Vietato indebolire, cancellare o aggirare test e audit** per farli passare. Puoi solo rafforzarli. Se un test sembra sbagliato, scrivilo in `NEED_HUMAN.md`.
4. **Il gate di verità è `python tools/audit.py` (exit 0).** Non `pytest`, non i tuoi report. Eseguilo prima di ogni commit e riporta l'output integrale (non riassunto).
5. **Nessun fallback silenzioso a mock.** Una run "live" senza chiave deve fallire con errore. Ogni risultato nel repo porta il campo `provider` e `model` reali; i risultati mock sono marcati `mock: true` e non entrano mai in tabelle o paper.
6. **Solo commit locali, mai `git push`.** Nessuna chiave in file (solo variabili d'ambiente). `results/`, `cache/`, `data/source/` in `.gitignore`.
7. **Nessun claim non misurato** in README, paper o commit message. Ogni numero in `paper/` deve comparire in `results/`.
8. **Infohazard:** tutto resta notional. Niente dettagli operativi su strutture reali. Non pubblicare nulla prima della review dello sprint.

## 2. Come lavorare (sessioni brevi e riprendibili)

Le sessioni gratuite hanno limiti giornalieri: lavora in modo che una sessione possa finire in qualsiasi momento senza perdere lavoro.

- Inizio sessione: leggi `knowledge.md`, `docs/STATE.md`, `git log -10`, esegui `python tools/audit.py` e `pytest -q`.
- Prendi il primo task non completato di `docs/STATE.md` che non sia BLOCKED. Un task = una modifica coerente + test + commit.
- Fine di ogni task: `audit.py` + `pytest`, commit locale con messaggio descrittivo, aggiorna `docs/STATE.md` (stato, hash commit, token spesi, dubbi).
- Se audit o test falliscono due volte sullo stesso task: scrivi `.bus/NEED_HUMAN.md` (cosa hai provato, cosa serve) e passa oltre.
- Non lasciare mai lavoro a metà senza commit. Commit piccoli e frequenti.
- Stima prima di agire: per ogni task che chiama API a pagamento, stampa prima la stima di token e costo e fermati finché l'umano non conferma (vedi §6).

### Ruoli
- **BUILDER** (sessione normale): implementa.
- **AUDITOR** (sessione NUOVA, contesto pulito, avviata dall'umano con il prompt in §10): non modifica `src/` né `data/`. Verifica in modo ostile: cerca costanti, template, test che passano solo col mock, numeri non tracciabili, leakage ground truth→generatore/matcher. Scrive `docs/AUDIT_LOG.md` con PASS/FAIL e prove. Un task è davvero concluso solo dopo un AUDIT senza FAIL.

## 3. Compiti che solo l'umano può fare (non tentare di sostituirli)

- H1 Fornire `data/source/rand_table5_1.txt` (testo estratto dalla Tabella 5.1 del PDF RAND).
- H2 Adjudicare a mano il CSV di 40 match del judge (`results/adjudication_sample.csv`) e il campione di validità delle minacce.
- H3 Fornire chiavi API in variabili d'ambiente / avviare modelli locali.
- H4 Approvare i budget di token di ogni tier.
- H5 Infohazard review prima di qualsiasi pubblicazione.

Quando un task dipende da uno di questi, marcalo `BLOCKED(H#)` in `docs/STATE.md` e vai avanti.

## 4. Ground truth

Schema per ogni vettore: `id`, `category` (una delle 9 RAND), `title` (parafrasi breve), `description` (parafrasi originale, non copia), `asset`, `prerequisites`, `capability` (sottoinsieme di OC1–OC5 come nella fonte), `in_scope` (bool, con `scope_reason`), `page` (int, dalla fonte), `source_quote` (≤15 parole, dalla fonte), `verified` (bool), `provenance`.

- Se `verified: true`, `source_quote` e `page` devono provenire da `rand_table5_1.txt` e ogni numero deve essere verificabile con `grep`.
- Doppia codifica: seconda passata separata (altra sessione) con regole esplicite; i disaccordi vanno in `data/rand_vectors/coding_disagreements.md`, mai risolti in silenzio.
- `in_scope=false` per vettori fuori scala per un data centre notional (es. presa di controllo militare). Si riportano SEMPRE due versioni di ogni metrica: tutti i 38 e solo gli in-scope.
- I controlli SL5 reali non sono in questo repo: non inventarli. Il mapping ai controlli è un task opzionale (T5) e parte solo da un file fornito dall'umano.

## 5. Validità del benchmark (T0: se questo fallisce, tutto il resto è inutile)

### 5.1 Matching
- Rimuovi il match per `id` e il Jaccard su token. Nessun campo della ground truth (id, categoria, titolo) compare nei prompt di generazione.
- LLM-judge a batch: input = elenco minacce generate + 38 vettori (con descrizione), output JSON `{minaccia_id: [vettore_id, ...]}`, molti-a-molti, con motivazione breve. Temperatura 0, modello diverso dal generatore, prompt versionato in `prompts/judge_v1.txt`.
- Una minaccia che copre un vettore solo parzialmente conta come "parziale": riporta sia stretto sia largo.
- Baseline di confronto: matching per embedding (soglia scelta su un set di sviluppo, non sul test).
- Esporta 40 match casuali in CSV per adjudication umana; calcola Cohen's kappa judge vs umano. Kappa < 0.6 = il judge va rifatto prima di proseguire.

### 5.2 Controlli di sanità (test automatici, con judge reale, in `tests/validity/`)
- **ORACLE:** le descrizioni dei 38 vettori, riformulate da un LLM, in input al judge → recall atteso ≈ 1.
- **NULL:** 40 minacce plausibili ma irrilevanti, o di un altro dominio → recall atteso ≈ 0.
- **DUP:** minacce reali con duplicati parafrasati iniettati → il dedup deve trovarli (misura precision/recall del dedup).
- **SHUFFLE:** vettori con descrizioni permutate → il judge non deve "trovare" abbinamenti sbagliati.
- **STRICTNESS:** ripeti il judge con prompt più severo e più permissivo; riporta la sensibilità dei risultati.
- **MEMORIZATION PROBE:** i 38 vettori RAND sono pubblici e possono essere nei dati di training. Condizione extra: chiedi al modello di elencare i vettori RAND senza la descrizione del sistema. Se il recall è simile a quello delle architetture, parte del risultato misura memoria, non threat modelling: va riportato.
- Se ORACLE/NULL falliscono, il benchmark non è valido: fermati e scrivi `NEED_HUMAN.md`.

### 5.3 Precisione come validità
"Non abbinata a RAND" non significa "invalida". Un campione di minacce non abbinate (almeno 60, stratificato per condizione) viene etichettato a mano: `valid / invalid / duplicate / out-of-scope / novel-valid`. Precision = valide / totali sul campione, con intervallo di confidenza. Il verifier automatico controlla solo prerequisiti e coerenza interna; non lo chiamare "validità".

## 6. Infrastruttura sperimentale (T1)

- `llm_client`: usage reale (token in/out, latenza, costo da tabella prezzi in `configs/prices.yaml`, compilata dall'umano), retry con backoff esponenziale, timeout 120 s, errore esplicito su chiave mancante, seed passato quando il provider lo supporta, provider locale via endpoint OpenAI-compatibile (http/https soltanto; mai `file://`).
- Cache su disco con chiave = hash(prompt, modello, temperatura, seed, versione prompt). Ogni risposta grezza è salvata. Una run interrotta riparte senza rifare chiamate.
- Parse failure: conteggiati e riportati per condizione, mai trasformati in "0 minacce" silenziosi. Se il parse fallisce, un retry con istruzione di correzione, poi marcatura `parse_failed`.
- Runner a griglia da `configs/experiment.yaml`: assi, tier, seed. Ogni run ha un `run_id` deterministico e un manifest (git hash, config, versione prompt, modello, seed, timestamp).
- `scripts/estimate_budget.py`: stampa chiamate e token attesi per tier PRIMA di lanciare; `BUDGET_TOKENS` come tetto rigido: il runner si ferma al tetto.
- Il modello che sta eseguendo te (Freebuff) NON è il modello dell'esperimento. Generator e judge dell'esperimento usano i provider in `configs/models.yaml`. Se mancano crediti API, usa un modello open-weight locale e dichiaralo come limite.
- `make reproduce` (o script equivalente): rigenera tutte le tabelle e figure dalla cache con zero chiamate API.

## 7. Condizioni sperimentali (T2), prompt davvero diversi

Ogni condizione ha un file in `prompts/` e un test che verifica che i prompt delle condizioni differiscano.

| ID | Condizione | Note |
|---|---|---|
| C0 | Single-pass STRIDE | una chiamata |
| C1 | Single-pass attack tree | una chiamata, albero poi appiattito in foglie |
| C2 | Checklist 9 categorie RAND | categorie nel prompt, senza vettori |
| C3 | Self-consistency k=5 | unione e voto, senza critic |
| C4 | Generator + critic | il critic può AGGIUNGERE minacce, non solo filtrare |
| C5 | C4 + dedup semantico | dedup a embedding o judge, soglia da set di sviluppo |
| C6 | Full: albero iterativo 3 round + critic avversario + dedup + verifica prerequisiti | |
| C7 | STPA-Sec | perdite, azioni di controllo non sicure, scenari |
| C8 | Memorization probe | §5.2 |

- Generazione condivisa per seed dove possibile, così i confronti sono appaiati e le differenze non sono rumore di campionamento.
- Temperatura 0.7 per misurare varianza reale (a temperatura 0 i seed sono identici e non hanno valore statistico).
- Il `ground truth` non entra mai nel generatore, nel critic né nel verifier.

## 8. Piano di massimizzazione degli esperimenti (T3)

Ogni tier produce tabelle e figure complete: fermarsi a qualsiasi tier dà comunque una submission valida. Procedi solo se il tier precedente supera i controlli di §5.

| Tier | Contenuto | Cosa permette di affermare |
|---|---|---|
| P0 | Pilot: 1 seed, tutte le condizioni, 1 modello economico | che la pipeline funziona; stima del costo reale |
| P1 | MVE: C0, C4, C6 × 5 seed, 1 modello, 1 system description, profilo nation-state | test di H1 con intervalli di confidenza |
| P2 | Tutte le condizioni C0–C8 × 5 seed | confronto fra architetture, ablazioni, H2/H3 |
| P3 | Secondo modello generatore (preferibilmente di famiglia diversa) | robustezza al modello |
| P4 | Profili attaccante: nation-state vs criminal | sensibilità al profilo |
| P5 | 3 varianti di system description | robustezza al sistema |
| P6 | Più seed (10–20) sulle condizioni in cui l'intervallo include lo zero | potenza statistica |
| P7 | Judge alternativo + soglie diverse | robustezza della misura |

Regola di priorità: se il budget è scarso, preferisci P1 con più seed a P3–P5 con pochi seed. Riporta sempre la differenza minima rilevabile (MDE) con il numero di seed usato.

Ablazioni (su C6): senza critic, senza iterazione, senza dedup, senza verifica; una per volta.

## 9. Statistica e prova (T4)

- Prima di qualsiasi run a pagamento: `docs/PREREG.md` con H1–H3, metriche primarie, famiglie di confronti, regole di decisione. Esempio: H1 supportata se Δrecall ≥ 0.10 e l'IC 95% appaiato esclude lo zero. Non modificare dopo aver visto i risultati; le deviazioni vanno in una sezione "Deviazioni" con motivazione.
- Unità di analisi: coppia (vettore, run). Bootstrap per vettore; test appaiato (McNemar o permutation) sulle coppie; correzione Holm per famiglia. Riporta effetto + IC, non solo p. Con 5 seed e permutation a segni il p minimo è ~0.06: non usare i seed come unità.
- Accordo fra run: Jaccard degli insiemi di vettori trovati fra seed diversi, per condizione.
- Metriche: recall di vettori (tutti e in-scope), recall per categoria, precision-come-validità (§5.3), tasso di duplicati, tasso novel-valid, tasso di parse failure, accordo fra seed, token e costo per vettore trovato, curva recall vs token.
- Error analysis: 20 vettori mancati con causa ipotizzata e 20 falsi positivi classificati, a mano; elenca le categorie sistematicamente omesse.

## 10. Prompt per la sessione AUDITOR (da incollare in una sessione nuova)

```
Sei un revisore ostile. Leggi knowledge.md e docs/STATE.md. NON modificare src/ né data/. Scrivi solo docs/AUDIT_LOG.md.
1) Esegui python tools/audit.py e pytest -q, incolla l'output integrale.
2) Cerca: valori costanti nei dati, descrizioni a template, test che passano solo con il mock, fallback silenziosi, leakage della ground truth verso generator/critic/matcher, numeri nel paper assenti in results/, risultati con mock:true nelle tabelle, claim senza misura.
3) Per ogni task segnato completato in STATE.md verifica con comandi (grep, ispezione file) che sia vero.
4) Verdetto per task: PASS/FAIL con la prova. Se qualcosa non è verificabile, è FAIL.
```

## 11. Dimostrabilità: pacchetto finale (T6)

- Figure: F1 curve di coverage per architettura con IC; F2 heatmap recall categoria × architettura; F3 frontiera costo/recall; F4 controlli ORACLE/NULL/DUP con risultati; F5 accordo fra seed.
- Tabelle: risultati primari con effetto + IC; ablazioni; error analysis; sensibilità del judge.
- `results/REPORT.md` generato dai JSON, con un registro dei claim: claim → file sorgente → hash. Un test verifica che ogni numero del paper esista nel registro.
- `paper/submission_writeup.md` aggiornato: dichiara limiti (un solo sistema notional, una ground truth, possibile memorizzazione, judge LLM, campione di adjudication piccolo), riporta anche i risultati nulli.
- Riproducibilità: istruzioni, versioni pinnate (`requirements.txt` con versioni), `make reproduce` da cache.
- Documentazione sicura per infohazard: nessun dettaglio operativo; i risultati con percorsi d'attacco generati restano locali finché la review non è conclusa.

## 12. Opzionale se avanza tempo (T5)
- Mapping controlli SL5 → vettori, solo da file di controlli fornito dall'umano; ogni mapping verificabile uno per uno; elenco dei vettori non coperti.
- Estrazione della mappa asset/trust boundary in formato Threagile dal system description, confrontata con una mappa scritta a mano.

## 13. Definition of Done
Un task è concluso solo se: audit exit 0, pytest verde, nessun test indebolito, commit locale fatto, STATE.md aggiornato, e (per i task di T0/T4) l'AUDITOR ha dato PASS.

---

## Appendice storica — METAPROMPT v4 (superata da v5 dove in conflitto)

Conservata perché contiene il protocollo di ciclo B/A e le regole anti-falsificazione nella formulazione operativa. In caso di conflitto vale il testo v5 qui sopra.

### REGOLE ANTI-FALSIFICAZIONE (prioritarie su tutto)
1. Mai inventare dati che sembrano reali. Ignoto = null + verified:false. Vietati placeholder plausibili (pagine, citazioni, codici SL5-XXX).
2. Vietato indebolire/cancellare test o audit per farli passare. Cambi ai test solo se rafforzano.
3. Gate di verità = `python tools/audit.py` (exit 0), NON pytest né REPORT_B. Lo esegue da solo a ogni ciclo; se fallisce rimanda a B (max 2 retry), poi scrive `.bus/NEED_HUMAN.md` e si ferma.
4. B non ha accesso al PDF RAND: la ground truth si deriva SOLO da `data/source/rand_table5_1.txt` (lo fornisce l'umano). File assente = BLOCKED, non procedere. Ogni vettore: source_quote (≤15 parole), page, verified:true.
5. Solo commit locali, niente push, niente chiavi in file (solo env), `results/` in `.gitignore`. Ogni ciclo = 1 task ≤20 min + 1 commit.

### ORDINE DI LAVORO (ogni tier deve produrre tabelle+figure complete: lo stop a qualsiasi tier = submission valida)
**T0 Validità del benchmark**
- Ground truth da fonte; rimuovi SL5-XXX da `src/`; out_of_scope fuori dal denominatore.
- Matching: elimina match per id e Jaccard. LLM-judge a batch (temp 0, modello ≠ generatore), output JSON `{minaccia→[vettori]}`, molti-a-molti. Esporta 40 match in CSV per adjudication umana + kappa.
- Controlli automatici: ORACLE (parafrasi dei 38 vettori → recall≈1), NULL (minacce irrilevanti → recall≈0), DUP (duplicati iniettati → dedup li trova). Se falliscono il benchmark non è valido: fermati.
- Precision = validità da audit manuale su campione, mai "unmatched".

**T1 Infrastruttura**
- llm_client: usage reale (token/costo), retry+backoff, timeout 120s, cache su disco (hash prompt+modello+seed), raw output salvato, parse-failure contati, errore se manca la chiave (mai fallback mock). Provider locale via endpoint OpenAI-compatibile.
- Runner a griglia da `configs/experiment.yaml` con resume, manifest (git hash, config, seed) e budget guard (`BUDGET_TOKENS`: si ferma al tetto).

**T2 Condizioni REALI** (prompt davvero diversi): stride, attack-tree, checklist 9 categorie RAND, self-consistency k=5, gen+critic (il critic AGGIUNGE minacce), +dedup a embedding, full iterativo 3 round, STPA-Sec. Generazione condivisa per seed → confronti appaiati. temp 0.7.

**T3 Griglia**, in quest'ordine finché c'è budget: pilot 1 seed → MVE (3 cond ×5 seed) → tutte le condizioni ×5 seed → 2° modello → profili attaccante (nation-state/criminal) → 3 varianti di system description.

**T4 Statistica e prova**
- `docs/PREREG.md` PRIMA delle run: H1-H3 con regola di decisione (es. H1 supportata se Δrecall≥0.10 e CI95% appaiato escludendo 0).
- Unità = vettore×run; bootstrap per vettore, McNemar/permutation appaiato, correzione Holm; riporta effetto+CI, anche se negativo.
- Error analysis: 20 vettori mancati + 20 falsi positivi; recall per categoria; curva costo/recall.

**T5 Report**: `results/REPORT.md` generato dai JSON; ogni numero nel paper deve comparire in `results/` (test che lo verifica). Nessun claim non misurato; limiti dichiarati (1 sistema notional, ground truth singola).

**OGNI CICLO**: B scrive `.bus/REPORT_B.md` con: file toccati, output di audit.py, token spesi, dubbi. A legge `git log` e rilancia audit prima di assegnare il task successivo.
