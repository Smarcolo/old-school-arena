"""Lo studio di una partita finita, in disparte (2027-01-01, Marco: «su iPad il gioco si incanta tra un match e l'altro»).

Nel browser Python gira nella pagina: finché studia, il tavolo è fermo. Qui lo studio (il ripasso del Maestro, che dà le
lezioni di app/memoria.py, e maestro.analizza_partita, che dà l'esperienza di ai/esperienza.py) è diviso in tre passi:

- `prepara` (nella pagina, subito): un file in DATI/studio con le posizioni da rivedere. Resta lì finché lo studio non è
  finito: se si chiude il gioco si riprende alla prossima apertura;
- `studia` (in un Web Worker, ipad/studio.js, con un suo Python): tutto il lavoro lungo. Non tocca i dati del gioco:
  ritorna solo quello che ha imparato;
- `applica` (nella pagina, subito): scrive il risultato in dojo.json e nei file della memoria.

Il PC non lo usa: lì ci sono già i thread e i processi (main._studia_da_sola, maestro.avvia)."""
from __future__ import annotations

import json
import pickle
import zlib

from app.config import DATI

CARTELLA = DATI / "studio"
MASSIMO_IN_ATTESA = 3  # partite da studiare che si tengono (le più recenti)
TEMPO_RIPASSO = 240.0  # secondi, nel Worker: non li aspetta nessuno
TEMPO_ANALISI = 120.0


def prepara(nome: str, voci: list[dict], decisioni: list, info: dict) -> str | None:
    """Il file della partita da studiare. `voci`: diario del Maestro (main.diario); `decisioni`: main.decisioni_dojo."""
    voci = [{k: v.get(k) for k in ("partita", "testo", "turno", "eventi", "stato", "viste", "esito", "dettagli")}
            for v in voci if v["esito"] is None]
    if not voci and not decisioni:
        return None
    CARTELLA.mkdir(parents=True, exist_ok=True)
    percorso = CARTELLA / f"{nome}.studio"
    percorso.write_bytes(zlib.compress(pickle.dumps({"voci": voci, "decisioni": decisioni, "info": info}), 1))
    for vecchio in sorted(CARTELLA.glob("*.studio"), key=lambda p: p.stat().st_mtime)[:-MASSIMO_IN_ATTESA]:
        vecchio.unlink()
    return percorso.name


def in_attesa() -> list[str]:
    """Le partite ancora da studiare, dalla più vecchia."""
    return [p.name for p in sorted(CARTELLA.glob("*.studio"), key=lambda p: p.stat().st_mtime)] if CARTELLA.exists() else []


def togli(nome: str) -> None:
    (CARTELLA / nome).unlink(missing_ok=True)


def studia(dati: bytes, umano: str, ai: str) -> str:
    """Il lavoro lungo, nel Worker. Ritorna JSON: le righe da aggiungere alla memoria, l'esperienza, l'analisi."""
    from app import maestro, memoria
    from app.ai import esperienza
    from app.ai import maestro as miyagi
    lavoro = pickle.loads(zlib.decompress(dati))
    righe: dict[str, list[dict]] = {"lezioni": [], "errori": []}
    imparato: list[list] = []
    registra, applica_esperienza = memoria.registra, esperienza.applica
    nomi = {memoria.FILE_LEZIONI: "lezioni", memoria.FILE_ERRORI: "errori"}
    memoria.registra = lambda riga, percorso=None: righe[nomi[percorso]].append(riga) if percorso in nomi else None
    esperienza.applica = lambda coppie: imparato.extend([k, d] for k, d in coppie)
    try:
        maestro.rivedi(lavoro["voci"], umano, ai, TEMPO_RIPASSO)
        analisi = None
        if lavoro["decisioni"]:
            voci = [(pickle.loads(p), testo) for p, testo in lavoro["decisioni"]]
            analisi = miyagi.analizza_partita(voci, umano, TEMPO_ANALISI, impara=True)
    finally:
        memoria.registra, esperienza.applica = registra, applica_esperienza
    return json.dumps({"righe": righe, "esperienza": imparato, "analisi": analisi, "info": lavoro["info"]},
                      ensure_ascii=False)


def applica(nome: str, risultato: str) -> None:
    """Scrive quello che il Worker ha imparato. Il file della partita si toglie prima: mai contata due volte."""
    from app import dojo, memoria
    from app.ai import esperienza
    if not (CARTELLA / nome).exists():
        return
    togli(nome)
    r = json.loads(risultato)
    for riga in r["righe"]["lezioni"]:
        memoria.registra(riga, memoria.FILE_LEZIONI)
    for riga in r["righe"]["errori"]:
        memoria.registra(riga, memoria.FILE_ERRORI)
    esperienza.applica([(k, d) for k, d in r["esperienza"]])
    if r["analisi"]:
        dojo.salva_analisi(r["analisi"], r["info"])
