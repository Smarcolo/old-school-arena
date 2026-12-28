"""Regole di singole carte che non rientrano nelle famiglie generiche (abilità attivate, inneschi, statici).
Ogni regola è riconosciuta dalla frase Oracle esatta.

- Moat: «Creatures without flying can't attack.»
- Ali from Cairo: «Damage that would reduce your life total to less than 1 reduces it to 1 instead.»
- Juggernaut: «NAME attacks each combat if able.» · «NAME can't be blocked by Walls.»
- Kird Ape, Sedge Troll: «NAME gets +X/+Y as long as you control a Forest.»
- Sengir Vampire: «Whenever a creature dealt damage by NAME this turn dies, put a +1/+1 counter on NAME.»
- Triskelion: «NAME enters the battlefield with three +1/+1 counters on it.»
- Nevinyrral's Disk: «NAME enters the battlefield tapped.»
- Kudzu: «When enchanted land becomes tapped, destroy it. That land's controller may attach this Aura to a land of
  their choice.» (innesco messo da `azioni.diventa_tappata`, risolto in `azioni._risolvi_innesco`, effetto «kudzu»)
- Mazzo Reanimator (2026-12-15): Rasputin Dreamweaver («NAME enters the battlefield with seven dream counters on
  it.», «NAME can't have more than seven dream counters on it.»: `Carta.sogni`; mana in mana.py, scudo in abilita.py,
  segnalino nel mantenimento in inneschi.py), Animate Dead (`is_animate_dead`, risolto da `azioni._anima_i_morti`).
- Mazzo Land Destruction (2026-12-08): Blight (come Kudzu, senza spostarsi), Evil Presence (`Carta.palude`, messa da
  `statici.aggiorna`), Cursed Land (`azioni._inneschi_aure_terra`), Nether Void (`azioni.inneschi_di_lancio`),
  Worms of the Earth (`validazione.puo_giocare_terra` e `azioni._vermi`), Winter Orb (`azioni._stap`).
"""
import re

from app.engine.stato import Carta, Partita
from app.engine.zone import Zona

MOAT = "Creatures without flying can't attack."
ALI = "Damage that would reduce your life total to less than 1 reduces it to 1 instead."
_NUMERI = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def _righe(carta: Carta) -> list[str]:
    if carta.canzone or carta.palude:  # Titania's Song: niente regole del testo (Time Vault si stappa, City in a Bottle non fa niente)
        return []
    return [r.strip() for r in carta.testo.splitlines()]


def _nome(carta: Carta) -> str:
    return re.escape(carta.nome)


def _riga_con_nome(carta: Carta, modello: str) -> str:
    return modello.replace("NAME", carta.nome)


def moat_in_campo(partita: Partita) -> bool:
    return any(MOAT in _righe(c) for g in partita.giocatori for c in g[Zona.CAMPO])


def ali_protegge(partita: Partita, giocatore: str) -> bool:
    return any(ALI in _righe(c) for c in partita.giocatore(giocatore)[Zona.CAMPO])


def deve_attaccare(carta: Carta) -> bool:
    return _riga_con_nome(carta, "NAME attacks each combat if able.") in _righe(carta)


def non_bloccabile_da_muri(carta: Carta) -> bool:
    return _riga_con_nome(carta, "NAME can't be blocked by Walls.") in _righe(carta)


_CONDIZIONALE = r"^{nome} gets \+(\d+)/\+(\d+) as long as you control an? (Plains|Island|Swamp|Mountain|Forest)\.$"


def bonus_condizionale(partita: Partita, controllore: str, carta: Carta) -> tuple[int, int]:
    for riga in _righe(carta):
        if m := re.match(_SE_AVVERSARIO.format(nome=_nome(carta)), riga):
            avversario = partita.avversario_di(controllore)
            if any(_COLORI[m.group(3)] in c.colori and not c.pedina for c in avversario[Zona.CAMPO]):
                return int(m.group(1)), int(m.group(2))
        if m := re.match(_CONDIZIONALE.format(nome=_nome(carta)), riga):
            terre = partita.giocatore(controllore)[Zona.CAMPO]
            if any(t.is_terra and m.group(3) in t.tipo_attuale for t in terre):
                return int(m.group(1)), int(m.group(2))
    return 0, 0


def cresce_quando_muore_un_danneggiato(carta: Carta) -> bool:
    return _riga_con_nome(carta, "Whenever a creature dealt damage by NAME this turn dies, put a +1/+1 counter on NAME.") \
        in _righe(carta)


def segnalini_iniziali(carta: Carta) -> int:
    for riga in _righe(carta):
        if m := re.match(rf"^{_nome(carta)} enters the battlefield with (\w+) \+1/\+1 counters? on it\.$", riga):
            return _NUMERI.get(m.group(1), int(m.group(1)) if m.group(1).isdigit() else 0)
    return 0


_SOGNI_INIZIALI = r"^{nome} enters the battlefield with (\w+) dream counters? on it\.$"
_SOGNI_MASSIMI = r"^{nome} can't have more than (\w+) dream counters? on it\.$"
_NUMERI_SOGNI = {**_NUMERI, "six": 6, "seven": 7, "eight": 8}


def _numero(parola: str) -> int:
    return _NUMERI_SOGNI.get(parola.lower(), int(parola) if parola.isdigit() else 0)


def sogni_iniziali(carta: Carta) -> int:
    """Rasputin Dreamweaver: «enters the battlefield with seven dream counters on it»."""
    for riga in _righe(carta):
        if m := re.match(_SOGNI_INIZIALI.format(nome=_nome(carta)), riga):
            return _numero(m.group(1))
    return 0


def massimo_sogni(carta: Carta) -> int | None:
    """Rasputin: «can't have more than seven dream counters on it» (None = nessun limite scritto)."""
    for riga in _righe(carta):
        if m := re.match(_SOGNI_MASSIMI.format(nome=_nome(carta)), riga):
            return _numero(m.group(1))
    return None


ANIMATE_DEAD = "enchant creature card in a graveyard"
_ANIMATE_DEAD_RITORNO = "Return enchanted creature card to the battlefield under your control"


def is_animate_dead(carta: Carta) -> bool:
    """Animate Dead: aura che si lancia su una carta creatura in un cimitero (di chiunque) e la riporta in campo
    sotto il controllo di chi la lancia, con -1/-0; quando l'aura lascia il campo la creatura si sacrifica."""
    return "Aura" in carta.tipo and any(r.strip().lower() == ANIMATE_DEAD for r in carta.testo.splitlines())


def _riga_animate_dead(carta: Carta, riga: str) -> bool:
    return is_animate_dead(carta) and _ANIMATE_DEAD_RITORNO in riga and "sacrifices it" in riga


def entra_tappata(carta: Carta) -> bool:
    return _riga_con_nome(carta, "NAME enters the battlefield tapped.") in _righe(carta)


GUARDIANO = ("As long as NAME is untapped, noncreature artifacts you control can't be enchanted, they have "
             "indestructible, and other players can't gain control of them. This effect doesn't remove Auras already "
             "attached to those artifacts.")


def indistruttibile(partita: Partita, controllore, carta: Carta) -> str | None:
    """Guardian Beast stappato: gli artefatti non creatura di chi lo controlla sono indistruttibili (si possono
    ancora sacrificare). Ritorna il nome della carta che li protegge. Gli stessi artefatti non si possono incantare né
    rubare: Steal Artifact non li può bersagliare (tipo «artefatto_da_incantare» in effetti.py)."""
    if "Artifact" not in carta.tipo_attuale or carta.is_creatura:
        return None
    return next((c.nome for c in controllore[Zona.CAMPO]
                 if not c.tappata and _riga_con_nome(c, GUARDIANO) in _righe(c)), None)


PURGA = ("When a spell or ability an opponent controls causes you to discard this card, that player loses 5 "
         "life.")  # Psychic Purge (riga di una stregoneria: l'effetto è in azioni.scarta)
LEGAME = "Whenever enchanted creature deals damage, you gain that much life."  # Spirit Link
PARALISI = ("When this Aura enters the battlefield, tap enchanted creature.",
            "Enchanted creature doesn't untap during its controller's untap step.",
            "At the beginning of the upkeep of enchanted creature's controller, that player may pay {4}. If the player "
            "does, untap the creature.")  # Paralyze
CONTROLLO = "You control enchanted creature."  # Control Magic
CONTROLLO_ARTEFATTO = "You control enchanted artifact."  # Steal Artifact
PUO_RESTARE_TAPPATO = "You may choose not to untap NAME during your untap step."  # Old Man of the Sea
KUDZU = ("When enchanted land becomes tapped, destroy it. That land's controller may attach this Aura to a land of "
         "their choice.")
BLIGHT = "When enchanted land becomes tapped, destroy it."
VELENO = re.compile(r"^Whenever enchanted land becomes tapped, (?:this Aura|.+?) deals (\d+) damage to that land's "
                    r"controller\.$")  # Psychic Venom


def danni_veleno(aura: Carta) -> int:
    """Psychic Venom: danni a chi controlla la terra incantata quando si tappa (0 se l'aura non ha quella riga)."""
    return next((int(m.group(1)) for r in _righe(aura) if (m := VELENO.match(r))), 0)
EVIL_PRESENCE = "Enchanted land is a Swamp."
_TIPO = r"(Plains|Island|Swamp|Mountain|Forest)"
_TERRA_E = re.compile(rf"^Enchanted land is an? {_TIPO}\.$")  # Evil Presence, anche dopo Magical Hack
TERRA_SCELTA = "Enchanted land is the chosen type."  # Phantasmal Terrain
_SCEGLI_TIPO = re.compile(r"^As (?:this Aura|.+) enters(?: the battlefield)?, choose a basic land type\.$")
_ATTACCA_SOLO = r"^{nome} can't attack unless defending player controls an? (Plains|Island|Swamp|Mountain|Forest)\.$"
_SENZA_TERRE = r"^When you control no (Plains|Island|Swamp|Mountain|Forest)s?, sacrifice {nome}\.$"
_FLUSSO = 'All artifacts have "At the beginning of your upkeep, sacrifice '  # Energy Flux


def terra_diventa(aura: Carta) -> str | None:
    """Evil Presence e Phantasmal Terrain: il tipo di terra base che diventa la terra incantata."""
    if "nchanted land is " not in aura.testo:
        return None
    for riga in _righe(aura):
        if m := _TERRA_E.match(riga):
            return m.group(1)
        if riga == TERRA_SCELTA:
            return aura.tipo_scelto or None
    return None


def terra_per_attaccare(carta: Carta) -> str | None:
    """Dandân, Pirate Ship: il tipo di terra che chi difende deve controllare («Island»)."""
    if "can't attack unless" not in carta.testo:
        return None
    return next((m.group(1) for r in _righe(carta) if (m := re.match(_ATTACCA_SOLO.format(nome=_nome(carta)), r))), None)


def terra_per_vivere(carta: Carta) -> str | None:
    """Dandân, Pirate Ship: senza terre di questo tipo chi la controlla la sacrifica."""
    if "When you control no" not in carta.testo:
        return None
    return next((m.group(1) for r in _righe(carta) if (m := re.match(_SENZA_TERRE.format(nome=_nome(carta)), r))), None)


def controlla_tipo(giocatore, tipo: str) -> bool:
    return any(c.is_terra and tipo in c.tipo_attuale.split() for c in giocatore[Zona.CAMPO])


def flussi_di_energia(partita: Partita) -> list[Carta]:
    """Energy Flux in campo: ogni artefatto si sacrifica nel mantenimento di chi lo controlla, se non paga {2}."""
    return [c for g in partita.giocatori for c in g[Zona.CAMPO] if any(r.startswith(_FLUSSO) for r in _righe(c))]
CURSED_LAND = re.compile(r"^At the beginning of the upkeep of enchanted land's controller, (?:this Aura|.+?) deals "
                         r"(\d+) damage to that player\.$")
NETHER_VOID = "Whenever a player casts a spell, counter it unless that player pays {3}."
VERMI = ("Players can't play lands.", "Lands can't enter the battlefield.",
         "At the beginning of each upkeep, any player may sacrifice two lands of their choice or have NAME deal 5 "
         "damage to that player. If a player does either, destroy NAME.")
WINTER_ORB = "As long as NAME is untapped, players can't untap more than one land during their untap steps."
MEEKSTONE = "Creatures with power 3 or greater don't untap during their controllers' untap steps."
PIXIES = ("NAME can't be blocked by artifact creatures.",
          "Prevent all damage that would be dealt to NAME by artifact creatures.")
ABOMINIO = "Whenever NAME blocks or becomes blocked by a green or white creature, destroy that creature at end of combat."
GLOOM = ("White spells cost {3} more to cast.", "Activated abilities of white enchantments cost {3} more to activate.")
BOTTIGLIA = ("Whenever one or more other nontoken permanents with a name originally printed in the Arabian Nights "
             "expansion are on the battlefield, their controllers sacrifice them.",
             "Players can't cast spells or play lands with a name originally printed in the Arabian Nights expansion.")
_SE_AVVERSARIO = (r"^{nome} gets \+(\d+)/\+(\d+) as long as an opponent controls a nontoken "
                  r"(white|blue|black|red|green) permanent\.$")  # Beasts of Bogardan
_COLORI = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}


def ha_riga(carta: Carta, modello: str) -> bool:
    return _riga_con_nome(carta, modello) in _righe(carta)


def in_campo_con(partita: Partita, modello: str) -> list[Carta]:
    """I permanenti in campo (di chiunque) con quella riga (NAME = il loro nome)."""
    return [c for g in partita.giocatori for c in g[Zona.CAMPO] if ha_riga(c, modello)]


def da_il_controllo(aura: Carta) -> bool:
    """Control Magic e Steal Artifact: chi controlla l'aura controlla il permanente incantato."""
    return ha_riga(aura, CONTROLLO) or ha_riga(aura, CONTROLLO_ARTEFATTO)


def aure_su(partita: Partita, creatura: Carta, modello: str) -> list[tuple[str, Carta]]:
    """(controllore, aura) delle aure attaccate a quella creatura con quella riga."""
    return [(g.nome, a) for g in partita.giocatori for a in g[Zona.CAMPO]
            if a.attaccata_a == creatura.id and ha_riga(a, modello)]


def resta_tappata(partita: Partita, carta: Carta) -> bool:
    """Nello stap non si stappa: Time Vault / Mana Vault, una creatura con Paralyze, forza 3+ con Meekstone."""
    if non_si_stappa(carta):
        return True
    if carta.is_creatura and aure_su(partita, carta, PARALISI[1]):
        return True
    return carta.is_creatura and carta.forza_attuale >= 3 and bool(in_campo_con(partita, MEEKSTONE))


def tassa_gloom(partita: Partita | None, carta: Carta) -> int:
    """Gloom: {3} in più per ogni Gloom in campo sulle magie bianche."""
    if partita is None or "W" not in carta.colori:
        return 0
    return 3 * len(in_campo_con(partita, GLOOM[0]))


def tassa_gloom_abilita(partita: Partita | None, carta: Carta) -> int:
    if partita is None or "W" not in carta.colori or "Enchantment" not in carta.tipo:
        return 0
    return 3 * len(in_campo_con(partita, GLOOM[1]))


def non_bloccabile_da_artefatti(carta: Carta) -> bool:
    return ha_riga(carta, PIXIES[0])


def danni_prevenuti(creatura: Carta, fonte: Carta) -> bool:
    """Argothian Pixies: niente danni dalle creature artefatto."""
    return ha_riga(creatura, PIXIES[1]) and fonte.is_creatura and "Artifact" in fonte.tipo_attuale


NON_SI_STAPPA = "NAME doesn't untap during your untap step."
SALTA_IL_TURNO = "If you would begin your turn while NAME is tapped, you may skip that turn instead. If you do, untap NAME."


def non_si_stappa(carta: Carta) -> bool:
    """«NAME doesn't untap during your untap step.» (Time Vault)"""
    return _riga_con_nome(carta, NON_SI_STAPPA) in _righe(carta)


def salta_il_turno_per_stappare(carta: Carta) -> bool:
    """Time Vault: se il tuo turno inizierebbe con la carta tappata, puoi saltarlo per stapparla."""
    return _riga_con_nome(carta, SALTA_IL_TURNO) in _righe(carta)


def riga_capita(carta: Carta, riga: str) -> bool:
    riga = riga.strip()
    return (riga in (MOAT, ALI)
            or riga in (_riga_con_nome(carta, "NAME attacks each combat if able."),
                        _riga_con_nome(carta, "NAME can't be blocked by Walls."),
                        _riga_con_nome(carta, "NAME enters the battlefield tapped."),
                        _riga_con_nome(carta, NON_SI_STAPPA), _riga_con_nome(carta, SALTA_IL_TURNO),
                        _riga_con_nome(carta, GUARDIANO), LEGAME, *PARALISI, CONTROLLO, CONTROLLO_ARTEFATTO, KUDZU, MEEKSTONE,
                        *(_riga_con_nome(carta, r) for r in PIXIES), _riga_con_nome(carta, ABOMINIO), *GLOOM,
                        *BOTTIGLIA, PURGA, BLIGHT, EVIL_PRESENCE, NETHER_VOID, *(_riga_con_nome(carta, r) for r in VERMI),
                        _riga_con_nome(carta, WINTER_ORB), _riga_con_nome(carta, PUO_RESTARE_TAPPATO),
                        _riga_con_nome(carta, "Whenever a creature dealt damage by NAME this turn dies, put a +1/+1 counter on NAME."))
            or bool(_TERRA_E.match(riga)) or riga == TERRA_SCELTA or bool(_SCEGLI_TIPO.match(riga))
            or riga.startswith(_FLUSSO)
            or bool(re.match(_ATTACCA_SOLO.format(nome=_nome(carta)), riga))
            or bool(re.match(_SENZA_TERRE.format(nome=_nome(carta)), riga))
            or bool(CURSED_LAND.match(riga)) or bool(VELENO.match(riga))
            or bool(re.match(_CONDIZIONALE.format(nome=_nome(carta)), riga))
            or bool(re.match(_SE_AVVERSARIO.format(nome=_nome(carta)), riga))
            or bool(re.match(rf"^{_nome(carta)} enters the battlefield with \w+ \+1/\+1 counters? on it\.$", riga))
            or bool(re.match(_SOGNI_INIZIALI.format(nome=_nome(carta)), riga))
            or bool(re.match(_SOGNI_MASSIMI.format(nome=_nome(carta)), riga))
            or _riga_animate_dead(carta, riga))


def danni_maledizione(aura: Carta) -> int:
    """Cursed Land: i danni nel mantenimento di chi controlla la terra incantata (0 se non è una Cursed Land)."""
    return next((int(m.group(1)) for r in _righe(aura) if (m := CURSED_LAND.match(r))), 0)


def vermi_in_campo(partita: Partita) -> Carta | None:
    """Worms of the Earth: nessuno gioca terre e nessuna terra entra in campo."""
    return next((c for g in partita.giocatori for c in g[Zona.CAMPO] if ha_riga(c, VERMI[0])), None)


def orbi_stappati(partita: Partita) -> list[Carta]:
    """Winter Orb stappati: nello stap ognuno stappa al massimo una terra."""
    return [c for c in in_campo_con(partita, WINTER_ORB) if not c.tappata]


def vuoti_del_nulla(partita: Partita) -> list[Carta]:
    """Nether Void in campo: ogni magia lanciata si neutralizza se chi la lancia non paga {3}."""
    return in_campo_con(partita, NETHER_VOID)
