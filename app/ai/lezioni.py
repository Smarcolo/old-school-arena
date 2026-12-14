"""L'avversaria usa le lezioni imparate dai suoi errori (app/memoria.py, Marco 2026-12-05).

Solo nella partita vera (mai dentro le prove della ricerca, `ricerca.accesa()`): prima di agire, guarda che mossa farebbe
con le sue regole; se per quella fase e quella mossa c'è una lezione («l'ho sbagliata N volte, la mossa migliore era
X»), cerca tra le sue mosse possibili adesso quella che corrisponde a X e la fa al posto della sua. Se non la trova,
o la lezione non c'è, gioca come sempre. Un problema qui non deve mai fermare la partita."""
from __future__ import annotations

import logging

from app.ai import ricerca

log = logging.getLogger(__name__)


def agisci_da_lezione(partita, ai: str) -> bool:
    """True se ha fatto una mossa imparata (la partita è andata avanti), False per giocare come sempre."""
    if not ricerca.accesa():
        return False
    try:
        from app import memoria
        lezioni = memoria.lezioni_attive()
        if not any(l["fase"] == partita.fase.value for l in lezioni.values()):
            return False  # niente da ricordare in questa fase: nessun costo in più
        from app import allenatore
        from app.commands.esegui import esegui
        from app.commands.parser import analizza
        esperta = allenatore.mossa_esperta(partita, ai)
        lezione = memoria.lezione_per(partita.fase.value, esperta) if esperta else None
        if not lezione:
            return False
        for comando in allenatore._candidate(partita, ai):
            mossa = allenatore._leggi(partita, ai, comando)
            if mossa is None or memoria.firma(mossa) != lezione["meglio"]:
                continue
            prima = len(partita.registro.eventi)
            esegui(partita, ai, analizza(comando))
            if len(partita.registro.eventi) != prima and not partita.vincitore:
                log.info("lezione imparata: invece di «%s» faccio «%s»", lezione["descr_esperta"], lezione["descr_meglio"])
            return len(partita.registro.eventi) != prima
    except Exception:  # noqa: BLE001
        log.exception("lezioni: errore, gioco come sempre")
    return False
