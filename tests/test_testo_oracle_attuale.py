"""Le carte importate da Scryfall hanno il testo Oracle ATTUALE («Sacrifice this artifact», «This land becomes»,
«enters», testo di promemoria tra parentesi): il motore deve riconoscerle come quelle col testo classico.

Testi copiati dal file Scryfall (Oracle Cards) del 2026-10-22. Senza database.testo_classico Black Lotus non dava
mana, City of Brass non faceva danno, Strip Mine, Library of Alexandria, Mishra's Factory (animazione),
Drudge Skeletons (rigenerazione), Triskelion (segnalini), Black Vise e Juzám Djinn perdevano le loro abilità.
"""
import pytest

from app.cards import database
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import abilita, inneschi, mana, speciali
from app.engine.stato import Carta, nuova_partita
from app.engine.zone import Zona

ATTUALI = {
    "Black Lotus": ("Artifact", "{0}", "{T}, Sacrifice this artifact: Add three mana of any one color."),
    "City of Brass": ("Land", "", "Whenever this land becomes tapped, it deals 1 damage to you.\n"
                                  "{T}: Add one mana of any color."),
    "Strip Mine": ("Land", "", "{T}: Add {C}.\n{T}, Sacrifice this land: Destroy target land."),
    "Mishra's Factory": ("Land", "", "{T}: Add {C}.\n{1}: This land becomes a 2/2 Assembly-Worker artifact creature "
                                     "until end of turn. It's still a land.\n"
                                     "{T}: Target Assembly-Worker creature gets +1/+1 until end of turn."),
    "Library of Alexandria": ("Land", "", "{T}: Add {C}.\n"
                                          "{T}: Draw a card. Activate only if you have exactly seven cards in hand."),
    "Drudge Skeletons": ("Creature — Skeleton", "{1}{B}", "{B}: Regenerate this creature. (The next time this "
                         "creature would be destroyed this turn, instead tap it, remove it from combat, and heal all "
                         "damage on it.)"),
    "Triskelion": ("Artifact Creature — Construct", "{6}", "This creature enters with three +1/+1 counters on it.\n"
                   "Remove a +1/+1 counter from this creature: It deals 1 damage to any target."),
    "Black Vise": ("Artifact", "{1}", "As this artifact enters, choose an opponent.\nAt the beginning of the chosen "
                   "player's upkeep, this artifact deals X damage to that player, where X is the number of cards in "
                   "their hand minus 4."),
    "Juzám Djinn": ("Creature — Djinn", "{2}{B}{B}", "At the beginning of your upkeep, this creature deals 1 damage "
                    "to you."),
    "Sol Ring": ("Artifact", "{1}", "{T}: Add {C}{C}."),
    "Mox Jet": ("Artifact", "{0}", "{T}: Add {B}."),
    "Tundra": ("Land — Plains Island", "", "({T}: Add {W} or {U}.)"),
}
PT = {"Drudge Skeletons": (1, 1), "Triskelion": (1, 1), "Juzám Djinn": (5, 5)}


@pytest.fixture
def conn_attuale(conn):
    database.salva(conn, [{"nome": n, "tipo": t, "costo": c, "testo": testo, "forza": PT.get(n, (None,))[0],
                           "costituzione": PT.get(n, (None, None))[1]} for n, (t, c, testo) in ATTUALI.items()])
    return conn


def carta(conn, nome):
    return database.cerca(conn, nome)


@pytest.mark.parametrize("nome, atteso", [
    ("Black Lotus", ("WUBRG", 3, True, 0)),
    ("City of Brass", ("WUBRG", 1, False, 1)),
    ("Strip Mine", ("C", 1, False, 0)),
    ("Mishra's Factory", ("C", 1, False, 0)),
    ("Library of Alexandria", ("C", 1, False, 0)),
    ("Sol Ring", ("C", 2, False, 0)),
    ("Mox Jet", ("B", 1, False, 0)),
    ("Tundra", ("WU", 1, False, 0)),
])
def test_fonti_di_mana_con_testo_attuale(conn_attuale, nome, atteso):
    f = mana.mana_prodotto(carta(conn_attuale, nome))
    assert f is not None and (f.colori, f.quantita, f.sacrifica, f.danno) == atteso


@pytest.mark.parametrize("nome, attese", [
    ("Strip Mine", [("distruggi", "terra")]),
    ("Mishra's Factory", [("anima", None), ("pompa_bersaglio", "assembly_worker")]),
    ("Library of Alexandria", [("pesca", None)]),
    ("Drudge Skeletons", [("rigenera", None)]),
])
def test_abilita_con_testo_attuale(conn_attuale, nome, attese):
    assert [(a.tipo, a.bersaglio) for a in abilita.analizza_abilita(carta(conn_attuale, nome))] == attese


def test_library_solo_con_sette_carte(conn_attuale):
    assert [a.solo_con_sette for a in abilita.analizza_abilita(carta(conn_attuale, "Library of Alexandria"))] == [True]


@pytest.mark.parametrize("nome, effetto", [("Black Vise", "danno_mano_meno"), ("Juzám Djinn", "danno_te")])
def test_inneschi_con_testo_attuale(conn_attuale, nome, effetto):
    assert [(i.momento, i.effetto) for i in inneschi.analizza_inneschi(carta(conn_attuale, nome))] == \
        [("mantenimento", effetto)]


def test_triskelion_entra_con_tre_segnalini(conn_attuale):
    assert speciali.segnalini_iniziali(carta(conn_attuale, "Triskelion")) == 3


def test_testo_classico_non_cambia_il_resto():
    assert database.testo_classico("Lightning Bolt", "Lightning Bolt deals 3 damage to any target.") == \
        "Lightning Bolt deals 3 damage to any target."
    # «this turn», «this way» non sono la carta
    assert database.testo_classico("X", "Prevent all damage this turn.") == "Prevent all damage this turn."
    assert database.testo_classico("Tundra", "({T}: Add {W} or {U}.)") == "({T}: Add {W} or {U}.)"
    assert database.testo_classico("X", "This land enters tapped.") == "X enters the battlefield tapped."


# ---------------------------------------------------------------------- dal tavolo (comandi come quelli del sito)
def partita_con(conn, nomi):
    def terra(n):
        return Carta(n, f"Basic Land — {n}")
    p = nuova_partita({"Tu": [terra("Island") for _ in range(20)], "Avversaria": [terra("Forest") for _ in range(20)]},
                      seed=1)
    p.mulligan = {}
    io = p.giocatore("Tu")
    io[Zona.CAMPO].extend(carta(conn, n) for n in nomi)
    return p, io


def test_black_lotus_dal_tavolo(conn_attuale):
    p, io = partita_con(conn_attuale, ["Black Lotus"])
    lotus = io[Zona.CAMPO][0]
    esegui(p, "Tu", analizza(f"tappa {lotus.id} per g"))
    assert io.riserva["G"] == 3 and lotus in io[Zona.CIMITERO]


def test_city_of_brass_dal_tavolo(conn_attuale):
    p, io = partita_con(conn_attuale, ["City of Brass"])
    city = io[Zona.CAMPO][0]
    esegui(p, "Tu", analizza(f"tappa {city.id} per u"))
    assert io.riserva["U"] == 1 and io.vita == 19


def test_sol_ring_dal_tavolo(conn_attuale):
    p, io = partita_con(conn_attuale, ["Sol Ring"])
    ring = io[Zona.CAMPO][0]
    messaggio = esegui(p, "Tu", analizza(f"tappa {ring.id} per c"))
    assert io.riserva["C"] == 2 and ring.tappata, messaggio
