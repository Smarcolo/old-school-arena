"""Mazzo «Acqua Alta» (2026-12-28): Dandân, Pirate Ship, Lord of Atlantis, Merfolk Assassin, Phantasmal Terrain,
Magical Hack, War Barge, Fishliver Oil, Energy Flux, Flood, Acid Rain. Testi di Scryfall passati da `testo_classico`."""
import pickle

import pytest

from app import simulazione
from app.ai import avversaria
from app.api.main import UMANO, vista
from app.cards import database, mazzi
from app.cards.database import testo_classico as _classico
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni, combattimento, mana
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

AI = "Avversaria"
SCRYFALL = {
    "Dandân": ("Creature — Fish", "{U}{U}", 4, 1, "This creature can't attack unless defending player controls an Island.\nWhen you control no Islands, sacrifice this creature."),
    "Pirate Ship": ("Creature — Human Pirate", "{4}{U}", 4, 3, "This creature can't attack unless defending player controls an Island.\n{T}: This creature deals 1 damage to any target.\nWhen you control no Islands, sacrifice this creature."),
    "Lord of Atlantis": ("Creature — Merfolk", "{U}{U}", 2, 2, "Other Merfolk get +1/+1 and have islandwalk. (They can't be blocked as long as defending player controls an Island.)"),
    "Merfolk of the Pearl Trident": ("Creature — Merfolk", "{U}", 1, 1, ""),
    "Merfolk Assassin": ("Creature — Merfolk Assassin", "{U}{U}", 1, 2, "{T}: Destroy target creature with islandwalk."),
    "Phantasmal Terrain": ("Enchantment — Aura", "{U}{U}", None, None, "Enchant land\nAs this Aura enters, choose a basic land type.\nEnchanted land is the chosen type."),
    "Evil Presence": ("Enchantment — Aura", "{B}", None, None, "Enchant land\nEnchanted land is a Swamp."),
    "Magical Hack": ("Instant", "{U}", None, None, "Change the text of target spell or permanent by replacing all instances of one basic land type with another. (For example, you may change \"swampwalk\" to \"plainswalk.\" This effect lasts indefinitely.)"),
    "War Barge": ("Artifact", "{4}", None, None, "{3}: Target creature gains islandwalk until end of turn. When this artifact leaves the battlefield this turn, destroy that creature. A creature destroyed this way can't be regenerated. (A creature with islandwalk can't be blocked as long as defending player controls an Island.)"),
    "Fishliver Oil": ("Enchantment — Aura", "{1}{U}", None, None, "Enchant creature (Target a creature as you cast this. This card enters attached to that creature.)\nEnchanted creature has islandwalk. (It can't be blocked as long as defending player controls an Island.)"),
    "Energy Flux": ("Enchantment", "{2}{U}", None, None, "All artifacts have \"At the beginning of your upkeep, sacrifice this artifact unless you pay {2}.\""),
    "Flood": ("Enchantment", "{U}", None, None, "{U}{U}: Tap target creature without flying."),
    "Acid Rain": ("Sorcery", "{3}{U}", None, None, "Destroy all Forests."),
    "Tsunami": ("Sorcery", "{3}{G}", None, None, "Destroy all Islands."),
    "Island": ("Basic Land — Island", "", None, None, "({T}: Add {U}.)"),
    "Plains": ("Basic Land — Plains", "", None, None, "({T}: Add {W}.)"),
    "Forest": ("Basic Land — Forest", "", None, None, "({T}: Add {G}.)"),
    "Tundra": ("Land — Plains Island", "", None, None, "({T}: Add {W} or {U}.)"),
    "Library of Alexandria": ("Land", "", None, None, "{T}: Add {C}.\n{T}: Draw a card. Activate only if you have exactly seven cards in your hand."),
    "Sol Ring": ("Artifact", "{1}", None, None, "{T}: Add {C}{C}."),
    "Disenchant": ("Instant", "{1}{W}", None, None, "Destroy target artifact or enchantment."),
    "Counterspell": ("Instant", "{U}{U}", None, None, "Counter target spell."),
    "Grizzly Bears": ("Creature — Bear", "{1}{G}", 2, 2, ""),
    "Serra Angel": ("Creature — Angel", "{3}{W}{W}", 4, 4, "Flying, vigilance"),
    "Terra di prova": ("Land", "", None, None, "{T}: Add one mana of any color."),
}
MAZZO = {"Dandân": 4, "Lord of Atlantis": 4, "Merfolk of the Pearl Trident": 4, "Merfolk Assassin": 4,
         "Old Man of the Sea": 2, "Pirate Ship": 1, "Phantasmal Terrain": 4, "Magical Hack": 2, "War Barge": 2,
         "Fishliver Oil": 1, "Psionic Blast": 3, "Counterspell": 2, "Chaos Orb": 1, "Ancestral Recall": 1,
         "Time Walk": 1, "Timetwister": 1, "Black Lotus": 1, "Mox Sapphire": 1, "Sol Ring": 1, "Island": 16,
         "Mishra's Factory": 2, "Library of Alexandria": 1, "Strip Mine": 1}
SIDE = {"Blue Elemental Blast": 4, "Control Magic": 3, "Energy Flux": 2, "Flood": 2, "Acid Rain": 2, "Magical Hack": 1,
        "Psionic Blast": 1}


def carta(nome):
    tipo, costo, f, c, testo = SCRYFALL[nome]
    x = Carta(nome, tipo, costo, f, c, _classico(nome, testo))
    x.entrata_nel_turno = 0
    return x


def in_campo(g, nome):
    c = carta(nome)
    c.proprietario = g.nome
    g[Zona.CAMPO].append(c)
    return c


def in_mano(g, nome):
    c = carta(nome)
    c.proprietario = g.nome
    g[Zona.MANO].append(c)
    return c


def tavolo(attivo=0, prova=6):
    def grimorio():
        return [carta("Sol Ring") for _ in range(20)]
    p = nuova_partita({UMANO: grimorio(), AI: grimorio()}, seed=5)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, attivo, attivo
    for g in p.giocatori:
        g[Zona.MANO].clear()
        for _ in range(prova):
            in_campo(g, "Terra di prova")
    return p, p.giocatore(UMANO), p.giocatore(AI)


def fai(p, testo, chi=UMANO):
    return esegui(p, chi, analizza(testo))


def risolvi(p):
    while p.pila and not p.scelta:
        azioni.risolvi_pila(p)


def lancia(p, g, nome, *bersagli, scelgo=None):
    c = in_mano(g, nome)
    p.priorita = p.giocatori.index(g)
    azioni.lancia(p, g.nome, c, [b if ":" in b else f"carta:{b}" for b in bersagli])
    risolvi(p)
    if scelgo:
        fai(p, f"scelgo {scelgo}", g.nome)
    return c


def test_dandan_attacca_solo_chi_ha_un_isola():
    p, io, lei = tavolo()
    in_campo(io, "Island")
    dandan = in_campo(io, "Dandân")
    assert "Island" in combattimento.puo_attaccare(p, UMANO, dandan)
    in_campo(lei, "Tundra")
    assert combattimento.puo_attaccare(p, UMANO, dandan) is None


def test_dandan_senza_isole_si_sacrifica_una_volta_sola():
    p, io, lei = tavolo()
    isola, dandan = in_campo(io, "Island"), in_campo(io, "Dandân")
    azioni.azioni_di_stato(p)
    assert not p.pila
    azioni.distruggi(p, isola)
    azioni.azioni_di_stato(p)
    azioni.azioni_di_stato(p)
    assert len(p.pila) == 1
    in_campo(io, "Island")  # troppo tardi: l'innesco è già in pila
    risolvi(p)
    assert dandan in io[Zona.CIMITERO]


def test_lord_of_atlantis():
    p, io, lei = tavolo()
    lord, tritone, orso = in_campo(io, "Lord of Atlantis"), in_campo(io, "Merfolk of the Pearl Trident"), in_campo(lei, "Grizzly Bears")
    azioni.azioni_di_stato(p)
    assert (lord.forza_attuale, tritone.forza_attuale, tritone.costituzione_attuale) == (2, 2, 2)
    assert tritone.ha("islandwalk") and not lord.ha("islandwalk") and not orso.ha("islandwalk")
    assert combattimento.puo_bloccare_contro(p, AI, orso, tritone) is None
    in_campo(lei, "Island")
    assert combattimento.puo_bloccare_contro(p, AI, orso, tritone)
    azioni.distruggi(p, lord)
    azioni.azioni_di_stato(p)
    assert tritone.forza_attuale == 1 and not tritone.ha("islandwalk")


def test_phantasmal_terrain_scelta_dell_umano_e_dal_tavolo():
    p, io, lei = tavolo()
    library = in_campo(lei, "Library of Alexandria")
    in_campo(io, "Island"), in_campo(io, "Dandân")
    aura = lancia(p, io, "Phantasmal Terrain", library.id)
    scelta = vista(p)["scelta"]
    assert [c["nome"] for c in scelta["carte"]] == ["Plains", "Island", "Swamp", "Mountain", "Forest"]
    fai(p, f"scelgo {scelta['carte'][1]['id']}")
    assert p.scelta is None and library.tipo_attuale == "Land — Island"
    assert mana.mana_prodotto(library).colori == "U"
    v = next(c for c in vista(p)["giocatori"][1]["campo"] if c["id"] == library.id)
    assert v["terra_e"] == "Island" and not v["attivabili"]
    assert combattimento.puo_attaccare(p, UMANO, next(c for c in io[Zona.CAMPO] if c.nome == "Dandân")) is None
    azioni.distruggi(p, aura)
    azioni.azioni_di_stato(p)
    assert library.tipo_attuale == "Land" and mana.mana_prodotto(library).colori == "C"


def test_due_aure_sulla_stessa_terra_vale_l_ultima():
    p, io, lei = tavolo()
    terra = in_campo(lei, "Plains")
    lancia(p, io, "Evil Presence", terra.id)
    p.turno += 2
    lancia(p, io, "Phantasmal Terrain", terra.id, scelgo="Forest")
    assert mana.mana_prodotto(terra).colori == "G"


def test_magical_hack_su_una_terra_resta_e_si_salva():
    p, io, lei = tavolo()
    pianura = in_campo(lei, "Plains")
    lancia(p, io, "Magical Hack", pianura.id, scelgo="Plains → Island")
    assert pianura.tipo_attuale == "Basic Land — Island" and mana.mana_prodotto(pianura).colori == "U"
    copia = pickle.loads(pickle.dumps(p)).trova_in_campo(pianura.id)[1]
    assert mana.mana_prodotto(copia).colori == "U"
    pianura.azzera_stato_in_campo()  # fine turno: l'effetto resta
    assert "Island" in pianura.tipo
    azioni.torna_in_mano(p, pianura)
    assert pianura.tipo == "Basic Land — Plains" and pianura.testo == "({T}: Add {W}.)"


def test_magical_hack_su_dandan_cambia_anche_il_sacrificio():
    p, io, lei = tavolo()
    in_campo(io, "Island"), in_campo(lei, "Plains")
    dandan = in_campo(io, "Dandân")
    lancia(p, io, "Magical Hack", dandan.id, scelgo="Island → Plains")
    risolvi(p)
    assert dandan in io[Zona.CIMITERO] and "Island" in dandan.testo


@pytest.mark.parametrize("nuovo", ["Plains", "Swamp"])
def test_magical_hack_su_lord_cambia_passaterra(nuovo):
    p, io, lei = tavolo()
    lord, tritone = in_campo(io, "Lord of Atlantis"), in_campo(io, "Merfolk of the Pearl Trident")
    lancia(p, io, "Magical Hack", lord.id, scelgo=f"Island → {nuovo}")
    assert tritone.ha(f"{nuovo.lower()}walk") and not tritone.ha("islandwalk") and tritone.forza_attuale == 2


def test_acid_rain_con_hack_in_risposta():
    p, io, lei = tavolo()
    foresta, pianura = in_campo(lei, "Forest"), in_campo(lei, "Plains")
    pioggia, hack = in_mano(io, "Acid Rain"), in_mano(io, "Magical Hack")
    azioni.lancia(p, UMANO, pioggia, [])
    azioni.lancia(p, UMANO, hack, [f"pila:{p.pila[0].id}"])
    azioni.risolvi_pila(p)
    fai(p, "scelgo Forest → Plains")
    risolvi(p)
    assert foresta in lei[Zona.CAMPO] and pianura in lei[Zona.CIMITERO]
    assert pioggia.testo == "Destroy all Forests."


def test_hack_su_magia_neutralizzata_torna_stampata():
    p, io, lei = tavolo()
    dandan = in_mano(io, "Dandân")
    azioni.lancia(p, UMANO, dandan, [])
    dandan.cambia_tipo_terra("Island", "Swamp")
    azioni.neutralizza(p, p.pila[0], "Counterspell")
    assert "Swamp" not in dandan.testo


def attiva(p, g, fonte, bersaglio):
    from app.engine.abilita import analizza_abilita
    p.priorita = p.giocatori.index(g)
    ab = next(a for a in analizza_abilita(fonte) if a.bersaglio)
    azioni.attiva(p, g.nome, fonte, ab, [f"carta:{bersaglio.id}"])


def test_barca_piu_assassino():
    p, io, lei = tavolo()
    barca, assassino = in_campo(io, "War Barge"), in_campo(io, "Merfolk Assassin")
    angelo = in_campo(lei, "Serra Angel")
    with pytest.raises(Exception):
        attiva(p, io, assassino, angelo)
    attiva(p, io, barca, angelo)
    risolvi(p)
    assert vista(p)["giocatori"][1]["campo"][-1]["passaterre"] == ["Island"]
    attiva(p, io, assassino, angelo)
    risolvi(p)
    assert angelo in lei[Zona.CIMITERO]


def test_barca_distrutta_nel_turno_affonda_la_creatura_senza_rigenerare():
    p, io, lei = tavolo()
    barca, orso = in_campo(io, "War Barge"), in_campo(io, "Grizzly Bears")
    attiva(p, io, barca, orso)
    risolvi(p)
    orso.scudi_rigenerazione = 1
    lancia(p, lei, "Disenchant", barca.id)
    assert orso in io[Zona.CIMITERO]


def test_barca_distrutta_il_turno_dopo_non_fa_niente():
    p, io, lei = tavolo()
    barca, orso = in_campo(io, "War Barge"), in_campo(io, "Grizzly Bears")
    attiva(p, io, barca, orso)
    risolvi(p)
    orso.azzera_stato_in_campo()
    azioni.azioni_di_stato(p)
    assert not orso.ha("islandwalk")
    azioni.distruggi(p, barca)
    assert not p.pila


def test_fishliver_oil_e_assassino():
    p, io, lei = tavolo()
    assassino, orso = in_campo(io, "Merfolk Assassin"), in_campo(lei, "Grizzly Bears")
    olio = lancia(p, io, "Fishliver Oil", orso.id)
    assert orso.ha("islandwalk")
    attiva(p, io, assassino, orso)
    risolvi(p)
    assert orso in lei[Zona.CIMITERO] and olio in io[Zona.CIMITERO]


def test_flood_non_tocca_chi_vola():
    p, io, lei = tavolo()
    flood, orso, angelo = in_campo(io, "Flood"), in_campo(lei, "Grizzly Bears"), in_campo(lei, "Serra Angel")
    attiva(p, io, flood, orso)
    risolvi(p)
    assert orso.tappata
    with pytest.raises(Exception):
        attiva(p, io, flood, angelo)


def test_energy_flux_ogni_artefatto_di_chi_e_di_turno():
    p, io, lei = tavolo(prova=2)
    in_campo(lei, "Energy Flux")
    a, b = in_campo(io, "Sol Ring"), in_campo(io, "Sol Ring")
    suo = in_campo(lei, "Sol Ring")
    a.tappata = b.tappata = True
    p.fase = Fase.MANTENIMENTO
    azioni.metti_inneschi(p, "mantenimento")
    assert len(p.pila) == 2
    azioni.risolvi_pila(p)
    fai(p, "paga")
    risolvi(p)
    fai(p, "non pago")
    assert [c in io[Zona.CAMPO] for c in (a, b)].count(True) == 1 and suo in lei[Zona.CAMPO]


# --- L'avversaria col mazzo ---------------------------------------------------------------------

def test_ai_non_lancia_dandan_senza_isole():
    p, io, lei = tavolo(attivo=1)
    dandan = in_mano(lei, "Dandân")
    avversaria.agisci(p, AI)
    assert dandan in lei[Zona.MANO]


def test_ai_mette_l_isola_a_chi_non_ce_l_ha():
    p, io, lei = tavolo(attivo=1)
    in_campo(lei, "Island"), in_campo(lei, "Dandân")
    in_mano(lei, "Phantasmal Terrain")
    avversaria.agisci(p, AI)
    assert p.pila
    risolvi(p)
    assert any("Island" in c.tipo_attuale for c in io[Zona.CAMPO])


def test_ai_hack_sulla_terra():
    p, io, lei = tavolo(attivo=1)
    in_campo(lei, "Island"), in_campo(lei, "Dandân")
    pianura = in_campo(io, "Plains")
    in_mano(lei, "Magical Hack")
    avversaria.agisci(p, AI)
    risolvi(p)
    assert "Island" in pianura.tipo


def test_ai_barca_e_assassino():
    p, io, lei = tavolo(attivo=1)
    in_campo(lei, "War Barge"), in_campo(lei, "Merfolk Assassin")
    angelo = in_campo(io, "Serra Angel")
    for _ in range(3):
        avversaria.agisci(p, AI)
        risolvi(p)
    assert angelo in io[Zona.CIMITERO]


def test_mazzo_valido_e_tutto_attivo(conn):
    a = mazzi.analizza(conn, MAZZO, SIDE)
    assert sum(MAZZO.values()) == 60 and sum(SIDE.values()) == 15
    assert not a["problemi"], a["problemi"]
    assert not [x for x in a["avvisi"] if "motore" in x or "non" in x], a["avvisi"]
    for nome in SIDE:
        assert mazzi._limiti_motore(database.cerca(conn, nome)) is None, nome
    for nome, dati in SCRYFALL.items():  # anche con i testi di Scryfall, quelli del database di Marco
        if nome != "Terra di prova":
            assert mazzi._limiti_motore(carta(nome)) is None, nome


@pytest.mark.parametrize("seme", range(6))
def test_partite_intere_senza_errori(conn, seme):
    costruisci = lambda: database.mazzo_da_lista(conn, {**MAZZO, "Energy Flux": 2, "Flood": 2, "Acid Rain": 2})
    altro = {"Forest": 9, "Plains": 9, "Grizzly Bears": 4, "Serra Angel": 4, "Sol Ring": 1, "Disenchant": 4, "Island": 4, "Counterspell": 4}
    p = nuova_partita({"A": costruisci(), "B": database.mazzo_da_lista(conn, altro) if seme % 2 else costruisci()}, seed=seme)
    simulazione.gioca_da_sola(p)
    assert p.vincitore
