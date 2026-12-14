"""Ankh of Mishra in campo (2026-11-02, Marco: «era a 2, ha giocato una terra e ha perso. Non lo fa un pro»):
l'avversaria non gioca mai la terra che la uccide e non paga vita per una terra che non le serve; l'allenatore
ferma l'umano che sta per fare lo stesso errore."""
from app.ai import avversaria, ricerca
from app.engine import azioni
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

TU, AI = "Tu", "Avversaria"
ANKH = ("Artifact", "{2}", None, None,
        "Whenever a land enters the battlefield, Ankh of Mishra deals 2 damage to that land's controller.")


def ankh():
    c = Carta("Ankh of Mishra", *ANKH)
    c.entrata_nel_turno = 0
    return c


def terra(n="Mountain"):
    c = Carta(n, f"Basic Land — {n}")
    c.entrata_nel_turno = 0
    return c


def tavolo(vita_ai, mano_ai, campo_ai=(), di_chi_ankh=TU):
    p = nuova_partita({TU: [terra() for _ in range(30)], AI: [terra() for _ in range(30)]}, seed=7)
    p.mulligan = {}
    p.scelte_manuali = {TU}
    p.turno, p.fase, p.attivo, p.priorita = 5, Fase.PRINCIPALE_1, 1, 1
    for g in p.giocatori:
        g[Zona.MANO].clear()
    lei = p.giocatore(AI)
    lei.vita = vita_ai
    lei[Zona.MANO].extend(mano_ai)
    lei[Zona.CAMPO].extend(campo_ai)
    p.giocatore(di_chi_ankh)[Zona.CAMPO].append(ankh())
    return p, lei


def test_danni_per_una_terra_contano_l_ankh_di_chiunque():
    p, lei = tavolo(20, [], di_chi_ankh=TU)
    assert azioni.danni_per_una_terra(p, AI) == 2 and azioni.danni_per_una_terra(p, TU) == 2
    p.giocatore(AI)[Zona.CAMPO].append(ankh())
    assert azioni.danni_per_una_terra(p, AI) == 4


def test_a_due_vite_non_gioca_la_terra_che_la_uccide():
    orco = Carta("Hill Giant", "Creature — Giant", "{3}{R}", 3, 3)  # le servirebbe mana: la terra resta in mano lo stesso
    p, lei = tavolo(2, [terra(), orco], [terra(), terra()])
    with ricerca.spenta():
        assert avversaria.terra_da_giocare(p, AI) is None
        avversaria.agisci(p, AI)
    assert lei.vita == 2 and sum(c.is_terra for c in lei[Zona.MANO]) == 1 and not p.vincitore


def test_non_paga_vita_per_una_terra_che_non_le_serve():
    bolt = Carta("Lightning Bolt", "Instant", "{R}", testo="Lightning Bolt deals 3 damage to any target.")
    p, lei = tavolo(15, [terra(), bolt], [terra(), terra()])
    with ricerca.spenta():
        assert avversaria.terra_da_giocare(p, AI) is None  # con due Mountain paga già tutto quello che ha in mano


def test_gioca_la_terra_se_le_serve_e_ha_vita():
    orco = Carta("Hill Giant", "Creature — Giant", "{3}{R}", 3, 3)
    p, lei = tavolo(15, [terra(), orco], [terra(), terra(), terra()])
    with ricerca.spenta():
        assert avversaria.terra_da_giocare(p, AI) is not None


def test_senza_ankh_gioca_la_terra_come_sempre():
    p, lei = tavolo(2, [terra()], [terra()])
    p.giocatore(TU)[Zona.CAMPO].clear()
    with ricerca.spenta():
        assert avversaria.terra_da_giocare(p, AI) is not None


def test_l_allenatore_ferma_la_terra_che_ti_uccide():
    from app import allenatore
    p, lei = tavolo(20, [])
    p.attivo = p.priorita = 0
    io = p.giocatore(TU)
    io.vita = 2
    io[Zona.MANO].append(terra())
    tua = allenatore.Mossa("terra", io[Zona.MANO][0])
    motivo = allenatore._errore_sicuro(p, TU, tua, allenatore.Mossa("passa"), False)
    assert motivo and "Ankh of Mishra" in motivo
