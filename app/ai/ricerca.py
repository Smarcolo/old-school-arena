"""Da esperta: per le decisioni importanti (attacchi e blocchi) prova ogni opzione giocando in anticipo il seguito
della partita più volte e sceglie quella che va meglio.

Non bara: in ogni prova le carte che non può conoscere (la mano dell'avversario, i due grimori) sono rimescolate a
caso; sa solo quante sono. Nel seguito tutte e due le parti giocano con le regole di avversaria.py (senza ricerca).
Le prove usano un generatore di numeri casuali proprio, con un seme ricavato dallo stato della partita: la stessa
posizione dà sempre la stessa scelta (serve ad «Annulla mossa») e il caso della partita vera non si consuma.
"""
import pickle
import random
import threading
import time
import zlib
from contextlib import contextmanager

from app.engine import mulligan
from app.engine.eventi import RegistroEventi
from app.engine.stato import PAREGGIO, Partita
from app.engine.zone import Zona

PROVE = 10  # seguiti giocati per ogni opzione
MARGINE = 0.05  # di quanto (in media, su 0-1) un'altra opzione deve battere quella delle regole per sceglierla
TURNI_AVANTI = 6  # dopo quanti turni si smette e si giudica la posizione
MAX_PASSI = 4000  # sicurezza: un seguito non va oltre questi passi
MIN_PROVE = 3  # con meno prove decidono le regole
TEMPO_RISPOSTA = 3.0  # secondi in tutto per una risposta dell'avversaria nel tavolo (None = senza limite)
TEMPO_SCELTA = 1.5  # secondi al massimo per una sola decisione
attiva = True  # False per tutto il programma (tools/sfida_ai, tools/studio_mazzo); `spenta()` vale per un thread solo
_stato = threading.local()


def accesa() -> bool:
    """La ricerca vale in questo thread? Spenta nelle partite simulate dei tornei, dentro le prove stesse e nelle copie
    del Maestro Miyagi (previsione.spenta), che sul PC studia la partita in un thread mentre si gioca la successiva."""
    return attiva and not getattr(_stato, "spenta", 0)


@contextmanager
def risposta():
    """Una risposta dell'avversaria nel tavolo (regia.avanza): le sue decisioni si dividono `TEMPO_RISPOSTA`. Senza,
    su un PC lento un turno durava decine di secondi. Fuori di qui (sfide, studio dei mazzi) nessun limite."""
    prima = getattr(_stato, "scadenza", None)
    if prima is None and TEMPO_RISPOSTA is not None:
        _stato.scadenza = time.monotonic() + TEMPO_RISPOSTA
    try:
        yield
    finally:
        _stato.scadenza = prima


@contextmanager
def spenta():
    """Dentro le prove (e dove serve velocità) l'avversaria gioca solo con le sue regole. Per thread (2026-12-14): con
    la variabile globale di prima, lo studio a fine partita (in un thread) e la partita vera la riaccendevano o la
    lasciavano spenta l'uno per l'altra."""
    _stato.spenta = getattr(_stato, "spenta", 0) + 1
    try:
        yield
    finally:
        _stato.spenta -= 1


def _seme(partita: Partita, nome: str) -> int:
    return zlib.crc32(f"{nome}|{partita.turno}|{partita.fase.value}|{len(partita.registro.eventi)}".encode())


def _copia(partita: Partita) -> bytes:
    registro, partita.registro = partita.registro, RegistroEventi()  # il registro non serve alle prove
    try:
        return pickle.dumps(partita)
    finally:
        partita.registro = registro


def _immagina(dati: bytes, nome: str, rng: random.Random, senza_terre: int = 0) -> Partita:
    """Una copia della partita come la può immaginare `nome`: mano avversaria e grimori rimescolati.
    `senza_terre` (lettura della mano, solo per l'allenatore): quante carte della mano avversaria di sicuro non sono
    terre (le teneva quando ha saltato la terra del turno): le terre finite lì si scambiano con altre carte del grimorio."""
    p = pickle.loads(dati)
    p.rng = random.Random(rng.random())
    p.scelte_manuali = set()  # nelle prove decide l'AI anche per l'avversario
    avv = p.avversario_di(nome)
    nascoste = avv[Zona.MANO] + avv[Zona.GRIMORIO]
    rng.shuffle(nascoste)
    quante = len(avv[Zona.MANO])
    avv[Zona.MANO][:] = nascoste[:quante]
    avv[Zona.GRIMORIO][:] = nascoste[quante:]
    if senza_terre:
        _togli_terre(avv[Zona.MANO], avv[Zona.GRIMORIO], min(senza_terre, quante), rng)
    rng.shuffle(p.giocatore(nome)[Zona.GRIMORIO])
    return p


def _togli_terre(mano: list, grimorio: list, quante: int, rng: random.Random) -> None:
    """Le prime `quante` carte della mano non devono essere terre: ognuna si scambia con una non-terra del grimorio."""
    for i in range(quante):
        if mano[i].is_terra:
            altre = [j for j, c in enumerate(grimorio) if not c.is_terra]
            if not altre:
                return
            j = rng.choice(altre)
            mano[i], grimorio[j] = grimorio[j], mano[i]


def valuta(p: Partita, nome: str, peso_terra_in_mano: float = 1.0) -> float:
    """Quanto è buona la posizione per `nome`, da 0 (persa) a 1 (vinta). `peso_terra_in_mano`: quanto vale una terra
    in mano rispetto alle altre carte (l'allenatore la conta meno di una terra in campo, così tenerla non conviene)."""
    if p.vincitore:
        return 0.5 if p.vincitore == PAREGGIO else float(p.vincitore == nome)
    io, lui = p.giocatore(nome), p.avversario_di(nome)

    def tavolo(g):
        creature = [c for c in g[Zona.CAMPO] if c.is_creatura]
        fonti = sum(1 for c in g[Zona.CAMPO] if c.is_terra or "Artifact" in c.tipo)
        return (sum(c.forza_attuale for c in creature) * 1.0 + sum(c.costituzione_attuale for c in creature) * 0.4
                + sum(peso_terra_in_mano if c.is_terra else 1.0 for c in g[Zona.MANO]) + fonti * 0.8 + min(len(g[Zona.GRIMORIO]), 10) * 0.2)

    punti = (io.vita - lui.vita - 2 * (io.veleno - lui.veleno)) * 0.25 + (tavolo(io) - tavolo(lui)) * 0.3
    if io.vita <= 0:
        punti -= 20
    return 1 / (1 + 2.718 ** (-punti / 4))


def _gioca_avanti(p: Partita, nome: str, peso_terra_in_mano: float = 1.0, fino_al_turno: int | None = None) -> float:
    from app.ai import avversaria
    fine_turno = fino_al_turno or p.turno + TURNI_AVANTI
    for _ in range(MAX_PASSI):
        if p.vincitore or p.turno >= fine_turno:
            break
        if mulligan.in_corso(p):
            avversaria.decidi_mulligan(p, next(n for n, s in p.mulligan.items() if not s.finito))
        elif p.scelta:
            avversaria.decidi_scelta(p, p.scelta.giocatore)
        else:
            avversaria.agisci(p, p.giocatore_con_priorita.nome)
    return valuta(p, nome, peso_terra_in_mano)


def immagina(partita: Partita, nome: str, senza_terre: int = 0) -> Partita:
    """La partita come la può vedere `nome` (carte nascoste rimescolate), con il seme di questa posizione."""
    return _immagina(_copia(partita), nome, random.Random(_seme(partita, nome)), senza_terre)


def _prova(dati: bytes, nome: str, seme: float, opzione, applica, senza_terre: int = 0,
           peso_terra_in_mano: float = 1.0, orizzonte_fisso: bool = False) -> float:
    """Il seguito di un'opzione su una posizione immaginata, da 0 (persa) a 1 (vinta)."""
    p = _immagina(dati, nome, random.Random(seme), senza_terre)
    fino_al_turno = p.turno + TURNI_AVANTI if orizzonte_fisso else None
    try:
        applica(p, opzione)
        return _gioca_avanti(p, nome, peso_terra_in_mano, fino_al_turno)
    except Exception:  # noqa: BLE001  una prova che si inceppa non deve fermare la partita vera
        return 0.5


def valori(partita: Partita, nome: str, opzioni: list, applica, prove: int = PROVE, da: int = 0,
           senza_terre: int = 0, peso_terra_in_mano: float = 1.0, orizzonte_fisso: bool = False) -> list[list[float]]:
    """Per ogni prova (dalla `da`-esima alla `prove`-esima) la valutazione del seguito di ogni opzione. Ogni opzione
    si prova sulle stesse posizioni immaginate (confronto alla pari). Le prove sono sempre le stesse per la stessa
    posizione: chiederne di più ripete le prime e ne aggiunge altre.
    `orizzonte_fisso` (allenatore): tutte le opzioni si giudicano allo stesso turno, contato da PRIMA dell'opzione;
    altrimenti un'opzione che fa passare il turno («fine turno») verrebbe giudicata un turno più avanti delle altre."""
    dati = _copia(partita)
    rng = random.Random(_seme(partita, nome))
    semi = [rng.random() for _ in range(prove)][da:]
    risultati = []
    with spenta():
        for seme in semi:
            riga = []
            for opzione in opzioni:
                riga.append(_prova(dati, nome, seme, opzione, applica, senza_terre, peso_terra_in_mano, orizzonte_fisso))
            risultati.append(riga)
    return risultati


def _somme(partita: Partita, nome: str, opzioni: list, applica, prove: int) -> tuple[list[float], int]:
    """Somma delle valutazioni di ogni opzione e quante prove sono state fatte: tutte, o quelle che stanno nel tempo
    (una prova lasciata a metà non conta: le opzioni si confrontano sulle stesse posizioni)."""
    punti, fatte = [0.0] * len(opzioni), 0
    scadenza = getattr(_stato, "scadenza", None)
    if scadenza is not None:
        scadenza = min(scadenza, time.monotonic() + TEMPO_SCELTA)
    dati = _copia(partita)
    rng = random.Random(_seme(partita, nome))
    with spenta():
        for seme in [rng.random() for _ in range(prove)]:
            riga = []
            for opzione in opzioni:
                if scadenza is not None and time.monotonic() >= scadenza:
                    return punti, fatte
                riga.append(_prova(dati, nome, seme, opzione, applica))
            punti = [a + b for a, b in zip(punti, riga)]
            fatte += 1
    return punti, fatte


def scegli(partita: Partita, nome: str, opzioni: list, applica, contesto: str | None = None) -> int:
    """Indice dell'opzione migliore. `applica(copia, opzione)` esegue l'opzione su una copia della partita.
    `contesto` («attacco», «blocco»): l'esperienza delle partite con Marco (app/ai/esperienza.py, la stessa del
    Maestro Miyagi) sposta un poco i casi incerti; quando le prove dicono chiaramente altro vincono le prove."""
    if len(opzioni) < 2:
        return 0
    punti, prove = _somme(partita, nome, opzioni, applica, PROVE)
    if prove < MIN_PROVE:
        return 0  # tempo finito: decidono le regole
    if contesto:
        from app.ai import esperienza  # spinta su -1..+1, qui la scala è 0..1 per prova
        punti = [v + prove * esperienza.spinta(partita, nome, o, contesto) / 2 for v, o in zip(punti, opzioni)]
    # la prima opzione è quella delle regole: si cambia solo se un'altra è chiaramente migliore (con poche prove
    # le differenze piccole sono solo fortuna)
    migliore = max(range(len(opzioni)), key=lambda i: (round(punti[i], 6), -i))
    # meno prove, più fortuna: il margine cresce
    margine = MARGINE * (PROVE / prove) ** 0.5
    return migliore if (punti[migliore] - punti[0]) / prove >= margine else 0
