"""La memoria del Dojo (il Maestro Miyagi di Marco): le partite analizzate, gli errori che si ripetono e le carte che
Marco gioca di solito. Sta in data/dojo.json, insieme agli altri dati: non si perde con gli aggiornamenti.

- Dopo ogni partita il Maestro rigioca le decisioni di Marco (maestro.analizza_partita) e qui si salva il risultato.
- Gli errori si contano per «chiave» (la carta giocata, oppure attacco/blocco/passa): quelli che tornano più volte il
  Maestro li ricorda quando lo chiami.
- Dalle stesse analisi Maestro e avversaria imparano insieme (app/ai/esperienza.py, chiave «esperienza»).
- Le carte giocate da Marco partita dopo partita le usa anche l'avversaria (avversaria._viste): se Marco gioca spesso
  Wrath of God o Counterspell, lei se lo aspetta anche quando non le ha ancora viste in questa partita.
"""
import json
import threading
import time
from collections import Counter

from app.config import DATI

MAX_PARTITE = 200


def _file():
    return DATI / "dojo.json"


_cache: dict | None = None


def carica() -> dict:
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _cache = {}
        _cache.setdefault("partite", [])
        _cache.setdefault("errori", {})
        _cache.setdefault("carte_di_marco", {})
    return _cache


blocco = threading.RLock()  # il Maestro può studiare una partita finita mentre se ne gioca un'altra


def _scrivi() -> None:
    with blocco:
        testo = json.dumps(carica(), ensure_ascii=False, indent=1)
    _file().parent.mkdir(parents=True, exist_ok=True)
    _file().write_text(testo, encoding="utf-8")


def dimentica_cache() -> None:
    global _cache
    _cache = None


def salva_analisi(analisi: dict, info: dict) -> dict:
    """Aggiunge una partita analizzata (info: mazzi, esito...) e conta i suoi errori."""
    d = carica()
    voce = {"quando": time.strftime("%Y-%m-%d %H:%M"), **info, "decisioni": analisi.get("decisioni", 0),
            "errori": analisi.get("errori", [])}
    d["partite"].append(voce)
    del d["partite"][:-MAX_PARTITE]
    for e in voce["errori"]:
        chiave = e.get("chiave") or "altro"
        d["errori"][chiave] = d["errori"].get(chiave, 0) + 1
    _scrivi()
    return voce


def registra_carte(carte: Counter | dict) -> None:
    """Le carte che Marco ha giocato in una partita."""
    d = carica()
    for nome, n in dict(carte).items():
        d["carte_di_marco"][nome] = d["carte_di_marco"].get(nome, 0) + int(n)
    _scrivi()


def carte_frequenti(minimo: int = 2) -> set[str]:
    return {n for n, k in carica()["carte_di_marco"].items() if k >= minimo}


def errori_ricorrenti(quanti: int = 5) -> list[tuple[str, int]]:
    return Counter(carica()["errori"]).most_common(quanti)


def esempi_di(chiave: str, quanti: int = 2) -> list[dict]:
    """Gli ultimi errori con quella chiave, per ricordarli a Marco."""
    trovati = [e for p in reversed(carica()["partite"]) for e in p["errori"] if e.get("chiave") == chiave]
    return trovati[:quanti]


def riassunto() -> dict:
    d = carica()
    partite = d["partite"]
    ultime = partite[-10:]
    return {
        "partite": list(reversed(partite[-30:])),
        "errori_ricorrenti": [{"chiave": k, "volte": n, "esempio": (esempi_di(k, 1) or [{}])[0]} for k, n in errori_ricorrenti(8)],
        "totale_partite": len(partite),
        "errori_per_partita_ultime_10": round(sum(len(p["errori"]) for p in ultime) / len(ultime), 1) if ultime else None,
        "errori_per_partita_prime_10": round(sum(len(p["errori"]) for p in partite[:10]) / min(10, len(partite)), 1) if partite else None,
        "carte_di_marco": Counter(d["carte_di_marco"]).most_common(12),
        "imparate": _imparate(),
    }


def _imparate() -> dict:
    from app.ai import esperienza
    return esperienza.imparate()
