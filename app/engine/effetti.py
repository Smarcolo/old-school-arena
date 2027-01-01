"""Effetti di istantanei e stregonerie, registrati per nome della carta, e tipi di bersaglio.

Una funzione effetto riceve (partita, oggetto_pila) e applica l'effetto usando le funzioni di azioni.py.
`bersaglio` è una chiave di TIPI_BERSAGLIO, o None se la magia non bersaglia.
Finché una carta non è registrata qui, il motore non permette di lanciarla.
"""
from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Effetto:
    funzione: Callable
    bersaglio: str | None = None
    max_bersagli: int = 1  # 0 = quanti se ne vuole (Fireball)
    costo_per_bersaglio: str = ""  # mana in più per ogni bersaglio oltre il primo
    rimuovi_dal_gioco: bool = False  # dopo la risoluzione va tra le rimosse, non nel cimitero (Recall)
    x_colore: str = ""  # «Spend only black mana on X» (Drain Life): la X si paga solo con mana di quel colore


EFFETTI: dict[str, Effetto] = {}


def effetto(nome: str, bersaglio: str | None = None, max_bersagli: int = 1, costo_per_bersaglio: str = "",
            rimuovi_dal_gioco: bool = False, x_colore: str = ""):
    def registra(funzione: Callable) -> Callable:
        EFFETTI[nome] = Effetto(funzione, bersaglio, max_bersagli, costo_per_bersaglio, rimuovi_dal_gioco, x_colore)
        return funzione
    return registra


def _creatura(o) -> bool:
    from app.engine.stato import Carta
    return isinstance(o, Carta) and o.is_creatura


def _di_colore(colore: str):
    from app.engine.stato import Carta, OggettoPila

    def controlla(partita, o, fonte) -> bool:
        if isinstance(o, OggettoPila):
            return o.abilita is None and o.innesco is None and colore in o.carta.colori
        return isinstance(o, Carta) and partita.trova_in_campo(o.id) is not None and colore in o.colori
    return controlla


def _chi_controlla(partita, fonte) -> str | None:
    """Chi controlla la carta che bersaglia: chi l'ha in campo (anche rubata con Steal Artifact), altrimenti il
    proprietario, o chi la tiene in mano o l'ha messa in pila."""
    from app.engine.zone import Zona
    if fonte is None:
        return None
    if trovato := partita.trova_in_campo(fonte.id):
        return trovato[0].nome
    if fonte.proprietario:
        return fonte.proprietario
    for g in partita.giocatori:
        if fonte in g[Zona.MANO] or fonte in g[Zona.CAMPO]:
            return g.nome
    return next((o.controllore for o in partita.pila if o.carta is fonte), None)


def _magia_di_colore(colore: str):
    def legale(p, o, f) -> bool:
        from app.engine.stato import OggettoPila
        return isinstance(o, OggettoPila) and o.abilita is None and o.innesco is None and colore in o.carta.colori
    return legale


def _con_passaterra(tipo: str):
    def legale(p, o, f) -> bool:
        return _creatura(o) and p.trova_in_campo(o.id) is not None and o.ha(f"{tipo}walk")
    return legale


def _testo_con_terra(partita, o, fonte) -> bool:
    """Magical Hack: «target spell or permanent». Solo dove c'è qualcosa da cambiare: altrove non farebbe niente."""
    from app.engine.stato import Carta, OggettoPila
    if isinstance(o, OggettoPila):
        return o.abilita is None and o.innesco is None and bool(o.carta.tipi_terra_nel_testo())
    return isinstance(o, Carta) and partita.trova_in_campo(o.id) is not None and bool(o.tipi_terra_nel_testo())


def _tipi(controllore: str | None = None):
    """`controllore`: chi controlla l'abilità, quando si sa (la sua fonte può essere già stata sacrificata)."""
    from app.engine import speciali
    from app.engine.stato import Carta, Giocatore, OggettoPila

    def _controllore(p, f) -> str | None:
        return controllore or _chi_controlla(p, f)

    def in_campo(partita, o) -> bool:
        return isinstance(o, Carta) and partita.trova_in_campo(o.id) is not None

    return {
        "qualsiasi": ("una creatura o un giocatore", lambda p, o, f: isinstance(o, Giocatore) or (in_campo(p, o) and o.is_creatura)),
        "creatura": ("una creatura", lambda p, o, f: in_campo(p, o) and o.is_creatura),
        "creatura_tappata": ("una creatura tappata", lambda p, o, f: in_campo(p, o) and o.is_creatura and o.tappata),
        "creatura_attaccante": ("una creatura attaccante", lambda p, o, f: in_campo(p, o) and o.is_creatura
                                and p.combattimento is not None and o.id in p.combattimento.attaccanti),
        "giocatore": ("un giocatore", lambda p, o, f: isinstance(o, Giocatore)),
        "avversario": ("un avversario", lambda p, o, f: isinstance(o, Giocatore) and o.nome != _controllore(p, f)),
        "creatura_non_nera_non_artefatto": ("una creatura non nera e non artefatto", lambda p, o, f: in_campo(p, o)
                                            and o.is_creatura and "B" not in o.colori and "Artifact" not in o.tipo_attuale),
        "artefatto": ("un artefatto", lambda p, o, f: in_campo(p, o) and "Artifact" in o.tipo_attuale),
        # Steal Artifact: non gli artefatti protetti da Guardian Beast («can't be enchanted»)
        "artefatto_da_incantare": ("un artefatto", lambda p, o, f: in_campo(p, o) and "Artifact" in o.tipo_attuale
                                   and not speciali.indistruttibile(p, p.trova_in_campo(o.id)[0], o)),
        "creatura_non_piu_forte": ("una creatura con forza non superiore alla sua", lambda p, o, f: in_campo(p, o)
                                   and o.is_creatura and f is not None and o.forza_attuale <= f.forza_attuale),
        "creatura_non_artefatto": ("una creatura non artefatto", lambda p, o, f: in_campo(p, o) and o.is_creatura
                                   and "Artifact" not in o.tipo_attuale),
        "artefatto_o_incantesimo": ("un artefatto o un incantesimo", lambda p, o, f: in_campo(p, o)
                                    and ("Artifact" in o.tipo_attuale or "Enchantment" in o.tipo)),
        "terra": ("una terra", lambda p, o, f: in_campo(p, o) and o.is_terra),
        "permanente": ("un permanente", lambda p, o, f: in_campo(p, o)),
        "artefatto_creatura_o_terra": ("un artefatto, una creatura o una terra", lambda p, o, f: in_campo(p, o)
                                       and ("Artifact" in o.tipo_attuale or o.is_creatura or o.is_terra)),
        "assembly_worker": ("una creatura Assembly-Worker", lambda p, o, f: in_campo(p, o) and o.is_creatura
                            and "Assembly-Worker" in o.tipo_attuale),
        "istantaneo_o_stregoneria": ("un istantaneo o una stregoneria in pila", lambda p, o, f: isinstance(o, OggettoPila)
                                     and o.abilita is None and o.innesco is None and not o.carta.is_permanente),  # Fork
        "creatura_bloccante": ("una creatura che blocca", lambda p, o, f: in_campo(p, o) and o.is_creatura
                               and p.combattimento is not None and o.id in p.combattimento.bloccanti()),  # Righteousness
        "djinn_o_efreet": ("un Djinn o un Efreet", lambda p, o, f: in_campo(p, o)
                           and bool({"Djinn", "Efreet"} & set(o.tipo_attuale.split()))),  # King Suleiman
        "creatura_avversaria": ("una creatura dell'avversario", lambda p, o, f: in_campo(p, o) and o.is_creatura
                                and p.trova_in_campo(o.id)[0].nome != _controllore(p, f)),  # Witch Hunter
        "magia": ("una magia in pila", lambda p, o, f: isinstance(o, OggettoPila) and o.abilita is None and o.innesco is None),
        **{f"creatura_con_{t}walk": (f"una creatura con passa-{t}", _con_passaterra(t))
           for t in ("plains", "island", "swamp", "mountain", "forest")},  # Merfolk Assassin
        "creatura_senza_volare": ("una creatura senza volare", lambda p, o, f: in_campo(p, o) and o.is_creatura
                                  and not o.ha("flying")),  # Flood
        "testo_con_terra": ("una magia o un permanente con un tipo di terra base scritto sopra", _testo_con_terra),
        "blu": ("una magia o un permanente blu", _di_colore("U")),
        "rosso": ("una magia o un permanente rosso", _di_colore("R")),
        **{f"magia_{nome}": (f"una magia {it}", _magia_di_colore(c))
           for nome, it, c in (("white", "bianca", "W"), ("blue", "blu", "U"), ("black", "nera", "B"),
                               ("red", "rossa", "R"), ("green", "verde", "G"))},
        "creatura_tuo_cimitero": ("una carta creatura nel tuo cimitero", lambda p, o, f: isinstance(o, Carta)
                                  and o.is_creatura and (g := p.proprietario_cimitero(o)) is not None
                                  and g.nome == _controllore(p, f)),
        "creatura_in_un_cimitero": ("una carta creatura in un cimitero", lambda p, o, f: isinstance(o, Carta)
                                    and "Creature" in o.tipo and p.proprietario_cimitero(o) is not None),
        "creatura_leggendaria": ("una creatura leggendaria", lambda p, o, f: in_campo(p, o) and o.is_creatura
                                 and "Legend" in o.tipo_attuale),
        "carta_tuo_cimitero": ("una carta nel tuo cimitero", lambda p, o, f: isinstance(o, Carta)
                               and (g := p.proprietario_cimitero(o)) is not None and g.nome == _controllore(p, f)),
    }


def nome_tipo(tipo: str) -> str:
    return _tipi()[tipo][0]


def bersaglio_legale(partita, tipo: str | None, rif: str, fonte=None, controllore: str | None = None) -> bool:
    """fonte: la carta che bersaglia; una creatura con protezione dal suo colore non è un bersaglio legale."""
    from app.engine.stato import Carta
    oggetto = partita.risolvi_bersaglio(rif)
    if oggetto is None or tipo is None or tipo not in _tipi():
        return False
    if isinstance(oggetto, Carta) and partita.trova_in_campo(oggetto.id) and oggetto.protetta_da(fonte):
        return False
    return bool(_tipi(controllore)[tipo][1](partita, oggetto, fonte))
