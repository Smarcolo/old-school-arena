"""Il Maestro alla prova (2026-11-22): gioca una partita dal tavolo (API vera, database in una COPIA dei dati:
impostare OSA_DATI) in cui il «giocatore umano» fa la mossa dell'AI senza ricerca e, il 25% delle volte, una mossa a
caso tra quelle sensate (`allenatore._candidate`). Alla fine stampa la recensione del Maestro e quante mosse il
giudice ha fermato. Uso: python tools/simula_maestro/simula.py <seme> [mazzo mazzo_avversaria]
Gli import pesanti stanno dentro main(): i processi del ripasso (spawn) rileggono questo file."""
import json
import pickle
import random
import sys
from collections import Counter


def main():
    from fastapi.testclient import TestClient

    from app import allenatore, regia
    from app.ai import avversaria, ricerca
    from app.api import main as api
    from app.engine import mulligan

    esiti = Counter()
    originale = allenatore.esamina

    def esamina(*a, **k):  # conta i giudizi fatti in questo processo (con OSA_MAESTRO_PARALLELO=0: tutti)
        try:
            v = originale(*a, **k)
        except Exception as e:  # noqa: BLE001
            esiti[f"eccezione {type(e).__name__}"] += 1
            raise
        esiti["niente" if v is None else ("ferma" if v.ferma else "va bene")] += 1
        return v
    allenatore.esamina = esamina

    seme = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    caso = random.Random(seme)
    c = TestClient(api.app)
    nomi = [m["nome"] for m in c.get("/api/mazzi").json() if m["totale"] >= 60]
    mazzo, mazzo_av = (sys.argv[2], sys.argv[3]) if len(sys.argv) > 3 else (caso.choice(nomi), caso.choice(nomi))
    id_ = c.post("/api/partite", json={"mazzo": mazzo, "mazzo_avversaria": mazzo_av}).json()["id"]
    inc = api.partite[id_]
    U, A = api.UMANO, inc.partita.avversario_di(api.UMANO).nome
    print(f"# seme {seme}: {mazzo} contro {mazzo_av}", flush=True)
    for _ in range(400):
        p = inc.partita
        if p.vincitore:
            break
        if mulligan.in_corso(p) and not p.mulligan[U].finito:
            avversaria.decidi_mulligan(p, U)
            regia.avanza(p, U, A)
            continue
        if p.scelta and p.scelta.giocatore == U:
            try:
                avversaria.decidi_scelta(p, U)
            except Exception:  # noqa: BLE001  scelte che l'AI non sa fare al posto dell'umano (Sylvan...)
                break
            regia.avanza(p, U, A)
            continue
        candidate = allenatore._candidate(p, U)
        testo = None
        if candidate and caso.random() < 0.25:
            testo = caso.choice(candidate)
        else:
            with ricerca.spenta():
                m = allenatore._decidi_da_esperta(pickle.loads(ricerca._copia(p)), U)
            if m is not None:
                testo = "fine turno" if m.tipo == "fineturno" else m.comando()
        c.post(f"/api/partite/{id_}/comando", json={"testo": testo or "passa"})
    print("vincitore:", inc.partita.vincitore, "turno", inc.partita.turno, "voci", len(api.diario.get(id_, [])))
    for _ in range(300):
        rec = c.post(f"/api/partite/{id_}/maestro?numero=1").json()
        if rec.get("finito"):
            break
    print("giudizi in questo processo:", dict(esiti))
    print(json.dumps({k: rec.get(k) for k in ("risultato", "quanti_errori", "detto", "lezione", "mossa")},
                     ensure_ascii=False, indent=1))
    for e in rec.get("errori", []):
        print(json.dumps(e, ensure_ascii=False))


if __name__ == "__main__":
    main()
