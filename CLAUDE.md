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
- Tavolo: sta in una schermata (altezza carte `--h` in `stile.css` calcolata dall'altezza della finestra), giudice e
  registro in pannelli che si aprono dai pulsanti in alto, messaggi come avviso che sparisce, cimitero a richiesta.
  Immagini con `?v=1993` (`comune.js` `urlImmagine`) per non riusare quelle moderne nella cache del browser.
- Tavolo (`app/web/app.js`): carte come immagini fisse (`faccia`, ripiego `facciaTestuale`), banner `#turno` con
  fase spiegata (`fase()`), cosa fare (`cosaFare()`) e pulsanti del momento (`azioniTurno()`); mano in `#mano`.
  `vista` manda per ogni carta dell'umano `giocabile` (mano: lanciabile ora con almeno un bersaglio valido;
  campo: abilità attivabile) e per il combattimento i passi fatti. Immagini sempre con cornice 1993
  (`immagini.STAMPE_PREFERITE`, ricerca `frame:1993`).
- Deck builder (`mazzi.js`): modello `mazzo`/`side` in JS, testo sempre allineato (si salva quello);
  `analizza` manda `carte` (tipo, costo...) per raggruppare; `/api/carte` ha i filtri `colore` e `tipo`.
- Consiglio di sideboard (`ai/consigli.py`, `/api/partite/{id}/consiglio-sideboard`): giudica le carte dal testo
  Oracle (odio di colore, distruzione artefatti/incantesimi, rimozioni, minacce, contromagie) contro le carte
  dell'avversaria viste (`Incontro.viste`); se ne ha viste meno di 6 non terre usa la lista del mazzo avversario
  (campo `base` nella risposta); pop-up a fine partita nel tavolo.
- `app/judge/` — indice FTS5 dei testi in `data/regole/*.md` e risposte del giudice.
- `app/ai/` — avversaria. Usa solo le funzioni pubbliche di `engine`.
- `app/commands/` — `parser.py` (testo → Comando) ed `esegui.py` (Comando → azione + messaggio).
- `app/regia.py` — flusso umano contro AI: esegue i comandi, fa agire l'AI quando ha la priorità e salta le
  priorità dell'umano a pila vuota fuori dalle sue fasi principali.
- `app/incontro.py` — incontro al meglio di tre: prima partita a moneta, poi inizia chi ha perso; mazzi nuovi
  a ogni partita dalle `Lista` (mazzo + sideboard) dell'incontro; `cambia_sideboard` (scambi uno per uno, solo tra
  le partite); `viste` = carte giocate da ciascuno. L'AI fa la sua sideboard in `ai/sideboard.py`. L'API tiene gli incontri (`partite: dict[id, Incontro]`), `/api/partite/{id}/prossima`.
- `app/salvataggio.py` — `Archivio`: incontri e tornei salvati con pickle in `data/salvataggi.sqlite` dopo ogni
  mossa (`main._salva`) e ricaricati all'avvio; gli incontri di un torneo stanno dentro il torneo. Per questo niente
  lambda negli oggetti salvati: i mazzi si costruiscono con `database.CostruttoreMazzi`. Un salvataggio illeggibile
  (codice cambiato) si salta. `/api/salvataggi` (GET, DELETE), menu «Riprendi» nel tavolo.
- `app/torneo.py` — top 8 simulata: 7 mazzi veri di un torneo (tcdecks.carica_torneo, per nome; senza rete i mazzi
  salvati) + il mazzo dell'umano al posto scelto; tabellone 1-8, 4-5, 2-7, 3-6; incontri AI contro AI giocati da
  `app/simulazione.py` (gioca_da_sola / gioca_incontro_da_solo); l'incontro dell'umano è un Incontro normale.
  Pagina `/torneo.html` (menu dei tornei pronti + «Altro torneo»; se vince l'umano animazione «CAMPIONE!», `festa()`,
  una volta per torneo); il tavolo riapre un incontro con `index.html?incontro=<id>`.
- `app/api/main.py` — FastAPI; serve anche il frontend statico in `app/web/`. Le richieste `/api/` si servono una
  alla volta (dipendenza globale `_serializza` con un lock): stato e connessione SQLite sono condivisi.
  Le liste dell'`Incontro` sono copie: la sideboard non cambia il mazzo del partecipante nei turni successivi.
- `app/avvio.py` — avvio: `python -m app.avvio` (solo questo PC) o `--rete` (`avvia_ipad.bat`: host 0.0.0.0, password
  in `data/password.txt` creata la prima volta, indirizzo per l'iPad). Il middleware `password_dalla_rete` in
  main.py chiede la password (HTTP Basic) a chi non arriva da 127.0.0.1, solo se `OSA_PASSWORD` è impostata.
  `comune.js`: pressione lunga = anteprima della carta (iPad), il clic dopo la pressione si annulla.
- «Annulla» (`main.storia`, `/api/partite/{id}/annulla`): prima di ogni comando dell'umano che cambia qualcosa si
  tiene l'incontro serializzato (pickle, max 15, solo in memoria); annullare lo rimette in `partite` (e nel torneo).
  La storia si svuota con la partita successiva e a incontro finito.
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
