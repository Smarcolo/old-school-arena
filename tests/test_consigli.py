from collections import Counter

from app.ai.consigli import consiglia
from app.engine.stato import Carta


def c(nome, tipo, costo, testo="", f=None, k=None):
    return Carta(nome, tipo, costo, f, k, testo)


INFO = {x.nome: x for x in [
    c("Counterspell", "Instant", "{U}{U}", "Counter target spell."),
    c("Ancestral Recall", "Instant", "{U}", "Target player draws three cards."),
    c("Serra Angel", "Creature — Angel", "{3}{W}{W}", "Flying, vigilance", 4, 4),
    c("Red Elemental Blast", "Instant", "{R}", "Choose one —\n• Counter target blue spell.\n• Destroy target blue permanent."),
    c("Blue Elemental Blast", "Instant", "{U}", "Choose one —\n• Counter target red spell.\n• Destroy target red permanent."),
    c("Shatter", "Instant", "{1}{R}", "Destroy target artifact."),
    c("Terror", "Instant", "{1}{B}", "Destroy target nonartifact, nonblack creature. It can't be regenerated."),
    c("Lightning Bolt", "Instant", "{R}", "Lightning Bolt deals 3 damage to any target."),
    c("Gray Ogre", "Creature — Ogre", "{2}{R}", "", 2, 2),
    c("Mountain", "Basic Land — Mountain", ""),
    c("Mox Sapphire", "Artifact", "{0}", "{T}: Add {U}."),
    c("Sol Ring", "Artifact", "{1}", "{T}: Add {C}{C}."),
    c("Black Knight", "Creature — Human Knight", "{B}{B}", "First strike\nProtection from white", 2, 2),
]}


def test_contro_il_blu_entra_red_elemental_blast_ed_esce_blue_elemental_blast():
    mazzo = {"Lightning Bolt": 4, "Gray Ogre": 4, "Blue Elemental Blast": 2, "Mountain": 20}
    side = {"Red Elemental Blast": 3, "Shatter": 2}
    viste = Counter({"Counterspell": 3, "Ancestral Recall": 1, "Serra Angel": 1, "Mox Sapphire": 1, "Sol Ring": 1})
    r = consiglia(side, mazzo, viste, INFO)
    assert r["entra"].get("Red Elemental Blast") == 3 and r["esce"].get("Blue Elemental Blast") == 2
    assert "blu" in r["motivi_entra"]["Red Elemental Blast"] and "Counterspell" in r["motivi_entra"]["Red Elemental Blast"]
    assert "non gioca rosso" in r["motivi_esce"]["Blue Elemental Blast"]
    assert sum(r["entra"].values()) == sum(r["esce"].values())


def test_terror_fuori_contro_creature_nere():
    mazzo = {"Terror": 3, "Gray Ogre": 4, "Mountain": 20}
    viste = Counter({"Black Knight": 4})
    r = consiglia({"Shatter": 1}, mazzo, viste, INFO)
    assert r["entra"] == {}  # Shatter non serve: nessun artefatto visto
    assert consiglia({"Lightning Bolt": 2}, mazzo, viste, INFO)["esce"].get("Terror") == 2


def test_niente_da_cambiare_se_non_serve():
    r = consiglia({"Shatter": 2}, {"Lightning Bolt": 4, "Mountain": 20}, Counter({"Gray Ogre": 2}), INFO)
    assert r["entra"] == {} and r["esce"] == {}


# --- 2026-11-02, Marco: «mi consiglia sempre di togliere i Mox per le REB» -----------------------------------
INFO.update({x.nome: x for x in [
    c("Mox Ruby", "Artifact", "{0}", "{T}: Add {R}."),
    c("Mox Jet", "Artifact", "{0}", "{T}: Add {B}."),
    c("Black Lotus", "Artifact", "{0}", "{T}, Sacrifice Black Lotus: Add three mana of any one color."),
    c("Savannah Lions", "Creature — Cat", "{W}", "", 2, 1),
    c("Serendib Efreet", "Creature — Efreet", "{2}{U}", "Flying\nAt the beginning of your upkeep, Serendib Efreet deals 1 damage to you.", 3, 4),
    c("Moat", "Enchantment", "{2}{W}{W}", "Creatures without flying can't attack."),
    c("Disenchant", "Instant", "{1}{W}", "Destroy target artifact or enchantment."),
    c("Plateau", "Land — Mountain Plains", ""),
    c("Balance", "Sorcery", "{1}{W}", "Each player chooses a number of lands they control equal to the number of lands "
      "controlled by the player who controls the fewest, then sacrifices the rest."),
    c("Black Vise", "Artifact", "{1}", "At the beginning of the chosen player's upkeep, Black Vise deals X damage to "
      "that player, where X is the number of cards in their hand minus 4."),
    c("Chain Lightning", "Sorcery", "{R}", "Chain Lightning deals 3 damage to any target."),
]})
AGGRO = {"Savannah Lions": 4, "Gray Ogre": 4, "Black Knight": 4, "Lightning Bolt": 4, "Chain Lightning": 4,
         "Black Vise": 2, "Mox Ruby": 1, "Mox Jet": 1, "Mox Sapphire": 1, "Black Lotus": 1, "Sol Ring": 1, "Balance": 1,
         "Plateau": 18}
CONTROLLO_BLU = Counter({"Counterspell": 3, "Ancestral Recall": 1, "Serendib Efreet": 2, "Moat": 1, "Mox Sapphire": 1})


def test_i_mox_e_la_power_non_escono_mai():
    r = consiglia({"Red Elemental Blast": 3, "Disenchant": 3}, AGGRO, CONTROLLO_BLU, INFO)
    assert r["entra"].get("Red Elemental Blast", 0) >= 2 and r["entra"].get("Disenchant", 0) >= 1
    assert not set(r["esce"]) & {"Mox Ruby", "Mox Jet", "Mox Sapphire", "Black Lotus", "Sol Ring"}
    assert "Moat" in r["motivi_entra"]["Disenchant"]
    assert all("Moat" in r["motivi_esce"][n] for n in r["esce"] if INFO[n].is_creatura)  # senza volare contro Moat
    assert any("Mox" in t and "mana veloce" in t for t in r["tieni"])
    assert sum(r["entra"].values()) == sum(r["esce"].values())


def test_la_sideboard_dell_avversaria_non_toglie_i_mox():
    from app.ai.sideboard import scegli_cambi
    entra, esce = scegli_cambi({"Red Elemental Blast": 3}, AGGRO, CONTROLLO_BLU, INFO)
    assert entra and not set(esce) & {"Mox Ruby", "Mox Jet", "Mox Sapphire", "Black Lotus", "Sol Ring"}


def test_le_bruciature_restano_contro_il_controllo():
    """Contro un controllo con poche creature Bolt e Chain Lightning vanno alla testa: non sono rimozioni sprecate."""
    r = consiglia({"Red Elemental Blast": 3, "Disenchant": 3}, AGGRO, CONTROLLO_BLU, INFO)
    assert not set(r["esce"]) & {"Lightning Bolt", "Chain Lightning"}


def test_piano_chi_inizia_e_cosa_aspettarsi():
    r = consiglia({"Red Elemental Blast": 3}, AGGRO, CONTROLLO_BLU, INFO, inizi=True,
                  mie_viste=Counter({"Lightning Bolt": 3, "Chain Lightning": 2, "Gray Ogre": 1}))
    assert r["lei"] == "Controllo" and r["tu"] == "Aggro"
    assert r["piano"] and "chiudere" in r["piano"][0] and any("contromagie" in t for t in r["piano"])
    assert r["chi_inizia"].startswith("Nella prossima partita inizi tu")
    assert any("Blue Elemental Blast" in t for t in r["aspettati"])


def test_niente_cambi_senza_un_motivo_del_confronto():
    """Una carta della sideboard più forte «in generale» non entra se contro questa avversaria non serve di più."""
    r = consiglia({"Serra Angel": 2}, {"Gray Ogre": 4, "Savannah Lions": 4, "Plateau": 20},
                  Counter({"Gray Ogre": 1, "Plateau": 3}), INFO)  # visto troppo poco per capire il suo mazzo
    assert r["entra"] == {}


def test_mai_due_copie_di_una_ristretta():
    r = consiglia({"Balance": 1}, {**AGGRO}, Counter({"Savannah Lions": 4, "Gray Ogre": 4, "Serra Angel": 2}), INFO)
    assert "Balance" not in r["entra"]  # ce n'è già una nel mazzo
