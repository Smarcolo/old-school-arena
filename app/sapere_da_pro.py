"""Il sapere dell'allenatore: come un giocatore esperto usa le carte dell'Old School e come si gioca un mazzo.

Sono consigli di strategia, non regole: le regole stanno nel motore e nel giudice. Ogni consiglio parla solo di quello
che la carta fa davvero (testo Oracle controllato nel database delle carte il 2026-10-26).
`guida_mazzo` riconosce il tipo di mazzo dai numeri (creature, bruciature, contromagie...) e dice il piano di gioco,
come fare il mulligan e come usare le carte chiave.
"""
import unicodedata

from app.engine import mana
from app.engine.stato import Carta

# nome della carta -> consiglio da pro (detto all'umano, l'avversaria è «lei»)
CONSIGLI_CARTE = {
    "Ancestral Recall": "Tre carte per {U}. È un istantaneo: da pro si lancia alla fine del turno di lei, a meno che "
                        "ti servano subito (una terra da giocare, una risposta).",
    "Time Walk": "Un turno in più: rende il massimo quando hai creature pronte ad attaccare e una terra da giocare. "
                 "Al primo turno, a vuoto, vale poco.",
    "Black Lotus": "Tre mana una volta sola: tienilo per un'apertura esplosiva (una minaccia grossa al primo turno, un "
                   "Mind Twist enorme), non per lanciare una carta qualunque.",
    "Sol Ring": "Due mana per uno: giocalo il prima possibile.",
    "Mox Emerald": "Mana gratis: si gioca subito.",
    "Mox Jet": "Mana gratis: si gioca subito.",
    "Mox Pearl": "Mana gratis: si gioca subito.",
    "Mox Ruby": "Mana gratis: si gioca subito.",
    "Mox Sapphire": "Mana gratis: si gioca subito.",
    "Mind Twist": "Lei scarta X carte a caso: nei primi turni, con Dark Ritual o Black Lotus, può chiudere la partita. "
                  "Non mettere X più alto delle carte che ha in mano.",
    "Demonic Tutor": "Cerca la carta che risolve la situazione di adesso: una rimozione se sei sotto, Time Walk o "
                     "Ancestral se sei avanti. Non sempre la più forte in assoluto.",
    "Balance": "Pareggia terre, carte in mano e creature verso chi ne ha meno: è fortissima quando sei tu ad averne "
               "meno. Da pro: prima svuoti la mano, poi Balance.",
    "Wrath of God": "Distrugge tutte le creature: aspetta che lei ne abbia messe in campo più di te.",
    "Swords to Plowshares": "Rimozione da {W} istantanea: tienila per una minaccia vera (Juzám, Serra, Erhnam, "
                            "Specter), non per la prima creaturina. Lei guadagna vita pari alla forza: un prezzo che "
                            "paghi volentieri.",
    "Lightning Bolt": "3 danni per {R}: prima le creature chiave (Specter, Birds, Lions), in faccia solo per chiudere "
                      "o alla fine del turno di lei.",
    "Chain Lightning": "3 danni per {R}, ma è una stregoneria: si gioca solo nel tuo turno. Se lei ha {R}{R} può "
                       "copiarla.",
    "Psionic Blast": "4 danni a qualsiasi bersaglio, ma 2 li prendi tu: per uccidere una creatura grossa o chiudere, "
                     "non quando sei basso di vita.",
    "Counterspell": "Tieni {U}{U} aperti nel turno di lei. Contrasta le minacce vere e le magie che cambiano la "
                    "partita (Mind Twist, Balance, Armageddon), non tutto quello che lancia.",
    "Mana Drain": "Come Counterspell, in più il mana della magia contrastata ti arriva nella tua prossima fase "
                  "principale: preparati a usarlo subito.",
    "Disenchant": "Il bersaglio migliore è quello che le dà più vantaggio ogni turno: Moat, Black Vise, Sylvan "
                  "Library, Sol Ring, o un Mox se le toglie l'unico mana di un colore.",
    "Shatter": "Distrugge un artefatto: Sol Ring, Black Vise, un Mox che le dà un colore, Nevinyrral's Disk.",
    "Divine Offering": "Distrugge un artefatto e guadagni vita pari al suo costo: ottima contro Su-Chi, Disk, Juggernaut.",
    "Crumble": "Costa solo {G} ed è istantaneo, ma lei guadagna vita pari al costo dell'artefatto: perfetta sui Mox, "
               "Sol Ring e Black Vise; su Juggernaut o Disk le regala 4 vite.",
    "Chaos Orb": "Va sul permanente che ti fa più male: spesso una creatura grossa o un artefatto chiave.",
    "Strip Mine": "Usala presto sulla sua terra doppia o sull'unica fonte di un colore: la tieni indietro col mana.",
    "Sinkhole": "Nei primi turni sulla terra che le serve di più (la doppia, o l'unica di un colore).",
    "Stone Rain": "Nei primi turni sulla terra che le serve di più (la doppia, o l'unica di un colore).",
    "Armageddon": "Distrugge tutte le terre: giocalo quando sei avanti in campo (creature già in gioco, Mox) e lei no.",
    "Juzám Djinn": "5/5 per 4 che ti fa 1 danno a ogni tuo mantenimento: è un orologio, si gioca per attaccare "
                   "subito, non per difendersi.",
    "Erhnam Djinn": "4/5 per 4: a ogni tuo mantenimento una sua creatura prende passaforeste. Sceglila tra quelle "
                    "che fanno meno male.",
    "Serendib Efreet": "3/4 volante per 3 che ti fa 1 danno a ogni tuo mantenimento: va giocata per attaccare.",
    "Serra Angel": "4/4 volante con cautela: attacca e resta comunque pronta a bloccare.",
    "Hypnotic Specter": "Quando la danneggia, lei scarta una carta a caso: giocalo presto e proteggilo. Se ce l'ha lei, "
                        "è la prima cosa da togliere.",
    "Sengir Vampire": "4/4 volante che cresce ogni volta che una creatura che ha danneggiato muore nel turno.",
    "Black Knight": "Attacca per primo e ha protezione dal bianco: Swords non lo colpisce e le creature bianche non "
                    "lo bloccano.",
    "Savannah Lions": "2/1 per {W}: si gioca al primo turno e attacca subito. Ogni turno di ritardo sono 2 danni persi.",
    "Kird Ape": "Con una Foresta è 2/3 per {R}: si gioca al primo turno e attacca.",
    "Birds of Paradise": "Mana di ogni colore: giocala al primo turno, accelera e sistema i colori.",
    "Mishra's Factory": "Per {1} diventa una 2/2: attacca quando lei è tappata. Il trucco da pro: quando blocca può "
                        "tapparsi da sola per +1/+1 e reggere un attaccante più grosso.",
    "Maze of Ith": "Ferma l'attaccante più forte ogni turno: usalo dopo che lei ha dichiarato gli attaccanti.",
    "Library of Alexandria": "Con esattamente 7 carte in mano peschi una carta in più: non giocare tutto, tieni la "
                             "mano a 7.",
    "Sylvan Library": "Ogni turno guardi 2 carte in più: paga 4 vite solo per una carta che vale davvero (rimozione, "
                      "minaccia), le altre rimettile in cima.",
    "Fireball": "X danni, anche divisi tra più bersagli ({1} in più per ogni bersaglio oltre il primo): ottima per "
                "chiudere la partita.",
    "Regrowth": "Riprendi la carta più forte del tuo cimitero: Ancestral, Time Walk, Mind Twist, Balance...",
    "Timetwister": "Sette carte nuove a tutti e due: conviene quando tu hai la mano vuota e lei ne ha ancora tante.",
    "Wheel of Fortune": "Mano nuova di 7 carte per tutti e due: conviene quando hai giocato tutto e lei no.",
    "Braingeyser": "Pesca X: ottimo modo di usare il mana in più quando la partita si allunga.",
    "Underworld Dreams": "1 danno a lei per ogni carta che pesca: con Timetwister o Wheel of Fortune diventa devastante.",
    "Nevinyrral's Disk": "Entra tappato; poi distrugge artefatti, creature e incantesimi (anche i tuoi, le terre no). "
                         "Fallo saltare quando lei ha in campo più di te.",
    "Royal Assassin": "Distrugge una creatura tappata: chi ti attacca rischia. Tienilo stappato nel turno di lei.",
    "Sedge Troll": "Si rigenera con {B}: tieni un mana nero aperto quando attacca o blocca.",
    "Moat": "Le creature senza volare non attaccano: perfetto se le tue volano o se non ne hai.",
    "Millstone": "Macina 2 carte: nei mazzi di controllo vinci quando il suo grimorio finisce.",
    "Mirror Universe": "Scambi i punti vita nel tuo mantenimento: usalo quando ne hai pochi e lei tanti.",
    "Black Vise": "Nel suo mantenimento lei prende 1 danno per ogni carta in mano oltre la quarta: giocalo al primo "
                  "turno contro un mazzo lento.",
    "Atog": "Sacrificando artefatti prende +2/+2 per ognuno: diventa letale all'improvviso. Tienilo per chiudere.",
    "Ankh of Mishra": "2 danni a chi gioca una terra: fa più male a chi ne gioca tante.",
    "Earthquake": "X danni a tutte le creature senza volare e a ogni giocatore: usalo quando le sue creature di terra "
                  "sono più delle tue, o per chiudere.",
    "Terror": "Distrugge una creatura non nera e non artefatto, senza rigenerazione: va sulla sua minaccia migliore.",
    "Dark Ritual": "Tre {B} per uno: solo se ti fa lanciare subito qualcosa di grosso (Specter al primo turno, Mind "
                   "Twist), mai per tenere il mana.",
    "Blue Elemental Blast": "Contrasta una magia rossa o distrugge un permanente rosso per {U}: tienila per la sua "
                            "minaccia rossa migliore.",
    "Red Elemental Blast": "Contrasta una magia blu o distrugge un permanente blu per {R}: perfetta contro Counterspell "
                           "e Ancestral.",
    "City of Brass": "Ogni volta che la tappi prendi 1 danno: usala per ultima quando hai altre fonti.",
    "Control Magic": "Prendi la sua creatura migliore: è una rimozione che ti dà anche una minaccia.",
    "Old Man of the Sea": "Tappalo per prendere una sua creatura con forza 2 o meno, e lascialo tappato nel tuo stap per "
                          "tenerla. Va bene anche su chi ti sta attaccando: esce dal combattimento.",
    "Amnesia": "Lei scarta tutto tranne le terre e ti mostra la mano: giocala quando ha tante carte e non può "
               "neutralizzarla.",
    "Steal Artifact": "Prendi il suo artefatto migliore. Con Ashnod's Transmogrant anche una sua creatura diventa un "
                      "artefatto, e la puoi rubare.",
    "Ashnod's Transmogrant": "Su una sua creatura prepara Steal Artifact; su una tua è un +1/+1 a sorpresa dopo i "
                             "blocchi, ma da artefatto teme Shatter e Disenchant.",
    "Diamond Valley": "Sacrifica la creatura che sta già per morire, o quella rubata che sta per tornare a casa: "
                      "guadagni la sua costituzione.",
    "Su-Chi": "4/4 per 4: quando muore ti dà 4 mana incolori, da usare subito.",
    "Scavenger Folk": "Distrugge un artefatto quando serve: tienila pronta per il suo Sol Ring o il suo Disk.",
    "Drain Life": "Danni pagati con mana nero, e guadagni la stessa vita: buona per rimuovere e recuperare insieme.",
    "Disintegrate": "X danni, e la creatura colpita non si rigenera: perfetta contro Sedge Troll.",
    "Spirit Link": "Metti l'aura sulla tua creatura che fa più danni: ogni attacco ti ridà vita.",
    "Recall": "Scarti X carte e ne riprendi altrettante dal cimitero: usala per recuperare le carte più forti.",
}

# Più preparato (2026-11-23, Marco: «ancora più preparato e pertinente studiando magic fandom e le partite che trova
# online»). Dalle pagine di MTG Wiki su Fandom (Tempo, Card advantage, Wheel effect, Wrath effect, Land destruction,
# The Deck, Erhnamgeddon, Lightning Bolt, Power Nine, Stripland, Manland: le pagine delle singole carte lì non hanno
# strategia), dai testi e dai ruling di Scryfall e dai resoconti del blog Old School MTG. Le partite raccontate, con
# chi le ha giocate, stanno in `app/partite_vere.py`.
CONSIGLI_CARTE.update({
    "Swords to Plowshares": CONSIGLI_CARTE["Swords to Plowshares"] + " Rimuove dal gioco: niente rigenerazione "
                            "(Sedge Troll) e prende anche Juzám, ma non il Black Knight, che ha protezione dal bianco.",
    "Terror": "Distrugge senza rigenerazione una creatura non nera e non artefatto: non tocca Juzám, Specter, Black "
              "Knight, Su-Chi, Juggernaut né la Factory animata. Va sulla sua minaccia migliore tra quelle che può "
              "uccidere.",
    "Mana Drain": CONSIGLI_CARTE["Mana Drain"] + " Se la lanci nella tua prima fase principale o in combattimento, "
                  "il mana arriva già nella seconda principale di questo turno. Prima di contrastare, sappi dove lo "
                  "spenderai (Tome, una minaccia, Fireball).",
    "Balance": CONSIGLI_CARTE["Balance"] + " Gli artefatti non contano: chi ha i Mox perde meno.",
    "Mind Twist": CONSIGLI_CARTE["Mind Twist"] + " Rende di più subito dopo un suo Wheel of Fortune o Timetwister, "
                  "con la mano piena; contro una o due carte è quasi una carta sprecata.",
    "Library of Alexandria": CONSIGLI_CARTE["Library of Alexandria"] + " Usala prima di giocare la terra o un Mox, "
                             "e di preferenza nel turno di lei.",
    "Lightning Bolt": CONSIGLI_CARTE["Lightning Bolt"] + " Contro due mana blu aperti si fa contrastare: brucia quando "
                      "ha tappato le isole. Su un Atog con artefatti è sprecato.",
    "Psionic Blast": CONSIGLI_CARTE["Psionic Blast"] + " Uccide Serra Angel e Serendib Efreet, non Juzám né Erhnam.",
    "Erhnam Djinn": CONSIGLI_CARTE["Erhnam Djinn"] + " Birds o una creatura tappata sono la scelta migliore. Nel piano "
                    "Erhnamgeddon: prima l'Erhnam in campo, poi Armageddon.",
    "Maze of Ith": CONSIGLI_CARTE["Maze of Ith"] + " Può anche stappare un TUO attaccante dopo i danni, come se avesse "
                   "cautela.",
    "Armageddon": CONSIGLI_CARTE["Armageddon"] + " Con i Mox e una terra tenuta in mano riparti per primo.",
    "Wrath of God": CONSIGLI_CARTE["Wrath of God"] + " Niente rigenerazione: prende anche Sedge Troll. Contro un mazzo "
                    "bianco, invece, tieni sempre una creatura in mano.",
    "Juzám Djinn": CONSIGLI_CARTE["Juzám Djinn"] + " Terror e Bolt non lo uccidono; City in a Bottle sì.",
    "Hypnotic Specter": CONSIGLI_CARTE["Hypnotic Specter"] + " È il bersaglio preferito di Bolt e Swords: contro il "
                        "rosso aspetta che lei sia tappata, o gioca prima un'esca.",
    # carte che non avevano un consiglio
    "Power Sink": "Se lei non paga X, si tappano tutte le sue terre: rende di più nel suo turno, quando ha già speso. "
                  "Nella tua combo è l'esca da far contrastare prima.",
    "Mana Short": "In risposta a una magia non serve (il mana è già pagato): usala nel suo mantenimento per toglierle "
                  "il turno, o prima del tuo turno decisivo.",
    "Twiddle": "Tappa o stappa un artefatto, una creatura o una terra: stappa Time Vault, toglie un bloccante o un "
               "attaccante, tappa una Howling Mine prima della sua pescata.",
    "Time Vault": "Entra tappato: con Twiddle dà turni senza saltarne. Contro le contromagie, prima l'esca.",
    "Hurkyl's Recall": "Rimanda in mano gli artefatti di un giocatore: anche una Mishra's Factory animata che attacca.",
    "Field of Dreams": "La prima carta di ogni grimorio è scoperta: con Millstone sai chi macinare. È un incantesimo "
                       "del mondo: se lei ha The Abyss, Field of Dreams lo fa sparire per {U}.",
    "Mana Vault": "Tre mana una volta: non si stappa da solo e ti fa 1 danno a ogni pescata finché è tappato. Usalo per "
                  "una giocata grossa, non per un mana in più.",
    "Sol Ring": "Due mana per uno: giocalo il prima possibile. È il primo bersaglio dei Disenchant di chi ti affronta.",
    "The Abyss": "Distrugge una creatura non artefatto a ogni mantenimento, anche le tue: è per i mazzi con poche "
                 "creature o creature artefatto (Su-Chi, Juggernaut). Senza contromagia a coprirla, lei la toglie.",
    "Hell's Caretaker": "Si usa solo nel tuo mantenimento: sacrifica una creatura per riportarne in campo una migliore "
                        "dal cimitero. Tormod's Crypt la ferma.",
    "Gloom": "Le magie bianche costano {3} in più, anche le abilità dei Circle of Protection: Swords costa quattro.",
    "Ivory Tower": "Vita ogni turno se hai più di quattro carte in mano: è da controllo con la mano piena, inutile per "
                   "chi gioca tutto subito.",
    "Kudzu": "Quando la terra incantata si tappa viene distrutta e chi la controllava sposta Kudzu dove vuole, anche "
             "su una tua terra: mettilo sulla sua terra chiave e preparati a riaverlo.",
    "Argothian Pixies": "Le creature artefatto non la bloccano e non le fanno danni: mangia Mishra's Factory, Su-Chi e "
                        "Juggernaut.",
    "Hurricane": "X danni a ogni creatura con volare e a ogni giocatore: contro Serra, Serendib e Specter.",
    "Desert": "1 danno a un attaccante, dopo i danni del combattimento: uccide le creature da 1 e finisce quelle ferite.",
    "Meekstone": "Le creature con forza 3 o più non si stappano: frena Juzám, Erhnam e Serra, lascia stare Lions e "
                 "Factory.",
    "Tormod's Crypt": "Svuota un cimitero: in risposta a Regrowth, Recall o Hell's Caretaker le lascia senza bersaglio.",
    "Howling Mine": "Una carta in più a turno a tutti e due: conviene a chi usa le carte più in fretta, o con "
                    "Underworld Dreams in campo.",
    "City in a Bottle": "Distrugge le carte di Arabian Nights, anche le tue (Library, City of Brass, Juzám, Serendib, "
                        "Erhnam, Kird Ape): è una carta da sideboard contro Zoo e Juzám.",
    "Jayemdae Tome": "Una carta in più dove mettere il mana alla fine del turno di lei, quando non hai contrastato "
                     "niente.",
    "Juggernaut": "5/3 che deve attaccare ogni turno: picchia forte, ma lei sa sempre dove sarà. Terror non lo uccide.",
    "Beasts of Bogardan": "Protezione dal rosso: Bolt, Chain, Fireball ed Earthquake non la toccano.",
    "Ice Storm": "Distrugge una terra: sulla sua unica fonte di un colore, nei primi turni.",
    "Desert Twister": "Distrugge qualsiasi permanente: tienila per la carta che da sola ti batte.",
    "Shatter": CONSIGLI_CARTE["Shatter"] + " Istantaneo: uccide anche la Mishra's Factory quando si anima.",
    "Disenchant": CONSIGLI_CARTE["Disenchant"] + " Istantaneo: su Control Magic ti riprendi la creatura, sulla "
                  "Factory animata togli una terra e una creatura.",
    "Sinkhole": CONSIGLI_CARTE["Sinkhole"] + " Funziona presto e insieme a creature economiche: tardi rende poco.",
    "Strip Mine": CONSIGLI_CARTE["Strip Mine"] + " Prima di romperle la Factory, chiediti se arriverà una Library o "
                  "una Maze: la Strip è una sola.",
    "Chaos Orb": CONSIGLI_CARTE["Chaos Orb"] + " Non bersaglia: ignora la protezione e prende anche chi si rigenera "
                 "(Sedge Troll). Library of Alexandria è il primo bersaglio.",
    "Serendib Efreet": CONSIGLI_CARTE["Serendib Efreet"] + " Bolt non la uccide e passa sopra Moat; REB, Psionic Blast "
                       "e City in a Bottle sì.",
    "Sylvan Library": CONSIGLI_CARTE["Sylvan Library"] + " Contro il burn non pagare vite: sono danni che lei non deve "
                      "più fare.",
})

BRUCIATURE = {"Lightning Bolt", "Chain Lightning", "Psionic Blast", "Fireball", "Disintegrate", "Psychic Purge",
              "Drain Life", "Earthquake"}
CONTROMAGIE = {"Counterspell", "Mana Drain", "Spell Blast", "Power Sink", "Blue Elemental Blast",
               "Red Elemental Blast"}
RIMOZIONI = {"Swords to Plowshares", "Terror", "Control Magic", "Royal Assassin", "Wrath of God", "Balance",
             "Nevinyrral's Disk", "Chaos Orb", "Maze of Ith"}
DISTRUZIONE_TERRE = {"Strip Mine", "Sinkhole", "Stone Rain", "Armageddon"}
PESCATA = {"Ancestral Recall", "Braingeyser", "Library of Alexandria", "Sylvan Library", "Timetwister",
           "Wheel of Fortune", "Demonic Tutor", "Regrowth"}
ACCELERATORI = {"Black Lotus", "Sol Ring", "Mox Emerald", "Mox Jet", "Mox Pearl", "Mox Ruby", "Mox Sapphire",
                "Dark Ritual", "Birds of Paradise", "Fellwar Stone"}


def consiglio_carta(nome: str) -> str | None:
    return CONSIGLI_CARTE.get(nome)


# Perché una carta avversaria va tolta (2026-11-22, Marco: «i consigli non sono pertinenti»: il Maestro diceva di
# Hypnotic Specter «è una minaccia da 2/2»). Raccolto dai giocatori esperti del formato (Smed, «Becoming a better
# player» e «Deck types and strategies»; blog Old School MTG; Tan, «The Control Player's Bible»): le minacce si
# misurano da cosa fanno ogni turno, non dalla forza.
MINACCE = {
    "Hypnotic Specter": "vola e ogni volta che ti colpisce scarti una carta a caso: ogni turno che resta in campo ti "
                        "costa una carta, e le carte sono la risorsa che non ricompri",
    "Juzam Djinn": "5 danni a turno per 4 mana: in quattro attacchi la partita è finita, e il danno che fa a lei "
                   "conta poco",
    "Serra Angel": "4 danni in volo e, con cautela, resta anche a difendere: attacca e blocca nello stesso turno",
    "Erhnam Djinn": "un 4/5 al quarto turno: nessuna creatura comune lo ferma in combattimento",
    "Serendib Efreet": "3 danni in volo dal terzo turno: è il ritmo dei mazzi blu aggressivi",
    "Sengir Vampire": "vola e cresce ogni volta che una creatura che ha ferito muore",
    "Shivan Dragon": "vola e con il mana rosso pompa: un colpo solo può valere metà della tua vita",
    "Mishra's Factory": "è una terra: scappa a Wrath, Balance e alle stregonerie, e in difesa diventa un 3/3. È un "
                        "bersaglio solo mentre è animata, quindi quel momento non va perso",
    "Royal Assassin": "ogni turno distrugge una tua creatura tappata: con lui in campo non puoi attaccare",
    "Prodigal Sorcerer": "un danno ogni turno: uccide le tue creature da 1 e ti toglie la vita un punto alla volta",
    "Birds of Paradise": "mana di ogni colore: toglierla presto rallenta tutto il suo piano",
    "Sedge Troll": "rigenera: le rimozioni che distruggono non bastano, ci vuole Swords o un colpo quando è tappata",
    "Library of Alexandria": "con sette carte in mano pesca una carta in più ogni turno: chi la lascia in campo perde "
                             "la partita lunga",
    "Sylvan Library": "le fa scegliere la carta migliore tra tre ogni turno",
    "Jayemdae Tome": "una carta in più ogni turno: alla lunga vince il controllo",
    "Disrupting Scepter": "ti fa scartare una carta ogni turno: è vantaggio carte che si accumula",
    "Black Vise": "più carte tieni in mano, più danni prendi a ogni tuo mantenimento",
    "Moat": "ferma tutte le creature senza volare: se il tuo piano sono le creature, finché resta non vinci",
    "The Abyss": "uccide una creatura non artefatto a ogni mantenimento: il tuo piano con le creature si ferma",
    "Sol Ring": "due mana per uno: il motore che le fa giocare due magie a turno",
    "Mana Vault": "tre mana in un colpo: accelera le sue minacce più grosse",
    "Icy Manipulator": "tappa ogni turno la tua carta migliore",
    "Nevinyrral's Disk": "pronto a far saltare tutti i tuoi permanenti non terra",
    "Underworld Dreams": "un danno per ogni carta che peschi",
    "Atog": "si mangia gli artefatti per diventare enorme in un attacco solo",
    # 2026-11-23, da MTG Wiki, ruling di Scryfall e resoconti del blog Old School MTG
    "Black Knight": "attacca per primo e ha protezione dal bianco: Swords e le creature bianche non lo fermano",
    "Su-Chi": "un 4/4 artefatto che resiste a Bolt, Terror e The Abyss, e morendo le dà ancora 4 mana",
    "Juggernaut": "5 danni ogni turno, e Terror non lo tocca",
    "Mirror Universe": "nel suo mantenimento scambia le vite: più lei scende, più è vicina a vincere",
    "Time Vault": "con un Twiddle o una carta che la stappa sono turni in più, uno dopo l'altro",
    "Ivory Tower": "le ridà vita ogni turno: contro un mazzo aggressivo vale come un muro",
    "Control Magic": "ti ha preso la creatura migliore: un Disenchant sull'aura te la riporta",
    "Old Man of the Sea": "tappandosi ti ruba le creature con forza 2 o meno: se lo uccidi o lo stappi tornano a te",
    "Steal Artifact": "ti ha preso un artefatto: un Disenchant sull'aura te lo riporta",
    "Serpent Generator": "per {4} fa un serpente che avvelena: a dieci segnalini veleno la partita è persa",
    "Kudzu": "si mangia una terra ogni volta che la tappi",
}


def perche_minaccia(c: Carta) -> str:
    """Perché questa carta va tolta, detto come lo direbbe un giocatore esperto (senza il nome davanti)."""
    nome = unicodedata.normalize("NFKD", c.nome).encode("ascii", "ignore").decode()  # Juzám -> Juzam
    if nome in MINACCE:
        return MINACCE[nome]
    testo = c.testo.lower()
    if c.is_terra and c.is_creatura:
        return "è una terra animata: ora è un bersaglio, tra poco torna a essere una terra che non puoi toccare"
    parti = []
    if c.is_creatura:
        parti.append(f"{c.forza_attuale} danni a ogni attacco")
    if "flying" in testo:
        parti.append("vola, quindi le tue creature non la fermano")
    if "protection from" in testo:
        parti.append("ha protezione: le risposte e i bloccanti di quel colore non la toccano")
    if "first strike" in testo:
        parti.append("attacca per prima e vince quasi ogni combattimento alla pari")
    if "regenerate" in testo:
        parti.append("si rigenera")
    if "deals combat damage to a player" in testo or "deals damage to an opponent" in testo:
        parti.append("ogni volta che ti colpisce succede qualcosa di brutto")
    if "draw" in testo:
        parti.append("le fa pescare carte in più")
    if "{t}:" in testo and "damage" in testo:
        parti.append("fa danni ogni turno senza attaccare")
    if not parti:
        parti.append("lavora per lei ogni turno")
    return ", ".join(parti)


def guida_mazzo(mazzo: dict[str, int], info: dict[str, Carta]) -> dict:
    """Piano di gioco del mazzo, mulligan e carte chiave, dai numeri del mazzo."""
    def quante(nomi) -> int:
        return sum(q for n, q in mazzo.items() if n in nomi)
    creature = {n: q for n, q in mazzo.items() if (c := info.get(n)) and c.is_creatura}
    n_creature = sum(creature.values())
    terre = sum(q for n, q in mazzo.items() if (c := info.get(n)) and c.is_terra)
    totale = sum(mazzo.values()) or 1
    costo_medio = (sum(mana.valore(info[n].costo) * q for n, q in creature.items()) / n_creature) if n_creature else 0
    bruciature, contromagie = quante(BRUCIATURE), quante(CONTROMAGIE)
    rimozioni, terre_via = quante(RIMOZIONI), quante(DISTRUZIONE_TERRE)
    acceleratori = quante(ACCELERATORI)

    if n_creature >= 10 and costo_medio <= 2.5 or n_creature + bruciature >= 20:
        tipo = "Aggro"
        piano = ("Vinci in fretta: creature economiche dai primi turni, attacchi ogni volta che puoi e le bruciature "
                 "per togliere i bloccanti o per chiudere. Il tempo gioca contro di te: ogni turno senza attaccare è "
                 "un turno regalato.")
    elif contromagie >= 4 or (n_creature <= 6 and (rimozioni + contromagie) >= 6):
        tipo = "Controllo"
        piano = ("Sopravvivi e prendi il controllo: rispondi alle sue minacce una per una, peschi più carte di lei e "
                 "vinci alla lunga. Non avere fretta: gioca nel turno di lei con le carte istantanee e tieni il mana "
                 "aperto.")
    else:
        tipo = "Midrange"
        piano = ("Creature solide e rimozioni: nei primi turni rallentala (distruzione di terre, rimozioni), poi "
                 "metti in campo minacce più grosse delle sue. Capisci in ogni partita se sei tu l'aggressore o chi "
                 "si difende.")
    if terre_via >= 4:
        piano += " Hai molta distruzione di terre: usala presto, quando lei ha ancora poco mana."
    if bruciature >= 6 and tipo != "Aggro":
        piano += " Le tue bruciature servono sia a togliere creature sia a chiudere la partita: contale bene."

    terre_tipiche = round(terre * 7 / totale)
    mulligan = (f"Il mazzo ha {terre} terre su {totale} carte (circa {terre_tipiche} in una mano da 7). Tieni le mani "
                "con 2-4 terre" + (", oppure 1 terra e almeno 2 acceleratori (Mox, Sol Ring, Lotus)" if acceleratori >= 4
                                    else "") + ". Con 0 o 6-7 terre, mulligan.")
    if tipo == "Aggro":
        mulligan += " Per un aggro una mano con 2 terre e creature da 1-2 mana è ottima."
    chiave = [(n, CONSIGLI_CARTE[n]) for n in sorted(mazzo, key=lambda n: -_peso(n, mazzo[n])) if n in CONSIGLI_CARTE
              and not (info.get(n) and info[n].is_terra and n not in ("Library of Alexandria", "Mishra's Factory",
                                                                       "Strip Mine", "Maze of Ith"))]
    return {"tipo": tipo, "piano": piano, "mulligan": mulligan,
            "numeri": {"creature": n_creature, "terre": terre, "bruciature": bruciature, "contromagie": contromagie,
                       "rimozioni": rimozioni, "acceleratori": acceleratori},
            "carte": [{"nome": n, "consiglio": t} for n, t in chiave[:12]]}


def _peso(nome: str, copie: int) -> int:
    """Ordine delle carte chiave nella guida: prima le più potenti, poi quelle con più copie."""
    potenti = ["Black Lotus", "Ancestral Recall", "Time Walk", "Mind Twist", "Balance", "Moat", "Armageddon",
               "Library of Alexandria", "Mana Drain", "Demonic Tutor", "Juzám Djinn", "Erhnam Djinn", "Serra Angel",
               "Hypnotic Specter", "Swords to Plowshares", "Counterspell", "Lightning Bolt", "Mishra's Factory"]
    return (100 - potenti.index(nome)) * 10 if nome in potenti else copie
