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

from app import aggiornamento, allenatore, maestro, sapere_da_pro, sincro_mazzi
from app.cards import condivisione, database, immagini, mazzi, scryfall, tcdecks
from app.cards.regole_swedish import carica_regole
from app.engine import combattimento, mana
from app.engine.eventi import Evento
from app.engine.abilita import analizza_abilita
from app.engine.azioni import descrivi_bersaglio
from app.engine.stato import NOMI_COLORI, PAREGGIO, PAROLE_CHIAVE, PROTEZIONI_INGLESE, Fase, Partita
from app.engine.effetti import bersaglio_legale, nome_tipo
from app.engine.validazione import fonti_di_mana, max_bersagli, puo_attivare, puo_giocare_terra, puo_lanciare, puo_tappare, tipo_bersaglio
from app.engine.zone import Zona
from app.judge.giudice import Giudice
from app.ai import consigli
from app.ai.sideboard import scegli_cambi
from app.incontro import Incontro, Lista
from app.torneo import Partecipante, Torneo
from app.commands.esegui import proposta_pagamento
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
        tavolo_libero.clear()  # lo studio del Maestro a fine partita si ferma (vedi _studia_da_sola)
        try:
            yield
        finally:
            tavolo_libero.set()


tavolo_libero = threading.Event()  # nessuna richiesta /api/ in corso
tavolo_libero.set()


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
for _inc in partite.values():  # l'Allenatore non è più nel tavolo (2026-12-14, Marco: «allenatore non serve»): un
    _inc.allenamento, _inc.fermata = False, None  # incontro salvato acceso fermerebbe le mosse senza pop-up
costruttore = database.CostruttoreMazzi()
conn_carte = database.connetti()
database.carica_carte_base(conn_carte)  # aggiunge le carte di prova mancanti; quelle di Scryfall non si toccano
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
sincro_mazzi.pubblica_dal_negozio()  # i mazzi del negozio al PC di casa (solo sul PC che pubblica)
condivisione.pubblica(conn_carte)  # i mazzi del PC anche sull'iPad (solo se c'è la chiave di GitHub)
giudice = Giudice()


class RichiestaComando(BaseModel):
    testo: str
    forza: bool = False  # con l'allenatore acceso: esegui senza farla controllare (scelta già fatta nel pop-up)


class RichiestaAllenatore(BaseModel):
    attivo: bool


AUTOMATICO = "auto"  # l'avversaria sceglie a caso uno dei tuoi mazzi


class RichiestaPartita(BaseModel):
    mazzo: str = MAZZO_UMANO_PREDEFINITO
    mazzo_avversaria: str = AUTOMATICO
    allenamento: bool = False


class TestoMazzo(BaseModel):
    testo: str


LUNGHEZZA_MASSIMA_NOME = 80
CARTE_MINIME_IMPORTATE = 500  # sotto questo numero il database ha solo le carte di prova (carte_base.json)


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


# Magie che distruggono il bersaglio: tra le risposte a una giocata dell'avversaria si propongono solo se hanno almeno
# un bersaglio legale dell'avversaria (Disenchant non è una risposta a una creatura se gli artefatti in campo sono
# tuoi). Restano lanciabili dalla mano anche sui tuoi permanenti, perché le regole lo permettono.
_SOLO_CONTRO_AVVERSARIA = {"artefatto_o_incantesimo", "artefatto", "terra", "creatura_non_nera_non_artefatto"}


def _bersagli_legali(p: Partita, tipo: str | None, fonte) -> list[str]:
    """Riferimenti («carta:<id>», «giocatore:<nome>», «pila:<id>», «cimitero:<id>») bersagliabili adesso da `fonte`."""
    if not tipo:
        return []
    return [r for r in _bersagli_possibili(p) if bersaglio_legale(p, tipo, r, fonte)]


def _ora_e_bersagli(p: Partita, g, z, c, a) -> dict:
    ora = g.nome == UMANO and z == Zona.CAMPO and puo_attivare(p, UMANO, c, a) is None
    bersagli = _bersagli_legali(p, a.bersaglio, c) if ora and a.bersaglio and a.bersaglio != "avversario" else []
    senza_bersagli = bool(ora and a.bersaglio and a.bersaglio != "avversario" and not bersagli)
    if senza_bersagli:
        ora = False  # niente bersagli legali: l'abilità non si può attivare
    motivo = puo_attivare(p, UMANO, c, a) if g.nome == UMANO and z == Zona.CAMPO else None
    if senza_bersagli:
        motivo = f"non c'è un bersaglio possibile, serve {nome_tipo(a.bersaglio)}"
        if a.tipo == "trasmuta":  # Ashnod's Transmogrant: «target nonartifact creature»
            motivo += " (dopo un Transmogrant la creatura è un artefatto: un secondo non la può bersagliare)"
    return {"ora": ora, "bersagli": bersagli, "motivo": motivo, "senza_bersagli": senza_bersagli,
            "in_combattimento": not ora and _anima_in_combattimento(p, g, z, c, a)}


def _anima_in_combattimento(p: Partita, g, z, c, a) -> bool:
    """Jade Statue (2026-11-21, «jade statue non va ancora»): si anima solo in combattimento, ma nella principale 1
    la si toccava come le creature per attaccare e il tavolo rispondeva «ora non può...». Qui si dice se, andando al
    combattimento, l'abilità si potrebbe attivare e la carta attaccare: il tavolo offre «Anima e vai al combattimento»."""
    if not (a.solo_in_combattimento and a.tipo == "anima" and g.nome == UMANO and z == Zona.CAMPO):
        return False
    if (p.fase != Fase.PRINCIPALE_1 or p.vincitore or p.pila or p.scelta or c.tappata
            or p.giocatore_attivo.nome != UMANO or p.giocatore_con_priorita.nome != UMANO
            or c.animata or c.entrata_nel_turno == p.turno):  # appena lanciata: animata non potrebbe attaccare
        return False
    p.fase = Fase.COMBATTIMENTO  # solo per chiedere alla validazione; la vista non cambia la partita
    try:
        return puo_attivare(p, UMANO, c, a) is None
    finally:
        p.fase = Fase.PRINCIPALE_1


def _risposta_sensata(p: Partita, c) -> bool:
    """Il riquadro della giocata avversaria propone le magie che distruggono permanenti solo se colpiscono qualcosa
    legato a quella giocata: la carta che l'ha generata (Chaos Orb attivato, Hypnotic Specter che si innesca) o un
    suo bersaglio. Disenchant su Sol Ring non è una risposta a Sedge Troll (resta lanciabile dalla mano)."""
    tipo = tipo_bersaglio(c)
    if tipo not in _SOLO_CONTRO_AVVERSARIA:
        return True

    def dell_avversaria(rif: str) -> bool:
        trovato = p.trova_in_campo(rif.split(":", 1)[1]) if rif.startswith("carta:") else None
        return trovato is not None and trovato[0].nome != UMANO

    candidati = _bersagli_possibili(p)
    cima = p.pila[-1] if p.pila else None
    # Balance, Mind Twist, Armageddon...: stregonerie e istantanei senza bersaglio toccano tutto. In risposta ha senso
    # usare l'istantaneo su un suo permanente invece di perderlo (2026-11-28, Marco: «quando fa Balance devo poter
    # rispondere con un instant e non me lo fa fare»)
    globale = (cima is not None and not cima.abilita and not cima.innesco and not cima.bersagli
               and ("Sorcery" in cima.carta.tipo or "Instant" in cima.carta.tipo))
    if cima is not None and cima.controllore != UMANO and not globale:
        legati = {f"carta:{cima.carta.id}", *cima.bersagli}
        candidati = [r for r in candidati if r in legati]
    return any(dell_avversaria(r) and bersaglio_legale(p, tipo, r, c) for r in candidati)


def _mana_della_carta(p: Partita, g, c, z) -> dict:
    """Per tappare a mano le terre (e gli artefatti di mana) prima di lanciare: quali colori può dare adesso."""
    if g.nome != UMANO or z != Zona.CAMPO:
        return {}
    fonte = mana.fonte_in_partita(c, p.avversario_di(g.nome)[Zona.CAMPO])
    if fonte is None:
        return {}
    if fonte.sogno:  # Rasputin: un segnalino sogno per {C}, anche tappato
        from app.engine.validazione import puo_usare_sogni
        return {"mana": fonte.colori, "mana_ora": puo_usare_sogni(p, UMANO, c) is None}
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
                 "attivabili": [{"testo": a.testo, "bersaglio": a.bersaglio, "tipo": a.tipo,
                                 "sacrifica": a.sacrifica_tipo, **_ora_e_bersagli(p, g, z, c, a)}
                                for a in analizza_abilita(c)],
                 # solo i bersagli legali adesso: il tavolo evidenzia questi e non accetta altro
                 "bersagli": _bersagli_legali(p, tipo_bersaglio(c), c)
                 if g.nome == UMANO and z == Zona.MANO and tipo_bersaglio(c) else [],
                 # perché adesso non si può lanciare (mana, momento): il tavolo lo dice prima di far scegliere il bersaglio
                 "motivo": puo_lanciare(p, UMANO, c)
                 if g.nome == UMANO and z == Zona.MANO and not c.is_terra and not p.vincitore else None,
                 "puo_attaccare": g.nome == UMANO and z == Zona.CAMPO and _puo_attaccare_ora(p, c),
                 **_mana_della_carta(p, g, c, z),
                 "x": "X" in c.costo,
                 # Fireball: più bersagli, danni uguali per tutti; il tavolo fa il conto con il mana che hai
                 "divisa_con": sum(f.quantita for f in fonti_di_mana(p, UMANO) if not f.solo_artefatti)
                 + sum(n for k, n in g.riserva.items() if k != "A")
                 if g.nome == UMANO and z == Zona.MANO and not c.is_terra and max_bersagli(c) != 1 else None,
                 "pedina": c.pedina, "colori_pedina": c.colori_pedina,
                 "sogni": getattr(c, "sogni", 0), "scudi_danno": getattr(c, "scudi_danno", 0),  # Rasputin
                 "anche_artefatto": c.anche_artefatto,  # Ashnod's Transmogrant
                 "terra_e": c.tipo_base if c.palude and c.tipo_base else None,  # Phantasmal Terrain, Evil Presence
                 "testo_cambiato": c.testo_prima is not None,  # Magical Hack
                 "passaterre": c.passaterre if z == Zona.CAMPO and c.is_creatura else [],
                 "rubata": c.rubata_da is not None,  # Control Magic, Steal Artifact, Old Man of the Sea
                 "trattiene": t[1].nome if c.trattiene and (t := p.trova_in_campo(c.trattiene[0])) else None,
                 "urla": getattr(c, "urla", 0),  # All Hallow's Eve rimossa dal gioco
                 "copia_di": (getattr(c, "copia_da", None) or {}).get("nome"),  # Copy Artifact che copia questa carta
                 "appena_entrata": p.ha_debolezza_da_evocazione(c),
                 "giocabile": g.nome == UMANO and z in (Zona.MANO, Zona.CAMPO) and _giocabile(p, c, z == Zona.MANO),
                 "risposta": g.nome == UMANO and z == Zona.MANO and _risposta_sensata(p, c)}
                for c in g[z]]

    giocatori = []
    rivelate = any(c.nome == "Field of Dreams" for g in p.giocatori for c in g[Zona.CAMPO])
    for g in p.giocatori:
        dati = {"nome": g.nome, "vita": g.vita, "veleno": g.veleno, "grimorio": len(g[Zona.GRIMORIO]),
                "riserva": mana.formatta(g.riserva),
                "campo": zona(g, Zona.CAMPO), "cimitero": zona(g, Zona.CIMITERO),
                "vigilie": [{"nome": c.nome, "urla": c.urla} for c in g[Zona.RIMOSSE]
                            if getattr(c, "urla", 0)],  # All Hallow's Eve in attesa
                "rukh_in_arrivo": sum(1 for chi, _ in p.uova_schiuse if chi == g.nome),  # Rukh Egg rotti
                "mano": zona(g, Zona.MANO) if g.nome == UMANO else len(g[Zona.MANO]),
                "cima": g[Zona.GRIMORIO][-1].nome if rivelate and g[Zona.GRIMORIO] else None}  # Field of Dreams
        giocatori.append(dati)
    return {
        "id": p.id, "turno": p.turno, "fase": p.fase.value, "attivo": p.giocatore_attivo.nome,
        "priorita": p.giocatore_con_priorita.nome,
        "pila": [{"id": o.id, "nome": o.descrizione, "controllore": o.controllore, "x": o.x, "carta": o.carta.nome,
                  "id_carta": o.carta.id,  # le scelte tra carte (Reverse Damage) si fanno toccando anche la pila
                  "tipo": "abilita" if o.abilita else "innesco" if o.innesco else "magia",
                  "colori": "".join(sorted(o.carta.colori)),
                  "testo": o.innesco.testo if o.innesco else o.abilita.testo if o.abilita else o.carta.testo,
                  "bersaglio": ", ".join(descrivi_bersaglio(p, b) for b in o.bersagli) if o.bersagli else None,
                  "bersagli": o.bersagli} for o in p.pila],  # il tavolo segna QUALE carta (tre Serendib uguali)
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
        # Rukh Egg schiuso: animazione del drago (tanti eventi: con «Fine turno» segue tutto il turno dell'avversaria)
        "rukh_nati": [{"chiave": e.quando, "carta": e.dati["carta"]}
                      for e in p.registro.ultimi(200) if e.dati.get("schiuso")],
        "monete": [{"chiave": e.quando, "chi": e.giocatore, "fonte": e.dati["fonte"], "testa": e.dati["testa"],
                    "vale": e.dati["vale"]} for e in p.registro.ultimi(200) if e.tipo == "moneta"],
        # Animate Dead, All Hallow's Eve, Hell's Caretaker: le creature riesumate (animazione dopo il disegno)
        "riesumazioni": [{"chiave": e.quando, "fonte": e.dati.get("fonte"), "creature": e.dati["riesumate"]}
                         for e in p.registro.ultimi(60) if e.dati.get("riesumate")],
    }


def _vista_scelta(p: Partita) -> dict | None:
    s = p.scelta
    if s is None or s.giocatore != UMANO:
        return None
    if s.tipo in ("cerca", "scegli"):
        # dal_cimitero: tutte le candidate sono nel tuo cimitero (Recall): il tavolo apre il pop-up del cimitero
        cimitero = {c.id for c in p.giocatore(UMANO)[Zona.CIMITERO]}
        grimorio = {c.id: {"tipo": c.tipo, "costo": c.costo, "testo": c.testo} for c in p.giocatore(UMANO)[Zona.GRIMORIO]
                    if c.id in s.dati["carte"]}  # Demonic Tutor: solo le carte tra cui stai scegliendo
        return {"tipo": "cerca", "testo": s.testo, "fonte": s.dati["fonte"],
                "dal_cimitero": s.tipo == "scegli" and all(i in cimitero for i in s.dati["carte"]),
                "carte": [{"id": i, "nome": n, **grimorio.get(i, {})} for i, n in s.dati["carte"].items()]}
    if s.tipo == "sylvan":
        return {"tipo": "sylvan", "fase": s.dati["fase"], "testo": s.testo, "fonte": s.dati["fonte"],
                "testo_carta": s.dati.get("testo_carta", ""), "vita": p.giocatore(UMANO).vita,
                "da_scegliere": s.dati.get("da_scegliere", 0),
                "carte": [{"id": i, "nome": n} for i, n in s.dati.get("carte", {}).items()]}
    if s.tipo == "chain":
        from app.engine.azioni import COSTO_COPIA_CHAIN, bersagli_copia_chain
        return {"tipo": "chain", "testo": s.testo, "fonte": s.dati["fonte"], "costo": COSTO_COPIA_CHAIN,
                "bersagli": bersagli_copia_chain(p, s.dati["carta"])}
    if s.tipo == "salta_turno":
        return {"tipo": "salta_turno", "testo": s.testo, "fonte": s.dati["fonte"]}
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
    return {"ok": True, "partite": len(partite), "rete": bool(os.environ.get("OSA_PASSWORD"))}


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
    return Lista(analisi["mazzo"], mazzi.sideboard_nei_limiti(analisi["mazzo"], sideboard))


# «Annulla mossa»: per ogni incontro, com'era prima di ciascuno degli ultimi comandi dell'umano che hanno cambiato la
# partita (testo del comando, incontro in pickle). Solo in memoria: dopo un riavvio non si annulla più. Il caso della
# partita (partita.rng) è dentro lo stato, quindi rigiocando la stessa mossa esce lo stesso risultato.
MAX_ANNULLABILI = 20
annullabili: dict[str, list[tuple[str, bytes]]] = {}


def _torneo_vinto(inc: Incontro) -> bool:
    """L'umano ha appena vinto la finale del torneo di questo incontro (animazione da campione nel tavolo)."""
    t = tornei.get(inc.torneo) if inc.torneo else None
    return bool(t and t.campione and t.campione.umano and t.turni[-1][0].id_incontro == inc.id)


def vista_incontro(inc: Incontro) -> dict:
    pila_annulla = annullabili.get(inc.id, [])
    return {**vista(inc.partita), "id": inc.id, "revisione": revisioni.get(inc.id, 0), "incontro": {
        "annullabili": len(pila_annulla), "da_annullare": pila_annulla[-1][0] if pila_annulla else None,
        "numero": inc.numero, "vittorie": inc.vittorie, "esiti": inc.esiti, "lancio_moneta": inc.lancio_moneta,
        "vincitore": inc.vincitore, "prossima_possibile": bool(inc.partita.vincitore and not inc.vincitore),
        "mazzo_avversaria": inc.avversaria,
        "allenamento": inc.allenamento,
        "torneo": inc.torneo or None,
        "torneo_vinto": _torneo_vinto(inc),
        "nome_torneo": tornei[inc.torneo].nome if inc.torneo in tornei else None,
        "liste": ({"mazzo": inc.liste[UMANO].mazzo, "sideboard": inc.liste[UMANO].sideboard}
                  if inc.partita.vincitore and not inc.vincitore else None)}}


@app.post("/api/partite")
def crea_partita(richiesta: RichiestaPartita | None = None) -> dict:
    """Crea un incontro al meglio di tre e ne avvia la prima partita."""
    richiesta = richiesta or RichiestaPartita()
    regole = carica_regole()
    mazzo_ai = richiesta.mazzo_avversaria
    if mazzo_ai == AUTOMATICO:
        mazzo_ai = mazzi.scegli_mazzo_avversaria(conn_carte, random.Random(), richiesta.mazzo) or MAZZO_AI_PREDEFINITO
    inc = Incontro(
        [UMANO, AI],
        {UMANO: _carica_lista(richiesta.mazzo), AI: _carica_lista(mazzo_ai)},
        costruttore,
        opzioni={"mana_burn": regole.mana_burn, "mulligan": regole.mulligan == "london"},
        scelte_manuali={UMANO}, avversaria=mazzo_ai, mazzo_umano=richiesta.mazzo)
    inc.allenamento = richiesta.allenamento
    partite[inc.id] = inc
    inc.partita.registro.aggiungi(Evento(1, "inizio", AI, "mazzo", f"L'avversaria gioca «{mazzo_ai}»"))
    avanza(inc.partita, UMANO, AI)
    _salva(inc)
    return vista_incontro(inc)


# Sincronia tra dispositivi (PC e iPad aperti sullo stesso server): ogni salvataggio fa un «giro» in più e ricorda
# cosa è cambiato per ultimo; il tavolo e la pagina del torneo chiedono /api/sincronia ogni secondo e mezzo e, se
# qualcosa è cambiato altrove, si ridisegnano (o passano all'incontro che si sta giocando sull'altro dispositivo).
sincronia = {"giro": 0, "tipo": None, "id": None}
revisioni: dict[str, int] = {}  # id di incontro o torneo -> numero di modifiche da quando il server è partito


def _cambiato(tipo: str, id_: str) -> None:
    sincronia["giro"] += 1
    sincronia["tipo"], sincronia["id"] = tipo, id_
    revisioni[id_] = revisioni.get(id_, 0) + 1


def _salva(inc: Incontro) -> None:
    """Salva l'incontro, o il torneo che lo contiene."""
    if inc.torneo and inc.torneo in tornei:
        _salva_torneo(tornei[inc.torneo])
        _cambiato("incontro", inc.id)
        return
    _cambiato("incontro", inc.id)
    punteggio = "-".join(str(inc.vittorie[g]) for g in inc.giocatori)
    stato = f"vince {inc.vincitore}" if inc.vincitore else f"partita {inc.numero}"
    archivio.salva("incontro", inc.id, inc, f"Contro «{inc.avversaria}», {punteggio}, {stato}")


def _salva_torneo(t: Torneo) -> None:
    nome = t.nome if t.nome.startswith("Top 8") else f"Top 8 di {t.nome}"  # i tornei salvati prima: nomi TCDecks
    _cambiato("torneo", t.id)
    archivio.salva("torneo", t.id, t, f"{nome}: {t.fase}")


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
decisioni_dojo: dict[tuple[str, int], list[tuple[bytes, str]]] = {}
analisi_fatte: dict[tuple[str, int], dict] = {}
STUDIO_AUTOMATICO = True  # a fine partita il Maestro studia da solo (spento nei test)
carte_registrate: set[tuple[str, int]] = set()


def _registra_decisione(inc: Incontro, prima_partita: bytes, testo: str, numero: int) -> None:
    if testo.strip().lower().startswith(DECISIONI):
        voci = decisioni_dojo.setdefault((inc.id, numero), [])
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
# Diario del Maestro (app/maestro.py): per ogni incontro le decisioni importanti dell'umano, con la posizione di
# prima, rivedute subito in processi a parte (`maestro.avvia`) e raccolte a fine partita. Solo in memoria, come «Annulla mossa»: chiudendo il gioco si perde.
diario: dict[str, list[dict]] = {}


def _chiudi_fermata(inc: Incontro, testo: str, forza: bool) -> dict | None:
    """Dopo un «✋ Aspetta!» dell'allenatore: ricorda nella pagella se l'umano ha seguito il consiglio."""
    fermata, inc.fermata = inc.fermata, None
    if not fermata:
        return None
    if forza and fermata["comandi"] and testo.strip() == fermata["comandi"][0]:
        esito = "seguito"
    elif forza and testo.strip() == fermata["testo"]:
        esito = "ignorato"
    else:
        esito = "ripensato"  # «Ci ripenso» e poi un'altra mossa
    nota = {k: v for k, v in fermata.items() if k != "maestro"}
    inc.note_allenatore.append({**nota, "esito": esito})
    return {**fermata, "esito": esito}


@app.post("/api/partite/{id_partita}/pagamento")
def pagamento(id_partita: str, richiesta: RichiestaComando) -> dict:
    """Riquadro «Paga il mana»: costo, fonti e scelta automatica per il comando, prima di mandarlo."""
    inc = _incontro(id_partita)
    return {"proposta": proposta_pagamento(inc.partita, UMANO, richiesta.testo)}


@app.post("/api/partite/{id_partita}/comando")
def comando(id_partita: str, richiesta: RichiestaComando) -> dict:
    inc = _incontro(id_partita)
    p = inc.partita
    nota = None
    importante = not p.vincitore and allenatore.da_controllare(richiesta.testo)
    giudicata, giudizio = False, None  # per il Maestro: mossa già giudicata dall'allenatore, e come
    if inc.allenamento and not richiesta.forza and importante:
        verdetto = allenatore.esamina(p, UMANO, AI, richiesta.testo, inc.viste[AI])
        if verdetto and verdetto.ferma:  # la mossa NON si esegue: prima l'umano sceglie nel pop-up
            inc.fermata = {"tipo": "fermata", "testo": richiesta.testo.strip(), "partita": inc.numero,
                           "turno": p.turno, "differenza": verdetto.differenza,
                           **verdetto.vista(), "maestro": maestro.giudizio(verdetto, p, UMANO)}
            return {"messaggio": "", "allenatore": verdetto.vista(), "partita": vista_incontro(inc)}
        giudicata, giudizio = True, maestro.giudizio(verdetto, p, UMANO)
        if verdetto and not verdetto.vuoto:
            nota = verdetto.vista()
            if verdetto.lode:
                inc.note_allenatore.append({"tipo": "lode", "partita": inc.numero, "turno": p.turno,
                                            "testo": richiesta.testo.strip(), "lode": verdetto.lode})
    if inc.fermata:
        chiusa = _chiudi_fermata(inc, richiesta.testo, richiesta.forza)
        if chiusa and chiusa["esito"] != "ripensato":  # consiglio ignorato = errore; seguito = mossa giusta
            giudicata, giudizio = True, chiusa.get("maestro") if chiusa["esito"] == "ignorato" else None
    # le mosse forzate senza fermata sono i comandi successivi di «Fai come dico io»: già giuste
    da_rivedere = importante and not giudicata and not richiesta.forza
    voce = maestro.voce_da_rivedere(inc.numero, richiesta.testo, p, inc.viste[AI]) if da_rivedere else None
    if importante and giudicata:
        voce = maestro.voce_gia_rivista(inc.numero, richiesta.testo, p, giudizio)
    numero = inc.numero
    prima_partita = pickle.dumps(p) if p and not p.vincitore else None  # per il Dojo del Maestro Miyagi
    prima, eventi_prima = pickle.dumps(inc), len(inc.partita.registro.eventi)
    messaggio = esegui_comando(inc.partita, UMANO, AI, richiesta.testo, giudice)
    if len(inc.partita.registro.eventi) != eventi_prima:  # la mossa ha cambiato la partita (ogni modifica ha il suo evento)
        pila_annulla = annullabili.setdefault(inc.id, [])
        pila_annulla.append((richiesta.testo.strip(), prima))
        del pila_annulla[:-MAX_ANNULLABILI]
        if voce:
            diario.setdefault(inc.id, []).append(voce)
            maestro.avvia(voce, UMANO, AI)  # il Maestro la rivede subito, in un processo a parte
        if prima_partita:
            _registra_decisione(inc, prima_partita, richiesta.testo, numero)
    inc.registra_esito()
    _carte_giocate_da_marco(inc, numero)
    if inc.partita and inc.partita.vincitore and STUDIO_AUTOMATICO:
        _studia_da_sola(inc, numero)
    if inc.vincitore and inc.torneo in tornei:
        tornei[inc.torneo].registra_incontro(inc)
        annullabili.pop(inc.id, None)  # il risultato è già nel tabellone del torneo
    _salva(inc)
    return {"messaggio": messaggio, "partita": vista_incontro(inc), "allenatore": nota}


@app.post("/api/partite/{id_partita}/allenatore")
def accendi_allenatore(id_partita: str, richiesta: RichiestaAllenatore) -> dict:
    """Accende o spegne la modalità allenamento per questo incontro."""
    inc = _incontro(id_partita)
    inc.allenamento = richiesta.attivo
    inc.fermata = None
    _salva(inc)
    return vista_incontro(inc)


@app.get("/api/partite/{id_partita}/allenatore/consiglio")
def consiglio_allenatore(id_partita: str) -> dict:
    """«Cosa farebbe un pro?» adesso (senza conoscere le carte nascoste dell'avversaria)."""
    inc = _incontro(id_partita)
    return allenatore.consiglio_ora(inc.partita, UMANO, AI, inc.viste[AI])


@app.get("/api/partite/{id_partita}/allenatore/pagella")
def pagella_allenatore(id_partita: str) -> dict:
    """Come hai giocato: la partita in corso (o appena finita) e tutto l'incontro."""
    inc = _incontro(id_partita)
    return {"partita": allenatore.pagella(inc.note_allenatore, inc.numero), "numero": inc.numero,
            "incontro": allenatore.pagella(inc.note_allenatore)}


@app.post("/api/partite/{id_partita}/maestro")
def maestro_rivede(id_partita: str, numero: int | None = None) -> dict:
    """Il Maestro del Dojo rivede le tue mosse della partita `numero` (di solito l'ultima finita) per circa due
    secondi e dice cosa ha trovato finora: il tavolo richiama finché `finito` è vero."""
    inc = _incontro(id_partita)
    if numero is None:
        numero = inc.numero if inc.partita.vincitore or inc.numero == 1 else inc.numero - 1
    voci = [v for v in diario.get(inc.id, []) if v["partita"] == numero]
    maestro.rivedi(voci, UMANO, AI)
    vincitore = inc.esiti[numero - 1] if len(inc.esiti) >= numero else None
    return maestro.recensione(voci, numero, vincitore, UMANO)


@app.get("/api/partite/{id_partita}/allenatore/mazzo")
def guida_del_mazzo(id_partita: str) -> dict:
    """Come si gioca il tuo mazzo: piano di gioco, mulligan e carte chiave."""
    inc = _incontro(id_partita)
    mazzo = inc.liste[UMANO].mazzo
    info = {n: c for n in mazzo if (c := database.cerca(conn_carte, n))}
    return sapere_da_pro.guida_mazzo(mazzo, info)


@app.post("/api/partite/{id_partita}/annulla")
def annulla_mossa(id_partita: str) -> dict:
    """Riporta l'incontro a com'era prima dell'ultimo comando dell'umano (comprese le risposte dell'avversaria)."""
    inc = _incontro(id_partita)
    pila_annulla = annullabili.get(inc.id)
    if not pila_annulla:
        raise HTTPException(400, "Non c'è nessuna mossa da annullare.")
    testo, dati = pila_annulla.pop()
    copia = pickle.loads(dati)
    inc.__dict__.clear()  # sul posto: lo stesso oggetto può stare anche dentro un torneo
    inc.__dict__.update(copia.__dict__)
    p = inc.partita
    if inc.id in diario:  # le mosse annullate escono anche dal diario del Maestro
        tenute = [v for v in diario[inc.id] if v["partita"] != inc.numero or v["eventi"] < len(p.registro.eventi)]
        for v in diario[inc.id]:
            if v not in tenute:
                maestro.dimentica(v)
        diario[inc.id] = tenute
    if (voci := decisioni_dojo.get((inc.id, inc.numero))) and voci[-1][1] == testo:
        voci.pop()  # anche il Dojo del Maestro Miyagi la dimentica
    p.registro.aggiungi(Evento(p.turno, p.fase.value, UMANO, "annulla", f"{UMANO} annulla la mossa «{testo}»"))
    _salva(inc)
    return {"messaggio": f"Mossa annullata: «{testo}».", "partita": vista_incontro(inc)}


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
    if in_studio:  # la sta già studiando da sola (fine partita): si aspetta quella, che intanto non deve cedere
        studio_atteso.add(chiave)
        try:
            in_studio.join()
        finally:
            studio_atteso.discard(chiave)
    if chiave in analisi_fatte:
        return analisi_fatte[chiave]
    return _analizza(inc, inc.numero)


def _analizza(inc: Incontro, numero: int) -> dict:
    from app import dojo
    from app.ai import maestro
    chiave = (inc.id, numero)
    voci = [(pickle.loads(p), testo) for p, testo in decisioni_dojo.get(chiave, [])]
    if not voci:
        return {"decisioni": 0, "errori": [], "messaggio": "Non ho decisioni da analizzare per questa partita."}
    p = inc.partita if inc.numero == numero else voci[-1][0]
    finita = numero != inc.numero or bool(p and p.vincitore)
    esito = ("in corso" if not finita else "finita" if numero != inc.numero
             else "vinta" if p.vincitore == UMANO else "persa" if p.vincitore == AI else "pari")
    # a partita finita il Maestro e l'avversaria imparano dalle alternative rigiocate (app/ai/esperienza.py)
    import sys
    # nel browser lo studio blocca la pagina (niente thread): più corto, le decisioni importanti vengono prima
    tempo = {"limite_totale": 20.0} if sys.platform == "emscripten" else {}
    risultato = maestro.analizza_partita(voci, UMANO, impara=finita, **tempo)
    info = {"incontro": inc.id, "partita": numero, "esito": esito,
            "mazzo": getattr(inc, "mazzo_umano", ""), "avversaria": inc.avversaria}
    if finita:
        dojo.salva_analisi(risultato, info)
        decisioni_dojo.pop(chiave, None)
        analisi_fatte[chiave] = risultato
    return risultato


@app.post("/api/partite/{id_partita}/studio")
def prepara_studio(id_partita: str, numero: int) -> dict:
    """Solo nel browser (iPad): mette da parte la partita finita per lo studio in un Worker (app/studio.py)."""
    from app import studio
    inc = _incontro(id_partita)
    esito = inc.esiti[numero - 1] if len(inc.esiti) >= numero else None
    info = {"incontro": inc.id, "partita": numero,
            "esito": "finita" if not esito else "vinta" if esito == UMANO else "persa" if esito == AI else "pari",
            "mazzo": getattr(inc, "mazzo_umano", ""), "avversaria": inc.avversaria}
    voci = [v for v in diario.get(inc.id, []) if v["partita"] == numero]
    file = studio.prepara(f"{inc.id}-{numero}", voci, decisioni_dojo.pop((inc.id, numero), []), info)
    diario[inc.id] = [v for v in diario.get(inc.id, []) if v["partita"] != numero]  # libera la memoria
    return {"file": file}


analisi_in_corso: dict[tuple[str, int], object] = {}
studio_atteso: set[tuple[str, int]] = set()  # «Dove ho sbagliato?» aspetta lo studio: niente pause


def _aspetta_il_tavolo(chiave: tuple[str, int]) -> None:
    """Per lo studio in un thread: aspetta che il tavolo non stia servendo una richiesta (la mossa dell'avversaria
    va a piena velocità), salvo che sia proprio una richiesta ad aspettare lo studio."""
    while not tavolo_libero.wait(0.1):
        if chiave in studio_atteso:
            return


def _studia_da_sola(inc: Incontro, numero: int) -> None:
    """A fine partita (solo sul PC: nel browser non ci sono thread) il Maestro rigioca da solo le decisioni, così
    impara da ogni partita anche se Marco non chiede «Dove ho sbagliato?». Lavora su copie: non tocca l'incontro."""
    import sys
    import threading
    chiave = (inc.id, numero)
    if sys.platform == "emscripten" or chiave in analisi_fatte or chiave in analisi_in_corso or not decisioni_dojo.get(chiave):
        return

    def lavora():
        from app.ai import previsione
        try:
            with previsione.cedendo(lambda: _aspetta_il_tavolo(chiave)):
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
def allenatore_del_maestro(id_partita: str) -> dict:
    """L'allenatore: prova le mosse possibili due turni avanti e dice per ognuna come va a finire, cosa risponde di
    solito l'avversaria e la lezione studiata (app/ai/maestro.py). Non cambia la partita."""
    from app.ai import maestro
    inc = _incontro(id_partita)
    return maestro.allenatore(inc.partita, UMANO, dict(inc.viste.get(AI, {})))


@app.post("/api/partite/{id_partita}/sideboard")
def cambia_sideboard(id_partita: str, cambi: CambiSideboard) -> dict:
    inc = _incontro(id_partita)
    annullabili.pop(inc.id, None)  # tra una partita e l'altra non si torna indietro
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
    nomi = set(lista.mazzo) | set(lista.sideboard) | set(viste) | set(inc.liste[AI].mazzo) | set(inc.viste[UMANO])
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
    vincitore = inc.partita.vincitore
    # la prossima la inizia chi ha perso; dopo un pareggio chi aveva iniziato
    prossimo = inc.primo if not vincitore or vincitore == PAREGGIO else (AI if vincitore == UMANO else UMANO)
    return {**consigli.consiglia(lista.sideboard, lista.mazzo, viste, info, inizi=prossimo == UMANO,
                                 mie_viste=inc.viste[UMANO]),
            "base": base, "promemoria": promemoria}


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
    annullabili.pop(inc.id, None)  # nuova partita: le mosse di quella finita non si annullano più
    try:
        if inc.partita.vincitore and not inc.vincitore:
            _sideboard_avversaria(inc)
        inc.prossima()
    except ValueError as e:
        raise HTTPException(400, str(e))
    avanza(inc.partita, UMANO, AI)
    _salva(inc)
    return vista_incontro(inc)


@app.get("/api/memoria")
def memoria_partite() -> dict:
    """Cosa ha imparato il gioco dalle partite giocate (app/memoria.py): per tipo di mazzo, le carte che vincono."""
    from app import memoria
    return memoria.riepilogo()


@app.get("/api/memoria/errori")
def memoria_errori() -> dict:
    """Per il Dojo: i tuoi errori ricorrenti (con il kata) e le lezioni che l'avversaria ha imparato dai suoi."""
    from app import memoria
    return memoria.riepilogo_errori()


@app.get("/api/carte")
def cerca_carte(q: str = "", limite: int = 30, colore: str = "", tipo: str = "") -> list[dict]:
    return database.cerca_per_testo(conn_carte, q, min(limite, 100), colore, tipo)


@app.get("/api/carte/stato")
def stato_carte() -> dict:
    """Quante carte ha il database: con le sole carte di prova quasi ogni lista vera ha carte sconosciute."""
    n = conn_carte.execute("SELECT COUNT(*) FROM carte").fetchone()[0]
    return {"carte": n, "solo_prova": n < CARTE_MINIME_IMPORTATE}


@app.get("/api/sincro-mazzi")
def stato_sincro_mazzi() -> dict:
    """Il pulsante «Sincronizza mazzi adesso» c'è solo nel gioco installato (PC di casa)."""
    stato = sincro_mazzi.leggi_stato()
    return {"disponibile": aggiornamento.installazione() is not None, "esportato": stato.get("esportato"),
            "importato": stato.get("importato")}


@app.post("/api/sincro-mazzi")
def sincronizza_mazzi() -> dict:
    """Scarica subito i mazzi pubblicati dal negozio (`app/sincro_mazzi.py`), come all'avvio."""
    import urllib.error
    token = aggiornamento.codice_di_accesso()
    if token is None:
        raise HTTPException(400, "manca il codice di accesso di GitHub: chiudi il gioco e riaprilo, te lo chiede "
                                 "all'avvio")
    try:
        r = sincro_mazzi.sincronizza(conn_carte, token)
    except urllib.error.HTTPError as e:
        raise HTTPException(502, "GitHub non accetta il codice di accesso (forse è scaduto): chiudi il gioco e "
                                 "riaprilo per inserirne uno nuovo" if e.code in (401, 403)
                            else f"GitHub non risponde bene ({e.code})")
    except (OSError, ValueError, KeyError) as e:
        raise HTTPException(502, f"non riesco a scaricare i mazzi ({e})")
    return {**r, "messaggio": sincro_mazzi.riepilogo(r)}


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
        sincro_mazzi.pubblica_dal_negozio()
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
    if len(nome.strip()) > LUNGHEZZA_MASSIMA_NOME or "\t" in nome or "\n" in nome:
        raise HTTPException(400, "nome del mazzo troppo lungo: forse hai incollato la lista nel campo «Nome»? "
                                 "La lista va nella scheda «Testo / incolla lista».")
    mazzo, sideboard, errori = mazzi.analizza_testo(corpo.testo)
    if errori:
        raise HTTPException(400, "righe non capite: " + "; ".join(errori))
    analisi = mazzi.analizza(conn_carte, mazzo, sideboard)
    mazzi.salva(conn_carte, nome.strip(), analisi["mazzo"], analisi["sideboard"])
    condivisione.pubblica(conn_carte)
    sincro_mazzi.pubblica_dal_negozio()
    return {"nome": nome.strip(), "testo": mazzi.formatta_testo(analisi["mazzo"], analisi["sideboard"]), **analisi}


@app.delete("/api/mazzi/{nome:path}")
def elimina_mazzo(nome: str) -> dict:
    if not mazzi.elimina(conn_carte, nome):
        raise HTTPException(404, "mazzo non trovato")
    condivisione.pubblica(conn_carte)
    sincro_mazzi.pubblica_dal_negozio()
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
    sincro_mazzi.pubblica_dal_negozio()
    return {"salvati": res.salvati, "errori": res.errori, "carte_sconosciute": sorted(res.carte_sconosciute)}


class IndirizzoMazzo(BaseModel):
    url: str


@app.post("/api/tcdecks/mazzo")
def importa_mazzo_tcdecks(corpo: IndirizzoMazzo) -> dict:
    res = tcdecks.importa_url(conn_carte, corpo.url)
    sincro_mazzi.pubblica_dal_negozio()
    return {"salvati": res.salvati, "errori": res.errori, "carte_sconosciute": sorted(res.carte_sconosciute)}


class RichiestaTorneo(BaseModel):
    mazzo: str = MAZZO_UMANO_PREDEFINITO  # il tuo mazzo


NOME_TORNEO = "Top 8 dei tuoi mazzi"


@app.get("/api/tornei-tcdecks")
def tornei_tcdecks() -> dict:
    """Gli ultimi tornei Old School di TCDecks con la top 8 già pronta, da scegliere nella pagina Torneo."""
    dati = tcdecks.elenco_tornei()
    return {"aggiornato": dati.get("aggiornato", ""), "errori": dati.get("errori", []),
            "tornei": [{"id": t["id"], "nome": t["nome"], "data": t.get("data", ""), "giocatori": t.get("giocatori"),
                        "mazzi": len(t["mazzi"])} for t in dati["tornei"]]}


@app.post("/api/tornei")
def crea_torneo(richiesta: RichiestaTorneo) -> dict:
    """Top 8 con i mazzi che hai caricato: il tuo più 7 scelti a caso tra gli altri (diversi finché bastano, poi
    qualcuno due volte), posti nel tabellone sorteggiati. Niente TCDecks né internet."""
    tuo = _carica_lista(richiesta.mazzo)
    rng = random.Random()
    altri = mazzi.tuoi_mazzi_giocabili(conn_carte, richiesta.mazzo)
    if not altri:
        raise HTTPException(400, "per la top 8 servono altri mazzi oltre al tuo: caricane almeno uno nella pagina Mazzi")
    rng.shuffle(altri)
    scelti = altri[:7] + [rng.choice(altri) for _ in range(7 - len(altri[:7]))]
    avvisi = []
    if len(altri) < 7:
        avvisi.append(f"hai solo {len(altri)} {'altro mazzo' if len(altri) == 1 else 'altri mazzi'}: "
                      "qualcuno compare più di una volta")
    posti = list(range(1, 9))
    rng.shuffle(posti)
    partecipanti = [Partecipante(posti[0], richiesta.mazzo, "", tuo, umano=True)]
    partecipanti += [Partecipante(posto, nome, "", _carica_lista(nome)) for posto, nome in zip(posti[1:], scelti)]
    regole = carica_regole()
    nomi = {n for p in partecipanti for n in list(p.lista.mazzo) + list(p.lista.sideboard)}
    t = Torneo(NOME_TORNEO, partecipanti, costruttore,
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


@app.get("/api/sincronia")
def leggi_sincronia(id: str = "") -> dict:
    """Per tenere allineati i dispositivi: il giro attuale, l'ultima cosa cambiata e la revisione di `id`."""
    return {**sincronia, "revisione": revisioni.get(id, 0) if id else None,
            "esiste": (id in partite or id in tornei) if id else None}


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
    _cambiato("eliminato", id_salvataggio)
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
