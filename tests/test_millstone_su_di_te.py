"""Millstone dal tavolo: «Target player» vuol dire anche te (si macina il proprio grimorio con Field of Dreams o per
la «mossa disperata»). Il tavolo lo mandava sempre sull'avversaria (`BERSAGLIO_OVVIO` in app.js): ora chiede il
bersaglio tra i due giocatori."""
import re
from pathlib import Path

from app.api.main import vista
from app.engine.stato import Carta, nuova_partita
from app.engine.zone import Zona
from app.regia import esegui_comando

MILLSTONE = "{2}, {T}: Target player mills two cards."


def partita():
    p = nuova_partita({"Tu": [Carta(f"Forest", "Basic Land — Forest") for _ in range(30)],
                       "AI": [Carta("Mountain", "Basic Land — Mountain") for _ in range(30)]}, seed=3)
    p.mulligan = {}
    p.giocatore("AI")[Zona.MANO].clear()
    m = Carta("Millstone", "Artifact", "{2}", None, None, MILLSTONE)
    m.entrata_nel_turno = 0
    tu = p.giocatore("Tu")
    tu[Zona.CAMPO].append(m)
    for _ in range(2):
        tu[Zona.CAMPO].append(Carta("Forest", "Basic Land — Forest"))
    return p, m


def test_il_tavolo_offre_tutti_e_due_i_giocatori():
    p, m = partita()
    (c,) = [c for c in vista(p)["giocatori"][0]["campo"] if c["nome"] == "Millstone"]
    (ab,) = c["attivabili"]
    assert ab["ora"] and set(ab["bersagli"]) == {"giocatore:Tu", "giocatore:AI"}


def test_app_js_non_forza_millstone_sull_avversaria():
    js = Path("app/web/app.js").read_text(encoding="utf-8")
    ovvi = re.search(r"const BERSAGLIO_OVVIO = \{([^}]*)\}", js).group(1)
    assert "Millstone" not in ovvi


def test_macini_il_tuo_grimorio():
    p, m = partita()
    tu = p.giocatore("Tu")
    prima = len(tu[Zona.GRIMORIO])
    esegui_comando(p, "Tu", "AI", f"attiva {m.id} 1 su me")
    assert len(tu[Zona.GRIMORIO]) == prima - 2
    assert len(tu[Zona.CIMITERO]) == 2
    assert len(p.giocatore("AI")[Zona.CIMITERO]) == 0
