"""Effetti statici di incantesimi: aure e incantesimi globali. Riconosce solo frasi complete e note:

Aure («Enchant creature»):  «Enchanted creature gets +X/+Y.» · «Enchanted creature has flying.»
                            «Enchanted creature gets +X/+Y and has first strike.»
Globali:                    «White creatures get +1/+1.» (un colore)

`aggiorna(partita)` ricalcola da zero i bonus statici di tutte le creature: va chiamata dopo ogni cambiamento
del campo (lo fa `azioni.azioni_di_stato`).
"""
import re
from dataclasses import dataclass, field

from app.engine.stato import COLORI_INGLESE, Carta, Partita, parole_chiave_da_testo
from app.engine.zone import Zona

_BONUS = r"(?P<f>[+-]\d+)/(?P<c>[+-]\d+)"
_AURA = re.compile(rf"^Enchanted creature (?:gets {_BONUS}(?: and has (?P<p1>.+))?|has (?P<p2>.+))\.$", re.I)
_GLOBALE = re.compile(rf"^(?P<colore>White|Blue|Black|Red|Green) creatures get {_BONUS}\.$", re.I)


_TRIBU = re.compile(rf"^Other (?P<tribu>[A-Z][a-z]+) (?:creatures )?get {_BONUS}(?: and have (?P<p>.+))?\.$")


@dataclass
class EffettoStatico:
    testo: str
    tipo: str  # "aura", "globale" o "tribu"
    forza: int = 0
    costituzione: int = 0
    parole: set[str] = field(default_factory=set)
    colore: str = ""
    tribu: str = ""  # Lord of Atlantis: «Other Merfolk get +1/+1 and have islandwalk.»


def _parole(testo: str | None) -> set[str] | None:
    """«flying and first strike» / «flying, first strike» -> parole chiave riconosciute, None se non tutte note."""
    if not testo:
        return set()
    parti = [p.strip() for p in re.split(r",\s*(?:and\s+)?|\s+and\s+", testo.lower()) if p.strip()]
    trovate = parole_chiave_da_testo(", ".join(parti))
    return trovate if len(trovate) == len(parti) else None


def is_aura_creatura(carta: Carta) -> bool:
    return "Aura" in carta.tipo and any(r.strip().lower() == "enchant creature" for r in carta.testo.splitlines())


def is_aura_terra(carta: Carta) -> bool:
    """«Enchant land» (Kudzu)."""
    return "Aura" in carta.tipo and any(r.strip().lower() == "enchant land" for r in carta.testo.splitlines())


def is_aura_artefatto(carta: Carta) -> bool:
    """«Enchant artifact», solo Steal Artifact: le altre aure per artefatti il motore non le sa ancora usare."""
    from app.engine import speciali
    return ("Aura" in carta.tipo and speciali.ha_riga(carta, "Enchant artifact")
            and speciali.ha_riga(carta, speciali.CONTROLLO_ARTEFATTO))


def _animate_dead(carta: Carta) -> bool:
    from app.engine.speciali import is_animate_dead
    return is_animate_dead(carta)


def analizza_statici(carta: Carta) -> list[EffettoStatico]:
    if "Creature" in carta.tipo and "Other " in carta.testo:
        return [EffettoStatico(r.strip(), "tribu", int(m["f"]), int(m["c"]), parole, tribu=m["tribu"])
                for r in carta.testo.splitlines() if (m := _TRIBU.match(r.strip()))
                and (parole := _parole(m["p"])) is not None]
    if "Enchantment" not in carta.tipo:
        return []
    effetti = []
    for riga in carta.testo.splitlines():
        riga = riga.strip()
        if (is_aura_creatura(carta) or _animate_dead(carta)) and (m := _AURA.match(riga)):  # Animate Dead: -1/-0
            parole = _parole(m["p1"] or m["p2"])
            if parole is not None:
                effetti.append(EffettoStatico(riga, "aura", int(m["f"] or 0), int(m["c"] or 0), parole))
        elif m := _GLOBALE.match(riga):
            effetti.append(EffettoStatico(riga, "globale", int(m["f"]), int(m["c"]), colore=COLORI_INGLESE[m["colore"].lower()]))
    return effetti


def riga_capita(carta: Carta, riga: str) -> bool:
    from app.engine import speciali
    riga = riga.strip()
    if riga.lower() in ("enchant creature", "enchant land", "enchant creature card in a graveyard") and "Aura" in carta.tipo:
        return True
    if riga.lower() == "enchant artifact" and is_aura_artefatto(carta):  # Steal Artifact
        return True
    if CANZONE.match(riga):  # Titania's Song: vedi _canzone
        return True
    if riga == "Players play with the top card of their libraries revealed.":  # Field of Dreams: lo mostra il tavolo
        return True
    if speciali.riga_capita(carta, riga):
        return True
    if carta.copia_artefatto and riga == carta.testo.strip():  # Copy Artifact: azioni._copia_artefatto
        return True
    return any(e.testo == riga for e in analizza_statici(carta))


CANZONE = re.compile(r"^Each noncreature artifact loses all abilities and becomes an artifact creature with power "
                     r"and toughness each equal to its (?:mana value|converted mana cost)\. If .+ leaves the "
                     r"battlefield, this effect continues until end of turn\.$")


def is_canzone(carta: Carta) -> bool:
    """Titania's Song (anche con il testo vecchio, «converted mana cost»)."""
    return "noncreature artifact loses all abilities" in carta.testo and any(
        CANZONE.match(r.strip()) for r in carta.testo.splitlines())


def canzone_attiva(partita: Partita) -> bool:
    """In campo adesso, o uscita in questo turno («this effect continues until end of turn»)."""
    return partita.canzone_fino_al_turno == partita.turno or any(
        is_canzone(c) for g in partita.giocatori for c in g[Zona.CAMPO])


def _canzone(partita: Partita) -> None:
    """Titania's Song: ogni artefatto non creatura perde tutte le abilità (vedi i controlli su `Carta.canzone` in
    abilita, mana, inneschi, speciali e Carta.parole) e diventa una creatura artefatto con F/C = costo di mana
    convertito (i Mox 0/0 muoiono nelle azioni di stato). Una Jade Statue già animata è già una creatura."""
    if any(is_canzone(c) for g in partita.giocatori for c in g[Zona.CAMPO]):
        partita.canzone_fino_al_turno = partita.turno
    attiva = partita.canzone_fino_al_turno == partita.turno
    for g in partita.giocatori:
        for c in g[Zona.CAMPO]:
            c.canzone = attiva and "Artifact" in c.tipo and "Creature" not in c.tipo and c.animata is None


def _presenze(partita: Partita) -> None:
    """Evil Presence e Phantasmal Terrain (tipo scelto): «Enchanted land is a Swamp.» La terra incantata perde gli altri tipi e le abilità del testo e
    produce solo {B} (vedi i controlli su `Carta.palude` in mana, abilita, inneschi e speciali)."""
    from app.engine import speciali
    aure = [(a.entrata_nel_turno or 0, a.attaccata_a, tipo) for g in partita.giocatori for a in g[Zona.CAMPO]
            if a.attaccata_a and (tipo := speciali.terra_diventa(a))]
    tipi = {terra: tipo for _, terra, tipo in sorted(aure, key=lambda x: x[0])}  # due aure: vale l'ultima entrata
    for g in partita.giocatori:
        for c in g[Zona.CAMPO]:
            c.palude = c.is_terra and c.id in tipi
            c.tipo_base = tipi[c.id] if c.palude else ""


def aggiorna(partita: Partita) -> None:
    from app.engine import speciali
    _canzone(partita)
    _presenze(partita)
    creature = [c for g in partita.giocatori for c in g[Zona.CAMPO] if c.is_creatura]
    for g in partita.giocatori:
        for c in g[Zona.CAMPO]:
            if not c.is_creatura:  # anche una Mishra's Factory tornata terra perde i bonus di prima
                c.statico_forza = c.statico_costituzione = 0
                c.parole_extra = set()
                continue
            c.statico_forza, c.statico_costituzione = speciali.bonus_condizionale(partita, g.nome, c)
            c.parole_extra = {"forestwalk"} if c.passaforeste_fino_al_turno > partita.turno else set()
            c.parole_extra |= set(c.passaterre_turno)  # War Barge
    for g in partita.giocatori:
        for incantesimo in g[Zona.CAMPO]:
            for e in analizza_statici(incantesimo):
                if e.tipo == "aura":
                    trovato = partita.trova_in_campo(incantesimo.attaccata_a) if incantesimo.attaccata_a else None
                    bersagli = [trovato[1]] if trovato and trovato[1].is_creatura else []
                elif e.tipo == "tribu":
                    bersagli = [c for c in creature if c is not incantesimo
                                and {e.tribu, e.tribu.removesuffix("s")} & set(c.tipo_attuale.split())]
                else:
                    bersagli = [c for c in creature if e.colore in c.colori]
                for c in bersagli:
                    c.statico_forza += e.forza
                    c.statico_costituzione += e.costituzione
                    c.parole_extra |= e.parole
