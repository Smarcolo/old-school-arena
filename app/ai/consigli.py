"""Consigli di sideboard tra una partita e l'altra, ragionati come un giocatore esperto di Old School.

Guarda solo le carte dell'avversaria viste finora (non la sua lista intera, come in un torneo vero) e:
1. capisce che mazzo è il suo (aggro, controllo, midrange; più eventuali piani speciali: distruzione di terre,
   artefatti, Moat/The Abyss) e che mazzo è il tuo;
2. dà a ogni carta (del mazzo e della sideboard) un valore in QUESTO confronto: la sua forza di base più quanto
   serve contro quello che lei gioca davvero (REB vale tanto quante sono le sue carte blu, e di più se sono
   Counterspell o minacce; Shatter vale per gli artefatti che contano, non per i Mox; Bolt per le creature che
   uccide davvero; Wrath poco se le creature sono più tue che sue...);
3. scambia le carte della sideboard che valgono chiaramente di più con quelle del mazzo che valgono di meno, senza
   mai togliere il mana veloce e la Power (Black Lotus, Mox, Sol Ring, Ancestral, Time Walk...) e senza lasciare
   un mazzo di creature senza creature;
4. spiega ogni scambio, il piano di gioco del confronto, chi inizia, il mulligan e cosa aspettarsi dalla sua sideboard.

Le carte si leggono dal testo Oracle (così funziona anche con carte nuove) più una tabella di forza delle carte
dell'Old School (`FORZA`). Lo stesso ragionamento fa la sideboard dell'avversaria (`ai/sideboard.py`).
"""
import re
from collections import Counter
from dataclasses import dataclass, field

from app.cards.regole_swedish import carica_regole
from app.engine import mana
from app.engine.arabian_nights import di_arabian_nights
from app.engine.stato import Carta
from app.sapere_da_pro import ACCELERATORI, guida_mazzo

COLORI_INGLESE = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
NOMI_COLORE = {"W": "bianco", "U": "blu", "B": "nero", "R": "rosso", "G": "verde"}
SIMBOLO = {"W": "{W}", "U": "{U}", "B": "{B}", "R": "{R}", "G": "{G}"}

MOX = {"Mox Emerald", "Mox Jet", "Mox Pearl", "Mox Ruby", "Mox Sapphire"}
# Mana veloce e Power: in Old School non si tolgono in nessun confronto
INTOCCABILI = MOX | {"Black Lotus", "Sol Ring", "Mana Vault", "Ancestral Recall", "Time Walk", "Timetwister",
                     "Demonic Tutor", "Mind Twist", "Mishra's Workshop", "Library of Alexandria"}

# Forza di una carta in un confronto qualsiasi, da 0 a 10 (le carte che non ci sono si stimano dal testo)
FORZA = {
    "Balance": 7, "Braingeyser": 6, "Wheel of Fortune": 6, "Regrowth": 6, "Mana Drain": 7, "Chaos Orb": 6,
    "Shahrazad": 1, "Counterspell": 6, "Swords to Plowshares": 7, "Lightning Bolt": 6, "Chain Lightning": 5.5,
    "Psionic Blast": 5, "Fireball": 5.5, "Disintegrate": 4.5, "Disenchant": 4, "Shatter": 2.5, "Crumble": 2.5,
    "Divine Offering": 2.5, "Red Elemental Blast": 1.5, "Blue Elemental Blast": 1.5, "Terror": 4.5,
    "Wrath of God": 4.5, "Earthquake": 4, "Moat": 5, "The Abyss": 4.5, "Sylvan Library": 5.5, "Serra Angel": 6,
    "Juzám Djinn": 6.5, "Erhnam Djinn": 6, "Serendib Efreet": 5.5, "Hypnotic Specter": 6, "Su-Chi": 4,
    "Sengir Vampire": 5, "Shivan Dragon": 4.5, "Savannah Lions": 4, "Kird Ape": 4.5, "Black Knight": 4,
    "White Knight": 4, "Atog": 4, "Argothian Pixies": 3, "Birds of Paradise": 5, "Black Vise": 5,
    "Ankh of Mishra": 3.5, "Armageddon": 5, "Sinkhole": 4, "Stone Rain": 3, "Ice Storm": 3, "Control Magic": 5.5,
    "Royal Assassin": 4.5, "Nevinyrral's Disk": 4.5, "Jayemdae Tome": 4, "Howling Mine": 3, "Time Vault": 4,
    "Millstone": 4, "Mirror Universe": 4, "Ivory Tower": 2.5, "Spirit Link": 2.5, "Fellwar Stone": 3.5,
    "Dark Ritual": 4.5, "Drain Life": 4, "Underworld Dreams": 3.5, "Psychic Purge": 2.5, "Power Sink": 3.5,
    "Spell Blast": 3, "Flash Counter": 2, "Hurkyl's Recall": 2, "City in a Bottle": 1.5, "Tormod's Crypt": 1,
    "Meekstone": 2, "Gloom": 2, "Lifeforce": 1.5, "Tsunami": 1, "Tranquility": 1.5, "Shatterstorm": 1.5,
    "Guardian Beast": 3.5, "Triskelion": 5, "Juggernaut": 4.5, "Beasts of Bogardan": 3.5, "Azure Drake": 3.5,
    "Abomination": 3, "Paralyze": 3.5, "Pit Scorpion": 3, "Marsh Viper": 3, "Elves of Deep Shadow": 3.5,
    "Sedge Troll": 4.5, "Sol'kanar the Swamp King": 4.5, "Scavenger Folk": 2.5, "Twiddle": 3, "Recall": 3.5,
    "Mana Short": 3, "Transmute Artifact": 3, "Serpent Generator": 3.5, "Knowledge Vault": 2,
    "Hell's Caretaker": 3.5, "Desert Twister": 3, "Giant Growth": 3, "Gray Ogre": 2, "Field of Dreams": 1.5,
    "Steal Artifact": 3.5, "Old Man of the Sea": 4.5, "Amnesia": 4, "Ashnod's Transmogrant": 2, "Diamond Valley": 2.5,
    "Strip Mine": 6, "Maze of Ith": 5, "Mishra's Factory": 5,
}

# Quanto conta distruggere un artefatto o un incantesimo che lei ha giocato (i Mox valgono poco: uno per uno)
PESO_ARTEFATTO = {"Black Lotus": 0, "Chaos Orb": 0.3, "Tormod's Crypt": 0.3, "Sol Ring": 1.5, "Mana Vault": 1.2,
                  "Fellwar Stone": 0.8, "Black Vise": 2.5, "Ankh of Mishra": 2, "Jayemdae Tome": 2.5,
                  "Howling Mine": 2, "Time Vault": 3, "Mirror Universe": 2.5, "Millstone": 2.5,
                  "Nevinyrral's Disk": 2.5, "Ivory Tower": 2, "Triskelion": 3.5, "Juggernaut": 3, "Su-Chi": 2.5,
                  "Serpent Generator": 3, "Meekstone": 2, "Knowledge Vault": 2, "City in a Bottle": 2.5,
                  "Disrupting Scepter": 2.5}
PESO_INCANTESIMO = {"Moat": 4, "The Abyss": 4, "Control Magic": 4, "Steal Artifact": 3, "Sylvan Library": 2.5, "Underworld Dreams": 2,
                    "Paralyze": 2.5, "Spirit Link": 1.5, "Field of Dreams": 1, "Gloom": 3, "Lifeforce": 2,
                    "Animate Dead": 3, "Howling Mine": 2}
ODIO_PER_NOME = {"Gloom": {"W"}, "Tsunami": {"U"}, "Karma": {"B"}, "Flashfires": {"W"}, "Red Elemental Blast": {"U"},
                 "Blue Elemental Blast": {"R"}}
CIMITERO = {"Regrowth", "Recall", "Hell's Caretaker", "Animate Dead", "Raise Dead", "Reanimate"}
DISTRUZIONE_TERRE = {"Sinkhole", "Stone Rain", "Ice Storm", "Armageddon", "Strip Mine", "Desert Twister"}
CONTROMAGIE = {"Counterspell", "Mana Drain", "Power Sink", "Spell Blast", "Flash Counter", "Remove Soul",
               "Red Elemental Blast", "Blue Elemental Blast"}
BOMBE = {"Balance", "Mind Twist", "Wrath of God", "Armageddon", "Braingeyser", "Fireball", "Timetwister",
         "Wheel of Fortune", "Time Walk", "Ancestral Recall", "Control Magic", "Moat", "The Abyss", "Mirror Universe",
         "Time Vault", "Demonic Tutor", "Regrowth"}
RISTRETTE = set(carica_regole().ristrette)
TENACIA_RISTRETTE = 1.5  # una carta ristretta (una sola copia, tra le più forti) esce solo con un motivo vero
CALO_COPIE = 0.7  # la seconda copia di una risposta vale meno della prima, la terza ancora meno
SOGLIA = 1.0  # una carta entra solo se vale almeno così tanto più di quella che esce
MAX_SCAMBI = 8
FONTI_MINIME = 3  # per mettere dentro una carta di un colore servono almeno tante fonti di quel colore
# danni che possono andare alla testa (Bolt, Chain Lightning, Fireball, Disintegrate, Psionic Blast, Earthquake...)
BRUCIATURA = re.compile(r"deals? (?:\d+|x) damage (?:divided evenly, rounded down, among any number of targets|"
                        r"to (?:any target|target player|each player|each creature without flying and each player))")


def _testo(c: Carta) -> str:
    return c.testo.lower()


def _forza_base(c: Carta) -> float:
    if c.nome in FORZA:
        return FORZA[c.nome]
    if c.is_creatura and c.forza is not None:
        costo = mana.valore(c.costo)
        f = 1 + 0.9 * ((c.forza or 0) + (c.costituzione or 0)) - 0.9 * costo
        f += 1.5 * c.ha("flying") + 0.5 * c.ha("first strike") + 0.5 * c.ha("trample") + 0.5 * c.ha("vigilance")
        return max(0.5, min(6.0, f))
    return 3.0


def _minaccia(c: Carta) -> float:
    """Quanto pesa una creatura avversaria (forza, volo, costituzione)."""
    return max(1.0, (c.forza or 0) + 1.5 * c.ha("flying") + (c.costituzione or 0) / 2)


def _elenco(nomi: list[str], n: int = 3) -> str:
    nomi = list(dict.fromkeys(nomi))[:n]
    return ", ".join(nomi)


@dataclass
class Situazione:
    """Cosa si è visto dell'avversaria."""
    colori: Counter = field(default_factory=Counter)  # colore -> carte viste di quel colore
    esempi: dict = field(default_factory=dict)  # categoria -> nomi visti
    carte: dict = field(default_factory=dict)  # nome -> (Carta, copie viste), senza terre
    artefatti: int = 0
    incantesimi: int = 0
    creature: int = 0
    creature_nere_o_artefatto: int = 0
    volanti: int = 0
    magie: int = 0  # istantanei e stregonerie
    istantanei: int = 0
    bruciature: int = 0
    contromagie: int = 0
    terre_via: int = 0
    isole: int = 0
    non_terre: int = 0
    costo_creature: float = 0.0  # costo medio delle sue creature
    tipo: str = ""  # Aggro / Controllo / Midrange, "" se si è visto troppo poco

    def nota(self, categoria: str, nome: str) -> None:
        self.esempi.setdefault(categoria, [])
        if nome not in self.esempi[categoria]:
            self.esempi[categoria].append(nome)

    def come(self, categoria: str) -> str:
        nomi = self.esempi.get(categoria, [])
        return f" ({_elenco(nomi)})" if nomi else ""

    def creature_viste(self) -> list[tuple[Carta, int]]:
        return [(c, n) for c, n in self.carte.values() if c.is_creatura]

    def ha(self, nome: str) -> bool:
        return nome in self.carte


def leggi_avversaria(viste: Counter, info: dict[str, Carta]) -> Situazione:
    s = Situazione()
    costi = []
    for nome, n in viste.items():
        c = info.get(nome)
        if c is None:
            continue
        if c.is_terra:
            if re.search(r"\bIsland\b", c.tipo):
                s.isole += n
            if nome in DISTRUZIONE_TERRE:
                s.terre_via += n
                s.nota("terre_via", nome)
            continue
        s.carte[nome] = (c, n)
        s.non_terre += n
        testo = _testo(c)
        for colore in c.colori:
            s.colori[colore] += n
            s.nota(colore, nome)
        if "Artifact" in c.tipo:
            s.artefatti += n
            s.nota("artefatti", nome)
        if "Enchantment" in c.tipo:
            s.incantesimi += n
            s.nota("incantesimi", nome)
        if c.is_creatura:
            s.creature += n
            costi += [mana.valore(c.costo)] * n
            s.nota("creature", nome)
            if "B" in c.colori or "Artifact" in c.tipo:
                s.creature_nere_o_artefatto += n
            if c.ha("flying"):
                s.volanti += n
        if "Instant" in c.tipo or "Sorcery" in c.tipo:
            s.magie += n
        if "Instant" in c.tipo:
            s.istantanei += n
        if BRUCIATURA.search(testo):
            s.bruciature += n
            s.nota("bruciature", nome)
        if nome in CONTROMAGIE or "counter target spell" in testo:
            s.contromagie += n
            s.nota("contromagie", nome)
        if nome in DISTRUZIONE_TERRE or re.search(r"destroy (?:target|all) lands?", testo):
            s.terre_via += n
            s.nota("terre_via", nome)
        if nome in BOMBE:
            s.nota("bombe", nome)
    s.costo_creature = sum(costi) / len(costi) if costi else 0
    s.tipo = _tipo_di_mazzo(s.creature, s.bruciature, s.contromagie, s.non_terre, s.costo_creature)
    return s


def _tipo_di_mazzo(creature: int, bruciature: int, contromagie: int, totale: int, costo_creature: float) -> str:
    if totale < 4:
        return ""
    if creature / totale >= 0.45 and costo_creature <= 3 or (creature + bruciature) / totale >= 0.65:
        return "Aggro"
    if creature / totale <= 0.3 and (contromagie >= 2 or creature <= 1):
        return "Controllo"
    return "Midrange"


@dataclass
class Tuo:
    """Il mazzo di chi riceve il consiglio."""
    tipo: str
    fonti: Counter  # colore -> carte del mazzo che producono quel colore
    creature: int
    creature_a_terra: int  # senza volare
    arabian: int
    artefatti: float  # peso dei tuoi artefatti (per Shatterstorm e simili)
    incantesimi: int


def leggi_tuo(mazzo: dict[str, int], info: dict[str, Carta]) -> Tuo:
    fonti, creature, a_terra, arabian, artefatti, incantesimi = Counter(), 0, 0, 0, 0.0, 0
    bruciature = contromagie = non_terre = 0
    costi = []
    for nome, q in mazzo.items():
        c = info.get(nome)
        if c is None:
            continue
        if (f := mana.mana_prodotto(c)) is not None:
            for colore in set(f.colori) & set("WUBRG"):
                fonti[colore] += q
        if di_arabian_nights(nome):
            arabian += q
        if c.is_terra:
            continue
        non_terre += q
        if c.is_creatura:
            creature += q
            costi += [mana.valore(c.costo)] * q
            a_terra += q * (not c.ha("flying"))
        if "Artifact" in c.tipo:
            artefatti += q * PESO_ARTEFATTO.get(nome, 0.4 if nome in MOX else 1.5)
        if "Enchantment" in c.tipo:
            incantesimi += q
        testo = _testo(c)
        if BRUCIATURA.search(testo):
            bruciature += q
        if nome in CONTROMAGIE or "counter target spell" in testo:
            contromagie += q
    # il tipo del tuo mazzo come nella guida dell'allenatore (sul mazzo intero valgono i numeri assoluti)
    tipo = guida_mazzo(mazzo, info)["tipo"] if non_terre else "Midrange"
    return Tuo(tipo, fonti, creature, a_terra, arabian, artefatti, incantesimi)


def _colori_odiati(c: Carta) -> set[str]:
    testo = _testo(c)
    trovati = {COLORI_INGLESE[m] for m in re.findall(r"target (white|blue|black|red|green) (?:spell|permanent)", testo)}
    trovati |= {COLORI_INGLESE[m] for m in re.findall(r"(?:destroy|all|each) (white|blue|black|red|green) permanents?",
                                                      testo)}
    if m := re.match(r"Circle of Protection: (White|Blue|Black|Red|Green)", c.nome):
        trovati.add(COLORI_INGLESE[m.group(1).lower()])
    return trovati | ODIO_PER_NOME.get(c.nome, set())


def _uccide(c: Carta, vittima: Carta) -> bool:
    """La rimozione `c` toglie di mezzo la creatura `vittima`?"""
    testo = _testo(c)
    if c.nome == "Terror" or "nonblack" in testo:
        return "B" not in vittima.colori and "Artifact" not in vittima.tipo
    if m := re.search(r"deals? (\d+) damage to (?:any target|target creature|target attacking)", testo):
        return (vittima.costituzione or 0) <= int(m.group(1))
    if re.search(r"deals? x damage", testo):  # Fireball, Disintegrate: con abbastanza mana tutto
        return True
    if c.nome == "Earthquake":
        return not vittima.ha("flying") and (vittima.costituzione or 0) <= 3
    return True


def _e_rimozione(c: Carta) -> str:
    """"" se non lo è, altrimenti "mirata" o "di_massa"."""
    testo = _testo(c)
    if c.nome in ("Wrath of God", "Balance", "Nevinyrral's Disk", "Earthquake") or "destroy all creatures" in testo:
        return "di_massa"
    if c.nome == "The Abyss":  # vale per tutti e due: ha il suo giudizio in `valuta`
        return ""
    if (re.search(r"(?:destroy|exile) target (?:(?:nonblack|nonartifact|non-black|tapped|attacking),? )*creature", testo)
            or re.search(r"deals? (?:\d+|x) damage (?:to (?:any target|target creature)|divided)", testo)
            or c.nome in ("Control Magic", "Maze of Ith", "Chaos Orb", "Paralyze")):
        return "mirata"
    return ""


def valuta(c: Carta, s: Situazione, tuo: Tuo) -> tuple[float, list[tuple[float, str]]]:
    """Valore della carta `c` (tua) contro questa avversaria: forza di base + correzioni, con i motivi."""
    base = _forza_base(c)
    note: list[tuple[float, str]] = []
    testo = _testo(c)
    nome = c.nome
    lei = s.tipo

    def nota(delta: float, motivo: str):
        if delta:
            note.append((delta, motivo))

    # --- carte contro un colore
    if odiati := _colori_odiati(c):
        n = sum(s.colori[x] for x in odiati)
        colore = "/".join(NOMI_COLORE[x] for x in odiati)
        if n == 0:
            nota(-(base + 2), f"l'avversaria non gioca {colore}: qui è una carta morta")
        elif nome.startswith("Circle of Protection"):
            fonti = [x for x in s.esempi.get(next(iter(odiati)), []) if x in s.esempi.get("bruciature", [])
                     or (s.carte[x][0].is_creatura)]
            nota(min(6, 1.2 * len(fonti) + 0.3 * n),
                 f"le sue fonti di danno {colore} ({_elenco(fonti)}) non ti fanno più male" if fonti
                 else f"gioca {colore}{s.come(next(iter(odiati)))}")
        else:
            esempi = [x for k in odiati for x in s.esempi.get(k, [])]
            chiave = [x for x in esempi if x in s.esempi.get("contromagie", []) or x in BOMBE
                      or (s.carte[x][0].is_creatura and _forza_base(s.carte[x][0]) >= 5)]
            delta = min(7, 1.3 * n + 0.6 * len(chiave)) if n >= 2 else 0.5
            if nome in ("Red Elemental Blast", "Blue Elemental Blast"):
                motivo = (f"l'avversaria gioca {colore}: ho visto {n} sue carte {colore} ({_elenco(esempi)}). "
                          f"Per un solo mana neutralizza una sua magia {colore} o distrugge un suo permanente {colore}")
                if chiave:
                    motivo += f"; risponde anche a {_elenco(chiave)}"
            elif nome == "Tsunami":
                delta = min(7, 1.5 * s.isole) if s.isole else -base
                motivo = f"lei gioca terre con il tipo Island ({s.isole} viste): Tsunami le distrugge tutte"
            else:
                motivo = f"l'avversaria gioca {colore}{s.come(next(iter(odiati)))}"
            nota(delta, motivo)

    # --- artefatti e incantesimi
    rompe_artefatti = bool(re.search(r"destroy (?:target|all) artifacts?|target artifact or enchantment|"
                                     r"return all artifacts", testo))
    rompe_incantesimi = bool(re.search(r"destroy (?:target|all) (?:artifact or )?enchantments?|"
                                       r"target artifact or enchantment", testo))
    if (rompe_artefatti or rompe_incantesimi) and nome != "Nevinyrral's Disk":
        bersagli, peso = [], 0.0
        for x, (carta, n) in s.carte.items():
            if rompe_artefatti and "Artifact" in carta.tipo:
                p = PESO_ARTEFATTO.get(x, 0.4 if x in MOX else 2.5 if carta.is_creatura else 1.5)
            elif rompe_incantesimi and "Enchantment" in carta.tipo:
                p = PESO_INCANTESIMO.get(x, 2.0)
            else:
                continue
            peso += p * n
            if p >= 1:
                bersagli.append(x)
        di_massa = "destroy all" in testo or "return all" in testo
        if di_massa:
            peso -= (tuo.artefatti if rompe_artefatti else tuo.incantesimi * 2) * 0.6
        if peso <= 0.3:
            che = ("artefatti" if not rompe_incantesimi else "incantesimi" if not rompe_artefatti
                   else "artefatti né incantesimi")
            nota(-2.5, f"non ha mostrato {che} che valga la pena distruggere"
                 + (" (i Mox non contano: uno scambio alla pari)" if s.artefatti else "")
                 + (" e colpirebbe anche i tuoi" if di_massa and peso < 0 else ""))
        else:
            nota(min(7, 1.4 * peso),
                 f"ha {'artefatti' if rompe_artefatti and not rompe_incantesimi else 'artefatti o incantesimi'} "
                 f"che contano ({_elenco(bersagli) or _elenco(s.esempi.get('artefatti', []))})")

    # --- rimozioni per creature
    rimozione = _e_rimozione(c)
    creature = s.creature_viste()
    alla_testa = bool(BRUCIATURA.search(testo)) and not c.is_creatura  # le bruciature servono anche senza creature
    if rimozione == "mirata":
        totale = sum(_minaccia(v) * n for v, n in creature)
        colpite = [(v, n) for v, n in creature if _uccide(c, v)]
        presa = sum(_minaccia(v) * n for v, n in colpite)
        if not creature and lei and not alla_testa:
            nota(-2.5 if lei == "Controllo" else -1, "ha pochissime creature: la rimozione resta in mano")
        elif creature and nome == "Terror" and s.creature_nere_o_artefatto * 2 >= s.creature:
            nota(-4, "le sue creature sono nere o artefatto: Terror non le colpisce")
        elif creature:
            nota(min(5, 0.3 * presa) - (1.5 if s.creature <= 2 and not alla_testa else 0),
                 f"toglie le sue creature ({_elenco([v.nome for v, _ in colpite])})" if colpite else "")
            salve = [v.nome for v, _ in creature if not _uccide(c, v)]
            if salve and totale and presa / totale < 0.6 and not (alla_testa and lei != "Aggro"):
                nota(-1.5, f"non uccide {_elenco(salve)}")
    elif rimozione == "di_massa":
        sue = s.creature
        if nome == "Earthquake":
            sue = sum(n for v, n in creature if not v.ha("flying"))
        if sue >= 4 and sue >= tuo.creature * 0.6:
            nota(min(5, 0.6 * sue), f"contro tante creature ({_elenco([v.nome for v, _ in creature])}) "
                 "una rimozione di massa vale più carte")
        elif sue <= 1:
            nota(-3 if nome != "Balance" else -1, "ha pochissime creature: la rimozione di massa resta in mano")
        if tuo.creature >= 10 and nome in ("Wrath of God", "Earthquake"):
            nota(-2, "ucciderebbe più creature tue che sue")

    # --- contromagie
    if nome in CONTROMAGIE or "counter target spell" in testo:
        if lei == "Controllo":
            bombe = s.esempi.get("bombe", [])
            nota(1.5 + min(1.5, 0.5 * len(bombe)), "contro un controllo vince chi fa risolvere l'ultima magia che conta"
                 + (f" ({_elenco(bombe)})" if bombe else ""))
        elif lei == "Aggro" and s.costo_creature <= 2.5:
            nota(-2, "contro creature da 1-2 mana la contromagia arriva tardi: meglio una rimozione")
    if "counter target instant" in testo:
        nota(min(4, 0.8 * s.istantanei) - (2 if s.istantanei < 2 else 0),
             f"ha istantanei{s.come('contromagie') or ''}" if s.istantanei >= 2 else "ha pochi istantanei")

    # --- tue creature (quelle che fanno mana, come Birds of Paradise, sono acceleratori)
    if c.is_creatura and (m := re.search(r"protection from (white|blue|black|red|green)", testo)):
        colore = COLORI_INGLESE[m.group(1)]
        if s.colori[colore] >= 2:
            nota(min(2.5, 0.3 * s.colori[colore]), f"ha protezione dal {NOMI_COLORE[colore]}: le sue carte "
                 f"{NOMI_COLORE[colore]}{s.come(colore)} non possono toccarla")
    if c.is_creatura and not (mana.mana_prodotto(c) and (c.forza or 0) <= 1):
        if s.ha("Moat") and not c.ha("flying"):
            nota(-3, "lei ha Moat: le creature senza volare non attaccano")
        elif s.ha("Moat"):
            nota(1, "vola sopra il suo Moat")
        if s.ha("The Abyss"):
            nota(1.5 if "Artifact" in c.tipo else -2.5,
                 "The Abyss non distrugge le creature artefatto" if "Artifact" in c.tipo
                 else "lei ha The Abyss: ogni tuo mantenimento perdi una creatura")
        if s.ha("City in a Bottle") and di_arabian_nights(nome):
            nota(-4, "lei ha City in a Bottle: le carte di Arabian Nights vanno al cimitero")
        if lei == "Controllo":
            nota(1.5 if mana.valore(c.costo) <= 4 else 0.5, "contro un controllo servono minacce")
        elif lei == "Aggro":
            sue = [v for v, _ in creature]
            if (c.costituzione or 0) >= 4:
                nota(1.5, f"blocca bene le sue creature{s.come('creature')}")
            elif sue and (c.forza or 0) <= 2 and (c.costituzione or 0) <= 2 and \
                    sum(1 for v in sue if (v.costituzione or 0) > (c.forza or 0)) * 2 > len(sue):
                nota(-1.5, "le sue creature sono più grandi: questa non attacca e non blocca bene")
        if s.ha("Terror") and ("B" in c.colori or "Artifact" in c.tipo):
            nota(0.5, "Terror non la colpisce")
        if (c.costituzione or 0) >= 4 and s.bruciature >= 2:
            nota(0.5, "resiste alle sue bruciature")

    # --- bruciature alla testa
    if BRUCIATURA.search(testo) and not c.is_creatura:
        if s.ha("Circle of Protection: Red") and "R" in c.colori:
            nota(-3, "lei ha Circle of Protection: Red")
        elif lei == "Controllo":
            nota(1, "le partite lunghe si chiudono con i danni alla testa")
        if tuo.tipo == "Aggro" and lei and lei != "Aggro":
            nota(1, "per il tuo aggro è la portata che chiude la partita")

    # --- distruzione di terre
    if nome in DISTRUZIONE_TERRE or re.search(r"destroy (?:target|all) lands?", testo):
        if nome == "Armageddon":
            if tuo.tipo == "Aggro" and lei in ("Controllo", "Midrange"):
                nota(2.5, "con le tue creature già in campo, Armageddon la lascia senza mana per rispondere")
            elif lei == "Aggro" and tuo.tipo != "Aggro":
                nota(-3, "contro un aggro Armageddon fa più male a te")
        elif lei == "Controllo":
            nota(1, "i mazzi di controllo hanno bisogno di tutto il loro mana")
        elif lei == "Aggro":
            nota(-1.5, "le sue magie costano poco: toglierle una terra la rallenta appena")

    # --- vita, pescate, motori
    if nome in ("Spirit Link", "Ivory Tower") or nome.startswith("Circle of Protection") or "you gain" in testo \
            and "life" in testo and not rompe_artefatti:
        if lei == "Aggro" or s.bruciature >= 3:
            nota(2, "contro un mazzo che fa danni in fretta ogni punto vita conta")
        elif lei == "Controllo":
            nota(-2, "contro un controllo la vita non serve: servono carte e minacce")
    if nome in ("Jayemdae Tome", "Braingeyser", "Recall", "Howling Mine", "Knowledge Vault") \
            or re.search(r"draws? (?:two|three|x|\d) cards", testo):
        if lei == "Controllo":
            nota(1.5, "nella partita lunga vince chi pesca di più")
        elif lei == "Aggro":
            nota(-1.5, "troppo lenta contro un aggro")
    if nome == "Black Vise":
        nota(2 if lei == "Controllo" else -2 if lei == "Aggro" else 0,
             "i mazzi di controllo tengono la mano piena" if lei == "Controllo" else "contro un aggro che svuota la mano fa poco")
    if nome == "Meekstone":
        grosse = [v.nome for v, _ in creature if (v.forza or 0) >= 3]
        nota(min(4, 1.2 * len(grosse)) if grosse else -2,
             f"le sue creature grosse ({_elenco(grosse)}) non si stappano più" if grosse else "le sue creature sono piccole")
    if nome == "Moat":
        a_terra = sum(n for v, n in creature if not v.ha("flying"))
        nota(min(5, 0.7 * a_terra) - (2 if s.volanti * 2 >= max(1, s.creature) else 0) - (2 if not creature else 0),
             "le sue creature volano: Moat non le ferma" if s.volanti * 2 >= max(1, s.creature)
             else f"ferma le sue creature senza volare ({_elenco([v.nome for v, _ in creature])})" if creature
             else "ha pochissime creature")
        if tuo.creature_a_terra >= 8:
            nota(-2, "ferma anche le tue creature")
    if nome == "The Abyss":
        sue = [v.nome for v, _ in creature if "Artifact" not in v.tipo]
        nota(min(5, 0.8 * len(sue)) - (2 if not sue else 0), f"distrugge le sue creature ({_elenco(sue)})" if sue
             else "ha poche creature che The Abyss colpisce")
    if nome == "City in a Bottle":
        sue = [x for x in s.carte if di_arabian_nights(x)]
        nota((min(5, 1.5 * len(sue)) if sue else -2) - 0.5 * tuo.arabian,
             f"le sue carte di Arabian Nights ({_elenco(sue)}) vanno al cimitero" if sue
             else "non ha mostrato carte di Arabian Nights")
    if nome == "Tormod's Crypt":
        sue = [x for x in s.carte if x in CIMITERO]
        nota(1.5 * len(sue) if sue else -1, f"lei usa il cimitero ({_elenco(sue)})" if sue else "lei non usa il cimitero")
    from app import memoria  # quello che il gioco ha imparato dalle vostre partite contro questo tipo di mazzo
    nota(*memoria.correzione(nome, lei))
    return base + sum(d for d, _ in note), note


def _motivo(note: list[tuple[float, str]], positivo: bool) -> str:
    scelte = [(d, m) for d, m in note if m and (d > 0) == positivo]
    if not scelte:
        return ""
    scelte.sort(key=lambda t: -abs(t[0]))
    return "; ".join(m for _, m in scelte[:2])


def _castabile(c: Carta, tuo: Tuo) -> tuple[bool, str]:
    mancanti = [x for x in c.colori if tuo.fonti[x] < FONTI_MINIME]
    if mancanti:
        return False, ""
    poche = [x for x in c.colori if tuo.fonti[x] < 6]
    return True, (f"attenzione: hai solo {tuo.fonti[poche[0]]} fonti di {SIMBOLO[poche[0]]}" if poche else "")


def _piano(tuo: Tuo, s: Situazione) -> list[str]:
    """Il piano di gioco del confronto, come lo spiegherebbe un esperto."""
    lei, io = s.tipo, tuo.tipo
    r = []
    if not lei:
        return ["Hai visto ancora poco del suo mazzo: tieni il tuo piano e osserva cosa gioca nei primi turni."]
    coppie = {
        ("Aggro", "Controllo"): "Sei tu a dover chiudere prima che lei si stabilizzi. Metti in campo una minaccia "
                                "alla volta (non scoprirti contro le rimozioni di massa), gioca quando è tappata o "
                                "lancia due magie nello stesso turno per superare le contromagie, e tieni le "
                                "bruciature per gli ultimi punti vita.",
        ("Aggro", "Aggro"): "Partita di corsa: conta chi ha il campo. Usa le rimozioni sulle sue creature migliori "
                            "nei primi turni, scambia volentieri e attacca solo quando il contrattacco non ti uccide.",
        ("Aggro", "Midrange"): "Le sue creature sono più grosse delle tue: devi farle danni prima che arrivino. "
                               "Togli i suoi bloccanti con le bruciature e non fermarti ad aspettare.",
        ("Controllo", "Aggro"): "Qui sei tu che difendi: sopravvivi ai primi turni con rimozioni economiche, blocca "
                                "e scambia, e solo quando il campo è tuo passa all'attacco. Ogni punto vita conta.",
        ("Controllo", "Controllo"): "Partita lunga: vince chi ha più carte e risolve l'ultima magia importante. Non "
                                    "lanciare le minacce nel tuo turno con il suo mana blu aperto, usa le pescate a "
                                    "fine del suo turno e non sprecare contromagie su carte che non contano.",
        ("Controllo", "Midrange"): "Rispondi alle sue minacce una per una e conserva le contromagie per le bombe; "
                                   "alla lunga le tue pescate fanno la differenza.",
        ("Midrange", "Aggro"): "Sei più lenta ma più grossa: rallentala con rimozioni e bloccanti nei primi turni, "
                               "poi le tue creature migliori prendono il controllo.",
        ("Midrange", "Controllo"): "Fai tu la pressione: minacce che chiedono una risposta ogni turno, distruzione "
                                   "di terre se ce l'hai, e non dare tempo alle sue pescate.",
        ("Midrange", "Midrange"): "Conta chi ha le carte migliori e chi le usa meglio: decidi in ogni partita se "
                                  "sei l'aggressore o chi si difende e non sprecare rimozioni sulle creature piccole.",
    }
    r.append(f"Lei sembra {lei}, tu sei {io}. " + coppie[(io, lei)])
    if s.contromagie >= 2:
        r.append(f"Ha contromagie ({_elenco(s.esempi['contromagie'])}): gioca le magie importanti quando è tappata "
                 "o dopo averle fatto spendere la contromagia su qualcosa di meno importante.")
    if s.terre_via >= 2:
        r.append(f"Distrugge le terre ({_elenco(s.esempi['terre_via'])}): tieni le mani con i Mox e Sol Ring e, se "
                 "hai mana a sufficienza, tieni una terra in mano per ripartire.")
    if s.ha("Moat"):
        r.append("Ha Moat: servono creature che volano, o un Disenchant pronto.")
    if s.ha("The Abyss"):
        r.append("Ha The Abyss: le creature artefatto e Mishra's Factory sono le minacce che resistono.")
    bombe = [x for x in s.esempi.get("bombe", []) if x in ("Balance", "Wrath of God", "Armageddon", "Mind Twist")]
    if bombe:
        r.append(f"Ha giocato {_elenco(bombe)}: non mettere in campo tutto quello che hai, tieni qualcosa per dopo.")
    return r


def _chi_inizia(inizi: bool | None, tuo: Tuo, s: Situazione) -> str:
    if inizi is None:
        return ""
    if inizi:
        testo = "Nella prossima partita inizi tu (chi inizia non pesca al primo turno). "
        if tuo.tipo == "Aggro":
            testo += "È il vantaggio che serve a un aggro: tieni le mani che attaccano dai primi turni."
        elif s.tipo == "Aggro":
            testo += "Contro il suo aggro iniziare ti fa arrivare in tempo con i bloccanti e le rimozioni."
        else:
            testo += "Sfrutta il tempo: sei tu a giocare la prima minaccia o il primo acceleratore."
    else:
        testo = "Nella prossima partita inizia lei: tu peschi una carta in più. "
        if s.tipo == "Aggro":
            testo += "Contro il suo aggro tieni mani con risposte economiche: le mani lente perdono."
        elif tuo.tipo == "Controllo":
            testo += "Per un controllo la carta in più vale: puoi tenere una mano più lenta ma ricca di risposte."
        else:
            testo += "Tieni una mano che risponde alla sua prima minaccia."
    return testo


def _mulligan(tuo: Tuo, s: Situazione) -> str:
    if s.tipo == "Aggro":
        return "Mulligan: contro un aggro tieni solo mani con almeno una risposta da 1-2 mana o bloccanti presto."
    if s.tipo == "Controllo":
        return ("Mulligan: contro un controllo una mano con terre e due minacce va bene anche senza risposte; "
                "evita le mani di sole rimozioni.")
    if s.terre_via >= 2:
        return "Mulligan: contro la distruzione di terre le mani con Mox e Sol Ring valgono più del solito."
    return ""


def _aspettati(s: Situazione, mie_viste: Counter | None, info: dict[str, Carta]) -> list[str]:
    """Cosa può portare dentro lei dalla sua sideboard, dai colori che gioca e dalle tue carte che ha visto."""
    if not mie_viste:
        return []
    mie = leggi_avversaria(mie_viste, info)
    suoi = set(c for c, n in s.colori.items() if n)
    r = []
    if "R" in suoi and mie.colori["U"] >= 3:
        r.append(f"Red Elemental Blast contro le tue carte blu ({_elenco(mie.esempi['U'])})")
    if "U" in suoi and mie.colori["R"] >= 3:
        r.append(f"Blue Elemental Blast contro le tue carte rosse ({_elenco(mie.esempi['R'])})")
    artefatti = [x for x in mie.esempi.get("artefatti", []) if PESO_ARTEFATTO.get(x, 0.4 if x in MOX else 1.5) >= 1.5]
    if suoi & {"W", "R", "G"} and len(artefatti) >= 2:
        r.append(f"distruzione di artefatti (Disenchant, Shatter, Crumble) contro {_elenco(artefatti)}")
    if suoi & {"W", "G"} and mie.incantesimi >= 2:
        r.append(f"Disenchant o Tranquility contro i tuoi incantesimi ({_elenco(mie.esempi['incantesimi'])})")
    if "W" in suoi and mie.creature >= 6:
        r.append("rimozioni in più (Swords to Plowshares, Wrath of God) contro le tue creature")
    if "B" in suoi and mie.creature >= 6 and mie.creature_nere_o_artefatto * 2 < mie.creature:
        r.append("Terror contro le tue creature")
    if "W" in suoi and mie.bruciature >= 4:
        r.append("Circle of Protection: Red o carte che fanno guadagnare vita contro le tue bruciature")
    return r


def consiglia(sideboard: dict[str, int], mazzo: dict[str, int], viste_avversaria: Counter,
              info: dict[str, Carta], inizi: bool | None = None, mie_viste: Counter | None = None) -> dict:
    """{"entra": {nome: n}, "esce": {nome: n}, "motivi_entra", "motivi_esce", "visto", "carte_viste", "piano",
    "chi_inizia", "mulligan", "tieni", "punti_forti", "aspettati", "lei", "tu"}. Scambi uno per uno: entrano tante
    carte quante ne escono. `inizi`: se nella prossima partita inizia chi riceve il consiglio (None = non si sa);
    `mie_viste`: le sue carte che l'avversaria ha visto (per dire cosa può portare dentro lei)."""
    s = leggi_avversaria(viste_avversaria, info)
    tuo = leggi_tuo(mazzo, info)

    valori: dict[str, tuple[float, list]] = {}
    for nome in set(mazzo) | set(sideboard):
        if nome in info:
            valori[nome] = valuta(info[nome], s, tuo)

    # chi può entrare: copie in ordine di valore, ogni copia in più conta un po' meno (la prima risposta vale di più)
    dentro, avvisi_colore = [], {}
    for nome, q in sideboard.items():
        if nome not in valori or info[nome].is_terra:
            continue
        ok, avviso = _castabile(info[nome], tuo)
        if not ok:
            continue
        massimo = 1 if nome in RISTRETTE else 4
        q = min(q, max(0, massimo - mazzo.get(nome, 0)))  # mai più copie del permesso (Balance ristretta: una)
        avvisi_colore[nome] = avviso
        v, note = valori[nome]
        base = _forza_base(info[nome])
        for k in range(q):
            delta = (v - base) * (CALO_COPIE ** k)
            dentro.append((base + delta, nome, delta))
    dentro.sort(key=lambda t: -t[0])

    fuori = []
    for nome, q in mazzo.items():
        c = info.get(nome)
        if c is None or c.is_terra or nome in INTOCCABILI:
            continue
        v = valori[nome][0]
        delta = v - _forza_base(c)
        if (mana.mana_prodotto(c) or nome in ACCELERATORI) and delta >= 0:
            continue  # Birds of Paradise, Fellwar Stone, Dark Ritual: il mana in più serve in ogni confronto
        if nome in RISTRETTE:
            v += TENACIA_RISTRETTE
        fuori += [(v, nome, delta)] * q
    fuori.sort(key=lambda t: t[0])

    creature_min = int(tuo.creature * 0.7) if tuo.tipo in ("Aggro", "Midrange") else 0
    creature_ora = tuo.creature
    entra, esce = Counter(), Counter()
    usati = [False] * len(fuori)
    for v_in, nome_in, delta_in in dentro:
        if sum(entra.values()) >= MAX_SCAMBI:
            break
        scelto = None
        for i, (v_out, nome_out, delta_out) in enumerate(fuori):
            if usati[i]:
                continue
            if v_in - v_out < SOGLIA:
                break  # le altre del mazzo valgono ancora di più
            if delta_in - delta_out < SOGLIA:
                continue  # lo scambio deve venire da questo confronto, non dalla forza in generale (quella l'ha
                # già pesata chi ha costruito il mazzo)
            perde_creatura = info[nome_out].is_creatura and not info[nome_in].is_creatura
            if perde_creatura and creature_ora - 1 < creature_min:
                continue
            scelto = i
            break
        if scelto is None:
            continue
        usati[scelto] = True
        nome_out = fuori[scelto][1]
        creature_ora += info[nome_in].is_creatura - info[nome_out].is_creatura
        entra[nome_in] += 1
        esce[nome_out] += 1

    motivi_entra = {}
    for nome in entra:
        motivo = _motivo(valori[nome][1], True) or "è forte in ogni confronto e prende il posto di una carta che qui rende poco"
        if avvisi_colore.get(nome):
            motivo += f" ({avvisi_colore[nome]})"
        motivi_entra[nome] = motivo
    motivi_esce = {nome: _motivo(valori[nome][1], False) or
                   "le altre carte del mazzo servono di più in questo confronto: è quella che costa meno togliere"
                   for nome in esce}

    # le carte da non toccare e le tue carte migliori qui
    tieni = []
    veloci = [n for n in mazzo if n in INTOCCABILI and (n in MOX or n in ("Black Lotus", "Sol Ring", "Mana Vault"))]
    potenti = [n for n in mazzo if n in INTOCCABILI and n not in veloci]
    if veloci:
        tieni.append(f"Non togliere mai {_elenco(sorted(veloci), 7)}: il mana veloce vale in ogni confronto, ti fa "
                     "giocare le minacce e le risposte un turno prima di lei.")
    if potenti:
        tieni.append(f"Restano dentro anche {_elenco(sorted(potenti), 7)}: sono le carte più forti del formato, "
                     "in qualunque confronto.")
    forti = sorted(((v - _forza_base(info[n]), n, note) for n, (v, note) in valori.items()
                    if n in mazzo and not info[n].is_terra and n not in esce), key=lambda t: -t[0])
    punti_forti = [f"{n}: {_motivo(note, True)}" for d, n, note in forti[:3] if d >= 1.5 and _motivo(note, True)]

    visto = []
    if s.colori:
        visto.append("colori: " + ", ".join(f"{NOMI_COLORE[c]} {n}" for c, n in s.colori.most_common()))
    visto.append(f"{s.creature} creature, {s.magie} istantanei/stregonerie, {s.artefatti} artefatti, "
                 f"{s.incantesimi} incantesimi")
    return {"entra": dict(entra), "esce": dict(esce), "motivi_entra": motivi_entra, "motivi_esce": motivi_esce,
            "visto": "; ".join(visto), "carte_viste": sum(viste_avversaria.values()),
            "lei": s.tipo, "tu": tuo.tipo, "piano": _piano(tuo, s), "chi_inizia": _chi_inizia(inizi, tuo, s),
            "mulligan": _mulligan(tuo, s), "tieni": tieni, "punti_forti": punti_forti,
            "aspettati": _aspettati(s, mie_viste, info)}


# --- Promemoria tra una partita e l'altra: che mazzo è, cosa ha detto il banco, com'è andata le altre volte ---------

# Sideboard studiate al banco per i mazzi di Marco (strumenti/banco/studio.py, CLAUDE.md): (mazzo, archetipo) -> consiglio
STUDI_SIDEBOARD = {  # (mazzo, archetipo) -> (consiglio, carte da avere in sideboard)
    ("dreams", "The Deck"): ("−2 Field of Dreams +2 Serra Angel (al banco 81%). Non Sindbad: peggiora.", ["Serra Angel"]),
    ("dreams", "Robots"): ("−2 Field of Dreams +2 Serra Angel (64%). Shatter/Disenchant qui peggiorano.", ["Serra Angel"]),
    ("dreams", "Zoo"): ("+2 Serra Angel +2 Swords to Plowshares (70%) al posto di 2 Field e 2 Millstone. Non Earthquake.",
                        ["Serra Angel", "Swords to Plowshares"]),
    ("dreams", "Nero"): ("Trasformazione: −4 Millstone −2 Field −2 Sylvan +4 Erhnam Djinn +4 Juzám Djinn, e +2 Swords "
                         "(48%, senza 40%).", ["Erhnam Djinn", "Juzám Djinn", "Swords to Plowshares"]),
    ("erhnamgeddon", "Nero"): ("−1 Mind Twist +1 Balance (al banco dal 36% al 41%).", ["Balance"]),
    ("erhnamgeddon", "The Deck"): ("Niente cambi (61%): i Red Elemental Blast qui peggiorano (44%).", []),
    ("erhnamgeddon", "Zoo"): ("Niente cambi: la lista v2 fa già il 60%.", []),
    ("erhnamgeddon", "Robots"): ("Niente cambi: la lista v2 fa il 55%.", []),
}


def famiglia_del_mazzo(nome: str) -> str | None:
    n = nome.lower()
    return "dreams" if "dreams" in n else "erhnamgeddon" if "erhnam" in n else None


def archetipo(mazzo: dict[str, int], info: dict[str, Carta]) -> str | None:
    """The Deck, Robots, Zoo o Nero dalla lista: contromagie e poche creature, tanti artefatti, creature rosse/verdi,
    o il nero che domina."""
    magie = {n: k for n, k in mazzo.items() if (c := info.get(n)) and not c.is_terra}
    tot = sum(magie.values()) or 1
    creature = sum(k for n, k in magie.items() if info[n].is_creatura)
    artefatti = sum(k for n, k in magie.items() if "Artifact" in info[n].tipo and "{T}: Add" not in (info[n].testo or ""))
    contro = sum(k for n, k in magie.items() if re.search(r"counter target", info[n].testo or "", re.I))
    colori = Counter()
    for n, k in magie.items():
        for col in info[n].colori:
            colori[col] += k
    if artefatti >= 10:
        return "Robots"
    if contro >= 3 and creature <= 8:
        return "The Deck"
    if colori and colori.most_common(1)[0][0] == "B" and colori["B"] >= 0.5 * tot:
        return "Nero"
    if creature >= 12 and (colori["R"] or colori["G"]):
        return "Zoo"
    return None


def promemoria(mazzo_marco: str, sideboard_marco: dict[str, int], mazzo_avversaria: str,
               lista_avversaria: dict[str, int], info: dict[str, Carta], storico: list[dict]) -> list[str]:
    """Righe da ricordare prima della partita: archetipo, lo studio del banco, i risultati contro questo mazzo."""
    righe = []
    tipo = archetipo(lista_avversaria, info)
    if tipo:
        righe.append(f"«{mazzo_avversaria}» è un mazzo tipo {tipo}.")
    fam = famiglia_del_mazzo(mazzo_marco)
    if fam and tipo and (studio := STUDI_SIDEBOARD.get((fam, tipo))):
        testo, servono = studio
        mancano = [n for n in servono if n not in sideboard_marco]
        righe.append(f"Studio al banco per il tuo {mazzo_marco}: {testo}"
                     + (f" (in sideboard non hai: {', '.join(mancano)})" if mancano else ""))
    contro = [p for p in storico if p.get("avversaria") == mazzo_avversaria]
    if contro:
        vinte = sum(p.get("esito") == "vinta" for p in contro)
        perse = sum(p.get("esito") == "persa" for p in contro)
        errori = Counter(e.get("chiave") for p in contro for e in p.get("errori", []) if e.get("chiave"))
        riga = f"Contro «{mazzo_avversaria}» hai giocato {len(contro)} partite analizzate: {vinte} vinte, {perse} perse."
        if errori:
            chiave, n = errori.most_common(1)[0]
            riga += f" L'errore che ripeti di più contro questo mazzo: {chiave} ({n} volte)."
        righe.append(riga)
    return righe

