"""Risposta al Balance dell'avversaria (2026-11-28, Marco: «quando fa Balance devo poter rispondere con un instant e
non me lo fa fare»): il riquadro della giocata avversaria proponeva Disenchant solo contro la carta giocata o un suo
bersaglio, e Balance non ne ha. Contro stregonerie e istantanei senza bersaglio va proposto su ogni suo permanente;
contro una creatura in pila (Sedge Troll) resta come prima."""
from app.api.main import vista
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona
from app.regia import esegui_comando

PLAINS = lambda: Carta("Plains", "Basic Land — Plains")
DISENCHANT = lambda: Carta("Disenchant", "Instant", "{W}", None, None, "Destroy target artifact or enchantment.")
BALANCE = lambda: Carta("Balance", "Sorcery", "{1}{W}", None, None,
                        "Each player chooses a number of lands they control equal to the number of lands controlled by "
                        "the player who controls the fewest, then sacrifices the rest. Players discard cards in the same "
                        "way, then sacrifice creatures in the same way.")


def _partita(magia_ai):
    p = nuova_partita({"Tu": [PLAINS() for _ in range(30)], "AI": [PLAINS() for _ in range(30)]}, seed=3)
    p.mulligan, p.scelte_manuali = {}, {"Tu"}
    tu, ai = p.giocatore("Tu"), p.giocatore("AI")
    tu[Zona.MANO][:] = [DISENCHANT(), PLAINS(), PLAINS(), PLAINS(), PLAINS()]
    tu[Zona.CAMPO].extend(PLAINS() for _ in range(7))  # a lei Balance conviene: tu perdi terre e carte
    mox = Carta("Mox Pearl", "Artifact", "{0}", None, None, "{T}: Add {W}.")
    mox.entrata_nel_turno = 0
    ai[Zona.MANO][:] = [magia_ai]
    ai[Zona.CAMPO].extend([PLAINS(), PLAINS(), PLAINS(), mox])
    return p


def _disenchant(p):
    return next(c for c in vista(p)["giocatori"][0]["mano"] if c["nome"] == "Disenchant")


def test_disenchant_in_risposta_a_balance():
    p = _partita(BALANCE())
    esegui_comando(p, "Tu", "AI", "fine turno")
    assert [o.carta.nome for o in p.pila] == ["Balance"] and p.giocatore_con_priorita.nome == "Tu"
    d = _disenchant(p)
    assert d["giocabile"] and d["risposta"]
    mox = next(c for c in p.giocatore("AI")[Zona.CAMPO] if c.nome == "Mox Pearl")
    esegui_comando(p, "Tu", "AI", f"gioca disenchant su {mox.id}")
    assert [o.carta.nome for o in p.pila][-1] == "Disenchant" or mox not in p.giocatore("AI")[Zona.CAMPO]


def test_contro_una_creatura_resta_come_prima():
    p = _partita(Carta("Sedge Troll", "Creature — Troll", "{2}{R}", 2, 2, ""))
    p.giocatore("AI")[Zona.CAMPO].append(Carta("Mountain", "Basic Land — Mountain"))
    esegui_comando(p, "Tu", "AI", "fine turno")
    assert p.pila and p.pila[-1].carta.nome == "Sedge Troll"
    d = _disenchant(p)
    assert d["giocabile"] and not d["risposta"]
