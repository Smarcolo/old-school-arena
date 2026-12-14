"""Segnalini veleno (Pit Scorpion, Marsh Viper): «Whenever NAME deals damage to a player, that player gets N poison
counter(s).» Con 10 o più segnalini si perde (azione di stato)."""
import pytest

from app.api.main import UMANO, vista
from app.cards import mazzi
from app.engine import azioni, combattimento
from app.engine.inneschi import analizza_inneschi
from app.engine.stato import Carta, nuova_partita
from app.engine.zone import Zona

SCORPION = Carta("Pit Scorpion", "Creature — Scorpion", "{2}{B}", 1, 1,
                 "Whenever Pit Scorpion deals damage to a player, that player gets a poison counter.")
VIPER = ("Marsh Viper", "Creature — Snake", "{3}{G}", 1, 2,
         "Whenever Marsh Viper deals damage to a player, that player gets two poison counters.")


def terra():
    return Carta("Swamp", "Basic Land — Swamp")


@pytest.fixture
def p():
    partita = nuova_partita({"A": [terra() for _ in range(30)], "B": [terra() for _ in range(30)]}, seed=30)
    partita.turno = 3
    return partita


def passano(p):
    azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def risolvi(p):
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def attacca(p, creatura):
    p.giocatore("A")[Zona.CAMPO].append(creatura)
    passano(p)
    combattimento.dichiara_attaccanti(p, "A", [creatura])
    risolvi(p)
    passano(p)  # blocchi: B non ha creature, saltati
    passano(p)  # danni
    risolvi(p)


def scorpion():
    return Carta(SCORPION.nome, SCORPION.tipo, SCORPION.costo, 1, 1, SCORPION.testo)


def test_gli_inneschi_si_leggono():
    assert [(i.momento, i.effetto, i.n) for i in analizza_inneschi(scorpion())] == [("danno_giocatore", "veleno", 1)]
    assert [(i.momento, i.effetto, i.n) for i in analizza_inneschi(Carta(*VIPER))] == [("danno_giocatore", "veleno", 2)]


@pytest.mark.parametrize("creatura, veleno", [(scorpion, 1), (lambda: Carta(*VIPER), 2)])
def test_in_combattimento_dà_i_segnalini_veleno(p, creatura, veleno):
    attacca(p, creatura())
    b = p.giocatore("B")
    assert b.veleno == veleno and b.vita == 19
    assert any(e.tipo == "veleno" for e in p.registro.eventi)


def test_bloccato_non_avvelena(p):
    sc = scorpion()
    muro = Carta("Muro", "Creature — Wall", "{1}", 0, 5)
    p.giocatore("A")[Zona.CAMPO].append(sc)
    p.giocatore("B")[Zona.CAMPO].append(muro)
    passano(p)
    combattimento.dichiara_attaccanti(p, "A", [sc])
    risolvi(p)
    passano(p)
    combattimento.dichiara_bloccanti(p, "B", [(muro, sc)])
    passano(p)
    risolvi(p)
    assert p.giocatore("B").veleno == 0


def test_con_dieci_segnalini_si_perde(p):
    p.giocatore("B").veleno = 9
    attacca(p, scorpion())
    assert p.giocatore("B").veleno == 10 and p.giocatore("B").vita == 19
    assert p.vincitore == "A"


def test_nove_segnalini_non_bastano(p):
    p.giocatore("B").veleno = 8
    attacca(p, scorpion())
    assert p.giocatore("B").veleno == 9 and not p.vincitore


def test_la_vista_mostra_il_veleno():
    from app.engine.stato import nuova_partita as np
    partita = np({UMANO: [terra() for _ in range(20)], "Avversaria": [terra() for _ in range(20)]}, seed=1)
    partita.giocatore("Avversaria").veleno = 3
    assert [g["veleno"] for g in vista(partita)["giocatori"]] == [0, 3]


def test_l_analisi_del_mazzo_capisce_scorpion_e_viper(conn):
    for c in (scorpion(), Carta(*VIPER)):
        assert mazzi._limiti_motore(c) is None
