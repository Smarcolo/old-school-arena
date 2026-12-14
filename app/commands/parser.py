"""Parser dei comandi in italiano. Trasforma il testo in un Comando; l'esecuzione sta in esegui.py."""
import re
from dataclasses import dataclass


@dataclass
class Comando:
    azione: str
    argomento: str = ""
    numero: int | None = None
    bersaglio: str = ""
    x: int = 0
    pagando: str = ""  # «... pagando <id>:<colore>, <id>»: il mana scelto dal giocatore (vuoto = lo sceglie il gioco)


SINONIMI = {
    "pesca": "pesca",
    "passa": "passa", "avanti": "passa", "ok": "passa",
    "mano": "mano", "mostra mano": "mano",
    "stato": "stato", "campo": "stato",
    "mana": "mana", "riserva": "mana",
    "fine turno": "fineturno", "fine": "fineturno",
    "non attacco": "nonattacco", "nessun attacco": "nonattacco", "niente attacco": "nonattacco",
    "concedo": "concedo", "abbandono": "concedo", "mi arrendo": "concedo",
    "tengo": "tengo", "tieni": "tengo", "tengo la mano": "tengo",
    "mulligan": "mulligan", "mulligo": "mulligan",
    "paga": "paga", "pago": "paga", "si": "paga", "sì": "paga",
    "non pago": "nonpago", "non pagare": "nonpago", "no": "nonpago",
    "salto il turno": "saltoturno", "salta il turno": "saltoturno",
    "gioco il turno": "giocoturno", "non salto": "giocoturno",
    "nessun blocco": "nonblocco", "non blocco": "nonblocco", "niente blocchi": "nonblocco",
    "aiuto": "aiuto", "help": "aiuto", "?": "aiuto",
}

PATTERN = [
    (re.compile(r"^(?:in fondo|metti in fondo|fondo)\s+(.+)$"), "infondo"),
    (re.compile(r"^(?:gioca|metti)\s+(?:la\s+terra\s+|terra\s+)?(.+)$"), "gioca"),
    (re.compile(r"^(?:lancia|evoca)\s+(.+)$"), "lancia"),
    (re.compile(r"^(?:attiva|usa)\s+(.+)$"), "attiva"),
    (re.compile(r"^tappa\s+(.+)$"), "tappa"),
    (re.compile(r"^attacca(?:\s+con)?\s*(.*)$"), "attacca"),
    (re.compile(r"^blocca\s+(.+)$"), "blocca"),
    (re.compile(r"^danni\s+(.+)$"), "danni"),
    (re.compile(r"^(?:scelgo|prendo)\s+(.+)$"), "scelgo"),
    (re.compile(r"^sylvan\s+(.+)$"), "sylvan"),
    (re.compile(r"^chain\s+(.+)$"), "chain"),  # «chain copia su <bersaglio>», «chain non copio»  # «sylvan pesco», «sylvan non pesco», «sylvan tieni a cima b, c»
    (re.compile(r"^pesca\s+(\d+)$"), "pesca"),
    (re.compile(r"^(?:vita|punti vita)\s+([+-]?\d+)$"), "vita"),
    (re.compile(r"^(?:giudice|regola|domanda)[:\s]+(.+)$"), "giudice"),
]


def analizza(testo: str) -> Comando:
    t = " ".join(testo.strip().lower().split())
    if t in SINONIMI:
        return Comando(SINONIMI[t])
    for regex, azione in PATTERN:
        m = regex.match(t)
        if m:
            valore = m.group(1)
            if azione in ("pesca", "vita"):
                return Comando(azione, numero=int(valore))
            x, pagando = 0, ""
            if azione in ("gioca", "lancia", "attiva") and (mp := re.search(r"\s+pagando\s+(.+)$", valore)):
                pagando, valore = mp.group(1).strip(), valore[:mp.start()].strip()
            if azione in ("gioca", "lancia") and (mx := re.search(r"\s+x\s*=?\s*(\d+)", valore)):
                x = int(mx.group(1))
                valore = (valore[:mx.start()] + valore[mx.end():]).strip()
            if azione in ("gioca", "lancia", "attiva") and " su " in valore:
                carta, bersaglio = valore.split(" su ", 1)
                return Comando(azione, argomento=carta.strip(), bersaglio=bersaglio.strip(), x=x, pagando=pagando)
            return Comando(azione, argomento=valore, x=x, pagando=pagando)
    return Comando("sconosciuto", argomento=testo.strip())
