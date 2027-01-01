"""Abilità attivate lette dal testo Oracle (NAME = nome della carta, o «this creature»). Costi: simboli di mana,
{T}, «Sacrifice NAME», «Sacrifice an artifact» / «Sacrifice a creature» / «Sacrifice a Forest». Effetti riconosciuti:

- «NAME gets +X/+Y until end of turn.» (anche «Enchanted creature gets...» sulle aure)  -> pompa
- «NAME deals N damage to any target / target creature / target player.»                 -> danno
- «Regenerate NAME.»                                                                     -> rigenera
- «Destroy target land / artifact / creature / tapped creature / artifact or enchantment.» -> distruggi
- «You gain N life.» (Dark Heart of the Wood, con «Sacrifice a Forest» nel costo)            -> vita
- «Draw a card and reveal it. If it isn't a land card, discard it.» (Sindbad)              -> sindbad
- «The next time a red source of your choice would deal damage to you this turn, prevent that damage.»
  (Circle of Protection, anche «an artifact source»)                                       -> circolo
- «Draw a card.» (Greed, con «Pay 2 life» nel costo; + «Activate only if you have exactly seven cards in your hand.»)       -> pesca
- «Tap target artifact, creature, or land.» (Icy Manipulator), «Tap target artifact.» (Relic Barrier) -> tappa
- «Target player mills two cards.» (Millstone)                                           -> macina
- «Exchange life totals with target opponent. Activate only during your upkeep.»          -> scambia_vita
- «Destroy all artifacts, creatures, and enchantments.» (Nevinyrral's Disk)              -> distruggi_tutto
- «Untap target attacking creature. Prevent all combat damage that would be dealt to and dealt by that creature
  this turn.» (Maze of Ith)                                                               -> labirinto
- «Take an extra turn after this one.» (Time Vault)                                      -> turno_extra
- «Counter target black spell.» (Lifeforce)                                               -> neutralizza
- «Return target creature card from your graveyard to the battlefield.» (Hell's Caretaker) -> rianima
- «Exile target player's graveyard.» (Tormod's Crypt)                                     -> svuota_cimitero
- «Create a 1/1 colorless Snake artifact creature token. It has "..."» (Serpent Generator) -> pedina
- «Draw two cards, then discard three cards.» (Bazaar of Baghdad)                        -> bazar
- «Return target legendary creature to its owner's hand.» (Karakas)                      -> rimbalza
- «Prevent the next N damage that would be dealt to NAME this turn.» (Rasputin, costo «Remove a dream counter from
  NAME»)                                                                                  -> previeni
- «You gain life equal to the sacrificed creature's toughness.» (Diamond Valley)        -> vita_costituzione
- «Put a +1/+1 counter on target nonartifact creature. That creature becomes an artifact in addition to its other
  types.» (Ashnod's Transmogrant)                                                          -> trasmuta
- «Gain control of target creature with power less than or equal to NAME's power for as long as NAME remains tapped
  and that creature's power remains less than or equal to NAME's power.» (Old Man of the Sea)  -> prendi
- «Destroy target creature with islandwalk.» (Merfolk Assassin)                          -> distruggi
- «Tap target creature without flying.» (Flood)                                         -> tappa
- «Target creature gains islandwalk until end of turn. When NAME leaves the battlefield this turn, destroy that
  creature. A creature destroyed this way can't be regenerated.» (War Barge)             -> passaterra
- «NAME deals 1 damage to any target and 1 damage to you.» (Brothers of Fire)            -> danno (danni_a_te)
- «Destroy target Djinn or Efreet.» (King Suleiman)                                     -> distruggi
- «Return target creature an opponent controls to its owner's hand.» (Witch Hunter)      -> rimbalza
- «Gain control of target artifact for as long as you control NAME.» (Aladdin)           -> ruba
- «Flip a coin. If you win the flip, create a 5/5 [...] Djinn [...]» (Bottle of Suleiman) -> bottiglia
- Chaos Orb: lancio fisico sul tavolo, reso come «distruggi un permanente a scelta, poi Chaos Orb» -> chaos_orb

Le abilità di mana («...: Add ...») stanno in mana.py e non usano la pila.
"""
import re
from dataclasses import dataclass

from app.engine.stato import Carta

_PARTE = (r"(?:(?:\{[^}]+\})+|Sacrifice [^:,]+|Remove a \+1/\+1 counter from [^:,]+"
          r"|Remove a dream counter from [^:,]+|Pay \d+ life)")  # anche «{G}{G}»
_RIGA = re.compile(rf"^(?P<costo>{_PARTE}(?:, {_PARTE})*):\s*(?P<effetto>.+)$")
_POMPA = re.compile(r"^(?P<nome>.+) gets (?P<f>[+-]\d+)/(?P<c>[+-]\d+) until end of turn\.$")
_DANNO = re.compile(r"^(?P<nome>.+) deals (?P<n>\d+) damage to (?P<bersaglio>any target|target creature|target player)"
                    r"(?: or planeswalker)?(?: and (?P<a_te>\d+) damage to you)?\.$")
_RIGENERA = re.compile(r"^Regenerate (?P<nome>.+)\.$")
_DISTRUGGI = re.compile(r"^Destroy target (?P<cosa>land|artifact|creature|tapped creature|artifact or enchantment"
                        r"|creature with (?:plains|island|swamp|mountain|forest)walk|Djinn or Efreet)\.$")
_VITA = re.compile(r"^You gain (?P<n>\d+) life\.$")
_VITA_COSTITUZIONE = "You gain life equal to the sacrificed creature's toughness."
_TRASMUTA = ("Put a +1/+1 counter on target nonartifact creature. That creature becomes an artifact in addition to its "
             "other types.")
_PRENDI = ("Gain control of target creature with power less than or equal to NAME's power for as long as NAME remains "
           "tapped and that creature's power remains less than or equal to NAME's power.")
_PESCA = re.compile(r"^Draw a card\.(?P<sette> Activate only if you have exactly seven cards in your hand\.)?$")
_SINDBAD = "Draw a card and reveal it. If it isn't a land card, discard it."
_CIRCOLO = re.compile(r"^The next time an? (?P<colore>white|blue|black|red|green|artifact) source of your choice would "
                      r"deal damage to you this turn, prevent that damage\.$")
_COLORI_CIRCOLO = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G", "artifact": "A"}
_TAPPA = re.compile(r"^Tap target (?P<cosa>artifact, creature, or land|artifact|creature without flying)\.$")
_TAPPABILI = {"artifact, creature, or land": "artefatto_creatura_o_terra", "artifact": "artefatto",
              "creature without flying": "creatura_senza_volare"}
_DISTRUGGI_TUTTO = "Destroy all artifacts, creatures, and enchantments."
_TURNO_EXTRA = "Take an extra turn after this one."
_NEUTRALIZZA = re.compile(r"^Counter target (?P<colore>white|blue|black|red|green) spell\.$")
_RIANIMA = re.compile(r"^Return target creature card from your graveyard to the battlefield\."
                      r"(?P<mantenimento> Activate only during your upkeep\.)?$")
_SVUOTA_CIMITERO = re.compile(r"^(?:Exile target player's graveyard|Remove target player's graveyard from the game)\.$")
_PEDINA = re.compile(r'^Create an? (?P<f>\d+)/(?P<c>\d+) colorless (?P<nome>[A-Z][a-z]+) artifact creature token\.'
                     r'(?: It has "(?P<testo>[^"]+)")?$')
_LABIRINTO = ("Untap target attacking creature. Prevent all combat damage that would be dealt to and dealt by that "
              "creature this turn.")
_ANIMA = re.compile(r"^(?P<nome>.+) becomes an? (?P<f>\d+)/(?P<c>\d+) (?P<tipi>[A-Za-z\- ]+?) creature until end of "
                    r"(?P<fino>turn|combat)\.(?: It's still a land\.)?(?P<combattimento> Activate only during combat\.)?$")
_POMPA_BERSAGLIO = re.compile(r"^Target Assembly-Worker creature gets (?P<f>[+-]\d+)/(?P<c>[+-]\d+) until end of turn\.$")
_SCARTA = re.compile(r"^Target player discards a card\.(?P<turno> Activate only during your turn\.)?$")
_MACINA = re.compile(r"^Target player (?:mills (?P<n>\w+) cards?|puts the top (?P<n2>\w+) cards? of (?:their|his or her) library into (?:their|his or her) graveyard)\.$")
_BAZAR = re.compile(r"^Draw two cards, then discard three cards\.$")
_RIMBALZA = re.compile(r"^Return target legendary creature to its owner's hand\.$")
_RIMBALZA_SUA = "Return target creature an opponent controls to its owner's hand."  # Witch Hunter
_RUBA = re.compile(r"^Gain control of target artifact for as long as you control (?P<nome>.+)\.$")  # Aladdin
_BOTTIGLIA = re.compile(r"^Flip a coin\. If you win the flip, create a 5/5 colorless Djinn artifact creature token with "
                        r"flying\. If you lose the flip, (?P<nome>.+) deals (?P<n>\d+) damage to you\.$")
_PREVIENI = re.compile(r"^Prevent the next (?P<n>\d+) damage that would be dealt to (?P<nome>.+) this turn\.$")
_SCAMBIA_VITA = re.compile(r"^Exchange life totals with target opponent\.(?P<mantenimento> Activate only during your upkeep\.)?$")
_NUMERI = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_BERSAGLI = {"any target": "qualsiasi", "target creature": "creatura", "target player": "giocatore"}
_DISTRUGGIBILI = {"land": "terra", "artifact": "artefatto", "creature": "creatura", "tapped creature": "creatura_tappata",
                  "artifact or enchantment": "artefatto_o_incantesimo", "Djinn or Efreet": "djinn_o_efreet",
                  **{f"creature with {t}walk": f"creatura_con_{t}walk"
                     for t in ("plains", "island", "swamp", "mountain", "forest")}}
_PASSATERRA = re.compile(r"^Target creature gains (?P<parola>(?:plains|island|swamp|mountain|forest)walk) until end of "
                         r"turn\. When (?P<nome>.+) leaves the battlefield this turn, destroy that creature\. A creature "
                         r"destroyed this way can't be regenerated\.$")


@dataclass
class AbilitaAttivata:
    indice: int  # posizione tra le abilità attivate della carta
    testo: str
    costo_mana: str  # es. "{R}" o "" se costa solo {T}
    tappa: bool
    tipo: str  # "pompa", "danno", "rigenera", "distruggi", "pesca", "tappa"
    forza: int = 0
    costituzione: int = 0
    danni: int = 0
    bersaglio: str | None = None
    su_incantata: bool = False  # abilità di un'aura che pompa la creatura incantata (es. Firebreathing)
    sacrifica_se: bool = False  # «Sacrifice NAME» nel costo
    sacrifica_tipo: str = ""  # "artefatto" / "creatura" / "foresta" per «Sacrifice an artifact / a creature / a Forest»
    solo_con_sette: bool = False  # Library of Alexandria
    solo_nel_tuo_turno: bool = False  # Disrupting Scepter
    togli_segnalino: bool = False  # «Remove a +1/+1 counter from NAME» (Triskelion)
    solo_nel_mantenimento: bool = False  # Mirror Universe
    quante: int = 0  # carte macinate (Millstone)
    tipo_animato: str = ""  # per «anima»: es. "Artifact Creature — Assembly-Worker"; per «pedina» il suo nome
    testo_pedina: str = ""  # testo della pedina creata (Serpent Generator: il veleno)
    solo_in_combattimento: bool = False  # «Activate only during combat.» (Jade Statue)
    fino_a_fine_combattimento: bool = False  # «until end of combat» (Jade Statue)
    costo_vita: int = 0  # «Pay N life» nel costo (Greed)
    danni_a_te: int = 0  # «... and N damage to you» (Brothers of Fire)
    togli_sogno: bool = False  # «Remove a dream counter from NAME» (Rasputin Dreamweaver)


def _di_se_stessa(nome_nel_testo: str, carta: Carta) -> bool:
    return nome_nel_testo.lower() in (carta.nome.lower(), "this creature", "cardname", "~", "it")


_GIA_ANALIZZATE: dict[tuple, tuple] = {}  # (nome, tipo, testo) -> abilità: il risultato dipende solo da questi


def analizza_abilita(carta: Carta) -> list[AbilitaAttivata]:
    if carta.canzone or carta.palude:  # Titania's Song: «loses all abilities»; Evil Presence: è solo una Swamp
        return []
    chiave = (carta.nome, carta.tipo, carta.testo)
    if (trovate := _GIA_ANALIZZATE.get(chiave)) is None:
        trovate = _GIA_ANALIZZATE[chiave] = tuple(_analizza_abilita(carta))
    return list(trovate)


def _analizza_abilita(carta: Carta) -> list[AbilitaAttivata]:
    trovate = []
    if carta.nome == "Chaos Orb":  # il lancio fisico non si può fare: si sceglie il permanente colpito
        riga = next((r.strip() for r in carta.testo.splitlines() if r.strip().startswith("{1}, {T}:")), "")
        return [AbilitaAttivata(0, riga or "{1}, {T}: distrugge un permanente, poi Chaos Orb", "{1}", True,
                                "chaos_orb", bersaglio="permanente")]
    for riga in carta.testo.splitlines():
        riga = riga.strip()
        m = _RIGA.match(riga)
        if not m or m["effetto"].startswith("Add "):
            continue
        parti = [p.strip() for p in m["costo"].split(",")]
        simboli = [p for p in parti if p.startswith("{")]
        sacrifici = [p.removeprefix("Sacrifice ").strip() for p in parti if p.startswith("Sacrifice ")]
        togli_segnalino = any(p.startswith("Remove a +1/+1 counter from ") and _di_se_stessa(p.removeprefix(
            "Remove a +1/+1 counter from "), carta) for p in parti)
        togli_sogno = any(p.startswith("Remove a dream counter from ") and _di_se_stessa(p.removeprefix(
            "Remove a dream counter from "), carta) for p in parti)
        if any(p.startswith("Remove a dream counter from ") for p in parti) and not togli_sogno:
            continue
        costo_vita = sum(int(p.split()[1]) for p in parti if p.startswith("Pay "))
        sacrifica_se = any(_di_se_stessa(s, carta) for s in sacrifici)
        tipi_sacrificio = {"an artifact": "artefatto", "a creature": "creatura", "a Forest": "foresta"}
        sacrifica_tipo = next((tipi_sacrificio[s] for s in sacrifici if s in tipi_sacrificio), "")
        if len(sacrifici) != int(sacrifica_se) + int(bool(sacrifica_tipo)):
            continue  # un sacrificio che non sappiamo pagare
        base = dict(indice=len(trovate), testo=riga, costo_mana="".join(s for s in simboli if s != "{T}"),
                    tappa="{T}" in simboli, sacrifica_se=sacrifica_se, sacrifica_tipo=sacrifica_tipo,
                    togli_segnalino=togli_segnalino, togli_sogno=togli_sogno, costo_vita=costo_vita)
        effetto = m["effetto"].strip()
        if (p := _POMPA.match(effetto)) and _di_se_stessa(p["nome"], carta):
            trovate.append(AbilitaAttivata(**base, tipo="pompa", forza=int(p["f"]), costituzione=int(p["c"])))
        elif p and p["nome"].lower() == "enchanted creature" and carta.is_aura:
            trovate.append(AbilitaAttivata(**base, tipo="pompa", forza=int(p["f"]), costituzione=int(p["c"]), su_incantata=True))
        elif (r := _RIGENERA.match(effetto)) and _di_se_stessa(r["nome"], carta):
            trovate.append(AbilitaAttivata(**base, tipo="rigenera"))
        elif (d := _DANNO.match(effetto)) and _di_se_stessa(d["nome"], carta):
            trovate.append(AbilitaAttivata(**base, tipo="danno", danni=int(d["n"]),
                                           bersaglio=_BERSAGLI[d["bersaglio"]], danni_a_te=int(d["a_te"] or 0)))
        elif d := _DISTRUGGI.match(effetto):
            trovate.append(AbilitaAttivata(**base, tipo="distruggi", bersaglio=_DISTRUGGIBILI[d["cosa"]]))
        elif (pt := _PASSATERRA.match(effetto)) and _di_se_stessa(pt["nome"], carta):  # la parola in tipo_animato
            trovate.append(AbilitaAttivata(**base, tipo="passaterra", bersaglio="creatura", tipo_animato=pt["parola"]))
        elif vi := _VITA.match(effetto):
            trovate.append(AbilitaAttivata(**base, tipo="vita", quante=int(vi["n"])))
        elif effetto == _VITA_COSTITUZIONE and sacrifica_tipo == "creatura":
            trovate.append(AbilitaAttivata(**base, tipo="vita_costituzione"))
        elif effetto == _TRASMUTA:
            trovate.append(AbilitaAttivata(**base, tipo="trasmuta", bersaglio="creatura_non_artefatto"))
        elif effetto == _PRENDI.replace("NAME", carta.nome):
            trovate.append(AbilitaAttivata(**base, tipo="prendi", bersaglio="creatura_non_piu_forte"))
        elif pe := _PESCA.match(effetto):
            trovate.append(AbilitaAttivata(**base, tipo="pesca", solo_con_sette=bool(pe["sette"])))
        elif ci := _CIRCOLO.match(effetto):  # il colore («A» = artefatto) in tipo_animato
            trovate.append(AbilitaAttivata(**base, tipo="circolo", tipo_animato=_COLORI_CIRCOLO[ci["colore"]]))
        elif _BAZAR.match(effetto):
            trovate.append(AbilitaAttivata(**base, tipo="bazar"))
        elif _RIMBALZA.match(effetto):
            trovate.append(AbilitaAttivata(**base, tipo="rimbalza", bersaglio="creatura_leggendaria"))
        elif effetto == _RIMBALZA_SUA:
            trovate.append(AbilitaAttivata(**base, tipo="rimbalza", bersaglio="creatura_avversaria"))
        elif (ru := _RUBA.match(effetto)) and _di_se_stessa(ru["nome"], carta):
            trovate.append(AbilitaAttivata(**base, tipo="ruba", bersaglio="artefatto"))
        elif (bo := _BOTTIGLIA.match(effetto)) and _di_se_stessa(bo["nome"], carta):
            trovate.append(AbilitaAttivata(**base, tipo="bottiglia", danni=int(bo["n"])))
        elif (pv := _PREVIENI.match(effetto)) and _di_se_stessa(pv["nome"], carta):
            trovate.append(AbilitaAttivata(**base, tipo="previeni", quante=int(pv["n"])))
        elif effetto == _SINDBAD:
            trovate.append(AbilitaAttivata(**base, tipo="sindbad"))
        elif effetto in (_LABIRINTO, _LABIRINTO.replace("that creature", "it")):  # «it»: la carta di prova
            trovate.append(AbilitaAttivata(**base, tipo="labirinto", bersaglio="creatura_attaccante"))
        elif effetto == _DISTRUGGI_TUTTO:
            trovate.append(AbilitaAttivata(**base, tipo="distruggi_tutto"))
        elif ne := _NEUTRALIZZA.match(effetto):
            trovate.append(AbilitaAttivata(**base, tipo="neutralizza", bersaglio=f"magia_{ne['colore'].lower()}"))
        elif ri := _RIANIMA.match(effetto):
            trovate.append(AbilitaAttivata(**base, tipo="rianima", bersaglio="creatura_tuo_cimitero",
                                           solo_nel_mantenimento=bool(ri["mantenimento"])))
        elif _SVUOTA_CIMITERO.match(effetto):
            trovate.append(AbilitaAttivata(**base, tipo="svuota_cimitero", bersaglio="giocatore"))
        elif effetto == _TURNO_EXTRA:
            trovate.append(AbilitaAttivata(**base, tipo="turno_extra"))
        elif pd := _PEDINA.match(effetto):
            # nel testo della pedina «Serpent Generator» / «this creature» è la pedina stessa
            testo = re.sub(rf"{re.escape(carta.nome)}|this creature", pd["nome"], pd["testo"] or "")
            trovate.append(AbilitaAttivata(**base, tipo="pedina", forza=int(pd["f"]), costituzione=int(pd["c"]),
                                           tipo_animato=pd["nome"], testo_pedina=testo))
        elif ta := _TAPPA.match(effetto):
            trovate.append(AbilitaAttivata(**base, tipo="tappa", bersaglio=_TAPPABILI[ta["cosa"]]))
        elif (an := _ANIMA.match(effetto)) and _di_se_stessa(an["nome"], carta):
            tipi = an["tipi"].split()
            sottotipo = " ".join(t for t in tipi if t not in ("artifact", "Artifact"))
            tipo = ("Artifact " if any(t.lower() == "artifact" for t in tipi) else "") + f"Creature — {sottotipo}"
            trovate.append(AbilitaAttivata(**base, tipo="anima", forza=int(an["f"]), costituzione=int(an["c"]), tipo_animato=tipo,
                                           solo_in_combattimento=bool(an["combattimento"]),
                                           fino_a_fine_combattimento=an["fino"] == "combat"))
        elif pb := _POMPA_BERSAGLIO.match(effetto):
            trovate.append(AbilitaAttivata(**base, tipo="pompa_bersaglio", forza=int(pb["f"]), costituzione=int(pb["c"]),
                                           bersaglio="assembly_worker"))
        elif mc := _MACINA.match(effetto):
            n = mc["n"] or mc["n2"]
            trovate.append(AbilitaAttivata(**base, tipo="macina", bersaglio="giocatore",
                                           quante=int(n) if n.isdigit() else _NUMERI.get(n, 1)))
        elif sv := _SCAMBIA_VITA.match(effetto):
            trovate.append(AbilitaAttivata(**base, tipo="scambia_vita", bersaglio="avversario",
                                           solo_nel_mantenimento=bool(sv["mantenimento"])))
        elif sc := _SCARTA.match(effetto):
            trovate.append(AbilitaAttivata(**base, tipo="scarta", bersaglio="giocatore", solo_nel_tuo_turno=bool(sc["turno"])))
    return trovate


def riga_capita(carta: Carta, riga: str) -> bool:
    """True se la riga di testo è un'abilità attivata che il motore sa usare."""
    return any(a.testo == riga.strip() for a in analizza_abilita(carta))
