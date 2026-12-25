"""Winter Orb tappata con Relic Barrier a fine turno avversario (2026-12-25, Marco): nel tuo stap si stappano tutte le
terre. Nel tuo mantenimento sarebbe tardi: lo stap c'è già stato."""
import pytest

from app import regia
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

TU, AI = "Tu", "Avversaria"
ORB = "As long as Winter Orb is untapped, players can't untap more than one land during their untap steps."


def isola():
    return Carta("Island", "Basic Land — Island", testo="({T}: Add {U}.)")


@pytest.mark.parametrize("di_chi", [TU, AI])
@pytest.mark.parametrize("la_tappi", [True, False])
def test_tappata_a_fine_turno_avversario(di_chi, la_tappi):
    p = nuova_partita({n: [isola() for _ in range(40)] for n in (TU, AI)}, seed=1)
    p.scelte_manuali, p.turno, p.attivo, p.priorita, p.fase = {TU}, 5, 1, 1, Fase.FINALE
    for g in p.giocatori:
        g[Zona.MANO].clear()
    campo = p.giocatore(TU)[Zona.CAMPO]
    orb = Carta("Winter Orb", "Artifact", "{2}", testo=ORB)
    barriera = Carta("Relic Barrier", "Artifact", "{2}", testo="{T}: Tap target artifact.")
    p.giocatore(di_chi)[Zona.CAMPO].append(orb)
    terre = [isola() for _ in range(4)]
    for t in terre:
        t.tappata = True
    campo.extend([barriera, *terre])
    regia.avanza(p, TU, AI)
    assert p.giocatore_attivo.nome == AI and p.fase == Fase.FINALE  # il gioco si ferma qui
    if la_tappi:
        esegui(p, TU, analizza(f"attiva {barriera.id} 1 su {orb.id}"), AI)
        regia.avanza(p, TU, AI)  # niente altro da usare: comincia da solo il tuo turno
        assert orb.tappata == (di_chi == AI)  # la tua si è già ristappata, insieme alle terre
    else:
        regia.esegui_comando(p, TU, AI, "passa")
    assert p.giocatore_attivo.nome == TU
    assert sum(not t.tappata for t in terre) == (4 if la_tappi else 1)


def test_pulsante_nel_tavolo():
    from pathlib import Path
    js = Path("app/web/app.js").read_text(encoding="utf-8")
    assert 'bottone("Tappa Winter Orb"' in js
