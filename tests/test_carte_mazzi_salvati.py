"""Le carte dei mazzi salvati che il motore non sapeva giocare (2026-10-29): una prova per ciascuna, con il testo
Oracle di Scryfall."""
import pytest

from app.ai import avversaria, politiche
from app.cards import mazzi
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni, combattimento, mana
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import costo_di_lancio, puo_lanciare
from app.engine.zone import Zona

TU, AI = "Tu", "Avversaria"
CARTE = {
    "Sol'kanar the Swamp King": ("Legendary Creature — Demon", "{2}{U}{B}{R}", 5, 5,
                                 "Swampwalk\nWhenever a player casts a black spell, you gain 1 life."),
    "Spirit Link": ("Enchantment — Aura", "{W}", None, None,
                    "Enchant creature\nWhenever enchanted creature deals damage, you gain that much life."),
    "Psychic Purge": ("Sorcery", "{U}", None, None,
                      "Psychic Purge deals 1 damage to any target.\nWhen a spell or ability an opponent controls causes "
                      "you to discard this card, that player loses 5 life."),
    "Ankh of Mishra": ("Artifact", "{2}", None, None,
                       "Whenever a land enters the battlefield, Ankh of Mishra deals 2 damage to that land's controller."),
    "Elves of Deep Shadow": ("Creature — Elf Druid", "{G}", 1, 1,
                             "{T}: Add {B}. Elves of Deep Shadow deals 1 damage to you."),
    "Paralyze": ("Enchantment — Aura", "{B}", None, None,
                 "Enchant creature\nWhen this Aura enters the battlefield, tap enchanted creature.\nEnchanted creature "
                 "doesn't untap during its controller's untap step.\nAt the beginning of the upkeep of enchanted "
                 "creature's controller, that player may pay {4}. If the player does, untap the creature."),
    "Hell's Caretaker": ("Creature — Horror", "{3}{B}", 1, 1,
                         "{T}, Sacrifice a creature: Return target creature card from your graveyard to the "
                         "battlefield. Activate only during your upkeep."),
    "Tsunami": ("Sorcery", "{3}{G}", None, None, "Destroy all Islands."),
    "City in a Bottle": ("Artifact", "{2}", None, None,
                         "Whenever one or more other nontoken permanents with a name originally printed in the Arabian "
                         "Nights expansion are on the battlefield, their controllers sacrifice them.\nPlayers can't "
                         "cast spells or play lands with a name originally printed in the Arabian Nights expansion."),
    "Gloom": ("Enchantment", "{2}{B}", None, None,
              "White spells cost {3} more to cast.\nActivated abilities of white enchantments cost {3} more to activate."),
    "Lifeforce": ("Enchantment", "{G}{G}", None, None, "{G}{G}: Counter target black spell."),
    "Tranquility": ("Sorcery", "{2}{G}", None, None, "Destroy all enchantments."),
    "Meekstone": ("Artifact", "{1}", None, None,
                  "Creatures with power 3 or greater don't untap during their controllers' untap steps."),
    "Abomination": ("Creature — Horror", "{3}{B}{B}", 2, 6,
                    "Whenever Abomination blocks or becomes blocked by a green or white creature, destroy that "
                    "creature at end of combat."),
    "Control Magic": ("Enchantment — Aura", "{2}{U}{U}", None, None, "Enchant creature\nYou control enchanted creature."),
    "Argothian Pixies": ("Creature — Faerie", "{1}{G}", 2, 1,
                         "Argothian Pixies can't be blocked by artifact creatures.\nPrevent all damage that would be "
                         "dealt to Argothian Pixies by artifact creatures."),
    "Shatterstorm": ("Sorcery", "{2}{R}{R}", None, None, "Destroy all artifacts. They can't be regenerated."),
    "Tormod's Crypt": ("Artifact", "{0}", None, None, "{T}, Sacrifice Tormod's Crypt: Exile target player's graveyard."),
    "Power Sink": ("Instant", "{X}{U}", None, None,
                   "Counter target spell unless its controller pays {X}. If that player doesn't, they tap all lands "
                   "with mana abilities they control and lose all unspent mana."),
    "Beasts of Bogardan": ("Creature — Beast", "{4}{R}", 3, 3,
                           "Protection from red\nBeasts of Bogardan gets +1/+1 as long as an opponent controls a "
                           "nontoken white permanent."),
}


def carta(nome, in_campo=True):
    tipo, costo, f, c, testo = CARTE[nome]
    x = Carta(nome, tipo, costo, f, c, testo)
    if in_campo:
        x.entrata_nel_turno = 0
    return x


def creatura(nome, f, c, costo="{1}", tipo="Creature — Test"):
    x = Carta(nome, tipo, costo, f, c)
    x.entrata_nel_turno = 0
    return x


def terra(n="Island"):
    return Carta(n, f"Basic Land — {n}")


def tavolo(terre=("Island",) * 4, di_turno=TU):
    p = nuova_partita({TU: [terra() for _ in range(30)], AI: [terra() for _ in range(30)]}, seed=5)
    p.mulligan = {}
    p.scelte_manuali = {TU}
    i = 0 if di_turno == TU else 1
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, i, i
    for g in p.giocatori:
        g[Zona.MANO].clear()
    p.giocatore(TU)[Zona.CAMPO].extend(terra(n) for n in terre)
    return p, p.giocatore(TU), p.giocatore(AI)


def cmd(p, testo, chi=TU):
    return esegui(p, chi, analizza(testo))


def risolvi(p):
    for _ in range(30):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def test_l_analisi_le_capisce_tutte():
    assert {n: mazzi._limiti_motore(carta(n)) for n in CARTE} == dict.fromkeys(CARTE)


def test_sol_kanar_guadagna_una_vita_per_ogni_magia_nera():
    p, io, lei = tavolo(terre=("Swamp",))
    io[Zona.CAMPO].append(carta("Sol'kanar the Swamp King"))
    rituale = Carta("Dark Ritual", "Instant", "{B}", None, None, "Add {B}{B}{B}.")
    io[Zona.MANO].append(rituale)
    cmd(p, "gioca dark ritual")
    risolvi(p)
    assert io.vita == 21


def test_spirit_link_fa_guadagnare_i_danni_della_creatura():
    p, io, lei = tavolo()
    orco = creatura("Orco", 3, 3)
    link = carta("Spirit Link")
    link.attaccata_a = orco.id
    io[Zona.CAMPO].extend([orco, link])
    azioni.danni_a_giocatore(p, orco, AI, 3)
    assert io.vita == 23 and lei.vita == 17


def test_psychic_purge_scartata_per_colpa_tua_ti_costa_5_vite():
    p, io, lei = tavolo()
    lei[Zona.MANO].append(carta("Psychic Purge", in_campo=False))
    azioni.scarta_a_caso(p, AI, 1, "(Mind Twist)", causato_da=TU)
    assert io.vita == 15
    p2, io2, lei2 = tavolo()
    lei2[Zona.MANO].append(carta("Psychic Purge", in_campo=False))
    azioni.scarta(p2, AI, lei2[Zona.MANO][0], "(fine turno)")  # scartata da sé: niente
    assert io2.vita == 20


def test_l_ai_scarta_psychic_purge_quando_la_fai_scartare_tu():
    p, io, lei = tavolo()
    lei[Zona.MANO].extend([creatura("Orso", 2, 2), carta("Psychic Purge", in_campo=False)])
    scelta = avversaria.scelta_automatica(p, AI, "scarta_per_avversario", list(lei[Zona.MANO]))
    assert scelta.nome == "Psychic Purge"


def test_ankh_of_mishra_due_danni_a_chi_gioca_una_terra():
    p, io, lei = tavolo()
    lei[Zona.CAMPO].append(carta("Ankh of Mishra"))
    io[Zona.MANO].append(terra("Forest"))
    cmd(p, "gioca forest")
    risolvi(p)
    assert io.vita == 18 and lei.vita == 20


def test_elves_of_deep_shadow_danno_un_nero_e_un_danno():
    elfi = carta("Elves of Deep Shadow")
    fonte = mana.mana_prodotto(elfi)
    assert (fonte.colori, fonte.quantita, fonte.danno) == ("B", 1, 1)


def test_paralyze_tappa_non_si_stappa_e_si_paga_4():
    p, io, lei = tavolo(terre=("Swamp",))
    orso = creatura("Orso", 2, 2)
    lei[Zona.CAMPO].extend([orso] + [terra("Forest") for _ in range(4)])
    io[Zona.MANO].append(carta("Paralyze", in_campo=False))
    cmd(p, f"gioca paralyze su {orso.id}")
    risolvi(p)
    assert orso.tappata
    p.scelte_manuali = {TU, AI}  # la scelta di pagare la fa lei, qui la guidiamo noi
    p.fase = Fase.FINALE
    for _ in range(30):
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
        if p.scelta:
            break
    assert p.giocatore_attivo.nome == AI and orso.tappata  # lo stap non l'ha stappato
    assert p.scelta.giocatore == AI and p.scelta.costo == "{4}"
    azioni.rispondi_scelta(p, AI, True)
    assert not orso.tappata


def test_hells_caretaker_rimette_in_campo_una_creatura_nel_mantenimento():
    p, io, lei = tavolo()
    p.fase = Fase.MANTENIMENTO
    custode, pedone = carta("Hell's Caretaker"), creatura("Pedone", 1, 1)
    drago = creatura("Drago", 5, 5)
    io[Zona.CAMPO].extend([custode, pedone])
    io[Zona.CIMITERO].append(drago)
    ab = analizza_abilita(custode)[0]
    assert ab.solo_nel_mantenimento
    azioni.attiva(p, TU, custode, ab, [f"cimitero:{drago.id}"], sacrificio=pedone)
    risolvi(p)
    assert drago in io[Zona.CAMPO] and pedone in io[Zona.CIMITERO]


def test_tsunami_tranquility_shatterstorm():
    p, io, lei = tavolo(terre=("Forest",) * 4)
    vulcanica = Carta("Volcanic Island", "Land — Island Mountain")
    lei[Zona.CAMPO].extend([terra("Island"), vulcanica, terra("Mountain"), Carta("Moat", "Enchantment", "{2}{W}{W}"),
                            Carta("Sol Ring", "Artifact", "{1}")])
    for nome in ("Tsunami", "Tranquility"):
        io[Zona.MANO].append(carta(nome, in_campo=False))
        for t in io[Zona.CAMPO]:
            t.tappata = False
        cmd(p, f"gioca {nome}")
        risolvi(p)
    assert sorted(c.nome for c in lei[Zona.CAMPO]) == ["Mountain", "Sol Ring"]
    p2, io2, lei2 = tavolo(terre=("Mountain",) * 4)
    golem = creatura("Golem", 3, 3, tipo="Artifact Creature — Golem")
    golem.scudi_rigenerazione = 1
    lei2[Zona.CAMPO].extend([golem, Carta("Sol Ring", "Artifact", "{1}")])
    io2[Zona.MANO].append(carta("Shatterstorm", in_campo=False))
    cmd(p2, "gioca shatterstorm")
    risolvi(p2)
    assert not any("Artifact" in c.tipo for c in lei2[Zona.CAMPO])


def test_city_in_a_bottle_sacrifica_e_vieta_arabian_nights():
    p, io, lei = tavolo()
    juzam = creatura("Juzam Djinn", 5, 5)
    lei[Zona.CAMPO].extend([juzam, Carta("City of Brass", "Land")])
    io[Zona.CAMPO].append(carta("City in a Bottle"))
    azioni.azioni_di_stato(p)
    assert juzam in lei[Zona.CIMITERO] and not lei[Zona.CAMPO]
    assert any(c.nome == "City in a Bottle" for c in io[Zona.CAMPO])  # sé stessa no
    kird = Carta("Kird Ape", "Creature — Ape", "{R}", 1, 1)
    io[Zona.MANO].append(kird)
    assert "Arabian Nights" in puo_lanciare(p, TU, kird)


def test_gloom_fa_costare_3_in_piu_le_magie_bianche():
    p, io, lei = tavolo()
    lei[Zona.CAMPO].append(carta("Gloom"))
    stp = Carta("Swords to Plowshares", "Instant", "{W}")
    assert costo_di_lancio(stp, partita=p) == {"generico": 3, "W": 1}
    assert costo_di_lancio(Carta("Counterspell", "Instant", "{U}{U}"), partita=p).get("generico", 0) == 0


def test_lifeforce_neutralizza_una_magia_nera():
    p, io, lei = tavolo(terre=("Forest", "Forest"))
    io[Zona.CAMPO].append(carta("Lifeforce"))
    p.attivo = p.priorita = 1
    lei[Zona.CAMPO].append(terra("Swamp"))
    rituale = Carta("Dark Ritual", "Instant", "{B}", None, None, "Add {B}{B}{B}.")
    lei[Zona.MANO].append(rituale)
    azioni.lancia(p, AI, rituale)
    azioni.passa_priorita(p, AI)
    lf = next(c for c in io[Zona.CAMPO] if c.nome == "Lifeforce")
    azioni.attiva(p, TU, lf, analizza_abilita(lf)[0], [f"pila:{p.pila[-1].id}"])
    risolvi(p)
    assert rituale in lei[Zona.CIMITERO] and sum(lei.riserva.values()) == 0


def test_meekstone_le_creature_grosse_non_si_stappano():
    p, io, lei = tavolo()
    gigante, orso = creatura("Gigante", 3, 3), creatura("Orso", 2, 2)
    gigante.tappata = orso.tappata = True
    io[Zona.CAMPO].extend([gigante, orso])
    lei[Zona.CAMPO].append(carta("Meekstone"))
    p.fase = Fase.STAP
    azioni._automatismi_fase(p)
    assert gigante.tappata and not orso.tappata


def test_abomination_distrugge_chi_la_blocca_se_verde_o_bianco():
    p, io, lei = tavolo()
    abominio = carta("Abomination")
    io[Zona.CAMPO].append(abominio)
    elfo = creatura("Elfo", 1, 1, costo="{G}")
    lei[Zona.CAMPO].append(elfo)
    p.fase = Fase.COMBATTIMENTO
    combattimento.inizia(p)
    combattimento.dichiara_attaccanti(p, TU, [abominio])
    for _ in range(4):
        if p.combattimento.attesa_bloccanti:
            break
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    combattimento.dichiara_bloccanti(p, AI, [(elfo, abominio)])
    for _ in range(4):
        if p.combattimento.danni_inflitti:
            break
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert elfo in lei[Zona.CIMITERO]


def test_control_magic_prende_e_poi_restituisce_la_creatura():
    p, io, lei = tavolo()
    drago = creatura("Drago", 5, 5)
    lei[Zona.CAMPO].append(drago)
    io[Zona.MANO].append(carta("Control Magic", in_campo=False))
    cmd(p, f"gioca control magic su {drago.id}")
    risolvi(p)
    assert drago in io[Zona.CAMPO] and drago.proprietario == AI
    aura = next(c for c in io[Zona.CAMPO] if c.nome == "Control Magic")
    azioni.distruggi(p, aura, "(Disenchant)")
    azioni.azioni_di_stato(p)
    assert drago in lei[Zona.CAMPO] and drago not in io[Zona.CAMPO]


def test_l_ai_mette_control_magic_e_paralyze_sulle_tue_creature():
    p, io, lei = tavolo(di_turno=AI)
    drago = creatura("Drago", 5, 5)
    io[Zona.CAMPO].append(drago)
    lei[Zona.CAMPO].append(creatura("Suo", 1, 1))
    for nome in ("Control Magic", "Paralyze"):
        assert avversaria.bersaglio_aura(p, AI, carta(nome, in_campo=False)) is drago


def test_argothian_pixies_contro_le_creature_artefatto():
    p, io, lei = tavolo(di_turno=AI)
    pixies = carta("Argothian Pixies")
    golem = creatura("Golem", 3, 3, tipo="Artifact Creature — Golem")
    lei[Zona.CAMPO].append(pixies)
    io[Zona.CAMPO].append(golem)
    assert "artefatto" in combattimento.puo_bloccare_contro(p, TU, golem, pixies)
    azioni.danni_a_creatura(p, golem, pixies, 3)
    assert pixies.danni == 0


def test_tormods_crypt_svuota_il_cimitero():
    p, io, lei = tavolo()
    cripta = carta("Tormod's Crypt")
    io[Zona.CAMPO].append(cripta)
    lei[Zona.CIMITERO].extend([creatura("A", 1, 1), creatura("B", 1, 1)])
    cmd(p, f"attiva {cripta.id} su avversaria")
    risolvi(p)
    assert not lei[Zona.CIMITERO] and len(lei[Zona.RIMOSSE]) == 2 and cripta in io[Zona.CIMITERO]


@pytest.mark.parametrize("paga", [True, False])
def test_power_sink(paga):
    p, io, lei = tavolo(terre=("Island",) * 3, di_turno=AI)
    lei[Zona.CAMPO].extend([terra("Mountain"), terra("Mountain"), terra("Mountain")])
    bolt = Carta("Lightning Bolt", "Instant", "{R}", None, None, "Lightning Bolt deals 3 damage to any target.")
    lei[Zona.MANO].append(bolt)
    azioni.lancia(p, AI, bolt, [f"giocatore:{TU}"])
    azioni.passa_priorita(p, AI)
    io[Zona.MANO].append(carta("Power Sink", in_campo=False))
    cmd(p, f"gioca power sink x=2 su {p.pila[-1].id}")
    risolvi(p)
    assert p.scelta and p.scelta.giocatore == AI and p.scelta.costo == "{2}"
    azioni.rispondi_scelta(p, AI, paga)
    risolvi(p)
    if paga:
        assert io.vita == 17
    else:
        assert io.vita == 20 and bolt in lei[Zona.CIMITERO] and all(c.tappata for c in lei[Zona.CAMPO])


def test_beasts_of_bogardan_piu_forte_se_hai_un_permanente_bianco():
    p, io, lei = tavolo()
    bestie = carta("Beasts of Bogardan")
    lei[Zona.CAMPO].append(bestie)
    azioni.azioni_di_stato(p)
    assert bestie.forza_attuale == 3
    io[Zona.CAMPO].append(Carta("Moat", "Enchantment", "{2}{W}{W}"))
    azioni.azioni_di_stato(p)
    assert (bestie.forza_attuale, bestie.costituzione_attuale) == (4, 4)


def test_le_abilita_con_costo_di_piu_simboli_si_leggono():
    """«{G}{G}: ...» (Lifeforce) non si leggeva: il costo era riconosciuto solo con un simbolo per parte."""
    assert [a.costo_mana for a in analizza_abilita(carta("Lifeforce"))] == ["{G}{G}"]
