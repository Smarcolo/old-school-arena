r"""Studio di un mazzo: lo fa giocare dall'AI (senza ricerca, per andare veloce) contro tutti gli altri mazzi salvati
e stampa la percentuale di vittorie, in totale e mazzo per mazzo. Ogni seme si gioca due volte, una iniziando e una
no, così chi inizia non pesa.

Uso, dalla cartella dell'app:
  .venv\Scripts\python tools\studio_mazzo\studio.py "<nome mazzo salvato>" [semi] [processi]
  .venv\Scripts\python tools\studio_mazzo\studio.py variante.json [semi] [processi]
variante.json = {"base": "<nome mazzo>", "togli": {"Carta": n}, "metti": {"Carta": n}} oppure {"mazzo": {...}}.
Con OSA_DATI si usa un'altra cartella dei dati (predefinita: data/). Con OSA_STUDIO_SOLO="Atog,Jeskai" si gioca solo
contro i mazzi il cui nome contiene uno di quei pezzi (es. per provare la sideboard contro gli aggro).
Con OSA_STUDIO_RICERCA=1 l'AI usa la ricerca (ai/ricerca.py) come nel tavolo: molto più lenta (~1 minuto a partita).
"""
import json
import os
import sqlite3
import sys
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI.parent.parent))
DATI = Path(os.environ.get("OSA_DATI", QUI.parent.parent / "data"))
# Twiddle Vault: la lista salvata non ha un modo di vincere e finisce per svuotarsi il grimorio (100% per chiunque).
ESCLUSI = ("(prova)", "Claude Dreams", "(Mr. Pox)", "Twiddle Vault")


def mazzi_salvati() -> dict[str, dict[str, int]]:
    """I mazzi salvati con i nomi delle carte come nel database; quelli con carte sconosciute si saltano."""
    from app.cards import database, mazzi
    conn = database.connetti(str(DATI / "carte.sqlite"))
    risultato = {}
    for n, m in conn.execute("select nome, mazzo from mazzi"):
        lista, sconosciute = mazzi.normalizza(conn, json.loads(m))
        if not sconosciute:
            risultato[n] = lista
    return risultato


def lista_studiata(arg: str) -> tuple[str, dict[str, int]]:
    tutti = mazzi_salvati()
    if arg.endswith(".json"):
        v = json.loads(Path(arg).read_text(encoding="utf-8"))
        if "mazzo" in v:
            return v.get("base", arg), v["mazzo"]
        mazzo = Counter(tutti[v["base"]])
        mazzo.subtract(v.get("togli", {}))
        mazzo.update(v.get("metti", {}))
        if any(n < 0 for n in mazzo.values()):
            raise SystemExit(f"si tolgono carte che non ci sono: {mazzo}")
        return v["base"], {k: n for k, n in mazzo.items() if n > 0}
    return arg, tutti[arg]


def una(lavoro) -> tuple[str, str]:
    mio, avversario, lista_avv, seme, inizio_io = lavoro
    from app.ai import avversaria, ricerca
    from app.cards.database import CostruttoreMazzi
    from app.engine import mulligan
    from app.engine.stato import nuova_partita
    from app.engine.zone import Zona
    ricerca.attiva = os.environ.get("OSA_STUDIO_RICERCA") == "1"
    costruisci = CostruttoreMazzi(DATI / "carte.sqlite")
    p = nuova_partita({"IO": costruisci(mio), "AVV": costruisci(lista_avv)},
                      primo="IO" if inizio_io else "AVV", seed=7000 + seme)
    try:
        for _ in range(30000):
            if p.vincitore:
                break
            if mulligan.in_corso(p):
                chi = next(n for n, s in p.mulligan.items() if not s.finito)
                avversaria.decidi_mulligan(p, chi)
            elif p.scelta:
                avversaria.decidi_scelta(p, p.scelta.giocatore)
            else:
                avversaria.agisci(p, p.giocatore_con_priorita.nome)
        vincitore = p.vincitore or max(p.giocatori, key=lambda g: (g.vita, len(g[Zona.GRIMORIO]))).nome
    except Exception as e:  # noqa: BLE001
        return avversario, f"errore: {type(e).__name__}: {e}"[:160]
    return avversario, {"IO": "vinta", "AVV": "persa"}.get(vincitore, "pari")


def studia(mio: dict[str, int], nome: str, semi: int, processi: int, pool=None) -> dict[str, Counter]:
    solo = [x for x in os.environ.get("OSA_STUDIO_SOLO", "").split(",") if x]
    avversari = {n: m for n, m in mazzi_salvati().items()
                 if n != nome and not any(e in n for e in ESCLUSI) and sum(m.values()) >= 40
                 and (not solo or any(x in n for x in solo))}
    lavori = [(mio, a, m, s, inizio) for a, m in avversari.items() for s in range(semi) for inizio in (True, False)]
    per_mazzo: dict[str, Counter] = {}
    for avv, esito in (pool or Pool(processi)).imap_unordered(una, lavori, chunksize=4):
        per_mazzo.setdefault(avv, Counter())[esito] += 1
    return per_mazzo


def riassunto(per_mazzo: dict[str, Counter]) -> tuple[float, int]:
    tot = Counter()
    for c in per_mazzo.values():
        tot.update(c)
    giocate = sum(tot.values())
    return tot["vinta"] / max(1, giocate), giocate


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    nome, mio = lista_studiata(sys.argv[1])
    semi = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    processi = int(sys.argv[3]) if len(sys.argv) > 3 else max(1, (os.cpu_count() or 2) - 2)
    print(f"{nome}: {sum(mio.values())} carte")
    inizio = time.time()
    per_mazzo = studia(mio, nome, semi, processi)
    quota, giocate = riassunto(per_mazzo)
    print(f"{giocate} partite in {time.time() - inizio:.0f}s: vinte {quota:.1%}")
    for avv, c in sorted(per_mazzo.items(), key=lambda x: x[1]["vinta"] / sum(x[1].values())):
        errori = sum(n for e, n in c.items() if e.startswith("errore"))
        print(f"  {c['vinta'] / sum(c.values()):6.1%}  {avv[:60]:60} {c['vinta']}/{sum(c.values())}"
              + (f"  errori {errori}" if errori else ""))
    for c in per_mazzo.values():
        for e, n in c.items():
            if e.startswith("errore"):
                print(n, e)


if __name__ == "__main__":
    main()
