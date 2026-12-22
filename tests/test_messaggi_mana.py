"""Messaggio quando manca un colore (segnalazione del 2026-10-24): con Mox Sapphire e Fellwar Stone (avversaria con
Underground Sea e Volcanic Island) Field of Dreams ({W}) non si può lanciare, giustamente, ma il tavolo diceva solo
«non hai abbastanza mana». Ora dice quale colore nessuna fonte produce."""
from app.api.main import UMANO
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import puo_attivare, puo_lanciare
from app.engine.zone import Zona

AI = "Avversaria"
FIELD = ("Field of Dreams", "World Enchantment", "{W}", None, None, "Players play with the top card of their libraries revealed.")
MOX = ("Mox Sapphire", "Artifact", "{0}", None, None, "{T}: Add {U}.")
FELLWAR = ("Fellwar Stone", "Artifact", "{2}", None, None,
           "{T}: Add one mana of any color that a land an opponent controls could produce.")


def carta(dati):
    c = Carta(*dati)
    c.entrata_nel_turno = 0
    return c


def terra(nome, tipo):
    c = Carta(nome, tipo)
    c.entrata_nel_turno = 0
    return c


def tavolo(terre_sue):
    p = nuova_partita({UMANO: [terra("Island", "Basic Land — Island") for _ in range(20)],
                       AI: [terra("Island", "Basic Land — Island") for _ in range(20)]}, seed=3)
    p.mulligan = {}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    io[Zona.MANO].clear()
    io[Zona.CAMPO].extend([carta(MOX), carta(FELLWAR)])
    lei[Zona.CAMPO].extend(terre_sue)
    field = carta(FIELD)
    io[Zona.MANO].append(field)
    return p, io, field


SEA_E_VOLCANIC = [terra("Underground Sea", "Land — Island Swamp"), terra("Volcanic Island", "Land — Island Mountain")]


def test_il_caso_segnalato_dice_che_manca_il_bianco():
    p, _, field = tavolo(SEA_E_VOLCANIC)
    motivo = puo_lanciare(p, UMANO, field)
    assert motivo and "nessuna fonte che puoi usare adesso produce mana bianco" in motivo


def test_dal_tavolo_il_messaggio_arriva_al_giocatore():
    p, _, _ = tavolo(SEA_E_VOLCANIC)
    assert "mana bianco" in esegui(p, UMANO, analizza("gioca Field of Dreams"))


def test_con_una_tundra_avversaria_fellwar_stone_da_il_bianco():
    p, _, field = tavolo([terra("Tundra", "Land — Plains Island")])
    assert puo_lanciare(p, UMANO, field) is None


def test_fonte_bianca_tappata_non_conta():
    p, io, field = tavolo([terra("Tundra", "Land — Plains Island")])
    next(c for c in io[Zona.CAMPO] if c.nome == "Fellwar Stone").tappata = True
    assert "mana bianco" in puo_lanciare(p, UMANO, field)


def test_se_manca_solo_la_quantita_niente_colore_nel_messaggio():
    p, io, _ = tavolo(SEA_E_VOLCANIC)
    cara = carta(("Serra Angel", "Creature — Angel", "{3}{U}{U}", 4, 4, "Flying"))  # blu c'è, ma servono 5 mana
    io[Zona.MANO].append(cara)
    motivo = puo_lanciare(p, UMANO, cara)
    assert motivo.startswith("non hai abbastanza mana") and "nessuna fonte" not in motivo


def test_due_colori_mancanti():
    p, io, _ = tavolo(SEA_E_VOLCANIC)
    c = carta(("Prova", "Creature — Test", "{W}{G}", 2, 2, ""))  # una creatura: non serve un effetto registrato
    io[Zona.MANO].append(c)
    assert "mana bianco né verde" in puo_lanciare(p, UMANO, c)


def test_anche_le_abilita_dicono_il_colore_mancante():
    p, io, _ = tavolo(SEA_E_VOLCANIC)
    troll = carta(("Sedge Troll", "Creature — Troll", "{2}{R}", 2, 2, "{B}: Regenerate Sedge Troll."))
    io[Zona.CAMPO].append(troll)
    (ab,) = analizza_abilita(troll)
    assert puo_attivare(p, UMANO, troll, ab) is None  # Fellwar Stone dà il nero (Underground Sea)
    next(c for c in io[Zona.CAMPO] if c.nome == "Fellwar Stone").tappata = True
    assert "mana nero" in puo_attivare(p, UMANO, troll, ab)


def test_il_bianco_gia_in_riserva_conta():
    """Con {W} in riserva il colore c'è: se non basta è solo questione di quantità."""
    p, io, _ = tavolo(SEA_E_VOLCANIC)
    io.riserva["W"] = 1
    cara = carta(("Prova bianca", "Creature — Test", "{4}{W}", 3, 3, ""))
    io[Zona.MANO].append(cara)
    motivo = puo_lanciare(p, UMANO, cara)
    assert motivo.startswith("non hai abbastanza mana") and "nessuna fonte" not in motivo


# 2026-12-22: Steal Artifact sul Sol Ring avversario con 3 mana su 4 (due Diamond Valley non danno mana)
STEAL = ("Steal Artifact", "Enchantment — Aura", "{2}{U}{U}", None, None, "Enchant artifact\nYou control enchanted artifact.")
VALLEY = ("Diamond Valley", "Land", "", None, None,
          "{T}, Sacrifice a creature: You gain life equal to the sacrificed creature's toughness.")
SOL = ("Sol Ring", "Artifact", "{1}", None, None, "{T}: Add {C}{C}.")


def tavolo_steal(isole):
    sol = carta(SOL)
    p, io, _ = tavolo([sol])
    io[Zona.CAMPO][:] = [carta(MOX), carta(VALLEY), carta(VALLEY)] + [terra("Island", "Basic Land — Island") for _ in range(isole)]
    steal = carta(STEAL)
    io[Zona.MANO][:] = [steal]
    return p, io, steal, sol


def test_steal_artifact_senza_mana_lo_dice_prima_del_bersaglio():
    from app.api.main import vista
    p, _, steal, _ = tavolo_steal(2)
    motivo = puo_lanciare(p, UMANO, steal)
    assert "servono 4 mana e ne hai 3 (Diamond Valley non dà mana)" in motivo
    mano = next(g for g in vista(p)["giocatori"] if g["nome"] == UMANO)["mano"]
    assert mano[0]["motivo"] == motivo


def test_steal_artifact_con_quattro_mana_prende_il_sol_ring():
    from app.api.main import vista
    from app.engine import azioni
    p, io, steal, sol = tavolo_steal(3)
    mano = next(g for g in vista(p)["giocatori"] if g["nome"] == UMANO)["mano"]
    assert mano[0]["motivo"] is None and f"carta:{sol.id}" in mano[0]["bersagli"]
    esegui(p, UMANO, analizza(f"gioca Steal Artifact su {sol.id}"))
    azioni.passa_priorita(p, UMANO)
    azioni.passa_priorita(p, AI)
    assert sol in io[Zona.CAMPO]
