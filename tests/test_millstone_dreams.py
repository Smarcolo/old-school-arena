"""Carte del mazzo Millstone Dreams (Mr. Pox, TCDecks): Millstone, Recall, Field of Dreams, Sylvan Library,
Fellwar Stone, Chaos Orb, Mirror Universe; e la lista incollata da TCDecks."""
import pytest

from app.cards import mazzi
from app.engine import azioni
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import AzioneIllegale, fonti_di_mana
from app.engine.zone import Zona

MULTI = "Land — Plains Island Swamp Mountain Forest"
TESTI = {
    "Millstone": ("Artifact", "{2}", "{2}, {T}: Target player mills two cards."),
    "Mirror Universe": ("Artifact", "{6}", "{T}, Sacrifice Mirror Universe: Exchange life totals with target opponent. "
                                           "Activate only during your upkeep."),
    "Chaos Orb": ("Artifact", "{2}", "{1}, {T}: If Chaos Orb is on the battlefield, flip Chaos Orb onto the battlefield "
                                     "from a height of at least one foot. Destroy each nontoken permanent touched by Chaos "
                                     "Orb. Then destroy Chaos Orb."),
    "Fellwar Stone": ("Artifact", "{2}", "{T}: Add one mana of any color that a land an opponent controls could produce."),
    "Recall": ("Sorcery", "{X}{X}{U}", "Discard X cards, then return a card from your graveyard to your hand for each "
                                       "card discarded this way. Exile Recall."),
    "Sylvan Library": ("Enchantment", "{1}{G}", "At the beginning of your draw step, you may draw two additional cards. If "
                       "you do, choose two cards in your hand drawn this turn. For each of those cards, pay 4 life or put "
                       "the card on top of your library."),
    "Field of Dreams": ("World Enchantment", "{W}{U}", "Players play with the top card of their libraries revealed."),
}


def carta(nome):
    tipo, costo, testo = TESTI[nome]
    return Carta(nome, tipo, costo, None, None, testo)


@pytest.fixture
def p():
    partita = nuova_partita({"A": [Carta(f"A{i}", "Instant", "{U}") for i in range(30)],
                             "B": [Carta(f"B{i}", "Instant", "{U}") for i in range(30)]}, seed=4)
    partita.turno = 3
    partita.fase = Fase.PRINCIPALE_1
    for g in partita.giocatori:
        g[Zona.CAMPO].extend(Carta("Terra", MULTI) for _ in range(8))
    return partita


def in_campo(p, chi, c):
    c.proprietario, c.entrata_nel_turno = chi, 1
    p.giocatore(chi)[Zona.CAMPO].append(c)
    return c


def risolvi(p):
    while p.pila and not p.scelta:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def test_lista_copiata_da_tcdecks():
    testo = ("Mr. Pox playing Millstone Dreams\tPosition: 2\nDeck Name: Millstone Dreams\tSideboard\nInstants [5]\n"
             "4 Counterspell\n1 Ancestral Recall\nLand [2]\n2 Tundra\n4 Serra Angel\n3 Blue Elemental Blast\n")
    mazzo, side, errori = mazzi.analizza_testo(testo)
    assert mazzo == {"Counterspell": 4, "Ancestral Recall": 1, "Tundra": 2}
    assert side == {"Serra Angel": 4, "Blue Elemental Blast": 3} and errori == []


def test_millstone(p):
    ms = in_campo(p, "A", carta("Millstone"))
    prima = len(p.giocatore("B")[Zona.GRIMORIO])
    azioni.attiva(p, "A", ms, analizza_abilita(ms)[0], ["giocatore:B"])
    risolvi(p)
    assert len(p.giocatore("B")[Zona.GRIMORIO]) == prima - 2 and len(p.giocatore("B")[Zona.CIMITERO]) == 2


def test_mirror_universe_solo_nel_mantenimento(p):
    mu = in_campo(p, "A", carta("Mirror Universe"))
    p.giocatore("A").vita, p.giocatore("B").vita = 3, 18
    ab = analizza_abilita(mu)[0]
    with pytest.raises(AzioneIllegale, match="mantenimento"):
        azioni.attiva(p, "A", mu, ab, ["giocatore:B"])
    p.fase = Fase.MANTENIMENTO
    with pytest.raises(AzioneIllegale):
        azioni.attiva(p, "A", mu, ab, ["giocatore:A"])  # solo un avversario
    azioni.attiva(p, "A", mu, ab, ["giocatore:B"])
    risolvi(p)
    assert (p.giocatore("A").vita, p.giocatore("B").vita) == (18, 3) and mu in p.giocatore("A")[Zona.CIMITERO]


def test_chaos_orb(p):
    orb = in_campo(p, "A", carta("Chaos Orb"))
    drago = in_campo(p, "B", Carta("Drago", "Creature — Dragon", "{4}{R}{R}", 5, 5))
    azioni.attiva(p, "A", orb, analizza_abilita(orb)[0], [f"carta:{drago.id}"])
    risolvi(p)
    assert drago in p.giocatore("B")[Zona.CIMITERO] and orb in p.giocatore("A")[Zona.CIMITERO]
    # il tavolo anima il volo dell'Orb: la vista dice quale Orb è caduto su quale carta
    from app.api.main import vista
    (lancio,) = vista(p)["chaos_orb"]
    assert lancio["orb"] == orb.id and lancio["colpito"] == drago.id and lancio["chiave"]


def test_fellwar_stone_prende_i_colori_delle_terre_avversarie(p):
    for g in p.giocatori:
        g[Zona.CAMPO].clear()
    in_campo(p, "B", Carta("Mountain", "Basic Land — Mountain"))
    in_campo(p, "B", Carta("Tropical Island", "Land — Forest Island"))
    pietra = in_campo(p, "A", carta("Fellwar Stone"))
    (fonte,) = fonti_di_mana(p, "A")
    assert sorted(fonte.colori) == ["G", "R", "U"]
    azioni.tappa(p, "A", pietra, "U")
    assert p.giocatore("A").riserva["U"] == 1


def test_recall_con_scelte(p):
    p.scelte_manuali = {"A"}
    a = p.giocatore("A")
    walk = Carta("Time Walk", "Sorcery", "{1}{U}")
    a[Zona.CIMITERO].append(walk)
    a[Zona.MANO][:] = [Carta("Inutile1", "Instant", "{U}"), Carta("Inutile2", "Instant", "{U}"), Carta("Tieni", "Instant", "{U}")]
    rec = carta("Recall")
    a[Zona.MANO].append(rec)
    azioni.lancia(p, "A", rec, [], x=1)
    risolvi(p)
    assert p.scelta and "scartare" in p.scelta.testo
    inutile = a[Zona.MANO][0]
    azioni.rispondi_scegli(p, "A", inutile.id)
    assert p.scelta and "riprendere" in p.scelta.testo
    azioni.rispondi_scegli(p, "A", walk.id)
    assert walk in a[Zona.MANO] and inutile in a[Zona.CIMITERO] and rec in a[Zona.RIMOSSE] and p.scelta is None


def test_sylvan_library(p):
    p.scelte_manuali = {"A"}
    a = p.giocatore("A")
    in_campo(p, "A", carta("Sylvan Library"))
    p.fase, p.turno = Fase.FINALE, 4
    p.attivo = p.priorita = 1  # fine turno di B: il prossimo è di A
    while not p.scelta:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    pescate = [c for c in a[Zona.MANO] if c.pescata_nel_turno == p.turno]
    assert len(pescate) == 3  # la pescata normale più le due di Sylvan Library
    azioni.rispondi_scegli(p, "A", f"in_cima:{pescate[0].id}")
    assert p.scelta and f"in_cima:{pescate[0].id}" not in p.scelta.dati["carte"]
    vita = a.vita
    azioni.rispondi_scegli(p, "A", f"tieni_pagando:{pescate[1].id}")
    assert p.scelta is None and a.vita == vita - 4
    assert a[Zona.GRIMORIO][-1] is pescate[0] and pescate[1] in a[Zona.MANO]


def test_sylvan_library_ai_rimette_due_carte(p):
    b = p.giocatore("B")
    in_campo(p, "B", carta("Sylvan Library"))
    mano_prima = len(b[Zona.MANO])
    p.fase = Fase.FINALE
    while not (p.giocatore_attivo.nome == "B" and p.fase == Fase.PRINCIPALE_1):
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert len(b[Zona.MANO]) == mano_prima + 1  # pesca 3, ne rimette 2


def test_un_solo_incantesimo_del_mondo(p):
    f1 = in_campo(p, "A", carta("Field of Dreams"))
    f2 = carta("Field of Dreams")
    p.giocatore("B")[Zona.MANO].append(f2)
    p.attivo = p.priorita = 1
    azioni.lancia(p, "B", f2)
    risolvi(p)
    assert f1 in p.giocatore("A")[Zona.CIMITERO] and f2 in p.giocatore("B")[Zona.CAMPO]


def test_field_of_dreams_mostra_la_cima_di_entrambi_i_grimori(p):
    from app.api.main import vista
    p.giocatori[0].nome, p.giocatori[1].nome = "Tu", "Avversaria"
    in_campo(p, "Tu", carta("Field of Dreams"))
    v = vista(p)
    assert [g["cima"] for g in v["giocatori"]] == [p.giocatori[0][Zona.GRIMORIO][-1].nome, p.giocatori[1][Zona.GRIMORIO][-1].nome]


def test_ai_risponde_all_orb_con_il_suo_orb(p):
    """Un giocatore esperto distrugge l'Orb avversario in risposta: così quello non cade su niente."""
    from app.ai import avversaria
    orb_a = in_campo(p, "A", carta("Chaos Orb"))
    orb_b = in_campo(p, "B", carta("Chaos Orb"))
    spettro = in_campo(p, "B", Carta("Hypnotic Specter", "Creature — Specter", "{1}{B}{B}", 2, 2,
                                    "Flying\nWhenever Hypnotic Specter deals damage to an opponent, that player discards a card at random."))
    p.attivo = p.priorita = p.giocatori.index(p.giocatore("A"))
    azioni.attiva(p, "A", orb_a, analizza_abilita(orb_a)[0], [f"carta:{spettro.id}"])
    azioni.passa_priorita(p, "A")
    avversaria.agisci(p, "B")
    assert p.pila[-1].carta is orb_b and p.pila[-1].bersagli == [f"carta:{orb_a.id}"]
    risolvi(p)
    assert spettro in p.giocatore("B")[Zona.CAMPO]  # l'Orb di A è stato distrutto prima: non è caduto
    assert orb_a in p.giocatore("A")[Zona.CIMITERO] and orb_b in p.giocatore("B")[Zona.CIMITERO]


def test_ai_lancia_l_orb_sulla_sylvan_library(p):
    from app.ai import avversaria
    orb = in_campo(p, "B", carta("Chaos Orb"))
    libreria = in_campo(p, "A", carta("Sylvan Library"))
    p.attivo = p.priorita = p.giocatori.index(p.giocatore("B"))
    p.giocatore("B").terre_giocate_nel_turno = 1
    avversaria.agisci(p, "B")
    assert p.pila and p.pila[-1].carta is orb and p.pila[-1].bersagli == [f"carta:{libreria.id}"]


def test_millstone_con_field_of_dreams_come_conceding_dreams(p):
    """Field of Dreams in campo: macina l'avversario solo se la sua prossima carta gli serve, altrimenti la lascia
    in cima; se la propria cima non serve (una terra con già 8 terre in campo) macina sé stessa."""
    from app.ai.politiche import bersaglio_millstone
    assert bersaglio_millstone(p, "B") == "A"  # senza Field of Dreams: sempre l'avversario
    in_campo(p, "B", carta("Field of Dreams"))
    a, b = p.giocatore("A"), p.giocatore("B")
    a[Zona.GRIMORIO].append(Carta("Lightning Bolt", "Instant", "{R}"))
    assert bersaglio_millstone(p, "B") == "A"  # un Bolt in cima: via
    a[Zona.GRIMORIO].append(Carta("Mountain", "Basic Land — Mountain"))  # con 8 terre in campo una terra non gli serve
    b[Zona.GRIMORIO].append(Carta("Island", "Basic Land — Island"))
    assert bersaglio_millstone(p, "B") == "B"  # la lascia lì e si toglie la propria terra inutile
    b[Zona.GRIMORIO].append(Carta("Ancestral Recall", "Instant", "{U}"))
    assert bersaglio_millstone(p, "B") is None  # la propria cima è buona: Millstone resta ferma


def test_field_of_dreams_contro_chi_e_rimasto_senza_mana(p):
    """La partita di Marco: Strip Mine e Disenchant hanno tolto all'avversario tutte le terre, i Mox e la Factory.
    Ora la strategia si capovolge: si macinano le terre (e le fonti di mana) e gli si lasciano in cima le magie,
    che non può lanciare."""
    from app.ai.politiche import bersaglio_millstone
    in_campo(p, "B", carta("Field of Dreams"))
    a, b = p.giocatore("A"), p.giocatore("B")
    a[Zona.CAMPO][:] = [Carta("Orso", "Creature — Bear", "{1}{G}", 2, 2)]  # niente terre né Mox
    b[Zona.GRIMORIO].append(Carta("Ancestral Recall", "Instant", "{U}"))  # la propria cima è buona
    a[Zona.GRIMORIO].append(Carta("Serra Angel", "Creature — Angel", "{3}{W}{W}", 4, 4))
    assert bersaglio_millstone(p, "B") is None  # l'Angelo non lo può evocare: resta lì
    a[Zona.GRIMORIO].append(Carta("Mountain", "Basic Land — Mountain"))
    assert bersaglio_millstone(p, "B") == "A"  # la terra lo farebbe ripartire: via
    a[Zona.GRIMORIO][-1] = Carta("Mox Ruby", "Artifact", "{0}", testo="{T}: Add {R}.")
    assert bersaglio_millstone(p, "B") == "A"  # anche un Mox


def test_mossa_disperata_millstone_su_di_se_dopo_sylvan(p):
    """Creatura avversaria che fa male, niente risposte in mano, due carte inutili rimesse in cima con Sylvan
    Library: Millstone sul proprio grimorio per pescare una carta nuova (magari Swords to Plowshares)."""
    from app.ai.politiche import bersaglio_millstone
    b = p.giocatore("B")
    in_campo(p, "A", Carta("Juzám Djinn", "Creature — Djinn", "{2}{B}{B}", 5, 5))
    b[Zona.MANO][:] = [Carta("Island", "Basic Land — Island")]
    inutili = [Carta("Island", "Basic Land — Island"), Carta("Plains", "Basic Land — Plains")]
    for c in inutili:
        b[Zona.MANO].append(c)
        azioni._applica_scelta(p, "B", "in_cima", c, "Sylvan Library")
    assert bersaglio_millstone(p, "B") == "B"
    b[Zona.MANO].append(Carta("Swords to Plowshares", "Instant", "{W}"))
    assert bersaglio_millstone(p, "B") == "A"  # ha già la risposta in mano: niente mossa disperata


def test_armageddon_scrive_la_spazzata_per_il_tavolo(p):
    from app.api.main import vista
    from app.engine import carte_implementate
    from app.engine.stato import OggettoPila
    terre = [c for g in p.giocatori for c in g[Zona.CAMPO] if c.is_terra]
    carte_implementate.armageddon(p, OggettoPila(Carta("Armageddon", "Sorcery", "{3}{W}"), "A"))
    assert not any(c.is_terra for g in p.giocatori for c in g[Zona.CAMPO])
    (spazzata,) = vista(p)["spazzate"]
    assert spazzata["carta"] == "Armageddon" and sorted(spazzata["colpite"]) == sorted(c.id for c in terre)
