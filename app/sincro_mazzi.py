"""Mazzi dal negozio al PC di casa (2026-11-07; dal 2026-12-25 invio automatico, Marco: «vorrei gli stessi mazzi»).

Negozio: a ogni mazzo salvato o eliminato e all'avvio del gioco `pubblica_dal_negozio` lancia in sottofondo
`tools/pubblica_mazzi.py` (resta anche l'operazione pianificata di Windows, il 1° del mese), che esporta la tabella `mazzi` in
mazzi.json con `esporta` e lo allega alla release fissa `TAG` dell'archivio privato del gioco (`aggiornamento.REPO`),
solo se qualcosa è cambiato. La release è una «pre-release» non «latest»: `aggiornamento.ultima_pubblicata` chiede
la latest e non deve mai trovare questa.

Casa: all'avvio del gioco installato (`avvio.main` → `all_avvio`, dopo `app.aggiornamento`) e dal pulsante
«Sincronizza mazzi adesso» della pagina Mazzi, `sincronizza` scarica mazzi.json se l'allegato è cambiato e se è stato
esportato dopo l'ultimo importato (ricordato in `FILE_STATO`), poi `importa`:
i mazzi di casa diventano gli stessi del negozio (Marco: «preferisco che siano uguali i giochi sempre»):
- un mazzo nuovo si crea, uno diverso si aggiorna, anche se era stato cambiato o eliminato a casa;
- un mazzo che al negozio non c'è si toglie, anche se era stato fatto a casa;
- quello che si toglie o si sostituisce ed era solo di casa finisce prima in `FILE_COPIE`: non si perde niente.
Stesso codice di accesso degli aggiornamenti; senza rete o con qualunque errore si gioca con i mazzi che ci sono."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from app import aggiornamento
from app.cards import mazzi
from app.config import DATI

TAG = "mazzi"
NOME_ALLEGATO = "mazzi.json"
FORMATO = 1
FILE_STATO = DATI / "sincro_mazzi.json"
FILE_COPIE = DATI / "mazzi_messi_da_parte.json"  # casa: i mazzi solo di casa tolti o sostituiti
FILE_NEGOZIO = DATI / "pubblica_mazzi.json"  # lo scrive tools/pubblica_mazzi.py: c'è solo sul PC che pubblica
FILE_REGISTRO = DATI / "pubblica_mazzi.log"
PUBBLICA = Path(__file__).resolve().parent.parent / "tools" / "pubblica_mazzi.py"
ATTESA_INVIO = 3.0  # secondi: più modifiche di fila fanno un invio solo
LUNGHEZZA_MASSIMA_NOME = 80  # come il PUT di /api/mazzi


_attesa: threading.Timer | None = None


def _lancia_pubblicazione() -> None:
    """In un processo a parte: il gioco non aspetta GitHub. Un errore finisce nel registro, si riprova al prossimo
    salvataggio o avvio."""
    ambiente = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        with open(FILE_REGISTRO, "ab") as registro:
            subprocess.Popen([sys.executable, str(PUBBLICA)], cwd=PUBBLICA.parent.parent, env=ambiente,
                             stdin=subprocess.DEVNULL, stdout=registro, stderr=subprocess.STDOUT,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as e:
        print(f"Mazzi non inviati al PC di casa ({e}).")


def pubblica_dal_negozio() -> bool:
    """Dopo ogni mazzo salvato o eliminato e all'avvio: tra `ATTESA_INVIO` secondi pubblica i mazzi per il PC di casa
    (lo script non carica niente se non è cambiato niente). Solo sul PC che ha già pubblicato: altrove non fa niente."""
    global _attesa
    if not FILE_NEGOZIO.exists() or not PUBBLICA.exists() or aggiornamento.installazione() is not None:
        return False
    if _attesa is not None:
        _attesa.cancel()
    _attesa = threading.Timer(ATTESA_INVIO, _lancia_pubblicazione)
    _attesa.daemon = True
    _attesa.start()
    return True


def _contenuto(m: dict) -> dict:
    return {"nome": m["nome"], "mazzo": m["mazzo"], "sideboard": m["sideboard"], "origine": m["origine"],
            "info": m["info"]}


def impronta_mazzo(m: dict) -> str:
    """Impronta di quello che conta di un mazzo (non la data): uguale se le liste sono uguali."""
    testo = json.dumps(_contenuto(m), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(testo.encode("utf-8")).hexdigest()


def mazzi_da_esportare(conn: sqlite3.Connection) -> list[dict]:
    righe = conn.execute("SELECT nome, mazzo, sideboard, origine, info, aggiornato FROM mazzi ORDER BY nome").fetchall()
    return [{"nome": r["nome"], "mazzo": json.loads(r["mazzo"]), "sideboard": json.loads(r["sideboard"]),
             "origine": r["origine"], "info": json.loads(r["info"]), "aggiornato": r["aggiornato"]} for r in righe]


def esporta(conn: sqlite3.Connection, adesso: datetime | None = None) -> dict:
    elenco = mazzi_da_esportare(conn)
    impronta = hashlib.sha256("".join(impronta_mazzo(m) for m in elenco).encode("utf-8")).hexdigest()
    esportato = (adesso or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"formato": FORMATO, "esportato": esportato, "impronta": impronta, "mazzi": elenco}


def _mazzo_valido(m) -> bool:
    if not isinstance(m, dict) or not isinstance(m.get("nome"), str) or not m["nome"].strip():
        return False
    if len(m["nome"]) > LUNGHEZZA_MASSIMA_NOME or "\t" in m["nome"] or "\n" in m["nome"]:
        return False
    liste_ok = all(isinstance(m.get(k), dict) and all(isinstance(n, str) and isinstance(c, int) and c > 0
                                                       for n, c in m[k].items()) for k in ("mazzo", "sideboard"))
    return liste_ok and isinstance(m.get("origine", ""), str) and isinstance(m.get("info", {}), dict)


def _locale(conn: sqlite3.Connection, nome: str) -> dict | None:
    r = conn.execute("SELECT mazzo, sideboard, origine, info FROM mazzi WHERE nome = ?", (nome,)).fetchone()
    return None if r is None else {"nome": nome, "mazzo": json.loads(r["mazzo"]),
                                   "sideboard": json.loads(r["sideboard"]), "origine": r["origine"],
                                   "info": json.loads(r["info"])}


def _metti_da_parte(voci: list[dict]) -> None:
    """Copia dei mazzi di casa che la sincronizzazione sta per togliere o sostituire."""
    try:
        copie = json.loads(FILE_COPIE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        copie = []
    adesso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    copie += [{**v, "messo_da_parte": adesso} for v in voci]
    FILE_COPIE.parent.mkdir(parents=True, exist_ok=True)
    FILE_COPIE.write_text(json.dumps(copie, ensure_ascii=False, indent=1), encoding="utf-8")


def importa(conn: sqlite3.Connection, dati: dict, stato: dict) -> dict:
    """Rende i mazzi di `conn` uguali a quelli di mazzi.json; in `stato["mazzi"]` le impronte importate.
    Ritorna i nomi divisi per esito."""
    if not isinstance(dati, dict) or dati.get("formato") != FORMATO or not isinstance(dati.get("mazzi"), list):
        raise ValueError("mazzi.json non è nel formato atteso")
    importati = stato.get("mazzi", {})
    esito = {"nuovi": [], "aggiornati": [], "uguali": [], "tolti": [], "scartati": []}
    nuovi_stati, da_salvare, di_casa = {}, [], []
    for m in dati["mazzi"]:
        if not _mazzo_valido(m):
            esito["scartati"].append(str(m.get("nome", "?")) if isinstance(m, dict) else "?")
            continue
        m = {**m, "origine": m.get("origine", ""), "info": m.get("info", {})}
        nome = m["nome"]
        nuovi_stati[nome] = impronta_mazzo(m)
        locale = _locale(conn, nome)
        if locale is not None and impronta_mazzo(locale) == nuovi_stati[nome]:
            esito["uguali"].append(nome)
            continue
        if locale is not None and impronta_mazzo(locale) != importati.get(nome):
            di_casa.append(locale)
        da_salvare.append(m)
        esito["nuovi" if locale is None else "aggiornati"].append(nome)
    if nuovi_stati:  # un file vuoto o rotto non deve svuotare la casa
        presenti = set(nuovi_stati) | set(esito["scartati"])
        for r in conn.execute("SELECT nome FROM mazzi ORDER BY nome").fetchall():
            if r["nome"] not in presenti:
                locale = _locale(conn, r["nome"])
                if impronta_mazzo(locale) != importati.get(r["nome"]):
                    di_casa.append(locale)
                esito["tolti"].append(r["nome"])
    if di_casa:
        _metti_da_parte(di_casa)  # prima di toccare i mazzi: se non riesce, non si cambia niente
    for m in da_salvare:
        mazzi.salva(conn, m["nome"], m["mazzo"], m["sideboard"], m["origine"], m["info"])
    for nome in esito["tolti"]:
        mazzi.elimina(conn, nome)
    stato["mazzi"], stato["specchio"] = nuovi_stati, True
    return esito


def leggi_stato(file: Path | None = None) -> dict:
    try:
        stato = json.loads((file or FILE_STATO).read_text(encoding="utf-8-sig"))
        return stato if isinstance(stato, dict) else {}
    except (OSError, ValueError):
        return {}


def scrivi_stato(stato: dict, file: Path | None = None) -> None:
    file = file or FILE_STATO
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(stato, ensure_ascii=False, indent=1), encoding="utf-8")


def allegato_pubblicato(token: str) -> dict | None:
    """{"url", "id", "aggiornato"} di mazzi.json nella release `TAG`; None se il negozio non li ha ancora pubblicati."""
    url = f"{aggiornamento.API}/repos/{aggiornamento.REPO}/releases/tags/{TAG}"
    try:
        with urllib.request.urlopen(aggiornamento._richiesta(url, token, "application/vnd.github+json"),
                                    timeout=8) as r:
            dati = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    for allegato in dati.get("assets", []):
        if allegato.get("name") == NOME_ALLEGATO:
            return {"url": allegato["url"], "id": allegato["id"], "aggiornato": allegato.get("updated_at")}
    return None


def scarica(url: str, token: str) -> dict:
    with urllib.request.urlopen(aggiornamento._richiesta(url, token, "application/octet-stream"), timeout=30) as r:
        return json.loads(r.read().decode("utf-8-sig"))


def sincronizza(conn: sqlite3.Connection, token: str, file_stato: Path | None = None) -> dict:
    """Scarica e importa mazzi.json se è più nuovo dell'ultimo importato. Ritorna {"esito": "fatto" | "niente" |
    "mancano", "esportato": ..., e per «fatto» le liste di `importa`}. Gli errori di rete passano al chiamante."""
    stato = leggi_stato(file_stato)
    allegato = allegato_pubblicato(token)
    if allegato is None:
        return {"esito": "mancano"}
    segno = {"id": allegato["id"], "aggiornato": allegato["aggiornato"]}
    completo = bool(stato.get("specchio"))  # False: importato quando la casa non era ancora una copia: si rilegge una volta
    if completo and stato.get("allegato") == segno:
        return {"esito": "niente", "esportato": stato.get("esportato")}
    dati = scarica(allegato["url"], token)
    esportato = dati.get("esportato") if isinstance(dati, dict) else None
    if not isinstance(esportato, str):
        raise ValueError("mazzi.json non dice quando è stato esportato")
    if stato.get("esportato") and (esportato < stato["esportato"] or completo and esportato == stato["esportato"]):
        stato["allegato"] = segno
        scrivi_stato(stato, file_stato)
        return {"esito": "niente", "esportato": stato["esportato"]}
    esito = importa(conn, dati, stato)
    stato.update(allegato=segno, esportato=esportato,
                 importato=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    scrivi_stato(stato, file_stato)
    return {"esito": "fatto", "esportato": esportato, **esito}


def _data(iso: str | None) -> str:
    try:
        return datetime.strptime(iso or "", "%Y-%m-%dT%H:%M:%SZ").strftime("%d/%m/%Y")
    except ValueError:
        return "?"


def riepilogo(r: dict) -> str:
    if r["esito"] == "mancano":
        return "Mazzi: il negozio non li ha ancora pubblicati."
    if r["esito"] == "niente":
        return f"Mazzi: niente di nuovo dal negozio (ultima esportazione del {_data(r.get('esportato'))})."
    n = lambda chiave: len(r[chiave])  # noqa: E731
    parti = [f"{n('nuovi')} {'nuovo' if n('nuovi') == 1 else 'nuovi'}",
             f"{n('aggiornati')} {'aggiornato' if n('aggiornati') == 1 else 'aggiornati'}"]
    if n("tolti"):
        parti.append(f"{n('tolti')} {'tolto' if n('tolti') == 1 else 'tolti'}")
    if n("scartati"):
        parti.append(f"{n('scartati')} illeggibili")
    testo = f"Mazzi sincronizzati: {', '.join(parti)} (esportati dal negozio il {_data(r.get('esportato'))})."
    if r["nuovi"] or r["aggiornati"]:
        testo += " " + ", ".join(r["nuovi"] + r["aggiornati"]) + "."
    if r["tolti"]:
        testo += " Tolti: " + ", ".join(r["tolti"]) + "."
    return testo


def all_avvio() -> None:
    """Dal gioco installato, prima di aprire il server. Non ferma mai l'avvio."""
    token = aggiornamento.codice_di_accesso()
    if token is None:
        return  # lo ha già detto app.aggiornamento
    from app.cards import database
    conn = database.connetti()
    try:
        print(riepilogo(sincronizza(conn, token)))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            print("Mazzi non sincronizzati: GitHub non accetta il codice di accesso.")
        else:
            print(f"Mazzi non sincronizzati: GitHub non risponde bene ({e.code}).")
    except (OSError, ValueError, KeyError, sqlite3.Error) as e:
        print(f"Non riesco a sincronizzare i mazzi ({e}): gioco con quelli che ci sono.")
    finally:
        conn.close()
