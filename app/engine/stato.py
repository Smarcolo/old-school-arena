"""Stato della partita: giocatori, carte, zone, turno e fase."""
from __future__ import annotations

import random
import re
import uuid
from dataclasses import dataclass, field
from enum import Enum

from app.engine.eventi import RegistroEventi
from app.engine.zone import Zona


# Parole chiave riconosciute nel testo Oracle (inglese, minuscolo) e come si dicono in italiano.
PAROLE_CHIAVE = {
    "flying": "volare", "reach": "raggiungere", "first strike": "attacca per primo", "trample": "travolgere",
    "vigilance": "cautela", "haste": "rapidità", "defender": "difensore", "banding": "banda",
}
_PASSATERRE = re.compile(r"^(plains|island|swamp|mountain|forest)walk$")
TIPI_BASE = ("Plains", "Island", "Swamp", "Mountain", "Forest")
_MANA_PROMEMORIA = re.compile(r"^\(\{T\}: Add .*\)$")  # «({T}: Add {U}.)»: riscritto dal tipo
_PROTEZIONE = re.compile(r"^protection from (white|blue|black|red|green|artifacts)$")
COLORI_INGLESE = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
NOMI_COLORI = {"W": "bianco", "U": "blu", "B": "nero", "R": "rosso", "G": "verde", "A": "artefatti"}
PROTEZIONI_INGLESE = {**COLORI_INGLESE, "artifacts": "A"}  # "A" = protezione dagli artefatti


def parole_chiave_da_testo(testo: str) -> set[str]:
    """Una riga del testo Oracle fatta solo di parole chiave (es. "Flying, vigilance") le attiva tutte."""
    trovate: set[str] = set()
    for riga in testo.lower().splitlines():
        riga = re.sub(r"\s*\([^)]*\)", "", riga).strip()  # testo di promemoria: «Banding (Any creatures ...)»
        parti = [p.strip() for p in riga.split(",")]
        if riga and all(p in PAROLE_CHIAVE or _PASSATERRE.match(p) or _PROTEZIONE.match(p) for p in parti):
            trovate.update(parti)
    return trovate


class Fase(str, Enum):
    # Struttura del turno nelle regole 93/94 (niente fase di cleanup separata).
    STAP = "stap"
    MANTENIMENTO = "mantenimento"
    PESCATA = "pescata"
    PRINCIPALE_1 = "principale 1"
    COMBATTIMENTO = "combattimento"
    PRINCIPALE_2 = "principale 2"
    FINALE = "finale"


ORDINE_FASI = list(Fase)


def valore_di_mana(costo: str) -> int:
    """Costo di mana convertito (X vale 0), come mana.valore (che qui non si può importare)."""
    return sum(int(s) if s.isdigit() else 1 for s in re.findall(r"\{([^}]+)\}", costo) if s != "X")


@dataclass
class Carta:
    nome: str
    tipo: str  # riga del tipo, es. "Creature — Bear", "Basic Land — Forest"
    costo: str = ""
    forza: int | None = None
    costituzione: int | None = None
    testo: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    tappata: bool = False
    proprietario: str = ""
    entrata_nel_turno: int | None = None  # per la debolezza da evocazione
    danni: int = 0  # danni subiti in questo turno
    bonus_forza: int = 0  # modifiche "fino alla fine del turno"
    bonus_costituzione: int = 0
    scudi_rigenerazione: int = 0  # fino a fine turno
    attaccata_a: str | None = None  # per le aure: id della creatura incantata
    segnalini: int = 0  # segnalini +1/+1 (restano finché la carta è in campo)
    animata: tuple | None = None  # (forza, costituzione, tipo) fino a fine turno, es. Mishra's Factory
    animata_fino_combattimento: bool = False  # Jade Statue: l'animazione finisce con il combattimento
    danneggiata_da: set[str] = field(default_factory=set)  # id delle fonti che l'hanno danneggiata in questo turno
    passaforeste_fino_al_turno: int = 0  # Erhnam Djinn
    pescata_nel_turno: int = 0  # Sylvan Library: «cards drawn this turn»
    nota_in_cima: bool = False  # rimessa in cima al grimorio dal proprietario (Sylvan Library): lui sa cos'è
    senza_danni_da_combattimento: bool = False  # Maze of Ith: fino a fine turno né dà né riceve danni da combattimento
    rubata_da: str | None = None  # Control Magic: id dell'aura che dà il controllo (finita lei, torna al proprietario)
    pedina: bool = False  # creata da un effetto (Serpent Generator): fuori dal campo smette di esistere
    disintegrata: bool = False  # Disintegrate: fino a fine turno niente rigenerazione e, se muore, rimossa dal gioco
    statico_forza: int = 0  # da aure e incantesimi globali, ricalcolati da statici.aggiorna
    statico_costituzione: int = 0
    parole_extra: set[str] = field(default_factory=set)
    canzone: bool = False  # Titania's Song: artefatto non creatura che è una creatura F/C = costo, senza abilità
    palude: bool = False  # Evil Presence: la terra è una Swamp e basta (niente altri tipi né abilità), da statici.aggiorna
    tipo_base: str = ""  # con `palude`: di quale tipo è la terra (Phantasmal Terrain; "" = Swamp, Evil Presence)
    tipo_scelto: str = ""  # Phantasmal Terrain in campo: il tipo di terra base scelto entrando
    testo_prima: dict | None = None  # Magical Hack: tipo e testo stampati, rimessi quando la carta cambia zona
    passaterre_turno: tuple = ()  # War Barge: passaterre fino a fine turno
    barche: tuple = ()  # War Barge usate su questa creatura nel turno: (id della barca, chi l'ha attivata)
    copia_da: dict | None = None  # Copy Artifact in campo come copia: i suoi valori stampati, rimessi quando lascia il campo
    sogni: int = 0  # segnalini sogno (Rasputin Dreamweaver)
    scudi_danno: int = 0  # danni da prevenire fino a fine turno (Rasputin: «Prevent the next 1 damage»)
    stappata_a_inizio_turno: bool = False  # Rasputin: «if NAME started the turn untapped» (segnata nello stap)
    rianimata_da: str | None = None  # Animate Dead: id dell'aura che l'ha riportata in campo (finita lei, si sacrifica)
    urla: int = 0  # segnalini urlo di All Hallow's Eve tra le carte rimosse dal gioco
    anche_artefatto: bool = False  # Ashnod's Transmogrant: «becomes an artifact in addition to its other types»
    trattiene: tuple | None = None  # Old Man of the Sea: (id della creatura presa, chi l'ha presa), finché resta tappato
    colori_pedina: str = ""  # colori di una pedina, che non ha un costo da cui leggerli (il Bird di Rukh Egg: "R")
    artefatti_presi: tuple = ()  # Aladdin: (id dell'artefatto, chi l'ha preso, ordine dell'effetto), finché lui resta suo
    colore_fisso: str = ""  # copia di Fork: «the copy is red», qualunque sia il costo
    controllo_dal: int = 0  # ordine degli effetti di controllo (Control Magic, Steal Artifact, Old Man): vale l'ultimo

    @property
    def _base(self) -> tuple[int, int]:
        if self.animata:
            return self.animata[0], self.animata[1]
        if self.canzone:
            return (v := valore_di_mana(self.costo)), v
        return self.forza or 0, self.costituzione or 0

    @property
    def forza_attuale(self) -> int:
        base = self._base[0]
        return base + self.bonus_forza + self.statico_forza + self.segnalini

    @property
    def costituzione_attuale(self) -> int:
        base = self._base[1]
        return base + self.bonus_costituzione + self.statico_costituzione + self.segnalini

    @property
    def is_aura(self) -> bool:
        return "Aura" in self.tipo

    def parole(self) -> set[str]:
        """Parole chiave dal testo più quelle date da aure e incantesimi (Titania's Song toglie quelle del testo)."""
        return self.parole_extra if self.canzone else parole_chiave_da_testo(self.testo) | self.parole_extra

    def ha(self, parola_chiave: str) -> bool:
        return parola_chiave in self.parole()

    @property
    def colori(self) -> set[str]:
        """Colori della carta, dai simboli colorati del costo (le terre e gli artefatti sono incolori); per una pedina
        quelli detti dalla carta che la crea."""
        if self.colore_fisso:
            return set(self.colore_fisso)
        return {c for c in "WUBRG" if f"{{{c}}}" in self.costo or c in self.colori_pedina}

    @property
    def protezioni(self) -> set[str]:
        return {PROTEZIONI_INGLESE[m.group(1)] for p in self.parole() if (m := _PROTEZIONE.match(p))}

    @property
    def caratteristiche_protezione(self) -> set[str]:
        """Ciò da cui una protezione può proteggere contro questa carta: i suoi colori, più "A" se è un artefatto."""
        return self.colori | ({"A"} if "Artifact" in self.tipo_attuale else set())

    def protetta_da(self, fonte: "Carta | None") -> bool:
        return fonte is not None and bool(self.protezioni & fonte.caratteristiche_protezione)

    @property
    def passaterre(self) -> list[str]:
        """Tipi di terra della passaterre ("Forest" per forestwalk)."""
        return [p[:-4].capitalize() for p in self.parole() if _PASSATERRE.match(p)]

    def azzera_stato_in_campo(self) -> None:
        """A fine turno (e quando lascia il campo): niente danni, bonus, scudi, animazioni."""
        self.danni = self.bonus_forza = self.bonus_costituzione = self.scudi_rigenerazione = 0
        self.animata = None
        self.animata_fino_combattimento = False
        self.danneggiata_da = set()
        self.disintegrata = False
        self.senza_danni_da_combattimento = False
        self.scudi_danno = 0
        self.passaterre_turno = ()
        self.barche = ()

    def lascia_il_campo(self) -> None:
        """Una carta che lascia il campo diventa un oggetto nuovo: niente di quello che aveva in campo resta."""
        self.azzera_stato_in_campo()
        self.tappata = False
        self.attaccata_a = None
        self.rubata_da = None
        self.segnalini = 0
        self.passaforeste_fino_al_turno = 0
        self.statico_forza = self.statico_costituzione = 0
        self.parole_extra = set()
        self.canzone = False
        self.palude = False
        self.tipo_base = self.tipo_scelto = ""
        self.ripristina_testo()  # prima di copia_da: il testo cambiato era quello della copia
        self.sogni = 0
        self.rianimata_da = None
        self.anche_artefatto = False
        self.trattiene = None
        self.artefatti_presi = ()
        self.controllo_dal = 0
        if originale := getattr(self, "copia_da", None):  # Copy Artifact torna sé stesso (getattr: salvataggi vecchi)
            for campo, valore in originale.items():
                setattr(self, campo, valore)
            self.copia_da = None

    def tipi_terra_nel_testo(self) -> list[str]:
        """I tipi di terra base scritti nella riga del tipo o nel testo (anche «islandwalk»): quelli che Magical Hack può
        cambiare. Il nome della carta non conta."""
        testo = f"{self.tipo}\n{self.testo.replace(self.nome, '')}"
        return [t for t in TIPI_BASE if re.search(rf"\b{t}s?\b|\b{t.lower()}walk\b", testo)]

    def cambia_tipo_terra(self, da: str, a: str) -> None:
        """Magical Hack: ogni `da` diventa `a` nella riga del tipo e nel testo, finché la carta non cambia zona."""
        if self.testo_prima is None:
            self.testo_prima = {"tipo": self.tipo, "testo": self.testo}
        self.tipo = re.sub(rf"\b{da}\b", a, self.tipo)
        righe = self.testo.splitlines()
        if self.is_terra:  # «({T}: Add {U}.)» è solo un promemoria del tipo: il mana si legge dal tipo nuovo
            righe = [r for r in righe if not _MANA_PROMEMORIA.match(r.strip())]
        testo = "\n".join(righe).replace(self.nome, "\0")
        testo = re.sub(rf"\b{da}s\b", a if a.endswith("s") else f"{a}s", testo)
        testo = re.sub(rf"\b{da}\b", a, testo)
        testo = re.sub(rf"\b{da.lower()}walk\b", f"{a.lower()}walk", testo)
        self.testo = testo.replace("\0", self.nome)

    def ripristina_testo(self) -> None:
        if self.testo_prima:
            self.tipo, self.testo = self.testo_prima["tipo"], self.testo_prima["testo"]
            self.testo_prima = None

    def diventa_copia(self, modello: "Carta") -> None:
        """Copy Artifact: «enter as a copy of any artifact on the battlefield, except it's an enchantment in addition
        to its other types». Prende i valori stampati del modello (nome, costo, tipo, F/C, testo: quindi anche le
        abilità); non animazioni, danni, segnalini né effetti di altre carte. Copiare una copia dà la stessa cosa."""
        self.copia_da = {k: getattr(self, k) for k in ("nome", "tipo", "costo", "forza", "costituzione", "testo")}
        self.nome, self.costo, self.testo = modello.nome, modello.costo, modello.testo
        self.forza, self.costituzione = modello.forza, modello.costituzione
        self.tipo = modello.tipo if "Enchantment" in modello.tipo else f"Enchantment {modello.tipo}"

    @property
    def copia_artefatto(self) -> bool:
        """È Copy Artifact (in mano, in pila, o in campo senza aver copiato niente)."""
        return "as a copy of any artifact" in self.testo

    @property
    def is_istantaneo(self) -> bool:
        return "Instant" in self.tipo

    @property
    def is_permanente(self) -> bool:
        return any(t in self.tipo for t in ("Creature", "Artifact", "Enchantment", "Land"))

    @property
    def is_terra(self) -> bool:
        return "Land" in self.tipo

    @property
    def is_creatura(self) -> bool:
        return "Creature" in self.tipo or self.animata is not None or self.canzone

    @property
    def tipo_attuale(self) -> str:
        tipo = self._tipo_senza_aggiunte
        return f"Artifact {tipo}" if self.anche_artefatto and "Artifact" not in tipo else tipo

    @property
    def _tipo_senza_aggiunte(self) -> str:
        if self.canzone:
            return f"{self.tipo} Creature"  # «becomes an artifact creature»
        if getattr(self, "palude", False):  # Evil Presence (getattr: carte dei salvataggi di prima)
            base = self.tipo.split("—")[0].strip()
            return f"{base} — {self.tipo_base or 'Swamp'}" + (f" {self.animata[2]}" if self.animata else "")
        return f"{self.tipo} {self.animata[2]}" if self.animata else self.tipo


PAREGGIO = "Pareggio"  # valore di Partita.vincitore quando perdono tutti insieme


@dataclass
class Giocatore:
    nome: str
    vita: int = 20
    zone: dict[Zona, list[Carta]] = field(default_factory=lambda: {z: [] for z in Zona if z != Zona.PILA})
    terre_giocate_nel_turno: int = 0
    riserva: dict[str, int] = field(default_factory=lambda: dict.fromkeys("WUBRGC", 0))
    pescato_da_vuoto: bool = False  # ha dovuto pescare da un grimorio vuoto: perde al prossimo controllo
    veleno: int = 0  # segnalini veleno (Pit Scorpion, Marsh Viper): con 10 o più perde
    inversioni: list[str] = field(default_factory=list)  # Reverse Damage: id delle fonti scelte, fino a fine turno
    occhi: list[tuple] = field(default_factory=list)  # Eye for an Eye: (id della fonte, la carta), fino a fine turno
    circoli: list[str] = field(default_factory=list)  # Circle of Protection: id delle fonti scelte, fino a fine turno

    def __getitem__(self, zona: Zona) -> list[Carta]:
        return self.zone[zona]


@dataclass
class OggettoPila:
    carta: Carta
    controllore: str
    bersagli: list[str] = field(default_factory=list)  # "giocatore:<nome>", "carta:<id>", "pila:<id>", "cimitero:<id>"
    x: int = 0  # valore scelto per {X}
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    abilita: object | None = None  # AbilitaAttivata se in pila c'è un'abilità e non la carta stessa
    innesco: object | None = None  # Innesco se in pila c'è un'abilità innescata
    giocatore_del_turno: str = ""  # per gli inneschi: «that player» = chi era di turno quando è scattato
    vita: int = 0  # Diamond Valley: costituzione della creatura sacrificata per pagare l'abilità
    copia: bool = False  # copia di una magia (Chain Lightning): non è una carta, dopo la risoluzione sparisce

    @property
    def descrizione(self) -> str:
        if self.innesco:
            return f"innesco di {self.carta.nome}"
        return f"abilità di {self.carta.nome}" if self.abilita else self.carta.nome


@dataclass
class Scelta:
    """Una decisione che blocca la partita finché il giocatore non risponde.
    tipo "paga": «paga o subisci» (oggetto = l'innesco, costo); tipo "danni": divisione dei danni con il banding
    (dati: chiave, fonte, nome_fonte, danni, candidate {id: nome})."""
    giocatore: str
    oggetto: OggettoPila | None = None
    costo: str = ""
    testo: str = ""
    tipo: str = "paga"
    dati: dict = field(default_factory=dict)


@dataclass
class Combattimento:
    """Stato della fase di combattimento in corso."""
    attaccanti: list[str] = field(default_factory=list)  # id delle creature attaccanti
    blocchi: dict[str, list[str]] = field(default_factory=dict)  # id attaccante -> id bloccanti, in ordine
    bande: list[list[str]] = field(default_factory=list)  # gruppi di attaccanti che attaccano in banda
    assegnazioni: dict[str, dict[str, int]] = field(default_factory=dict)  # divisioni del banding già decise
    passi_fatti: set[str] = field(default_factory=set)  # passi di danno già eseguiti
    attaccanti_dichiarati: bool = False
    attesa_bloccanti: bool = False  # il difensore deve dichiarare i bloccanti
    bloccanti_dichiarati: bool = False
    danni_inflitti: bool = False

    def bloccanti(self) -> set[str]:
        return {b for lista in self.blocchi.values() for b in lista}

    def banda_di(self, id_attaccante: str) -> list[str]:
        return next((b for b in self.bande if id_attaccante in b), [id_attaccante])


@dataclass
class Partita:
    giocatori: list[Giocatore]
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    turno: int = 1
    attivo: int = 0
    fase: Fase = Fase.PRINCIPALE_1
    pila: list[OggettoPila] = field(default_factory=list)
    priorita: int = 0  # indice del giocatore che ha la priorità
    passaggi: int = 0  # passaggi consecutivi di priorità: a 2 si risolve la pila o si cambia fase
    registro: RegistroEventi = field(default_factory=RegistroEventi)
    vincitore: str | None = None
    combattimento: Combattimento | None = None
    scelta: Scelta | None = None
    mana_burn: bool = False  # il Swedish non lo usa; si può accendere da regole_swedish.json
    scelte_manuali: set[str] = field(default_factory=set)  # chi decide a mano le divisioni del banding
    mulligan: dict | None = None  # nome -> StatoMulligan durante i mulligan iniziali (engine/mulligan.py)
    turni_extra: list[str] = field(default_factory=list)  # Time Walk: chi gioca un turno in più
    turno_normale: int | None = None  # indice di chi gioca dopo i turni extra (vedi azioni._prossimo_turno)
    mana_ritardato: list[tuple] = field(default_factory=list)  # Mana Drain: (chi, quanto, turno, fase) alla sua prossima fase principale
    rng: random.Random = field(default_factory=random.Random, repr=False)
    uova_schiuse: tuple = ()  # Rukh Egg morti: (chi avrà il Bird, la carta), alla prossima fase finale
    canzone_fino_al_turno: int = -1  # Titania's Song in campo in questo turno: l'effetto dura fino a fine turno

    @property
    def giocatore_attivo(self) -> Giocatore:
        return self.giocatori[self.attivo]

    @property
    def giocatore_con_priorita(self) -> Giocatore:
        return self.giocatori[self.priorita]

    def ha_debolezza_da_evocazione(self, carta: Carta) -> bool:
        """Una creatura entrata in questo turno non può attaccare né usare abilità con {T} (salvo rapidità)."""
        return carta.is_creatura and carta.entrata_nel_turno == self.turno and not carta.ha("haste")

    def giocatore(self, nome: str) -> Giocatore:
        for g in self.giocatori:
            if g.nome == nome:
                return g
        raise KeyError(nome)

    def avversario_di(self, nome: str) -> Giocatore:
        return next(g for g in self.giocatori if g.nome != nome)

    def trova_in_campo(self, id_carta: str) -> tuple[Giocatore, Carta] | None:
        for g in self.giocatori:
            for c in g[Zona.CAMPO]:
                if c.id == id_carta:
                    return g, c
        return None

    def risolvi_bersaglio(self, rif: str):
        """Da un riferimento all'oggetto, se esiste ancora: giocatore, carta in campo, magia in pila (OggettoPila),
        carta in un cimitero."""
        tipo, _, valore = rif.partition(":")
        if tipo == "giocatore":
            return next((g for g in self.giocatori if g.nome == valore), None)
        if tipo == "pila":
            return next((o for o in self.pila if o.id == valore), None)
        if tipo == "cimitero":
            return next((c for g in self.giocatori for c in g[Zona.CIMITERO] if c.id == valore), None)
        trovato = self.trova_in_campo(valore)
        return trovato[1] if trovato else None

    def proprietario_cimitero(self, carta: Carta) -> Giocatore | None:
        return next((g for g in self.giocatori if carta in g[Zona.CIMITERO]), None)


def nuova_partita(mazzi: dict[str, list[Carta]], mano_iniziale: int = 7, seed: int | None = None,
                  mana_burn: bool = False, mulligan: bool = False, primo: str | None = None) -> Partita:
    """Crea la partita, mescola i mazzi e pesca la mano iniziale. Chi inizia (`primo`, di default il primo dei mazzi)
    salta la pescata del primo turno."""
    rng = random.Random(seed)
    giocatori = []
    for nome, mazzo in mazzi.items():
        g = Giocatore(nome=nome)
        carte = list(mazzo)
        rng.shuffle(carte)
        for c in carte:
            c.proprietario = nome
        g[Zona.GRIMORIO].extend(carte)
        for _ in range(min(mano_iniziale, len(g[Zona.GRIMORIO]))):
            g[Zona.MANO].append(g[Zona.GRIMORIO].pop())
        giocatori.append(g)
    partita = Partita(giocatori=giocatori, mana_burn=mana_burn, rng=rng)
    if primo is not None:
        partita.attivo = partita.priorita = [g.nome for g in giocatori].index(primo)
    if mulligan:
        from app.engine import mulligan as mod_mulligan
        mod_mulligan.avvia(partita)
    return partita
