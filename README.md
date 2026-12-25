# Old School Arena

Gioca a Magic Old School 93/94 (regole Swedish) sul tuo PC contro un'avversaria AI, scrivendo i comandi in italiano.

## Avvio su Windows
1. Installa Python 3.11 o superiore (spunta "Add Python to PATH").
2. Fai doppio clic su `avvia.bat`. La prima volta installa tutto, poi apre il browser su http://127.0.0.1:8000.

## Giocare dall'iPad (stessa rete Wi-Fi di casa)
1. Sul PC fai doppio clic su **`avvia_ipad.bat`** (invece di `avvia.bat`).
2. La finestra nera mostra l'indirizzo da aprire in Safari sull'iPad (tipo `http://192.168.1.23:8000`) e la password.
   La prima volta Windows può chiedere il permesso per Python sulle reti private: «Consenti».
3. Sull'iPad apri quell'indirizzo, metti la password (il nome utente non conta): Safari la ricorda.
- La password è nel file `data\password.txt`: puoi cambiarla scrivendone un'altra. Dal PC stesso non serve.
- Sull'iPad: tocco = clic; **tieni premuta una carta** per vederla grande.
- Funziona solo in casa (stessa rete). Il PC deve restare acceso con la finestra nera aperta.

## PC di casa (gioco installato)
Installato con l'installatore in `%LOCALAPPDATA%\OldSchoolArena` (`python\`, `gioco\`, `dati\`, `Avvia.bat`).
- **Aggiornamenti**: a ogni avvio il gioco controlla su GitHub (archivio privato `Smarcolo/old-school-arena-pc`) se
  c'è una versione nuova e la installa da solo. Serve un codice di accesso: un token GitHub *fine-grained* di sola
  lettura (permesso «Contents: Read-only», solo l'archivio `old-school-arena-pc`). Se manca o è scaduto, la finestra
  nera chiede di incollarlo (tasto destro o Ctrl+V, poi Invio; solo Invio = salta) e lo salva in
  `dati\aggiornamenti.json`. Il codice non va mai nel progetto né nell'installatore.
- **Mazzi dal negozio**: a ogni mazzo salvato o eliminato e a ogni avvio il PC del negozio pubblica da solo i suoi
  mazzi; per sicurezza anche il 1° di ogni mese alle 9:00 (operazione pianificata
  «Old School Arena - pubblica mazzi», `tools\pubblica_mazzi.bat`, registro in `data\pubblica_mazzi.log`; solo se
  qualcosa è cambiato). A casa, a ogni avvio, il gioco li scarica se sono nuovi e scrive per esempio «Mazzi
  sincronizzati: 2 nuovi, 3 aggiornati». I mazzi di casa diventano uguali a quelli del negozio: quelli che al
  negozio non ci sono si tolgono (i mazzi fatti solo a casa restano in `dati\mazzi_messi_da_parte.json`). Pagina Mazzi: «Sincronizza mazzi
  adesso». Senza rete si gioca con i mazzi che ci sono.
- Al negozio, a mano: `.venv\Scripts\python.exe tools\pubblica_mazzi.py` (`--forza` per caricare comunque;
  `registra` per rifare l'operazione pianificata).

## Primo avvio: carte e mazzi dei tornei
Nell'editor dei mazzi («Mazzi» in alto):
1. «Importa carte da Scryfall»: scarica tutte le carte dei set ammessi (pochi secondi, serve internet).
2. «Aggiorna mazzi da TCDecks»: scarica la top 8 degli ultimi 3 tornei Old School (circa un minuto).
Da quel momento, con l'avversaria su «Automatico», ogni incontro è contro uno di quei mazzi, scelto a caso tra quelli
che il motore sa giocare. Se l'elenco dei tornei non si legge, incolla l'indirizzo di un singolo mazzo TCDecks.
Le carte di quei mazzi che il motore non conosce ancora le trovi segnalate nell'analisi del mazzo.

## Avvio su Mac/Linux
```
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app.api.main:app
```

## Il tavolo
- In alto il **banner del turno**: dorato quando è il tuo turno, rosso quando è dell'avversaria. Mostra la fase
  (Stap → Mantenimento → Pescata → Principale 1 → Combattimento → Principale 2 → Finale), cosa succede adesso,
  cosa puoi fare e i pulsanti giusti per quel momento: «⚔ Vai al combattimento», «Vai ai danni»,
  «Lascia risolvere», «Fine turno».
- Le carte che puoi giocare in quel momento sono **illuminate in verde** (per esempio Giant Growth dopo i blocchi:
  è l'ultima occasione prima dei danni).
- Le carte si vedono con la loro immagine, sempre nella cornice originale del 1993 (bordi neri quando esistono):
  la prima volta si scaricano da Scryfall, poi restano in `data/immagini/93/`. Senza internet compare una carta
  disegnata con nome, costo e testo. Passando il mouse la vedi ingrandita.
- Sotto il tuo campo c'è **la tua mano**; dell'avversaria vedi solo i dorsi. Le carte tappate sono girate di lato.
- Le tue magie e abilità si risolvono da sole. Quando gioca l'avversaria, la sua carta compare in primo piano:
  «Lascia risolvere» oppure «Rispondi» (se hai qualcosa da giocare). Mind Twist, Millstone e Mirror Universe
  vanno da soli sull'avversaria, senza cliccare il bersaglio.
- Nel riquadro della giocata avversaria compaiono le carte con cui puoi rispondere: un clic e la giochi
  (Counterspell, Mana Drain e i Blast colpiscono da soli la magia appena lanciata).
- I punti vita sono grandi accanto al nome (verdi i tuoi, rossi dell'avversaria): quando cambiano lampeggiano e
  mostrano di quanto; sotto i 6 pulsano.
- Mana a mano: clicchi una terra (o Mox, Lotus, City of Brass...) e scegli il colore; il mana resta in riserva
  e la magia che lanci lo usa per primo. Se non tappi niente, il programma tappa da solo.
- Quando ti attaccano ti fermi prima dei blocchi se puoi fare qualcosa (es. animare Mishra's Factory, che poi può
  anche tapparsi per darsi +1/+2 mentre blocca); nella fase finale dell'avversaria ti fermi se hai un istantaneo
  (Ancestral Recall) o un'abilità da usare.
- **↶ Annulla** (in alto nel banner, anche nel riquadro della giocata avversaria; Ctrl+Z sul PC): torna a prima
  della tua ultima mossa, con tutto quello che è successo dopo. Fino a 15 mosse indietro, dentro la partita in corso.
- A fine turno, con più di 7 carte in mano, scegli cosa scartare cliccando le carte.
- Accanto al campo di ogni giocatore ci sono il grimorio (coperto, con il numero di carte) e il cimitero (si vede
  l'ultima carta, con il numero; clic per vederle tutte), tuoi e dell'avversaria, come sul tavolo vero.
- Con Field of Dreams in campo la carta in cima a ogni grimorio è scoperta sopra il mazzo.
- Si gioca solo con i clic: carta in mano = giocala; tua creatura = attacca (nella fase principale 1, poi
  «⚔ Attacca con N» in alto) o usa un'abilità (se può fare entrambe compare un piccolo menu); terra = mana.
  Per le magie con bersaglio clicchi la magia e poi il bersaglio («Annulla» per ripensarci).

## Deck builder («Mazzi» in alto)
- Scheda «Carte»: il mazzo diviso per tipo (creature, istantanei, stregonerie, artefatti, incantesimi, terre) con
  la miniatura di ogni carta e i pulsanti − / + / «→ SB» (sposta in sideboard), e la sideboard sotto.
- A destra «Aggiungi carte»: cerca per nome, filtra per colore (W U B R G, ◇ = incolore e terre) e tipo; clic
  sull'immagine aggiunge una copia al mazzo, «SB» alla sideboard.
- Scheda «Testo / incolla lista»: incolli una lista intera (anche copiata da TCDecks) e la scheda «Carte» si aggiorna.
- Sotto, l'analisi: legalità Swedish, curva di mana, carte che il motore non sa ancora giocare.

## Sideboard tra una partita e l'altra
A fine partita compare il consiglio: cosa mettere dentro e cosa togliere contro l'avversaria, con il motivo
(es. «+3 Red Elemental Blast — l'avversaria gioca blu (Counterspell, Ancestral Recall)»), basato sulle carte sue
che hai visto finora. «Applica e gioca», «Applica e ritocca» (apre il pannello Sideboard già compilato) o «Lo faccio io».

## Mazzi pronti
- «Millstone Dreams (Mr. Pox)»: 2° posto TCDecks, con sideboard. Chaos Orb non si può lanciare sul tavolo: qui
  distrugge un permanente a tua scelta e poi se stesso. Sylvan Library pesca sempre le due carte in più (poi scegli
  quali due rimettere in cima o tenere pagando 4 vita).
- Nell'editor dei mazzi puoi incollare una lista copiata dalla pagina di TCDecks così com'è (con «Instants [13]»,
  «Land [19]», la sideboard in fondo): viene letta correttamente.

## Comandi
- `tengo` / `mulligan` a inizio partita (mulligan London); dopo un mulligan, `in fondo <carte>` per scegliere
  quali carte mettere in fondo al mazzo (oppure i pulsanti e un clic sulle carte).
- `gioca <carta>`: gioca una terra o lancia una magia (paga il costo tappando le terre da solo).
- `gioca fireball x=5 su avversaria`: per le magie con X (dall'interfaccia ti viene chiesto il valore).
  Fireball su più bersagli: `gioca fireball x=6 su avversaria e grizzly bears` (X diviso in parti uguali per
  difetto, {1} in più per ogni bersaglio oltre il primo).
- `gioca counterspell su <magia in pila>`, `gioca regrowth su <carta nel tuo cimitero>`, `scelgo <carta>` per Demonic Tutor
  e per Balance (scegli una per una le terre, le carte in mano e le creature da perdere).
- `gioca <carta> su <bersaglio>`: per le magie con bersaglio, es. `gioca giant growth su grizzly bears`,
  `gioca lightning bolt su avversaria`. Dall'interfaccia: clicchi la magia, poi il bersaglio.
- `attiva <carta> [su <bersaglio>]`: usa un'abilità della carta, es. `attiva shivan dragon`,
  `attiva prodigal sorcerer su avversaria`. Dall'interfaccia: clic sulla carta in campo.
- `danni su <creatura>` o `danni 2 su <creatura>, 1 su <altra>`: quando con il banding tocca a te dividere i danni.
- `concedo`: abbandoni la partita in corso.
- `paga` / `non pago`: quando una carta chiede di pagare o subire (es. Force of Nature nel tuo mantenimento).
- `tappa <carta>`: tappa per mana; `mana` mostra la riserva. Il mana non usato a fine fase si perde (niente mana burn nel Swedish).
- `passa`: passi la priorità. Se c'è qualcosa in pila si risolve, altrimenti si va alla fase dopo.
- `fine turno`: chiudi il turno (risolvendo quello che hai in pila).
- `attacca con <carte>` (separate da virgola o «e»), `attacca con tutto`, `non attacco`. Con «+» le creature
  attaccano in banda: `attacca con benalish hero + grizzly bears`.
- `blocca <attaccante> con <tua creatura>; <altro attaccante> con <altra creatura>`, `nessun blocco`.
  Dall'interfaccia: clicchi una tua creatura e poi l'attaccante, poi «Conferma blocchi».
- `mano`, `stato`, `pesca [n]`, `vita <+/-n>`, `giudice <domanda>`, `aiuto`.

Puoi anche cliccare una carta in mano per giocarla o sul campo per tapparla, e usare i pulsanti Passa e Fine turno.

## Mazzi
Dal tavolo, «Mazzi» apre l'editor: incolli o scrivi la lista («4 Lightning Bolt», una riga «Sideboard» per la
sideboard), cerchi le carte e le aggiungi con un clic. L'analisi dice se il mazzo è legale per le regole Swedish
caricate, quali carte il motore non sa ancora giocare e se mancano fonti di mana per qualche colore.
Prima di «Nuovo incontro» scegli il tuo mazzo e quello dell'avversaria.

## Torneo (top 8)
Dalla pagina «Torneo»: scrivi il nome di un torneo di TCDecks (per esempio «Plague 5»; vuoto = il più recente),
scegli il tuo mazzo e quale piazzato sostituisci (di default l'8°). L'app carica i 7 mazzi veri della top 8 e fa
quarti, semifinali e finale al meglio di tre: gli incontri tra gli altri si giocano da soli, i tuoi li giochi tu
(«Gioca il tuo incontro»). Se vieni eliminato, il resto del torneo si simula fino al vincitore.
Senza internet usa i mazzi di quel torneo già scaricati. Le carte che il database non conosce vengono sostituite
da terre base (lo dice l'avviso): importa prima le carte da Scryfall.

## Incontri
Si gioca al meglio di tre: nella prima partita chi inizia si decide con il lancio della moneta, nelle successive
inizia chi ha perso. A fine partita il pulsante «Partita 2» (o 3) avvia la successiva; `concedo` abbandona la partita.
Prima della partita successiva, «Sideboard» apre il pannello per scambiare carte tra mazzo e sideboard (una per una).
Anche l'avversaria fa la sua sideboard, in base alle carte che le hai fatto vedere.

Incontri e tornei si salvano da soli dopo ogni mossa (in `data/salvataggi.sqlite`): se chiudi l'app, alla
riapertura li ritrovi nel menu in alto accanto a «Riprendi» (✕ elimina il salvataggio).

## Cosa funziona oggi
- Partita a due con mazzi di prova, turni e fasi, una terra per turno, stap e pescata automatici.
- Mana, pila e priorità: si lanciano le creature, che entrano con debolezza da evocazione. Niente mana burn, come nel Swedish (attivabile da `regole_swedish.json`).
- Istantanei con bersaglio: Lightning Bolt e Giant Growth, anche in risposta l'uno all'altro.
- Le carte fondamentali del 93/94: Power 9 (Black Lotus, Mox, Ancestral Recall, Time Walk, Timetwister), Sol Ring,
  terre doppie, City of Brass, Strip Mine, Library of Alexandria, Swords to Plowshares, Terror, Counterspell,
  Mana Drain, Disenchant, Shatter, Fireball, Disintegrate, Psionic Blast, Braingeyser, Mind Twist, Demonic Tutor, Regrowth,
  Wheel of Fortune, Balance, Wrath of God, Armageddon, Dark Ritual, Red/Blue Elemental Blast, Icy Manipulator, Atog,
  Mishra's Factory, Moat, The Abyss, Hypnotic Specter, Sengir Vampire, Erhnam Djinn, Kird Ape, Sedge Troll,
  Disrupting Scepter, Su-Chi, Triskelion, Juggernaut, Ali from Cairo.
- Combattimento: attacchi, blocchi (anche più creature sullo stesso attaccante), danni, Giant Growth dopo i blocchi.
- Abilità attivate semplici: pompaggio (Shivan Dragon, Frozen Shade), danno (Prodigal Sorcerer) e rigenerazione
  (Drudge Skeletons, Uthden Troll, Will-o'-the-Wisp): lo scudo vale fino a fine turno e compare sulla carta.
- Abilità innescate comuni: Juzám Djinn, Serendib Efreet, Black Vise, Howling Mine, Ivory Tower, Ball Lightning,
  Force of Nature (con la scelta «paga o subisci»), effetti quando una creatura entra in campo.
- Incantesimi: aure sulle creature (Holy Strength, Unholy Strength, Giant Strength, Firebreathing, Flight) e
  globali (Crusade, Bad Moon). Si lanciano come le magie con bersaglio: clic sull'aura, poi sulla creatura.
- Abilità: volare, raggiungere, passaterre, difensore, cautela, rapidità, travolgere, attacca per primo (dopo i suoi
  danni puoi ancora rispondere prima dei danni normali),
  protezione da un colore (White Knight, Black Knight) e dagli artefatti, banding (Benalish Hero, Timber Wolves:
  quando tocca a te dividere i danni la partita si ferma e scegli tu; l'avversaria sceglie da sola).
- Editor dei mazzi con analisi e mazzi salvati.
- Immagini delle carte: passando il mouse su una carta compare l'immagine (scaricata da Scryfall la prima volta,
  poi tenuta in `data/immagini/`; senza internet si gioca lo stesso, solo senza immagini).
- Sconfitta a 0 vita o pescando da grimorio vuoto; registro eventi.
- Avversaria base: gioca terre, lancia la creatura più cara che può pagare, usa Lightning Bolt sulle tue creature o su di te, attacca quando non rischia, blocca con giudizio, usa Giant Growth e le abilità delle sue creature.
- Giudice (riquadro accanto al registro): risponde con le regole scritte in `data/regole/` (formato Swedish, turno,
  pila, combattimento, abilità, chiarimenti sui casi difficili). Sono una bozza da verificare.
- Regole Swedish in `app/cards/regole_swedish.json`: set ammessi, 7 carte bandite e 23 ristrette, niente mana burn,
  mulligan London.

## Carte reali
Le carte in `app/cards/carte_base.json` sono dati di prova scritti a mano: l'import da Scryfall le sovrascrive con i dati ufficiali.
`python -m app.cards.scryfall` importa le carte dei set ammessi da Scryfall nel database locale.

## Test
`python -m pytest -q`
