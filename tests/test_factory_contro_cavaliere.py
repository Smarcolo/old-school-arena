"""Black Knight contro Mishra's Factory (segnalazione del 2026-11-20: «l'avversario attacca con Black Knight ma io paro
e pompo con Mishra e glielo distruggo sempre»). Le regole lo sapevano già (bloccanti_nascosti: la Factory blocca da
3/3), ma la ricerca le scavalcava: nelle prove la Factory dell'umano, giocata con le regole dell'AI, non bloccava mai
un 2/2 (factory_da_animare non contava il +1/+1) e nessuno usava mai il +1/+1. Così l'attacco sembrava gratis.
Situazione presa dalla partita vera (torneo 5d6c64cd2b04, turno 19)."""
import pytest

from app.ai import avversaria
from app.api.main import UMANO
from app.engine import azioni, combattimento
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

AI = "Avversaria"
FACTORY = ("Mishra's Factory", "Land", "", None, None,
           "{T}: Add {C}.\n{1}: Mishra's Factory becomes a 2/2 Assembly-Worker artifact creature until end of turn. "
           "It's still a land.\n{T}: Target Assembly-Worker creature gets +1/+1 until end of turn.")
CAVALIERE = ("Black Knight", "Creature — Human Knight", "{B}{B}", 2, 2, "First strike\nProtection from white")
TUNDRA = ("Tundra", "Land — Plains Island", "", None, None, "")
CITY = ("City of Brass", "Land", "", None, None,
        "Whenever City of Brass becomes tapped, it deals 1 damage to you.\n{T}: Add one mana of any color.")
SPECTER = ("Hypnotic Specter", "Creature — Specter", "{1}{B}{B}", 2, 2,
           "Flying\nWhenever Hypnotic Specter deals damage to an opponent, that player discards a card at random.")
SERRA = ("Serra Angel", "Creature — Angel", "{3}{W}{W}", 4, 4, "Flying, vigilance")
COUNTERSPELL = ("Counterspell", "Instant", "{U}{U}", None, None, "Counter target spell.")
SWORDS = ("Swords to Plowshares", "Instant", "{W}", None, None,
          "Exile target creature. Its controller gains life equal to its power.")
TERROR = ("Terror", "Instant", "{1}{B}", None, None,
          "Destroy target nonartifact, nonblack creature. It can't be regenerated.")


def carta(dati, turno=0):
    c = Carta(*dati)
    c.entrata_nel_turno = turno
    return c


def terra(n):
    return carta((n, f"Basic Land — {n}", "", None, None, ""))


def tavolo(seed):
    p = nuova_partita({UMANO: [carta(x) for x in [TUNDRA, COUNTERSPELL, SERRA, SWORDS] * 6],
                       AI: [terra("Swamp"), carta(SPECTER), terra("Forest"), carta(TERROR)] * 6}, seed=seed)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 19, Fase.COMBATTIMENTO, 1, 1
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    io.vita, lei.vita = 14, 22
    io[Zona.MANO][:] = [carta(SERRA), carta(TUNDRA)]
    lei[Zona.MANO][:] = [terra("Swamp"), carta(SPECTER)]
    factory = carta(FACTORY, 18)
    io[Zona.CAMPO][:] = [carta(CITY), carta(TUNDRA), carta(TUNDRA), carta(TUNDRA), factory]
    lei[Zona.CAMPO][:] = [carta(CAVALIERE), carta(CAVALIERE, 19)] + [terra("Swamp") for _ in range(5)]
    for x in lei[Zona.CAMPO][2:]:
        x.tappata = True
    combattimento.inizia(p)
    return p, io, lei, factory


@pytest.mark.parametrize("seed", [8, 22, 31, 34, 54])
def test_non_attacca_contro_la_factory_pronta(seed):
    p, *_ = tavolo(seed)
    assert avversaria.scegli_attaccanti(p, AI) == []
    assert avversaria.attacco_da_esperta(p, AI) == []


def test_in_difesa_la_factory_blocca_contando_il_pompaggio():
    """L'AI al posto dell'umano (come nelle prove della ricerca) anima la Factory per bloccare il Black Knight."""
    p, io, lei, factory = tavolo(1)
    cavaliere = lei[Zona.CAMPO][0]
    combattimento.dichiara_attaccanti(p, AI, [cavaliere])
    p.priorita = 0
    scelta = avversaria.factory_da_animare(p, UMANO, per_attaccare=False)
    assert scelta and scelta[0] is factory


def test_dopo_il_blocco_la_factory_si_pompa_e_vince():
    p, io, lei, factory = tavolo(1)
    cavaliere = lei[Zona.CAMPO][0]
    combattimento.dichiara_attaccanti(p, AI, [cavaliere])
    p.priorita = 0
    anima = next(a for a in analizza_abilita(factory) if a.tipo == "anima")
    azioni.attiva(p, UMANO, factory, anima)
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    while not p.combattimento.attesa_bloccanti:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    combattimento.dichiara_bloccanti(p, UMANO, [(factory, cavaliere)])
    p.priorita = 0
    pompa = avversaria.pompa_assembly(p, UMANO)
    assert pompa and pompa[0] is factory and pompa[2] == [f"carta:{factory.id}"]
    azioni.attiva(p, UMANO, *pompa)
    while p.fase == Fase.COMBATTIMENTO:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert cavaliere in lei[Zona.CIMITERO]
    assert factory in io[Zona.CAMPO]


def test_niente_pompaggio_inutile():
    """Contro un 1/1 la Factory 2/2 vince già: il +1/+1 non serve."""
    p, io, lei, factory = tavolo(1)
    piccolo = carta(("Savannah Lions", "Creature — Cat", "{W}", 1, 1, ""))
    lei[Zona.CAMPO].append(piccolo)
    combattimento.dichiara_attaccanti(p, AI, [piccolo])
    p.priorita = 0
    azioni.attiva(p, UMANO, factory, next(a for a in analizza_abilita(factory) if a.tipo == "anima"))
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    while not p.combattimento.attesa_bloccanti:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    combattimento.dichiara_bloccanti(p, UMANO, [(factory, piccolo)])
    p.priorita = 0
    assert avversaria.pompa_assembly(p, UMANO) is None
