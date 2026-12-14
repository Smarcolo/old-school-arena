"""Mazzi dalla top 8 degli ultimi tornei Old School su TCDecks (https://www.tcdecks.net).

Pagine usate: l'elenco dei tornei del formato (format.php?format=Old+School), la pagina del torneo
(deck.php?id=<torneo>) e quella del singolo mazzo (deck.php?id=<torneo>&iddeck=<mazzo>).
Il parser non dipende dai dettagli dell'HTML: cerca i link e, nel testo della pagina del mazzo, le righe
«4 Nome carta», con il cambio a sideboard dopo la parola «Sideboard». Le richieste sono poche e distanziate.

Uso: python -m app.cards.tcdecks   (oppure il pulsante nell'editor dei mazzi): importa gli ultimi 5 tornei.
     python -m app.cards.tcdecks --se-scaduto   solo se l'ultimo import è di 15 giorni fa o più (lo fa anche
     app.avvio a ogni avvio del gioco). I tornei già salvati per intero non si riscaricano.

Dal 2026-10-26 TCDecks rifiuta (403 «Faltan cabeceras esenciales») le richieste senza le intestazioni che manda ogni
browser. Il 2026-10-28 Marco ha deciso di mandarle (Accept, Accept-Language), tenendo il nostro User-Agent
riconoscibile: niente finto browser, poche richieste, una pausa tra l'una e l'altra.
Con le intestazioni le pagine dei tornei rispondono 200 ma con una verifica «Verificando que no eres un bot»
(JavaScript che imposta un cookie e ricarica): NON si aggira. La si riconosce (`VerificaAntiBot`) e lo si dice.
"""
import html as html_lib
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date, timedelta

import httpx

from app.cards import mazzi
from app.config import DATI

BASE = "https://www.tcdecks.net/"
FORMATO = BASE + "format.php?format=Old+School"
HEADERS = {"User-Agent": "OldSchoolArena/0.1 (uso personale)",
           "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
           "Accept-Language": "it-IT,it;q=0.9,en;q=0.8"}
ORIGINE = "tcdecks"
ULTIMI = 5  # tornei da importare
OGNI_GIORNI = 15  # import automatico all'avvio se l'ultimo è più vecchio
PAUSA = 2.0  # secondi tra una richiesta e l'altra


@dataclass
class Torneo:
    id: str
    nome: str


@dataclass
class VoceMazzo:
    iddeck: str
    nome: str
    posizione: int
    giocatore: str = ""


@dataclass
class Resoconto:
    salvati: list[str] = field(default_factory=list)
    errori: list[str] = field(default_factory=list)
    gia_salvati: list[str] = field(default_factory=list)  # tornei con la top 8 già completa: non riscaricati
    carte_sconosciute: set[str] = field(default_factory=set)


class VerificaAntiBot(Exception):
    """TCDecks ha risposto con la pagina «Verificando que no eres un bot» al posto di quella chiesta."""


SEGNI_VERIFICA = ("no eres un bot", "Verificación en curso")


def _leggi(get, url: str, pausa: float) -> str:
    risposta = get(url, headers=HEADERS, timeout=30, follow_redirects=True)
    risposta.raise_for_status()
    time.sleep(pausa)
    if any(segno in risposta.text for segno in SEGNI_VERIFICA):
        raise VerificaAntiBot(url)
    return risposta.text


def _motivo(e: Exception) -> str:
    """L'errore in breve: con 403 o con la verifica anti-bot TCDecks rifiuta lo scarico automatico (non si aggira)."""
    if isinstance(e, VerificaAntiBot):
        return "TCDecks chiede una verifica «non sei un bot» che solo un browser vero supera"
    if isinstance(e, getattr(httpx, "HTTPStatusError", ())):  # nel browser httpx è finto (app/browser.py)
        if e.response.status_code == 403:
            return "TCDecks rifiuta lo scarico automatico delle pagine (errore 403)"
        return f"TCDecks ha risposto con l'errore {e.response.status_code}"
    return str(e)


def _testo(frammento: str) -> str:
    return " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", frammento)).split())


def tornei_recenti(pagina: str) -> list[Torneo]:
    """Link ai tornei nell'ordine della pagina (TCDecks li elenca dal più recente)."""
    visti, tornei = set(), []
    for m in re.finditer(r'href="(?:https?://www\.tcdecks\.net/)?deck\.php\?id=(\d+)"[^>]*>(.*?)</a>', pagina, re.S | re.I):
        if m.group(1) not in visti and (nome := _testo(m.group(2))):
            visti.add(m.group(1))
            tornei.append(Torneo(m.group(1), nome))
    return tornei


def ultimi_tornei(quanti: int = 5, get=httpx.get) -> list[Torneo]:
    """Gli ultimi `quanti` tornei Old School su TCDecks con il nome completo (solo la pagina del formato), per
    sceglierli dentro il gioco. Solleva l'eccezione se la pagina non si legge."""
    return tornei_recenti(_leggi(get, FORMATO, 0))[:quanti]


def mazzi_del_torneo(pagina: str, id_torneo: str, quanti: int = 8) -> list[VoceMazzo]:
    """I primi `quanti` mazzi in classifica. Se la riga ha un numero di posizione lo usa, altrimenti l'ordine."""
    voci = []
    righe = re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I) or [pagina]
    for riga in righe:
        for m in re.finditer(rf'href="[^"]*deck\.php\?id={id_torneo}&(?:amp;)?iddeck=(\d+)"[^>]*>(.*?)</a>', riga, re.S | re.I):
            if any(v.iddeck == m.group(1) for v in voci):
                continue
            celle = [_testo(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", riga, re.S | re.I)]
            numeri = [int(n.group(1)) for c in celle if (n := re.match(r"^(\d{1,3})(?:st|nd|rd|th|°|º)?$", c))]
            altre = [c for c in celle if c and c != _testo(m.group(2)) and not re.match(r"^\d", c)]
            voci.append(VoceMazzo(m.group(1), _testo(m.group(2)) or f"Mazzo {m.group(1)}",
                                  numeri[0] if numeri else len(voci) + 1, altre[0] if altre else ""))
    voci.sort(key=lambda v: v.posizione)
    if len({v.posizione for v in voci}) != len(voci):  # pari merito (5-8, 5-8...): posti in ordine di tabella
        for i, v in enumerate(voci, 1):
            v.posizione = i
    return voci[:quanti]


def _righe_carte(frammento: str) -> list[str]:
    testo = re.sub(r"<(?:br|/h\d)[^>]*>", "\n", frammento, flags=re.I)
    return [" ".join(r.split()) for r in html_lib.unescape(re.sub(r"<[^>]+>", " ", testo)).splitlines() if r.strip()]


def _lista_da_tabella(pagina: str) -> tuple[dict[str, int], dict[str, int]] | None:
    """Pagina vera di TCDecks (table_deck): il mazzo è in colonne divise per tipo («Creatures [17]», «Land [24]»),
    la sideboard è la colonna senza sezioni. L'intestazione «Sideboard» sta sopra tutte le colonne."""
    inizio = pagina.find('class="table_deck"')
    if inizio < 0:
        return None
    tabella = pagina[inizio:pagina.find("</table>", inizio)]
    mazzo: dict[str, int] = {}
    sideboard: dict[str, int] = {}
    side_letta = False
    for cella in re.findall(r"<td[^>]*>(.*?)</td>", tabella, re.S | re.I):
        righe = _righe_carte(cella)
        carte = [m for r in righe if (m := re.match(r"^(\d{1,2})\s+(.+)$", r)) and not re.search(r"\bcards?$", r, re.I)]
        if not carte:
            continue
        con_sezioni = any(re.match(r"^[A-Za-z ]+\[\d+\]$", r) for r in righe)
        if not con_sezioni and side_letta:  # la colonna della sideboard compare due volte (celle annidate)
            continue
        destinazione = mazzo if con_sezioni else sideboard
        side_letta |= not con_sezioni
        for m in carte:
            destinazione[m.group(2)] = destinazione.get(m.group(2), 0) + int(m.group(1))
    return (mazzo, sideboard) if mazzo else None


def lista_dal_mazzo(pagina: str) -> tuple[dict[str, int], dict[str, int]]:
    """Righe «4 Nome carta» del testo della pagina; dopo «Sideboard» vanno in sideboard. Per la tabella delle pagine
    vere di TCDecks vedi _lista_da_tabella (dalla versione per il browser, provata su 229 mazzi)."""
    if tabella := _lista_da_tabella(pagina):
        return tabella
    testo = re.sub(r"<(?:br|/tr|/td|/th|/div|/li|/p|/h\d)[^>]*>", "\n", pagina, flags=re.I)
    testo = html_lib.unescape(re.sub(r"<[^>]+>", " ", testo))
    mazzo: dict[str, int] = {}
    sideboard: dict[str, int] = {}
    destinazione = mazzo
    for riga in testo.splitlines():
        riga = " ".join(riga.split())
        if not riga:
            continue
        if re.match(r"^side ?board\b", riga, re.I):
            destinazione = sideboard
            continue
        m = re.match(r"^(\d{1,2})\s*x?\s+([A-ZÀ-Þ][\w ',.\-:!/]+?)$", riga)  # \w: anche Dandân, Ma'rûf
        if m and not re.search(r"\b(cards?|total|creatures?|spells?|lands?|artifacts?|sorcer(?:y|ies)|instants?|enchantments?)\b$",
                               m.group(2), re.I):
            nome = m.group(2).strip()
            destinazione[nome] = destinazione.get(nome, 0) + int(m.group(1))
    return mazzo, sideboard


def posti_salvati(conn, nome_torneo: str) -> set[int]:
    """Le posizioni della top 8 di quel torneo già salvate (mazzi con origine "tcdecks")."""
    return {v["info"]["posizione"] for v in mazzi.elenco(conn, ORIGINE)
            if v["info"].get("torneo") == nome_torneo and v["info"].get("posizione")}


def importa(conn, tornei: int = ULTIMI, per_torneo: int = 8, get=httpx.get, pausa: float = PAUSA) -> Resoconto:
    """Scarica la top 8 degli ultimi `tornei` tornei e salva i mazzi (origine "tcdecks"). Salta i tornei già salvati
    per intero."""
    res = Resoconto()

    def scarica(url: str) -> str:
        return _leggi(get, url, pausa)

    try:
        elenco = tornei_recenti(scarica(FORMATO))[:tornei]
    except Exception as e:
        res.errori.append(f"elenco dei tornei non raggiungibile: {_motivo(e)}")
        return res
    if not elenco:
        res.errori.append("nessun torneo trovato nella pagina del formato (la pagina potrebbe essere cambiata)")
    for torneo in elenco:
        if len(posti_salvati(conn, torneo.nome)) >= per_torneo:
            res.gia_salvati.append(torneo.nome)
            continue
        try:
            voci = mazzi_del_torneo(scarica(f"{BASE}deck.php?id={torneo.id}"), torneo.id, per_torneo)
        except Exception as e:
            res.errori.append(f"{torneo.nome}: {_motivo(e)}")
            if isinstance(e, VerificaAntiBot):
                break  # vale per tutte le pagine: inutile insistere
            continue
        if not voci:
            res.errori.append(f"{torneo.nome}: nessun mazzo trovato nella pagina del torneo")
        for voce in voci:
            try:
                mazzo, side = lista_dal_mazzo(scarica(f"{BASE}deck.php?id={torneo.id}&iddeck={voce.iddeck}"))
            except Exception as e:
                res.errori.append(f"{torneo.nome}, {voce.nome}: {_motivo(e)}")
                continue
            if not 40 <= sum(mazzo.values()) <= 100:
                res.errori.append(f"{torneo.nome}, {voce.nome}: lista non letta ({sum(mazzo.values())} carte)")
                continue
            analisi = mazzi.analizza(conn, mazzo, side)
            res.carte_sconosciute |= {p.removeprefix("carta sconosciuta: ") for p in analisi["problemi"]
                                      if p.startswith("carta sconosciuta")}
            nome = f"TC {voce.posizione}° {voce.nome} · {torneo.nome}"[:120]
            mazzi.salva(conn, nome, analisi["mazzo"], analisi["sideboard"], origine=ORIGINE,
                        info={"torneo": torneo.nome, "posizione": voce.posizione, "giocatore": voce.giocatore,
                              "url": f"{BASE}deck.php?id={torneo.id}&iddeck={voce.iddeck}"})
            res.salvati.append(nome)
    return res


@dataclass
class TopOtto:
    torneo: str
    mazzi: list[tuple[VoceMazzo, dict[str, int], dict[str, int]]] = field(default_factory=list)
    errori: list[str] = field(default_factory=list)
    carte_sconosciute: set[str] = field(default_factory=set)


def carica_torneo(conn, nome: str = "", get=httpx.get, pausa: float = PAUSA, id_torneo: str = "") -> TopOtto:
    """La top 8 di un torneo della pagina del formato: per `id_torneo` (scelto dall'elenco nel gioco) o cercato per
    nome (vuoto = il più recente). I mazzi vengono anche salvati (origine "tcdecks"). Senza rete usa quelli già
    salvati di quel torneo."""
    def scarica(url: str) -> str:
        return _leggi(get, url, pausa)

    try:
        tornei = tornei_recenti(scarica(FORMATO))
    except Exception as e:
        return _top_otto_salvata(conn, nome, f"TCDecks non raggiungibile ({_motivo(e)})")
    cercato = nome.strip().lower()
    if id_torneo:
        torneo = next((t for t in tornei if t.id == id_torneo), None)
    else:
        torneo = next((t for t in tornei if cercato in t.nome.lower()), None) if cercato else (tornei[0] if tornei else None)
    if torneo is None:
        return _top_otto_salvata(conn, nome, f"torneo «{nome}» non trovato tra gli ultimi su TCDecks")
    if len(posti_salvati(conn, torneo.nome)) >= 8:  # già importato: niente richieste in più
        salvata = _top_otto_salvata(conn, torneo.nome, "")
        salvata.errori = []
        return salvata
    risultato = TopOtto(torneo.nome)
    try:
        voci = mazzi_del_torneo(scarica(f"{BASE}deck.php?id={torneo.id}"), torneo.id, 8)
    except Exception as e:
        return _top_otto_salvata(conn, torneo.nome, f"pagina del torneo non leggibile ({_motivo(e)})")
    for voce in voci:
        try:
            mazzo, side = lista_dal_mazzo(scarica(f"{BASE}deck.php?id={torneo.id}&iddeck={voce.iddeck}"))
        except Exception as e:
            risultato.errori.append(f"{voce.nome}: {_motivo(e)}")
            continue
        if not 40 <= sum(mazzo.values()) <= 100:
            risultato.errori.append(f"{voce.nome}: lista non letta ({sum(mazzo.values())} carte)")
            continue
        analisi = mazzi.analizza(conn, mazzo, side)
        risultato.carte_sconosciute |= {p.removeprefix("carta sconosciuta: ") for p in analisi["problemi"]
                                        if p.startswith("carta sconosciuta")}
        mazzi.salva(conn, f"TC {voce.posizione}° {voce.nome} · {torneo.nome}"[:120], mazzo, side, origine=ORIGINE,
                    info={"torneo": torneo.nome, "posizione": voce.posizione, "giocatore": voce.giocatore,
                          "url": f"{BASE}deck.php?id={torneo.id}&iddeck={voce.iddeck}"})
        risultato.mazzi.append((voce, mazzo, side))
    return risultato


def _top_otto_salvata(conn, nome: str, motivo: str) -> TopOtto:
    cercato = nome.strip().lower()
    salvati = [v for v in mazzi.elenco(conn, ORIGINE) if v["info"].get("posizione")
               and (not cercato or cercato in v["info"].get("torneo", "").lower())]
    if not salvati:
        return TopOtto(nome, errori=[motivo + "; e non ci sono mazzi salvati di quel torneo"])
    # il torneo con più posti salvati (meglio se completo), poi il più recente
    per_torneo: dict[str, list[dict]] = {}
    for v in salvati:
        per_torneo.setdefault(v["info"].get("torneo", ""), []).append(v)
    torneo = max(per_torneo, key=lambda t: (min(len({v["info"]["posizione"] for v in per_torneo[t]}), 7),
                                             max(v["aggiornato"] or "" for v in per_torneo[t])))
    risultato = TopOtto(torneo, errori=[motivo + f"; uso i mazzi già salvati di «{torneo}»"])
    for v in sorted((v for v in salvati if v["info"]["torneo"] == torneo), key=lambda v: v["info"]["posizione"])[:8]:
        mazzo, side = mazzi.leggi(conn, v["nome"])
        nome_mazzo = v["nome"].split(" · ")[0].split("° ", 1)[-1]
        risultato.mazzi.append((VoceMazzo("", nome_mazzo, v["info"]["posizione"], v["info"].get("giocatore", "")), mazzo, side))
    return risultato


def importa_url(conn, url: str, get=httpx.get) -> Resoconto:
    """Un solo mazzo, dall'indirizzo della sua pagina su TCDecks (deck.php?id=...&iddeck=...)."""
    res = Resoconto()
    m = re.search(r"deck\.php\?id=(\d+)&(?:amp;)?iddeck=(\d+)", url)
    if not m:
        res.errori.append("serve l'indirizzo di un mazzo: https://www.tcdecks.net/deck.php?id=...&iddeck=...")
        return res
    try:
        pagina = _leggi(get, f"{BASE}deck.php?id={m.group(1)}&iddeck={m.group(2)}", 0)
    except Exception as e:
        res.errori.append(f"pagina non raggiungibile: {_motivo(e)}")
        return res
    mazzo, side = lista_dal_mazzo(pagina)
    if not 40 <= sum(mazzo.values()) <= 100:
        res.errori.append(f"lista non letta ({sum(mazzo.values())} carte)")
        return res
    titolo = re.search(r"<title>(.*?)</title>", pagina, re.S | re.I)
    nome = f"TC {(_testo(titolo.group(1)) if titolo else 'mazzo ' + m.group(2))}"[:120]
    analisi = mazzi.analizza(conn, mazzo, side)
    res.carte_sconosciute |= {p.removeprefix("carta sconosciuta: ") for p in analisi["problemi"]
                              if p.startswith("carta sconosciuta")}
    mazzi.salva(conn, nome, analisi["mazzo"], analisi["sideboard"], origine=ORIGINE,
                info={"torneo": "importato a mano", "posizione": 0, "giocatore": "", "url": url})
    res.salvati.append(nome)
    return res


def _file_ultimo_import():
    from app.config import DATI
    return DATI / "tcdecks_ultimo_import.txt"


def importa_se_scaduto(conn, oggi: date | None = None, giorni: int = OGNI_GIORNI, **kw) -> Resoconto | None:
    """Importa gli ultimi tornei se l'ultimo import riuscito è di `giorni` giorni fa o più (o non c'è mai stato).
    La data si scrive solo se TCDecks ha risposto: senza rete si riprova al prossimo avvio. None = non era ora."""
    oggi = oggi or date.today()
    file = _file_ultimo_import()
    try:
        ultimo = date.fromisoformat(file.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        ultimo = None
    if ultimo and oggi - ultimo < timedelta(days=giorni):
        return None
    res = importa(conn, **kw)
    # la data si scrive solo se TCDecks ha davvero dato le pagine: con la verifica anti-bot si riprova al prossimo avvio
    if res.salvati or res.gia_salvati or not res.errori:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(oggi.isoformat() + "\n", encoding="utf-8")
    return res


def riassunto(res: Resoconto) -> str:
    righe = [f"TCDecks: salvati {len(res.salvati)} mazzi"
             + (f"; già presenti: {', '.join(res.gia_salvati)}" if res.gia_salvati else "")]
    righe += [f"  errore: {e}" for e in res.errori]
    if res.carte_sconosciute:
        righe.append(f"  {len(res.carte_sconosciute)} carte non sono nel database: lancia python -m app.cards.scryfall")
    return "\n".join(righe)


def main() -> None:
    if len(sys.argv) > 2 and sys.argv[1] == "--json":  # python -m app.cards.tcdecks --json docs/tornei_tcdecks.json
        import json
        from pathlib import Path
        dati = raccogli_tornei()
        for e in dati["errori"]:
            print("Errore:", e, file=sys.stderr)
        print(f"{len(dati['tornei'])} tornei: " + "; ".join(t["nome"] for t in dati["tornei"]), file=sys.stderr)
        if not dati["tornei"]:  # se TCDecks non risponde si tiene il file di prima
            sys.exit(1)
        Path(sys.argv[2]).write_text(json.dumps(dati, ensure_ascii=False, indent=1), encoding="utf-8")
        return
    from app.cards import database
    with database.connetti() as conn:
        res = importa_se_scaduto(conn) if "--se-scaduto" in sys.argv else importa(conn)
    if res is None:
        print(f"TCDecks: l'ultimo import è di meno di {OGNI_GIORNI} giorni fa, niente da fare.", file=sys.stderr)
        return
    print(riassunto(res), file=sys.stderr)



# --- Le ultime top 8 già pronte (dalla versione per il browser): /api/tornei-tcdecks ---

URL_TORNEI = ("https://raw.githubusercontent.com/Smarcolo/old-school-arena/claude/old-school-arena-setup-o0x9qi/"
              "docs/tornei_tcdecks.json")
FILE_TORNEI = DATI / "tornei_tcdecks.json"


def elenco_tornei(get=httpx.get) -> dict:
    """Le ultime top 8 già pronte: dal file su GitHub (salvato anche in locale), altrimenti dalla copia locale.
    Nella versione per iPad la copia locale la scrive la pagina (ponte.js) prima di avviare il programma."""
    import json
    try:
        risposta = get(URL_TORNEI, timeout=10, follow_redirects=True)
        if risposta.status_code == 200:
            dati = risposta.json()
            try:
                FILE_TORNEI.parent.mkdir(parents=True, exist_ok=True)
                FILE_TORNEI.write_text(json.dumps(dati, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
            return dati
    except Exception:
        pass
    try:
        return json.loads(FILE_TORNEI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"tornei": [], "errori": ["elenco dei tornei non disponibile (serve internet la prima volta)"]}


def top_otto_dall_elenco(conn, id_torneo: str, get=httpx.get) -> TopOtto:
    """La top 8 di un torneo dell'elenco già pronto; i mazzi si salvano anche (origine "tcdecks") così
    l'avversaria li può usare nelle partite normali."""
    torneo = next((t for t in elenco_tornei(get)["tornei"] if t["id"] == id_torneo), None)
    if torneo is None:
        return TopOtto(id_torneo, errori=["torneo non più nell'elenco: ricarica la pagina"])
    risultato = TopOtto(torneo["nome"])
    for m in torneo["mazzi"]:
        voce = VoceMazzo("", m["nome"], m["posizione"], m.get("giocatore", ""))
        analisi = mazzi.analizza(conn, m["mazzo"], m.get("sideboard", {}))
        risultato.carte_sconosciute |= {p.removeprefix("carta sconosciuta: ") for p in analisi["problemi"]
                                        if p.startswith("carta sconosciuta")}
        mazzi.salva(conn, f"TC {voce.posizione}° {voce.nome} · {torneo['nome']}"[:120], m["mazzo"],
                    m.get("sideboard", {}), origine=ORIGINE,
                    info={"torneo": torneo["nome"], "posizione": voce.posizione, "giocatore": voce.giocatore,
                          "url": torneo.get("url", "")})
        risultato.mazzi.append((voce, m["mazzo"], m.get("sideboard", {})))
    return risultato


# --- Il lavoro automatico su GitHub (.github/workflows/tornei.yml, dalla versione per il browser) ---

def _dettagli_tornei(pagina: str) -> dict[str, dict]:
    """Per ogni torneo della pagina del formato le altre celle della sua riga: data e numero di giocatori."""
    dettagli = {}
    for riga in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S | re.I):
        if not (link := re.search(r"deck\.php\?id=(\d+)(?![\d&])", riga)):
            continue
        celle = [_testo(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", riga, re.S | re.I)]
        data = next((c for c in celle if re.search(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2}", c)), "")
        giocatori = next((int(n.group(1)) for c in celle if (n := re.fullmatch(r"(\d{1,4})(?: players?)?", c, re.I))), None)
        dettagli.setdefault(link.group(1), {"data": data, "giocatori": giocatori})
    return dettagli


def raccogli_tornei(quanti: int = 5, get=httpx.get, pausa: float = 1.0) -> dict:
    """Le top 8 degli ultimi `quanti` tornei Old School per docs/tornei_tcdecks.json: {"aggiornato", "tornei": [{"id",
    "nome", "data", "giocatori", "url", "mazzi": [{"posizione", "nome", "giocatore", "mazzo", "sideboard"}]}],
    "errori"}. Con la verifica anti-bot di TCDecks non arriva niente (non si aggira): resta il file di prima."""
    from datetime import datetime, timezone
    risultato = {"aggiornato": datetime.now(timezone.utc).isoformat(timespec="minutes"), "tornei": [], "errori": []}
    try:
        pagina = _leggi(get, FORMATO, pausa)
    except Exception as e:
        risultato["errori"].append(f"elenco dei tornei non raggiungibile: {_motivo(e)}")
        return risultato
    dettagli = _dettagli_tornei(pagina)
    for torneo in tornei_recenti(pagina):
        if len(risultato["tornei"]) >= quanti:
            break
        url = f"{BASE}deck.php?id={torneo.id}"
        voce = {"id": torneo.id, "nome": torneo.nome, "url": url, "mazzi": [], **dettagli.get(torneo.id, {})}
        try:
            pagina_torneo = _leggi(get, url, pausa)
            if m := re.search(r"<title>(.*?)</title>", pagina_torneo, re.S | re.I):
                titolo = _testo(m.group(1)).split(" - ")[0].strip()
                if len(titolo) > len(voce["nome"]) and "tcdecks" not in titolo.lower():
                    voce["nome"] = titolo
            voci = mazzi_del_torneo(pagina_torneo, torneo.id, 8)
        except Exception as e:
            risultato["errori"].append(f"{torneo.nome}: {_motivo(e)}")
            if isinstance(e, VerificaAntiBot):
                break  # non si insiste
            continue
        for v in voci:
            try:
                mazzo, side = lista_dal_mazzo(_leggi(get, f"{url}&iddeck={v.iddeck}", pausa))
            except Exception as e:
                risultato["errori"].append(f"{torneo.nome}, {v.nome}: {_motivo(e)}")
                continue
            if not 40 <= sum(mazzo.values()) <= 100:
                risultato["errori"].append(f"{torneo.nome}, {v.nome}: lista non letta ({sum(mazzo.values())} carte)")
                continue
            voce["mazzi"].append({"posizione": v.posizione, "nome": v.nome, "giocatore": v.giocatore,
                                  "mazzo": mazzo, "sideboard": side})
        if len(voce["mazzi"]) >= 7:
            risultato["tornei"].append(voce)
        else:
            risultato["errori"].append(f"{voce['nome']}: letti solo {len(voce['mazzi'])} mazzi su 8, torneo saltato")
    return risultato


if __name__ == "__main__":
    main()
