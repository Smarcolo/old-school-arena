"""Abilità innescate lette dal testo Oracle. Riconosce solo frasi complete e note: meglio non innescare che
innescare male. Forme gestite («NAME» è il nome della carta):

Momento:  «At the beginning of your upkeep, ...»            (mantenimento di chi la controlla)
          «At the beginning of each opponent's upkeep, ...» / «the chosen player's upkeep» (dell'avversario)
          «At the beginning of each player's upkeep, ...» / «each upkeep» (di ogni giocatore)
          «At the beginning of each player's draw step, ...» / «your draw step»
          «At the beginning of the end step, ...» / «your end step»
          «When NAME enters the battlefield, ...»
          «Whenever an opponent draws a card, ...»                (una volta per ogni carta pescata; Underworld Dreams)
          «Whenever NAME attacks, ...» / «Whenever NAME blocks, ...» (Mijae Djinn, Ydwen Efreet: si tira una moneta)
          «Whenever NAME deals damage to a player, ...»          (anche a chi la controlla; Pit Scorpion, Marsh Viper)
          «Whenever a player casts a black spell, ...»           (Sol'kanar: momento «magia_<colore>»)
          «Whenever a land enters the battlefield, ...»          (Ankh of Mishra: «that land's controller»)
          «Whenever a land is put into a graveyard from the battlefield, ...» (Dingus Egg: momento «terra_cimitero»)
Condizione: «..., if NAME is untapped, ...» / «if NAME is tapped» (controllata anche alla risoluzione)
Effetti:  «NAME deals N damage to you» · «you lose N life» · «you gain N life» · «NAME deals N damage to that player»
          «NAME deals X damage to that player, where X is the number of cards in their hand minus N» (Black Vise)
          «NAME deals X damage to that player, where X is N minus the number of cards in their hand» (The Rack)
          «you gain X life, where X is the number of cards in your hand minus N» (Ivory Tower)
          «that player draws an additional card» · «you draw a card» · «draw a card»
          «sacrifice NAME» · «sacrifice NAME unless you pay {..}» · «NAME deals N damage to you unless you pay {..}»
          «that player gets a poison counter» · «that player gets N poison counters» (anche «two», «three»)
          «you may pay {..}. If you do, untap NAME» (Mana Vault)
          «create a 4/4 red Bird creature token with flying at the beginning of the next end step» (Rukh Egg)
          «unless you pay {..}, tap NAME and sacrifice a land of an opponent's choice» (Demonic Hordes)
"""
import re
from dataclasses import dataclass

from app.engine.stato import Carta

_COSTO = r"((?:\{[^}]+\})+)"
_MOMENTI = [
    (r"your upkeep", "mantenimento", "tuo"),
    (r"each opponent's upkeep|the chosen player's upkeep", "mantenimento", "avversario"),
    (r"each player's upkeep|each upkeep", "mantenimento", "ogni"),
    (r"your draw step", "pescata", "tuo"),
    (r"each player's draw step", "pescata", "ogni"),
    (r"your end step", "finale", "tuo"),
    (r"the end step", "finale", "ogni"),
]


@dataclass
class Innesco:
    testo: str
    momento: str  # "mantenimento", "pescata", "finale", "entra", "muore", "danno_avversario", "danno_giocatore",
    # "pesca_avversario"
    chi: str  # di chi deve essere il turno: "tuo", "avversario", "ogni" ("tuo" anche per «entra»)
    effetto: str
    n: int = 0
    costo: str = ""  # per «unless you pay»
    se_stappata: bool = False
    se_tappata: bool = False  # «if NAME is tapped» (Mana Vault)


def _effetti(nome: str) -> list[tuple[re.Pattern, str]]:
    n = rf"(?:{re.escape(nome)}|it)"
    return [
        (re.compile(rf"^{n} deals (\d+) damage to you unless you pay {_COSTO}$", re.I), "danno_te_salvo_paga"),
        (re.compile(rf"^sacrifice {n} unless you pay {_COSTO}$", re.I), "sacrifica_salvo_paga"),
        (re.compile(rf"^you may pay {_COSTO}\. If you do, untap {n}$", re.I), "stappa_se_paga"),
        (re.compile(rf"^unless you pay {_COSTO}, tap {n} and sacrifice a land of an opponent's choice$", re.I),
         "orde_salvo_paga"),
        (re.compile(rf"^{n} deals (\d+) damage to you$", re.I), "danno_te"),
        (re.compile(rf"^{n} deals (\d+) damage to (?:that player|that land's controller)$", re.I), "danno_quel_giocatore"),
        (re.compile(r"^you lose (\d+) life$", re.I), "perdi_vita"),
        (re.compile(r"^you gain (\d+) life$", re.I), "guadagna_vita"),
        (re.compile(rf"^{n} deals X damage to that player, where X is the number of cards in their hand minus (\d+)$", re.I), "danno_mano_meno"),
        (re.compile(rf"^{n} deals X damage to that player, where X is (\d+) minus the number of cards in their hand$", re.I), "danno_meno_mano"),
        (re.compile(r"^you gain X life, where X is the number of cards in your hand minus (\d+)$", re.I), "vita_mano_meno"),
        (re.compile(r"^that player draws an additional card$", re.I), "pesca_quel_giocatore"),
        (re.compile(r"^(?:you )?draws? a card$", re.I), "pesca_tu"),
        (re.compile(rf"^sacrifice {n}$", re.I), "sacrifica"),
        (re.compile(r"^destroy target nonartifact creature that player controls of their choice\. It can't be regenerated$", re.I), "abisso"),
        (re.compile(r"^target non-Wall creature an opponent controls gains forestwalk until your next upkeep$", re.I), "erhnam"),
        (re.compile(rf"^{n} deals damage to that player equal to the number of Swamps they control$", re.I), "danno_paludi"),
        (re.compile(rf"^flip a coin\. If you lose the flip, remove {n} from combat and tap it$", re.I), "moneta_attacco"),
        (re.compile(rf"^flip a coin\. If you lose the flip, remove {n} from combat and it can't block this turn\. Creatures "
                    r"it was blocking that had become blocked by only .+ this combat become unblocked$", re.I), "moneta_blocco"),
        (re.compile(r"^that player discards a card at random$", re.I), "scarta_caso"),
        (re.compile(r"^add ((?:\{C\})+)$", re.I), "aggiungi_incolore"),
        (re.compile(r"^create a 4/4 red Bird creature token with flying at the beginning of the next end step$", re.I),
         "uovo_di_rukh"),
        (re.compile(r"^that player gets (a|one|two|three|\d+) poison counters?$", re.I), "veleno"),
    ]


_NUMERI = {"a": 1, "one": 1, "two": 2, "three": 3}


def _effetto(nome: str, testo: str) -> tuple[str, int, str] | None:
    for regex, tipo in _effetti(nome):
        if m := regex.match(testo):
            gruppi = m.groups()
            numero = next((int(g) for g in gruppi if g and g.isdigit()), 0)
            if tipo == "aggiungi_incolore":
                numero = gruppi[0].count("{C}")
            if tipo == "veleno":
                numero = _NUMERI.get(gruppi[0].lower()) or int(gruppi[0])
            costo = next((g for g in gruppi if g and g.startswith("{")), "") if tipo != "aggiungi_incolore" else ""
            return tipo, numero, costo
    return None


_SYLVAN = re.compile(r"^At the beginning of your draw step, you may draw two additional cards\. If you do, choose two "
                     r"cards in your hand drawn this turn\. For each of those cards, pay 4 life or put the card on top "
                     r"of your library\.$", re.I)


_GIA_ANALIZZATI: dict[tuple, tuple] = {}  # (nome, testo) -> inneschi: il risultato dipende solo da questi


def analizza_inneschi(carta: Carta) -> list[Innesco]:
    if carta.canzone or carta.palude:  # Titania's Song: «loses all abilities»; Evil Presence
        return []
    chiave = (carta.nome, carta.testo)
    if (trovati := _GIA_ANALIZZATI.get(chiave)) is None:
        trovati = _GIA_ANALIZZATI[chiave] = tuple(_analizza_inneschi(carta))
    return list(trovati)


def _analizza_inneschi(carta: Carta) -> list[Innesco]:
    trovati = []
    nome = re.escape(carta.nome)
    for riga in carta.testo.splitlines():
        if _SYLVAN.match(riga.strip()):
            trovati.append(Innesco(riga.strip(), "pescata", "tuo", "sylvan"))
        if re.match(rf"^At the beginning of your upkeep, if {nome} started the turn untapped, put a dream counter on "
                    rf"(?:it|{nome})\.$", riga.strip(), re.I):  # Rasputin (condizione in azioni.metti_inneschi)
            trovati.append(Innesco(riga.strip(), "mantenimento", "tuo", "sogno"))
    for riga in carta.testo.splitlines():
        riga = riga.strip()
        corpo = riga.rstrip(".")
        if m := re.match(rf"^When {nome} enters the battlefield, (.+)$", corpo, re.I):
            if e := _effetto(carta.nome, m.group(1)):
                trovati.append(Innesco(riga, "entra", "tuo", *e))
            continue
        if m := re.match(rf"^When {nome} dies, (.+)$", corpo, re.I):
            if e := _effetto(carta.nome, m.group(1)):
                trovati.append(Innesco(riga, "muore", "tuo", *e))
            continue
        if m := re.match(rf"^Whenever {nome} (attacks|blocks), (.+)$", corpo, re.I):  # Mijae Djinn, Ydwen Efreet
            if e := _effetto(carta.nome, m.group(2)):
                trovati.append(Innesco(riga, "attacca" if m.group(1).lower() == "attacks" else "blocca", "tuo", *e))
            continue
        if m := re.match(r"^Whenever an opponent draws a card, (.+)$", corpo, re.I):
            if e := _effetto(carta.nome, m.group(1)):
                trovati.append(Innesco(riga, "pesca_avversario", "ogni", *e))
            continue
        if m := re.match(rf"^Whenever {nome} deals damage to an opponent, (.+)$", corpo, re.I):
            if e := _effetto(carta.nome, m.group(1)):
                trovati.append(Innesco(riga, "danno_avversario", "tuo", *e))
            continue
        if m := re.match(r"^Whenever a player casts an? (white|blue|black|red|green) spell, (.+)$", corpo, re.I):
            colore = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}[m.group(1).lower()]
            if e := _effetto(carta.nome, m.group(2)):
                trovati.append(Innesco(riga, f"magia_{colore}", "ogni", *e))
            continue
        if m := re.match(r"^Whenever a land enters the battlefield, (.+)$", corpo, re.I):
            if e := _effetto(carta.nome, m.group(1)):
                trovati.append(Innesco(riga, "terra_entra", "ogni", *e))
            continue
        if m := re.match(r"^Whenever a land is put into a graveyard from the battlefield, (.+)$", corpo, re.I):
            if e := _effetto(carta.nome, m.group(1)):
                trovati.append(Innesco(riga, "terra_cimitero", "ogni", *e))
            continue
        if m := re.match(rf"^Whenever {nome} deals damage to a player, (.+)$", corpo, re.I):
            if e := _effetto(carta.nome, m.group(1)):
                trovati.append(Innesco(riga, "danno_giocatore", "ogni", *e))
            continue
        m = re.match(r"^At the beginning of (.+?), (?:if (.+?) is (untapped|tapped), )?(.+)$", corpo, re.I)
        if not m:
            continue
        momento = next(((mo, chi) for pattern, mo, chi in _MOMENTI if re.fullmatch(pattern, m.group(1), re.I)), None)
        condizione_ok = m.group(2) is None or m.group(2).lower() in (carta.nome.lower(), "it")
        if momento and condizione_ok and (e := _effetto(carta.nome, m.group(4))):
            trovati.append(Innesco(riga, momento[0], momento[1], *e, se_stappata=(m.group(3) or "").lower() == "untapped",
                                   se_tappata=(m.group(3) or "").lower() == "tapped"))
    return trovati


def riga_capita(carta: Carta, riga: str) -> bool:
    riga = riga.strip()
    if re.fullmatch(rf"As {re.escape(carta.nome)} enters the battlefield, choose an opponent\.", riga, re.I):
        return True  # in due giocatori l'avversario è uno solo
    return any(i.testo == riga for i in analizza_inneschi(carta))
