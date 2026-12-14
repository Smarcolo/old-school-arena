"""Divine Offering, Shatter, Disenchant, Crumble contro Mishra's Factory (Marco, 2026-11-22: «l'avversario, se ho una
Mishra con cui lo sto uccidendo, è il primo bersaglio che deve dare con un Divine Offering o simile»).

La Factory è un artefatto solo mentre è animata: il momento è quando attacca (o blocca). Prima l'AI lanciava queste
magie solo nella sua fase principale, quando la Factory è una terra, e le sprecava su un Mox."""
import pytest

from app.ai import avversaria, politiche
from app.api.main import UMANO
from app.engine import azioni, combattimento
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

AI = "Avversaria"
FACTORY = ("Mishra's Factory", "Land", "", None, None,
           "{T}: Add {C}.\n{1}: Mishra's Factory becomes a 2/2 Assembly-Worker artifact creature until end of turn. "
           "It's still a land.\n{T}: Target Assembly-Worker creature gets +1/+1 until end of turn.")
MOX = ("Mox Pearl", "Artifact", "{0}", None, None, "{T}: Add {W}.")
RIMOZIONI = {
    "Divine Offering": ("Divine Offering", "Instant", "{1}{W}", None, None,
                        "Destroy target artifact. You gain life equal to its mana value."),
    "Shatter": ("Shatter", "Instant", "{1}{R}", None, None, "Destroy target artifact."),
    "Disenchant": ("Disenchant", "Instant", "{1}{W}", None, None, "Destroy target artifact or enchantment."),
}


def carta(dati, turno=0):
    c = Carta(*dati)
    c.entrata_nel_turno = turno
    return c


def terra(n):
    return carta((n, f"Basic Land — {n}", "", None, None, ""))


def tavolo(rimozione: str, umano_attivo: bool = True):
    p = nuova_partita({UMANO: [terra("Plains") for _ in range(30)], AI: [terra("Plains") for _ in range(30)]}, seed=3)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase = 9, Fase.PRINCIPALE_1
    p.attivo = p.priorita = 0 if umano_attivo else 1
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    io.vita, lei.vita = 15, 4
    factory = carta(FACTORY, 2)
    io[Zona.CAMPO][:] = [factory, carta(MOX), terra("Plains"), terra("Plains")]
    io[Zona.MANO][:] = []
    lei[Zona.CAMPO][:] = [terra("Plains"), terra("Mountain"), terra("Plains")]
    lei[Zona.MANO][:] = [carta(RIMOZIONI[rimozione])]
    return p, io, lei, factory


def attacca_con_la_factory(p, io, factory):
    azioni.attiva(p, UMANO, factory, next(a for a in analizza_abilita(factory) if a.tipo == "anima"))
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    p.fase, p.priorita = Fase.COMBATTIMENTO, 0
    combattimento.inizia(p)
    combattimento.dichiara_attaccanti(p, UMANO, [factory])
    p.priorita = 1  # tocca a lei rispondere


@pytest.mark.parametrize("nome", list(RIMOZIONI))
def test_colpisce_la_factory_che_attacca(nome):
    p, io, lei, factory = tavolo(nome)
    attacca_con_la_factory(p, io, factory)
    assert factory.id in p.combattimento.attaccanti
    scelta = politiche.scegli_magia(p, AI)
    assert scelta and scelta[0].nome == nome and scelta[1] == [f"carta:{factory.id}"]
    avversaria.agisci(p, AI)
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert factory in io[Zona.CIMITERO]


@pytest.mark.parametrize("nome", ["Divine Offering", "Shatter"])
def test_non_spreca_la_rimozione_sul_mox_se_lui_ha_la_factory(nome):
    p, io, lei, factory = tavolo(nome, umano_attivo=False)
    assert politiche.scegli_magia(p, AI) is None


def test_senza_factory_rompe_il_mox():
    p, io, lei, factory = tavolo("Shatter", umano_attivo=False)
    io[Zona.CAMPO].remove(factory)
    scelta = politiche.scegli_magia(p, AI)
    assert scelta and scelta[1] == [f"carta:{io[Zona.CAMPO][0].id}"]


def test_disenchant_su_moat_anche_con_la_factory():
    """Le cose davvero pericolose si tolgono subito: Moat vale più della Factory."""
    p, io, lei, factory = tavolo("Disenchant", umano_attivo=False)
    moat = carta(("Moat", "Enchantment", "{2}{W}{W}", None, None, "Creatures without flying can't attack."))
    io[Zona.CAMPO].append(moat)
    scelta = politiche.scegli_magia(p, AI)
    assert scelta and scelta[1] == [f"carta:{moat.id}"]


def test_colpisce_la_factory_che_blocca():
    p, io, lei, factory = tavolo("Shatter", umano_attivo=False)
    orso = carta(("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2, ""), 1)
    lei[Zona.CAMPO].append(orso)
    p.fase = Fase.COMBATTIMENTO
    combattimento.inizia(p)
    combattimento.dichiara_attaccanti(p, AI, [orso])
    p.priorita = 0
    azioni.attiva(p, UMANO, factory, next(a for a in analizza_abilita(factory) if a.tipo == "anima"))
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    while not p.combattimento.attesa_bloccanti:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    combattimento.dichiara_bloccanti(p, UMANO, [(factory, orso)])
    p.priorita = 1
    scelta = politiche.scegli_magia(p, AI)
    assert scelta and scelta[1] == [f"carta:{factory.id}"]
