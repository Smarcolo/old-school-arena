"""Memoria delle partite: il gioco impara dalle partite giocate.

2026-12-05, Marco: «che studi le partite e impari dalle partite che giochiamo come vincere».
Ogni partita finita si aggiunge a data/memoria_partite.jsonl (una riga per partita, solo aggiunte: niente si
cancella). Per ciascuno dei due giocatori la riga dice le carte che ha giocato in quella partita, che tipo di mazzo
aveva davanti (Aggro, Controllo, Midrange: lo stesso riconoscimento del consiglio di sideboard) e se ha vinto.

Da queste righe `correzione` dice quanto una carta ha fatto vincere contro un tipo di mazzo: per ogni partita in cui
qualcuno l'ha giocata conta la vittoria o la sconfitta rispetto a quante partite vince di solito quel giocatore
contro quel tipo di mazzo (chi vince sempre non fa sembrare buone tutte le sue carte). Il consiglio di sideboard,
il tuo e quello che usa l'avversaria tra una partita e l'altra (`ai/consigli.valuta`), aggiunge questa correzione:
le carte che nelle vostre partite vincono contro quel tipo di mazzo salgono, quelle che perdono scendono. Pesa poco
finché ci sono poche partite (servono almeno MIN_PARTITE partite con la carta) e mai più di MAX_CORREZIONE.

Le partite dei salvataggi vecchi si importano una volta con `importa_storico` (peso dimezzato: lì le carte viste
sono quelle di tutto l'incontro, non della singola partita)."""
from __future__ import annotations

import json
import logging
import pickle
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from app.config import DATI, DB_SALVATAGGI

FILE_MEMORIA = DATI / "memoria_partite.jsonl"
MIN_PARTITE = 3  # sotto questo numero di partite giocate con la carta, nessuna correzione
PRIORI = 4  # partite «immaginarie» nella media: con poche partite la correzione resta piccola
MAX_CORREZIONE = 1.5  # al massimo quanto mezza volta e mezza la soglia di uno scambio di sideboard
SCALA = 6.0  # +25% di vittorie rispetto al solito = +1.5
PESO_STORICO = 0.5
TERRE_BASE = {"Plains", "Island", "Swamp", "Mountain", "Forest"}  # sempre in campo: non dicono niente

log = logging.getLogger(__name__)
_cache: dict = {"chiave": None, "stat": None}


# --- Scrittura ---------------------------------------------------------------------------------------------------

def _carte_giocate(partita, nome: str) -> Counter:
    from app.engine.zone import Zona
    g = partita.giocatore(nome)
    giocate = Counter()
    for zona in (Zona.CAMPO, Zona.CIMITERO, Zona.RIMOSSE):
        giocate.update(c.nome for c in g[zona] if c.proprietario in ("", nome) and not c.pedina)
    return giocate


def _info_da_partita(partita) -> dict:
    info = {}
    for g in partita.giocatori:
        for carte in g.zone.values():
            for c in carte:
                info.setdefault(c.nome, c)
    return info


def tipo_di_mazzo(carte: Counter, info: dict) -> str:
    from app.ai.consigli import leggi_avversaria
    return leggi_avversaria(carte, info).tipo or "?"


def riga_partita(partita, numero: int = 1, mazzi: dict | None = None, info: dict | None = None,
                 giocate: dict | None = None, storico: bool = False) -> dict | None:
    """La riga di memoria di una partita finita (None se non è finita o è pari)."""
    from app.engine.stato import PAREGGIO
    if not partita or not partita.vincitore or partita.vincitore == PAREGGIO:
        return None
    info = info or _info_da_partita(partita)
    nomi = [g.nome for g in partita.giocatori]
    giocate = giocate or {n: _carte_giocate(partita, n) for n in nomi}
    giocatori = {}
    for n in nomi:
        avv = next(x for x in nomi if x != n)
        giocatori[n] = {"carte": dict(giocate[n]), "contro": tipo_di_mazzo(Counter(giocate[avv]), info),
                        "mazzo": (mazzi or {}).get(n, ""), "vince": partita.vincitore == n}
    return {"quando": datetime.now().isoformat(timespec="seconds"), "partita": numero, "turni": partita.turno,
            "storico": storico, "giocatori": giocatori}


def registra(riga: dict | None, percorso: Path | None = None) -> None:
    if not riga:
        return
    percorso = Path(percorso or FILE_MEMORIA)
    try:
        percorso.parent.mkdir(parents=True, exist_ok=True)
        with open(percorso, "a", encoding="utf-8") as f:
            f.write(json.dumps(riga, ensure_ascii=False) + "\n")
    except OSError:  # la memoria è un aiuto: se non si scrive, la partita va avanti lo stesso
        log.exception("memoria delle partite: impossibile scrivere %s", percorso)


def registra_partita(inc) -> None:
    """Da chiamare quando una partita dell'incontro è appena finita (Incontro.registra_esito)."""
    try:
        mazzi = {g: (inc.avversaria if g != inc.giocatori[0] else "") for g in inc.giocatori}
        registra(riga_partita(inc.partita, inc.numero, mazzi))
    except Exception:  # la memoria è un aiuto: un suo errore non deve mai fermare la partita
        log.exception("memoria delle partite: partita non registrata")


# --- Lettura e apprendimento -------------------------------------------------------------------------------------

def leggi(percorso: Path | None = None) -> list[dict]:
    percorso = Path(percorso or FILE_MEMORIA)
    if not percorso.exists():
        return []
    righe = []
    with open(percorso, encoding="utf-8") as f:
        for linea in f:
            try:
                righe.append(json.loads(linea))
            except json.JSONDecodeError:
                continue
    return righe


def statistiche(righe: list[dict]) -> dict:
    """{(carta, tipo avversario): [partite pesate, scarto pesato dalla media]} e le medie per giocatore e tipo."""
    medie: dict = defaultdict(lambda: [0.0, 0.0])  # (giocatore, tipo) -> [partite, vinte]
    for r in righe:
        peso = PESO_STORICO if r.get("storico") else 1.0
        for nome, g in r["giocatori"].items():
            m = medie[(nome, g["contro"])]
            m[0] += peso
            m[1] += peso * g["vince"]
    carte: dict = defaultdict(lambda: [0.0, 0.0, 0.0])  # (carta, tipo) -> [partite, vinte, scarto]
    for r in righe:
        peso = PESO_STORICO if r.get("storico") else 1.0
        for nome, g in r["giocatori"].items():
            p, v = medie[(nome, g["contro"])]
            atteso = (v + 1) / (p + 2)
            for carta in g["carte"]:
                if carta in TERRE_BASE:
                    continue
                c = carte[(carta, g["contro"])]
                c[0] += peso
                c[1] += peso * g["vince"]
                c[2] += peso * (g["vince"] - atteso)
    return {"carte": dict(carte), "medie": dict(medie), "partite": len(righe)}


def _stat(percorso: Path | None = None) -> dict:
    percorso = Path(percorso or FILE_MEMORIA)
    try:
        chiave = (str(percorso), percorso.stat().st_mtime_ns, percorso.stat().st_size)
    except OSError:
        return {"carte": {}, "medie": {}, "partite": 0}
    if _cache["chiave"] != chiave:
        _cache["chiave"], _cache["stat"] = chiave, statistiche(leggi(percorso))
    return _cache["stat"]


def correzione(carta: str, contro: str, percorso: Path | None = None) -> tuple[float, str]:
    """Quanto alzare (o abbassare) il valore di `carta` contro un mazzo di tipo `contro`, e perché."""
    if not contro:
        return 0.0, ""
    dati = _stat(percorso)["carte"].get((carta, contro))
    if not dati or dati[0] < MIN_PARTITE:
        return 0.0, ""
    partite, vinte, scarto = dati
    delta = max(-MAX_CORREZIONE, min(MAX_CORREZIONE, SCALA * scarto / (partite + PRIORI)))
    if abs(delta) < 0.2:
        return 0.0, ""
    n, v = round(partite), round(vinte)
    if delta > 0:
        return delta, f"nelle vostre partite contro {contro} chi la gioca vince spesso ({v} su {n})"
    return delta, f"nelle vostre partite contro {contro} chi la gioca perde spesso (vinte {v} su {n})"


def riepilogo(percorso: Path | None = None, quante: int = 5) -> dict:
    """Cosa ha imparato: per ogni tipo di mazzo le carte che fanno vincere di più e di meno."""
    st = _stat(percorso)
    per_tipo: dict = defaultdict(list)
    for (carta, tipo), (p, v, s) in st["carte"].items():
        if p >= MIN_PARTITE:
            per_tipo[tipo].append((SCALA * s / (p + PRIORI), carta, round(p), round(v)))
    out = {}
    for tipo, lista in per_tipo.items():
        lista.sort(reverse=True)
        out[tipo] = {"migliori": [{"carta": c, "partite": p, "vinte": v} for d, c, p, v in lista[:quante] if d > 0],
                     "peggiori": [{"carta": c, "partite": p, "vinte": v} for d, c, p, v in lista[::-1][:quante] if d < 0]}
    return {"partite": st["partite"], "per_tipo": out}


# --- Storico --------------------------------------------------------------------------------------------------------

def importa_storico(db_salvataggi: Path | None = None, percorso: Path | None = None, conn_carte=None) -> int:
    """Una volta sola: aggiunge alla memoria le partite finite degli incontri salvati. Ritorna quante."""
    percorso = Path(percorso or FILE_MEMORIA)
    if any(r.get("storico") for r in leggi(percorso)):
        return 0
    from app.cards import database
    conn_carte = conn_carte or database.connetti()
    db = sqlite3.connect(f"file:{db_salvataggi or DB_SALVATAGGI}?mode=ro", uri=True)
    aggiunte = 0
    for tipo, dati in db.execute("SELECT tipo, dati FROM salvataggi"):
        try:
            oggetto = pickle.loads(dati)
        except Exception:
            continue
        incontri = [oggetto] if tipo == "incontro" else list(getattr(oggetto, "incontri", {}).values()) \
            if isinstance(getattr(oggetto, "incontri", None), dict) else list(getattr(oggetto, "incontri", []) or [])
        for inc in incontri:
            if not getattr(inc, "esiti", None) or not getattr(inc, "partita", None):
                continue
            info = _info_da_partita(inc.partita)
            for nome in {n for v in inc.viste.values() for n in v} - set(info):
                if c := database.cerca(conn_carte, nome):
                    info[nome] = c
            mazzi = {g: (inc.avversaria if g != inc.giocatori[0] else "") for g in inc.giocatori}
            for numero, vincitore in enumerate(inc.esiti, 1):
                finta = type("P", (), {"vincitore": vincitore, "turno": 0, "giocatori": inc.partita.giocatori})()
                riga = riga_partita(finta, numero, mazzi, info, {g: inc.viste[g] for g in inc.giocatori}, True)
                if riga:
                    registra(riga, percorso)
                    aggiunte += 1
    return aggiunte


# --- Lezioni dalle mosse: gli errori dell'avversaria esperta e quelli dell'umano ------------------------------------
# 2026-12-05, Marco: «fai in modo che il gioco impari dai suoi errori e migliori sempre, e che anche il dojo migliori,
# vedendo le giocate e gli errori e analizzando le giocate alternative che si potevano fare».
# Ogni volta che l'allenatore rivede una mossa (durante la partita o nel ripasso del Maestro) prova anche tutte le
# alternative. Se trova una mossa migliore di quella che avrebbe fatto l'avversaria esperta, è un errore delle sue
# regole: si scrive in data/memoria_lezioni.jsonl. Quando lo stesso errore (stessa fase, stessa mossa sbagliata, stessa
# mossa migliore) torna abbastanza volte, l'avversaria nella partita vera fa la mossa migliore al posto della sua
# (app/ai/lezioni.py). Gli errori dell'umano trovati dal Maestro vanno in data/memoria_errori.jsonl: il Dojo mostra
# quelli che ripeti di più, con il kata da rileggere.

FILE_LEZIONI = DATI / "memoria_lezioni.jsonl"
FILE_ERRORI = DATI / "memoria_errori.jsonl"
LEZIONE_VOLTE = 2  # quante volte deve tornare lo stesso errore prima che l'avversaria cambi mossa
LEZIONE_MARGINE = 0.06  # di quanto (in media, 0-1) la mossa migliore deve battere quella dell'esperta
LEZIONE_COERENZA = 0.6  # la mossa migliore dev'essere la stessa in almeno questa quota delle volte
TIPI_IMPARABILI = {"lancia", "attiva", "terra", "attacca", "blocca", "passa"}
_cache_lezioni: dict = {"chiave": None, "lezioni": None}


def firma(mossa) -> list:
    """La mossa per nome, senza id: si riconosce in un'altra partita («lancia Lightning Bolt su Serra Angel»)."""
    if mossa is None:
        return []
    if mossa.tipo in ("attacca", "infondo"):
        return [mossa.tipo, sorted(c.nome for c in mossa.carte)]
    if mossa.tipo == "blocca":
        return [mossa.tipo, sorted(f"{b.nome}>{a.nome}" for b, a in mossa.blocchi)]
    if mossa.carta is not None:
        return [mossa.tipo, mossa.carta.nome, sorted(mossa.nomi_bersagli), mossa.x]
    return [mossa.tipo]


def registra_lezione(partita, giocatore: str, esperta, meglio, margine: float) -> None:
    """Un errore delle regole dell'esperta trovato provando le alternative."""
    try:
        registra({"quando": datetime.now().isoformat(timespec="seconds"), "turno": partita.turno,
                  "fase": partita.fase.value, "eventi": len(partita.registro.eventi), "giocatore": giocatore,
                  "esperta": firma(esperta), "meglio": firma(meglio), "margine": round(margine, 3),
                  "descr_esperta": esperta.descrizione(), "descr_meglio": meglio.descrizione()}, FILE_LEZIONI)
    except Exception:  # noqa: BLE001
        log.exception("memoria: lezione non registrata")


def _chiave(r: dict) -> str:
    return json.dumps([r["fase"], r["esperta"]], ensure_ascii=False)


def lezioni_attive(percorso: Path | None = None) -> dict:
    """{chiave (fase + mossa dell'esperta): {"meglio": firma, "volte": n, "margine": media, "descr...": ...}}:
    gli errori dell'esperta visti abbastanza volte, sempre con la stessa mossa migliore."""
    percorso = Path(percorso or FILE_LEZIONI)
    try:
        chiave_cache = (str(percorso), percorso.stat().st_mtime_ns, percorso.stat().st_size)
    except OSError:
        return {}
    if _cache_lezioni["chiave"] == chiave_cache:
        return _cache_lezioni["lezioni"]
    gruppi: dict = defaultdict(list)
    viste = set()
    for r in leggi(percorso):
        posizione = (r.get("quando", "")[:10], r.get("turno"), r.get("eventi"), r.get("giocatore"), _chiave(r))
        if posizione in viste:  # la stessa posizione rivista due volte (fermata e poi ripasso) conta una volta
            continue
        viste.add(posizione)
        if r["esperta"] and r["esperta"][0] in TIPI_IMPARABILI and r["meglio"] and r["meglio"][0] in TIPI_IMPARABILI:
            gruppi[_chiave(r)].append(r)
    lezioni = {}
    for chiave, righe in gruppi.items():
        conta = Counter(json.dumps(r["meglio"], ensure_ascii=False) for r in righe)
        meglio, volte = conta.most_common(1)[0]
        margine = sum(r["margine"] for r in righe if json.dumps(r["meglio"], ensure_ascii=False) == meglio) / volte
        if volte >= LEZIONE_VOLTE and volte / len(righe) >= LEZIONE_COERENZA and margine >= LEZIONE_MARGINE:
            esempio = next(r for r in righe if json.dumps(r["meglio"], ensure_ascii=False) == meglio)
            lezioni[chiave] = {"meglio": json.loads(meglio), "volte": volte, "margine": round(margine, 3),
                               "fase": esempio["fase"], "descr_esperta": esempio["descr_esperta"],
                               "descr_meglio": esempio["descr_meglio"]}
    _cache_lezioni["chiave"], _cache_lezioni["lezioni"] = chiave_cache, lezioni
    return lezioni


def lezione_per(fase: str, esperta) -> dict | None:
    return lezioni_attive().get(json.dumps([fase, firma(esperta)], ensure_ascii=False))


def registra_errore(giudizio: dict, partita=None) -> None:
    """Un errore dell'umano trovato dall'allenatore o dal Maestro (per il Dojo)."""
    if not giudizio or giudizio.get("tipo") != "errore":
        return
    registra({"quando": datetime.now().isoformat(timespec="seconds"), "kata": giudizio.get("kata"),
              "titolo": giudizio.get("titolo_kata", ""), "tua": giudizio.get("tua", ""),
              "consiglio": giudizio.get("consiglio", ""), "perche": (giudizio.get("perche") or [""])[0],
              "grave": giudizio.get("grave", False), "turno": giudizio.get("turno")}, FILE_ERRORI)


def riepilogo_errori(quanti: int = 5) -> dict:
    """Per il Dojo: i kata che ripeti di più (con un esempio recente) e cosa ha imparato l'avversaria."""
    errori = leggi(FILE_ERRORI)
    conta = Counter(e["kata"] for e in errori if e.get("kata"))
    ricorrenti = []
    for kata, n in conta.most_common(quanti):
        ultimo = next(e for e in reversed(errori) if e.get("kata") == kata)
        ricorrenti.append({"kata": kata, "titolo": ultimo["titolo"], "volte": n, "esempio": {
            "tua": ultimo["tua"], "consiglio": ultimo["consiglio"], "perche": ultimo["perche"]}})
    lezioni = sorted(lezioni_attive().values(), key=lambda l: -l["volte"])
    return {"errori": len(errori), "ricorrenti": ricorrenti, "lezioni_avversaria": [
        {"invece_di": l["descr_esperta"], "fa": l["descr_meglio"], "volte": l["volte"]} for l in lezioni[:quanti]],
        "quante_lezioni": len(lezioni)}
