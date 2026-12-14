"""Reverse Damage dai comandi del tavolo (come li manda app.js): «lancia», poi «scelgo <id>» nella scelta della
fonte, con le etichette che il tavolo mostra."""
from app.api.main import UMANO, vista
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni, combattimento
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

AI = "Avversaria"
TESTO = ("The next time a source of your choice would deal damage to you this turn, prevent that damage. You gain "
         "life equal to the damage prevented this way.")


def test_reverse_damage_dal_tavolo_in_combattimento():
    p = nuova_partita({UMANO: [Carta("Plains", "Basic Land — Plains") for _ in range(20)],
                       AI: [Carta("Swamp", "Basic Land — Swamp") for _ in range(20)]}, seed=1)
    p.mulligan, p.scelte_manuali = {}, {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 4, Fase.COMBATTIMENTO, 1, 1
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    io[Zona.MANO][:] = [Carta("Reverse Damage", "Instant", "{1}{W}{W}", None, None, TESTO)]
    io[Zona.CAMPO].extend(Carta("Plains", "Basic Land — Plains") for _ in range(3))
    djinn = Carta("Juzam Djinn", "Creature — Djinn", "{2}{B}{B}", 5, 5, "")
    orso = Carta("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2, "")
    for c in (djinn, orso):
        c.entrata_nel_turno = 1
        lei[Zona.CAMPO].append(c)
    p.combattimento = combattimento.Combattimento()
    combattimento.dichiara_attaccanti(p, AI, [djinn, orso])
    azioni.passa_priorita(p, AI)
    carta = vista(p)["giocatori"]
    mano = next(g for g in carta if g["nome"] == UMANO)["mano"]
    assert mano[0]["giocabile"]  # il tavolo la mostra lanciabile
    esegui(p, UMANO, analizza("lancia Reverse Damage"))
    azioni.passa_priorita(p, UMANO)
    azioni.passa_priorita(p, AI)  # si risolve
    sc = vista(p)["scelta"]
    assert sc and {c["nome"] for c in sc["carte"]} >= {f"Juzam Djinn ({AI})", f"Grizzly Bears ({AI})"}
    esegui(p, UMANO, analizza(f"scelgo {djinn.id}"))
    assert p.scelta is None and io.inversioni == [djinn.id]
    for _ in range(10):
        if p.combattimento is None or p.combattimento.danni_inflitti:
            break
        if combattimento.deve_dichiarare_bloccanti(p, UMANO):
            combattimento.dichiara_bloccanti(p, UMANO, [])
        else:
            azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert io.vita == 20 + 5 - 2
