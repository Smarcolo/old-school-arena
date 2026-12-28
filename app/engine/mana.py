"""Costi di mana, fonti di mana, riserva e pagamento. Colori: W U B R G, più C per il mana incolore.

Fonti riconosciute:
- terre con tipi base nella riga del tipo (Forest, ma anche le doppie «Land — Plains Island»): uno dei loro colori;
- «{T}: Add {G}.» · «{T}: Add {C}{C}.» (Sol Ring) · «{T}: Add {U} or {W}.» · «{T}: Add one mana of any color.»;
- «{T}, Sacrifice NAME: Add three mana of any one color.» (Black Lotus);
- «Whenever NAME becomes tapped, it deals 1 damage to you.» (City of Brass) aggiunge il danno alla fonte;
- «{T}: Add {B}. NAME deals 1 damage to you.» (Elves of Deep Shadow): idem, nella stessa riga;
- «{T}: Add {C}{C}{C}. Spend this mana only to cast artifact spells.» (Mishra's Workshop): `solo_artefatti`.
  Quel mana nella riserva sta sotto la chiave "A" e paga solo il generico delle magie artefatto
  (`paga`/`piano_pagamento` con `artefatto=True`); non paga le abilità.
"""
import re
from dataclasses import dataclass

from app.engine.stato import Carta

COLORI = "WUBRG"
TERRE_BASE = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}
_RIGA_MANA = re.compile(r"^\(?\{T\}(?:, Sacrifice (?P<sacrifica>[^:]+))?: Add (?P<cosa>.+?)\."
                        r"(?: (?P<chi>.+?) deals (?P<danno>\d+) damage to you\.)?"
                        r"(?P<solo_artefatti> Spend this mana only to cast artifact spells\.)?\)?$")
_RIGA_SOGNO = re.compile(r"^Remove a dream counter from (?P<nome>.+): Add \{C\}\.$")  # Rasputin Dreamweaver
_DANNO_TAPPATA = re.compile(r"^Whenever (?P<nome>.+) becomes tapped, it deals (?P<n>\d+) damage to you\.$")
_NUMERI = {"one": 1, "two": 2, "three": 3}


@dataclass
class FonteMana:
    carta: Carta
    colori: str  # colori tra cui scegliere ("G", "UW", "WUBRG", "C")
    quantita: int = 1
    sacrifica: bool = False
    danno: int = 0
    solo_artefatti: bool = False  # Mishra's Workshop: il mana va nella riserva come "A"
    altri_usi: bool = False  # Library of Alexandria, Strip Mine: il {T} serve anche ad altro (vedi _altri_usi)
    sogno: bool = False  # Rasputin Dreamweaver: costa un segnalino sogno, non il {T} (fonti_di_mana: una per segnalino)

    @property
    def costo_d_uso(self) -> tuple:
        """Più è alto, più conviene tenerla per ultima. Le fonti con un altro uso del {T} (Library of Alexandria)
        vengono subito prima di Black Lotus: Marco, 2026-11-28, «spesso mi tappa la Library che vorrei usare per
        pescare, quando ho comunque libero il mana»."""
        return (self.sacrifica, self.sogno, self.altri_usi, self.danno, self.carta.is_creatura, len(self.colori))


def _cosa_produce(cosa: str) -> tuple[str, int] | None:
    simboli = re.findall(r"\{([WUBRGC])\}", cosa)
    if re.fullmatch(r"(\{[WUBRGC]\})+", cosa) and len(set(simboli)) == 1:
        return simboli[0], len(simboli)
    if re.fullmatch(r"\{[WUBRGC]\}(?:, \{[WUBRGC]\})*,? or \{[WUBRGC]\}", cosa):
        return "".join(simboli), 1
    if m := re.fullmatch(r"(one|two|three) mana of any (?:one )?color", cosa):
        return COLORI, _NUMERI[m.group(1)]
    return None


def danno_da_tappata(carta: Carta) -> int:
    """City of Brass: «Whenever NAME becomes tapped, it deals N damage to you.» Vale per OGNI modo in cui si tappa
    (mana, Icy Manipulator, Twiddle, Mana Short...): lo applica azioni.diventa_tappata."""
    if carta.canzone or carta.palude:
        return 0
    return sum(int(d["n"]) for riga in carta.testo.splitlines()
               if (d := _DANNO_TAPPATA.match(riga.strip())) and d["nome"] in (carta.nome, "it"))


def riga_di_mana(riga: str) -> bool:
    riga = riga.strip()
    m = _RIGA_MANA.match(riga)
    return bool((m and _cosa_produce(m["cosa"])) or _DANNO_TAPPATA.match(riga) or _RIGA_SOGNO.match(riga))


_GIA_LETTE: dict[tuple, tuple | None] = {}  # (nome, tipo, testo) -> (colori, quantità, sacrifica, danno, solo_art.,
#                                                                      altri usi)


def _altri_usi(carta: Carta) -> bool:
    """La carta ha un'abilità che non dà mana e si paga col {T} (Library of Alexandria pesca, Strip Mine distrugge una
    terra): tappata per il mana, quell'abilità non si usa più nel turno. Mishra's Factory no: si anima pagando {1} e
    pagare il generico con lei lascia libere le terre colorate (vedi piano_pagamento)."""
    from app.engine.abilita import analizza_abilita
    abilita = analizza_abilita(carta)
    return (any(a.tappa and a.tipo != "mana" for a in abilita)
            and not any(a.tipo == "anima" for a in abilita))


def mana_prodotto(carta: Carta) -> FonteMana | None:
    """La fonte di mana della carta (la prima abilità di mana riconosciuta), o None."""
    if carta.canzone:  # Titania's Song: i Mox e il Sol Ring non danno più mana
        return None
    if carta.palude:  # Evil Presence: «Enchanted land is a Swamp.» Dà solo {B} (Bayou, City of Brass, Strip Mine...)
        return FonteMana(carta, TERRE_BASE[carta.tipo_base or "Swamp"], 1)  # Phantasmal Terrain: il tipo scelto
    chiave = (carta.nome, carta.tipo, carta.testo)
    if chiave not in _GIA_LETTE:
        fonte = _leggi_mana_prodotto(carta)
        _GIA_LETTE[chiave] = (fonte.colori, fonte.quantita, fonte.sacrifica, fonte.danno,
                              fonte.solo_artefatti, _altri_usi(carta), fonte.sogno) if fonte else None
    letta = _GIA_LETTE[chiave]
    return FonteMana(carta, *letta) if letta else None


def _leggi_mana_prodotto(carta: Carta) -> FonteMana | None:
    danno = 0
    for riga in carta.testo.splitlines():
        if (d := _DANNO_TAPPATA.match(riga.strip())) and d["nome"] in (carta.nome, "it"):
            danno = int(d["n"])
    for riga in carta.testo.splitlines():
        m = _RIGA_MANA.match(riga.strip())
        if m and (prodotto := _cosa_produce(m["cosa"])):
            sacrifica = bool(m["sacrifica"])
            if sacrifica and m["sacrifica"] not in (carta.nome, "it"):
                continue
            if m["danno"] and m["chi"] not in (carta.nome, "it"):
                continue
            return FonteMana(carta, prodotto[0], prodotto[1], sacrifica, danno + int(m["danno"] or 0),
                             bool(m["solo_artefatti"]))
    for riga in carta.testo.splitlines():
        if (s := _RIGA_SOGNO.match(riga.strip())) and s["nome"] in (carta.nome, "it"):
            return FonteMana(carta, "C", 1, sogno=True)
    if carta.is_terra:
        colori = "".join(c for tipo, c in TERRE_BASE.items() if re.search(rf"\b{tipo}\b", carta.tipo.split("—")[-1]))
        if "—" in carta.tipo and colori:
            return FonteMana(carta, colori, 1, False, danno)
    return None


_COME_TERRE_AVVERSARIE = re.compile(r"^\{T\}: Add one mana of any color that a land an opponent controls could produce\.$")


def riga_da_terre_avversarie(riga: str) -> bool:
    return bool(_COME_TERRE_AVVERSARIE.match(riga.strip()))


_DA_TERRE_AVVERSARIE: dict[str, bool] = {}


def da_terre_avversarie(carta: Carta) -> bool:
    """Fellwar Stone: il colore dipende dalle terre dell'avversario (vedi fonte_in_partita)."""
    if carta.testo not in _DA_TERRE_AVVERSARIE:
        _DA_TERRE_AVVERSARIE[carta.testo] = any(riga_da_terre_avversarie(r) for r in carta.testo.splitlines())
    return _DA_TERRE_AVVERSARIE[carta.testo]


def fonte_in_partita(carta: Carta, terre_avversarie: list[Carta]) -> FonteMana | None:
    """Come mana_prodotto, ma sa anche i colori che dipendono dalla partita (Fellwar Stone)."""
    if carta.canzone:
        return None
    if da_terre_avversarie(carta):
        colori = "".join(c for c in COLORI if any(c in f.colori for t in terre_avversarie
                                                   if t.is_terra and (f := mana_prodotto(t))))
        return FonteMana(carta, colori, 1, False, 0) if colori else None
    return mana_prodotto(carta)


def analizza_costo(costo: str) -> dict[str, int]:
    """'{2}{G}{G}' -> {'generico': 2, 'G': 2}; 'X' conta quante X ci sono (es. Fireball: {'X': 1})."""
    risultato = {"generico": 0}
    for simbolo in re.findall(r"\{([^}]+)\}", costo):
        if simbolo.isdigit():
            risultato["generico"] += int(simbolo)
        elif simbolo in COLORI or simbolo == "X":
            risultato[simbolo] = risultato.get(simbolo, 0) + 1
    return risultato


def con_x(costo: dict[str, int], x: int) -> dict[str, int]:
    """Il costo da pagare scelto X: ogni {X} diventa x mana generico."""
    risultato = {k: v for k, v in costo.items() if k != "X"}
    risultato["generico"] = risultato.get("generico", 0) + costo.get("X", 0) * x
    return risultato


def valore(costo: str) -> int:
    """Costo di mana convertito (X vale 0)."""
    c = analizza_costo(costo)
    return sum(v for k, v in c.items() if k != "X")


def formatta(riserva: dict[str, int]) -> str:
    testo = "".join(f"{{{c}}}" * n for c, n in riserva.items() if n and c != "A")
    if riserva.get("A"):  # Mishra's Workshop
        testo += (" + " if testo else "") + "{C}" * riserva["A"] + " solo per artefatti"
    return testo or "vuota"


def paga(riserva: dict[str, int], costo: dict[str, int], artefatto: bool = False,
         preferiti: str = "") -> dict[str, int] | None:
    """Ritorna la riserva dopo il pagamento, o None se non basta. Il generico usa prima il mana solo per artefatti
    (se la magia è un artefatto), poi l'incolore, poi i colori più abbondanti; i colori in `preferiti` (servono
    alle altre carte in mano) per ultimi: con Black Lotus tappato per {W}{W}{W}, Serra Angel prende due bianchi e
    il generico dalle altre fonti, il terzo bianco resta per Wrath of God (caso di Marco)."""
    resto = dict(riserva)
    vincolato = resto.pop("A", 0)
    for colore, n in costo.items():
        if colore in ("generico", "X"):
            continue
        if resto.get(colore, 0) < n:
            return None
        resto[colore] -= n
    generico = costo.get("generico", 0)
    if artefatto:
        presi = min(generico, vincolato)
        vincolato -= presi
        generico -= presi
    for colore in sorted(resto, key=lambda c: (c != "C", c in preferiti, -resto[c])):
        presi = min(generico, resto[colore])
        resto[colore] -= presi
        generico -= presi
    if "A" in riserva:
        resto["A"] = vincolato
    return resto if generico == 0 else None


def paga_a_strati(strati: list[dict[str, int]], costo: dict[str, int], artefatto: bool = False,
                  preferiti: str = "") -> dict[str, int] | None:
    """Come paga, ma il mana si prende prima dal primo strato, poi dal secondo...: con il mana scelto dal giocatore
    paga prima quello delle carte scelte e la riserva solo per quello che manca (Black Lotus tappato prima per
    {U}{U}{U}: scelte due Plains per il generico, i blu restano). Ritorna la riserva risultante (tutti gli strati
    sommati) o None se non basta."""
    strati = [dict(s) for s in strati]
    for colore, n in costo.items():
        if colore in ("generico", "X"):
            continue
        for s in strati:
            presi = min(n, s.get(colore, 0))
            s[colore] = s.get(colore, 0) - presi
            n -= presi
        if n:
            return None
    generico = costo.get("generico", 0)
    for s in strati:
        if artefatto:
            presi = min(generico, s.get("A", 0))
            s["A"] = s.get("A", 0) - presi
            generico -= presi
        for colore in sorted((c for c in s if c != "A"), key=lambda c: (c != "C", c in preferiti, -s[c])):
            presi = min(generico, s[colore])
            s[colore] -= presi
            generico -= presi
    if generico:
        return None
    totale: dict[str, int] = {}
    for s in strati:
        for k, v in s.items():
            totale[k] = totale.get(k, 0) + v
    return totale


def piano_pagamento(riserva: dict[str, int], fonti: list[FonteMana], costo: dict[str, int],
                    artefatto: bool = False, preferiti: str = "") -> list[tuple[FonteMana, str]] | None:
    """Sceglie quali fonti usare (e per quale colore) per pagare il costo, usando prima la riserva.
    Per i colori usa prima le fonti meno flessibili; Lotus, City of Brass e creature solo se servono.
    Se una scelta porta a un vicolo cieco (Tundra e Plateau per {W}{U}) torna indietro e prova un'altra fonte;
    tra fonti identiche ne prova una sola. None se il costo non è pagabile.
    `artefatto`: si paga una magia artefatto, quindi vale anche il mana di Mishra's Workshop (fonti `solo_artefatti`
    e "A" nella riserva); altrimenti quelle fonti non si usano.
    `preferiti`: i colori che servono dopo (le altre carte in mano), in ordine: una fonte a più colori usata per il
    generico (Black Lotus, City of Brass) dà quello, così il mana che avanza nella riserva è utile."""
    if not artefatto:
        fonti = [f for f in fonti if not f.solo_artefatti]

    def generico(simulata: dict[str, int], disponibili: list[FonteMana]) -> list[tuple[FonteMana, str]] | None:
        """Il generico si paga prima con le fonti incolori (Sol Ring, Mishra's Factory, Library): le fonti colorate
        restano libere per le magie dopo, per esempio il Counterspell tenuto aperto. Anche se Sol Ring dà un mana
        in più del necessario: resta nella riserva per un'altra magia della fase, e un colore libero vale di più
        (lo studio del mazzo Dreams perdeva Counterspell per un'isola tappata).
        Prima prova tenendo da parte il mana in più dei colori che servono dopo (Black Lotus tappato per {U}{U}{U}
        per pagare il blu di Prodigal Sorcerer: il generico lo pagano le Plains e {U}{U} restano per la magia blu
        dopo; 2026-11-28, Marco: «voglio usarli per 2 magie distinte, non farli assorbire tutti dalla prima»)."""
        if preferiti:
            tenuta = {k: (min(v, costo.get(k, 0)) if k in preferiti else v) for k, v in simulata.items()}
            if tenuta != simulata and (scelte := _generico_da(tenuta, disponibili)) is not None:
                return scelte
        return _generico_da(simulata, disponibili)

    def _generico_da(simulata: dict[str, int], disponibili: list[FonteMana]) -> list[tuple[FonteMana, str]] | None:
        simulata, scelte, restanti = dict(simulata), [], list(disponibili)
        while paga(simulata, costo, artefatto) is None and restanti:
            # dopo le incolori, prima le fonti che non danno i colori che servono dopo (Tropical Island prima
            # del Mox Pearl, se in mano c'è Wrath of God)
            fonte = min(restanti, key=lambda f: (f.costo_d_uso[:4], f.colori != "C",
                                                 any(c in preferiti for c in f.colori), len(f.colori)))
            restanti.remove(fonte)
            colore = "C" if "C" in fonte.colori else next((c for c in preferiti if c in fonte.colori), fonte.colori[0])
            scelte.append((fonte, colore))
            chiave = "A" if fonte.solo_artefatti else colore
            simulata[chiave] = simulata.get(chiave, 0) + fonte.quantita
        return scelte if paga(simulata, costo, artefatto) is not None else None

    def cerca(simulata: dict[str, int], disponibili: list[FonteMana]) -> list[tuple[FonteMana, str]] | None:
        colore = next((c for c in COLORI if simulata.get(c, 0) < costo.get(c, 0)), None)
        if colore is None:
            return generico(simulata, disponibili)
        provate = set()
        for fonte in disponibili:
            firma = (fonte.colori, fonte.quantita, fonte.costo_d_uso)
            if colore not in fonte.colori or fonte.solo_artefatti or firma in provate:
                continue
            provate.add(firma)
            resto = cerca({**simulata, colore: simulata.get(colore, 0) + fonte.quantita},
                          [f for f in disponibili if f is not fonte])
            if resto is not None:
                return [(fonte, colore)] + resto
        return None

    return cerca(dict(riserva), sorted(fonti, key=lambda f: f.costo_d_uso))
