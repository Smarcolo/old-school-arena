"""City of Brass: «Whenever City of Brass becomes tapped, it deals 1 damage to you.» Il danno c'era solo tappandola
per il mana; tappata dall'Icy Manipulator avversario non faceva niente (segnalazione del 2026-11-20)."""
from app.api.main import UMANO
from app.engine import azioni
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

AI = "Avversaria"
CITY = ("City of Brass", "Land", "", None, None,
        "Whenever City of Brass becomes tapped, it deals 1 damage to you.\n{T}: Add one mana of any color.")
ICY = ("Icy Manipulator", "Artifact", "{4}", None, None, "{1}, {T}: Tap target artifact, creature, or land.")
ELFI = ("Elves of Deep Shadow", "Creature — Elf", "{G}", 1, 1, "{T}: Add {B}. Elves of Deep Shadow deals 1 damage to you.")


def carta(dati):
    c = Carta(*dati)
    c.entrata_nel_turno = 0
    return c


def tavolo():
    p = nuova_partita({UMANO: [carta(CITY) for _ in range(10)], AI: [carta(CITY) for _ in range(10)]}, seed=1)
    p.mulligan = {}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    return p, p.giocatore(UMANO), p.giocatore(AI)


def test_icy_su_city_avversaria_le_fa_danno():
    p, io, lei = tavolo()
    icy, city = carta(ICY), carta(CITY)
    io[Zona.CAMPO].extend([icy, carta(("Mountain", "Basic Land — Mountain"))])
    lei[Zona.CAMPO].append(city)
    azioni.attiva(p, UMANO, icy, analizza_abilita(icy)[0], [f"carta:{city.id}"])
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert city.tappata
    assert lei.vita == 19 and io.vita == 20


def test_city_tappata_per_mana_un_danno_solo():
    p, io, _ = tavolo()
    city = carta(CITY)
    io[Zona.CAMPO].append(city)
    azioni.tappa(p, UMANO, city, "R")
    assert io.vita == 19 and io.riserva["R"] == 1


def test_elfi_danno_solo_per_mana():
    p, io, _ = tavolo()
    elfi = carta(ELFI)
    io[Zona.CAMPO].append(elfi)
    azioni.tappa(p, UMANO, elfi, "B")
    assert io.vita == 19
