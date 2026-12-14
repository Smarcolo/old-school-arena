"""Sfida tra due versioni dell'avversaria con i mazzi veri di data/carte.sqlite (partite «duplicate»: ogni partita
si gioca due volte con le stesse carte e lo stesso seme, scambiando le avversarie di posto, così la fortuna si annulla:
due copie identiche danno esattamente 50%).

Uso, dalla cartella dell'app:
  1. prima di cambiare l'AI:  .venv\\Scripts\\python tools\\sfida_ai\\sfida.py fotografa
     (copia app/ai in tools/sfida_ai/ai_vecchia: è la versione di confronto)
  2. dopo le modifiche:      .venv\\Scripts\\python tools\\sfida_ai\\sfida.py <semi> [processi] [ricerca 0/1]
     12 semi = 1008 partite (margine d'errore circa ±1,5%). Con la ricerca (ai/ricerca.py) è molto più lenta;
     la scelta 0/1 vale per tutte e due le versioni (se quella di confronto ha la ricerca).
"""
import itertools
import json
import os
import shutil
import sqlite3
import sys
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

QUI = Path(__file__).resolve().parent
sys.path.insert(0, str(QUI.parent.parent))
sys.path.insert(0, str(QUI))


def fotografa() -> None:
    cartella = QUI / "ai_vecchia"
    shutil.rmtree(cartella, ignore_errors=True)
    shutil.copytree(QUI.parent.parent / "app" / "ai", cartella, ignore=shutil.ignore_patterns("__pycache__"))
    for f in cartella.glob("*.py"):
        testo = f.read_text(encoding="utf-8").replace("from app.ai import", "from ai_vecchia import")
        f.write_text(testo.replace("from app.ai.", "from ai_vecchia."), encoding="utf-8")
    print(f"versione di confronto salvata in {cartella}")


def _mazzi() -> dict:
    conn = sqlite3.connect("data/carte.sqlite")
    return {n: json.loads(m) for n, m in conn.execute("select nome, mazzo from mazzi")
            if "prova" not in n and "Mr. Pox" not in n}


def _una(lavoro):
    a, b, seme, primo, posto_nuova, con_ricerca = lavoro
    from ai_vecchia import avversaria as vecchia
    from app.ai import avversaria as nuova, ricerca
    from app.cards.database import CostruttoreMazzi
    from app.engine import mulligan
    from app.engine.stato import nuova_partita
    from app.engine.zone import Zona
    ricerca.attiva = bool(con_ricerca)
    try:  # se anche la versione di confronto ha la ricerca, vale la stessa scelta
        from ai_vecchia import ricerca as ricerca_vecchia
        ricerca_vecchia.attiva = bool(con_ricerca)
    except ImportError:
        pass
    mazzi, costruisci = _mazzi(), CostruttoreMazzi("data/carte.sqlite")
    moduli = {posto_nuova: nuova, ("P2" if posto_nuova == "P1" else "P1"): vecchia}
    p = nuova_partita({"P1": costruisci(mazzi[a]), "P2": costruisci(mazzi[b])}, primo=primo, seed=5000 + seme)
    mazzo_nuova = a if posto_nuova == "P1" else b
    try:
        for _ in range(30000):
            if p.vincitore:
                break
            if mulligan.in_corso(p):
                chi = next(n for n, s in p.mulligan.items() if not s.finito)
                moduli[chi].decidi_mulligan(p, chi)
            elif p.scelta:
                moduli[p.scelta.giocatore].decidi_scelta(p, p.scelta.giocatore)
            else:
                chi = p.giocatore_con_priorita.nome
                moduli[chi].agisci(p, chi)
        vincitore = p.vincitore or max(p.giocatori, key=lambda g: (g.vita, len(g[Zona.GRIMORIO]))).nome
    except Exception as e:  # noqa: BLE001
        return mazzo_nuova, f"errore: {type(e).__name__}: {e}"[:160]
    return mazzo_nuova, ("Nuova" if vincitore == posto_nuova else "Vecchia" if vincitore in moduli else "pari")


def main() -> None:
    if sys.argv[1:2] == ["fotografa"]:
        return fotografa()
    semi = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    processi = int(sys.argv[2]) if len(sys.argv) > 2 else max(1, (os.cpu_count() or 2) - 2)
    con_ricerca = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    lavori = [(a, b, s, primo, posto, con_ricerca) for a, b in itertools.combinations(_mazzi(), 2)
              for s in range(semi) for primo in ("P1", "P2") for posto in ("P1", "P2")]
    inizio, esiti, per_mazzo = time.time(), Counter(), {}
    with Pool(processi) as pool:
        for mazzo, esito in pool.imap_unordered(_una, lavori):
            esiti[esito] += 1
            per_mazzo.setdefault(mazzo, Counter())[esito] += 1
    giocate = esiti["Nuova"] + esiti["Vecchia"] + esiti["pari"]
    print(f"{giocate} partite in {time.time() - inizio:.0f}s: la nuova vince {esiti['Nuova']} "
          f"({esiti['Nuova'] / max(1, giocate):.1%}), la vecchia {esiti['Vecchia']}, pari {esiti['pari']}")
    for mazzo, c in sorted(per_mazzo.items()):
        print(f"  nuova con {mazzo:22} {c['Nuova']:4}/{sum(c.values())}")
    for esito, n in esiti.items():
        if esito.startswith("errore"):
            print(n, esito)


if __name__ == "__main__":
    main()
