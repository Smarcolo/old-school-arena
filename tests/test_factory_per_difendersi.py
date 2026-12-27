"""Mishra's Factory tenuta per bloccare (2026-12-27, Marco: «se ho giù i Savannah Lions e l'avversaria ha in campo una
Mishra, deve usarla per difendersi quando è in difficoltà, non per pagare le magie»). Tappata per il mana nel suo turno,
la Factory resta tappata nel turno di lui e non blocca i Lions."""
from app.ai import avversaria
from app.api.main import UMANO
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

AI = "Avversaria"
FACTORY = ("Mishra's Factory", "Land", "", None, None,
           "{T}: Add {C}.\n{1}: Mishra's Factory becomes a 2/2 Assembly-Worker artifact creature until end of turn. "
           "It's still a land.\n{T}: Target Assembly-Worker creature gets +1/+1 until end of turn.")
LIONS = ("Savannah Lions", "Creature — Cat", "{W}", 2, 1, "")
MINE = ("Howling Mine", "Artifact", "{2}", None, None,
        "At the beginning of each player's draw step, if Howling Mine is untapped, that player draws an additional card.")


def terra(n):
    return Carta(n, f"Basic Land — {n}", "", None, None, "")


def tavolo(vita=10, montagne=2, lions=True):
    p = nuova_partita({UMANO: [terra("Plains")] * 20, AI: [terra("Mountain")] * 20}, seed=3)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 6, Fase.PRINCIPALE_1, 1, 1
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    lei.vita = vita
    io[Zona.CAMPO][:] = [terra("Plains")] + ([Carta(*LIONS)] if lions else [])
    factory = Carta(*FACTORY)
    lei[Zona.CAMPO][:] = [factory] + [terra("Mountain") for _ in range(montagne)]
    for c in io[Zona.CAMPO] + lei[Zona.CAMPO]:
        c.entrata_nel_turno = 0
    mine = Carta(*MINE)
    lei[Zona.MANO][:] = [mine]
    return p, lei, factory, mine


def test_sotto_pressione_non_tappa_la_factory_per_una_magia():
    p, lei, factory, mine = tavolo(vita=10, montagne=2)
    assert avversaria.factory_per_difendersi(p, AI) is factory
    assert not avversaria._lancia(p, AI, mine)  # pagarla vorrebbe dire tappare la Factory o lasciarla senza {1}
    assert not factory.tappata and mine in lei[Zona.MANO]


def test_con_abbastanza_terre_paga_con_le_altre():
    p, lei, factory, mine = tavolo(vita=10, montagne=3)
    assert avversaria._lancia(p, AI, mine)
    assert not factory.tappata
    assert sum(not c.tappata for c in lei[Zona.CAMPO] if c.nome == "Mountain") == 1  # resta il mana per animarla


def test_senza_pericolo_usa_la_factory_come_prima():
    p, lei, factory, mine = tavolo(vita=20, montagne=2)
    assert avversaria.factory_per_difendersi(p, AI) is None  # un solo Lions contro 20 vite
    p, lei, factory, mine = tavolo(vita=10, montagne=1, lions=False)
    assert avversaria.factory_per_difendersi(p, AI) is None
    assert avversaria._lancia(p, AI, mine) and factory.tappata


def test_dopo_i_blocchi_di_lui_la_factory_e_libera():
    p, lei, factory, mine = tavolo(vita=10, montagne=2)
    p.attivo, p.fase = 0, Fase.PRINCIPALE_2
    assert avversaria.factory_per_difendersi(p, AI) is None
