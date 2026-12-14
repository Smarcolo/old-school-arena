"""API FastAPI e server del frontend statico. Avvio: uvicorn app.api.main:app"""
import base64
from collections import Counter
import os
import pickle
import random
import secrets
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.cards import condivisione, database, immagini, mazzi, scryfall, tcdecks
from app.cards.regole_swedish import carica_regole
from app.engine import combattimento, mana
from app.engine.eventi import Evento
from app.engine.abilita import analizza_abilita
from app.engine.azioni import descrivi_bersaglio
from app.engine.stato import NOMI_COLORI, PAROLE_CHIAVE, PROTEZIONI_INGLESE, Fase, Partita
from app.engine.effetti import bersaglio_legale
from app.engine.validazione import puo_attivare, puo_giocare_terra, puo_lanciare, puo_tappare, tipo_bersaglio
from app.engine.zone import Zona
from app.judge.giudice import Giudice
from app.ai import consigli
from app.ai.sideboard import scegli_cambi
from app.incontro import Incontro, Lista
from app.torneo import Partecipante, Torneo
from app.regia import avanza, esegui_comando
from app.salvataggio import Archivio
from app.versione import VERSIONE

UMANO = "Tu"
AI = "Avversaria"

# Mazzi di prova finché non c'è l'editor dei mazzi (non rispettano il limite di 4 copie).
MAZZO_VERDE = {"Forest": 17, "Llanowar Elves": 4, "Elvish Archers": 4, "Grizzly Bears": 2, "Timber Wolves": 2, "War Mammoth": 4,
               "Giant Spider": 3, "Giant Growth": 4}
MAZZO_ROSSO = {"Mountain": 17, "Mons's Goblin Raiders": 2, "Uthden Troll": 2, "Hurloon Minotaur": 4, "Gray Ogre": 4, "Ball Lightning": 2,
               "Shivan Dragon": 1,
               "Roc of Kher Ridges": 4, "Lightning Bolt": 4}

_una_alla_volta = threading.Lock()


def _serializza(request: Request):
    """Le richieste all'API si servono una alla volta: incontri, tornei e la connessione SQLite sono condivisi e non
    reggono due richieste in parallelo (es. doppio clic su «Passa»). Le immagini no: hanno una connessione loro."""
    if request.url.path.startswith("/api/immagini/"):
        yield
        return
    with _una_alla_volta:
        yield


app = FastAPI(title="Old School Arena", dependencies=[Depends(_serializza)])
LOCALI = {"127.0.0.1", "::1", "localhost"}


@app.middleware("http")
async def password_dalla_rete(request: Request, call_next):
    """Con «avvia_ipad.bat» il gioco si apre alla rete di casa (OSA_PASSWORD impostata da app/avvio.py): chi si
    collega da un altro dispositivo deve dare la password (autenticazione HTTP Basic: Safari la chiede una volta
    e la ricorda; il nome utente non conta). Dal PC stesso non serve."""
    attesa = os.environ.get("OSA_PASSWORD")
    if not attesa or (request.client and request.client.host in LOCALI):
        return await call_next(request)
    intestazione = request.headers.get("authorization", "")
    if intestazione.lower().startswith("basic "):
        try:
            _, _, data = base64.b64decode(intestazione[6:]).decode("utf-8").partition(":")
        except (ValueError, UnicodeDecodeError):
            data = ""
        if secrets.compare_digest(data.encode(), attesa.encode()):
            return await call_next(request)
    return Response("Serve la password (è nel file data\\password.txt sul PC)", status_code=401,
                    headers={"WWW-Authenticate": 'Basic realm="Old School Arena", charset="UTF-8"'})

# Incontri e tornei si salvano dopo ogni mossa e si ricaricano all'avvio (app/salvataggio.py).
archivio = Archivio()
tornei: dict[str, Torneo] = archivio.carica_tutti("torneo")
partite: dict[str, Incontro] = archivio.carica_tutti("incontro")  # incontri al meglio di tre, per id
for _t in tornei.values():
    partite.update(_t.incontri)  # gli incontri di un torneo stanno dentro il torneo: stesso oggetto
costruttore = database.CostruttoreMazzi()
conn_carte = database.connetti()
database.carica_carte_base(conn_carte)  # idempotente: aggiorna le carte di prova se il JSON cambia
MAZZO_UMANO_PREDEFINITO = "Verde (prova)"
MAZZO_AI_PREDEFINITO = "Rosso (prova)"
mazzi.salva_se_manca(conn_carte, MAZZO_UMANO_PREDEFINITO, MAZZO_VERDE)
mazzi.salva_se_manca(conn_carte, MAZZO_AI_PREDEFINITO, MAZZO_ROSSO)
# Mazzo chiesto da Marco: 2° classificato, Mr. Pox (TCDecks)
MILLSTONE_DREAMS = {
    "Counterspell": 4, "Swords to Plowshares": 4, "Disenchant": 3, "Ancestral Recall": 1, "Mana Drain": 1,
    "Balance": 1, "Braingeyser": 1, "Demonic Tutor": 1, "Mind Twist": 1, "Recall": 1, "Regrowth": 1, "Time Walk": 1,
    "Wrath of God": 1, "Field of Dreams": 3, "Sylvan Library": 2, "Moat": 1, "Millstone": 4, "Fellwar Stone": 2,
    "Black Lotus": 1, "Chaos Orb": 1, "Mirror Universe": 1, "Mox Emerald": 1, "Mox Jet": 1, "Mox Pearl": 1,
    "Mox Ruby": 1, "Mox Sapphire": 1, "Sol Ring": 1, "City of Brass": 4, "Tundra": 4, "Underground Sea": 4,
    "Mishra's Factory": 3, "Tropical Island": 2, "Library of Alexandria": 1, "Strip Mine": 1}
mazzi.salva_se_manca(conn_carte, "Millstone Dreams (Mr. Pox)", MILLSTONE_DREAMS,
                     {"Serra Angel": 4, "Juzám Djinn": 4, "Erhnam Djinn": 4, "Blue Elemental Blast": 3})
condivisione.pubblica(conn_carte)  # i mazzi del PC anche sull'iPad (solo se c'è la chiave di GitHub)
giudice = Giudice()


class RichiestaComando(BaseModel):
    testo: str


AUTOMATICO = "auto"  # l'avversaria sceglie un mazzo dalla top 8 dei tornei (TCDecks)


class RichiestaPartita(BaseModel):
    mazzo: str = MAZZO_UMANO_PREDEFINITO
    mazzo_avversaria: str = AUTOMATICO


class TestoMazzo(BaseModel):
    testo: str


class CambiSideboard(BaseModel):
    entra: dict[str, int] = {}
    esce: dict[str, int] = {}


def _nome_abilita(k: str) -> str:
    if k in PAROLE_CHIAVE:
        return PAROLE_CHIAVE[k]
    if k == "protection from artifacts":
        return "protezione dagli artefatti"
    if k.startswith("protection from "):
        return f"protezione dal {NOMI_COLORI[PROTEZIONI_INGLESE[k.removeprefix('protection from ')]]}"
    return f"passa-{k[:-4]}"


def _abilita(c) -> list[str]:
    return sorted(_nome_abilita(k) for k in c.parole())


def _nome_incantata(p: Partita, c) -> str | None:
    trovato = p.trova_in_campo(c.attaccata_a) if c.attaccata_a else None
    return trovato[1].nome if trovato else None


def _bersagli_possibili(p: Partita) -> list[str]:
    rif = [f"giocatore:{g.nome}" for g in p.giocatori]
    rif += [f"carta:{c.id}" for g in p.giocatori for c in g[Zona.CAMPO]]
    rif += [f"pila:{o.id}" for o in p.pila]
    rif += [f"cimitero:{c.id}" for g in p.giocatori for c in g[Zona.CIMITERO]]
    return rif


def _giocabile(p: Partita, c, in_mano: bool) -> bool:
    """Per evidenziare nell'interfaccia cosa l'umano può usare adesso (con almeno un bersaglio valido)."""
    if p.vincitore:
        return False
    if not in_mano:
        return any(puo_attivare(p, UMANO, c, a) is None for a in analizza_abilita(c) if a.tipo != "mana")
    if c.is_terra:
        return puo_giocare_terra(p, UMANO, c) is None
    if puo_lanciare(p, UMANO, c) is not None:
        return False
    tipo = tipo_bersaglio(c)
    return tipo is None or any(bersaglio_legale(p, tipo, r, c) for r in _bersagli_possibili(p))


def _mana_della_carta(p: Partita, g, c, z) -> dict:
    """Per tappare a mano le terre (e gli artefatti di mana) prima di lanciare: quali colori può dare adesso."""
    if g.nome != UMANO or z != Zona.CAMPO:
        return {}
    fonte = mana.fonte_in_partita(c, p.avversario_di(g.nome)[Zona.CAMPO])
    if fonte is None:
        return {}
    return {"mana": fonte.colori, "mana_ora": puo_tappare(p, UMANO, c) is None}


def _puo_attaccare_ora(p: Partita, c) -> bool:
    """Nella tua fase principale 1 (o quando si dichiarano gli attaccanti) questa creatura potrebbe attaccare."""
    if p.vincitore or p.pila or p.scelta or p.giocatore_attivo.nome != UMANO or p.giocatore_con_priorita.nome != UMANO:
        return False
    in_tempo = p.fase == Fase.PRINCIPALE_1 or combattimento.deve_dichiarare_attaccanti(p, UMANO)
    return c.is_creatura and in_tempo and combattimento.puo_attaccare(p, UMANO, c) is None


def vista(p: Partita) -> dict:
    """Stato visibile al giocatore umano: la mano dell'avversaria resta nascosta."""
    def zona(g, z):
        return [{"id": c.id, "nome": c.nome, "tipo": c.tipo, "tipo_attuale": c.tipo_attuale, "testo": c.testo, "costo": c.costo, "tappata": c.tappata,
                 "forza": c.forza_attuale if c.is_creatura else None,
                 "costituzione": c.costituzione_attuale if c.is_creatura else None,
                 "danni": c.danni, "bersaglio": tipo_bersaglio(c),
                 "incanta": _nome_incantata(p, c), "abilita": _abilita(c), "scudi": c.scudi_rigenerazione,
                 "attivabili": [{"testo": a.testo, "bersaglio": a.bersaglio, "tipo": a.tipo, "sacrifica": a.sacrifica_tipo,
                                 "ora": not (motivo := puo_attivare(p, UMANO, c, a)) if g.nome == UMANO and z == Zona.CAMPO else False,
                                 "motivo": motivo if g.nome == UMANO and z == Zona.CAMPO else None}
                                for a in analizza_abilita(c)],
                 "puo_attaccare": g.nome == UMANO and z == Zona.CAMPO and _puo_attaccare_ora(p, c),
                 **_mana_della_carta(p, g, c, z),
                 "x": "X" in c.costo,
                 "appena_entrata": p.ha_debolezza_da_evocazione(c),
                 "giocabile": g.nome == UMANO and z in (Zona.MANO, Zona.CAMPO) and _giocabile(p, c, z == Zona.MANO)}
                for c in g[z]]

    giocatori = []
    rivelate = any(c.nome == "Field of Dreams" for g in p.giocatori for c in g[Zona.CAMPO])
    for g in p.giocatori:
        dati = {"nome": g.nome, "vita": g.vita, "grimorio": len(g[Zona.GRIMORIO]),
                "riserva": mana.formatta(g.riserva),
                "campo": zona(g, Zona.CAMPO), "cimitero": zona(g, Zona.CIMITERO),
                "mano": zona(g, Zona.MANO) if g.nome == UMANO else len(g[Zona.MANO]),
                "cima": g[Zona.GRIMORIO][-1].nome if rivelate and g[Zona.GRIMORIO] else None}  # Field of Dreams
        giocatori.append(dati)
    return {
        "id": p.id, "turno": p.turno, "fase": p.fase.value, "attivo": p.giocatore_attivo.nome,
        "priorita": p.giocatore_con_priorita.nome,
        "pila": [{"id": o.id, "nome": o.descrizione, "controllore": o.controllore, "x": o.x, "carta": o.carta.nome,
                  "tipo": "abilita" if o.abilita else "innesco" if o.innesco else "magia",
                  "colori": "".join(sorted(o.carta.colori)),
                  "testo": o.innesco.testo if o.innesco else o.abilita.testo if o.abilita else o.carta.testo,
                  "bersaglio": descrivi_bersaglio(p, o.bersagli[0]) if o.bersagli else None} for o in p.pila],
        "vincitore": p.vincitore, "giocatori": giocatori,
        "combattimento": _vista_combattimento(p),
        "scelta": _vista_scelta(p),
        "mulligan": _vista_mulligan(p),
        "richiesta": ("mulligan" if p.mulligan and not p.mulligan[UMANO].finito
                      else "scelta" if p.scelta and p.scelta.giocatore == UMANO
                      else "attaccanti" if combattimento.deve_dichiarare_attaccanti(p, UMANO)
                      else "bloccanti" if combattimento.deve_dichiarare_bloccanti(p, UMANO) else None),
        "eventi": [e.descrizione for e in p.registro.ultimi(30)],
        # lanci di Chaos Orb (per l'animazione del tavolo): ognuno con una chiave unica, l'Orb e la carta colpita
        "chaos_orb": [{"chiave": e.quando, "orb": e.dati.get("orb"), "colpito": e.dati.get("colpito")}
                      for e in p.registro.ultimi(40) if e.tipo == "chaos_orb"],
        "spazzate": [{"chiave": e.quando, "carta": e.dati.get("carta"), "colpite": e.dati.get("colpite", [])}
                     for e in p.registro.ultimi(60) if e.tipo == "spazzata"],
    }


def _vista_scelta(p: Partita) -> dict | None:
    s = p.scelta
    if s is None or s.giocatore != UMANO:
        return None
    if s.tipo in ("cerca", "scegli"):
        return {"tipo": "cerca", "testo": s.testo, "fonte": s.dati["fonte"],
                "carte": [{"id": i, "nome": n} for i, n in s.dati["carte"].items()]}
    if s.tipo == "danni":
        return {"tipo": "danni", "testo": s.testo, "danni": s.dati["danni"], "fonte": s.dati["nome_fonte"],
                "candidate": [{"id": i, "nome": n} for i, n in s.dati["candidate"].items()]}
    return {"tipo": "paga", "testo": s.testo, "costo": s.costo, "carta": s.oggetto.carta.nome}


def _vista_mulligan(p: Partita) -> dict | None:
    if not p.mulligan or p.mulligan[UMANO].finito:
        return None
    s = p.mulligan[UMANO]
    return {"fatti": s.fatti, "tenuta": s.tenuta, "da_mettere_in_fondo": s.da_mettere_in_fondo}


def _vista_combattimento(p: Partita) -> dict | None:
    comb = p.combattimento
    if comb is None:
        return None
    return {"attaccanti": comb.attaccanti, "bloccanti": sorted(comb.bloccanti()), "blocchi": comb.blocchi,
            "bande": comb.bande,
            "attesa_bloccanti": comb.attesa_bloccanti,
            "attaccanti_dichiarati": comb.attaccanti_dichiarati, "bloccanti_dichiarati": comb.bloccanti_dichiarati,
            "danni_inflitti": comb.danni_inflitti, "primo_passo_fatto": "primo" in comb.passi_fatti}


@app.get("/api/salute")
def salute() -> dict:
    return {"ok": True, "partite": len(partite)}


def _carica_lista(nome: str) -> Lista:
    salvato = mazzi.leggi(conn_carte, nome)
    if salvato is None:
        raise HTTPException(404, f"mazzo non trovato: {nome}")
    analisi = mazzi.analizza(conn_carte, *salvato)
    if not analisi["giocabile"]:
        motivi = [p for p in analisi["problemi"] if p.startswith("carta sconosciuta")]
        motivi = motivi or [f"servono almeno {mazzi.MINIMO_PER_GIOCARE} carte"]
        raise HTTPException(400, f"il mazzo «{nome}» non si può usare: " + "; ".join(motivi))
    sideboard = {n: q for n, q in analisi["sideboard"].items() if database.cerca(conn_carte, n)}
    return Lista(analisi["mazzo"], sideboard)


def vista_incontro(inc: Incontro) -> dict:
    return {**vista(inc.partita), "id": inc.id, "incontro": {
        "numero": inc.numero, "vittorie": inc.vittorie, "esiti": inc.esiti, "lancio_moneta": inc.lancio_moneta,
        "vincitore": inc.vincitore, "prossima_possibile": bool(inc.partita.vincitore and not inc.vincitore),
        "annullabili": len(storia.get(inc.id, [])),
        "mazzo_avversaria": inc.avversaria,
        "torneo": inc.torneo or None,
        "liste": ({"mazzo": inc.liste[UMANO].mazzo, "sideboard": inc.liste[UMANO].sideboard}
                  if inc.partita.vincitore and not inc.vincitore else None)}}


@app.post("/api/partite")
def crea_partita(richiesta: RichiestaPartita | None = None) -> dict:
    """Crea un incontro al meglio di tre e ne avvia la prima partita."""
    richiesta = richiesta or RichiestaPartita()
    regole = carica_regole()
    mazzo_ai = richiesta.mazzo_avversaria
    if mazzo_ai == AUTOMATICO:
        mazzo_ai = mazzi.scegli_mazzo_avversaria(conn_carte, random.Random()) or MAZZO_AI_PREDEFINITO
    inc = Incontro(
        [UMANO, AI],
        {UMANO: _carica_lista(richiesta.mazzo), AI: _carica_lista(mazzo_ai)},
        costruttore,
        opzioni={"mana_burn": regole.mana_burn, "mulligan": regole.mulligan == "london"},
        scelte_manuali={UMANO}, avversaria=mazzo_ai, mazzo_umano=richiesta.mazzo)
    partite[inc.id] = inc
    inc.partita.registro.aggiungi(Evento(1, "inizio", AI, "mazzo", f"L'avversaria gioca «{mazzo_ai}»"))
    avanza(inc.partita, UMANO, AI)
    _salva(inc)
    return vista_incontro(inc)


def _salva(inc: Incontro) -> None:
    """Salva l'incontro, o il torneo che lo contiene."""
    if inc.torneo and inc.torneo in tornei:
        _salva_torneo(tornei[inc.torneo])
        return
    punteggio = "-".join(str(inc.vittorie[g]) for g in inc.giocatori)
    stato = f"vince {inc.vincitore}" if inc.vincitore else f"partita {inc.numero}"
    archivio.salva("incontro", inc.id, inc, f"Contro «{inc.avversaria}», {punteggio}, {stato}")


def _salva_torneo(t: Torneo) -> None:
    archivio.salva("torneo", t.id, t, f"Top 8 di {t.nome}: {t.fase}")


def _incontro(id_partita: str) -> Incontro:
    if id_partita not in partite:
        raise HTTPException(404, "partita non trovata")
    return partite[id_partita]


@app.get("/api/partite/{id_partita}")
def leggi_partita(id_partita: str) -> dict:
    return vista_incontro(_incontro(id_partita))


# Diario delle decisioni dell'umano (per l'analisi del Dojo a fine partita): (id incontro, numero partita) ->
# [(partita prima della mossa, comando)]. Solo in memoria; le analisi fatte vanno in data/dojo.json.
DECISIONI = ("gioca", "attiva", "attacca", "blocca", "nessun blocco", "non blocco", "non attacco", "passa", "fine turno")
MAX_DECISIONI = 150
diario: dict[tuple[str, int], list[tuple[bytes, str]]] = {}
analisi_fatte: dict[tuple[str, int], dict] = {}
STUDIO_AUTOMATICO = True  # a fine partita il Maestro studia da solo (spento nei test)
carte_registrate: set[tuple[str, int]] = set()


def _registra_decisione(inc: Incontro, prima_partita: bytes, testo: str, numero: int) -> None:
    if testo.strip().lower().startswith(DECISIONI):
        voci = diario.setdefault((inc.id, numero), [])
        if len(voci) < MAX_DECISIONI:
            voci.append((prima_partita, testo.strip()))


def _carte_giocate_da_marco(inc: Incontro, numero: int) -> None:
    """A fine partita il Dojo si ricorda le carte che Marco ha giocato (anche l'avversaria le userà)."""
    p = inc.partita
    if not p or not p.vincitore or (inc.id, numero) in carte_registrate:
        return
    carte_registrate.add((inc.id, numero))
    g = p.giocatore(UMANO)
    try:
        from app import dojo
        dojo.registra_carte(Counter(c.nome for z in (Zona.CAMPO, Zona.CIMITERO, Zona.RIMOSSE) for c in g[z]
                                    if not c.is_terra and c.proprietario in ("", UMANO)))
    except OSError:
        pass


@app.post("/api/partite/{id_partita}/comando")
def comando(id_partita: str, richiesta: RichiestaComando) -> dict:
    inc = _incontro(id_partita)
    prima = pickle.dumps(inc)
    numero = inc.numero
    prima_partita = pickle.dumps(inc.partita) if inc.partita and not inc.partita.vincitore else None
    messaggio = esegui_comando(inc.partita, UMANO, AI, richiesta.testo, giudice)
    inc.registra_esito()
    _carte_giocate_da_marco(inc, numero)
    if prima_partita and pickle.dumps(inc) != prima:
        _registra_decisione(inc, prima_partita, richiesta.testo, numero)
    if pickle.dumps(inc) != prima:  # le mosse non valide o le domande («mano», «giudice») non si annullano
        storia.setdefault(inc.id, []).append(prima)
        del storia[inc.id][:-MOSSE_ANNULLABILI]
    if inc.partita and inc.partita.vincitore and STUDIO_AUTOMATICO:
        _studia_da_sola(inc, numero)
    if inc.vincitore:
        storia.pop(inc.id, None)  # incontro finito (e magari torneo avanzato): non si torna indietro
        if inc.torneo in tornei:
            tornei[inc.torneo].registra_incontro(inc)
    _salva(inc)
    return {"messaggio": messaggio, "partita": vista_incontro(inc)}


@app.get("/api/partite/{id_partita}/maestro")
def consiglio_del_maestro(id_partita: str) -> dict:
    """Cosa farebbe l'avversaria al posto dell'umano, e perché (app/ai/maestro.py). Non cambia la partita."""
    from app.ai import maestro
    return maestro.consiglio(_incontro(id_partita).partita, UMANO)


@app.post("/api/partite/{id_partita}/analisi")
def analisi_partita(id_partita: str) -> dict:
    """Il Dojo a fine partita: rigioca le decisioni di Marco e dice dove poteva giocare meglio (maestro.analizza_partita).
    Il risultato si salva in data/dojo.json: gli errori che si ripetono il Maestro li ricorderà."""
    from app import dojo
    from app.ai import maestro
    inc = _incontro(id_partita)
    chiave = (inc.id, inc.numero)
    in_studio = analisi_in_corso.get(chiave)
    if in_studio:  # la sta già studiando da sola (fine partita): si aspetta quella
        in_studio.join()
    if chiave in analisi_fatte:
        return analisi_fatte[chiave]
    return _analizza(inc, inc.numero)


def _analizza(inc: Incontro, numero: int) -> dict:
    from app import dojo
    from app.ai import maestro
    chiave = (inc.id, numero)
    voci = [(pickle.loads(p), testo) for p, testo in diario.get(chiave, [])]
    if not voci:
        return {"decisioni": 0, "errori": [], "messaggio": "Non ho decisioni da analizzare per questa partita."}
    p = inc.partita if inc.numero == numero else voci[-1][0]
    finita = numero != inc.numero or bool(p and p.vincitore)
    esito = ("in corso" if not finita else "finita" if numero != inc.numero
             else "vinta" if p.vincitore == UMANO else "persa" if p.vincitore == AI else "pari")
    # a partita finita il Maestro e l'avversaria imparano dalle alternative rigiocate (app/ai/esperienza.py)
    risultato = maestro.analizza_partita(voci, UMANO, impara=finita)
    info = {"incontro": inc.id, "partita": numero, "esito": esito,
            "mazzo": getattr(inc, "mazzo_umano", ""), "avversaria": inc.avversaria}
    if finita:
        dojo.salva_analisi(risultato, info)
        diario.pop(chiave, None)
        analisi_fatte[chiave] = risultato
    return risultato


analisi_in_corso: dict[tuple[str, int], object] = {}


def _studia_da_sola(inc: Incontro, numero: int) -> None:
    """A fine partita (solo sul PC: nel browser non ci sono thread) il Maestro rigioca da solo le decisioni, così
    impara da ogni partita anche se Marco non chiede «Dove ho sbagliato?». Lavora su copie: non tocca l'incontro."""
    import sys
    import threading
    chiave = (inc.id, numero)
    if sys.platform == "emscripten" or chiave in analisi_fatte or chiave in analisi_in_corso or not diario.get(chiave):
        return

    def lavora():
        try:
            _analizza(inc, numero)
        except Exception:
            pass
        finally:
            analisi_in_corso.pop(chiave, None)
    t = threading.Thread(target=lavora, daemon=True, name="dojo-studio")
    analisi_in_corso[chiave] = t
    t.start()


@app.get("/api/dojo")
def stato_dojo() -> dict:
    """La strada di Marco nel Dojo: partite analizzate, errori ricorrenti, carte giocate."""
    from app import dojo
    return dojo.riassunto()


@app.get("/api/partite/{id_partita}/allenatore")
def allenatore(id_partita: str) -> dict:
    """L'allenatore: prova le mosse possibili due turni avanti e dice per ognuna come va a finire, cosa risponde di
    solito l'avversaria e la lezione studiata (app/ai/maestro.py). Non cambia la partita."""
    from app.ai import maestro
    inc = _incontro(id_partita)
    return maestro.allenatore(inc.partita, UMANO, dict(inc.viste.get(AI, {})))


# «Annulla»: lo stato dell'incontro prima di ognuna delle ultime mosse dell'umano (in memoria, non nei salvataggi)
MOSSE_ANNULLABILI = 15
storia: dict[str, list[bytes]] = {}


@app.post("/api/partite/{id_partita}/annulla")
def annulla_mossa(id_partita: str) -> dict:
    """Riporta l'incontro a prima dell'ultima mossa dell'umano (con tutto quello che è successo dopo, comprese le
    risposte dell'avversaria). Solo dentro la partita in corso."""
    inc = _incontro(id_partita)
    if not storia.get(inc.id):
        raise HTTPException(400, "non c'è niente da annullare")
    precedente = pickle.loads(storia[inc.id].pop())
    partite[inc.id] = precedente
    if precedente.torneo in tornei:
        tornei[precedente.torneo].incontri[inc.id] = precedente
    _salva(precedente)
    return {"messaggio": "Mossa annullata: sei tornato a prima della tua ultima mossa.", "partita": vista_incontro(precedente)}


@app.post("/api/partite/{id_partita}/sideboard")
def cambia_sideboard(id_partita: str, cambi: CambiSideboard) -> dict:
    inc = _incontro(id_partita)
    try:
        inc.cambia_sideboard(UMANO, cambi.entra, cambi.esce)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _salva(inc)
    return vista_incontro(inc)


@app.get("/api/partite/{id_partita}/consiglio-sideboard")
def consiglio_sideboard(id_partita: str) -> dict:
    """Cosa mettere e togliere contro l'avversaria, dalle carte sue viste finora nell'incontro."""
    inc = _incontro(id_partita)
    lista = inc.liste[UMANO]
    viste = inc.viste[AI]
    nomi = set(lista.mazzo) | set(lista.sideboard) | set(viste) | set(inc.liste[AI].mazzo)
    info = {n: c for n in nomi if (c := database.cerca(conn_carte, n))}
    magie_viste = sum(n for nome, n in viste.items() if nome in info and not info[nome].is_terra)
    if magie_viste >= MAGIE_VISTE_PER_CONSIGLIO:
        base = f"le carte dell'avversaria che hai visto ({magie_viste} magie e permanenti)"
    else:  # visto troppo poco (partita corta o concessa): si usa la lista del suo mazzo, che si conosce dal nome
        viste = Counter(inc.liste[AI].mazzo)
        base = f"la lista del mazzo dell'avversaria («{inc.avversaria}»): delle sue carte ne hai viste troppo poche"
    try:
        from app import dojo
        storico = dojo.carica()["partite"]
    except Exception:
        storico = []
    info_avv = {n: c for n in inc.liste[AI].mazzo if (c := info.get(n) or database.cerca(conn_carte, n))}
    promemoria = consigli.promemoria(getattr(inc, "mazzo_umano", ""), lista.sideboard, inc.avversaria,
                                     inc.liste[AI].mazzo, info_avv, storico)
    return {**consigli.consiglia(lista.sideboard, lista.mazzo, viste, info), "base": base, "promemoria": promemoria}


MAGIE_VISTE_PER_CONSIGLIO = 6


def _sideboard_avversaria(inc: Incontro) -> None:
    lista = inc.liste[AI]
    nomi = set(lista.mazzo) | set(lista.sideboard) | set(inc.viste[UMANO])
    info = {n: c for n in nomi if (c := database.cerca(conn_carte, n))}
    entra, esce = scegli_cambi(lista.sideboard, lista.mazzo, inc.viste[UMANO], info)
    if entra:
        inc.cambia_sideboard(AI, entra, esce)
        inc.partita.registro.aggiungi(Evento(inc.partita.turno, "sideboard", AI, "sideboard",
                                             f"{AI} cambia {sum(entra.values())} carte con la sideboard"))


@app.post("/api/partite/{id_partita}/prossima")
def prossima_partita(id_partita: str) -> dict:
    inc = _incontro(id_partita)
    try:
        if inc.partita.vincitore and not inc.vincitore:
            _sideboard_avversaria(inc)
        inc.prossima()
    except ValueError as e:
        raise HTTPException(400, str(e))
    avanza(inc.partita, UMANO, AI)
    storia.pop(inc.id, None)  # nuova partita dell'incontro: si annulla solo dentro la partita
    _salva(inc)
    return vista_incontro(inc)


@app.get("/api/carte")
def cerca_carte(q: str = "", limite: int = 30, colore: str = "", tipo: str = "") -> list[dict]:
    return database.cerca_per_testo(conn_carte, q, min(limite, 100), colore, tipo)


@app.get("/api/mazzi")
def elenco_mazzi() -> list[dict]:
    return mazzi.elenco(conn_carte)


@app.post("/api/mazzi/analizza")
def analizza_mazzo(corpo: TestoMazzo) -> dict:
    mazzo, sideboard, errori = mazzi.analizza_testo(corpo.testo)
    return {**mazzi.analizza(conn_carte, mazzo, sideboard), "righe_non_capite": errori}


@app.get("/api/trasferimento-mazzi")
def esporta_mazzi() -> dict:
    return {"testo": mazzi.esporta_tutti(conn_carte)}


@app.post("/api/trasferimento-mazzi")
def importa_mazzi(corpo: TestoMazzo) -> dict:
    try:
        importati = mazzi.importa_tutti(conn_carte, corpo.testo)
        condivisione.pubblica(conn_carte)
        return {"importati": importati}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/condivisione")
def stato_condivisione() -> dict:
    """Mazzi del PC sull'iPad: c'è la chiave di GitHub? quando è andato l'ultimo invio?"""
    return {"chiave": bool(condivisione.chiave()), **condivisione.stato}


@app.post("/api/condivisione")
def salva_chiave(corpo: TestoMazzo) -> dict:
    """La chiave di GitHub incollata nella pagina Mazzi: si salva in data/github_token.txt e si prova subito."""
    chiave = corpo.testo.strip()
    if not chiave.startswith(("github_pat_", "ghp_")):
        raise HTTPException(400, "non sembra una chiave di GitHub: deve iniziare con github_pat_")
    condivisione.FILE_CHIAVE.parent.mkdir(parents=True, exist_ok=True)
    condivisione.FILE_CHIAVE.write_text(chiave, encoding="utf-8")
    condivisione.pubblica(conn_carte, attendi=True)
    return {"chiave": True, **condivisione.stato}


@app.get("/api/mazzi/{nome:path}")
def leggi_mazzo(nome: str) -> dict:
    salvato = mazzi.leggi(conn_carte, nome)
    if salvato is None:
        raise HTTPException(404, "mazzo non trovato")
    return {"nome": nome, "testo": mazzi.formatta_testo(*salvato), **mazzi.analizza(conn_carte, *salvato)}


@app.put("/api/mazzi/{nome:path}")
def salva_mazzo(nome: str, corpo: TestoMazzo) -> dict:
    if not nome.strip():
        raise HTTPException(400, "il mazzo deve avere un nome")
    mazzo, sideboard, errori = mazzi.analizza_testo(corpo.testo)
    if errori:
        raise HTTPException(400, "righe non capite: " + "; ".join(errori))
    analisi = mazzi.analizza(conn_carte, mazzo, sideboard)
    mazzi.salva(conn_carte, nome.strip(), analisi["mazzo"], analisi["sideboard"])
    condivisione.pubblica(conn_carte)
    return {"nome": nome.strip(), "testo": mazzi.formatta_testo(analisi["mazzo"], analisi["sideboard"]), **analisi}


@app.delete("/api/mazzi/{nome:path}")
def elimina_mazzo(nome: str) -> dict:
    if not mazzi.elimina(conn_carte, nome):
        raise HTTPException(404, "mazzo non trovato")
    condivisione.pubblica(conn_carte)
    return {"ok": True}


@app.post("/api/carte/importa")
def importa_carte() -> dict:
    """Scarica da Scryfall le carte dei set ammessi (serve internet)."""
    try:
        n = scryfall.importa(conn_carte)
    except Exception as e:
        raise HTTPException(502, f"Scryfall non raggiungibile: {e}")
    return {"importate": n}


@app.post("/api/tcdecks/aggiorna")
def aggiorna_tcdecks(tornei: int = 3) -> dict:
    """Scarica la top 8 degli ultimi tornei Old School da TCDecks (serve internet; ci vuole circa un minuto)."""
    res = tcdecks.importa(conn_carte, tornei=min(tornei, 10))
    return {"salvati": res.salvati, "errori": res.errori, "carte_sconosciute": sorted(res.carte_sconosciute)}


class IndirizzoMazzo(BaseModel):
    url: str


@app.post("/api/tcdecks/mazzo")
def importa_mazzo_tcdecks(corpo: IndirizzoMazzo) -> dict:
    res = tcdecks.importa_url(conn_carte, corpo.url)
    return {"salvati": res.salvati, "errori": res.errori, "carte_sconosciute": sorted(res.carte_sconosciute)}


class RichiestaTorneo(BaseModel):
    torneo: str = ""  # nome (o parte del nome) del torneo su TCDecks; vuoto = il più recente
    mazzo: str = MAZZO_UMANO_PREDEFINITO  # il tuo mazzo
    posto: int = 8  # il piazzamento del torneo vero che prendi tu


TERRE_PER_COLORE = {"W": "Plains", "U": "Island", "B": "Swamp", "R": "Mountain", "G": "Forest"}


def _lista_giocabile(mazzo: dict[str, int], sideboard: dict[str, int]) -> tuple[Lista, int]:
    """Carte sconosciute al database sostituite da terre base del colore più presente nel mazzo."""
    colori: dict[str, int] = {}
    noti: dict[str, int] = {}
    sostituite = 0
    for nome, q in mazzo.items():
        carta = database.cerca(conn_carte, nome)
        if carta is None:
            sostituite += q
            continue
        noti[carta.nome] = noti.get(carta.nome, 0) + q
        for c in carta.colori:
            colori[c] = colori.get(c, 0) + q
    if sostituite:
        terra = TERRE_PER_COLORE[max(colori, key=colori.get)] if colori else "Plains"
        noti[terra] = noti.get(terra, 0) + sostituite
    side = {n: q for n, q in sideboard.items() if database.cerca(conn_carte, n)}
    return Lista(noti, side), sostituite


@app.get("/api/tornei-tcdecks")
def tornei_tcdecks() -> dict:
    """Gli ultimi tornei Old School di TCDecks con la top 8 già pronta, da scegliere nella pagina Torneo."""
    dati = tcdecks.elenco_tornei()
    return {"aggiornato": dati.get("aggiornato", ""), "errori": dati.get("errori", []),
            "tornei": [{"id": t["id"], "nome": t["nome"], "data": t.get("data", ""), "giocatori": t.get("giocatori"),
                        "mazzi": len(t["mazzi"])} for t in dati["tornei"]]}


@app.post("/api/tornei")
def crea_torneo(richiesta: RichiestaTorneo) -> dict:
    """Top 8 di un torneo vero da TCDecks con il tuo mazzo al posto di uno dei piazzati (serve internet la
    prima volta; poi bastano i mazzi salvati)."""
    if not 1 <= richiesta.posto <= 8:
        raise HTTPException(400, "il posto va da 1 a 8")
    tuo = _carica_lista(richiesta.mazzo)
    if richiesta.torneo.startswith("tc:"):  # uno degli ultimi tornei già pronti (/api/tornei-tcdecks)
        top = tcdecks.top_otto_dall_elenco(conn_carte, richiesta.torneo[3:])
    else:
        top = tcdecks.carica_torneo(conn_carte, richiesta.torneo)
    per_posto = {voce.posizione: (voce, mazzo, side) for voce, mazzo, side in top.mazzi}
    mancanti = [p for p in range(1, 9) if p != richiesta.posto and p not in per_posto]
    if mancanti:
        raise HTTPException(502, f"top 8 di «{top.torneo}» incompleta (mancano i posti {mancanti}). " + "; ".join(top.errori))
    partecipanti, avvisi = [], list(top.errori)
    for posto in range(1, 9):
        if posto == richiesta.posto:
            partecipanti.append(Partecipante(posto, richiesta.mazzo, "", tuo, umano=True))
            continue
        voce, mazzo, side = per_posto[posto]
        lista, sostituite = _lista_giocabile(mazzo, side)
        if sostituite:
            avvisi.append(f"{voce.nome}: {sostituite} carte sconosciute sostituite da terre base")
        partecipanti.append(Partecipante(posto, voce.nome, voce.giocatore, lista))
    regole = carica_regole()
    nomi = {n for p in partecipanti for n in list(p.lista.mazzo) + list(p.lista.sideboard)}
    t = Torneo(top.torneo, partecipanti, costruttore,
               opzioni={"mana_burn": regole.mana_burn, "mulligan": regole.mulligan == "london"},
               info_carte={n: c for n in nomi if (c := database.cerca(conn_carte, n))})
    tornei[t.id] = t
    _salva_torneo(t)
    return {**t.stato(), "avvisi": avvisi}


def _torneo(id_torneo: str) -> Torneo:
    if id_torneo not in tornei:
        raise HTTPException(404, "torneo non trovato")
    return tornei[id_torneo]


@app.get("/api/tornei/{id_torneo}")
def leggi_torneo(id_torneo: str) -> dict:
    return _torneo(id_torneo).stato()


@app.post("/api/tornei/{id_torneo}/gioca")
def gioca_incontro_torneo(id_torneo: str) -> dict:
    """Crea (o riprende) il tuo incontro del turno in corso e lo restituisce come una partita normale."""
    t = _torneo(id_torneo)
    try:
        inc = t.crea_incontro_umano({UMANO})
    except ValueError as e:
        raise HTTPException(400, str(e))
    if inc.id not in partite:
        sfida = t.sfida_umano()
        avversario = sfida.b if sfida.a.umano else sfida.a
        partite[inc.id] = inc
        inc.torneo = t.id
        inc.avversaria = avversario.etichetta
        inc.partita.registro.aggiungi(Evento(1, "inizio", AI, "mazzo",
                                             f"{t.fase} di {t.nome}: l'avversaria gioca {avversario.etichetta}"))
        avanza(inc.partita, UMANO, AI)
        _salva_torneo(t)
    return vista_incontro(inc)


@app.get("/api/salvataggi")
def elenco_salvataggi() -> list[dict]:
    """Incontri e tornei salvati, dal più recente; gli incontri di un torneo stanno nel torneo."""
    return [v for v in archivio.elenco() if v["id"] in partite or v["id"] in tornei]


@app.delete("/api/salvataggi/{id_salvataggio}")
def elimina_salvataggio(id_salvataggio: str) -> dict:
    if id_salvataggio in partite and partite[id_salvataggio].torneo:
        raise HTTPException(400, "questo incontro fa parte di un torneo: elimina il torneo")
    t = tornei.pop(id_salvataggio, None)
    if t is not None:
        for id_inc in t.incontri:
            partite.pop(id_inc, None)
    else:
        partite.pop(id_salvataggio, None)
    if not archivio.elimina(id_salvataggio):
        raise HTTPException(404, "salvataggio non trovato")
    return {"ok": True}


@app.get("/api/immagini/{nome}")
def immagine_carta(nome: str) -> FileResponse:
    conn = database.connetti()  # non quella condivisa: le immagini si servono in parallelo al resto
    try:
        file = immagini.ottieni(conn, nome)
    finally:
        conn.close()
    if file is None:
        raise HTTPException(404, "immagine non disponibile")
    return FileResponse(file, media_type="image/jpeg", headers={"Cache-Control": "max-age=604800"})


@app.get("/api/giudice")
def chiedi_al_giudice(q: str) -> dict:
    return giudice.rispondi(q)


class FileDelSito(StaticFiles):
    """Pagine, script e stili si ricontrollano a ogni apertura (Cache-Control: no-cache, poi ETag): così dopo un
    aggiornamento il browser — Safari sull'iPad in particolare — non continua a usare i file vecchi."""

    async def get_response(self, path, scope):
        risposta = await super().get_response(path, scope)
        risposta.headers["Cache-Control"] = "no-cache"
        return risposta


@app.get("/api/versione")
def versione() -> dict:
    return {"versione": VERSIONE}


app.mount("/", FileDelSito(directory=Path(__file__).resolve().parent.parent / "web", html=True), name="web")
