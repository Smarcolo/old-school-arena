"""Allenatore (modalità allenamento): guarda le mosse dell'umano e, quando una è chiaramente peggiore di quella che
farebbe l'avversaria esperta al suo posto, lo ferma PRIMA di eseguirla, spiega perché e lo lascia scegliere.

Come decide (da campione, non solo da esperta):
- la «mossa da esperta» è quella che `avversaria.agisci` (regole + ricerca) farebbe al posto dell'umano;
- in più l'allenatore prova TUTTE le mosse sensate dell'umano (`_candidate`: terre, magie con i bersagli migliori e
  la X giusta, abilità, attacchi, blocchi, fine turno): un primo giro con poche prove per tutte (`PROVE_LARGHE`), poi
  le migliori più a fondo (`PROVE`). Vince quella dell'esperta, a meno che un'altra sia meglio in modo netto
  (`MARGINE_CAMPIONE` e `T_MINIMO`): così trova anche le giocate che le regole dell'esperta non vedono;
- la tua mossa e la migliore si confrontano sulle stesse posizioni immaginate, prova per prova: ti ferma solo se la
  differenza è almeno `SOGLIA` e abbastanza costante da non essere fortuna (`_confronto`, `T_MINIMO`); nei casi
  dubbi gioca altre prove. L'analisi di una posizione si ricorda (`_ANALISI`): «Ci ripenso» e «Cosa farebbe un
  pro?» non la rifanno;
- lettura della mano (`lettura_mano`): se lei nel suo ultimo turno non ha giocato terre, le carte che aveva allora
  non sono terre, e le prove immaginano mani così; lettura della partita (`lettura_partita`): chi deve attaccare e
  chi difendersi, carte e mana, il conto delle sue carte già usate (ristrette, quattro copie);
- gli errori sicuri (terra dimenticata, letale mancato, magia dannosa su te stesso, blocco che ti fa morire) fermano
  anche con differenze piccole (`_errore_sicuro`);
- in più, consigli «da pro» a regole fisse (`_trucchi`): attaccare prima di lanciare, Bolt alla fine del turno
  avversario, esche contro le contromagie, non scoprirsi contro i Wrath già visti...

Non bara: ragiona su una copia della partita come la vede l'umano (`_pubblica` + `ricerca.immagina`: mano
dell'avversaria e grimori rimescolati) e, delle carte dell'avversaria, usa solo quelle viste in questo incontro (`viste`, informazione pubblica).
Le mosse si leggono spiando le funzioni del motore chiamate su quella copia (`_spia`): il motore resta l'unico a
cambiare lo stato, e la partita vera non si tocca finché l'umano non conferma.
"""
import inspect
import math
import pickle
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field

from app import regia
from app.ai import avversaria, ricerca
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni, combattimento, mana, mulligan
from app.engine.abilita import analizza_abilita
from app.engine.eventi import RegistroEventi
from app.engine.stato import Carta, Fase, Partita
from app.cards.regole_swedish import carica_regole
from app.engine.effetti import bersaglio_legale
from app.engine.validazione import puo_attivare, puo_giocare_terra, puo_lanciare, tipo_bersaglio
from app.engine.zone import Zona
from app.sapere_da_pro import DISTRUZIONE_TERRE as DISTRUZIONE_TERRE_DA_PRO
from app.sapere_da_pro import RIMOZIONI as RIMOZIONI_DA_PRO, consiglio_carta, perche_minaccia

PROVE = 16  # seguiti giocati per la tua mossa, quella dell'esperta e le candidate promettenti
PROVE_LARGHE = 6  # primo giro: seguiti per ogni altra mossa candidata, per scartare subito quelle peggiori
FINALISTE = 2  # quante candidate promettenti al massimo passano al secondo giro
MAX_CANDIDATE = 12  # mosse provate al massimo in una posizione (il tempo di attesa cresce con queste)
MAX_BERSAGLI = 3  # bersagli provati per ogni magia o abilità
MARGINE_CAMPIONE = 0.04  # di quanto una mossa trovata dall'allenatore deve battere quella dell'esperta
TURNI_DI_PRESSIONE = 6  # chi uccide l'altro in più turni di così non ha una vera pressione in campo
PESO_TERRA_IN_MANO = 0.5  # nel giudizio delle prove una terra in mano vale meno di una in campo (0,8) e di una magia (1)
SOGLIA = 0.08  # di quanto (su 0-1) la mossa dell'allenatore deve battere la tua per fermarti
SOGLIA_LODE = 0.15  # di quanto la tua deve battere la sua per una lode (più alta: le lodi per caso non insegnano)
T_MINIMO = 1.7  # quanto deve essere sicura la differenza (circa 95%) per fermarti o lodarti
T_DUBBIO = 0.8  # tra questo e T_MINIMO si fanno altre PROVE prima di decidere
SOGLIA_CERTO = -0.05  # errori sicuri (terra dimenticata, letale mancato...): ti ferma anche con differenze piccole
DA_CONTROLLARE = {"gioca", "lancia", "attiva", "attacca", "nonattacco", "blocca", "nonblocco", "passa", "fineturno",
                  "tengo", "mulligan"}
MOSSE_FINO_A_FINE_TURNO = 4  # «fine turno»: quante decisioni avanti guarda l'allenatore
SPAZZATUTTO = ("Wrath of God", "Balance", "Nevinyrral's Disk", "Earthquake", "Pestilence", "Hurricane",
               "Day of Judgment", "Jokulhaups", "Shatterstorm", "Tsunami", "Flashfires")
BRUCIATURE = avversaria.BRUCIATURE
CONTROMAGIE = ("Counterspell", "Mana Drain", "Spell Blast", "Power Sink", "Force Spike", "Mana Leak")


# ---------------------------------------------------------------------------------------------- le mosse

@dataclass
class Mossa:
    """Una decisione del giocatore, letta dalla funzione del motore che la esegue."""
    tipo: str  # terra, lancia, attiva, attacca, blocca, passa, fineturno, tappa, tengo, mulligan, infondo
    carta: Carta | None = None
    bersagli: list[str] = field(default_factory=list)
    nomi_bersagli: list[str] = field(default_factory=list)
    x: int = 0
    indice: int = 0  # abilità della carta
    sacrificio: Carta | None = None
    carte: list[Carta] = field(default_factory=list)  # attaccanti, carte da mettere in fondo
    bande: list[list[Carta]] = field(default_factory=list)
    blocchi: list[tuple[Carta, Carta]] = field(default_factory=list)  # (bloccante, attaccante)
    umano: str = ""  # chi fa la mossa: nei comandi i giocatori sono «me» e «avversaria»

    @property
    def chiave(self) -> tuple:
        """Per capire se due mosse sono la stessa: per nome, così due Mountain o due Grizzly Bears si equivalgono."""
        match self.tipo:
            case "terra" | "lancia":
                return self.tipo, self.carta.nome, tuple(sorted(self.nomi_bersagli)), self.x
            case "attiva":
                return (self.tipo, self.carta.nome, self.indice, tuple(sorted(self.nomi_bersagli)),
                        self.sacrificio.nome if self.sacrificio else "")
            case "attacca" | "infondo":
                return self.tipo, tuple(sorted(c.nome for c in self.carte))
            case "blocca":
                return self.tipo, tuple(sorted((b.nome, a.id) for b, a in self.blocchi))
        return (self.tipo,)

    @property
    def passiva(self) -> bool:
        """Passare o non attaccare: nel «fine turno» l'allenatore guarda oltre queste."""
        return self.tipo in ("passa", "fineturno") or (self.tipo == "attacca" and not self.carte)

    def comando(self) -> str:
        """Il comando del tavolo che fa questa mossa (carte per id, così non si sbaglia copia)."""
        su = (" su " + " e ".join(_argomento(b, self.umano) for b in self.bersagli)) if self.bersagli else ""
        match self.tipo:
            case "terra":
                return f"gioca {self.carta.id}"
            case "lancia":
                return f"gioca {self.carta.id}" + (f" x={self.x}" if self.x else "") + su
            case "attiva":
                if self.sacrificio and not self.bersagli:
                    su = f" su {self.sacrificio.id}"
                return f"attiva {self.carta.id} {self.indice + 1}" + su
            case "attacca":
                if not self.carte:
                    return "non attacco"
                in_banda = {c.id for b in self.bande for c in b}
                gruppi = [" + ".join(c.id for c in b) for b in self.bande]
                gruppi += [c.id for c in self.carte if c.id not in in_banda]
                return "attacca con " + ", ".join(gruppi)
            case "blocca":
                if not self.blocchi:
                    return "nessun blocco"
                return "blocca " + "; ".join(f"{a.id} con {b.id}" for b, a in self.blocchi)
            case "infondo":
                return "in fondo " + ", ".join(c.id for c in self.carte)
        return {"passa": "passa", "fineturno": "fine turno", "tengo": "tengo", "mulligan": "mulligan"}.get(self.tipo, "passa")

    def descrizione(self) -> str:
        su = f" su {_elenco(self.nomi_bersagli)}" if self.nomi_bersagli else ""
        match self.tipo:
            case "terra":
                return f"gioca la terra {self.carta.nome}"
            case "lancia":
                return f"lancia {self.carta.nome}" + (f" con X={self.x}" if self.x else "") + su
            case "attiva":
                return f"usa l'abilità di {self.carta.nome}" + su
            case "attacca":
                return f"attacca con {_elenco([c.nome for c in self.carte])}" if self.carte else "non attaccare"
            case "blocca":
                if not self.blocchi:
                    return "non bloccare"
                return "; ".join(f"blocca {a.nome} con {b.nome}" for b, a in self.blocchi)
            case "infondo":
                return f"metti in fondo {_elenco([c.nome for c in self.carte])}"
        return {"passa": "passa senza fare niente", "fineturno": "finire il turno senza fare altro",
                "tengo": "tieni la mano", "mulligan": "fai mulligan",
                "tappa": "tappa per il mana"}.get(self.tipo, self.tipo)


def _argomento(rif: str, umano: str) -> str:
    tipo, _, valore = rif.partition(":")
    if tipo == "giocatore":
        return "me" if valore == umano else "avversaria"
    return valore


def _elenco(nomi: list[str]) -> str:
    return nomi[0] if len(nomi) == 1 else ", ".join(nomi[:-1]) + " e " + nomi[-1] if nomi else ""


def _nome_bersaglio(partita: Partita, rif: str, umano: str) -> str:
    oggetto = partita.risolvi_bersaglio(rif)
    tipo = rif.partition(":")[0]
    if tipo == "giocatore":
        return "te stesso" if rif == f"giocatore:{umano}" else "l'avversaria"
    if oggetto is None:
        return rif
    if tipo == "pila":
        return f"{oggetto.descrizione} in pila"
    return oggetto.nome


# Le funzioni del motore che corrispondono alle decisioni di un giocatore: (modulo, nome, tipo di mossa)
_DECISIONI = [(azioni, "gioca_terra", "terra"), (azioni, "lancia", "lancia"), (azioni, "attiva", "attiva"),
              (azioni, "passa_priorita", "passa"), (azioni, "tappa", "tappa"),
              (combattimento, "dichiara_attaccanti", "attacca"), (combattimento, "dichiara_bloccanti", "blocca"),
              (mulligan, "tieni", "tengo"), (mulligan, "fai_mulligan", "mulligan"),
              (mulligan, "metti_in_fondo", "infondo")]


class _Registro:
    mossa: Mossa | None = None


def _da_argomenti(tipo: str, a: dict, umano: str) -> Mossa:
    p = a["partita"]
    m = Mossa(tipo, umano=umano)
    if tipo in ("terra", "lancia", "attiva", "tappa"):
        m.carta = a["carta"]
    if tipo in ("lancia", "attiva"):
        m.bersagli = list(a.get("bersagli") or [])
        m.nomi_bersagli = [_nome_bersaglio(p, b, umano) for b in m.bersagli]
    if tipo == "lancia":
        m.x = a.get("x") or 0
    if tipo == "attiva":
        m.indice = a["abilita"].indice
        m.sacrificio = a.get("sacrificio")
    if tipo == "attacca":
        m.carte = list(a["attaccanti"])
        m.bande = [list(b) for b in (a.get("bande") or []) if len(b) > 1]
    if tipo == "blocca":
        m.blocchi = list(a["blocchi"])
    if tipo == "infondo":
        m.carte = list(a["carte"])
    return m


@contextmanager
def _spia(partita: Partita, umano: str):
    """Ricorda la PRIMA decisione presa su `partita` (le prove della ricerca lavorano su altre copie: non contano).
    Una mossa rifiutata dal motore (AzioneIllegale) non resta registrata."""
    registro = _Registro()
    originali = []

    def spiata(modulo, nome, tipo):
        originale = getattr(modulo, nome)
        firma = inspect.signature(originale)

        def funzione(*args, **kwargs):
            legati = firma.bind(*args, **kwargs)
            legati.apply_defaults()
            primo = registro.mossa is None and legati.arguments["partita"] is partita
            if primo:
                registro.mossa = _da_argomenti(tipo, dict(legati.arguments), umano)
            try:
                return originale(*args, **kwargs)
            except Exception:
                if primo:
                    registro.mossa = None
                raise
        return originale, funzione

    for modulo, nome, tipo in _DECISIONI:
        originale, funzione = spiata(modulo, nome, tipo)
        originali.append((modulo, nome, originale))
        setattr(modulo, nome, funzione)
    try:
        yield registro
    finally:
        for modulo, nome, originale in originali:
            setattr(modulo, nome, originale)


# ------------------------------------------------------------------------------------- cosa farebbe l'esperta

def _decide_l_umano(p: Partita, umano: str) -> bool:
    if p.vincitore or p.scelta:
        return False
    if mulligan.in_corso(p):
        return not p.mulligan[umano].finito
    return (p.giocatore_con_priorita.nome == umano or combattimento.deve_dichiarare_bloccanti(p, umano)
            or combattimento.deve_dichiarare_attaccanti(p, umano))


def _decidi_da_esperta(p: Partita, umano: str) -> Mossa | None:
    """Fa decidere all'esperta la mossa dell'umano sulla copia `p` (la mossa viene eseguita su `p`)."""
    if not _decide_l_umano(p, umano):
        return None
    with _spia(p, umano) as reg:
        if mulligan.in_corso(p):
            avversaria.decidi_mulligan(p, umano)
        else:
            avversaria.agisci(p, umano)
    return reg.mossa


def _pubblica(partita: Partita, umano: str) -> Partita:
    """Una copia della partita con le carte che l'umano non vede (mano dell'avversaria, i due grimori) in un ordine
    fisso, per id: così niente di quello che dice l'allenatore può dipendere da dove stanno davvero (lo verifica un
    test). Il registro è una copia di quello vero: serve solo al seme delle prove (si lavora sempre su altre copie).
    (La cima del grimorio rivelata da Field of Dreams qui si perde: l'allenatore non ne tiene conto.)"""
    p = pickle.loads(ricerca._copia(partita))
    p.registro = RegistroEventi()  # copia degli eventi fino a qui: il seme delle prove non cambia più
    p.registro.eventi = list(partita.registro.eventi)
    lei = p.avversario_di(umano)
    nascoste = sorted(lei[Zona.MANO] + lei[Zona.GRIMORIO], key=lambda c: c.id)
    quante = len(lei[Zona.MANO])
    lei[Zona.MANO][:], lei[Zona.GRIMORIO][:] = nascoste[:quante], nascoste[quante:]
    p.giocatore(umano)[Zona.GRIMORIO].sort(key=lambda c: c.id)
    return p


def mossa_esperta(partita: Partita, umano: str) -> Mossa | None:
    """La mossa che l'avversaria esperta farebbe adesso al posto dell'umano, senza conoscere le carte nascoste."""
    try:
        senza_terre = lettura_mano(partita, umano).get("senza_terre", 0)
        return _decidi_da_esperta(ricerca.immagina(_pubblica(partita, umano), umano, senza_terre), umano)
    except Exception:  # noqa: BLE001  l'allenatore non deve mai fermare la partita
        return None


def piano_fino_a_fine_turno(partita: Partita, umano: str, ai: str) -> list[Mossa]:
    """Per «fine turno»: le mosse dell'esperta da qui fino alla prima che fa davvero qualcosa (es. passa, passa,
    attacca con...). Vuota se anche lei finirebbe il turno senza fare niente."""
    try:
        senza_terre = lettura_mano(partita, umano).get("senza_terre", 0)
        p = ricerca.immagina(_pubblica(partita, umano), umano, senza_terre)
        turno, mosse = p.turno, []
        for _ in range(MOSSE_FINO_A_FINE_TURNO):
            m = _decidi_da_esperta(p, umano)
            if m is None:
                return []
            mosse.append(m)
            if not m.passiva:
                return mosse
            with ricerca.spenta():
                regia.avanza(p, umano, ai)
            if p.turno != turno or p.vincitore or p.giocatore_attivo.nome != umano:
                return []
        return []
    except Exception:  # noqa: BLE001
        return []


def tua_mossa(partita: Partita, umano: str, testo: str) -> Mossa | None:
    """Cosa farebbe il comando dell'umano (provato su una copia esatta, solo per leggerlo)."""
    copia = pickle.loads(ricerca._copia(partita))
    try:
        with _spia(copia, umano) as reg:
            esegui(copia, umano, analizza(testo))
    except Exception:  # noqa: BLE001
        return None
    return reg.mossa


# ------------------------------------------------------------------------------------------ il verdetto

@dataclass
class Verdetto:
    ferma: bool = False  # True: il comando NON va eseguito, prima l'umano sceglie
    tua: str = ""
    consiglio: str = ""
    comandi: list[str] = field(default_factory=list)  # «Fai come dico io»: da mandare in ordine
    perche: list[str] = field(default_factory=list)
    trucchi: list[str] = field(default_factory=list)  # consigli da pro, anche quando la mossa va bene
    lode: str = ""
    stima_tua: float | None = None
    stima_mia: float | None = None
    differenza: float = 0.0  # stima_mia - stima_tua quando ti ferma (per la pagella)
    certo: str = ""  # l'errore sicuro che ti ha fermato (terra dimenticata, letale mancato...), se c'è
    mossa_tua: Mossa | None = field(default=None, repr=False, compare=False)  # per il Maestro (app/maestro.py)
    mossa_mia: Mossa | None = field(default=None, repr=False, compare=False)

    def vista(self) -> dict:
        return {"ferma": self.ferma, "tua": self.tua, "consiglio": self.consiglio, "comandi": self.comandi,
                "perche": self.perche, "trucchi": self.trucchi, "lode": self.lode,
                "stima_tua": self.stima_tua, "stima_mia": self.stima_mia}

    @property
    def vuoto(self) -> bool:
        return not (self.ferma or self.trucchi or self.lode)


def da_controllare(testo: str) -> bool:
    return analizza(testo).azione in DA_CONTROLLARE


# ------------------------------------------------------------------------------- la ricerca da campione

def _riferimenti(p: Partita) -> list[str]:
    rif = [f"giocatore:{g.nome}" for g in p.giocatori]
    rif += [f"carta:{c.id}" for g in p.giocatori for c in g[Zona.CAMPO]]
    rif += [f"pila:{o.id}" for o in p.pila]
    rif += [f"cimitero:{c.id}" for g in p.giocatori for c in g[Zona.CIMITERO]]
    return rif


def _di_lei(p: Partita, umano: str, rif: str) -> bool:
    lei = p.avversario_di(umano).nome
    if rif.startswith("giocatore:"):
        return rif == f"giocatore:{lei}"
    if rif.startswith("carta:"):
        trovato = p.trova_in_campo(rif[6:])
        return trovato is not None and trovato[0].nome == lei
    if rif.startswith("pila:"):
        oggetto = p.risolvi_bersaglio(rif)
        return oggetto is not None and oggetto.controllore == lei
    return False


def _bersagli_candidati(p: Partita, umano: str, tipo: str | None, fonte: Carta, testo: str) -> list[str]:
    """I bersagli legali più sensati: per le carte che fanno male prima le cose di lei, per le altre prima le tue;
    tra le creature prima le più forti."""
    if not tipo:
        return []
    legali = [r for r in _riferimenti(p) if bersaglio_legale(p, tipo, r, fonte)]
    dannosa = any(parola in testo.lower() for parola in _PAROLE_DANNOSE + ("counter",))

    def ordine(rif):
        oggetto = p.risolvi_bersaglio(rif)
        forza = oggetto.forza_attuale if isinstance(oggetto, Carta) and oggetto.is_creatura else 0
        return (_di_lei(p, umano, rif) != dannosa, rif.startswith("cimitero:"), -forza)
    return sorted(legali, key=ordine)[:MAX_BERSAGLI]


def _x_massimo(p: Partita, umano: str, c: Carta, rif: str | None) -> int:
    """La X più alta che puoi pagare, senza sprecare mana: non oltre le vite o la costituzione del bersaglio, né oltre
    le carte in mano per Mind Twist."""
    x = _mana_aperto(p, umano)["totale"]
    oggetto = p.risolvi_bersaglio(rif) if rif else None
    if c.nome == "Mind Twist" and rif and rif.startswith("giocatore:"):
        x = min(x, len(p.giocatore(rif[10:])[Zona.MANO]))
    elif rif and rif.startswith("giocatore:"):
        x = min(x, p.giocatore(rif[10:]).vita)
    elif isinstance(oggetto, Carta) and oggetto.is_creatura:
        x = min(x, max(1, _vita(oggetto)))
    while x > 0 and puo_lanciare(p, umano, c, [rif] if rif else None, x) is not None:
        x -= 1
    return x


def _con_bersaglio(comando: str, rif: str | None, umano: str) -> str:
    return comando + (f" su {_argomento(rif, umano)}" if rif else "")


def _candidate(p: Partita, umano: str) -> list[str]:
    """Le mosse sensate dell'umano adesso, come comandi: quelle che un campione prenderebbe in considerazione."""
    if not _decide_l_umano(p, umano):
        return []
    if mulligan.in_corso(p):
        return [] if p.mulligan[umano].tenuta else ["tengo", "mulligan"]
    io = p.giocatore(umano)
    if combattimento.deve_dichiarare_bloccanti(p, umano):
        comandi = ["nessun blocco"]
        attaccanti = sorted(combattimento.attaccanti_in_campo(p), key=lambda a: -a.forza_attuale)
        bloccanti = combattimento.possibili_bloccanti(p, umano)
        for a in attaccanti[:3]:
            for b in [b for b in bloccanti if combattimento.puo_bloccare_contro(p, umano, b, a) is None][:3]:
                comandi.append(Mossa("blocca", blocchi=[(b, a)], umano=umano).comando())
        return comandi[:MAX_CANDIDATE]
    if combattimento.deve_dichiarare_attaccanti(p, umano):
        return ["non attacco"] + _attacchi_candidati(p, umano)
    mio_turno = p.giocatore_attivo.nome == umano and not p.pila
    principale = p.fase in (Fase.PRINCIPALE_1, Fase.PRINCIPALE_2)
    terre, magie, abilita = [], [], []
    if mio_turno and principale:
        nomi = set()
        for c in io[Zona.MANO]:
            if c.is_terra and c.nome not in nomi and puo_giocare_terra(p, umano, c) is None:
                nomi.add(c.nome)
                terre.append(f"gioca {c.id}")
    nomi = set()
    for c in sorted(io[Zona.MANO], key=lambda c: -mana.valore(c.costo)):
        if c.is_terra or c.nome in nomi or puo_lanciare(p, umano, c) is not None:
            continue
        nomi.add(c.nome)
        tipo = tipo_bersaglio(c)
        bersagli = _bersagli_candidati(p, umano, tipo, c, c.testo) if tipo else [None]
        for rif in bersagli:
            x = _x_massimo(p, umano, c, rif) if "{X}" in c.costo else 0
            if "{X}" in c.costo and x == 0:
                continue
            magie.append(_con_bersaglio(f"gioca {c.id}" + (f" x={x}" if x else ""), rif, umano))
    combatte = p.combattimento is not None and p.combattimento.bloccanti_dichiarati
    for c in io[Zona.CAMPO]:
        for ab in analizza_abilita(c):
            if (ab.tipo == "mana" or ab.sacrifica_tipo or (ab.tipo == "pompa" and not combatte)
                    or puo_attivare(p, umano, c, ab) is not None):
                continue
            comando = f"attiva {c.id} {ab.indice + 1}"
            if ab.bersaglio == "avversario":
                abilita.append(comando + " su avversaria")
            elif ab.bersaglio:
                abilita += [_con_bersaglio(comando, rif, umano)
                            for rif in _bersagli_candidati(p, umano, ab.bersaglio, c, ab.testo)[:2]]
            else:
                abilita.append(comando)
    attacchi = _attacchi_candidati(p, umano) if _puo_ancora_attaccare(p, umano) and not p.pila else []
    finale = ["fine turno"] if mio_turno and principale else ["passa"]
    return (terre[:2] + magie[:5] + attacchi[:4] + abilita[:3])[:MAX_CANDIDATE - 1] + finale


def _attacchi_candidati(p: Partita, umano: str) -> list[str]:
    tutti = sorted(combattimento.possibili_attaccanti(p, umano), key=lambda c: -c.forza_attuale)
    if not tutti:
        return []
    gruppi = [tutti] + [[x for x in tutti if x is not c] for c in reversed(tutti)] + [[c] for c in tutti[:2]]
    visti, comandi = set(), []
    for g in gruppi:
        chiave = frozenset(c.id for c in g)
        if g and chiave not in visti:
            visti.add(chiave)
            comandi.append(Mossa("attacca", carte=g, umano=umano).comando())
    return comandi[:5]


def _leggi(partita: Partita, umano: str, comando: str) -> Mossa | None:
    if analizza(comando).azione == "fineturno":
        if partita.giocatore_attivo.nome != umano or partita.pila or partita.scelta or mulligan.in_corso(partita):
            return None
        return Mossa("fineturno", umano=umano)
    mossa = tua_mossa(partita, umano, comando)
    return None if mossa is None or mossa.tipo == "tappa" else mossa


@dataclass
class _Opzione:
    comandi: list[str]
    mosse: list[Mossa]
    valori: list[float] = field(default_factory=list)  # prova per prova, sulle stesse posizioni per tutte

    @property
    def mossa(self) -> Mossa:
        """La mossa che conta (in «passa, passa, attacca con...» è l'attacco)."""
        return next((m for m in self.mosse if not m.passiva), self.mosse[-1])

    @property
    def chiave(self) -> tuple:
        return self.mossa.chiave

    @property
    def media(self) -> float:
        return sum(self.valori) / len(self.valori) if self.valori else 0.0


@dataclass
class _Analisi:
    """Tutto quello che l'allenatore ha pensato su una posizione: si riusa se l'umano ci ripensa o chiede consiglio."""
    pubblica: Partita
    ai: str
    senza_terre: int
    opzioni: list[_Opzione] = field(default_factory=list)
    esperta: int | None = None
    allargata: bool = False

    def aggiungi(self, comandi: list[str], mosse: list[Mossa]) -> int:
        nuova = _Opzione(comandi, mosse)
        for i, o in enumerate(self.opzioni):
            if o.chiave == nuova.chiave:
                return i
        self.opzioni.append(nuova)
        return len(self.opzioni) - 1


_ANALISI: dict[tuple, _Analisi] = {}


def _impronta(p: Partita, umano: str) -> tuple:
    """Quello che identifica la posizione (solo informazione pubblica: della mano di lei conta quante carte ha)."""
    def giocatore(g):
        mano = tuple(c.id for c in g[Zona.MANO]) if g.nome == umano else len(g[Zona.MANO])
        campo = tuple((c.id, c.tappata, c.danni, c.forza_attuale, c.costituzione_attuale) for c in g[Zona.CAMPO])
        return (g.vita, mano, campo, tuple(c.id for c in g[Zona.CIMITERO]), len(g[Zona.RIMOSSE]),
                len(g[Zona.GRIMORIO]), tuple(sorted(g.riserva.items())), g.terre_giocate_nel_turno)
    return (id(p), p.turno, p.fase.value, len(p.registro.eventi), umano, p.passaggi, p.priorita,
            tuple(giocatore(g) for g in p.giocatori), tuple(o.id for o in p.pila), pickle.dumps(p.combattimento))


def _analisi(partita: Partita, umano: str, ai: str) -> _Analisi:
    """L'analisi della posizione con la mossa dell'esperta (le altre candidate si aggiungono con `_allarga`)."""
    chiave = _impronta(partita, umano)
    if chiave in _ANALISI:
        return _ANALISI[chiave]
    a = _Analisi(_pubblica(partita, umano), ai, lettura_mano(partita, umano).get("senza_terre", 0))
    mosse = []
    if (m := mossa_esperta(partita, umano)) is not None:
        mosse = [m]
        if (m.passiva and partita.giocatore_attivo.nome == umano and not partita.pila
                and partita.fase in (Fase.PRINCIPALE_1, Fase.COMBATTIMENTO)):
            mosse = piano_fino_a_fine_turno(partita, umano, ai) or [Mossa("fineturno", umano=umano)]
    if mosse:
        a.esperta = a.aggiungi([x.comando() for x in mosse], mosse)
    while len(_ANALISI) >= 8:
        del _ANALISI[next(iter(_ANALISI))]
    _ANALISI[chiave] = a
    return a


def _allarga(a: _Analisi, partita: Partita, umano: str) -> None:
    """Aggiunge tutte le mosse candidate: è qui che l'allenatore vede anche quello che l'esperta non vede."""
    if a.allargata:
        return
    a.allargata = True
    for comando in _candidate(partita, umano):
        if (mossa := _leggi(partita, umano, comando)) is not None:
            a.aggiungi([comando], [mossa])


def _valuta(a: _Analisi, umano: str, indici, fino_a: int) -> None:
    """Gioca le prove mancanti (fino alla `fino_a`-esima) delle opzioni `indici`."""
    def applica(p, i):
        for c in a.opzioni[i].comandi:
            regia.esegui_comando(p, umano, a.ai, c)
    for i in indici:
        o = a.opzioni[i]
        if len(o.valori) < fino_a:
            righe = ricerca.valori(a.pubblica, umano, [i], applica, fino_a, da=len(o.valori), senza_terre=a.senza_terre,
                                   peso_terra_in_mano=PESO_TERRA_IN_MANO, orizzonte_fisso=True)
            o.valori += [r[0] for r in righe]


def _coppie(a: _Analisi, i: int, j: int) -> list[list[float]]:
    """Righe [valore di i, valore di j] sulle prove fatte da tutte e due."""
    return [[x, y] for x, y in zip(a.opzioni[i].valori, a.opzioni[j].valori)]


def _migliore(a: _Analisi, umano: str, tua: int | None = None) -> int | None:
    """La mossa migliore. La tua e quella dell'esperta si provano a fondo (`PROVE`); le altre candidate prima con
    poche prove (`PROVE_LARGHE`), e solo quelle che sulle stesse prove reggono il confronto passano al secondo giro.
    Si preferisce quella dell'esperta, a meno che un'altra sia meglio in modo netto."""
    n = len(a.opzioni)
    if n == 0:
        return None
    if n == 1:
        return 0
    fisse = sorted({i for i in (a.esperta, tua) if i is not None})
    altre = [i for i in range(n) if i not in fisse]
    _valuta(a, umano, fisse, PROVE)
    _valuta(a, umano, altre, PROVE_LARGHE)

    def primo_giro(i):
        valori = a.opzioni[i].valori[:PROVE_LARGHE]
        return sum(valori) / len(valori)
    soglia = max(primo_giro(i) for i in fisse) - MARGINE_CAMPIONE / 2 if fisse else -1
    promettenti = sorted((i for i in altre if primo_giro(i) >= soglia), key=lambda i: -primo_giro(i))[:FINALISTE]
    _valuta(a, umano, promettenti, PROVE)
    finaliste = fisse + promettenti
    ordine = sorted(finaliste, key=lambda i: -a.opzioni[i].media)
    base = a.esperta if a.esperta is not None else ordine[0]
    for i in ordine:
        if i == base:
            break
        _, _, t = _confronto(_coppie(a, base, i))
        if a.opzioni[i].media - a.opzioni[base].media >= MARGINE_CAMPIONE and t >= T_MINIMO:
            return i
    return base


def esamina(partita: Partita, umano: str, ai: str, testo: str, viste: Counter | None = None) -> Verdetto | None:
    """Il giudizio dell'allenatore sul comando `testo`, prima di eseguirlo. None: niente da dire."""
    if not da_controllare(testo) or partita.vincitore:
        return None
    viste = viste or Counter()
    fine_turno = analizza(testo).azione == "fineturno"
    tua = _leggi(partita, umano, testo)
    if tua is None:
        return None
    verdetto = Verdetto(tua=tua.descrizione(), trucchi=_trucchi(partita, umano, tua, viste), mossa_tua=tua)
    a = _analisi(partita, umano, ai)
    if a.esperta is None:
        return verdetto
    esperta = a.opzioni[a.esperta]
    if tua.tipo in ("terra", "tengo", "mulligan", "infondo") and esperta.chiave == tua.chiave:
        return verdetto  # le mosse ovvie non si ripensano: niente attesa inutile
    _allarga(a, partita, umano)
    i_tua = a.aggiungi(["fine turno"] if fine_turno else [testo], [tua])
    i_mia = _migliore(a, umano, i_tua)
    fine_turno = fine_turno or (
        tua.tipo == "passa" and partita.fase == Fase.PRINCIPALE_2 and not partita.pila
        and partita.giocatore_attivo.nome == umano)
    if i_tua != a.esperta and _errore_sicuro(partita, umano, tua, esperta.mossa, fine_turno):
        i_mia = a.esperta  # gli errori sicuri (terra dimenticata, letale mancato...) vengono prima delle prove
    if i_mia is not None and i_mia != a.esperta:
        _impara_dall_esperta(partita, umano, a, i_mia)
    if i_mia == i_tua:
        if i_tua != a.esperta:
            _lode_da_campione(a, verdetto, i_tua)
        return verdetto
    stima_tua, stima_mia, t = _confronto(_coppie(a, i_tua, i_mia))
    if stima_mia - stima_tua >= SOGLIA and T_DUBBIO <= t < T_MINIMO:  # dubbio: altre prove prima di disturbarti
        _valuta(a, umano, [i_tua, i_mia], 2 * PROVE)
        stima_tua, stima_mia, t = _confronto(_coppie(a, i_tua, i_mia))
    verdetto.stima_tua, verdetto.stima_mia = round(stima_tua, 3), round(stima_mia, 3)
    mia = a.opzioni[i_mia]
    chiave = mia.mossa
    certo = _errore_sicuro(partita, umano, tua, chiave, fine_turno)
    differenza = stima_mia - stima_tua
    if certo:
        ferma = differenza >= SOGLIA_CERTO
    else:  # mulligan: le prove su una mano intera sono poco precise, serve una differenza più grande
        ferma = differenza >= (SOGLIA_LODE if tua.tipo in ("tengo", "mulligan") else SOGLIA) and t >= T_MINIMO
        if ferma and _si_puo_ancora(partita, umano, ai, testo, tua, chiave):
            ferma = False  # solo un ordine diverso: dopo la tua mossa la mia si fa lo stesso
    if ferma:
        verdetto.ferma = True
        verdetto.certo, verdetto.mossa_mia = certo or "", chiave
        verdetto.consiglio = ("prima di finire il turno, " if len(mia.mosse) > 1 else "") + chiave.descrizione()
        verdetto.comandi = list(mia.comandi)
        verdetto.perche = ([certo] if certo else []) + _perche(partita, umano, tua, chiave, viste)
        if i_mia != a.esperta:
            verdetto.perche.append("Questa è una giocata da campione: non è quella che farebbe l'avversaria esperta, "
                                   "l'ho trovata provando tutte le tue mosse.")
        verdetto.differenza = round(differenza, 3)
        if certo and differenza < SOGLIA:  # errore sicuro che le prove (rumorose) non vedono: niente barre che
            verdetto.stima_tua = verdetto.stima_mia = None  # sembrerebbero dire il contrario
    elif -differenza >= SOGLIA_LODE and t <= -T_MINIMO and not tua.passiva:
        verdetto.lode = (f"Bella mossa! Io avrei fatto «{chiave.descrizione()}», ma nelle mie prove la tua va meglio "
                         f"({stima_tua:.0%} contro {stima_mia:.0%}).")
    return verdetto


def _impara_dall_esperta(partita: Partita, umano: str, a: _Analisi, i_mia: int) -> None:
    """Le prove hanno trovato una mossa migliore di quella dell'esperta: è un errore delle sue regole, da ricordare
    (app/memoria.py). Quando torna abbastanza volte, l'avversaria nella partita vera fa la mossa migliore."""
    esperta, meglio = a.opzioni[a.esperta], a.opzioni[i_mia]
    if not esperta.valori or not meglio.valori:
        return
    media_esperta, media_meglio, t = _confronto(_coppie(a, a.esperta, i_mia))
    if media_meglio - media_esperta >= MARGINE_CAMPIONE and t >= T_MINIMO:
        from app import memoria
        memoria.registra_lezione(partita, umano, esperta.mossa, meglio.mossa, media_meglio - media_esperta)


def _si_puo_ancora(partita: Partita, umano: str, ai: str, testo: str, tua: Mossa, mia: Mossa) -> bool:
    """Dopo la tua mossa, quella consigliata si può ancora fare (stessa carta, stessi bersagli)? Allora la tua non è
    un errore ma solo un ordine diverso: «hai giocato Mox Emerald, dovevi Paralyze» non insegna niente, il Mox costa
    0 e Paralyze resta lì (Marco, 2026-11-22: «i consigli non sono pertinenti»). Le prove giocano il seguito con le
    regole, che a volte non rifanno la mossa: la differenza che vedono è rumore, non un errore."""
    if tua.passiva or mia.passiva or tua.tipo in ("tengo", "mulligan", "infondo", "attacca", "blocca") or mia.tipo in (
            "blocca", "tengo", "mulligan", "infondo"):
        return False
    try:
        p = _pubblica(partita, umano)
        with ricerca.spenta():
            esegui(p, umano, analizza(testo))
            regia.avanza(p, umano, ai)
        if p.vincitore or not _decide_l_umano(p, umano) or p.turno != partita.turno:
            return False
        dopo = _leggi(p, umano, mia.comando())
        return dopo is not None and dopo.chiave == mia.chiave
    except Exception:  # noqa: BLE001  nel dubbio resta un errore
        return False


def _lode_da_campione(a: _Analisi, verdetto: Verdetto, i_tua: int) -> None:
    """La tua mossa non è quella dell'esperta ed è risultata la migliore di tutte: se lo è di molto, te lo dice."""
    tua, esperta = a.opzioni[i_tua], a.opzioni[a.esperta]
    media_esperta, media_tua, t = _confronto(_coppie(a, a.esperta, i_tua))
    if media_tua - media_esperta >= SOGLIA_LODE and t >= T_MINIMO and not tua.mossa.passiva:
        verdetto.lode = (f"Mossa da campione! L'avversaria esperta avrebbe fatto «{esperta.mossa.descrizione()}», "
                         f"ma la tua è la migliore di tutte quelle che ho provato ({media_tua:.0%} contro "
                         f"{media_esperta:.0%}).")


def _confronto(righe: list[list[float]]) -> tuple[float, float, float]:
    """Media della tua mossa, media della mia e quanto è sicura la differenza: la differenza media diviso il suo
    errore (prova per prova, sulle stesse posizioni). Sopra `T_MINIMO` non è solo fortuna."""
    n = len(righe)
    if not n:
        return 0.0, 0.0, 0.0
    differenze = [mia - tua for tua, mia in righe]
    media = sum(differenze) / n
    varianza = sum((d - media) ** 2 for d in differenze) / (n - 1) if n > 1 else 0.0
    errore = (varianza / n) ** 0.5
    t = media / errore if errore > 1e-9 else (0.0 if abs(media) < 1e-9 else math.copysign(math.inf, media))
    return sum(r[0] for r in righe) / n, sum(r[1] for r in righe) / n, t


def consiglio_ora(partita: Partita, umano: str, ai: str, viste: Counter | None = None) -> dict:
    """«Cosa farebbe un pro?»: la mossa migliore che l'allenatore trova adesso, con il perché, le cose a cui stare
    attenti e la sua lettura della partita."""
    viste = viste or Counter()
    if partita.vincitore:
        return {"consiglio": "", "perche": ["La partita è finita."], "comandi": [], "attenzione": [], "lettura": []}
    lettura = lettura_partita(partita, umano, viste)
    attenzione = _attenzioni(partita, umano, viste)
    if partita.scelta and partita.scelta.giocatore == umano:
        return {"consiglio": "", "perche": ["Prima rispondi alla scelta che hai davanti: lì decidi tu."],
                "comandi": [], "attenzione": attenzione, "lettura": lettura}
    a = _analisi(partita, umano, ai)
    _allarga(a, partita, umano)
    migliore = _migliore(a, umano)
    if migliore is None:
        return {"consiglio": "", "perche": ["Adesso non c'è niente da decidere."], "comandi": [],
                "attenzione": attenzione, "lettura": lettura}
    o = a.opzioni[migliore]
    if all(x.passiva for x in o.mosse):
        return {"consiglio": "passa", "comandi": ["passa"], "attenzione": attenzione, "lettura": lettura,
                "perche": ["Adesso non c'è niente che valga la pena fare: tieni le carte per il momento giusto."]}
    testo = ("prima passa al combattimento, poi " if len(o.mosse) > 1 else "") + o.mossa.descrizione()
    perche = _perche(partita, umano, None, o.mossa, viste)
    if migliore != a.esperta:
        perche.append("Giocata da campione: l'avversaria esperta qui farebbe altro, ma nelle mie prove questa va meglio.")
    return {"consiglio": testo, "perche": perche, "comandi": list(o.comandi), "attenzione": attenzione,
            "lettura": lettura}


# ------------------------------------------------------------------------------------- la lettura della partita

def _attivi_per_turno(p: Partita) -> dict[int, str]:
    return {e.turno: e.giocatore for e in p.registro.eventi if e.tipo == "turno"}


def lettura_mano(p: Partita, umano: str) -> dict:
    """Cosa si capisce della mano di lei da quello che ha fatto (informazione pubblica): se nel suo ultimo turno non
    ha giocato terre, le carte che aveva allora non sono terre. `senza_terre`: quante delle carte che ha in mano adesso
    sono di sicuro non-terre (quelle in mano meno quelle pescate da allora)."""
    lei = p.avversario_di(umano).nome
    suoi = [t for t, chi in _attivi_per_turno(p).items() if chi == lei and t < p.turno]
    if not suoi:
        return {}
    ultimo = max(suoi)
    eventi = [e for e in p.registro.eventi if e.giocatore == lei]
    if any(e.tipo == "terra" and e.turno == ultimo for e in eventi):
        return {}
    pescate = sum(_pescate(e) for e in eventi
                  if e.tipo == "pesca" and (e.turno > ultimo or (e.turno == ultimo and e.fase == Fase.FINALE.value)))
    mano = len(p.giocatore(lei)[Zona.MANO])
    return {"turno": ultimo, "pescate": pescate, "senza_terre": max(0, mano - pescate)}


def _pescate(evento) -> int:
    if "quante" in evento.dati:
        return evento.dati["quante"]
    numeri = [int(x) for x in evento.descrizione.split() if x.isdigit()]
    return numeri[0] if numeri else 1


def _turni_per_uccidere(p: Partita, chi: str) -> int | None:
    forza = sum(c.forza_attuale for c in _creature(p, chi) if c.forza_attuale > 0 and not c.ha("defender"))
    vita = p.avversario_di(chi).vita
    turni = max(1, math.ceil(vita / forza)) if forza else None
    return turni if turni and turni <= TURNI_DI_PRESSIONE else None  # oltre: non è una vera minaccia


def lettura_partita(p: Partita, umano: str, viste: Counter) -> list[str]:
    """Come la vede un campione: chi deve attaccare e chi difendersi, carte e mana, e cosa può ancora avere lei
    (solo da quello che si è visto)."""
    io, lei = p.giocatore(umano), p.avversario_di(umano)
    r: list[str] = []
    mio, suo = _turni_per_uccidere(p, umano), _turni_per_uccidere(p, lei.nome)
    if mio and (not suo or mio < suo):
        r.append(f"Sei tu l'aggressore: con quello che hai in campo la uccidi in {mio} "
                 f"{'turno' if mio == 1 else 'turni'}" + (f", lei te in {suo}" if suo else "") +
                 ". Attacca, togli di mezzo i suoi bloccanti, non darle tempo di riprendersi.")
    elif suo and (not mio or suo < mio):
        r.append(f"Sei tu a doverti difendere: lei ti uccide in {suo} {'turno' if suo == 1 else 'turni'}"
                 + (f", tu lei in {mio}" if mio else "") +
                 ". Blocca, scambia, togli le sue minacce: vinci dopo, con le carte migliori.")
    elif mio:
        r.append(f"Gara alla pari: {mio} turni a testa. Conta chi colpisce per primo: ogni danno in più e ogni "
                 "bloccante tolto valgono doppio.")
    else:
        r.append("Nessuno dei due ha pressione in campo: conta chi ha più carte e più mana. Non sprecare risorse.")
    carte_io, carte_lei = len(io[Zona.MANO]), len(lei[Zona.MANO])
    if carte_lei - carte_io >= 2:
        r.append(f"Carte in mano: tu {carte_io}, lei {carte_lei}. A lungo andare è avanti lei: ti conviene chiudere "
                 "presto, non fare scambi lenti.")
    elif carte_io - carte_lei >= 2:
        r.append(f"Carte in mano: tu {carte_io}, lei {carte_lei}. Hai più risorse: puoi permetterti scambi uno "
                 "contro uno.")
    mano = lettura_mano(p, umano)
    if mano:
        if mano["pescate"]:
            n = mano["pescate"]
            dopo = (f"Da allora ha pescato {n} {'carta' if n == 1 else 'carte'}: in mano ha al massimo {n} "
                    f"{'terra' if n == 1 else 'terre'}. ")
        else:
            dopo = "Non ha pescato da allora: in mano non ha terre. "
        r.append(f"Al turno {mano['turno']} non ha giocato terre: allora in mano non ne aveva. " + dopo
                 + "È a corto di mana: mettile pressione adesso.")
    r += _conta_carte(p, umano, viste)
    return r


_PERICOLOSE = set(SPAZZATUTTO) | set(CONTROMAGIE) | set(BRUCIATURE) | {
    "Swords to Plowshares", "Terror", "Mind Twist", "Armageddon", "Disenchant", "Chaos Orb", "Time Walk",
    "Ancestral Recall", "Timetwister", "Regrowth", "Recall", "Demonic Tutor", "Sinkhole", "Hymn to Tourach",
    "Strip Mine", "Psionic Blast", "Control Magic", "Moat", "The Abyss", "Serendib Efreet", "Juzám Djinn"}
_RISTRETTE: set[str] | None = None


def _ristrette() -> set[str]:
    global _RISTRETTE
    if _RISTRETTE is None:
        try:
            _RISTRETTE = set(carica_regole().ristrette)
        except Exception:  # noqa: BLE001  senza il file delle regole niente conti sulle ristrette
            _RISTRETTE = set()
    return _RISTRETTE


def _conta_carte(p: Partita, umano: str, viste: Counter) -> list[str]:
    """Il conto delle carte di lei, come fanno i campioni: le ristrette già usate non tornano, quattro copie al
    massimo; e cosa ha mostrato nelle partite prima che qui non si è ancora visto."""
    lei = p.avversario_di(umano)
    qui = Counter(c.nome for z in (Zona.CAMPO, Zona.CIMITERO, Zona.RIMOSSE) for c in lei[z])
    r = []
    for nome, n in sorted(qui.items()):
        if nome not in _PERICOLOSE:
            continue
        if nome in _ristrette():
            r.append(f"Ha già usato {nome}, che è ristretta: un'altra copia non ce l'ha.")
        elif n >= 4:
            r.append(f"Ha già usato 4 {nome}: non ne ha più.")
        elif n >= 2:
            r.append(f"Ha già usato {n} {nome}: al massimo ne ha ancora {4 - n}.")
    prima = [n for n in sorted(viste) if n in _PERICOLOSE and not qui[n]]
    if prima:
        r.append(f"Nelle partite prima ha mostrato {_elenco(prima[:4])}: può averle anche adesso, giocaci intorno.")
    return r[:5]


# ---------------------------------------------------------------------------------------------- il perché

def _vita(c: Carta) -> int:
    return c.costituzione_attuale - c.danni


def _uccide(a: Carta, b: Carta) -> bool:
    """a, in combattimento, uccide b?"""
    return a.forza_attuale >= _vita(b) and not b.protetta_da(a) and a.forza_attuale > 0


def _bloccanti_possibili(p: Partita, chi: str, attaccante: Carta) -> list[Carta]:
    return [b for b in p.giocatore(chi)[Zona.CAMPO] if b.is_creatura and not b.tappata
            and combattimento.puo_bloccare_contro(p, chi, b, attaccante) is None]


def _creature(p: Partita, chi: str) -> list[Carta]:
    return [c for c in p.giocatore(chi)[Zona.CAMPO] if c.is_creatura]


def _mana_aperto(p: Partita, chi: str) -> Counter:
    """Quanto mana di ogni colore potrebbe fare `chi` con i suoi permanenti stappati, anche senza la priorità
    (`fonti_di_mana` conta solo quelle usabili adesso da chi ha la priorità)."""
    conto = Counter()
    terre_avversarie = p.avversario_di(chi)[Zona.CAMPO]
    for c in p.giocatore(chi)[Zona.CAMPO]:
        f = mana.fonte_in_partita(c, terre_avversarie)
        if f is None or c.tappata or p.ha_debolezza_da_evocazione(c):
            continue
        for colore in set(f.colori):
            conto[colore] += f.quantita
        conto["totale"] += f.quantita
    conto["totale"] += sum(p.giocatore(chi).riserva.values())
    return conto


def _perche(p: Partita, umano: str, tua: Mossa | None, mia: Mossa, viste: Counter) -> list[str]:
    """Le ragioni della mossa dell'allenatore, dette come le direbbe un giocatore esperto."""
    io, lei = p.giocatore(umano), p.avversario_di(umano)
    r: list[str] = []
    if tua and tua.tipo == mia.tipo and tua.tipo in ("lancia", "attiva") and tua.carta.nome == mia.carta.nome:
        if mia.x and tua.x != mia.x:
            r.append(f"La carta è giusta, ma con X={tua.x} rende poco: con il mana che hai puoi fare X={mia.x}.")
        if sorted(tua.nomi_bersagli) != sorted(mia.nomi_bersagli):
            r.append(f"La carta è giusta, cambia il bersaglio: {_elenco(mia.nomi_bersagli) or 'nessuno'} invece di "
                     f"{_elenco(tua.nomi_bersagli) or 'nessuno'}.")
    match mia.tipo:
        case "terra":
            r.append(f"Una terra a turno è mana gratis: giocare {mia.carta.nome} adesso non ti costa niente e domani "
                     "hai più giocate a disposizione.")
        case "lancia":
            c = mia.carta
            bersaglio = p.risolvi_bersaglio(mia.bersagli[0]) if mia.bersagli else None
            if isinstance(bersaglio, Carta) and bersaglio in lei[Zona.CAMPO]:
                if bersaglio.is_terra and bersaglio.is_creatura:
                    r.append(f"{c.nome} su {bersaglio.nome} adesso, mentre è animata: è l'unico momento in cui è una "
                             "creatura artefatto. Togli una minaccia e una terra con una carta sola.")
                else:
                    r.append(f"{c.nome} su {bersaglio.nome}: {perche_minaccia(bersaglio)}.")
            elif mia.bersagli == [f"giocatore:{lei.nome}"] and c.nome in BRUCIATURE:
                r.append("È letale: chiudi la partita!" if lei.vita <= 3 else
                         f"La porti a {lei.vita - 3} vite: adesso è il momento giusto, alla fine del suo turno.")
            elif mia.bersagli and mia.bersagli[0].startswith("pila:") and (
                    oggetto := next((o for o in p.pila if f"pila:{o.id}" == mia.bersagli[0]), None)):
                r.append(f"Contrasta {oggetto.carta.nome} adesso: una volta in campo ti costerebbe una carta per "
                         "toglierla" + (f", e {perche_minaccia(oggetto.carta)}." if oggetto.carta.is_permanente
                                        else "."))
            elif c.is_creatura:
                if tua and tua.tipo == "lancia" and tua.carta.nome in DISTRUZIONE_TERRE_DA_PRO:
                    r.append(f"Prima la minaccia, poi le terre: {tua.carta.nome} rallenta lei, ma rompere le terre "
                             f"serve quando hai già in campo chi la batte mentre è senza mana. {c.nome} adesso, "
                             "le terre dopo.")
                else:
                    r.append(f"{c.nome} in campo adesso potrà attaccare dal prossimo turno: ogni turno di ritardo è "
                             "un attacco in meno.")
            elif c.is_permanente:
                r.append(f"{c.nome} lavora per te da subito: prima entra, più vale.")
            elif not consiglio_carta(c.nome):
                r.append(f"{c.nome} adesso fa il massimo effetto.")
            if _mana_aperto(p, lei.nome)["totale"] == 0:
                r.append("Lei è tutta tappata: adesso non può rispondere con niente.")
        case "attiva":
            bersaglio = p.risolvi_bersaglio(mia.bersagli[0]) if mia.bersagli else None
            if isinstance(bersaglio, Carta) and bersaglio in lei[Zona.CAMPO]:
                r.append(f"{mia.carta.nome} su {bersaglio.nome}: {perche_minaccia(bersaglio)}.")
            else:
                r.append(f"L'abilità di {mia.carta.nome} adesso cambia la situazione"
                         + (f" ({_elenco(mia.nomi_bersagli)})." if mia.nomi_bersagli else "."))
        case "attacca" if mia.carte:
            danni = sum(c.forza_attuale for c in mia.carte)
            difensori = [b for b in _creature(p, lei.nome) if not b.tappata]
            if danni >= lei.vita and not difensori:
                r.append(f"È letale: {danni} danni e lei ha {lei.vita} vite, senza bloccanti. Attacca con tutto!")
            elif not difensori:
                r.append("Lei non ha creature stappate per bloccare: sono danni gratis.")
            sicuri = [a.nome for a in mia.carte
                      if not any(_uccide(b, a) for b in _bloccanti_possibili(p, lei.nome, a))]
            if sicuri and difensori:
                r.append(f"Nessuna sua creatura può bloccare {_elenco(sicuri)} e ucciderla: attaccare non rischia niente.")
            if tua and tua.tipo == "attacca" and tua.carte:
                in_piu = [c for c in tua.carte if c.id not in {x.id for x in mia.carte}]
                if in_piu:
                    r.append(_contrattacco(p, umano, mia.carte, in_piu))
        case "attacca":
            if tua and tua.carte:
                r.append(_contrattacco(p, umano, [], tua.carte))
                rischi = [a.nome for a in tua.carte if any(_uccide(b, a) and not _uccide(a, b)
                                                           for b in _bloccanti_possibili(p, lei.nome, a))]
                if rischi:
                    r.append(f"{_elenco(rischi)} può essere bloccata e uccisa senza fare danni: un regalo per lei.")
        case "blocca" if mia.blocchi:
            for b, a in mia.blocchi:
                if _uccide(b, a) and not _uccide(a, b):
                    r.append(f"{b.nome} blocca {a.nome}: lo uccide e sopravvive. Scambio vinto.")
                elif _uccide(b, a):
                    r.append(f"{b.nome} contro {a.nome}: scambio alla pari, ma togli una minaccia.")
                else:
                    r.append(f"Sacrifichi {b.nome}, ma eviti {a.forza_attuale} danni: a {io.vita} vite ti servono.")
        case "blocca":
            if tua and tua.blocchi:
                for b, a in tua.blocchi:
                    if not _uccide(b, a) and _uccide(a, b):
                        r.append(f"Bloccando con {b.nome} lo perdi senza uccidere {a.nome}. Con {io.vita} vite "
                                 f"{a.forza_attuale} danni te li puoi permettere: la creatura ti serve dopo.")
            if not r:
                r.append("Non bloccare: il blocco ti costa più di quanto ti fa risparmiare.")
        case "passa" | "fineturno":
            r.extend(_perche_aspettare(p, umano, tua, viste))
        case "tengo" | "mulligan":
            mano = io[Zona.MANO]
            terre = sum(c.is_terra for c in mano)
            if mia.tipo == "mulligan":
                r.append(f"Con {terre} {'terra' if terre == 1 else 'terre'} su {len(mano)} carte la mano rischia di "
                         "non partire" + (" (troppe terre e poche magie)." if terre > 5 else " (poco mana)."))
            else:
                r.append(f"{terre} terre su {len(mano)} carte: la mano parte. Una carta in meno pesa più di una "
                         "mano un po' imperfetta.")
    if mia.tipo in ("attacca", "blocca"):
        r.append(lettura_partita(p, umano, viste)[0])  # chi deve attaccare e chi difendersi
    if mia.tipo in ("lancia", "attiva", "terra") and (sapere := consiglio_carta(mia.carta.nome)):
        r.append(f"{mia.carta.nome}: {sapere}")
    if not r:
        r.append("Nelle mie simulazioni è la mossa che va meglio.")
    return r


_PAROLE_DANNOSE = ("destroy", "damage", "discard", "exile", "mill", "can't block", "tap target")


def _bersaglio_sbagliato(p: Partita, umano: str, tua: Mossa) -> str | None:
    """La tua magia o abilità dannosa ha per bersaglio te stesso o un tuo permanente?"""
    if tua.tipo not in ("lancia", "attiva") or not tua.bersagli:
        return None
    testo = tua.carta.testo.lower()
    if tua.tipo == "attiva":
        abilita = analizza_abilita(tua.carta)
        testo = abilita[tua.indice].testo.lower() if tua.indice < len(abilita) else testo
    if not any(parola in testo for parola in _PAROLE_DANNOSE):
        return None
    for rif, nome in zip(tua.bersagli, tua.nomi_bersagli):
        if rif == f"giocatore:{umano}":
            return f"Occhio al bersaglio: con {tua.carta.nome} stai mirando a te stesso!"
        if rif.startswith("carta:") and (trovato := p.trova_in_campo(rif[6:])) and trovato[0].nome == umano:
            return f"Occhio al bersaglio: {nome} è tua!"
    return None


def _errore_sicuro(p: Partita, umano: str, tua: Mossa, mia: Mossa, fine_turno: bool) -> str | None:
    """Errori che un esperto non fa mai: allora l'allenatore ti ferma anche se le prove danno una differenza
    piccola (in una posizione già molto vinta o molto persa le differenze si schiacciano)."""
    io, lei = p.giocatore(umano), p.avversario_di(umano)
    if motivo := _bersaglio_sbagliato(p, umano, tua):
        return motivo
    if tua.tipo == "terra" and (danni := azioni.danni_per_una_terra(p, umano)) >= io.vita:
        return (f"Così perdi! Con Ankh of Mishra in campo ogni terra che giochi ti fa {danni} danni e hai {io.vita} "
                "vite. Tieni la terra in mano.")
    if mia.tipo == "terra" and fine_turno:
        return f"Hai dimenticato la terra! Hai {mia.carta.nome} in mano e non hai ancora giocato una terra in questo turno."
    if mia.tipo == "attacca" and mia.carte:
        danni = sum(c.forza_attuale for c in mia.carte)
        miei = sum(c.forza_attuale for c in tua.carte) if tua.tipo == "attacca" else 0
        if danni >= lei.vita and not any(not c.tappata for c in _creature(p, lei.nome)) and miei < lei.vita:
            return f"Hai il letale! {danni} danni contro {lei.vita} vite e lei non ha bloccanti stappati."
    if tua.tipo == "blocca" and mia.tipo == "blocca":
        def passano(blocchi):
            bloccati = {a.id for _, a in blocchi}
            return sum(a.forza_attuale for a in combattimento.attaccanti_in_campo(p) if a.id not in bloccati)
        if passano(tua.blocchi) >= io.vita > passano(mia.blocchi):
            return (f"Così muori: passano {passano(tua.blocchi)} danni e hai {io.vita} vite. Devi bloccare!")
    return None


def _contrattacco(p: Partita, umano: str, attaccanti: list[Carta], in_piu: list[Carta]) -> str:
    """Perché tenere a casa `in_piu`: quanti danni farebbe lei al contrattacco."""
    io = p.giocatore(umano)
    via = {c.id for c in attaccanti} | {c.id for c in in_piu}
    dietro = [c for c in _creature(p, umano) if c.id not in via or c.ha("vigilance")]
    danni = avversaria._danni_al_contrattacco(p, umano, dietro)
    nomi = _elenco([c.nome for c in in_piu])
    if danni >= io.vita:
        return f"Tieni a casa {nomi}: senza difensori il suo contrattacco ti fa circa {danni} danni e hai {io.vita} vite."
    if danni:
        return f"Tieni a casa {nomi}: se attacca, al suo turno prendi circa {danni} danni senza poter bloccare."
    return f"Tieni a casa {nomi}: in attacco rischia più di quanto rende."


def _perche_aspettare(p: Partita, umano: str, tua: Mossa | None, viste: Counter) -> list[str]:
    lei = p.avversario_di(umano)
    r = []
    if tua and tua.tipo == "lancia":
        c = tua.carta
        aperto = _mana_aperto(p, lei.nome)
        bersaglio = p.risolvi_bersaglio(tua.bersagli[0]) if tua.bersagli else None
        rimozione = c.nome in RIMOZIONI_DA_PRO or c.nome in BRUCIATURE or "destroy target" in c.testo.lower()
        if rimozione and isinstance(bersaglio, Carta) and bersaglio in lei[Zona.CAMPO]:
            fabbriche = [x.nome for x in lei[Zona.CAMPO] if x.is_terra and x is not bersaglio
                         and any(a.tipo == "anima" for a in analizza_abilita(x))]
            r.append(f"{c.nome} su {bersaglio.nome} è un colpo sprecato: le risposte buone sono poche, tienila per la "
                     "minaccia vera" + (f" (lei ha {_elenco(fabbriche)}: colpiscila quando si anima)." if fabbriche
                                        else ", quella che da sola ti fa perdere la partita."))
        elif c.nome in SPAZZATUTTO or c.nome == "Mind Twist":
            r.append(f"{c.nome} vale quando prende due o più carte sue: adesso ne prende troppo poche. Ogni carta "
                     "costa una carta.")
        if c.is_istantaneo:
            r.append(f"{c.nome} è un istantaneo: tienilo. Lancialo alla fine del suo turno o in risposta a una sua "
                     "giocata: fino ad allora lei deve giocare pensando che tu abbia qualcosa.")
        if aperto["U"] >= 2 and lei[Zona.MANO] and (any(viste[n] for n in CONTROMAGIE) or not viste):
            r.append(f"Ha {aperto['U']} mana blu aperti e {len(lei[Zona.MANO])} carte in mano: rischi una "
                     "contromagia. Aspetta che si tappi.")
        if c.is_creatura and (visti := [n for n in SPAZZATUTTO if viste[n]]) and len(_creature(p, umano)) >= 2:
            r.append(f"Non scoprirti: in questo incontro ha già giocato {_elenco(visti)}. Tieni una creatura in mano "
                     "per ripartire dopo.")
        if not r:
            r.append(f"{c.nome} adesso rende poco: tenerla in mano ti lascia più opzioni per i prossimi turni.")
    elif tua and tua.tipo == "attiva":
        r.append(f"L'abilità di {tua.carta.nome} adesso non serve: tienila pronta per quando conta.")
    elif tua and tua.tipo == "terra":
        r.append("Questa terra adesso non ti serve: tenerla in mano può valere di più (bluff, o contro Armageddon).")
    else:
        r.append("Qui conviene aspettare.")
    return r


# ------------------------------------------------------------------------------------- malizia da pro

def _puo_ancora_attaccare(p: Partita, umano: str) -> bool:
    return (p.giocatore_attivo.nome == umano and p.fase == Fase.PRINCIPALE_1
            and bool(combattimento.possibili_attaccanti(p, umano)))


def _trucchi(p: Partita, umano: str, tua: Mossa, viste: Counter) -> list[str]:
    """Consigli da pro sulla tua mossa (non ti fermano: sono cose che un esperto fa per abitudine)."""
    io, lei = p.giocatore(umano), p.avversario_di(umano)
    t: list[str] = []
    mio_turno = p.giocatore_attivo.nome == umano
    if tua.tipo == "lancia":
        c = tua.carta
        if (c.is_creatura and not c.ha("haste") and not mana.mana_prodotto(c) and _puo_ancora_attaccare(p, umano)
                and "creatures" not in c.testo.lower()):
            t.append(f"Da pro: prima attacca, poi lancia {c.nome} nella seconda fase principale. Così lei decide i "
                     "blocchi senza sapere cosa hai e deve temere un trucco.")
        if (c.nome in BRUCIATURE and c.is_istantaneo and tua.bersagli == [f"giocatore:{lei.nome}"] and mio_turno
                and lei.vita > 3):
            t.append("Da pro: il Bolt in faccia si tira alla fine del turno di lei. Fino ad allora può ancora servirti "
                     "per una creatura che lancia.")
        if c.is_istantaneo and "draw" in c.testo.lower() and mio_turno and not p.pila:
            t.append(f"Da pro: {c.nome} si gioca alla fine del turno di lei. Peschi lo stesso e intanto lei non sa "
                     "se hai una risposta pronta.")
        if c.nome == "Mind Twist" and tua.x > len(lei[Zona.MANO]):
            t.append(f"X={tua.x} ma lei ha solo {len(lei[Zona.MANO])} carte in mano: il mana in più è sprecato.")
        aperto = _mana_aperto(p, lei.nome)
        altre = [x for x in io[Zona.MANO] if x.id != c.id and not x.is_terra and puo_lanciare(p, umano, x) is None]
        if (aperto["U"] >= 2 and lei[Zona.MANO] and any(viste[n] for n in CONTROMAGIE) and altre and mio_turno
                and not p.pila):
            minori = sorted(altre, key=lambda x: mana.valore(x.costo))
            t.append(f"Malizia: ha {aperto['U']} mana blu aperti e ha già mostrato contromagie. Lancia prima "
                     f"{minori[0].nome} come esca: se la contrasta, {c.nome} passa dopo.")
        visti = [n for n in SPAZZATUTTO if viste[n]]
        if c.is_creatura and visti and len(_creature(p, umano)) >= 3:
            t.append(f"Attenzione a non scoprirti: ha già giocato {_elenco(visti)} in questo incontro e hai già "
                     f"{len(_creature(p, umano))} creature in campo.")
        if c.is_istantaneo and not mio_turno and p.fase == Fase.FINALE and not p.pila:
            t.append("Ottimo momento: alla fine del suo turno, quando lei non può più rispondere con calma. Da pro!")
    if tua.tipo == "attacca" and tua.carte:
        aperto = _mana_aperto(p, lei.nome)
        bruciature = [n for n in BRUCIATURE if viste[n]]
        fragili = [a.nome for a in tua.carte if _vita(a) <= 3]
        if aperto["R"] and bruciature and fragili and lei[Zona.MANO]:
            t.append(f"Attenzione: ha mana rosso aperto e ha già giocato {_elenco(bruciature)}: dopo i blocchi può "
                     f"finire {_elenco(fragili)}.")
    return t


def _attenzioni(p: Partita, umano: str, viste: Counter) -> list[str]:
    """Cose a cui stare attenti adesso, da quello che si vede (mana aperto, carte già mostrate)."""
    lei = p.avversario_di(umano)
    a = []
    aperto = _mana_aperto(p, lei.nome)
    if aperto["U"] >= 2 and lei[Zona.MANO] and any(viste[n] for n in CONTROMAGIE):
        a.append(f"Ha {aperto['U']} mana blu aperti e ha già mostrato contromagie: gioca prima le esche.")
    if aperto["R"] and lei[Zona.MANO] and any(viste[n] for n in BRUCIATURE):
        a.append("Ha mana rosso aperto e ha già mostrato Lightning Bolt: le creature con 3 o meno di costituzione "
                 "sono a rischio.")
    visti = [n for n in SPAZZATUTTO if viste[n]]
    if visti:
        a.append(f"In questo incontro ha già giocato {_elenco(visti)}: non mettere in campo tutto insieme.")
    if aperto["W"] and lei[Zona.MANO] and viste["Swords to Plowshares"]:
        a.append("Ha mana bianco aperto e ha già mostrato Swords to Plowshares: le tue minacce migliori possono sparire "
                 "in un attimo.")
    return a


# ------------------------------------------------------------------------------------------ la pagella

def pagella(note: list[dict], numero: int | None = None) -> dict:
    """Riepilogo delle note dell'allenatore (di una partita, o dell'incontro se `numero` è None)."""
    scelte = [n for n in note if numero is None or n.get("partita") == numero]
    fermate = [n for n in scelte if n["tipo"] == "fermata"]
    seguiti = [n for n in fermate if n.get("esito") == "seguito"]
    ignorati = [n for n in fermate if n.get("esito") == "ignorato"]
    lodi = [n for n in scelte if n["tipo"] == "lode"]
    costosi = sorted(ignorati, key=lambda n: -(n.get("differenza") or 0))[:3]
    if not fermate:
        giudizio = "Nessun errore grave trovato: hai giocato come avrei giocato io. Ottimo lavoro!"
    elif not ignorati:
        giudizio = "Hai ascoltato tutti i consigli: è così che si impara."
    elif len(ignorati) > len(seguiti):
        giudizio = "Hai ignorato più consigli di quanti ne hai seguiti: rivedi le mosse qui sotto con calma."
    else:
        giudizio = "Buona partita: guarda le mosse qui sotto per non ripetere gli stessi errori."
    return {"fermate": len(fermate), "seguiti": len(seguiti), "ignorati": len(ignorati), "lodi": len(lodi),
            "giudizio": giudizio,
            "da_rivedere": [{"turno": n["turno"], "tua": n["tua"], "consiglio": n["consiglio"],
                             "perche": n.get("perche", []), "differenza": n.get("differenza")} for n in costosi]}
