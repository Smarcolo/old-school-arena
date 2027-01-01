# Old School Arena — regole del progetto

App locale (Windows, avvio con `avvia.bat`) per giocare a Magic: The Gathering formato **Old School 93/94, regole Swedish**
contro un'avversaria AI, con un giudice che risponde sulle regole e comandi scritti in italiano.

## Lingua
- Interfaccia, messaggi, comandi, commenti e nomi di variabili/funzioni: **italiano**.
- Nomi delle carte e testo Oracle: **inglese**, come su Scryfall (sono le chiavi del database).

## Struttura
- `app/engine/` — stato della partita (`stato.py`), zone, azioni, validazione, event log. Nessuna dipendenza da API, AI o web.
- `app/cards/` — `carte_base.json` (dati di prova scritti a mano, sovrascritti dall'import Scryfall), database SQLite delle carte, import Scryfall, regole di costruzione mazzo Swedish (`regole_swedish.json`).
- `app/cards/tcdecks.py` — top 8 degli ultimi tornei Old School da TCDecks (format.php → deck.php?id → deck.php?id&iddeck).
  Parser verificato sulle pagine vere (2026-10-28, 229 mazzi): elenco in righe con «N Players» e data; liste nella
  `table_deck` (`_lista_da_tabella`: colonne a sezioni «Creatures [17]» = mazzo, colonna senza sezioni = sideboard). Mazzi salvati con origine "tcdecks" e info
  (torneo, posizione, giocatore, url). `mazzi.scegli_mazzo_avversaria` sceglie a caso tra i giocabili con supporto
  del motore ≥ 80%. Riserva: import di un singolo mazzo dall'indirizzo.
  TCDecks risponde ai programmi con una verifica anti-bot («Verificación en curso»): HEADERS manda il cookie
  `verificado=1` che la pagina imposterebbe nel browser (deciso da Marco il 2026-10-28; `_verifica_anti_bot` la
  riconosce se cambia). Ultimi 5 tornei già pronti: `.github/workflows/tornei.yml` (il primo del mese o a mano) lancia
  `python -m app.cards.tcdecks --json docs/tornei_tcdecks.json` (`raccogli_tornei`: nome completo dal titolo della
  pagina, data, giocatori, top 8 con le liste; pagine scaricate come artifact «tcdecks-diagnosi»). Il gioco lo legge con
  `elenco_tornei` (da raw.githubusercontent, copia in `data/tornei_tcdecks.json`; sull'iPad la scrive ponte.js),
  `/api/tornei-tcdecks`, e `/api/tornei` con `torneo: "tc:<id>"` usa `top_otto_dall_elenco`. `ipad.costruisci`
  non cancella `docs/tornei_tcdecks.json`.
- `app/cards/scryfall.py` — import dalla ricerca Scryfall (solo set ammessi, tutte le stampe, a pagine).
- `app/cards/mazzi.py` — mazzi salvati (tabella `mazzi`), formato testo «4 Nome carta» con riga «Sideboard»,
  analisi: regole Swedish, carte sconosciute, cosa il motore non sa ancora giocare, colori senza fonti, curva.
- `app/cards/immagini.py` — immagini scaricate da Scryfall alla prima richiesta (`/api/immagini/{nome}`), cache in
  `data/immagini/`. Senza rete l'app resta testuale; i fallimenti si ricordano fino al riavvio.
- `app/web/comune.js` — codice condiviso dalle pagine (anteprima immagine su elementi con `data-carta`).
- Tavolo a schermo intero (2026-10-24, blocco «Tavolo a schermo intero» in fondo a `stile.css`): body alto 100dvh,
  `main` è un contenitore (`container-type: size`) a griglia (avversaria / tu / mano) e `--h` si calcola da `100cqh`
  (spazio vero rimasto sotto intestazione e banner) con tetto `16cqw`; le file vuote tengono il loro spazio; la pila
  galleggia sul confine tra i due campi. A destra di ogni campo la `scheda-giocatore` (punti vita grandi, mano,
  riserva, turno): è anche il bersaglio «giocatore» (classe `nome-giocatore`). Banner del turno su tre colonne
  (chi e fasi | spiegazione | pulsanti), punteggio dell'incontro nel banner (`incontro-info`). In verticale o sotto
  900px grimorio e cimitero stanno uno sopra l'altro. Controllo su 5 schermi: `tools/prova_browser/impagina.py`.
  Prima di provare, `node --check app/web/app.js` (un errore di sintassi blocca tutta la pagina).
- Fine partita (2026-10-24): `mostraFinePartita` in app.js, una volta per partita, mostra `#fine-partita` a schermo
  intero: «Vittoria!» (oro, raggi, 80 coriandoli nei colori del mana) o «Sconfitta» (tavolo in grigio con
  `body.fine-sconfitta`, scritta che cade e trema, cenere), «Pareggio» semplice; sotto il risultato di partita o
  incontro. Si chiude con un tocco o da sola (6-7 s); il consiglio di sideboard compare solo dopo. Con
  `prefers-reduced-motion` solo dissolvenza. Prove: scenari «vittoria» e «sconfitta» in `tools/prova_browser`.
- Tavolo: giudice e
  registro in pannelli che si aprono dai pulsanti in alto, messaggi come avviso che sparisce, cimitero a richiesta.
  Immagini con `?v=1993` (`comune.js` `urlImmagine`) per non riusare quelle moderne nella cache del browser.
- Menu della carta (`apriMenu`, mana / attacca / abilità come Mishra's Factory): agganciato alla carta VERA in `main`
  (`menuPer`), riposizionato da `posizionaMenu` dopo ogni `disegna`, allo scroll di `main` e al resize. Prima, toccando
  la carta nel riquadro «Puoi lanciare ora», il menu restava dove stava il riquadro (2026-10-29). Prova:
  scenari «pieno» e «mishra» + `tools/prova_browser/menu_abilita.py <pc|ipad|iphone> <scenari.json>`.
- Spostare le carte (2026-11-21, Marco: «vorrei poter spostare le carte»; sezione «spostare le carte» in app.js):
  le tue file in campo (terre / permanenti, ognuna dentro la sua) e la mano si riordinano trascinando
  (`filaSpostabile`, `nellOrdine`); una carta della mano lasciata sul tuo campo si gioca come col tocco (`suMano`).
  Mouse: dopo `SOGLIA_TRASCINA` px; dito: pressione di `ATTESA_DITO` ms (quella dell'anteprima), poi si sposta (il
  `touchmove` si blocca solo allora: lo scorrimento veloce delle file resta). Si trascina una copia in `body` (la fila
  ha overflow e la taglierebbe); i punti d'inserimento usano i centri presi all'inizio. L'ordine è solo del tavolo,
  in localStorage `osa-ordine-<id incontro>`; le carte nuove in fondo. Prove: Chromium col mouse e col tocco (CDP),
  WebKit col mouse.
- Tavolo (`app/web/app.js`): carte come immagini fisse (`faccia`, ripiego `facciaTestuale`), banner `#turno` con
  fase spiegata (`fase()`), cosa fare (`cosaFare()`) e pulsanti del momento (`azioniTurno()`); mano in `#mano`.
  `vista` manda per ogni carta dell'umano `giocabile` (mano: lanciabile ora con almeno un bersaglio valido;
  campo: abilità attivabile) e per il combattimento i passi fatti. Immagini sempre con cornice 1993
  (`immagini.STAMPE_PREFERITE`, ricerca `frame:1993`).
- Deck builder (`mazzi.js`): modello `mazzo`/`side` in JS, testo sempre allineato (si salva quello);
  `analizza` manda `carte` (tipo, costo...) per raggruppare; `/api/carte` ha i filtri `colore` e `tipo`.
  La scheda «Testo» rianalizza a ogni modifica (`analizza(true)`), così il modello non resta vuoto; una lista
  incollata nel campo Nome va nel testo; ✕ accanto a ogni mazzo per eliminarlo (il nome va in `mazzi_eliminati`:
  i mazzi di prova creati all'avvio da `salva_se_manca` non ricompaiono; risalvarlo lo toglie); nomi > 80 caratteri o con
  tabulazioni rifiutati dal PUT. `/api/carte/stato`: con meno di 500 carte (solo `carte_base.json`) l'editor
  mostra l'avviso con il pulsante per scaricare le carte da Scryfall.
- Consiglio di sideboard (`ai/consigli.py`, `/api/partite/{id}/consiglio-sideboard`): rifatto il 2026-11-02 (Marco:
  «mi consiglia sempre di togliere i Mox per le REB»: i Mox costano 0 e il vecchio ordine li toglieva per primi).
  `valuta` = forza di base (`FORZA`, stima dal testo per le altre) + correzioni del confronto con i motivi (REB per le
  sue carte blu e di più per contromagie/bombe, Shatter per gli artefatti che contano con `PESO_ARTEFATTO` — i Mox
  quasi niente —, Bolt per le creature che uccide davvero ma senza penalità se può andare alla testa, Wrath/Moat/Abyss,
  contromagie contro controllo e non contro aggro, protezione da un colore...). Tipo di lei dalle carte viste
  (`_tipo_di_mazzo`, proporzioni), tuo da `sapere_da_pro.guida_mazzo`. Scambi: mai `INTOCCABILI` (mana veloce e
  Power) né acceleratori con correzione ≥ 0; ristrette con `TENACIA_RISTRETTE`; entra solo se vale `SOGLIA` di più
  E la differenza viene dal confronto (non dalla forza generica); copie in più con `CALO_COPIE`; colori con
  `FONTI_MINIME`; limiti di copie; nei mazzi di creature restano almeno il 70% delle creature; massimo `MAX_SCAMBI`.
  Restituisce anche piano del confronto, chi inizia (la prossima la inizia chi ha perso), mulligan, carte da non
  togliere, punti forti e cosa può arrivare dalla sua sideboard (`mie_viste`). La sideboard dell'AI
  (`ai/sideboard.py`) usa lo stesso `consiglia`. Test: `tests/test_consigli.py`.
- `app/judge/` — indice FTS5 dei testi in `data/regole/*.md` e risposte del giudice.
- `app/ai/` — avversaria. Usa solo le funzioni pubbliche di `engine`.
- `app/commands/` — `parser.py` (testo → Comando) ed `esegui.py` (Comando → azione + messaggio).
- `app/regia.py` — flusso umano contro AI: esegue i comandi, fa agire l'AI quando ha la priorità e salta le
  priorità dell'umano a pila vuota fuori dalle sue fasi principali.
- `app/incontro.py` — incontro al meglio di tre: prima partita a moneta, poi inizia chi ha perso; mazzi nuovi
  a ogni partita dalle `Lista` (mazzo + sideboard) dell'incontro; `cambia_sideboard` (scambi uno per uno, solo tra
  le partite); `viste` = carte giocate da ciascuno. Pannello Sideboard nel tavolo (2026-10-29, `disegnaSideboard`):
  `sb` = mazzo e sideboard come saranno; «+» e «−» parlano sempre del MAZZO in tutte e due le colonne (+ = una copia
  dalla sideboard al mazzo); Conferma spenta finché il mazzo non ha lo stesso numero di carte; «Partita N» applica
  i cambi non confermati (prima si perdevano). Prova: scenario «sideboard» + `tools/prova_browser/sideboard.py`. L'AI fa la sua sideboard in `ai/sideboard.py`. L'API tiene gli incontri (`partite: dict[id, Incontro]`), `/api/partite/{id}/prossima`.
- `app/salvataggio.py` — `Archivio`: incontri e tornei salvati con pickle in `data/salvataggi.sqlite` dopo ogni
  mossa (`main._salva`) e ricaricati all'avvio; gli incontri di un torneo stanno dentro il torneo. Per questo niente
  lambda negli oggetti salvati: i mazzi si costruiscono con `database.CostruttoreMazzi`. Un salvataggio illeggibile
  (codice cambiato) si salta. `/api/salvataggi` (GET, DELETE), menu «Riprendi» nel tavolo.
- `app/torneo.py` — top 8 simulata (dal 2026-10-29, decisione di Marco: «io carico i mazzi e tu random fai la top 8,
  senza TCDecks»): `main.crea_torneo` prende il mazzo dell'umano + 7 a caso da `mazzi.tuoi_mazzi_giocabili` (origine
  diversa da "tcdecks", giocabili, i «(prova)» solo se non ce ne sono altri; se sono meno di 7 qualcuno si ripete, con
  avviso), posti 1-8 sorteggiati; tabellone 1-8, 4-5, 2-7, 3-6; incontri AI contro AI giocati da
  `app/simulazione.py` (gioca_da_sola / gioca_incontro_da_solo); l'incontro dell'umano è un Incontro normale.
  Pagina `/torneo.html`; il tavolo riapre un incontro con `index.html?incontro=<id>`.
  TCDecks non serve più né al torneo né all'avversaria «Automatico» (a caso tra i tuoi mazzi, non quello che giochi).
  `tcdecks.py` resta per l'import dal deck builder; `carica_torneo`, `ultimi_tornei`, `importa_se_scaduto` non sono più
  chiamati dall'app. Storia: dal 2026-10-26 TCDecks risponde 403 senza intestazioni standard; dal 2026-10-28 manda
  Accept e Accept-Language con il suo User-Agent riconoscibile (mai un finto browser); le pagine danno una verifica
  anti-bot che NON si aggira (`tcdecks.VerificaAntiBot`).
- `app/api/main.py` — FastAPI; serve anche il frontend statico in `app/web/`. Le richieste `/api/` si servono una
  alla volta (dipendenza globale `_serializza` con un lock): stato e connessione SQLite sono condivisi.
  Le liste dell'`Incontro` sono copie: la sideboard non cambia il mazzo del partecipante nei turni successivi.
- `app/avvio.py` — avvio: `python -m app.avvio` (solo questo PC) o `--rete` (`avvia_ipad.bat`: host 0.0.0.0, password
  in `data/password.txt` creata la prima volta, indirizzo per l'iPad). Il middleware `password_dalla_rete` in
  main.py chiede la password (HTTP Basic) a chi non arriva da 127.0.0.1, solo se `OSA_PASSWORD` è impostata.
  `comune.js`: pressione lunga = anteprima della carta (iPad), il clic dopo la pressione si annulla.
- Sincronia PC/iPad (2026-11-02): `main._cambiato` a ogni salvataggio (incontro, torneo, eliminazione) aumenta
  `sincronia["giro"]` e `revisioni[id]` (solo in memoria); la vista dell'incontro ha `revisione`. `/api/sincronia?id=`.
  Tavolo (`controllaSincronia` in app.js, ogni 1,5 s e al ritorno sulla pagina): mossa fatta altrove → rilegge e
  ridisegna («Mossa fatta sull'altro dispositivo»), incontro nuovo/giocato altrove → lo apre, torneo creato altrove
  (se qui non si gioca) → pagina del torneo; `torneo.js` fa lo stesso. All'apertura della pagina non salta a vecchi
  incontri: segue solo ciò che cambia dopo. `avvio.gia_aperta`: se il server è già acceso non ne parte un secondo
  (due server = due partite in memoria diverse); se è acceso solo per il PC e si chiede «--rete», dice di chiuderlo.
  Prova: `tests/test_sincronia.py` + Chromium e WebKit insieme sullo stesso server di prova.
- Ankh of Mishra (2026-11-02): `azioni.danni_per_una_terra`; l'AI (`avversaria.terra_da_giocare`) non gioca la terra
  che la uccide né una terra che non le serve (`mana_in_piu_serve`), e a portata di Bolt chiede alla ricerca;
  l'allenatore lo considera errore sicuro. Test: `tests/test_ankh_terra.py`.
- PC di casa (2026-11-02, Marco: «installarla sul PC di casa e che riceva gli aggiornamenti quando li facciamo qui»;
  scelte sue: GitHub privato, mazzi copiati una volta). Installazione in `%LOCALAPPDATA%\OldSchoolArena`: `python/`
  (Python embeddable della stessa versione del .venv, il `._pth` aggiunge `..\gioco` e `..\gioco\lib`), `gioco/`
  (app, lib, data/regole, icona: si sostituisce a ogni versione), `dati/` (OSA_DATI: mai toccati), `Avvia.bat`
  (`-m app.aggiornamento`, poi `-m app.avvio`; stabile, non si aggiorna). `app/aggiornamento.py`: ultima release di
  `REPO` (Smarcolo/old-school-arena-pc, privato; il token di sola lettura sta in `dati/aggiornamenti.json`), scarica
  `gioco.zip`, controlla la versione dentro, scambia gioco ↔ gioco.nuovo (la precedente in gioco.vecchio). Non fa
  niente nel progetto, con il gioco acceso o senza rete. Strumento: `tools/distribuzione.py` (`pubblica`: commit, tag,
  push e release; `installatore [--drive]`: zip con Python, gioco, carte+mazzi e immagini, `Installa.bat` +
  `tools/installazione/installa.py`, che copia i dati solo se mancano). (Fino alla 2026.12.10-2 a ogni consegna
  si lanciava `tools\distribuzione.py pubblica`; dal 2026-12-14 NON serve più: vedi «Versione unita» in fondo.)
  Dal 2026-12-14 (versione unita, vedi in fondo) `aggiorna` segue il ramo pubblico come `app/aggiorna.py`: versione
  da raw.githubusercontent, zip del ramo → gioco.nuovo (app/, data/regole, icona, requirements.txt) + copia di
  gioco/lib, poi lo scambio. Non serve più il codice di accesso per il codice: resta per i mazzi del negozio
  (`main` lo chiede se manca). La vecchia strada (`aggiorna_da_release`, `tools/distribuzione.py pubblica`) resta ma
  `main` non la usa. Test: `tests/test_aggiornamento.py`.
- Codice di accesso e mazzi del negozio (2026-11-07). `aggiornamento.chiedi_codice`: se `dati/aggiornamenti.json`
  manca o GitHub risponde 401/403/404, la finestra nera chiede di incollare il token (Invio vuoto = salta, al massimo
  `TENTATIVI` di fila) e lo salva come {"token": ...}; letto anche con BOM. Il token non si stampa e non va più
  nell'installatore (`distribuzione.installatore` non copia `dist/aggiornamenti.json`). Mazzi: al negozio
  `tools/pubblica_mazzi.py` (operazione pianificata «Old School Arena - pubblica mazzi», 1° del mese 9:00,
  StartWhenAvailable, XML via `schtasks /xml`, `pubblica_mazzi.py registra`; `tools/pubblica_mazzi.bat` → log
  `data/pubblica_mazzi.log`) carica `data/mazzi.json` (`sincro_mazzi.esporta`) nella release fissa «mazzi» solo se
  l'impronta cambia (`data/pubblica_mazzi.json`). La release è pre-release e `--latest=false`: `ultima_pubblicata`
  chiede la latest e deve trovare solo le versioni. A casa `avvio.main` (gioco installato, dopo l'aggiornamento)
  chiama `sincro_mazzi.all_avvio`: scarica solo se l'allegato è cambiato e l'esportazione è più nuova
  (`dati/sincro_mazzi.json`), `importa` fa upsert con `mazzi.salva` (eliminati a casa saltati, solo-casa intatti,
  cambiati a casa tenuti finché il negozio non cambia quel mazzo: impronta per mazzo). Pagina Mazzi:
  «Sincronizza mazzi adesso» (`/api/sincro-mazzi`, solo nel gioco installato). Test: `tests/test_sincro_mazzi.py`.
  Attenzione: la prima versione installata a casa, 2026.11.02-1 (mai committata), aveva `REPO` = l'archivio pubblico
  vecchio e non può aggiornarsi da sola: il 2026-11-07 si è rifatto l'installatore (`installatore --drive`) da
  rilanciare a casa sopra quella installata (tiene dati e codice di accesso).
- `app/versione.py` — `VERSIONE` mostrata in alto nel tavolo (`/api/versione`): **aggiornarla a ogni consegna**.
  I file del sito si servono con `Cache-Control: no-cache` (`FileDelSito`) perché Safari non tenga i vecchi.
- `app/aggiorna.py` — aggiornamento automatico all'avvio (`avvia.bat` e `avvia_ipad.bat` lanciano
  `python -m app.aggiorna`): confronta `VERSIONE` con quella su raw.githubusercontent del ramo e, se è più nuova,
  scarica lo zip del ramo da GitHub e lo copia sopra il codice, saltando data/, .venv/, docs/, dojo/, strumenti/ e i
  .bat (Windows li legge mentre li esegue). Senza rete parte com'è; `OSA_NO_AGGIORNA=1` lo spegne. Quindi ogni push
  con VERSIONE aumentata arriva da solo al PC del negozio; le modifiche ai .bat vanno ancora consegnate a mano.
- Versione per il browser (iPad senza PC, GitHub Pages): `app/browser.py` registra in `sys.modules` sostituti
  minimi di fastapi/pydantic/httpx e chiama direttamente le funzioni di main.py (`chiama(metodo, url, corpo)`);
  `ipad/ponte.js` carica Pyodide nella pagina, intercetta `fetch("/api/...")`, tiene `/dati` in IndexedDB (IDBFS),
  scarica le carte da Scryfall in JS al primo avvio e sostituisce `urlImmagine` con gli indirizzi Scryfall del
  database. TCDecks dal browser non si raggiunge (CORS): lì valgono i mazzi salvati. `python -m ipad.costruisci`
  crea `sito/` (o la cartella indicata: `docs/` è quella pubblicata su GitHub Pages, da ricostruire a ogni consegna) (pagine con ponte.js, app.zip, Pyodide 0.25.1 + sqlite3 controllato con sha256).
- Mazzi del PC sull'iPad (`app/cards/condivisione.py`): sul PC a ogni salvataggio/eliminazione/import e all'avvio
  `pubblica` manda i mazzi dell'utente (non quelli TCDecks) in `docs/mazzi_pc.json` con l'API GitHub (thread; chiave
  in `data/github_token.txt`, incollata da Marco nella pagina Mazzi, `/api/condivisione`). Sull'iPad ponte.js copia
  `mazzi_pc.json` in /dati e `browser.avvia` chiama `importa_dal_pc` (una volta per file). Le eliminazioni sul PC
  non tolgono i mazzi dall'iPad. `ipad.costruisci` non cancella `docs/mazzi_pc.json`.
- `data/` — database, cache immagini, bulk Scryfall: generati, non versionati (vedi `.gitignore`).

## Regole del motore
- Modifiche del 10 dicembre 2026 (versioni 2026.12.10-1 e -2, fatte sul PC, entrate nella versione unita 2026.12.14-12):
  Copy Artifact — si lancia con un bersaglio «artefatto» (`validazione.tipo_bersaglio`, `Carta.copia_artefatto`) e
  alla risoluzione diventa una copia dell'artefatto scelto (`azioni._copia_artefatto` → `Carta.diventa_copia`: nome,
  costo, tipo con «Enchantment», F/C e testo, quindi abilità e inneschi; gli originali in `Carta.copia_da`, rimessi da
  `lascia_il_campo`; artefatto sparito = entra senza copiare); vista `copia_di`, nota «X (copia)» sulla carta; l'AI
  sceglie con `avversaria.artefatto_da_copiare`. Psychic Venom — aura «Enchant land»: quando la terra si tappa
  (`azioni.diventa_tappata`) va in pila l'innesco «veleno_terra» con i danni (`speciali.VELENO` / `danni_veleno`) a
  chi controllava la terra; `validazione.fonti_di_mana` mette quei danni in `FonteMana.danno` così il pagamento
  automatico la usa per ultima e l'AI non si uccide; l'AI mette l'aura con `terra_per_kudzu` e tappa la terra avvelenata
  con Icy Manipulator o Twiddle (`politiche.terre_avvelenate` / `tappa_il_veleno`). Test: `tests/test_copy_artifact.py`,
  `tests/test_psychic_venom.py`.
- Ogni modifica allo stato passa da una funzione in `engine/azioni.py`, che **valida** (via `validazione.py`,
  sollevando `AzioneIllegale` con un motivo in italiano) e **scrive un Evento** nel registro. Mai modificare lo stato da fuori.
- Priorità: chi lancia la mantiene; due passaggi di fila risolvono la cima della pila (poi priorità al giocatore
  attivo) o, a pila vuota, chiudono la fase. Le abilità di mana non usano la pila.
- Mana: `engine/mana.py`. A fine fase le riserve si svuotano con mana burn. `lancia` tappa da solo le fonti
  necessarie (`piano_pagamento`), usando prima la riserva e, per il generico, prima le fonti incolori (Sol Ring,
  Factory: le terre colorate restano libere per il Counterspell), poi le altre, creature e Lotus per ultimi.
  Una fonte a più colori usata per il generico (Lotus, City) dà il colore che serve alle altre carte in mano
  (`azioni.colori_che_servono`, parametro `preferiti`): il mana che avanza resta in riserva e la regia lo ricorda.
  La riserva dei colori che servono dopo si tiene (`azioni.piano_con_riserva_tenuta`, `mana.paga(..., preferiti)`):
  Lotus tappato per {W}{W}{W}, Serra Angel prende due bianchi e il generico da Factory/Strip/Tropical, non dal
  Mox Pearl; il terzo bianco resta per Wrath of God (caso di Marco).
- Istantanei e stregonerie si lanciano solo se il loro effetto è registrato con `@effetto("Nome Carta", bersaglio=...)`
  in `engine/carte_implementate.py` (oggi 33 carte, con Shatterstorm e Twiddle: Power 9 incluse, StP, Terror, Counterspell, Mana Drain,
  Disenchant, Fireball, Mind Twist, Demonic Tutor, Balance, Wrath...). I tipi di bersaglio sono in
  `effetti._tipi()` (creatura, magia in pila «pila:<id>», carta nel tuo cimitero «cimitero:<id>», terra, ...).
  Costi con X: `OggettoPila.x`, `mana.con_x`, comando «gioca fireball x=5 su avversaria».
  Più bersagli: `Effetto.max_bersagli` (0 = quanti si vuole) e `costo_per_bersaglio`; il costo totale è
  `validazione.costo_di_lancio`. Fireball divide X per difetto al lancio; comando «su avversaria e orso».
  Disintegrate: `Carta.disintegrata` (fino a fine turno) → niente rigenerazione e `distruggi` la rimuove dal gioco.
  Balance: un passo alla volta (`continua_balance`); l'umano sceglie con Scelta "scegli" e `seguito`
  (`carte_implementate.SEGUITI`), che fa riprendere l'effetto dopo ogni carta scelta.
- Mana (`engine/mana.py`): `FonteMana` con colori a scelta, quantità, sacrificio (Black Lotus), danno (City of Brass);
  terre doppie dai tipi base. `piano_pagamento` ritorna [(fonte, colore)]; prova le fonti meno flessibili e torna
  indietro se resta un colore scoperto (Tundra + Plateau per {W}{U}). Il mana si produce solo con la priorità o per
  pagare una propria Scelta "paga" (`puo_tappare`).
- Sconfitte: azione di stato (`azioni.controlla_sconfitte`, dentro `azioni_di_stato`, `passa_priorita`, `passa_fase`).
  `modifica_vita` e `pesca` (flag `Giocatore.pescato_da_vuoto`) non chiudono la partita da sole: così Earthquake o
  Timetwister che fanno perdere entrambi danno `vincitore == PAREGGIO`, che nell'incontro non conta (si rigioca,
  inizia di nuovo chi aveva iniziato). Nei test, dopo `modifica_vita` chiamare `azioni_di_stato`.
- Carte che lasciano il campo: `Carta.lascia_il_campo()` azzera tutto. Tipo corrente (Factory animata = artefatto):
  usare `tipo_attuale`, non `tipo`, per i controlli in campo.
- AI (`ai/avversaria.py`): nella sua fase principale gioca prima la terra; gioca subito Mox/Sol Ring/Lotus; con
  Counterspell/Mana Drain in mano tiene {U}{U} (`lascia_contromagia`, non se dovrebbe scartare); attacca anche
  negli scambi alla pari, con tutto se è letale, ma tiene a casa i bloccanti se il contrattacco sarebbe letale
  (`_danni_del_contrattacco`); conta come bloccanti anche le Mishra's Factory avversarie pronte ad animarsi e
  pomparsi (`bloccanti_nascosti`), salvo avere Swords/Disenchant/Shatter/Bolt lanciabili; Bolt in faccia solo a fine partita (avversario ≤ 10) o con la mano piena; anima
  Mishra's Factory per attaccare/bloccare; Moat e The Abyss solo se convengono. Malizie dagli articoli Old School:
  con già 2+ creature e 5+ di forza tiene le altre in mano contro un mazzo bianco o che ha mostrato spazzate
  (`teme_spazzata`); con {U}{U} avversari stappati e contromagie viste lancia prima la carta meno cara, l'esca
  (`teme_contromagia`). Misurate: neutre contro sé stessa (50% su 300 partite), tenute perché contano contro un umano.
  Dai report dei tornei (blog Old School MTG, 2026-11-23): Bolt in faccia solo se letale col mana di adesso
  (`bolt_pagabili`), niente colpi a piccoli passi contro Mirror Universe stappato (`mirror_pronto`), niente
  rimozioni sulle creature avversarie in risposta a un Balance avversario se lei ne ha di più (`risposta_a_balance`),
  con Earthquake/Wrath in mano tiene le creature che morirebbero (`tiene_per_la_propria_spazzata`), contromagia
  solo sulle carte decisive se ne ha una sola (`politiche.vale_una_contromagia`), Disenchant/Shatter per `pericolo`.
  Le creature non passano più dal giro «altri permanenti» (prima così `teme_spazzata` non aveva effetto).
  Seconda tornata (report + mtg.wiki, 2026-11-23): Swords sulla propria creatura contro un danno letale in pila
  (`politiche.swords_per_salvarsi`), Mind Twist aspetta che l'avversario con poche carte si tappi, mulligan se la mano
  non ha i colori delle sue magie (`senza_colori`), creature nuove nella seconda fase principale se ha già attaccanti
  (`dopo_il_combattimento`), «draw-go»: Bolt in faccia a fine turno avversario contro chi non ha creature
  (`poche_creature`), rimozioni prima su chi ruba carte e sulle creature con un'aura (`politiche.valore_bersaglio`),
  Maze of Ith dopo i blocchi (`_maze_of_ith`), con Underworld Dreams Ancestral/Wheel come danni, Shatterstorm quando
  conviene, Twiddle sull'unico bloccante per chiudere. Sideboard: Shatterstorm, Control Magic, Karma, Circle.
  Banco (`strumenti/banco/banco.py N`, prima `sh strumenti/banco/vecchia.sh <commit>`; 4 mazzi di carte_base, previsione spenta, posti scambiati) contro la versione
  2026.11.14-5: 49,75% su 4000 partite = alla pari (contro sé stessa queste malizie non contano; servono contro
  l'umano). Con Wrath in mano NON tiene le creature: The Deck teneva le Serra Angel per sempre (-6%).
- Parametri (`ai/parametri.py`, `parametri.P`): i numeri delle decisioni (Bolt in faccia, Balance, Strip Mine, Chaos
  Orb, mulligan, scambi, Wrath, quando tenere {U}{U}). Allenamento dall'esperienza: `strumenti/banco/allena.py N
  nome=valore` (l'AI contro sé stessa con un parametro cambiato, posti scambiati, SEME per altri semi) e
  `strumenti/banco/osserva.py N` (errori ricorrenti: passa con carte lanciabili, non attacca senza bloccanti, muore
  con carte lanciabili in mano) e `guarda.py mazzoA mazzoB seme` (partita turno per turno). Risultati 2026-11-24:
  quasi tutti i numeri sono già al punto giusto (49-51%); `tieni_uu_solo_con_minaccia` = True (prima sviluppa una
  minaccia, poi tiene Counterspell per proteggerla) vince il 51,5% su 8000 partite. Wrath anche «urgente» (vita ≤ 8
  o colpo letale in arrivo) senza effetto misurabile, tenuto perché lo dice la wiki. Contro la versione
  2026.11.14-5 (commit ac94de0): 52,1% su 4000 partite. Le ultime varianti provate sono tutte alla pari.
- Maestro (`ai/maestro.py`, `/api/partite/{id}/maestro`, pulsante «🥋 Maestro» nel tavolo): gioca una mossa per l'umano
  su una copia (carte nascoste rimescolate, seme proprio: non tocca `partita.rng`) e la spiega con le regole dell'AI.
  Allenatore (`maestro.allenatore`, `/api/partite/{id}/allenatore`, pannello «🥋 L'allenatore»): prova ogni mossa
  possibile (attacchi, blocchi, magie, abilità, passa; una per descrizione) su `PROVE_ALLENATORE` copie
  `TURNI_ALLENATORE` turni avanti (max 4 s), punteggio = valuta + pericolo dei permanenti rimasti (`_valore`), e per
  ognuna dice vita tra 3 turni, vittorie/sconfitte nelle prove, cosa gioca l'avversaria, la lezione studiata
  (`LEZIONI` per carta), le carte che l'avversaria ha mostrato nelle partite precedenti (`Incontro.viste`) e il
  comando per il pulsante «Fai questa mossa».
- Dojo = Maestro Miyagi, tutto in uno (2026-12-09): pulsante «🥋 Dojo» nel tavolo (pannello «Maestro Miyagi» con
  l'allenatore, anche terre e scelte/mulligan con il loro comando), pagina `app/web/dojo.html` (i kata + «La tua
  strada»: `/api/dojo`), analisi a fine partita «🥋 Dove ho sbagliato?» (`/api/partite/{id}/analisi`,
  `maestro.analizza_partita`): `main.diario` tiene prima di ogni decisione dell'umano (gioca/attiva/attacca/blocca/
  passa/fine turno) la partita in pickle; l'analisi rigioca la mossa scritta (opzione «comando», via
  `regia.esegui_comando` sulla copia) e le alternative, errore se la migliore rende ≥ `SOGLIA_ERRORE` punti in più.
  Memoria in `data/dojo.json` (`app/dojo.py`): partite analizzate, errori per chiave (carta o attacco/blocco/
  passare), carte giocate da Marco. Il Maestro ricorda gli errori ricorrenti accanto ai consigli (`_ricordo`);
  l'avversaria usa le carte frequenti di Marco in `avversaria._viste` (impara il suo stile). Il Dojo artifact
  (`dojo/`) resta come copia; la pagina del gioco è generata da quella (`dojo.html` va aggiornata insieme).
- Tutto nel Maestro Miyagi (2026-12-14, Marco: «togli allenatore»): un solo pulsante «🥋 Maestro Miyagi» e un pannello
  con schede (`apriMaestro`): «Adesso» (`mosseDiAdesso`, l'ex allenatore: `/api/partite/{id}/allenatore`), «Dove ho
  sbagliato» (`analisiDojo` + replay), «La tua strada» (`laTuaStrada`, `/api/dojo`), «Kata ↗» (dojo.html). A partita
  finita il pulsante apre «Dove ho sbagliato». Nell'interfaccia la parola «allenatore» non c'è più.
- Dopo l'unione (2026.12.14-13), trovati provando il tavolo nel browser: (1) la scheda «Adesso» del Maestro Miyagi non
  finiva mai e bloccava il server (le richieste /api/ sono una alla volta): nelle copie di `previsione` l'avversaria
  del PC faceva la sua ricerca (`ai/ricerca.py`) a ogni mossa simulata. Ora `previsione.spenta()` spegne anche la
  ricerca, e `ricerca.spenta()` vale per thread (`ricerca.accesa()`; `ricerca.attiva` resta l'interruttore globale
  degli strumenti): lo studio a fine partita gira in un thread. Test: `tests/test_ricerca_per_thread.py`. (2) Atog
  e Chaos Orb con più voci nel menu: «Attiva» apriva il menu degli artefatti/bersagli e lo stesso clic lo richiudeva
  (il gestore dei clic sul documento vedeva un elemento già tolto dalla pagina: ora `isConnected`).
- Pila nel tavolo (2026-12-14): mini carte da sinistra (cima, «1° si risolve») a destra, bordo blu tua / rosso
  dell'avversaria, tipo (magia/abilità/innesco) e bersaglio «🎯», con `#aiuto-pila` che spiega l'ordine.
- Promemoria di sideboard (2026-12-14): `consigli.promemoria` nel pop-up tra le partite (`consiglio-sideboard` →
  `promemoria`): archetipo dell'avversaria (`consigli.archetipo`: The Deck, Robots, Zoo, Nero), lo studio del banco per
  i mazzi di Marco (`STUDI_SIDEBOARD`, famiglia dal nome: «dreams», «erhnam»; avvisa se mancano carte in sideboard) e lo
  storico del Dojo contro quel mazzo (le analisi salvano ora `mazzo` = `Incontro.mazzo_umano` e `avversaria`).
- «Rivedi la partita» (2026-12-14): `analizza_partita` ritorna anche `momenti` (per ogni decisione analizzata: tavolo
  breve, mano, vite, mossa fatta e migliore con punti e prove vinte/perse) e `svolta` (dove un'altra mossa vinceva più
  prove, o l'errore più grosso); nel pannello del Maestro «⚡ La svolta» e il pulsante «▶ Rivedi la partita»
  (`app.js` `rivediPartita`: Prima/Dopo/Prossimo errore). I momenti non vanno in dojo.json.
- Una sola mente che impara (2026-12-14, richiesta di Marco: Maestro e avversaria la stessa cosa, che impara dalle
  partite con lui): `ai/esperienza.py`. A fine partita l'analisi (`analizza_partita(..., impara=True)`) somma per ogni
  alternativa rigiocata quanto ha reso rispetto alla media, per chiave di mossa («gioca Lightning Bolt sull'avversario»,
  «attacca con Serra Angel», «blocca con X», «non attaccare», «passa», «terra X»); in `data/dojo.json` «esperienza».
  `previsione.migliore(..., contesto)` aggiunge `esperienza.spinta` (max `MASSIMO` 0.15, fiducia n/(n+5)) a ogni
  alternativa: sposta i casi incerti, non quelli chiari; l'allenatore la somma al punteggio e la dice (`nota`, «🧠»);
  la pagina Dojo mostra «Cosa abbiamo imparato insieme» (`riassunto()["imparate"]`). Sul PC lo studio parte da solo a
  fine partita in un thread (`main._studia_da_sola`, `STUDIO_AUTOMATICO`, spento nei test; il pulsante aspetta quello);
  nel browser (niente thread) solo con «Dove ho sbagliato?». Per questo `previsione.spenta` è per thread
  (`threading.local`) e `dojo.blocco` protegge la scrittura di dojo.json.
  Lo studio cede il passo al tavolo (2026.12.14-15: senza pause ogni richiesta durava fino a 10 volte tanto,
  il GIL): `previsione.cedendo(aspetta)` / `cedi()` a ogni passo delle prove, `main.tavolo_libero` (Event tolto da
  `_serializza` durante ogni richiesta /api/), `_aspetta_il_tavolo` non aspetta se è «Dove ho sbagliato?» ad aspettare
  lo studio (`studio_atteso`); i limiti di tempo usano `previsione.orologio()` (senza le pause). Test:
  `tests/test_studio_cede.py`.
- Studio di un mazzo (`strumenti/banco/studio.py mazzo.txt N`, rivedi.py, mani.py, debug.py): fa giocare il mazzo
  contro i mazzi del banco e lo confronta con la versione vecchia (VECCHIA=1). Sul mazzo Millstone Dreams di prova ha
  trovato: mulligan che ignorava Mox/Sol Ring/Fellwar (ora contano come fonti, serve una terra), Fellwar Stone non
  giocato subito, Moat non giocato contro le Factory (`_forza_terrestre` conta le terre che si animano), generico
  pagato con le Island, contromagia su un Bolt in faccia a vita piena (ora solo se il danno pesa). 39,7% → 42,7%.
- Dreams of the Sea (mazzo di Marco, `strumenti/banco/dreams_of_the_sea.txt`; carte_base ora ha Maze of Ith e Sindbad;
  Sindbad = abilità «sindbad» in abilita.py, l'AI la usa a fine turno avversario, con Field of Dreams solo se la
  cima è una terra o inutile, `politiche.sindbad_conviene`). Studio 2026-11-24 (CONTRO=, PARAM= in studio.py):
  pilota vecchio 20% → nuovo 52%; base: The Deck 80%, Zoo ~55%, Robots ~40%, Nero ~30%. Sideboard provata sulle
  stesse partite: contro Zoo/Nero −4 Millstone −2 Field −2 Sindbad +4 Erhnam +4 Juzám (66%, 42%); contro Robots
  −2 Field +2 Serra (52%); contro The Deck niente (REB 67%). `disenchant_pericolo` e `lotus_costo_min` provati e
  lasciati a 0 (peggioravano Dreams).
  Lista v2 (`dreams_of_the_sea_v2.txt`): −1 Mind Twist −2 Sindbad +1 Moat +2 Fellwar Stone, 55,1% contro 50,2% su
  2000 partite per versione (semi 7, 11, 13). Armageddon «da prigione» (`politiche.armageddon_prigione`, idea di Marco:
  mana dagli artefatti ≥ `armageddon_artefatti` e più dell'avversario) provato: alla pari. Sideboard v2: −2 Field
  +2 Serra contro The Deck/Zoo/Robots; contro Nero −4 Millstone −2 Field −2 Sylvan +4 Erhnam +4 Juzám.
  Side v2 ottimizzata (seme 21, 200 partite per prova): 2 Serra, 4 Juzám, 4 Erhnam, 2 Swords, 2 Ivory Tower,
  1 Armageddon. The Deck/Robots solo +2 Serra (81%, 64%); Zoo +2 Serra +2 Swords (70%); Nero trasformazione +2
  Swords (48%, base 40%). Peggiorano: Shatter/Disenchant contro Robots, Sindbad contro The Deck, Earthquake contro Zoo.
- Erhnamgeddon (mazzo su cui Marco vuole concentrarsi, 2026-12-09; base = lista vincitrice di Bogardan War,
  `strumenti/banco/erhnamgeddon.txt`; carte_base ha Birds of Paradise e Azure Drake). Correzioni: Birds conta come fonte
  nel mulligan, le creature con forza 0 non attaccano. Lista v2 (`erhnamgeddon_v2.txt`): −2 Azure Drake +2 Serra,
  52% contro 49% su 2000 partite (semi 7, 11, 13). Side (seme 21): solo contro Nero −1 Mind Twist +1 Balance (36→41%);
  REB contro The Deck 61→44%. `armageddon_forza`/`armageddon_margine` provati (3-5, margini): alla pari, lasciati.
  Il pulsante Giudice è stato tolto dal tavolo (Marco non lo usava); resta il comando «giudice <domanda>».
- Abilità con «Sacrifice an artifact / a creature» (Atog, 2026-12-14): la vista manda `sacrifica` per ogni abilità;
  il tavolo apre un menu sopra la carta con i tuoi artefatti/creature (`tipo_attuale` nella vista) e manda
  «attiva <id> <n> su <carta>»; esegui.py rifiuta
  una carta che non è tua invece di scegliere da sola (prima sceglieva l'artefatto meno caro).
- Chaos Orb animato (2026-12-14): l'evento «chaos_orb» porta `orb` e `colpito`, la vista li manda in `chaos_orb`;
  `app.js` `animaChaosOrb` (in `invia`, prima di `disegna` sul tavolo vecchio) fa volare l'immagine dell'Orb girando
  sulla carta colpita, che sparisce; `orbGiaVisti` evita di ripeterla (disegna segna quelli già sul tavolo).
  Attivando Chaos Orb il tavolo apre un menu con i permanenti dell'avversaria (più «Scegli un'altra carta sul tavolo»).
- Armageddon animato (2026-12-14): `_distruggi_tutti` (Wrath, Armageddon, Shatterstorm) scrive prima l'evento
  «spazzata» (carta, colpite); vista `spazzate`; `app.js` `animaSpazzate`: Wrath = `luceDivina` (luce dal cielo), Shatterstorm = `tempestaDiSchegge`
  (lampi e schegge), Armageddon = `esplosione`:
  lampo, onda d'urto, scritta, il tavolo (`main`, non il body: sposterebbe gli elementi fixed) trema, le terre volano via.
- Chi blocca chi (2026-12-14, Marco non lo capiva): dopo i blocchi ogni attaccante bloccato e i suoi bloccanti hanno
  lo stesso segno «⚔n» e colore (`coppieBlocco`, da `combattimento.blocchi`), note «blocca X» / «bloccato da Y» /
  «non bloccato» sulle carte e l'elenco nel banner (`descriviBlocchi`).
- Regia: con Field of Dreams in campo e Millstone pronto l'umano si ferma in ogni mantenimento
  (`millstone_con_cima_scoperta`); nel tavolo i pulsanti «Macina l'avversaria» / «Macina il tuo grimorio».
- Previsione (`ai/previsione.py`): nei momenti importanti l'AI confronta le alternative giocandole su copie della
  partita (pickle) 2 turni avanti con le regole normali per entrambi, carte nascoste rimescolate (non bara), max 1 s:
  attaccanti (regole, tutti, nessuno, solo i sicuri), bloccanti (anche sacrificio, scambio, blocco doppio) e
  giocate (`avversaria.giocate_possibili`: regole, passa, ogni magia lanciabile con i bersagli migliori, abilità)
  in fase principale, in risposta, prima/dopo i blocchi e a fine turno avversario (`_momento_importante`).
  Un'alternativa batte le regole solo con `MARGINE` (altrimenti il caso sceglie giocate cattive). `valuta`: vita
  propria concava (conta di più quando è poca), quella avversaria lineare, creature, permanenti, mano, terre.
  Spenta nei tornei simulati (`simulazione.gioca_da_sola`) e nei test (conftest; `test_previsione.py` la accende).
  `analizza_abilita` e `mana_prodotto` ricordano la lettura del testo (chiave nome, testo, tipo) per la velocità.
  Misure (banco con mazzi e posti scambiati): v2026.10.25-1 batte l'originale 62%; v2026.10.25-2 batte la -1 58%
  e l'originale 59% (le percentuali non si sommano: contro avversari diversi il vantaggio cambia).
- Chaos Orb: si risolve solo se l'Orb è ancora in campo. L'AI (`politiche._bersaglio_chaos_orb`) risponde all'Orb
  avversario distruggendolo col suo; altrimenti lo lancia sul permanente con `pericolo()` ≥ 6 (Sylvan Library, Moat,
  creature grosse o che rubano carte...). Mana insufficiente: il messaggio dice il colore che manca.
- Spaccaterre (Stone Rain, Sinkhole, Ice Storm, Strip Mine): `politiche.punteggio_terra` / `terra_da_distruggere`:
  Maze of Ith prima di tutto se l'AI ha creature, Library of Alexandria se l'avversario ha 6-7 carte in mano; poi le ultime fonti dei colori che l'avversario usa (simboli delle
  sue carte in campo e cimitero), bianco e blu pesano di più se l'AI ha creature (Swords, Wrath, Counterspell);
  poi terre utili (Library, Factory, Strip Mine) e doppie. Strip Mine solo con punteggio ≥ 6. Giocata di Marco contro The Deck (`strip_per_balance`): con Balance in mano, Strip Mine
  sulla propria terra se dopo Balance si paga ancora (Mox, Sol Ring), l'avversario perde ≥ 3 terre, il vantaggio
  di Balance è ≥ 4 e lei ha più mana da artefatti (non Lotus) di lui; intanto la politica di Balance aspetta.
  Scavenger Folk e creature che si sacrificano per distruggere un artefatto (`politiche.pronta_a_sacrificarsi`,
  `_sacrificio_in_combattimento`): l'AI blocca l'attaccante libero più forte (non travolgere) e prima dei danni si
  sacrifica sull'artefatto più pericoloso; fuori dal combattimento solo con `pericolo` ≥ 6.
- L'AI decide le magie in `ai/politiche.py` (POLITICHE per nome carta, anche Dark Ritual solo se sblocca una carta, Balance se
  conviene, Earthquake/Hurricane, Unsummon/Boomerang sugli attaccanti) e le abilità di utilità in `scegli_abilita`. I permanenti si lanciano sempre, ma le loro abilità (tranne quelle di mana) non sono attive.
- Bersagli: stringhe `"giocatore:<nome>"` o `"carta:<id>"`, risolte con `Partita.risolvi_bersaglio`. Se alla
  risoluzione il bersaglio non è più valido la magia non ha effetto. Dopo ogni risoluzione girano `azioni_di_stato`
  (creature con danni letali al cimitero). A fine turno danni e bonus "fino alla fine del turno" si azzerano.
- Combattimento (`engine/combattimento.py`): l'attivo dichiara gli attaccanti con priorità e pila vuota; al doppio
  passaggio il difensore dichiara i bloccanti (saltato se non può bloccare); al doppio passaggio successivo danni
  simultanei; poi la fase finisce. Più bloccanti sullo stesso attaccante: danno letale a ciascuno in ordine, il resto
  all'ultimo. Un attaccante bloccato non colpisce il giocatore (salvo travolgere).
- Parole chiave lette dal testo Oracle (`stato.parole_chiave_da_testo`, `Carta.ha("flying")`): volare, raggiungere,
  passaterre, difensore, cautela, rapidità, travolgere, attacca per primo (due passi di danno, con priorità in mezzo),
  protezione da un colore o dagli artefatti. Colori di una carta = simboli colorati del costo (`Carta.colori`); `Carta.protetta_da(fonte)`
  vale per bersagli (`bersaglio_legale(..., fonte)`), danni (prevenuti in `infliggi_danno` e in combattimento) e blocchi.
- Abilità attivate (`engine/abilita.py`): riconosce dal testo Oracle «{costo}: <nome> gets +X/+Y until end of turn.»
  e «{costo}: <nome> deals N damage to any target / target creature / target player.». Vanno in pila
  (`OggettoPila.abilita`); la carta resta in campo. Una riga con frasi in più (es. Dragon Whelp) NON è riconosciuta:
  meglio non attivarla che attivarla male.
- Banding: `Combattimento.bande`; chi blocca un membro blocca tutta la banda (`dichiara_bloccanti` espande i blocchi).
  Nel passo di danno i danni dei bloccanti si calcolano una volta per bloccante. Con banding coinvolto la divisione
  la fa chi controlla la creatura con banding: per chi è in `Partita.scelte_manuali` (l'umano, impostato dall'API)
  con una Scelta di tipo "danni" (`combattimento.assegna_danni`, comando «danni [n] su <creatura>»); per l'AI in
  automatico (`_assorbitore`). `Combattimento.assegnazioni` e `passi_fatti` permettono di riprendere il passo di
  danno dopo la scelta. In difesa niente travolgere oltre i bloccanti.
- Rigenerazione («{B}: Regenerate X.»): l'abilità dà uno scudo (`Carta.scudi_rigenerazione`) fino a fine turno.
  `azioni.distruggi` lo consuma: niente danni, tappata, fuori dal combattimento (un attaccante resta bloccato).
  Sacrificio e costituzione 0 usano `rigenerabile=False`.
- Incantesimi (`engine/statici.py`): aure «Enchant creature» con «Enchanted creature gets +X/+Y [and has ...]» o
  «has <parole chiave>», e globali «<Colore> creatures get +X/+Y.». Le aure si lanciano bersagliando una creatura
  (`Carta.attaccata_a`); i bonus statici vanno in `statico_forza/statico_costituzione/parole_extra`, ricalcolati
  da `statici.aggiorna` dentro `azioni_di_stato` (che ora ripete i controlli finché qualcosa cambia).
  Abilità di un'aura su «Enchanted creature» (Firebreathing): `AbilitaAttivata.su_incantata`.
- Carte aggiunte il 2026-11-23: Underworld Dreams (in `azioni.pesca`, danno subito senza pila), Shatterstorm, Twiddle
  (tappa se stappato, altrimenti stappa), Maze of Ith (abilità «labirinto», bersaglio «attaccante», `Carta.labirinto`
  fino a fine turno: niente danni da combattimento fatti o subiti). Shahrazad è tra le bandite (Marco: non la giochiamo).
- Carte di Millstone Dreams: Millstone (abilità «macina», `azioni.macina`), Mirror Universe («scambia_vita»,
  `solo_nel_mantenimento`, bersaglio «avversario»), Chaos Orb (il lancio fisico è reso come «distrugge un permanente
  a scelta, poi Chaos Orb»: `abilita.py`, tipo «chaos_orb»), Fellwar Stone (`mana.fonte_in_partita`: colori delle
  terre avversarie), Recall (`continua_recall`, `Effetto.rimuovi_dal_gioco`), Sylvan Library (innesco «sylvan»:
  pesca sempre 2 in più, poi per 2 carte pescate nel turno — `Carta.pescata_nel_turno` — «in_cima» o
  «tieni_pagando» 4 vita; scelte «azione:id» in `rispondi_scegli`), Field of Dreams (la vista mostra la cima dei
  grimori, `cima`; l'AI con Field of Dreams in campo usa Millstone come «Conceding Dreams» di Wak Wak:
  `politiche.bersaglio_millstone` macina l'avversario solo se la sua cima gli serve, altrimenti sé stessa se la
  propria cima è inutile; prima ancora la «mossa disperata» di Marco, `mossa_disperata`: creatura avversaria
  pericolosa, nessuna risposta in mano e due carte inutili rimesse in cima con Sylvan (`Carta.nota_in_cima`) →
  macina sé stessa per pescare una risposta); contro chi non ha più fonti di mana in campo (`_carta_utile`) la mira si capovolge:
  gli servono solo terre, fonti di mana e magie a costo 0, quindi si macinano quelle e gli si lasciano in cima le magie, incantesimi del mondo (ne resta uno, il più recente, in `_un_giro_di_controlli`).
- Liste incollate da TCDecks: `mazzi.analizza_testo` salta «Tipo [N]», «Deck Name:», «X playing Y Position: N» e
  mette in sideboard le carte oltre il totale delle sezioni.
- Regole di singole carte (`engine/speciali.py`): Moat, Ali from Cairo, Juggernaut, Kird Ape/Sedge Troll,
  Sengir Vampire (innesco in pila, effetto «segnalino_su_se»), Triskelion. Segnalini +1/+1 (`Carta.segnalini`), animazione
  (`Carta.animata`, Mishra's Factory), danni tracciati per fonte (`danneggiata_da`), `danni_a_giocatore` /
  `danni_a_creatura` (Hypnotic Specter, Ali). Scelte tra carte: `azioni.scegli_o_decidi` (Scelta "scegli" per
  l'umano, `avversaria.scelta_automatica` per l'AI): The Abyss, Erhnam Djinn, Disrupting Scepter.
- Abilità innescate (`engine/inneschi.py`): mantenimento / pescata / fase finale / entrata in campo, con le frasi
  elencate nel docstring. `azioni.metti_inneschi` le mette in pila a inizio fase (prima quelle dell'attivo).
  «that player» = chi era di turno quando è scattata (`OggettoPila.giocatore_del_turno`).
  «...unless you pay {..}» crea una `Partita.scelta`: finché non si risponde (`azioni.rispondi_scelta`, comandi
  «paga» / «non pago») nessuno può fare altro. L'AI decide in `avversaria.decidi_scelta`.
  La regia non ferma l'umano per un innesco in pila se non può rispondere.
- Regia: l'umano si ferma anche per dichiarare attaccanti/bloccanti e, dopo i blocchi, se ha un istantaneo lanciabile;
  nel turno avversario anche dopo la dichiarazione degli attaccanti (prima dei blocchi) e nella fase finale, se ha
  qualcosa da usare (`ha_istantanei`), e nel proprio mantenimento se ha Mirror Universe pronto
  (`ha_abilita_del_mantenimento`). Quello che mette in pila l'umano si risolve da solo. Nel tavolo
  (`bottoniAbilita`): «Anima Mishra's Factory per bloccare» quando ti attaccano, «Usa Mirror Universe» nel
  mantenimento; Millstone dal menu della carta su avversaria o su di sé.
- Scarto a fine turno (`azioni._scarta_fino_a_sette`): l'AI scarta da sola, l'umano con Scelta "scegli" e seguito
  "fine_turno" che fa ripartire `passa_fase`. La vista dà per le carte dell'umano in campo `mana`/`mana_ora`:
  il tavolo fa tappare scegliendo il colore («tappa <id> per <colore>»), `lancia` usa prima la riserva.
  `regia.suggerimento` aggiunge al messaggio cosa può fare adesso.
- Terminologia 93/94: "rimosse dal gioco" (non esilio), niente fase di cleanup separata. Mana burn: solo come opzione.
- Il motore è deterministico dato un `seed`: i test devono passare il seed.

## Aggiornamenti del 2026-10-23
- Testo Oracle attuale di Scryfall («Sacrifice this artifact», «This land becomes», «enters», promemoria tra parentesi):
  `database.cerca` lo riporta alla forma classica con `testo_classico` (nome della carta, «enters the battlefield»,
  senza promemoria), che è quella riconosciuta dalle espressioni regolari del motore. Test con i testi veri:
  `tests/test_testo_oracle_attuale.py`. `cerca` ripara anche i nomi rovinati («JuzÃ¡m») e accetta i nomi senza accenti.
- Codice Scryfall di Summer Magic: `sum` (non `psum`, che non esiste).
- Vista: `bersagli` (carte in mano) e `attivabili[].bersagli` = SOLO i bersagli legali adesso; il tavolo evidenzia
  quelli e non accetta altro; con un solo bersaglio legale un'abilità lo sceglie da sola (pompa di Mishra's Factory).
  Un'abilità con bersaglio ma senza bersagli legali non è «ora».
- Riquadro della giocata avversaria: «Puoi lanciare ora» (non «Rispondi con»); Disenchant/Shatter/Stone Rain/Terror
  solo con un bersaglio dell'avversaria (`risposta` nella vista, `_SOLO_CONTRO_AVVERSARIA`).
  Dal 2026-10-24, con una giocata avversaria in pila, solo se colpiscono la sua fonte o un suo bersaglio
  (Disenchant non compare contro Sedge Troll solo perché c'è un Sol Ring avversario; dalla mano resta lanciabile).
- Sylvan Library dell'umano: Scelta tipo "sylvan" in due fasi (pesca sì/no; poi scelta COMPLETA `rispondi_sylvan`
  con `tieni` e `in_cima`, la prima di `in_cima` finisce in cima). Vite controllate (si paga solo se bastano).
  Comandi «sylvan pesco | non pesco | tieni <carte> cima <carte>». Pop-up `#popup-scelta` con Indietro/Conferma.
- Regrowth: pop-up del tuo cimitero (scelta, Indietro = annulla il lancio, Conferma).
- Chain Lightning e Divine Offering registrate. Copia di Chain Lightning: Scelta "chain" per l'umano
  (`rispondi_chain`, comando «chain copia su <bersaglio>» / «chain non copio»), l'AI sceglie da sola
  (`avversaria.bersaglio_copia_chain`). La copia è un `OggettoPila(copia=True)`: risolta o neutralizzata sparisce.
- Mirror Universe (e ogni abilità «Activate only during your upkeep»): la regia faceva scorrere da sola il mantenimento
  dell'umano, quindi non si poteva mai attivare. Ora `regia._deve_fermarsi` si ferma nel TUO mantenimento solo se
  `abilita_del_mantenimento` ne trova una attivabile adesso; nel turno avversario e senza la carta scorre come prima.
  Test dal tavolo: `tests/test_mirror_universe_tavolo.py`.
- Mazzo Mononero: Royal Assassin (`distruggi` con bersaglio `creatura_tappata`, ricontrollato alla risoluzione; l'AI
  lo usa sulla creatura tappata avversaria più forte), Drain Life (`Effetto.x_colore="B"`: in `costo_di_lancio` la X
  diventa mana nero; vita guadagnata = danni, al massimo la vita del giocatore prima dei danni o la costituzione),
  Underworld Dreams (innesco «Whenever an opponent draws a card», momento `pesca_avversario`, messo da `azioni.pesca`
  una volta per carta; «that player» = chi ha pescato, `giocatore_del_turno`). Analisi mazzo: avviso «non contiene
  terre». Test: `tests/test_mononero.py`.

- Nevinyrral's Disk (2026-10-24): «NAME enters the battlefield tapped.» (`speciali.entra_tappata`, usata da
  `_entra_in_campo`) e abilità `distruggi_tutto` («Destroy all artifacts, creatures, and enchantments.»: anche se stesso,
  Factory animata sì, terre no, rigenerabile; `azioni.colpita_dal_disco`). AI: `avversaria.disco_da_far_saltare`, valutata
  PRIMA delle magie (non distrugge ciò che ha appena lanciato): salta se l'avversario perde almeno 4 punti in più
  (`_peso_per_il_disco`) o se le sue creature bastano a ucciderla e lo scambio è alla pari; le creature che possono
  rigenerarsi non contano, e `da_rigenerare` le rigenera in risposta a un Disco (anche il suo). Test: `tests/test_nevinyrral.py`.
- «Non hai abbastanza mana»: se un colore del costo non ha nessuna fonte usabile adesso (né riserva), il messaggio lo
  dice (`validazione._colori_mancanti`, anche per le abilità). Test: `tests/test_messaggi_mana.py`.
- Maze of Ith (2026-10-24): abilità `labirinto`, bersaglio `creatura_attaccante`; alla risoluzione stappa e mette
  `Carta.senza_danni_da_combattimento` (azzerato a fine turno); `combattimento._passo_di_danno` scarta i danni dati e
  ricevuti da quella creatura (i danni non da combattimento restano). AI (`avversaria.labirinto_da_usare`, in difesa,
  dopo i blocchi): sull'attaccante libero più forte (forza > 0), altrimenti per salvare un bloccante che morirebbe senza
  uccidere; `scegli_bloccanti` non fa blocchi-sacrificio se Maze stappata ferma il più forte. Analisi mazzo: una terra
  senza mana va bene se il motore capisce tutte le sue righe. Regia: `ha_istantanei` conta un'abilità con bersaglio
  solo se ha un bersaglio legale (`_ha_un_bersaglio`). Test: `tests/test_maze_of_ith.py`.
- Fase di stap (2026-10-24): `passa_fase` al nuovo turno stappa e passa subito al mantenimento, nessuno riceve la
  priorità (si ferma solo se c'è già qualcosa in pila o una scelta). Test: `tests/test_stap.py`.
- «Annulla mossa» (2026-10-24): `main.annullabili[id]` = fino a `MAX_ANNULLABILI` (20) copie pickle dell'Incontro prese
  prima di ogni comando dell'umano che ha aggiunto eventi (mosse rifiutate e domande no). `/api/partite/{id}/annulla`
  ripristina sul posto (`inc.__dict__`, lo stesso oggetto può stare in un torneo) e scrive «Tu annulla la mossa ...».
  Solo in memoria (un riavvio le cancella); svuotata a `/prossima`, `/sideboard` e quando un incontro di torneo finisce.
  `partita.rng` è nello stato: rigiocando la stessa mossa esce lo stesso risultato. Tavolo: pulsante «↶ Annulla mossa»
  nell'intestazione, Ctrl+Z / Cmd+Z, e lo stesso pulsante nell'animazione di fine partita e nel consiglio di sideboard
  (che coprono l'intestazione). Test: `tests/test_annulla.py` e scenario «annulla» in `tools/prova_browser`.

## Avversaria esperta (2026-10-24)
- Regole nuove (`ai/avversaria.py`, `ai/politiche.py`): Balance (`esito_balance` ≥ 4, +10 se le creature avversarie
  la ucciderebbero), Earthquake (`terremoto`: X letale se lei sopravvive, altrimenti il più piccolo X che uccide molto
  più di là, restando sopra 5 vite), Dark Ritual (`rituale_utile`: solo nella sua fase principale e solo se sblocca un
  permanente da 3+), Armageddon solo se avanti di 3+ forza con almeno gli stessi acceleratori, Scavenger Folk (e ogni
  «distruggi artefatto» attivato) sul miglior artefatto avversario, Strip Mine solo se non resta indietro col mana.
  City of Brass: `_lancia`/`_attiva` non pagano mai se il dolore la ucciderebbe; Millstone e Library solo sopra 5 vite.
  Contromagie: Birds/acceleratori e la prima minaccia si giocano anche tenendo Counterspell (`lascia_contromagia`).
  Bolt in faccia (istantaneo) solo alla fine del turno avversario; Chain Lightning (stregoneria) nella sua principale.
  Mulligan: una terra + due acceleratori da 0-1 si tiene. Scarto: con meno di 5 terre in campo tiene le terre.
  Attacco: `_trattieni_difensori` non lascia passare un contrattacco letale (se morirebbe comunque, attacca).
- Ricerca (`ai/ricerca.py`): attacchi (`attacco_da_esperta`), blocchi (`blocchi_da_esperta`) e le giocate con
  `pensaci=True` (politiche, abilità di utilità, Bolt, Disk, creature e permanenti) si provano giocando in anticipo
  `PROVE` (10) seguiti di `TURNI_AVANTI` (6) turni con le regole per entrambi, poi `valuta`. Non bara: in ogni prova
  mano avversaria e grimori sono rimescolati (`_immagina`); seme dallo stato (stessa posizione = stessa scelta, serve
  ad «Annulla mossa»); la partita vera non si tocca. Si cambia dalle regole solo con `MARGINE` (0,05) di vantaggio.
  Spenta in `simulazione.gioca_da_sola` (tornei simulati) e dentro le prove (`ricerca.spenta()`). Circa 1 s a
  decisione su questo PC: il tavolo mostra «L'avversaria sta pensando…» (`#pensiero`) se una mossa tarda 0,5 s.
- `analizza_abilita` e `mana_prodotto` ricordano il risultato per (nome, tipo, testo): erano il 40% del tempo.
- Misura: `tools/sfida_ai/sfida.py` (prima `fotografa` la versione di confronto, poi partite duplicate in parallelo).
  Test: `tests/test_avversaria_esperta.py` (15 mutazioni provate, tutte prese).

## Allenatore (2026-10-26)
- `app/allenatore.py`: con `Incontro.allenamento` acceso, `/comando` passa prima da `allenatore.esamina`. La «mossa da
  esperta» è quella di `avversaria.agisci` al posto dell'umano, letta spiando le funzioni del motore (`_spia`: registra
  solo la prima decisione presa SU QUELLA copia, non quelle delle prove della ricerca). Tua mossa e sua si confrontano
  con `ricerca.valori` (stesse posizioni, prova per prova): ti ferma se la differenza è ≥ `SOGLIA` e costante
  (`_confronto`, `T_MINIMO`; nel dubbio altre prove). Errori sicuri (`_errore_sicuro`: terra dimenticata, letale mancato,
  magia dannosa su di te o sulle tue carte, blocco che ti fa morire) fermano anche con differenze piccole, e allora
  senza barre se le prove non mostrano il vantaggio. Le lodi solo per mosse attive e ≥ `SOGLIA_LODE`.
- Non bara: `_pubblica` ordina per id mano avversaria e grimori prima di ogni ragionamento (test
  `test_non_dipende_dalle_carte_nascoste`); delle carte avversarie usa solo `Incontro.viste`.
- Fermata: la mossa NON si esegue, il tavolo mostra `#allenatore-ferma` («Fai come dico io» = `comandi` con
  `forza: true`; «Gioco la mia» = stesso testo con `forza`; «Ci ripenso»). `Incontro.fermata` + `_chiudi_fermata` scrivono
  in `note_allenatore` seguito/ignorato/ripensato → `/allenatore/pagella`, mostrata a fine partita prima della sideboard.
- Consigli da pro a regole fisse (`_trucchi`, `_attenzioni`), mostrati in `#nota-allenatore`. `_mana_aperto` conta le
  fonti stappate anche di chi non ha la priorità (`fonti_di_mana` conta solo per chi ce l'ha).
- `app/sapere_da_pro.py`: `CONSIGLI_CARTE` (strategia, testi Oracle controllati) e `guida_mazzo` (tipo, piano, mulligan,
  carte chiave) per `/allenatore/mazzo`. Endpoint: `/allenatore` (POST acceso/spento), `/allenatore/consiglio`.
- Rivolgersi all'utente in forma neutra (niente «dimenticata», «attenta»). Test: `tests/test_allenatore.py`
  (10 mutazioni provate, tutte prese).
- Da campione (2026-10-26, «un coach come un campione del mondo»): oltre alla mossa dell'esperta prova TUTTE le mosse
  sensate (`_candidate`: terre, magie con i bersagli migliori e la X giusta, abilità, attacchi, blocchi, fine turno).
  `_migliore`: la tua e quella dell'esperta con `PROVE` (16), le altre con `PROVE_LARGHE` (6) e solo le promettenti
  al secondo giro; un'altra batte l'esperta solo con `MARGINE_CAMPIONE` e `T_MINIMO`. Allora «giocata da campione» nel
  perché, o «Mossa da campione!» se è la tua. L'analisi di una posizione si ricorda (`_ANALISI`, chiave `_impronta`
  con sola informazione pubblica): «Ci ripenso» e «Cosa farebbe un pro?» non rifanno le prove. Circa 1,5 s a mossa.
  Lettura della mano (`lettura_mano`, dal registro: eventi «turno», «terra», «pesca»): se nel suo ultimo turno lei non
  ha giocato terre, le carte di allora non sono terre (`ricerca._immagina(..., senza_terre)`; l'AI non la usa: le sue
  scelte non cambiano). Lettura della partita (`lettura_partita`, campo `lettura` di `/allenatore/consiglio`, «🧠 Come
  la vedo» nel pannello): chi attacca e chi difende (turni per uccidere), carte in mano, terre saltate, conto delle
  sue carte già usate (ristrette da `regole_swedish.json`, quattro copie) e di quelle viste nelle partite prima.
  Il giudizio delle prove dell'allenatore è diverso da quello dell'AI in due punti (parametri di `ricerca.valori`):
  `peso_terra_in_mano` 0,5 (per `valuta` una terra in mano valeva più di una in campo: tenerla sembrava meglio) e
  `orizzonte_fisso` (turni contati da PRIMA dell'opzione: «fine turno» faceva scorrere anche il turno di lei e veniva
  giudicata un turno più avanti). L'AI ha ancora gli stessi due difetti (default invariati): correggerli cambia il suo
  gioco, va misurato con `tools/sfida_ai`. Gli errori sicuri vengono prima delle prove anche quando la ricerca
  preferisce la tua mossa. Lettura: chi uccide in più di `TURNI_DI_PRESSIONE` (6) turni non ha vera pressione.

## Richieste del 2026-10-28
- Field of Dreams è BLU ({U}). Il database diceva {W} perché `main.py` a ogni avvio ricaricava `carte_base.json`
  (dati di prova scritti a mano) SOPRA i dati di Scryfall di 119 carte. Ora `carica_carte_base` usa
  `database.salva(..., sopra_scryfall=False)`: aggiunge le mancanti, non tocca quelle con `set_codici`. Le 119 carte
  sono state riprese da Scryfall (il motore le legge come prima: confrontate costo, tipo, F/C, mana, abilità,
  inneschi, statici, parole chiave) e il costo corretto nelle partite salvate. Non fidarsi della memoria per i costi:
  controllare il database o l'immagine della carta.
- Chaos Orb: alla risoluzione, se l'Orb non è più in campo non succede niente («If Chaos Orb is on the battlefield»,
  `azioni._risolvi_abilita`). AI: `avversaria.orb_da_lanciare` (chiamata in `agisci` dopo Maze of Ith): in risposta
  al Chaos Orb avversario su un suo permanente lo lancia sull'Orb avversario (se il suo vale almeno quanto il miglior
  permanente avversario, altrimenti su quello); se il suo Orb sta per andarsene (bersaglio avversario o Disco in pila)
  lo usa subito; nella sua principale sui permanenti con `politiche.valore_per_orb` ≥ `SOGLIA_ORB` (Sylvan Library,
  Library of Alexandria, Moat... in `VALORE_PER_ORB`, senza ricerca; creature forza 3+ con la ricerca).
  Test: `tests/test_chaos_orb.py` (8 mutazioni provate, tutte prese).
  Dal 2026-11-07 (Marco: «non ha lanciato chaos orb sulla mia mishra»): `valore_per_orb` dà a Mishra's Factory (ogni
  terra con abilità «anima», anche animata) 2×forza+2 = 6, quindi nella sua principale la colpisce (con la ricerca);
  in difesa, se gli attaccanti che passano la uccidono (`avversaria.attaccanti_liberi`: non bloccati, o prima dei
  blocchi non bloccabili da nessuna sua creatura), lancia l'Orb sul più forte di loro.
- Campione: `festaCampione` in `comune.js` (trofeo, «CAMPIONE!», fuochi, coriandoli; stile `#festa-campione`). Nel
  tavolo al posto della vittoria se `incontro.torneo_vinto` (`main._torneo_vinto`: finale vinta dall'umano); nella
  pagina del torneo (`campione_umano`) la prima volta, se il tavolo non l'ha già mostrata (localStorage `festa-<id>`).
- TCDecks nel torneo e import ogni 15 giorni all'avvio: TOLTI il 2026-10-29 (vedi `app/torneo.py` sopra).
- Intro all'apertura (`app/web/intro.js`, stile `#intro`): Juzam Djinn disegnato in SVG che sale dal fumo e fa
  dondolare i cinque Mox (pendoli SMIL, vanno anche su Safari); una volta per sessione (sessionStorage `intro-vista`),
  non con `?incontro=`; un tocco la salta, sparisce da sola dopo 7 s.
- Su iPhone il tavolo è più largo dello schermo (pagina ~510 punti, visibili 390): i riquadri a schermo intero
  (`#fine-partita`, `#festa-campione`, `#intro`) usano `sulloSchermoVisibile` (comune.js, visualViewport) e dentro
  unità cqw/cqh (`container-type: size`), non vw/vh.
- Cartella (2026-10-28): il gioco sta in `C:\Progetti\OldSchoolArena` (prima annidato in
  old-school-arena\old-school-arena\old-school-arena dentro un altro progetto, eliminato su richiesta). Collegamenti
  «Old School Arena» e «Old School Arena (iPhone e iPad)» nella cartella e sul Desktop con `icona.ico` (Juzam con i
  Mox, rifatta da `tools/crea_icona.py` col Python di sistema: Playwright + Pillow). Entrambi i .bat lanciano
  `python -m app.avvio`. Se si sposta la cartella, ricreare `.venv`.

## Richieste del 2026-10-29
- Sylvan Library dell'umano: le due carte in più si pescano SUBITO e si apre il pop-up con le carte pescate nel turno
  (`azioni._sylvan_pesca`); «peschi due carte in più?» (fase "pesca") resta solo se pescare può far male
  (`_sylvan_da_chiedere`: grimorio con meno di 2 carte, o un innesco «pesca_avversario» come Underworld Dreams).
  Pop-up (`disegnaSylvan` in app.js): clicchi le carte che TIENI, la prima gratis, ogni altra −4 vite; le altre tornano
  in cima (con due, «Scambia l'ordine»). Il comando inviato è lo stesso di prima («sylvan tieni … cima …»).
- Recall: la scelta «riprendi» apre il pop-up del tuo cimitero (`disegnaRiprendiDalCimitero`, Conferma = «scelgo <id>»);
  la vista manda `dal_cimitero` per le Scelte "scegli" con tutte le candidate nel tuo cimitero. Regrowth aveva già il
  suo pop-up al lancio. `regia.suggerimento` non dice più «paga»/«non pago» per Sylvan e Chain Lightning.
  Prove nel browser: scenari «regrowth», «recall», «sylvan» in `tools/prova_browser/prepara.py`.
- iPhone: la pagina era larga 510 punti per i due menu dei mazzi su una riga; sotto 600px vanno a capo e il banner del
  turno sta su una colonna (blocco «iPhone in verticale» in fondo a `stile.css`). Poi risolto anche il resto, vedi sotto.
- Crumble («non funziona»: non era registrata, quindi non si poteva lanciare). Ora in `carte_implementate.py`: distrugge
  l'artefatto senza rigenerazione e la vita (costo di mana convertito) va a CHI LO CONTROLLAVA, non a chi lancia.
  AI: `distruggi_permanente`, sideboard con 2+ artefatti avversari. Test: `tests/test_crumble.py`. Nei mazzi salvati
  restano non lanciabili: Psychic Purge, Desert Twister, Power Sink, Twiddle, Hurkyl's Recall, Mana Short, Transmute
  Artifact (e in sideboard Tsunami, Tranquility, Shatterstorm).
- Veleno: `Giocatore.veleno`, innesco «Whenever NAME deals damage to a player, that player gets N poison counter(s)»
  (momento `danno_giocatore`, anche verso chi la controlla; effetto «veleno»); con 10+ si perde in
  `controlla_sconfitte`. Vista `veleno`, nel tavolo «☠ n/10» nella scheda del giocatore; `ricerca.valuta` conta un
  segnalino come 2 vite. Serpent Generator no (il motore non crea pedine). Test: `tests/test_veleno.py`.
- Time Vault: entra tappato, `speciali.non_si_stappa` nello stap, abilità `turno_extra`; a inizio turno con il Vault
  tappato l'umano sceglie (Scelta "salta_turno", comandi «salto il turno» / «gioco il turno», pulsanti nella barra),
  l'AI gioca sempre il turno. Turni extra: `azioni._prossimo_turno` / `_inizia_turno`; `Partita.turno_normale` fa
  riprendere l'ordine giusto (un turno extra preso nel turno avversario = due turni di fila). Twiddle: se il bersaglio
  è tappato lo stappa, altrimenti lo tappa; l'AI lo usa per stappare il suo Time Vault. Test:
  `tests/test_time_vault_twiddle.py`. Desert Twister (distruggi un permanente) registrata.
- 5+ Counterspell dell'avversaria: la lista salvata «Twiddle Vault» aveva la sideboard raddoppiata (30 carte, 6
  Counterspell + 2 nel mazzo) e la sua sideboard le portava dentro. Ora `main._carica_lista` passa la sideboard da
  `mazzi.sideboard_nei_limiti` (copie oltre 4, o 1 per le ristrette, contando il mazzo, tolte). `analizza_testo`:
  «Sideboard [15]» (TCDecks) apre la sideboard (prima era contata come sezione del mazzo). Test:
  `tests/test_limiti_copie.py`. La lista salvata non è stata toccata: va corretta dall'editor.
- Mazzo Twiddle Vault completo (`tests/test_twiddle_vault_mazzo.py`): Hurkyl's Recall (artefatti che il giocatore
  POSSIEDE, anche controllati dall'altro), Mana Short (tappa le terre, svuota la riserva; AI nel tuo mantenimento),
  Transmute Artifact (seguito "transmute": sacrificio con `scegli_o_decidi` azione «sacrifica», poi
  `cerca_nel_grimorio(filtro=, seguito=)` che lascia la carta nel grimorio e passa l'id, poi Scelta "paga" con
  `dati["seguito"]` per la differenza: `rispondi_scelta` riprende il seguito con paga True/False).
  Mana Vault: innesco «you may pay {4}. If you do, untap NAME» (`stappa_se_paga`, Scelta "paga"; l'AI paga solo con
  8+ mana disponibile) e «if NAME is tapped» (`Innesco.se_tappata`). Guardian Beast: `speciali.indistruttibile`;
  `distruggi(..., sacrificio=True)` per sacrifici e regole (costituzione 0, aure, incantesimi del mondo), che
  l'indistruttibilità non ferma. Pedine: `Carta.pedina`, abilità «Create a N/N colorless X artifact creature token.
  It has "..."» (tipo `pedina`, testo con il nome della pedina); fuori dal campo spariscono in
  `_un_giro_di_controlli`; nel tavolo solo faccia testuale. Banner: «Ora puoi usare» conta anche le abilità in campo.
  Prove nel browser: scenari «veleno», «vault», «serpente».
- iPhone, il tavolo (blocco «iPhone in verticale, il tavolo» in fondo a `stile.css`, `@media (max-width: 600px),
  (max-height: 500px)`): con la pagina alta quanto lo schermo le file uscivano dal loro spazio e finivano sotto il banner
  (carte in campo non toccabili). Ora sul telefono la pagina scorre (`main` senza `container-type: size`, `--h: 82px`);
  durante la partita l'intestazione è titolo + «☰ Menu» (`#apri-menu`, `body.menu-aperto`, si richiude toccando un
  comando) + «↶»; banner con chi gioca, solo la fase attuale, cosa fare in 2 righe e i pulsanti; vite/mano/grimorio/
  cimitero in una striscia sopra ogni campo. Prova: `tools/prova_browser/iphone.py` (iPhone 13, SE, orizzontale:
  niente sbordo, nessuna carta coperta dal banner, tocco su Serpent Generator, menu). PC e iPad invariati (impagina.py).
- 20 carte dei mazzi salvati (`tests/test_carte_mazzi_salvati.py`): Sol'kanar (innesco «magia_<colore>» al lancio,
  `azioni.inneschi_di_lancio`), Spirit Link (vita subito, `_legame_spirituale`), Psychic Purge (`scarta(...,
  causato_da=)`: Mind Twist, Wheel, Hypnotic Specter, Disrupting Scepter → azione «scarta_per_avversario»), Ankh of
  Mishra (momento «terra_entra» in `_entra_in_campo`), Elves of Deep Shadow (mana con danno nella stessa riga),
  Paralyze (tappa all'ingresso, `speciali.resta_tappata`, `_inneschi_paralisi` → Scelta "paga" di chi controlla la
  creatura, effetto «stappa_incantata_se_paga»), Hell's Caretaker (abilità «rianima», bersaglio
  «creatura_tuo_cimitero», pop-up del cimitero nel tavolo con `titoloCimitero`), Tsunami/Tranquility/Shatterstorm,
  City in a Bottle (`app/engine/arabian_nights.py`, sacrificio in `_bottiglia`, divieto in
  `validazione.vietata_da_bottiglia`), Gloom (`costo_di_lancio(..., partita)` e `costo_abilita`), Lifeforce (abilità
  «neutralizza», bersagli «magia_<colore inglese>»), Meekstone, Abomination (`combattimento._abominio` subito dopo i
  danni), Control Magic (`Carta.rubata_da`, `_controllo_delle_aure` nelle azioni di stato), Argothian Pixies,
  Tormod's Crypt («svuota_cimitero»), Power Sink (Scelta "paga" del controllore della magia, seguito "power_sink"),
  Beasts of Bogardan (`_SE_AVVERSARIO`). Difetto trovato: `abilita._PARTE` non leggeva costi come «{G}{G}:» (più
  simboli senza virgola) e quelle abilità erano ignorate. AI: politiche e `scegli_abilita` per tutte, aure ostili
  (Paralyze, Control Magic) sulle creature avversarie. 40 incontri AI contro AI tra i mazzi salvati senza errori.

## Carte del 2026-11-07 (mazzo verde-nero di Marco)
- Kudzu: aure «Enchant land» (`statici.is_aura_terra`, bersaglio «terra», controllo nelle azioni di stato). Ogni
  terra che si tappa passa da `azioni.diventa_tappata` (mana, {T}, attaccanti, Mana Short, Power Sink...), che mette
  in pila l'innesco «kudzu» (`speciali.KUDZU`, terra in `OggettoPila.bersagli`); gli inneschi nati pagando una magia o
  un'abilità vanno SOPRA di essa (`_inneschi_sopra`). Risoluzione `azioni._kudzu`: distrugge la terra, chi la
  controllava sposta l'aura (umano: Scelta "scegli" con azione «kudzu:<id aura>» e opzione «nessuna»; AI:
  `avversaria.terra_per_kudzu`, solo su terre avversarie).
- Demonic Hordes: «{T}: Destroy target land.» c'era già; mantenimento con effetto «orde_salvo_paga»: senza {B}{B}{B}
  si tappa e l'AVVERSARIO sceglie la terra (`_orde_non_pagate`, azione «sacrifica_scelta_avversario», AI:
  `valore_terra`). L'AI usa le Orde sulle terre (anche base) solo nella seconda principale.
- Dark Heart of the Wood: costo «Sacrifice a Forest» (`sacrifica_tipo` «foresta», prima una tappata e base),
  effetto «vita». AI: solo per non morire (`avversaria.danni_minacciati`).
- Reverse Damage (Oracle: la prossima volta che la fonte scelta ti farebbe danni in questo turno). La fonte si sceglie
  alla risoluzione (`azioni.fonti_da_scegliere`: pila, poi permanenti), `Giocatore.inversioni` fino a fine turno,
  usato da `azioni._inversione` in `danni_a_giocatore` e in `modifica_vita(..., fonte=)`. AI: politica `inversione`.
- Circle of Protection (tutti e sei): abilità «circolo» (colore in `tipo_animato`, «A» = artefatti,
  `azioni.fonte_del_colore`); fonte scelta alla risoluzione, `Giocatore.circoli` fino a fine turno, stesso
  `_inversione`. AI (`scegli_abilita`): una attivazione per ogni fonte del colore che sta per colpirla
  (`avversaria.fonti_minacciose`).
- Sindbad: abilità «sindbad» (pesca, mostra, scarta se non è una terra). Test: `tests/test_kudzu_orde_inversione.py`.

## Jade Statue e Mishra's Workshop (2026-11-20)
- Marco: «jade statue non si abilita e neanche mishra workshop». Jade Statue: `abilita._ANIMA` legge anche «until end
  of combat» e «Activate only during combat» (`solo_in_combattimento`, `fino_a_fine_combattimento`); `puo_attivare`
  la vieta fuori dal combattimento; `Carta.animata_fino_combattimento`, tolta da `azioni.fine_combattimento` quando
  `passa_fase` lascia il combattimento. Regia: nel TUO combattimento, prima degli attacchi, ti fermi se
  `abilita_del_combattimento` trova una statua stappata e non appena lanciata (senza creature non c'era niente da
  dichiarare e il combattimento scorreva). AI: la anima nel suo combattimento prima di dichiarare
  (`factory_da_animare(..., solo_combattimento=True)`), per bloccare come la Factory.
- 2026-11-21, «jade statue non va ancora»: il motore andava, ma nella principale 1 la statua si toccava come le
  creature per attaccare e il tavolo diceva «ora non può...». Ora la vista manda `attivabili[].in_combattimento`
  (`main._anima_in_combattimento`: abilità «anima» solo in combattimento che, andando al combattimento, si potrebbe
  attivare e con la carta che potrebbe attaccare) e un tocco fa «⚔ Anima e vai al combattimento»
  (`animaInCombattimento` in app.js: «passa», poi «attiva»). Sotto Titania's Song la statua NON ha abilità (giusto).
  Prove nel browser: scenari «statua» e «statua_difesa» in `tools/prova_browser/prepara.py`.
- Mishra's Workshop: `FonteMana.solo_artefatti`; il suo mana va nella riserva come "A" (`tappa`), e lo usano solo
  `piano_pagamento`/`paga` con `artefatto=True` (lancio e validazione di magie con «Artifact» nel tipo); niente
  abilità. `mana.formatta` lo mostra «{C}{C}{C} solo per artefatti». Test: `tests/test_jade_statue_workshop.py`.

## Factory contro Black Knight, City of Brass tappata (2026-11-20)
- Marco: «l'avversario attacca con Black Knight ma io paro e pompo con Mishra e glielo distruggo sempre». Le regole
  (`bloccanti_nascosti`) già non attaccavano, ma la ricerca le scavalcava (8 casi su 40 nella posizione vera): nelle
  prove la Factory dell'umano, giocata con le regole dell'AI, non bloccava un 2/2 e nessuno usava il «{T}: Target
  Assembly-Worker gets +1/+1». Ora `factory_da_animare` in difesa conta il +1/+1 (`_si_pompa_da_sola`) e
  `avversaria.pompa_assembly` (dopo i blocchi, prima dei danni) pompa una sua creatura in combattimento se così
  sopravvive o uccide (`_esito_scontro`, attacca per primo compreso). Test: `tests/test_factory_contro_cavaliere.py`
  (semi che col codice vecchio attaccavano).
- City of Brass: il danno è in `azioni.diventa_tappata` (`mana.danno_da_tappata`), a chi la controlla, per ogni modo
  di tapparla (Icy Manipulator avversario compreso); `tappa` applica solo il danno della riga di mana (Elves of Deep
  Shadow). Test: `tests/test_city_of_brass_tappata.py`.
- Titania's Song (implementata il 2026-11-20, «implementa titania»): `statici._canzone` (dentro `aggiorna`) mette
  `Carta.canzone` su ogni artefatto con «Artifact» e senza «Creature» nel tipo stampato (non una Jade Statue già
  animata): creatura con F/C = `stato.valore_di_mana(costo)`, `tipo_attuale` «Artifact Creature», nessuna abilità
  (`analizza_abilita`, `mana_prodotto`/`fonte_in_partita`/`danno_da_tappata`, `analizza_inneschi`, `speciali._righe`
  e le parole chiave del testo in `Carta.parole` guardano `canzone`). I Mox 0/0 muoiono nelle azioni di stato.
  `Partita.canzone_fino_al_turno`: uscita dal campo, l'effetto dura fino a fine turno. AI: `permanente_utile` la lancia
  solo se `esito_canzone` ≥ 2 (`valore_sotto_canzone`: corpo meno quello che si perde, Mox −3) e sotto la Canzone non
  gioca Mox né acceleratori. Test: `tests/test_titania.py`.

## Lezioni del Dojo (2026-11-15, portate dalla versione browser)
- Il 13-14/11 Marco ha lavorato sull'AI nell'archivio PUBBLICO Smarcolo/old-school-arena (versione browser, ramo
  `claude/old-school-arena-setup-o0x9qi`, sito https://smarcolo.github.io/old-school-arena/, pagina delle lezioni
  `dojo/dojo-old-school.html`). Le due storie git sono separate: le modifiche si portano a mano, adattate.
  Marco vuole UNA versione allineata tra negozio e casa. Dal 2026-12-14 c'è una sola storia: quella del ramo pubblico
  (vedi «Versione unita» in fondo).
  La pagina delle lezioni è nel gioco: `app/web/dojo.html` (copia della pagina del sito con doctype e «← Torna al
  tavolo»), link «🥋 Dojo» accanto a Torneo nel tavolo. È una pagina da leggere: l'Allenatore resta (consigli
  durante la partita). Test: `test_dojo_nel_gioco` in `tests/test_mazzi.py`.
- Spaccaterre (`politiche.punteggio_terra` / `terra_da_distruggere`): Maze of Ith prima di tutto se l'AI ha creature,
  Library of Alexandria se l'avversario ha 6-7 carte in mano; poi le ultime fonti dei colori che l'avversario usa
  (simboli delle sue carte in campo e cimitero; bianco e blu pesano di più se l'AI ha creature); poi terre utili
  (`TERRE_DI_VALORE`) e doppie. Stone Rain & co. anche sulle terre base. Strip Mine solo con punteggio ≥ 6 E se non
  resta indietro col mana; Demonic Hordes su qualunque terra (seconda principale).
- `strip_per_balance` (kata 17, contro The Deck): con Balance in mano, Strip Mine sulla PROPRIA terra se dopo Balance
  si paga ancora, l'avversario perde ≥ 3 terre, `esito_balance(..., mie_terre=dopo)` ≥ max(8, esito di adesso + 3) e
  lei ha più mana da artefatti (Lotus escluso); intanto la politica di Balance aspetta.
- Scavenger Folk (kata 18, `pronta_a_sacrificarsi`, `_sacrificio_artefatto`): blocca l'attaccante libero più forte
  (non travolgere) e prima dei danni si sacrifica sull'artefatto con `valore_per_orb` più alto; fuori dal
  combattimento subito solo se l'avversario non ha creature, altrimenti solo con `valore_per_orb` ≥ `SOGLIA_ORB`.
- Millstone (`bersaglio_millstone`): prima la «mossa disperata» (`mossa_disperata`: creatura avversaria con
  `valore_per_orb` ≥ 6, nessuna risposta in mano, le due carte in cima rimesse con Sylvan — `Carta.nota_in_cima`,
  messo da `_applica_scelta` «in_cima», tolto da `pesca` → macina sé stessa); con Field of Dreams «Conceding Dreams»:
  macina l'avversario solo se la sua cima gli serve (`_carta_utile`; a chi non ha fonti di mana servono solo terre,
  fonti e magie a costo 0, kata 19), altrimenti sé stessa se la propria cima è inutile, oppure niente.
- Attacco (`avversaria.bloccanti_nascosti`): conta come bloccanti le Mishra's Factory avversarie stappate che possono
  animarsi, già pompate; non se ha Swords/Disenchant/Shatter/Bolt lanciabili. `teme_spazzata`: con 2+ creature e
  5+ di forza tiene le altre in mano contro un mazzo bianco o con spazzate viste (se non sta per vincere);
  `teme_contromagia`: con {U}{U} avversari stappati e contromagie viste lancia prima la carta meno cara (l'esca).
  Test: in fondo a `tests/test_ai_migliorata.py` e `tests/test_millstone_dreams.py`.

## Il Maestro del Dojo (2026-11-17)
- Marco: «dal dojo, il maestro miyagi a fine partita mi dice cosa ho sbagliato e cosa avrei dovuto fare». Vale
  SEMPRE, anche ad allenatore spento (durante la partita resta in silenzio). `app/maestro.py`.
- Diario: `main.diario[id incontro]` (solo in memoria, come «Annulla mossa»: chiudendo il gioco si perde) riceve in
  `comando` una voce per ogni comando `allenatore.da_controllare` che ha cambiato la partita, con il pickle della
  posizione di PRIMA (`voce_da_rivedere`). Allenatore acceso: la mossa è già giudicata (`voce_gia_rivista`):
  consiglio ignorato = errore (il giudizio sta in `inc.fermata["maestro"]`, non va nella pagella), seguito = ok; i
  comandi forzati senza fermata (il resto di «Fai come dico io») non entrano. «Annulla mossa» toglie le voci con
  `eventi` ≥ quelli della posizione ripristinata.
- `POST /api/partite/{id}/maestro?numero=N` (senza numero: l'ultima finita) rivede le voci per circa
  `TEMPO_PER_GIRO` (2 s, almeno una) con `allenatore.esamina` (lo stesso giudizio dell'allenatore, ~1,5 s a mossa) e
  restituisce `recensione`: errori (i `MAX_ERRORI` più costosi in ordine di turno: tua, consiglio, perché, grave/
  sicuro, kata), lodi, detto finale secondo vinta/persa/pari, «lezione di oggi» (il kata più frequente), `parziale`
  (prima voce dopo il turno 2: gioco riaperto a metà). A pezzi perché le richieste /api/ sono serializzate: così la
  sincronia PC/iPad non resta ferma. `Verdetto` ha `certo`, `mossa_tua`, `mossa_mia` per scegliere il kata.
- Kata (`maestro.kata`): Orb 8, Scavenger 18, Millstone 15/12, Strip+Balance 17, spaccaterre 6, Mana Drain 4,
  mulligan/attacchi/blocchi 1 (attacco contro Factory stappata 7), creature contro spazzate 3, contro contromagie 2,
  istantaneo nel proprio turno 9, Bolt usato invece di aspettare 13, altre magie 5, il resto 14 (ritmo). Titoli e
  detti in `KATA` = quelli di `dojo.html`, dove le sezioni hanno `id="kata-N"` (l'ultima «Conosci il nemico» è
  `#nemico`); un test controlla che coincidano.
- Tavolo: `#maestro` (`mostraMaestro` in fondo ad app.js) a fine partita dopo l'animazione, AL POSTO della pagella
  automatica (la pagella resta col pulsante); il consiglio di sideboard aspetta che si chiuda. Richiama `/maestro`
  finché `finito`, con barra «Mosse riviste» e gli errori man mano. Pulsante «🥋 Il Maestro» nel pannello
  Allenatore. Il resoconto finito va in localStorage `osa-maestro-ultima`: il Dojo lo mostra in cima
  (`#ultima-partita`) con i link ai kata. Test: `tests/test_maestro.py`.
- Il Maestro col tai chi (2026-11-21, Marco: «un maestro giapponese simile a Miyagi, mi dice una sola mossa, la più
  importante, e cosa dovevo fare con un movimento di tai chi»). `recensione()["mossa"]` = l'errore più costoso (sicuri
  prima, poi differenza), solo a ripasso finito. Nel tavolo (`disegnaMaestro`) si racconta SOLO quella: vecchio maestro
  originale in SVG (`figuraMaestro`: calvo, sopracciglia e baffi bianchi, gi con cintura nera, ensō rosso dietro; non
  il personaggio del film). Medita mentre rivede (barra), poi «mani come nuvole» + raccolta dell'energia + mano aperta
  verso il fumetto (braccia con SMIL `animateTransform` a centro esplicito, `TAICHI_TEMPI`/`TAICHI_DURATA` 6,5 s);
  le scritte (CSS, stessi tempi): «Hai giocato» arriva e il vento la sbarra, «Dovevi» arriva con la luce dorata.
  Tocco sulla scena = salta alla fine (`saltaTaichi`, `setCurrentTime`), «↻ Rifai il movimento»; senza errori fa
  l'inchino e dice il detto. Il Dojo legge ancora la lista completa da localStorage.
- Ripasso subito (2026-11-21, «il dojo ci mette molto a riguardare la partita, deve essere più istantaneo»): ogni voce
  del diario parte appena fatta in un `ProcessPoolExecutor` (`maestro.avvia`, fino a 8 processi, metà dei core,
  priorità sotto il normale, ~34 MB l'uno); `rivedi` raccoglie i futuri pronti e aspetta gli altri al massimo
  `TEMPO_PER_GIRO`; «Annulla mossa» li cancella (`dimentica`). Senza processi (errore, `OSA_MAESTRO_PARALLELO=0`
  come in `tests/conftest.py`) si rivede a fine partita come prima. Misura: 120 mosse a ritmo umano → resoconto
  in 0,03 s (prima ~1,5 s a mossa a fine partita). Ogni modulo usato da `allenatore.esamina` deve restare
  importabile senza `main` (i processi importano solo `app.maestro`).

## Factory contro Divine Offering e Maestro pertinente (2026-11-22)
- Marco: «se ho una Mishra con cui lo sto uccidendo è il primo bersaglio che deve dare con un Divine Offering o
  simile». `politiche.distruggi_permanente` (Disenchant, Shatter, Divine Offering, Crumble): prima di tutto, a ogni
  priorità e a pila vuota, `creatura_artefatto_da_togliere` (istantanei soli): creatura artefatto avversaria che
  attacca o blocca, o terra animata. Nella sua principale non spreca l'istantaneo su un bersaglio che vale meno
  (`valore_per_orb`) della Factory avversaria (Mox no, Moat sì); bersagli ordinati per `valore_per_orb`.
  Test: `tests/test_offerta_sulla_factory.py`.
- «Il dojo va bene graficamente ma i consigli non sono pertinenti»: in una partita simulata dal tavolo il Maestro
  diceva «hai giocato Mox Emerald, dovevi Paralyze» e «Hypnotic Specter è una minaccia da 2/2», quasi tutto nel kata
  «Il ritmo». Ora: `allenatore._si_puo_ancora` (dopo la tua mossa, giocata su `_pubblica` con la regia, la mossa
  consigliata si fa ancora con stessa carta e bersagli → solo un ordine diverso, niente fermata); `sapere_da_pro.
  MINACCE` / `perche_minaccia` (cosa fa la minaccia ogni turno, anche dal testo: volare, protezione, rigenerare...)
  usate nei perché di magie, abilità e contromagie («Contrasta X adesso...»); perché per rimozione sprecata («tienila
  per la minaccia vera», cita la Factory), spazzate/Mind Twist su poche carte, «prima la minaccia, poi le terre»;
  niente più riga «giocata da campione» nel Maestro. Kata nuovi 20-25 in `maestro.KATA` e `dojo.html` (La minaccia
  vera, La fabbrica è un artefatto, Conta i danni, La mano che parte, Ogni carta costa una carta, La terra giusta) da
  una ricerca online (Smed «Becoming a Better Player», Flores, Tan, Chapin, blog Old School MTG: fonti in fondo al
  Dojo); `maestro.kata` li sceglie dall'ERRORE (mulligan 23, Factory animata 21, letale/contrattacco/blocchi 22,
  terra sbagliata 25, rimozione sprecata o minaccia non tolta 20, «Occhio al bersaglio» 20, spaccaterre 6 solo se la
  mossa giusta è uno spaccaterre). Strumento: `tools/simula_maestro/simula.py <seme>` (con OSA_DATI su una copia dei dati) — partita dal tavolo con mosse dell'AI senza
  ricerca e 25% a caso, poi stampa la recensione: il giudice resta prudente (pochi errori, nessuna eccezione).
  Test: `tests/test_maestro_pertinente.py`.

## Dojo più veloce e più preparato (2026-11-23)
- Marco: «devi fare in modo che il dojo sia più veloce». Il ripasso nel server era già istantaneo (processi in
  parallelo, misurato: 0 s a fine partita); il tempo si perdeva nelle animazioni (~13 s prima di leggere «Dovevi»).
  Ora `preparaMaestro` (app.js) chiede il resoconto del Maestro e il consiglio di sideboard appena la partita finisce,
  DURANTE l'animazione (`maestroInArrivo`, `consiglioInArrivo`, svuotati da «Annulla mossa»; il consiglio preparato si
  usa una volta sola); animazione di fine partita 4,5 s (vittoria) / 4 s (prima 7/6); tai chi `TAICHI_DURATA` 3,6 s
  (era 6,5) con «Dovevi» a 2,6 s (tempi in `stile.css`, blocco `.maestro-riquadro.parla`). `maestro._processi`: almeno
  2 processi anche sui PC piccoli.
- «Più preparato e pertinente studiando magic fandom e le partite che trova online»: `app/partite_vere.py` = 32
  lezioni da resoconti di tornei veri (blog Old School MTG, Eternal Central, Hipsters of the Coast, 52weekbeta), ognuna
  con chi l'ha giocata e il link; `lezione_per` sceglie quella con le STESSE carte (mossa tua, giusta, bersagli),
  lo stesso tipo di mossa e la stessa situazione (`quando`), altrimenti niente. `ARCHETIPI` / `archetipo_di`: il piano
  contro il suo tipo di mazzo, riconosciuto dalle carte che ha MOSTRATO (campo e cimitero). `maestro.giudizio` aggiunge
  «vera» e, per i kata di ruolo (`KATA_DEL_PIANO`), «piano»; il fumetto li mostra («📜 Nelle partite vere», link a
  `dojo.html#vera-<chiave>`). Il Dojo ha la sezione «Dalle partite vere» (`#partite-vere`) RIGENERATA da
  `tools/dojo_partite_vere.py` (un test controlla che sia allineata: dopo aver cambiato le lezioni, rilanciarlo).
  MTG Wiki su Fandom risponde 402/403 alle letture dirette: letta tramite `api.php` (solo pagine di concetti — Tempo,
  Card advantage, Wheel effect, The Deck, Erhnamgeddon...; le pagine delle carte non hanno strategia); testi e ruling
  da Scryfall. Da lì 24 consigli nuovi o più precisi in `sapere_da_pro.CONSIGLI_CARTE` (Terror, Swords, Mana Drain,
  Power Sink, Twiddle, Field of Dreams, City in a Bottle...) e minacce nuove in `MINACCE`.
  Test: `tests/test_partite_vere.py`.

## Millstone su di te (2026-11-24)
- Marco: «macina non mi fa ancora macinare il mio mazzo». Motore e comandi accettavano già «su me»; era il tavolo
  (`BERSAGLIO_OVVIO` in app.js) a mandarla sempre sull'avversaria. Tolta da lì: si sceglie il giocatore come per le
  altre abilità con «target player». Test: `tests/test_millstone_su_di_te.py`, prova nel browser con lo scenario «pieno».

## Lezioni dai report dei tornei (2026-11-24, portate dal repository pubblico)
- Il 2026-11-24 alle 16:12 la cartella è stata sovrascritta con una copia del repository pubblico per il browser
  (VERSIONE 2026.11.24-5: app/browser.py, ipad/, app/aggiorna.py, il suo avvia.bat). Rimessa con `git checkout`.
  Segno da riconoscere: ~60 file modificati e app/browser.py non tracciato. (Era vero finché le storie erano due: dal
  2026-12-14 il ramo pubblico È il gioco del PC, e `app/aggiorna.py` lo aggiorna di proposito.)
- Portato a mano solo il lavoro nuovo dell'AI (commit pubblici ad3e7c3…623be7c): `bolt_pagabili` (danni contati per
  mana), `mirror_pronto`, `risposta_a_balance`, `tiene_per_la_propria_spazzata` (solo Earthquake, non Wrath),
  `politiche.vale_una_contromagia`, contromagia su un danno in faccia solo se pesa, `senza_colori` nel mulligan
  (e Fellwar Stone conta come acceleratore), `dopo_il_combattimento`, `politiche.valore_bersaglio` (chi ruba carte e
  chi ha un'aura prima), `swords_per_salvarsi`, Underworld Dreams + Ancestral/Wheel come danni, Mind Twist aspetta
  che l'avversario con poche carte si tappi, Twiddle per chiudere (dopo Time Vault), Wrath anche urgente,
  `sindbad_conviene`, `_forza_terrestre` conta le Factory (Moat), generico prima con le fonti incolori, Black Lotus:
  `azioni.colori_che_servono` / `piano_con_riserva_tenuta` / `mana.paga(..., preferiti)` (caso di Marco: Serra
  prende 2 bianchi, il terzo resta per Wrath), regia `millstone_con_cima_scoperta` + pulsanti «Macina...» nel
  mantenimento. Shahrazad bandita (Marco). Il «pericolo» del pubblico qui è `valore_per_orb` (VALORE_PER_ORB).
- Lasciato fuori: maestro e banco del pubblico (qui ci sono app/maestro.py e tools/), parametri.py (i valori di
  default non cambiavano niente), Armageddon «da prigione» e spreca_il_lotus (misurati alla pari), draw-go del pubblico
  (qui il Bolt istantaneo va già in faccia a fine turno avversario). Test: `tests/test_ai_dai_report.py` e le aggiunte
  in test_ai_migliorata/test_regia/test_mana.
- Dreams of the Sea (studio del pubblico): lista v2 −1 Mind Twist −2 Sindbad +1 Moat +2 Fellwar Stone (55% contro 50%);
  sideboard: contro The Deck/Robots +2 Serra; Zoo +2 Serra +2 Swords; Nero −4 Millstone −2 Field −2 Sylvan +4 Erhnam
  +4 Juzám. Il mazzo salvato di Marco NON è stato cambiato.

## Giudice
- Risponde **solo** citando i testi indicizzati in `data/regole/`. Non inventare regole: se non c'è, lo dice.
- I file `data/regole/01-09` sono una bozza scritta da Claude (regole attuali + chiarimenti da MTG Wiki), da far
  verificare a Marco. Ricerca FTS5 con parole vuote italiane, sinonimi e ricerca per prefisso (`judge/indice.py`).
- Nell'interfaccia: riquadro «Giudice» accanto al registro, oppure il comando «giudice <domanda>».

## Regole Swedish
- `app/cards/regole_swedish.json` compilato il 2026-10-16 da riepiloghi online e confermato da Marco:
  set Alpha, Beta, Unlimited, Summer Magic, Arabian Nights, Antiquities, Legends, The Dark; 7 bandite, 23 ristrette.
- Niente mana burn nel Swedish (confermato da Marco): `"mana_burn": false`; resta come opzione (`Partita.mana_burn`).
- Confermato da Marco il 2026-10-16: liste B&R (23 ristrette con Shahrazad, 7 bandite), set (con Summer Magic,
  senza Revised e Fallen Empires), mulligan London, chi inizia salta la prima pescata, incontri al meglio di tre
  (moneta, poi inizia chi perde), divisione del banding scelta dal giocatore, mano dell'avversaria nascosta.
- Mulligan (`engine/mulligan.py`): `Partita.mulligan` = nome -> StatoMulligan finché tutti non hanno tenuto e messo
  in fondo le carte; fino ad allora `_priorita` blocca ogni azione. Comandi «tengo», «mulligan», «in fondo <carte>».
  L'AI tiene con 2-5 terre (`avversaria.decidi_mulligan`).

## Lavoro
- Test: `python -m pytest -q`. I test usano un database temporaneo (variabile `OSA_DATI`, impostata in `tests/conftest.py`). Ogni nuova regola del motore arriva con il suo test.
- Avvio sviluppo: `python -m uvicorn app.api.main:app --reload`.
- Import carte reali: `python -m app.cards.scryfall` (scarica il bulk Scryfall, pesante).
- Prova nel browser (PC e iPad), `tools/prova_browser/`: `prepara.py` crea con il motore situazioni di gioco vere
  (Disco, Maze, Field of Dreams, Disenchant/Bolt contro una creatura in pila) in una COPIA dei dati (`OSA_DATI`);
  si avvia un server di prova su 127.0.0.1:8765 con lo stesso `OSA_DATI`; `prova.py <pc|ipad> <scenari.json> <cartella>`
  gioca col tavolo vero tramite Playwright: «ipad» = WebKit (motore di Safari) con schermo e tocco di iPad Pro 11,
  «pc» = Chromium 1366×768 con mouse. Playwright sta in un ambiente Python a parte (non in requirements.txt: è solo
  per le prove). Ogni giro consuma le situazioni: rilanciare `prepara.py` e riavviare il server prima del successivo.

## Prossimi passi
1. Fatto: mana, pila, priorità, lancio creature, mana burn, debolezza da evocazione.
2. Fatto: istantanei con bersaglio (Lightning Bolt, Giant Growth), risposte in pila, AI che usa Bolt anche in risposta.
3. Fatto: combattimento con attaccanti, bloccanti (anche multipli), danni; AI che attacca e blocca.
4. Fatto: editor mazzi (`/mazzi.html`), mazzi salvati, scelta dei mazzi a inizio partita.
   Serve che Marco compili bandite/ristrette in `regole_swedish.json` per il controllo completo.
5. Fatto: volare, raggiungere, passaterre, difensore, cautela, rapidità, travolgere, attacca per primo.
   Fatto anche: abilità attivate semplici (pompaggio, danno) e innescate comuni.
   Fatto anche: rigenerazione, protezione da un colore e dagli artefatti, banding.
6. Fatto: immagini delle carte con anteprima al passaggio del mouse.
7. Fatto: aure e incantesimi globali.
8. Serve Marco: verificare i testi in `data/regole/`; creare la repo GitHub.
9. Idee: sideboard tra una partita e l'altra dell'incontro, altre famiglie di effetti (distruggi bersaglio,
   contromagie, pescate). Fatto: salvataggio di incontri e tornei.

## Studio del mazzo Dreams from the Sea (2026-11-25)
- Marco: «testalo su migliaia di partite arrivando a un 60% di vittorie». Strumento `tools/studio_mazzo/`: `studio.py
  "<mazzo>" [semi] [processi]` (o un .json con base/togli/metti) gioca il mazzo contro tutti gli altri salvati, AI
  contro AI senza ricerca (~0,1 s a partita, 10.000 partite in ~5 min con 18 processi), ogni seme iniziando e no;
  `varianti.py` prova molte varianti con gli stessi semi. `OSA_STUDIO_SOLO` = solo alcuni avversari,
  `OSA_STUDIO_RICERCA=1` = AI con la ricerca (~1 min a partita). Esclusi: «(prova)», Claude Dreams, Mr. Pox (doppione),
  Twiddle Vault (la lista non ha un modo di vincere: si svuota il grimorio da sola), i mazzi con carte sconosciute.
- Difetti dell'AI trovati così: Sylvan Library pescava le due carte anche col grimorio vuoto (`azioni._sylvan_ai_pesca`:
  non se perde, Underworld Dreams compresi); Braingeyser X=14 su sé stessa e Ancestral col grimorio quasi vuoto
  (`politiche.pescate`: sull'avversario se gli svuota il grimorio, su di sé al massimo grimorio − 2).
- Risultati (10.200 partite a versione, senza Twiddle Vault): lista di Marco 45,5%; «M4» 65,3% (−2 Sindbad −1
  Braingeyser −1 Mind Twist −2 Field of Dreams −2 Sylvan Library −1 Library of Alexandria; +2 Serra Angel +3 Erhnam
  Djinn +2 Mishra's Factory +1 Maze of Ith +1 Island: tiene le 4 Millstone); «N3» 67,5% (senza Millstone: +4 Erhnam
  +3 Factory +1 Plains +1 Island). Attenzione al limite di 4 copie: le prime prove avevano 5 Tundra (+1-2 punti). Serra ed Erhnam sono le carte che pesano di più; Field of Dreams, Sylvan, Library, Sindbad,
  Timetwister, Recall e Mana Vault in mano all'AI fanno perdere punti (giudizio dell'AI, non di un giocatore vero).
  Contro gli aggro (Atog, Mononero, Jeskai, RUG) resta sotto il 50%: in sideboard −2 Millstone +2 CoP: Red o +2 Swords
  (+4-6 punti). Il 2026-11-26 Marco: «mantenere Millstone e Field of Dreams, il resto puoi toglierlo, e arrivare
  al 60%». Lista salvata «Dreams from the Sea» = M4 −Strip Mine −Regrowth −1 Wrath −1 Island +2 Field of Dreams
  +1 Erhnam +1 Mishra's Factory: 65,8% (10.200 partite; con solo −Strip −Regrowth +2 Field 63,2%). Sideboard: 2 Swords,
  2 CoP: Red, 1 Wrath, 3 REB, 2 Ivory Tower (contro gli aggro −2 Disenchant +2 Swords: solo +2 punti, resta ~47%).

## Mana scelto da te e risposta a Balance (2026-11-28)
- Marco: «dal Black Lotus o dagli altri cast voglio selezionare io il mana... spesso mi tappa la Library che vorrei
  usare per pescare, quando ho comunque libero il mana». Pagamento automatico: `FonteMana.altri_usi` (`mana._altri_usi`:
  un'abilità non di mana col {T}, e nessuna «anima») = Library of Alexandria, Strip Mine; in `costo_d_uso` vengono
  subito prima del sacrificio (Lotus). Mishra's Factory NO (paga ancora il generico per prima: lascia libere le terre
  colorate). Mana scelto: `azioni.lancia/attiva(..., fonti=[(carta, colore|None)])`, controllato da
  `controlla_fonti_scelte` (fonte usabile, colore suo, basta con la riserva; niente si tappa se non va); il resto
  resta nella riserva. Comando «gioca X [x=N] [su ...] pagando <id>:<colore>, <id>» (`Comando.pagando`,
  `esegui._fonti_scelte`; vale anche per «attiva»). `esegui.proposta_pagamento` + `POST /api/partite/{id}/pagamento`:
  costo, fonti, scelta automatica (`piano`) e `scelta` (c'è da scegliere: fonti con nomi diversi o un Lotus).
  Tavolo: `invia` per «gioca/lancia/attiva» chiede prima la proposta (`chiediMana`) e, se c'è da scegliere, apre
  `#popup-mana` (`disegnaPagamento`): scelta automatica già segnata, tocchi le carte, colore sotto la carta, conto
  «Manca / Pagato ✓ / avanza», Indietro / Come sceglie il gioco / Paga. «Paga sempre da solo» = localStorage
  `osa-mana-da-solo`; pulsante «💧 Mana» in alto per cambiare. Test: `tests/test_mana_scelto.py`.
- «Quando fa Balance devo poter rispondere con un instant e non me lo fa fare»: il motore dava già la priorità, ma il
  riquadro della giocata avversaria proponeva Disenchant & co. solo contro la carta giocata o un suo bersaglio
  (`_risposta_sensata`); contro stregonerie/istantanei SENZA bersaglio (Balance, Mind Twist, Armageddon) ora vale ogni
  suo permanente (contro una creatura in pila resta come prima). E «Guarda il tavolo» c'è anche senza risposte
  proposte, se in mano hai qualcosa di lanciabile (prima il riquadro copriva la mano). Test:
  `tests/test_risposta_balance.py`. Prova nel browser: scenari «mana» e «balance» + `tools/prova_browser/mana.py`.
- Black Lotus per due magie («quando gioco il Lotus per 3 mana blu voglio usarli per 2 magie distinte, non farli
  assorbire tutti dalla prima»): `piano_pagamento` (in `generico`) prova prima tenendo da parte il mana in più dei
  colori che servono alle altre carte in mano (Lotus {U}{U}{U} per Prodigal Sorcerer con Ancestral in mano: il generico
  lo pagano le Plains, {U}{U} restano); senza altre magie di quel colore paga tutto il Lotus come prima. Col mana
  scelto si paga PRIMA con le carte scelte e poi con la riserva (`mana.paga_a_strati`, `azioni._paga_con_le_scelte`;
  `contoMana` in app.js fa lo stesso, con `proposta.preferiti`); il riquadro si apre anche con mana in riserva (se ci
  sono altre fonti), «pagando riserva» = nessuna carta scelta. Scenario «lotus» nella stessa prova.


## Memoria delle partite (2026-12-05)
- Marco: «che studi le partite e impari dalle partite che giochiamo come vincere» e «impari dai suoi errori, e che
  anche il dojo migliori». `app/memoria.py`, tre file in `data/` (non versionati, solo aggiunte):
  `memoria_partite.jsonl` (`Incontro.registra_esito` → `registra_partita`: carte giocate, tipo di mazzo di fronte,
  vittoria) → `correzione` aggiunta in `consigli.valuta` (sideboard tua e dell'AI; `MIN_PARTITE`, `MAX_CORREZIONE`);
  `memoria_lezioni.jsonl` (`allenatore._impara_dall_esperta`: le prove trovano una mossa migliore di quella
  dell'esperta) → `lezioni_attive` (stessa fase e mossa, `LEZIONE_VOLTE`, `LEZIONE_COERENZA`, `LEZIONE_MARGINE`) →
  `ai/lezioni.agisci_da_lezione`, chiamata da `regia.avanza` prima di `avversaria.agisci` (solo con la ricerca attiva);
  `memoria_errori.jsonl` (`maestro.giudizio`) → Dojo, sezione `#ricorrenti` (`/api/memoria/errori`). `importa_storico`
  (una volta) prende le partite dei salvataggi vecchi. Test: `tests/test_memoria.py`.
- Strip Mine: Maze of Ith o mana base (2026-12-05, `politiche.punteggio_terra`, `minaccia_in_attacco`): con Hypnotic
  Specter o un attaccante forte (anche con Giant Growth/Berserk in mano) il Maze; con un 1/1 senza trucchi il mana,
  di più se l'avversario ha poche fonti. Test: `tests/test_strip_mine_maze_marco.py`.

## Mazzo Land Destruction (2026-12-08)
- Marco: «certe carte come Blight non funzionano». Sette carte senza regole nel motore, ora tutte attive:
  Blight (innesco «blight» da `azioni.diventa_tappata`, come Kudzu senza spostarsi), Evil Presence (`Carta.palude`
  messa da `statici._presenze`: `tipo_attuale` «… — Swamp», `mana_prodotto` solo {B}, niente abilità/inneschi/righe
  speciali, niente danno di City of Brass), Cursed Land (`speciali.CURSED_LAND`, `azioni._inneschi_aure_terra` nel
  mantenimento di chi controlla la terra), Nether Void (`azioni.inneschi_di_lancio` → `_nether_void`: Scelta "paga"
  {3} con seguito «nether_void»; se non si può pagare neutralizza subito), Worms of the Earth
  (`validazione.puo_giocare_terra`; mantenimento: `continua_vermi`, un giocatore alla volta, prima chi è di turno;
  umano con Scelta "scegli" e opzioni «vermi_terre:<id>» / «vermi_danni:<id>» / «nessuna», che ora riprende il
  seguito; `vermi_sacrifica` una terra alla volta), Dingus Egg (momento «terra_cimitero» in `azioni.distruggi`),
  Winter Orb (`azioni._stap`: con un Orb stappato una sola terra; l'umano sceglie se sono diverse, Scelta "scegli"
  azione «stappa_terra», seguito «fine_stap» che fa ripartire `passa_fase`).
- AI: `bersaglio_aura` (Evil Presence con `presenza_su`: ultima fonte di un colore usato o non base, mai una Swamp,
  soglia 4), `permanente_utile` (Nether Void se lui non ha più fonti di lei, Winter Orb se lei ha almeno le sue fonti
  non terra, Worms se lei ha almeno le sue terre), `paga_il_vuoto` in `_lancia` (non lancia ciò che il Vuoto
  neutralizzerebbe), `decidi_vermi`, `terra_da_stappare`. Test: `tests/test_land_destruction.py`.
- La lista salvata ha 5 Black Vise e 5 Hypnotic Specter (massimo 4): non toccata, va corretta dall'editor.

## Copy Artifact (2026-12-10)
- Marco: «copy artifact non va: quando viene lanciato deve prendere un bersaglio e prendere le abilità di quell'artefatto».
  Non aveva regole. Ora `validazione.tipo_bersaglio` dà «artefatto» (`Carta.copia_artefatto`: testo «as a copy of any
  artifact»): si sceglie al lancio come il bersaglio di un'aura (il tavolo usa il percorso generico, comando «gioca copy
  artifact su sol ring»). Alla risoluzione `azioni._copia_artefatto` → `Carta.diventa_copia`: nome, costo, tipo
  («Enchantment » + tipo), F/C e testo stampati del modello (quindi abilità, inneschi, «enters tapped»), originali in
  `Carta.copia_da`, rimessi da `lascia_il_campo`. Artefatto sparito: entra senza copiare (è un «You may», non perde il
  bersaglio). `distruggi` usa nome/tipo/inneschi «muore» di prima di lasciare il campo. Vista `copia_di`, nota
  «Copy Artifact (copia)» sulla carta. AI: `avversaria.artefatto_da_copiare` (`valore_per_orb` o il corpo, ≥
  `SOGLIA_COPIA`, mai `NON_DA_COPIARE`: Winter Orb, Ankh, Lotus...). Test: `tests/test_copy_artifact.py`.
- Psychic Venom (2026-12-10, «verifica anche psichic venom»: l'analisi del mazzo lo segnalava, non aveva regole):
  `speciali.VELENO` / `danni_veleno`; `azioni.diventa_tappata` mette in pila l'innesco «veleno_terra» (danni con
  `danni_a_giocatore` a chi controllava la terra, in `giocatore_del_turno`). `validazione.fonti_di_mana` aggiunge
  quei danni a `FonteMana.danno` (copia): il pagamento automatico la usa per ultima e l'AI non si uccide; i danni veri
  restano dell'innesco. AI: `bersaglio_aura` → `terra_per_kudzu`; `politiche.terre_avvelenate` / `tappa_il_veleno`:
  Icy Manipulator nel tuo mantenimento (se non ci sono creature) e a fine tuo turno, Twiddle a fine tuo turno o se
  letale. `statici.riga_capita` conosce anche la riga di Copy Artifact (analisi del mazzo senza avvisi). Mazzo
  «Psichic Venom» con `tools/studio_mazzo`: 22,8% → 45,6% (1800 partite). Test: `tests/test_psychic_venom.py`.

## Versione unita PC + browser (2026-12-14)
- Fino al 2026-12-13 c'erano due storie separate dal 2026-10-22 (commit pubblico f4cc27d): il PC
  (`C:\Progetti\OldSchoolArena`, archivio privato Smarcolo/old-school-arena-pc, ramo main, fino alla 2026.12.10-2) e il
  browser/iPad (archivio pubblico Smarcolo/old-school-arena, ramo `claude/old-school-arena-setup-o0x9qi`, fino alla
  2026.12.14-11). Marco: «voglio tutte e due le cose» e «portaci tutte le modifiche del pc», anche per giocare da casa.
- Unione con git: commit sintetico con l'albero del PC (genitori f4cc27d e il main del PC) fuso nel ramo pubblico; il
  commit unito discende da tutte e due, quindi è un avanzamento normale su entrambi gli archivi. Versione 2026.12.14-12.
- Dove le due versioni facevano la stessa cosa in modo diverso, vince il PC (motore, AI e tavolo più avanti), con
  dentro le funzioni solo del browser: Maze of Ith, Sindbad, Underworld Dreams (innesco in pila), Black Lotus,
  Shatterstorm, Twiddle = quelle del PC; l'AI decide con `ai/ricerca.py` (PC) più la spinta di `esperienza.spinta`
  (browser) in `ricerca.scegli(..., contesto=)`; `ai/previsione.py` resta solo per il Maestro Miyagi (`ai/maestro.py`).
  Dal browser: menu Atog («Sacrifice an artifact/creature», messaggi in `esegui.py`), Chaos Orb con menu e volo,
  animazioni di Armageddon/Wrath/Shatterstorm (evento «spazzata» in `carte_implementate._distruggi_tutti`), chi blocca
  chi, pila disegnata in ordine, promemoria di sideboard (`consigli.promemoria` dentro il consiglio del Maestro),
  Hurricane, Unsummon/Boomerang, Birds nel mulligan, `tcdecks.elenco_tornei` (il torneo resta quello del PC: top 8 a
  caso dai tuoi mazzi). Giudice: tolto il pulsante (resta il comando «giudice <domanda>»).
- Due Maestri: «🥋 Maestro Miyagi» in alto (`#apri-miyagi`, pannello `#pannello-maestro` con le schede Adesso / Dove ho
  sbagliato / La tua strada / Kata: `ai/maestro.py`, `app/dojo.py`, diario `main.decisioni_dojo`, memoria
  `data/dojo.json`) e il Maestro del tai chi a fine partita (`#maestro`, `app/maestro.py`, diario `main.diario`).
  Il pagamento del mana scelto (💧) resta. L'Allenatore (🎓) è stato tolto dal tavolo nella 2026.12.14-14 (Marco:
  «allenatore non serve»): niente pulsante, pannello, «✋ Aspetta!», note e pagella; all'avvio `main` spegne
  `allenamento` e `fermata` degli incontri salvati (fermerebbero le mosse senza pop-up). `app/allenatore.py` e i suoi
  endpoint restano: li usa il Maestro del tai chi (`allenatore.esamina`). Dojo (`app/web/dojo.html`): kata 1-25 del PC, 26-30
  del browser (lezioni dei campioni, labirinto, Erhnamgeddon, Dreams of the Sea, esperienza), «Conosci il nemico» del
  browser, «La tua strada» (`/api/dojo`), ultima partita, errori ricorrenti e partite vere.
- Aggiornamenti: negozio = `avvia.bat` → `python -m app.aggiorna` (zip del ramo pubblico sopra la cartella, salta
  data/ .venv/ docs/ .bat) → `python -m app.avvio`. ATTENZIONE: la cartella del negozio è anche un clone git; dopo un
  aggiornamento automatico `git status` mostra i file cambiati: allinearla con `git pull`. Remoti della cartella:
  `origin` = archivio pubblico, `main` segue `origin/claude/old-school-arena-setup-o0x9qi` (`git push` va lì,
  `push.default=upstream`); `pc-privato` = old-school-arena-pc (storia del PC fino alla 2026.12.10-2, ramo locale
  `pc-fino-al-10-dicembre`; release dei mazzi; release ponte v2026.12.14-12 e -13 sul ramo `versione-unita`). Nella
  cartella l'identità git è quella già usata nell'archivio pubblico: la storia del PC (con l'indirizzo del negozio)
  NON va pubblicata, per questo l'unione è un commit solo, con un solo genitore.
  Casa = `app/aggiornamento.py` dal ramo pubblico (sopra). iPad = `python -m ipad.costruisci docs` a ogni consegna.
  Per consegnare: VERSIONE nuova, test, `ipad.costruisci docs`, commit e push sul ramo pubblico.

## Mazzo Reanimator (2026-12-15)
- Marco: «mi attivi Animate Dead e Bazaar of Baghdad... verifica se ci sono altre carte come Rasputin Dreamweaver che
  non funzionano». Nella lista erano senza regole cinque carte, ora attive (anche in `carte_base.json`):
  Animate Dead (`speciali.is_animate_dead`, bersaglio «creatura_in_un_cimitero» = cimitero di CHIUNQUE, risolta da
  `azioni._anima_i_morti`: la creatura entra sotto il controllo di chi lancia, `Carta.rianimata_da`, -1/-0 da
  `statici`; aura via → `_rianimate_senza_aura` la sacrifica; morta va al cimitero del proprietario), Bazaar of
  Baghdad (abilità «bazar», `azioni.continua_bazar`, seguito «bazar», azione «scarta_bazar»), Rasputin Dreamweaver
  (`Carta.sogni`: 7 all'ingresso; mana `FonteMana.sogno` = una fonte {C} per segnalino in `fonti_di_mana`, niente
  {T}, `validazione.puo_usare_sogni`; abilità «previeni» → `Carta.scudi_danno` usati in `danni_a_creatura`; innesco
  «sogno» nel mantenimento solo se `stappata_a_inizio_turno`, segnata in `_stap`; massimo 7), Karakas (abilità
  «rimbalza», bersaglio «creatura_leggendaria»), All Hallow's Eve (rimossa con `Carta.urla` = 2,
  `azioni._inneschi_dalle_rimosse` / `_urlo`; il tavolo mostra «🎃» nella scheda del giocatore).
- Tavolo: Animate Dead apre il pop-up con i DUE cimiteri (`cimiteroAperto = "tutti"`); il comando «gioca animate dead
  su <id>» trova anche le carte del cimitero avversario (`esegui`). Sulle carte «💤 n sogni».
- AI (`avversaria.py`, sezione «Mazzo Reanimator»): `rianimazione` (creatura migliore di un cimitero qualsiasi,
  `valore_rianimazione` ≥ `SOGLIA_RIANIMARE`), `bazar_da_usare` (con una rianimazione in mano, nella principale 1 o a
  fine turno avversario) e `scarta_per_il_bazar` (scarta le creature grosse, mai la rianimazione), `scudo_da_alzare`
  (Rasputin, solo se gli scudi bastano), `karakas_da_usare` (salva la sua leggendaria o rimanda in mano
  l'attaccante leggendario), `spara_i_segnalini` (Marco: «quando faccio Divine Offering su Triskelion deve lanciarmi i
  3 segnalini, anche con Disenchant»: un permanente che `sta_per_andarsene` — bersagliato, o il suo Animate Dead
  bersagliato, spazzata o morte in combattimento — spara tutti i segnalini: prima su una creatura che così muore,
  altrimenti in faccia). `politiche.vigilia` per All Hallow's Eve. Test: `tests/test_reanimator.py`.
- Animazione della riesumazione (2026-12-16, Marco: «un po' dark, che faccia capire che riesumiamo i morti»): gli eventi
  con `dati["riesumate"]` (Animate Dead, All Hallow's Eve, Hell's Caretaker; `fonte` = nome) vanno nella vista come
  `riesumazioni`; `app.js` `nuoveRiesumazioni` (prima di `disegna`) e `riesuma` (DOPO, sul tavolo nuovo: le creature ci
  sono già): notte verde-nera, nebbia, scritta col nome, il tavolo trema, fossa sotto la carta, la carta (copia
  `.morto-che-risale` sopra la notte; la vera nascosta intanto) risale grigia e verde, cresce, poi torna normale, con
  zolle e anime verdi. Stile in `stile.css` (blocco «Animate Dead»). 2026.12.16-2 (Marco: «una mano che esce dalla
  terra con dietro la lapide»): prima una lapide «R.I.P.» in SVG (`SVG_LAPIDE`, `.lapide`) dietro la fossa e una mano
  da morto (`SVG_MANO`, `.mano-morta` dentro `.terreno-mano` con overflow nascosto: esce dal terreno), poi la carta
  risale (ritardo +1 s). Animazioni con `fill: "both"`: prima del ritardo vale il primo fotogramma (invisibile).
- Grandi magie a 4 secondi (2026.12.16-3, Marco: «allungale e raffinale con più elementi»): `app.js` `scena()` (elementi
  nel body + animazioni con `fill: "both"`, `fine()` aspetta e pulisce), `carteSulTavolo`, `DURATA_GRANDE`.
  Wrath of God (`luceDivina`): cielo, nubi che si aprono, raggi d'oro, colonna di luce, piume che cadono (`SVG_PIUMA`),
  alone e scintille dorate sulle creature che salgono, lampo bianco. Shatterstorm (`tempestaDiSchegge`): cielo di
  tempesta, pioggia, un fulmine SVG (`zigzag`) per artefatto, crepe sulla carta, schegge e scintille blu, lampi.
  Armageddon (`esplosione`): cielo di fuoco, una meteora per terra con impatto, terre che bruciano, poi esplosione con
  due onde d'urto, tavolo che trema, fumo e braci. Chaos Orb (`volaOrb`): vortice viola, volo più alto e lungo (2,5 s;
  il punto più alto resta sullo schermo) con scia di scintille (requestAnimationFrame), ombra che cresce sul bersaglio,
  impatto con lampo, anello di polvere e frammenti, la carta si ribalta. I cieli sono semitrasparenti perché le carte
  vere animate stanno nel tavolo, sotto. Stile in fondo a `stile.css`.

## Mazzo Mono Blue (2026-12-22)
- Tre carte segnalate dall'analisi del mazzo, ora attive (anche in `carte_base.json`). Steal Artifact:
  `statici.is_aura_artefatto` (solo lei: le altre aure «Enchant artifact» restano «non ancora gestite»), bersaglio
  «artefatto_da_incantare» (non gli artefatti protetti da Guardian Beast stappato), controllo in
  `azioni._controllo_delle_aure` insieme a Control Magic: con più aure sullo stesso permanente vale l'ultima entrata.
  Ashnod's Transmogrant: abilità «trasmuta», segnalino +1/+1 e `Carta.anche_artefatto` (in `tipo_attuale`, finché è in
  campo): poi Steal Artifact può rubare quella creatura. Diamond Valley: abilità «vita_costituzione», la costituzione
  al momento del sacrificio sta in `OggettoPila.vita`.
- `effetti._chi_controlla`: «avversario» e «tuo cimitero» guardano chi controlla la carta, non il proprietario (Mirror
  Universe rubato); alla risoluzione si passa `controllore`, perché la fonte può essere già sacrificata.
- Tavolo: note «⚙ artefatto» e «rubata» sulle carte; il menu di Diamond Valley dice quanta vita dà ogni creatura.
- AI (fondo di `avversaria.py`): `furto_da_fare` / `artefatto_da_rubare`, `transmogrant_da_usare` (salva una sua
  creatura, vince uno scontro, o prepara il furto), `valle_da_usare` (creatura persa comunque, o per non morire).
- Test: `tests/test_mono_blue.py`; prova nel browser: scenario «mono_blue».
- Old Man of the Sea (2026.12.22-2): abilità «prendi», bersaglio «creatura_non_piu_forte»; `Carta.trattiene` = (creatura,
  chi l'ha presa), controllato in `azioni._controllo_delle_aure` (finisce, e non riprende, se lui si stappa o lascia il
  campo o lei diventa più forte o non è più una creatura). Tra Control Magic, Steal Artifact e lui vale l'ultimo effetto
  iniziato (`Carta.controllo_dal`). Nello stap (`_stap`, `_chiedi_se_stappare`, `fine_stap`) l'umano sceglie con due
  pulsanti se lasciarlo tappato; l'AI con `avversaria.tiene_la_creatura_presa`. Una creatura che cambia controllore
  esce dal combattimento anche se bloccava. AI: `vecchio_da_usare`. La regia si ferma solo se c'è una preda avversaria.
- Amnesia: `carte_implementate.amnesia` (mostra la mano nel registro, scarta tutto tranne le terre); AI
  `politiche.amnesia` (3+ carte in mano). Test: `tests/test_old_man_amnesia.py`; scenario «vecchio».
- L'analisi del mazzo avvisa solo per il mazzo principale, non per la sideboard.
- L'icona non riusa più un gioco vecchio rimasto acceso (2026.12.22-3, Marco: «Steal Artifact e Ashnod's Transmogrant non
  vanno»: la finestra nera della 2026.12.16-3 era aperta dal mattino e `avvio` riapriva sempre quella). `avvio.main`: se
  la versione accesa è più vecchia di quella su disco (`e_vecchia`) non apre il browser, chiede di chiudere l'altra
  finestra e quando è chiusa parte la nuova (`aspetta_che_si_chiuda`; non chiude processi da sola), in rete se lo era
  la vecchia. Stessa versione = si riusa come prima. Test: `tests/test_avvio_versione.py`.
- «Steal Artifact non mi permette di prendere il Sol Ring» (2026.12.22-4): nella partita vera Marco aveva 3 mana su 4 (due
  Diamond Valley, che non danno mana), ma il tavolo illuminava il Sol Ring e rifiutava solo dopo il tocco. Ora la vista
  manda `motivo` per le carte in mano (`puo_lanciare`) e `suMano` lo dice PRIMA di far scegliere il bersaglio; il
  messaggio conta il mana: «servono 4 mana e ne hai 3 (Diamond Valley non dà mana)» (`validazione._quanto_manca`, anche
  per le abilità). Test: in fondo a `tests/test_messaggi_mana.py`.
- «Ashnod più di uno non va su una creatura»: è la carta («target nonartifact creature»: dopo il primo è un artefatto).
  Il tavolo ora lo dice (`attivabili[].senza_bersagli` + `motivo`; `giaArtefatto` in app.js toccando la creatura) e
  Transmogrant non sceglie più da solo l'unico bersaglio possibile (poteva essere la creatura dell'avversaria).

## Rukh Egg, Relic Barrier e bersagli toccando la carta (2026-12-24)
- Marco: «rukh egg non va, e neanche relic barrier. il bersaglio lo scelgo sempre indicando la carta in gioco, no menu a
  tendina». REGOLA DEL TAVOLO: bersagli, sacrifici e scelte tra carte visibili si fanno SEMPRE toccando la carta (o la
  scheda del giocatore, o la magia in pila), illuminata; mai `<select>` né menu con i nomi delle carte, e mai un
  bersaglio scelto da solo perché è l'unico (eccezioni: `BERSAGLIO_OVVIO` e «target opponent», che è uno solo).
- `app.js`: `chiediBersaglio` anche per Chaos Orb, Atog / Diamond Valley e Millstone (prima menu); `sceltaInGioco`
  (id → comando) per le Scelte "scegli" con carte in campo, in mano o in pila (`id_carta` nella vista della pila) e per il
  banding, `classeScelta` le illumina, `toccaScelta` risponde. Le carte del grimorio (Demonic Tutor, Transmute Artifact)
  in un pop-up con le immagini (`disegnaSceltaDalGrimorio`). Pulsanti solo per risposte che non sono una carta
  (Worms of the Earth, Old Man of the Sea, «nessuna»).
- Rukh Egg: innesco «muore» con effetto «uovo_di_rukh» → `Partita.uova_schiuse` → `azioni._schiudi_le_uova` all'inizio
  della prossima fase finale (morto durante la fase finale: quella dopo). Il Bird va a chi controllava l'uovo;
  `Carta.colori_pedina` = "R", perché una pedina non ha un costo da cui leggere il colore.
- Relic Barrier: `abilita._TAPPA` legge anche «Tap target artifact.». Regia: `puo_tappare_nel_mantenimento` (anche Icy
  Manipulator) ti ferma nel mantenimento dell'avversaria se ha qualcosa di stappato da tappare; Relic Barrier non ferma il
  turno se può tappare solo sé stessa. AI: `politiche.artefatto_da_tappare`.
- Test: `tests/test_rukh_egg_relic_barrier.py`; prova nel browser: scenari «bersagli» e «scelte».
- Il drago (2026.12.24-2, Marco: «se con Diamond Valley rompo Rukh Egg deve entrare una pedina con un drago 4/4 volare»):
  la pedina si chiama «Rukh» (tipo Bird) e ha il disegno `app/web/pedina_rukh.svg` (`IMMAGINI_PEDINE` / `immagineDi` in
  comune.js, anche nell'anteprima); finché non entra, la scheda del giocatore dice «🐉 Rukh a fine turno» (`rukh_in_arrivo`).
- Animazione della nascita (stessa versione, Marco: «un drago che esce dall'uovo», cresce da piccolo a grande): evento «pedina»
  con `dati["schiuso"]` → vista `rukh_nati` → `app.js` `schiudiUovo` DOPO `disegna` (5,6 s): uovo che trema e si crepa, guscio
  che salta, draghetto, fiamme, drago adulto (`SVG_DRAGO`, stesso disegno del token) che vola sulla carta. Marco aveva detto
  «tipo Charmander che diventa Charizard»: sono personaggi di altri, i due draghi sono disegni nostri.
- Quale copia è bersagliata (2026.12.24-3, Marco: «quando bersagliano un Serendib e ne ho in campo 3, devo capire quale»):
  la vista della pila manda `bersagli` (tutti i riferimenti); `cartaEl` segna con 🎯 e bordo pulsante (rosso = colpo suo,
  blu = tuo) ogni carta `sottoTiro`; il riquadro della giocata mostra le copie in fila come sul tavolo, con quella giusta
  segnata e «il 2° da sinistra dei tuoi 3» (`bersagliDellaGiocata`). Scenario «tiro» in `prepara.py`.
- Mazzi negozio → casa automatici (2026.12.25-1, Marco: «vorrei gli stessi mazzi», «invio automatico»):
  `sincro_mazzi.pubblica_dal_negozio` (salvataggio, eliminazione, import, TCDecks e avvio di main.py) lancia dopo 3 s
  `tools/pubblica_mazzi.py` in un processo a parte, registro in `data/pubblica_mazzi.log`; solo dove esiste
  `data/pubblica_mazzi.json` (il PC che pubblica), mai nel gioco installato. L'operazione mensile resta come riserva.
  Casa = copia esatta del negozio (Marco: «preferisco che siano uguali i giochi sempre»): `importa` crea, sostituisce e
  TOGLIE, anche i mazzi fatti, cambiati o eliminati a casa (supera le regole del 2026-11-07); quelli solo di casa vanno
  prima in `dati/mazzi_messi_da_parte.json`. Succede quando il negozio pubblica qualcosa di nuovo. Uno stato senza
  «specchio» è di prima: il file si rilegge una volta. Test: `tests/test_sincro_mazzi.py`.
- Sorteggio della top 8 fermo (2026.12.25-1, Marco: «il torneo con i mazzi importati non va»): l'AI con Relic Barrier
  (Prison Song) contro un artefatto con un'abilità {T} sommava un numero a `valore_carta`, che è una tupla
  (`politiche.artefatto_da_tappare`, ora `valore_per_orb`). Circa un sorteggio su cinque con i mazzi del negozio.
- Greed (2026.12.25-2, Marco: «Greed non funziona»): costo «Pay N life» (`AbilitaAttivata.costo_vita`, pagato in
  `azioni.attiva`, non è un danno). AI: `politiche._conviene_pagare_vita`, a fine turno avversario.
- Tempo dell'avversaria (2026.12.25-2, Marco: «da casa l'avversario è lentissima a giocare»): la ricerca non aveva limiti
  (qui fino a 12 s a risposta). `regia.avanza` apre `ricerca.risposta()`: `TEMPO_RISPOSTA` in tutto, `TEMPO_SCELTA` a
  decisione; con meno di `MIN_PROVE` prove decidono le regole, con meno di `PROVE` il margine cresce. Fuori dal tavolo
  e nei test nessun limite. Se il tempo taglia le prove, «Annulla mossa» può dare una scelta diversa.
  `inneschi.analizza_inneschi` ricorda il risultato. Test: `tests/test_greed_e_tempo.py`.
- «Tappa Winter Orb» (2026.12.25-3, Marco: «nel mio mantenimento devo poter tappare winter orb con relic barrier e stappare
  tutte le terre»): lo stap viene prima del mantenimento, quindi il momento giusto è la fase finale dell'avversaria (la
  regia ci si ferma già). `app.js` `orbDaTappare`: pulsante e spiegazione nel banner con Relic Barrier o Icy Manipulator
  pronti e almeno due terre tue tappate. Test: `tests/test_winter_orb_relic_barrier.py`; scenario «winter_orb».
- Marco (2026-12-25): pubblicare SEMPRE le modifiche finite, così casa e negozio restano sincronizzati.
- Tutto accanto alle carte (2026.12.27-1, Marco: «vorrei muovere il mouse il meno possibile... alcune carte si attivano
  vicino a loro altre in alto a destra», «il tuo turno deve occupare meno spazio, più spazio al campo», e il blocco):
  i pulsanti del momento (fasi, attacchi, blocchi, mulligan, «paga», «Annulla bersaglio», «↶ Annulla») stanno in
  `#azioni-vicine` dentro `main` (`app.js` `disegnaAzioniVicine` / `posizionaVicine`): subito a destra delle tue carte
  nella fila dei permanenti, poi delle terre, poi della mano (la prima dove ci sta); altrimenti sul confine tra i campi
  sotto l'ultima carta toccata (`ancoraVicine`), senza coprire la pila. Sul telefono fissa in basso. La barra
  `#barra-combattimento` resta solo per la fine della partita; il riquadro `#turno` è una riga (testo intero nel title).
  Anteprima al passaggio del mouse (`comune.js` `posizionaAnteprima`): accanto alla carta, dal lato opposto al menu, tutta
  nello schermo, sopra i pop-up (z-index 100; prima stava sotto il riquadro della giocata).
  Carte tagliate nei pop-up: con `aspect-ratio` una carta piccola si allungava fino all'altezza del testo di riserva
  nascosto sotto l'immagine e `object-fit: cover` la tagliava ai lati: ora `.carta { min-height: 0 }`. Il riquadro della
  giocata avversaria non supera lo schermo, le carte si rimpiccioliscono con l'altezza e i pulsanti restano sempre visibili.
- Mishra's Factory tenuta per bloccare (2026.12.27-2, Marco: «se ho giù i Savannah Lions e l'avversaria ha una Mishra,
  deve usarla per difendersi quando è in difficoltà, non per pagare le magie»): tappata per il mana nel suo turno la
  Factory resta tappata nel turno di lui. `avversaria.factory_per_difendersi`: nel suo turno, o nel turno di lui prima
  dei blocchi, se lui ha creature che la Factory (3/3 pompandosi) ferma, che le sue creature non bloccano già, e lei è
  sotto pressione (vita ≤ `PRESSIONE_VITA` o quei danni la uccidono in `PRESSIONE_TURNI` turni). Allora `_lancia` e
  `_attiva` pagano con `pagamento_senza_la_factory` (altre fonti, e una tenuta per pagare {1} dell'animazione) e, se
  non basta, aspettano; tranne le creature e le magie su una creatura di lui. AI contro AI alla pari (400 partite,
  senza ricerca): serve contro l'umano. Test: `tests/test_factory_per_difendersi.py`.

## Mazzo Acqua Alta (2026-12-28)
- Marco: «caricami le carte mancanti nel nostro arena e anche il mazzo». Undici carte senza regole, ora attive (anche in
  `carte_base.json`): Dandân e Pirate Ship (`speciali.terra_per_attaccare` in `puo_attaccare`; `terra_per_vivere`: innesco
  di stato in `azioni._senza_la_loro_terra`, una volta sola, si sacrifica anche se l'Isola torna), Lord of Atlantis
  (effetto statico «tribu»: «Other X get +1/+1 and have ...», vale anche per altri signori scritti così), Merfolk
  Assassin (bersaglio «creatura_con_islandwalk»), Phantasmal Terrain (`Carta.tipo_scelto` sull'aura; la terra usa lo
  stesso `palude` di Evil Presence con `tipo_base`; due aure: vale l'ultima entrata), Magical Hack
  (`Carta.cambia_tipo_terra` cambia tipo e testo, `testo_prima` li rimette quando la carta cambia zona, anche da una
  magia; bersaglio «testo_con_terra» = solo dove c'è un tipo di terra scritto), War Barge (abilità «passaterra»,
  `Carta.barche`: se la barca lascia il campo nel turno la creatura è distrutta, `_barca_affonda`), Fishliver Oil,
  Energy Flux (`metti_inneschi`), Flood, Acid Rain (legge il tipo dal suo testo, come ora Tsunami: Hack in risposta vale).
- Scelte che non sono una carta (tipo di terra, «Island → Plains»): Scelta "scegli" con chiavi «tipo_island:<id>» e
  «hack_island_plains:<id>», nel tavolo pulsanti; per l'AI `avversaria.opzione_automatica`.
- AI (fondo di `avversaria.py`): `terra_che_gli_serve` (un'Isola dall'altra parte per Dandân e islandwalk) guida Terrain e
  Hack, `barca_da_usare` e `creatura_per_l_olio` preparano l'Assassin, Dandân non si lancia senza Isole.
- Test: `tests/test_acqua_alta.py`.

## iPad che non partiva (2026.12.29-1)
- Marco: «Non va…» (foto dell'iPad: «Non sono riuscito ad avviare il programma»). Dalla versione unita (2026.12.14-12)
  `app/maestro.py` importava `ProcessPoolExecutor`, che in Pyodide non c'è (`_multiprocessing`): il gioco non partiva. Ora
  l'import è facoltativo e senza processi il Maestro rivede tutto a fine partita. `tests/test_browser.py` toglie
  `_multiprocessing` come Pyodide. I test sul PC non bastano: a ogni consegna aprire `docs/` in un browser vero.
- «caricami anche il mazzo»: `docs/mazzi_pc.json` con tutti i 30 mazzi del negozio (letti da `data/carte.sqlite` il
  2026-12-29, compresi gli 8 di TCDecks; Marco ha detto sì sapendo che l'archivio è pubblico). Il gioco li importa
  all'avvio. Non si aggiorna da solo: i mazzi creati o cambiati dopo vanno ripubblicati.

## Tavolo più semplice, l'AI impara da sola (2026.12.30-1)
- Marco: «elimina dojo, registro, Miyagi. metti solo il modo perché da ogni partita l'AI continui a imparare e a giocare
  sempre meglio» e, per il menu dei salvataggi («🏆 Top 8 dei tuoi mazzi ▾»), «anche questo eliminalo». Tolti dal tavolo:
  link Dojo, pulsanti Registro e Maestro Miyagi con i loro pannelli, «🥋 Dove ho sbagliato?» a fine partita, il Maestro
  del tai chi a fine partita (`mostraMaestro` non si chiama più; il codice e `#maestro` restano, nascosti) e il menu
  dei salvataggi con Riprendi/✕. Senza `?incontro=` il tavolo riapre da solo l'ultimo incontro salvato non finito
  (`/api/salvataggi`, il primo che non è un torneo); il torneo si riapre dal link «Torneo». `dojo.html` e gli endpoint
  restano, ma il tavolo non ci porta più.
- L'apprendimento resta tutto e automatico: `memoria.registra_partita` (sideboard), il ripasso del Maestro in sottofondo
  (`maestro.avvia` + `preparaMaestro`, silenzioso: lezioni per `ai/lezioni.py`) e lo studio dell'esperienza
  (`ai/esperienza.py`): sul PC `main._studia_da_sola` in un thread; nel browser `app.js` `studiaLaPartita` chiama
  `/analisi` una volta per partita dopo l'animazione, con l'avviso «L'avversaria studia la partita…» (la pagina resta
  ferma qualche secondo: lì `_analizza` ha un limite di 20 s invece di 90).

## iPad fermo su «Preparo il tavolo… (2/3)» (2026.12.30-2)
- Marco: «Bloccato qui». In quel passo `ipad/ponte.js` leggeva IndexedDB e scaricava i file senza limiti di tempo: Safari
  a volte non risponde all'apertura di IndexedDB (WebKit 226547, si sblocca ricaricando). Causa probabile, non vista sul
  suo iPad. Ora tutto ha un limite (`conLimite`, `scarica`); la prima volta il gioco si ricarica da solo (`ricarica`,
  sessionStorage `osa-ricaricata`), la seconda chiede: «Riprova» o «Gioca senza i dati salvati» (`senzaDati`: cartella
  `/dati_provvisori`, nessuna scrittura). MAI andare avanti in `/dati` vuota: il primo salvataggio cancellerebbe i dati
  veri. Le scritte di attesa dicono il passo preciso (programma / mazzi e partite salvate).

## Mazzo Occhio per Occhio (2027.01.01-1)
- Marco: un mazzo bianco-rosso «con carte che si usano poco», da provare nel gioco. Dodici carte senza regole, ora attive
  (anche in `carte_base.json`): Fork, Eye for an Eye, Righteousness, Mana Clash, Aladdin, Mijae Djinn, Ydwen Efreet, King
  Suleiman, Witch Hunter, Brothers of Fire, Bottle of Suleiman, Karma. Justice NON si può usare: è di Ice Age.
- Fork: `azioni.copia_di_fork` mette in pila un `OggettoPila(copia=True)` con una Carta nuova (`colore_fisso` = "R"); il
  bersaglio nuovo è una Scelta "scegli" (carte da toccare, pulsanti per giocatori e «Stesso bersaglio»); con più bersagli
  (Fireball divisa) restano quelli di prima. Regia `fork_sulla_tua_magia`: con un Fork lanciabile in mano la tua magia in
  cima alla pila non si risolve da sola. AI: `politiche.fork`, `avversaria.bersaglio_di_fork`.
- Eye for an Eye: `Giocatore.occhi`, usato da `_occhio` / `_occhio_colpisce` in `danni_a_giocatore` e `modifica_vita`;
  vale anche se Reverse Damage previene gli stessi danni, e con Ali from Cairo restituisce tutti i danni.
- Monete: `azioni.moneta` (evento «moneta», `partita.rng`) → vista `monete` → `app.js` `mostraMonete`. Inneschi «attacca» e
  «blocca» messi dal combattimento; `combattimento.esce_dal_combattimento`.
- Aladdin: `Carta.artefatti_presi`, più artefatti, numerati con gli altri effetti in `_controllo_delle_aure`.
- Test: `tests/test_occhio_per_occhio.py`; scenario «fork». Studio: 42% su 576 partite AI contro AI (Acqua Alta 46%).

## iPad: lo studio in un Worker (2027.01.01-2)
- Marco: «su iPad il gioco si incanta un po' tra un match e l'altro». A partita finita la pagina rivedeva TUTTE le mosse
  (`/maestro`, chiamato finché non finiva, prima del consiglio di sideboard) e poi studiava fino a 20 s (`/analisi`): nel
  browser Python ferma la pagina. Ora con `window.PONTE` `preparaMaestro` chiede solo il consiglio, e `studiaLaPartita`
  chiama `/studio?numero=N` (`app/studio.py` `prepara`: un file in `DATI/studio`, resta lì se si chiude il gioco, massimo 3)
  e `ponte.js` `studiaInDisparte`, che fa lavorare un Web Worker (`ipad/studio.js`) con un Python suo: `studio.studia` non
  scrive niente e ritorna lezioni, errori, esperienza e analisi; `studio.applica` le scrive nella pagina. Finito, il Worker
  si chiude (memoria). Se non riesce, quella partita non si studia. Il PC resta com'era (thread e processi).
- Misura nel browser (Chromium, partita di 12 turni): pagina ferma 6 s prima, 0 dopo. Non provato su un iPad vero.
  Test: `tests/test_studio_in_disparte.py`.

## Fireball su più bersagli (2027.01.01-3)
- Marco: «se faccio 2+2 paga 1 di evocazione, 2 danni, 1 cambio bersaglio e 2 danni a un altro: 6 in totale» e «verifica se
  può fare 3, poi 1, poi 2»: NO, Oracle «X damage divided evenly, rounded down»: sempre danni uguali. Il motore faceva già
  il conto giusto; era il tavolo a far toccare un solo bersaglio. Ora la vista manda `divisa_con` (mana che hai) per le
  magie della mano con `max_bersagli` != 1 e `app.js` `iniziaDivisa` / `toccaDivisa` / `bottoniDivisa`: tocchi i bersagli
  (di nuovo = si toglie), − e + per i danni A TESTA, conto scritto accanto alle carte, «Lancia (6 mana)». La X del comando
  è il totale (danni × bersagli). La divisione si fa alla risoluzione tra i bersagli ancora validi (prima la parte di chi
  spariva andava persa). Test in `tests/test_magie_fondamentali.py`; scenario «fireball».
