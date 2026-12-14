"""Crumble (The Dark): distrugge un artefatto, niente rigenerazione, e CHI LO CONTROLLAVA guadagna vita pari al suo
costo di mana convertito."""
import pytest

from app.ai import politiche
from app.api.main import UMANO, vista
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

AI = "Avversaria"
TESTO = ("Destroy target artifact. It can't be regenerated. That artifact's controller gains life equal to its "
         "mana value.")


def terra(n):
    return Carta(n, f"Basic Land — {n}")


def crumble():
    return Carta("Crumble", "Instant", "{G}", None, None, TESTO)


def artefatto(nome, costo, creatura=False):
    c = Carta(nome, "Artifact Creature — Test" if creatura else "Artifact", costo,
              5 if creatura else None, 3 if creatura else None)
    c.entrata_nel_turno = 0
    return c


def tavolo():
    """Tua fase principale: hai Crumble in mano e una Forest in campo."""
    p = nuova_partita({UMANO: [terra("Forest") for _ in range(20)], AI: [terra("Swamp") for _ in range(20)]}, seed=3)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    io[Zona.CAMPO].append(terra("Forest"))
    io[Zona.MANO].append(crumble())
    lei[Zona.MANO].clear()
    return p, io, lei


def risolvi(p):
    for _ in range(20):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def cmd(p, testo, chi=UMANO):
    return esegui(p, chi, analizza(testo))


@pytest.mark.parametrize("nome, costo, vita", [("Sol Ring", "{1}", 21), ("Juggernaut", "{4}", 24),
                                               ("Mox Emerald", "{0}", 20)])
def test_crumble_la_vita_va_a_chi_controllava_l_artefatto(nome, costo, vita):
    p, io, lei = tavolo()
    bersaglio = artefatto(nome, costo, creatura=nome == "Juggernaut")
    lei[Zona.CAMPO].append(bersaglio)
    messaggio = cmd(p, f"gioca crumble su {bersaglio.id}")
    risolvi(p)
    assert bersaglio in lei[Zona.CIMITERO], messaggio
    assert lei.vita == vita and io.vita == 20


def test_crumble_e_giocabile_dalla_mano_con_l_artefatto_come_bersaglio():
    p, io, lei = tavolo()
    ring = artefatto("Sol Ring", "{1}")
    lei[Zona.CAMPO].append(ring)
    carta = next(c for c in vista(p)["giocatori"][0]["mano"] if c["nome"] == "Crumble")
    assert carta["giocabile"] and f"carta:{ring.id}" in carta["bersagli"]


def test_crumble_non_si_rigenera():
    p, io, lei = tavolo()
    golem = artefatto("Golem", "{3}", creatura=True)
    golem.scudi_rigenerazione = 1
    lei[Zona.CAMPO].append(golem)
    cmd(p, f"gioca crumble su {golem.id}")
    risolvi(p)
    assert golem in lei[Zona.CIMITERO] and lei.vita == 23


def test_crumble_non_colpisce_gli_incantesimi():
    p, io, lei = tavolo()
    moat = Carta("Moat", "Enchantment", "{2}{W}{W}")
    lei[Zona.CAMPO].append(moat)
    messaggio = cmd(p, f"gioca crumble su {moat.id}")
    assert moat in lei[Zona.CAMPO] and not p.pila, messaggio


def test_l_ai_usa_crumble_sul_tuo_artefatto():
    p, io, lei = tavolo()
    p.attivo = p.priorita = 1
    lei[Zona.CAMPO].append(terra("Forest"))
    lei[Zona.MANO].append(crumble())
    ring = artefatto("Sol Ring", "{1}")
    io[Zona.CAMPO].append(ring)
    bersagli, _ = politiche.POLITICHE["Crumble"](p, AI, lei[Zona.MANO][-1])
    assert bersagli == [f"carta:{ring.id}"]
