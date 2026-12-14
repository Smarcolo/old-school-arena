r"""Prova molte varianti di un mazzo (tolte/aggiunte) contro gli stessi avversari e con gli stessi semi, e scrive i
risultati man mano in un file JSON. Uso:
  .venv\Scripts\python tools\studio_mazzo\varianti.py <varianti.json> <risultati.json> [semi] [processi]
varianti.json = {"base": "<nome mazzo>", "varianti": [{"nome": "...", "togli": {...}, "metti": {...}}, ...]}
"""
import json
import os
import sys
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio  # noqa: E402


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    uscita = Path(sys.argv[2])
    semi = int(sys.argv[3]) if len(sys.argv) > 3 else 60
    processi = int(sys.argv[4]) if len(sys.argv) > 4 else max(1, (os.cpu_count() or 2) - 2)
    base = studio.mazzi_salvati()[spec["base"]] if "base" in spec else spec["mazzo"]
    risultati = json.loads(uscita.read_text(encoding="utf-8")) if uscita.exists() else {}
    with Pool(processi) as pool:
        for v in spec["varianti"]:
            if v["nome"] in risultati:
                continue
            mazzo = Counter(base)
            mazzo.subtract(v.get("togli", {}))
            mazzo.update(v.get("metti", {}))
            if any(n < 0 for n in mazzo.values()):
                print("salto", v["nome"], "(toglie carte che non ci sono)")
                continue
            mazzo = {k: n for k, n in mazzo.items() if n > 0}
            inizio = time.time()
            per = studio.studia(mazzo, spec.get("base", ""), semi, processi, pool)
            quota, giocate = studio.riassunto(per)
            risultati[v["nome"]] = {"quota": quota, "giocate": giocate, "carte": sum(mazzo.values()),
                                    "per_mazzo": {a: c["vinta"] / sum(c.values()) for a, c in per.items()},
                                    "errori": sum(n for c in per.values() for e, n in c.items()
                                                  if e.startswith("errore"))}
            uscita.write_text(json.dumps(risultati, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{quota:6.1%}  {v['nome']}  ({giocate} partite, {time.time() - inizio:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
