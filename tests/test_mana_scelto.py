"""Il mana lo sceglie il giocatore (2026-11-28, Marco: «dal Black Lotus o dagli altri cast voglio selezionare io il
mana... spesso mi tappa la Library che vorrei usare per pescare, quando ho comunque libero il mana»)."""
import pytest

from app.commands.esegui import esegui, proposta_pagamento
from app.commands.parser import analizza
from app.engine import azioni
from app.engine.mana import analizza_costo, mana_prodotto, piano_pagamento
from app.engine.stato import Carta, nuova_partita
from app.engine.validazione import AzioneIllegale
from app.engine.zone import Zona

LIBRARY = lambda: Carta("Library of Alexandria", "Land", testo="{T}: Add {C}.\n{T}: Draw a card. Activate only if "
                        "you have exactly seven cards in your hand.")
STRIP = lambda: Carta("Strip Mine", "Land", testo="{T}: Add {C}.\n{T}, Sacrifice Strip Mine: Destroy target land.")
FACTORY = lambda: Carta("Mishra's Factory", "Land", testo="{T}: Add {C}.\n{1}: Mishra's Factory becomes a 2/2 "
                        "Assembly-Worker artifact creature until end of turn. It's still a land.\n{T}: Target "
                        "Assembly-Worker creature gets +1/+1 until end of turn.")
ISLAND = lambda: Carta("Island", "Basic Land — Island")
PLAINS = lambda: Carta("Plains", "Basic Land — Plains")
TUNDRA = lambda: Carta("Tundra", "Land — Plains Island", testo="({T}: Add {W} or {U}.)")
LOTUS = lambda: Carta("Black Lotus", "Artifact", "{0}", testo="{T}, Sacrifice Black Lotus: Add three mana of any "
                      "one color.")
SOL_RING = lambda: Carta("Sol Ring", "Artifact", "{1}", testo="{T}: Add {C}{C}.")
SERRA = lambda: Carta("Serra Angel", "Creature — Angel", "{3}{W}{W}", 4, 4, "Flying\nVigilance")
VUOTA = dict.fromkeys("WUBRGC", 0)


@pytest.fixture
def p():
    partita = nuova_partita({"A": [ISLAND() for _ in range(20)], "B": [ISLAND() for _ in range(20)]}, seed=7)
    partita.giocatore("A")[Zona.MANO].clear()
    return partita


def test_library_e_strip_mine_per_ultime():
    """Con un'Island libera, il generico non tappa Library of Alexandria né Strip Mine (il loro {T} serve ad altro);
    Mishra's Factory resta tra le prime incolori (pagare con lei lascia libere le terre colorate)."""
    for speciale in (LIBRARY(), STRIP()):
        isola = ISLAND()
        piano = piano_pagamento(VUOTA, [mana_prodotto(speciale), mana_prodotto(isola)], analizza_costo("{1}"))
        assert [f.carta for f, _ in piano] == [isola]
        assert mana_prodotto(speciale).altri_usi
    factory, isola = FACTORY(), ISLAND()
    assert not mana_prodotto(factory).altri_usi
    piano = piano_pagamento(VUOTA, [mana_prodotto(isola), mana_prodotto(factory)], analizza_costo("{1}"))
    assert [f.carta for f, _ in piano] == [factory]
    # se non c'è altro, Library paga
    library = LIBRARY()
    assert [f.carta for f, _ in piano_pagamento(VUOTA, [mana_prodotto(library)], analizza_costo("{1}"))] == [library]


def test_library_resta_stappata_lanciando(p):
    a = p.giocatore("A")
    library, isole = LIBRARY(), [ISLAND(), ISLAND()]
    a[Zona.CAMPO].extend([library, *isole])
    orso = Carta("Phantom Monster", "Creature — Illusion", "{1}{U}", 2, 2, "")
    a[Zona.MANO].append(orso)
    azioni.lancia(p, "A", orso)
    assert not library.tappata and all(c.tappata for c in isole)


def test_comando_pagando_usa_le_fonti_scelte(p):
    a = p.giocatore("A")
    isola, sol, library = ISLAND(), SOL_RING(), LIBRARY()
    a[Zona.CAMPO].extend([isola, sol, library])
    mostro = Carta("Phantom Monster", "Creature — Illusion", "{1}{U}", 2, 2, "")
    a[Zona.MANO].append(mostro)
    # da solo il gioco userebbe Sol Ring per il generico: io voglio Library e tenere Sol Ring
    messaggio = esegui(p, "A", analizza(f"gioca Phantom Monster pagando {isola.id}:u, {library.id}"))
    assert "lanciato" in messaggio
    assert isola.tappata and library.tappata and not sol.tappata
    assert p.pila[-1].carta is mostro


def test_lotus_del_colore_scelto_e_il_resto_in_riserva(p):
    """Black Lotus per {W}{W}{W} e Serra Angel ({3}{W}{W}) pagata con Lotus + Sol Ring: avanza nulla di bianco
    sprecato; con Lotus rosso il bianco manca e niente si tappa."""
    a = p.giocatore("A")
    lotus, sol, plains = LOTUS(), SOL_RING(), PLAINS()
    a[Zona.CAMPO].extend([lotus, sol, plains])
    a[Zona.MANO].append(SERRA())
    risposta = esegui(p, "A", analizza(f"gioca serra angel pagando {lotus.id}:r, {sol.id}"))
    assert "non paghi" in risposta
    assert not lotus.tappata and not sol.tappata and lotus in a[Zona.CAMPO]
    esegui(p, "A", analizza(f"gioca serra angel pagando {lotus.id}:w, {sol.id}"))
    assert p.pila and p.pila[-1].carta.nome == "Serra Angel"
    assert lotus not in a[Zona.CAMPO] and sol.tappata and not plains.tappata
    assert sum(a.riserva.values()) == 0


def test_mana_avanzato_resta_in_riserva(p):
    a = p.giocatore("A")
    lotus = LOTUS()
    a[Zona.CAMPO].append(lotus)
    a[Zona.MANO].append(Carta("Phantom Monster", "Creature — Illusion", "{1}{U}", 2, 2, ""))
    esegui(p, "A", analizza(f"gioca phantom monster pagando {lotus.id}:blu"))
    assert a.riserva["U"] == 1


def test_fonti_scelte_non_valide(p):
    a = p.giocatore("A")
    isola, tundra = ISLAND(), TUNDRA()
    a[Zona.CAMPO].extend([isola, tundra])
    mostro = Carta("Phantom Monster", "Creature — Illusion", "{1}{U}", 2, 2, "")
    a[Zona.MANO].append(mostro)
    with pytest.raises(AzioneIllegale, match="non produce"):
        azioni.lancia(p, "A", mostro, fonti=[(isola, "W"), (tundra, "U")])
    with pytest.raises(AzioneIllegale, match="non paghi"):
        azioni.lancia(p, "A", mostro, fonti=[(tundra, "U")])
    isola.tappata = True
    a[Zona.CAMPO].append(ISLAND())  # il mana in tutto basta: è la fonte scelta che non va
    with pytest.raises(AzioneIllegale, match="già tappata"):
        azioni.lancia(p, "A", mostro, fonti=[(isola, "U"), (tundra, "U")])
    assert not tundra.tappata and mostro in a[Zona.MANO]


def test_abilita_pagata_col_mana_scelto(p):
    """Mishra's Factory si anima pagando {1} con Library (scelta mia) invece che con l'Island."""
    a = p.giocatore("A")
    factory, isola, library = FACTORY(), ISLAND(), LIBRARY()
    a[Zona.CAMPO].extend([factory, isola, library])
    esegui(p, "A", analizza(f"attiva {factory.id} 1 pagando {library.id}"))
    assert library.tappata and not isola.tappata and not factory.tappata
    assert p.pila[-1].abilita is not None


def test_proposta_per_il_tavolo(p):
    a = p.giocatore("A")
    library, isola, tundra = LIBRARY(), ISLAND(), TUNDRA()
    a[Zona.CAMPO].extend([library, isola, tundra])
    a[Zona.MANO].append(Carta("Phantom Monster", "Creature — Illusion", "{1}{U}", 2, 2, ""))
    proposta = proposta_pagamento(p, "A", "gioca Phantom Monster")
    assert proposta["costo_testo"] == "{1}{U}" and proposta["scelta"]
    assert {f["id"] for f in proposta["fonti"]} == {library.id, isola.id, tundra.id}
    assert library.id not in {i for i, _ in proposta["piano"]}
    assert next(f for f in proposta["fonti"] if f["id"] == library.id)["altri_usi"]
    # con il mana scelto il comando non chiede più niente
    assert proposta_pagamento(p, "A", f"gioca Phantom Monster pagando {isola.id}") is None


def test_niente_da_scegliere_con_fonti_uguali(p):
    a = p.giocatore("A")
    a[Zona.CAMPO].extend([ISLAND(), ISLAND(), ISLAND()])
    a[Zona.MANO].append(Carta("Phantom Monster", "Creature — Illusion", "{1}{U}", 2, 2, ""))
    assert proposta_pagamento(p, "A", "gioca Phantom Monster")["scelta"] is False
    a[Zona.MANO].append(ISLAND())
    assert proposta_pagamento(p, "A", "gioca island") is None  # le terre non costano mana


def test_parser_pagando():
    cmd = analizza("gioca Fireball x=3 su avversaria pagando ab12:r, cd34, black lotus:rosso")
    assert (cmd.argomento, cmd.x, cmd.bersaglio) == ("fireball", 3, "avversaria")
    assert cmd.pagando == "ab12:r, cd34, black lotus:rosso"
    assert analizza("attiva ab12 1 su orso pagando cd34").pagando == "cd34"


# --- Black Lotus per due magie (2026-11-28, Marco: «quando gioco il Lotus per 3 mana blu voglio usarli per 2 magie
# distinte, non farli assorbire tutti dalla prima») ---
SORCERER = lambda: Carta("Prodigal Sorcerer", "Creature — Human Wizard", "{2}{U}", 1, 1,
                         "{T}: Prodigal Sorcerer deals 1 damage to any target.")
ANCESTRAL = lambda: Carta("Ancestral Recall", "Instant", "{U}", None, None, "Target player draws three cards.")


def test_lotus_lascia_i_blu_per_la_magia_dopo(p):
    """Prodigal Sorcerer con Black Lotus e due Plains, Ancestral Recall in mano: il Lotus dà {U}{U}{U}, il blu del
    Sorcerer viene dal Lotus, il generico dalle Plains, e {U}{U} restano per Ancestral."""
    a = p.giocatore("A")
    lotus, plains = LOTUS(), [PLAINS(), PLAINS()]
    a[Zona.CAMPO].extend([lotus, *plains])
    a[Zona.MANO].extend([SORCERER(), ANCESTRAL()])
    azioni.lancia(p, "A", a[Zona.MANO][0])
    assert all(c.tappata for c in plains) and a.riserva["U"] == 2
    assert a.riserva.get("W", 0) == 0


def test_senza_altre_magie_blu_il_lotus_paga_tutto(p):
    """Se in mano non c'è altro di blu, i {U} in più non servono: paga tutto il Lotus e le Plains restano libere."""
    a = p.giocatore("A")
    lotus, plains = LOTUS(), [PLAINS(), PLAINS()]
    a[Zona.CAMPO].extend([lotus, *plains])
    a[Zona.MANO].append(SORCERER())
    azioni.lancia(p, "A", a[Zona.MANO][0])
    assert not any(c.tappata for c in plains) and sum(a.riserva.values()) == 0


def test_riserva_tenuta_scegliendo_le_plains(p):
    """Lotus già tappato per {U}{U}{U}, nessuna magia blu in mano: scegliendo le due Plains il Sorcerer paga
    il generico con loro e un solo blu dalla riserva, gli altri due restano."""
    a = p.giocatore("A")
    plains = [PLAINS(), PLAINS()]
    lotus = LOTUS()
    a[Zona.CAMPO].extend([lotus, *plains])
    a[Zona.MANO].append(SORCERER())
    azioni.tappa(p, "A", lotus, "U")
    proposta = proposta_pagamento(p, "A", "gioca prodigal sorcerer")
    assert proposta["scelta"] and proposta["riserva"] == {"U": 3}  # si apre il riquadro anche con la riserva
    esegui(p, "A", analizza(f"gioca prodigal sorcerer pagando {plains[0].id}, {plains[1].id}"))
    assert p.pila[-1].carta.nome == "Prodigal Sorcerer"
    assert all(c.tappata for c in plains) and a.riserva["U"] == 2 and a.riserva.get("W", 0) == 0


def test_pagando_solo_la_riserva(p):
    a = p.giocatore("A")
    lotus, isola = LOTUS(), ISLAND()
    a[Zona.CAMPO].extend([lotus, isola])
    a[Zona.MANO].append(ANCESTRAL())
    azioni.tappa(p, "A", lotus, "U")
    esegui(p, "A", analizza("gioca ancestral recall su me pagando riserva"))
    assert p.pila[-1].carta.nome == "Ancestral Recall" and not isola.tappata and a.riserva["U"] == 2
