"""Lezioni dalle partite vere: errori e giocate raccontati nei resoconti dei tornei Old School 93/94.

2026-11-23, Marco: «deve essere ancora più preparato e pertinente studiando magic fandom e le partite che trova online».
Ogni lezione viene da una partita raccontata in un resoconto letto online (blog Old School MTG, Eternal Central,
Hipsters of the Coast, 52weekbeta): situazione → mossa giusta → perché, con chi l'ha giocata e dove. Il Maestro, dopo
aver trovato la mossa più importante, cerca qui la lezione che parla delle STESSE carte e dello stesso tipo di errore
(`lezione_per`) e la racconta sotto il consiglio («Nelle partite vere: ...»). Il Dojo le elenca tutte (`#partite-vere`,
id «vera-<chiave>»), con il link alla fonte.

Attenzione: alcune fonti giocano con le regole Eternal Central (Strip Mine non ristretta); qui si usano solo lezioni
che valgono anche nello Swedish. Niente lezioni inventate: se una situazione non ha una partita vera, niente riga.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from typing import Callable

from app.engine.stato import Carta, Partita
from app.engine.zone import Zona


@dataclass(frozen=True)
class Lezione:
    chiave: str
    testo: str  # la lezione, detta al giocatore (forma neutra)
    chi: str  # chi l'ha giocata, dove e quando
    url: str
    carte: frozenset[str] = frozenset()  # almeno una di queste deve essere nella mossa (tua o giusta, o bersagli)
    tutte: frozenset[str] = frozenset()  # se c'è, servono tutte (nella mossa o in campo)
    tipi_tua: frozenset[str] = frozenset()  # vuoto = qualsiasi
    tipi_mia: frozenset[str] = frozenset()
    kata: frozenset[int] = frozenset()  # se c'è, la lezione vale solo per questi kata
    quando: Callable[[Partita, str, object, object], bool] | None = field(default=None, compare=False)


def _n(nome: str) -> str:
    return unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()


def _f(*nomi: str) -> frozenset[str]:
    return frozenset(_n(x) for x in nomi)


BLOG = "https://oldschool-mtg.blogspot.com"
FONTI = {
    "hipsters": "https://www.hipstersofthecoast.com/2018/08/a-time-traveling-tournament-report-94-old-school/",
    "knights3": BLOG + "/2017/12/gathering-of-knights-of-thorn-iii.html",
    "eudemonia": BLOG + "/2014/06/suicide-black-tournament-report-from.html",
    "milano": BLOG + "/2016/10/lotusless-report-from-milan.html",
    "cardboard": BLOG + "/2015/05/rauschs-story-tournament-report-from_31.html",
    "wexio": BLOG + "/2016/07/party-crashing-at-wexio-2016.html",
    "millstone_ec": "https://www.eternalcentral.com/old-school-magic-93-94-playing-millstone-dreams-control/",
    "ovino": BLOG + "/2016/05/springtime-at-ovino-guest-report-from.html",
    "n00bcon10": BLOG + "/2018/05/more-gold-but-at-end-it-is-just-bronze.html",
    "n00bcon9": BLOG + "/2020/07/n00bcon-9-2017-belated-tournament-report.html",
    "playoteket": BLOG + "/2014/11/atog-smash-report-from-playoteket.html",
    "hillgiant": BLOG + "/2018/03/hill-giant-cup-2018-guest-report-from.html",
    "bsk": BLOG + "/2014/11/myfzs-story.html",
    "paladins": BLOG + "/2019/03/how-knight-of-thorn-became-paladin-of.html",
    "arvika2": BLOG + "/2016/02/arvika-festival-2.html",
    "arvika2018": BLOG + "/2018/03/third-time-is-charm.html",
    "bantamgeddon": "https://www.eternalcentral.com/9394bantamgeddon/",
    "playersball": "https://52weekbeta.blogspot.com/2019/09/old-school-players-ball-2019-tournament.html",
    "smed": "https://www.orkerhulen.dk/onewebmedia/Deck%20Archetypes%20and%20Strategies.pdf",
}


# ------------------------------------------------------------------------------------------- piccoli controlli

def _sua(p: Partita, umano: str):
    return p.avversario_di(umano)


def _blu_aperti(p: Partita, umano: str) -> int:
    from app.allenatore import _mana_aperto  # import qui: allenatore importa già questo modulo indirettamente
    return _mana_aperto(p, _sua(p, umano).nome)["U"]


def _rosso_aperto(p: Partita, umano: str) -> int:
    from app.allenatore import _mana_aperto
    return _mana_aperto(p, _sua(p, umano).nome)["R"]


def _ha_in_campo(p: Partita, chi: str, nome: str) -> bool:
    return any(_n(c.nome) == _n(nome) for c in p.giocatore(chi)[Zona.CAMPO])


def _bersaglio_e(m, nome: str) -> bool:
    return bool(m) and any(_n(b) == _n(nome) for b in m.nomi_bersagli)


def _carta_e(m, *nomi: str) -> bool:
    return bool(m) and m.carta is not None and _n(m.carta.nome) in _f(*nomi)


def _contro_factory(p: Partita, umano: str, tua, mia) -> bool:
    """Hai attaccato con creature di terra contro la sua Factory stappata, o dovevi bloccare con la tua Factory."""
    if tua is not None and tua.tipo == "attacca" and tua.carte:
        sue = [c for c in _sua(p, umano)[Zona.CAMPO] if _n(c.nome) == "Mishra's Factory" and not c.tappata]
        return bool(sue) and any(not c.ha("flying") for c in tua.carte)
    return bool(mia is not None and mia.tipo == "blocca"
                and any(_n(b.nome) == "Mishra's Factory" for b, _ in mia.blocchi))


def _terre_in_mano(p: Partita, umano: str) -> int:
    return sum(c.is_terra for c in p.giocatore(umano)[Zona.MANO])


def _fonti_bianche(p: Partita, chi: str) -> int:
    from app.engine import mana
    altre = p.avversario_di(chi)[Zona.CAMPO]
    return sum(1 for c in p.giocatore(chi)[Zona.CAMPO]
               if c.is_terra and (f := mana.fonte_in_partita(c, altre)) is not None and "W" in f.colori)


# ------------------------------------------------------------------------------------------------- le lezioni

LEZIONI: list[Lezione] = [
    # --- Strip Mine e terre
    Lezione("strip-esca",
            "Strip Mine sulla Mishra's Factory di The Deck è un'esca: Bockman ci cascò e Teddy, subito dopo, calò "
            "Library of Alexandria, che non aveva più niente per fermare. Tieni la Strip per la terra che vince la "
            "partita lunga.",
            "Bockman (Troll Disco) contro Teddy (The Deck), torneo 93/94 a Columbia, 2018", FONTI["hipsters"],
            carte=_f("Strip Mine"), tipi_tua=frozenset({"attiva"}),
            quando=lambda p, u, tua, mia: _carta_e(tua, "Strip Mine") and _bersaglio_e(tua, "Mishra's Factory")),
    Lezione("strip-stallo",
            "Quando due Mishra's Factory si fermano a vicenda, la Strip Mine sulla sua sblocca la partita: Veenman "
            "andò in vantaggio così.",
            "Veenman (Erhnam Burn), Knights of Thorn III, 2017", FONTI["knights3"],
            carte=_f("Strip Mine"), tipi_mia=frozenset({"attiva"}),
            quando=lambda p, u, tua, mia: _carta_e(mia, "Strip Mine") and _bersaglio_e(mia, "Mishra's Factory")),
    Lezione("strip-colore",
            "Togli l'unica fonte del colore che le serve. Litz non fece Strip Mine sull'unica Tundra dell'avversario: "
            "arrivò Moat e la partita finì lì. «Se avessi rotto la sua Tundra...»",
            "Heiner Litz (Suicide Black), Eudemonia, 2014", FONTI["eudemonia"],
            carte=_f("Strip Mine", "Sinkhole", "Stone Rain", "Ice Storm", "Demonic Hordes", "Desert Twister"),
            tipi_mia=frozenset({"attiva", "lancia"}),
            quando=lambda p, u, tua, mia: _carta_e(mia, "Strip Mine", "Sinkhole", "Stone Rain", "Ice Storm",
                                                   "Demonic Hordes", "Desert Twister")),
    Lezione("terra-doppia",
            "Contro chi ha Sinkhole e Strip Mine, gioca prima le terre base e tieni in mano la doppia: Veenman tenne "
            "la Taiga e non la perse. (Contro Mind Twist, però, la doppia in mano si perde lo stesso.)",
            "Veenman, Knights of Thorn III, 2017", FONTI["knights3"],
            kata=frozenset({25})),
    Lezione("library-sette",
            "Library of Alexandria vuole esattamente sette carte in mano: usala PRIMA di giocare la terra o un Mox. "
            "Rausch se ne dimenticò in finale e restò a sei carte.",
            "Rausch (Millstone Dreams), finale Card and Board, 2015", FONTI["cardboard"],
            carte=_f("Library of Alexandria")),
    # --- Chaos Orb
    Lezione("orb-library",
            "Il primo bersaglio del Chaos Orb è Library of Alexandria: un Orb mancato su Library al secondo turno "
            "regalò cinque carte all'avversario. Rausch fece lo stesso errore due volte.",
            "Wexio 2016; Rausch su Eternal Central", FONTI["wexio"],
            tutte=_f("Chaos Orb", "Library of Alexandria")),
    Lezione("orb-troll",
            "Una creatura che si rigenera non si toglie con le carte che distruggono, ma il Chaos Orb sì: in "
            "semifinale a Ovino l'avversario di Rinaldi attaccò invece di lanciare l'Orb sul Sedge Troll, e quella "
            "scelta gli costò la partita.",
            "Rinaldi, semifinale Ovino X, Milano 2016", FONTI["ovino"],
            carte=_f("Chaos Orb"),
            quando=lambda p, u, tua, mia: any("regenerate" in c.testo.lower() for c in _sua(p, u)[Zona.CAMPO])),
    Lezione("orb",
            "Il Chaos Orb va sul permanente che da solo ti batte (Library, una creatura grossa, Moat): ogni turno "
            "che aspetti, quella carta lavora per lei.",
            "Wexio 2016 e Ovino X", FONTI["wexio"],
            carte=_f("Chaos Orb"), kata=frozenset({8})),
    # --- Bolt e burn
    Lezione("bolt-uu",
            "Con due mana blu aperti dall'altra parte, il Bolt sulla sua creatura si fa contrastare: Gregori aspettò "
            "il turno di Alban Lauter e il Bolt finì sotto Counterspell. Brucia quando ha tappato le isole.",
            "Gregori, semifinale n00bcon X, 2018", FONTI["n00bcon10"],
            carte=_f("Lightning Bolt", "Chain Lightning", "Psionic Blast", "Fireball", "Disintegrate"),
            tipi_tua=frozenset({"lancia"}), quando=lambda p, u, tua, mia: _blu_aperti(p, u) >= 2),
    Lezione("factory-bolt",
            "Mishra's Factory più un Bolt uccidono anche un Juzám: Gregori bloccò il 5/5 con la Factory e lo finì "
            "col Bolt. Vale anche al contrario: attaccare contro una Factory stappata con il rosso aperto è un rischio.",
            "Gregori, n00bcon X, 2018", FONTI["n00bcon10"],
            tutte=_f("Mishra's Factory"), quando=lambda p, u, tua, mia: _contro_factory(p, u, tua, mia)),
    Lezione("chain-copia",
            "Chain Lightning contro chi ha due mana rossi torna indietro: a n00bcon 9 la copia finì sul Sedge Troll "
            "di chi l'aveva lanciata.",
            "Alex, n00bcon 9, 2017", FONTI["n00bcon9"],
            carte=_f("Chain Lightning"), quando=lambda p, u, tua, mia: _rosso_aperto(p, u) >= 2),
    Lezione("pressione",
            "Contro il burn la pressione presto è tutto: le sue bruciature vanno sulle tue creature invece che sulla "
            "tua faccia. Felipe Garcia perse la prima partita «senza mai poter mettere pressione» e vinse la seconda "
            "con un Su-Chi al primo turno.",
            "Felipe Garcia (Atog), Playoteket 2014", FONTI["playoteket"],
            kata=frozenset({1, 14}), tipi_mia=frozenset({"attacca", "lancia"}),
            quando=lambda p, u, tua, mia: any(_n(c.nome) in _f("Lightning Bolt", "Chain Lightning", "Fireball",
                                                               "Disintegrate", "Psionic Blast")
                                              for c in _sua(p, u)[Zona.CIMITERO])),
    # --- Vita, Sylvan e burn
    Lezione("sylvan-vite",
            "Sylvan Library contro il burn: le vite che paghi sono danni che lei non deve più fare. Meddens pagò 8 "
            "vite e morì a un Chain Lightning.",
            "Joep Meddens, Hill Giant Cup 2018", FONTI["hillgiant"],
            carte=_f("Sylvan Library")),
    Lezione("drain-subito",
            "Quando il colpo è buono adesso, non aspettare un X più grande: Myfz tenne Drain Life per farlo più "
            "forte e un Psionic Blast di fine turno lo uccise. «Avrei vinto se avessi giocato il Drain».",
            "Myfz, finale BSK 2014", FONTI["bsk"],
            carte=_f("Drain Life", "Fireball", "Disintegrate", "Psionic Blast"), tipi_mia=frozenset({"lancia"})),
    # --- Contromagie e finestre
    Lezione("finestra-tappato",
            "Quando lei tappa tutto per la sua grande magia, è il tuo momento: Mari Steinhage contrastò il Fireball "
            "letale e si prese l'incontro; Meddens rispose a un Fireball da 15 con Psionic Blast.",
            "Mari Steinhage, Paladins of the North 2019; Meddens, Hill Giant Cup 2018", FONTI["paladins"],
            carte=_f("Counterspell", "Mana Drain", "Psionic Blast", "Lightning Bolt", "Power Sink", "Flash Counter"),
            tipi_mia=frozenset({"lancia"}),
            quando=lambda p, u, tua, mia: bool(mia and mia.bersagli and mia.bersagli[0].startswith("pila:"))
            or bool(p.pila)),
    Lezione("contromagia-risparmiata",
            "Non contrastare la minaccia piccola se poi ti manca il mana per quella grande: Mg contrastò uno Storm "
            "Seeker e non ebbe più mana per l'Erhnam Djinn, che vinse la partita.",
            "Mg, Arvika Festival 2, 2016", FONTI["arvika2"],
            carte=_f("Counterspell", "Mana Drain", "Power Sink", "Spell Blast", "Blue Elemental Blast",
                     "Red Elemental Blast", "Flash Counter"),
            tipi_tua=frozenset({"lancia"}),
            quando=lambda p, u, tua, mia: _carta_e(tua, "Counterspell", "Mana Drain", "Power Sink", "Spell Blast",
                                                   "Flash Counter", "Blue Elemental Blast", "Red Elemental Blast")
            and (mia is None or mia.passiva)),
    Lezione("chiave-sotto-contromagia",
            "Il permanente chiave si gioca quando lei è tappata, o dopo averle fatto sprecare le contromagie: "
            "Klintbäck ammise che The Abyss al terzo turno senza un Counterspell a coprirla era «una giocata povera»; "
            "Alex tenne Blood Moon un turno e lo calò dopo il Braingeyser avversario.",
            "Klintbäck, finale Arvika 2018; Alex, n00bcon 9", FONTI["arvika2018"],
            carte=_f("The Abyss", "Moat", "Nevinyrral's Disk", "Mirror Universe", "Black Vise", "Juzam Djinn",
                     "Erhnam Djinn", "Serra Angel", "Sylvan Library", "Jayemdae Tome", "Su-Chi", "Atog"),
            tipi_tua=frozenset({"lancia"}),
            quando=lambda p, u, tua, mia: _blu_aperti(p, u) >= 2 and (mia is None or mia.passiva)),
    Lezione("reb-tenuto",
            "Tieni l'Elemental Blast per la carta che conta: Rinaldi lasciò passare un Ancestral e usò il REB per "
            "riprendersi il Troll da Control Magic, e vinse.",
            "Rinaldi, Ovino X, 2016", FONTI["ovino"],
            carte=_f("Red Elemental Blast", "Blue Elemental Blast", "Control Magic")),
    Lezione("esca-combo",
            "Prima della combo, l'esca: Mg vinse quando fece contrastare un'Amnesia, e perse quando non insistette. "
            "«Forse dovevo fare più esche con Power Sink».",
            "Mg (Power Monolith), Arvika Festival 2, 2016", FONTI["arvika2"],
            carte=_f("Time Vault", "Twiddle", "Power Sink"), quando=lambda p, u, tua, mia: _blu_aperti(p, u) >= 2),
    # --- Balance, Wrath, Armageddon, scoprirsi
    Lezione("geddon-chiude",
            "Quando sei avanti sul tavolo, Armageddon chiude la partita: Mg calò Serra Angel invece dell'Armageddon "
            "e perse. «Il Geddon avrebbe praticamente chiuso la partita».",
            "Mg, Wexio 2016", FONTI["wexio"],
            carte=_f("Armageddon"), tipi_mia=frozenset({"lancia"})),
    Lezione("non-scoprirti",
            "Contro chi può fare Balance o Wrath, le creature una alla volta: Veenman tenne il Dervish in mano "
            "finché i Birds avversari erano vivi e vinse; Gregori calò Gloom e Specter e li perse a un Balance al "
            "terzo turno con il Lotus.",
            "Veenman, Knights of Thorn III; Gregori, Ovino XI Milano 2016", FONTI["knights3"],
            kata=frozenset({3})),
    Lezione("una-copia",
            "Della carta che vince la partita calane una sola copia e tieni l'altra di riserva: Mg calò due Ivory "
            "Tower e un Demonic Tutor trovò la risposta per entrambe.",
            "Mg, finale Wexio 2016", FONTI["wexio"],
            kata=frozenset({24})),
    # --- Mind Twist, Timetwister, Time Walk
    Lezione("twist-dopo-wheel",
            "Mind Twist rende di più quando lei ha appena riempito la mano (Wheel of Fortune, Timetwister) o è "
            "tutta tappata: Rausch fece Mind Twist sulle sette carte nuove dopo un Wheel.",
            "Rausch, Card and Board 2015; Rinaldi, Ovino X", FONTI["cardboard"],
            carte=_f("Mind Twist")),
    Lezione("twister-indietro",
            "Timetwister è la carta di chi è indietro sul tavolo: Gregori, sotto contro un Erhnam, lo lanciò, trovò "
            "Time Walk e Bolt e vinse. Contro il burn a poche vite, invece, regala le bruciature all'avversario.",
            "Gregori, Ovino XI Milano 2016", FONTI["milano"],
            carte=_f("Timetwister")),
    Lezione("time-walk",
            "Time Walk vale quanto quello che fai nel turno in più: creature che attaccano, una terra, una Howling "
            "Mine che pesca di nuovo. A vuoto è solo una carta.",
            "Playoteket 2014", FONTI["playoteket"],
            carte=_f("Time Walk")),
    # --- Mulligan
    Lezione("mulligan-una-terra",
            "Una mano con una terra sola non si tiene quando lei può avere Strip Mine: Veenman tenne sei carte con un "
            "Mox e nessuna terra, e perse. «Non vuoi mai tenere una mano con una terra».",
            "Veenman, Knights of Thorn III; guida BantamGeddon di Jaco", FONTI["bantamgeddon"],
            tipi_tua=frozenset({"tengo"}), tipi_mia=frozenset({"mulligan"}),
            quando=lambda p, u, tua, mia: _terre_in_mano(p, u) <= 1),
    Lezione("mulligan-lenta",
            "Contro gli artefatti veloci una mano lenta perde anche con Library: «a volte Library non basta» "
            "(Klintbäck). Serve una mano che risponde presto.",
            "Klintbäck, Arvika 2018", FONTI["arvika2018"],
            tipi_tua=frozenset({"tengo"}), tipi_mia=frozenset({"mulligan"})),
    Lezione("mulligan-pezzo",
            "Chi gioca un blocco (Ivory Tower, Moat, The Abyss) deve fare il mulligan con più coraggio per avere il "
            "pezzo chiave: «devo fare mulligan in modo più aggressivo per la Ivory Tower» (Gunder).",
            "Gunder, Old School Player's Ball 2019", FONTI["playersball"],
            tipi_tua=frozenset({"mulligan"}), tipi_mia=frozenset({"tengo"})),
    # --- Artefatti
    Lezione("mirror",
            "Mirror Universe si gioca scendendo di vita apposta: Klintbäck scambiò le vite nel suo mantenimento e "
            "chiuse con Fireball e Factory, due partite su due.",
            "Klintbäck (The Deck), Arvika 2018", FONTI["arvika2018"],
            carte=_f("Mirror Universe")),
    Lezione("vault-disenchant",
            "Disenchant su Mana Vault quando lei ha appena pagato per stapparlo: Mari Steinhage prese così il "
            "massimo dal suo Disenchant.",
            "Mari Steinhage, Paladins of the North 2019", FONTI["paladins"],
            tutte=_f("Mana Vault"), carte=_f("Disenchant", "Shatter", "Crumble", "Divine Offering")),
    Lezione("disk-atog",
            "Contro Atog e Disk la rimozione per artefatti va tenuta per il Disk, e si attacca in volo.",
            "Mari Steinhage, Paladins of the North 2019", FONTI["paladins"],
            carte=_f("Nevinyrral's Disk", "Atog")),
    # --- Chi picchia
    Lezione("beatdown",
            "Chi ha più rimozioni fa il controllo, l'altro deve picchiare (Smed, «Deck Types and Strategies»). "
            "Contro The Deck il mononero picchia dal primo turno con Specter; contro l'aggro rosso lo stesso mazzo "
            "aspetta e scambia.",
            "Allan Smed; Joypad Open, BSK 2014", FONTI["smed"],
            kata=frozenset({1, 22})),
]

_PER_CHIAVE = {lz.chiave: lz for lz in LEZIONI}


def _nomi_mossa(m) -> set[str]:
    if m is None:
        return set()
    nomi = set(_n(x) for x in m.nomi_bersagli)
    if m.carta is not None:
        nomi.add(_n(m.carta.nome))
    if m.sacrificio is not None:
        nomi.add(_n(m.sacrificio.nome))
    nomi.update(_n(c.nome) for c in m.carte)
    for b, a in m.blocchi:
        nomi.update((_n(b.nome), _n(a.nome)))
    return nomi


def lezione_per(p: Partita, umano: str, tua, mia, kata: int | None = None) -> dict | None:
    """La lezione delle partite vere che parla di questo errore: stesse carte (nella tua mossa, in quella giusta o nei
    bersagli), stesso tipo di mossa, stessa situazione. None se nessuna è davvero pertinente."""
    nomi_mossa = _nomi_mossa(tua) | _nomi_mossa(mia)
    in_campo = {_n(c.nome) for g in p.giocatori for c in g[Zona.CAMPO]}
    tipo_tua = tua.tipo if tua else ""
    tipo_mia = mia.tipo if mia else ""
    migliore, punti_migliori = None, 0
    for lz in LEZIONI:
        if lz.tipi_tua and tipo_tua not in lz.tipi_tua:
            continue
        if lz.tipi_mia and tipo_mia not in lz.tipi_mia:
            continue
        if lz.kata and kata not in lz.kata:
            continue
        punti = 1 if lz.kata else 0
        if lz.carte:
            comuni = lz.carte & nomi_mossa
            if not comuni:
                continue
            punti += 2 * len(comuni)
        if lz.tutte:
            if not lz.tutte <= (nomi_mossa | in_campo):
                continue
            punti += 2 * len(lz.tutte)
        if lz.quando is not None:
            try:
                if not lz.quando(p, umano, tua, mia):
                    continue
            except Exception:  # noqa: BLE001  una lezione che non si sa controllare non si dice
                continue
            punti += 1
        if punti > punti_migliori:
            migliore, punti_migliori = lz, punti
    if migliore is None:
        return None
    return {"chiave": migliore.chiave, "testo": migliore.testo, "chi": migliore.chi, "url": migliore.url}


def tutte() -> list[dict]:
    """Per il Dojo e per i test."""
    return [{"chiave": lz.chiave, "testo": lz.testo, "chi": lz.chi, "url": lz.url} for lz in LEZIONI]


# ------------------------------------------------------------------------------------- i piani contro ogni mazzo
# Riconosciuti dalle carte che lei ha mostrato in questa partita (campo e cimitero: niente carte nascoste). Il piano è
# quello dei giocatori del formato (Smed, «Deck Types and Strategies»; resoconti del blog Old School MTG; MTG Wiki
# «The Deck» ed «Erhnamgeddon»): chi deve picchiare, cosa va protetto o tolto, l'errore classico.

@dataclass(frozen=True)
class Archetipo:
    nome: str
    firma: frozenset[str]  # ne servono almeno `quante` tra le sue carte viste
    quante: int
    piano: str
    url: str
    nucleo: frozenset[str] = frozenset()  # se c'è, almeno una di queste deve essere tra le sue carte viste


ARCHETIPI = [
    Archetipo("The Deck", _f("Moat", "Mirror Universe", "Jayemdae Tome", "Mana Drain", "Counterspell", "Balance",
                             "Nevinyrral's Disk", "Disenchant", "Swords to Plowshares", "Library of Alexandria"), 3,
              "lei fa il controllo e vince la partita lunga con Library, Tome e Mirror: sei tu a dover picchiare. "
              "Toglile i colori (il bianco di Swords, Balance e Moat), gioca le minacce una per volta e mai tutte "
              "davanti a due isole stappate.", FONTI["arvika2018"],
              nucleo=_f("Moat", "Mirror Universe", "Jayemdae Tome", "Mana Drain")),
    Archetipo("Mononero", _f("Hypnotic Specter", "Juzam Djinn", "Royal Assassin", "Underworld Dreams", "Black Knight",
                             "Sinkhole", "Dark Ritual", "Drain Life"), 2,
              "lei picchia presto con Specter e Juzám e ti toglie le terre con Sinkhole: Specter e Juzám vanno tolti "
              "appena arrivano, e un Mind Twist o un Balance la mettono in ginocchio perché non ha carte per "
              "riprendersi.", FONTI["bsk"]),
    Archetipo("Atog", _f("Atog", "Su-Chi", "Juggernaut", "Black Vise", "Mishra's Factory", "Shatter"), 2,
              "lei picchia con gli artefatti: conta sempre tutto il danno possibile (Atog più ogni artefatto da "
              "mangiare) e tieni la rimozione per Atog e per il Disk.", FONTI["playoteket"]),
    Archetipo("Erhnamgeddon", _f("Erhnam Djinn", "Armageddon", "Savannah Lions", "Birds of Paradise", "Serra Angel",
                                 "Swords to Plowshares"), 2,
              "lei mette una creatura grossa e poi fa Armageddon: la creatura in campo prima del Geddon va tolta "
              "subito, e una terra tenuta in mano ti fa ripartire.", FONTI["bantamgeddon"]),
    Archetipo("Aggro rosso", _f("Kird Ape", "Savannah Lions", "Serendib Efreet", "Lightning Bolt", "Chain Lightning",
                                "Black Knight", "Fireball"), 3,
              "lei picchia e chiude col burn: ogni vita conta (niente vite pagate a Sylvan o City of Brass senza "
              "motivo), blocca e scambia, e gioca creature che reggono un Bolt.", FONTI["hillgiant"]),
    Archetipo("Troll Disco", _f("Sedge Troll", "Nevinyrral's Disk", "Sinkhole", "Hypnotic Specter",
                                "Lightning Bolt"), 2,
              "lei picchia con il Troll, che si rigenera dal suo stesso Disk: per il Troll serve Swords, "
              "Disintegrate o il Chaos Orb, e il Disk si contrasta o si toglie prima che salti.", FONTI["ovino"]),
    Archetipo("Millstone Dreams", _f("Millstone", "Field of Dreams", "Sylvan Library", "Moat"), 2,
              "lei fa il controllo e ti macina: pressione con creature che volano o reggono un Bolt, e la sua "
              "Library va colpita subito.", FONTI["millstone_ec"]),
    Archetipo("Twiddle Vault", _f("Time Vault", "Twiddle", "Power Sink", "Howling Mine"), 2,
              "lei cerca i turni infiniti con Time Vault e Twiddle: la rimozione per artefatti va tenuta per il "
              "Vault, e mentre la combo non c'è sei tu a dover picchiare.", FONTI["arvika2"]),
    Archetipo("Terre rotte", _f("Kudzu", "Stone Rain", "Ice Storm", "Demonic Hordes", "Sinkhole", "Strip Mine"), 2,
              "lei ti toglie il mana: gioca prima le terre base e tieni le doppie, e non lasciare un colore con una "
              "fonte sola.", FONTI["knights3"]),
    Archetipo("Veleno", _f("Marsh Viper", "Pit Scorpion", "Serpent Generator"), 1,
              "lei vince con i segnalini veleno, non con i danni: le creature che avvelenano vanno bloccate o tolte "
              "anche se sembrano piccole.", FONTI["smed"]),
]


def archetipo_di(p: Partita, umano: str) -> dict | None:
    """Il tipo di mazzo dell'avversaria dalle carte che ha mostrato (campo e cimitero), con il piano per affrontarla."""
    lei = p.avversario_di(umano)
    viste = {_n(c.nome) for z in (Zona.CAMPO, Zona.CIMITERO) for c in lei[z]}
    migliore, punti = None, 0
    for a in ARCHETIPI:
        comuni = len(a.firma & viste)
        if a.nucleo and not a.nucleo & viste:
            continue
        if comuni >= a.quante and comuni / a.quante > punti:
            migliore, punti = a, comuni / a.quante
    if migliore is None:
        return None
    return {"nome": migliore.nome, "piano": f"Contro {migliore.nome} {migliore.piano}", "url": migliore.url}
