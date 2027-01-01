"""L'esperienza comune del Maestro Miyagi e dell'avversaria: una sola mente che impara dalle partite con Marco.

Come impara: a fine partita il Dojo rigioca ogni decisione di Marco con tutte le alternative (maestro.analizza_partita).
Per ogni alternativa si sa quanto ha reso rispetto alla media delle altre in quel momento. Quel numero si somma a una
«chiave» che descrive la mossa in modo che valga anche in altre partite e per l'altro giocatore:
«gioca Wrath of God», «usa Atog», «attacca con Serra Angel», «blocca con Hypnotic Specter», «non attaccare»,
«non bloccare», «passa», «terra Strip Mine».

Come lo usa:
- l'avversaria, quando confronta le sue alternative (previsione.migliore), aggiunge a ciascuna quello che l'esperienza
  dice di quella mossa (`spinta`), pesato da quante volte l'ha vista: nei casi incerti sceglie come le ha insegnato
  l'esperienza; quando le prove dicono chiaramente altro, vincono le prove;
- il Maestro fa lo stesso nell'ordinare i consigli e dice cosa ha imparato (`nota`).

I numeri stanno in data/dojo.json (chiave «esperienza»: nome -> [volte, media in punti su 100]).
"""
from app.engine.stato import Partita
from app.engine.zone import Zona

PESO = 0.5  # quanto conta l'esperienza rispetto alle prove (su -1..+1: 0.5 × media/50 × fiducia)
MASSIMO = 0.15  # spinta massima: non deve mai coprire una differenza chiara nelle prove
FIDUCIA = 5  # con n esperienze la fiducia è n / (n + FIDUCIA)
MINIMO_PER_DIRLO = 3  # il Maestro ne parla da 3 esperienze in su


def _nome(partita: Partita, id_carta: str) -> str | None:
    t = partita.trova_in_campo(id_carta)
    if t:
        return t[1].nome
    for g in partita.giocatori:
        for c in g[Zona.MANO]:
            if c.id == id_carta:
                return c.nome
    return None


def chiavi(partita: Partita, nome: str, opzione, contesto: str | None = None) -> list[str]:
    """Le chiavi di una mossa. Capisce le opzioni del Maestro («attacca», «blocca», «terra», «lancia», «attiva»,
    «passa») e quelle della previsione dell'avversaria (contesto «attacco»: tupla di id; «blocco»: coppie di id)."""
    if contesto == "attacco":
        opzione = ("attacca", opzione)
    elif contesto == "blocco":
        opzione = ("blocca", opzione)
    if not isinstance(opzione, tuple) or not opzione:
        return []
    tipo = opzione[0]
    if tipo == "attacca":
        ids = opzione[1]
        return [f"attacca con {n}" for i in ids if (n := _nome(partita, i))] if ids else ["non attaccare"]
    if tipo == "blocca":
        coppie = opzione[1]
        return [f"blocca con {n}" for b, _ in coppie if (n := _nome(partita, b))] if coppie else ["non bloccare"]
    if tipo == "passa":
        return ["passa"]
    if tipo in ("lancia", "attiva", "terra") and len(opzione) > 1:
        n = _nome(partita, opzione[1])
        verbo = {"lancia": "gioca", "attiva": "usa", "terra": "terra"}[tipo]
        if not n:
            return []
        bersagli = opzione[2] if tipo == "lancia" and len(opzione) > 2 else opzione[3] if tipo == "attiva" and len(opzione) > 3 else ()
        dove = _dove(partita, nome, bersagli[0]) if bersagli else ""
        return [f"{verbo} {n}{dove}"]
    return []


def _dove(partita: Partita, nome: str, rif: str) -> str:
    """Il tipo di bersaglio, non la carta precisa: Bolt in faccia e Bolt su una creatura sono mosse diverse."""
    if rif.startswith("giocatore:"):
        return " su di sé" if rif.split(":", 1)[1] == nome else " sull'avversario"
    if rif.startswith("pila:"):
        return " su una magia"
    if rif.startswith("carta:"):
        t = partita.trova_in_campo(rif.split(":", 1)[1])
        if t:
            chi, c = t
            tipo = ("creatura" if c.is_creatura else "terra" if c.is_terra else "artefatto" if "Artifact" in c.tipo_attuale
                    else "incantesimo" if "Enchantment" in c.tipo_attuale else "permanente")
            femminile = tipo in ("creatura", "terra")
            if chi.nome == nome:
                return f" {'sulla tua' if femminile else 'sul tuo'} {tipo}"
            return f" su {'una' if femminile else 'un'} {tipo} {'avversaria' if femminile else 'avversario'}"
    return ""


def _dati() -> dict:
    from app import dojo
    return dojo.carica().setdefault("esperienza", {})


def impara(partita: Partita, nome: str, opzioni: list, punteggi: dict[int, float]) -> None:
    """Una decisione rigiocata: punteggi (su 100) per indice di opzione. Ogni chiave prende la differenza dalla media."""
    validi = {i: v for i, v in punteggi.items() if i < len(opzioni)}
    if len(validi) < 2:
        return
    media = sum(validi.values()) / len(validi)
    applica([(k, v - media) for i, v in validi.items() for k in sorted(set(chiavi(partita, nome, opzioni[i])))])


def applica(coppie: list[tuple[str, float]]) -> None:
    """Somma all'esperienza le coppie (chiave, punti rispetto alla media). Nel browser le calcola un Worker (app/studio.py)."""
    from app import dojo
    with dojo.blocco:
        dati = _dati()
        for k, differenza in coppie:
            n, m = dati.get(k, [0, 0.0])
            n = min(n + 1, 200)  # media mobile: le partite recenti contano un po' di più
            dati[k] = [n, round(m + (differenza - m) / n, 2)]


def valore(k: str) -> tuple[int, float]:
    n, m = _dati().get(k, [0, 0.0])
    return n, m


def spinta(partita: Partita, nome: str, opzione, contesto: str | None = None) -> float:
    """Quanto l'esperienza sposta il giudizio su una mossa, su -1..+1 (la scala di previsione.valuta)."""
    try:
        ks = chiavi(partita, nome, opzione, contesto)
        if not ks:
            return 0.0
        totale = 0.0
        for k in ks:
            n, m = valore(k)
            totale += PESO * (m / 50) * n / (n + FIDUCIA)
        return max(-MASSIMO, min(MASSIMO, totale / len(ks)))
    except Exception:  # l'esperienza aiuta, non deve mai fermare la partita
        return 0.0


def nota(partita: Partita, nome: str, opzione) -> str:
    """Quello che il Maestro dice di aver imparato su questa mossa nelle partite con Marco."""
    try:
        parti = []
        for k in chiavi(partita, nome, opzione):
            n, m = valore(k)
            if n >= MINIMO_PER_DIRLO and abs(m) >= 2:
                parti.append(f"«{k}» {'ha reso' if m > 0 else 'ha perso'} {abs(round(m))} punti in media ({n} volte)")
        return ("🧠 Dalle nostre partite: " + "; ".join(parti) + ".") if parti else ""
    except Exception:
        return ""


def imparate(quante: int = 8) -> dict:
    """Le lezioni più sicure (per il Dojo): le mosse che rendono di più e quelle che rendono di meno."""
    voci = [(k, n, m) for k, (n, m) in list(_dati().items()) if n >= MINIMO_PER_DIRLO]
    peso = lambda v: v[2] * v[1] / (v[1] + FIDUCIA)
    buone = sorted((v for v in voci if v[2] > 0), key=peso, reverse=True)[:quante]
    cattive = sorted((v for v in voci if v[2] < 0), key=peso)[:quante]
    forma = lambda v: {"mossa": v[0], "volte": v[1], "punti": round(v[2], 1)}
    return {"buone": [forma(v) for v in buone], "cattive": [forma(v) for v in cattive], "totale": len(_dati())}
