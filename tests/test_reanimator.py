"""Mazzo Reanimator di Marco (2026-12-15: «mi attivi Animate Dead e Bazaar of Baghdad... verifica se ci sono altre
carte come Rasputin Dreamweaver che non funzionano»). Cinque carte senza regole nel motore, ora tutte attive:
Animate Dead, Bazaar of Baghdad, Rasputin Dreamweaver, Karakas e All Hallow's Eve (sideboard).
Testi Oracle come nel database (Scryfall passato da `testo_classico`)."""
import pytest

from app.ai import avversaria
from app.api.main import UMANO, vista
from app.cards.database import testo_classico as _classico
from app.cards.mazzi import _limiti_motore
from app.engine import azioni, mana
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import AzioneIllegale, fonti_di_mana, tipo_bersaglio
from app.engine.zone import Zona

AI = "Avversaria"


def _oracle(nome, tipo, costo, forza, costituzione, testo):
    return (nome, tipo, costo, forza, costituzione, _classico(nome, testo))


RASPUTIN = _oracle(
    "Rasputin Dreamweaver", "Legendary Creature — Human Wizard", "{4}{W}{U}", 4, 1,
    "Rasputin Dreamweaver enters with seven dream counters on it.\n"
    "Remove a dream counter from Rasputin Dreamweaver: Add {C}.\n"
    "Remove a dream counter from Rasputin Dreamweaver: Prevent the next 1 damage that would be dealt to Rasputin "
    "Dreamweaver this turn.\n"
    "At the beginning of your upkeep, if Rasputin Dreamweaver started the turn untapped, put a dream counter on it.\n"
    "Rasputin Dreamweaver can't have more than seven dream counters on it.")
ANIMATE = _oracle(
    "Animate Dead", "Enchantment — Aura", "{1}{B}", None, None,
    "Enchant creature card in a graveyard\n"
    "When Animate Dead enters, if it's on the battlefield, it loses \"enchant creature card in a graveyard\" and gains "
    "\"enchant creature put onto the battlefield with Animate Dead.\" Return enchanted creature card to the "
    "battlefield under your control and attach Animate Dead to it. When Animate Dead leaves the battlefield, that "
    "creature's controller sacrifices it.\n"
    "Enchanted creature gets -1/-0.")
BAZAAR = _oracle("Bazaar of Baghdad", "Land", "", None, None, "{T}: Draw two cards, then discard three cards.")
KARAKAS = _oracle("Karakas", "Legendary Land", "", None, None,
                  "{T}: Add {W}.\n{T}: Return target legendary creature to its owner's hand.")
ALL_HALLOWS = _oracle(
    "All Hallow's Eve", "Sorcery", "{2}{B}{B}", None, None,
    "Exile All Hallow's Eve with two scream counters on it.\n"
    "At the beginning of your upkeep, if All Hallow's Eve is exiled with a scream counter on it, remove a scream "
    "counter from it. If there are no more scream counters on it, put it into your graveyard and each player returns "
    "all creature cards from their graveyard to the battlefield.")
MAHAMOTI = ("Mahamoti Djinn", "Creature — Djinn", "{4}{U}{U}", 5, 6, "Flying")
TRISKELION = ("Triskelion", "Artifact Creature — Construct", "{6}", 1, 1,
              "Triskelion enters the battlefield with three +1/+1 counters on it.\n"
              "Remove a +1/+1 counter from Triskelion: It deals 1 damage to any target.")
ORSO = ("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2, "")
DISENCHANT = ("Disenchant", "Instant", "{W}", None, None, "Destroy target artifact or enchantment.")
BOLT = ("Lightning Bolt", "Instant", "{R}", None, None, "Lightning Bolt deals 3 damage to any target.")
SOL_RING = ("Sol Ring", "Artifact", "{1}", None, None, "{T}: Add {C}{C}.")


def carta(dati):
    c = Carta(*dati)
    c.entrata_nel_turno = 0
    return c


def tavolo(terra=("Underground Sea", "Land — Island Swamp")):
    def mazzo():
        return [Carta("Island", "Basic Land — Island") for _ in range(20)]
    p = nuova_partita({UMANO: mazzo(), AI: mazzo()}, seed=5)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    for g in (io, lei):
        g[Zona.MANO].clear()
        for _ in range(4):
            g[Zona.CAMPO].append(carta((terra[0], terra[1], "", None, None, "")))
    return p, io, lei


def in_campo(g, dati):
    c = carta(dati)
    g[Zona.CAMPO].append(c)
    return c


def in_cimitero(g, dati):
    c = Carta(*dati)
    c.proprietario = g.nome
    g[Zona.CIMITERO].append(c)
    return c


def risolvi(p):
    for _ in range(40):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


# --------------------------------------------------------------------------------------------- analisi del mazzo

@pytest.mark.parametrize("dati", [RASPUTIN, ANIMATE, BAZAAR, KARAKAS, ALL_HALLOWS])
def test_il_motore_capisce_tutte_le_righe(dati):
    assert _limiti_motore(Carta(*dati)) is None


# --------------------------------------------------------------------------------------------------- Animate Dead

def test_animate_dead_bersaglia_una_creatura_in_qualsiasi_cimitero():
    p, io, lei = tavolo()
    mio = in_cimitero(io, MAHAMOTI)
    suo = in_cimitero(lei, ORSO)
    in_cimitero(lei, DISENCHANT)  # non è una creatura
    animate = carta(ANIMATE)
    assert tipo_bersaglio(animate) == "creatura_in_un_cimitero"
    io[Zona.MANO].append(animate)
    v = vista(p)
    mano = next(c for c in v["giocatori"][0]["mano"] if c["id"] == animate.id)
    assert set(mano["bersagli"]) == {f"cimitero:{mio.id}", f"cimitero:{suo.id}"}
    assert mano["giocabile"]


def test_animate_dead_riporta_in_campo_con_meno_uno_di_forza():
    p, io, lei = tavolo()
    djinn = in_cimitero(io, MAHAMOTI)
    animate = carta(ANIMATE)
    io[Zona.MANO].append(animate)
    azioni.lancia(p, UMANO, animate, [f"cimitero:{djinn.id}"])
    risolvi(p)
    assert djinn in io[Zona.CAMPO] and animate in io[Zona.CAMPO]
    assert animate.attaccata_a == djinn.id
    assert (djinn.forza_attuale, djinn.costituzione_attuale) == (4, 6)
    assert djinn.entrata_nel_turno == p.turno  # appena arrivato: non attacca in questo turno


def test_animate_dead_ruba_dal_cimitero_avversario_e_torna_al_proprietario():
    p, io, lei = tavolo()
    orso = in_cimitero(lei, ORSO)
    animate = carta(ANIMATE)
    io[Zona.MANO].append(animate)
    azioni.lancia(p, UMANO, animate, [f"cimitero:{orso.id}"])
    risolvi(p)
    assert orso in io[Zona.CAMPO]  # sotto il mio controllo
    assert orso.forza_attuale == 1
    azioni.distruggi(p, orso, "(prova)")
    azioni.azioni_di_stato(p)
    assert orso in lei[Zona.CIMITERO]  # muore nel cimitero del proprietario
    assert animate in io[Zona.CIMITERO]  # l'aura senza creatura va al cimitero


def test_se_animate_dead_lascia_il_campo_la_creatura_si_sacrifica():
    p, io, lei = tavolo()
    djinn = in_cimitero(io, MAHAMOTI)
    animate = carta(ANIMATE)
    io[Zona.MANO].append(animate)
    azioni.lancia(p, UMANO, animate, [f"cimitero:{djinn.id}"])
    risolvi(p)
    azioni.distruggi(p, animate, "(Disenchant)")
    azioni.azioni_di_stato(p)
    assert djinn in io[Zona.CIMITERO] and animate in io[Zona.CIMITERO]


def test_animate_dead_senza_bersaglio_va_al_cimitero():
    p, io, lei = tavolo()
    djinn = in_cimitero(io, MAHAMOTI)
    animate = carta(ANIMATE)
    io[Zona.MANO].append(animate)
    azioni.lancia(p, UMANO, animate, [f"cimitero:{djinn.id}"])
    io[Zona.CIMITERO].remove(djinn)  # Tormod's Crypt in risposta, per esempio
    io[Zona.RIMOSSE].append(djinn)
    risolvi(p)
    assert animate in io[Zona.CIMITERO] and djinn not in io[Zona.CAMPO]


def test_triskelion_rianimato_entra_con_i_segnalini():
    p, io, lei = tavolo()
    trisk = in_cimitero(io, TRISKELION)
    animate = carta(ANIMATE)
    io[Zona.MANO].append(animate)
    azioni.lancia(p, UMANO, animate, [f"cimitero:{trisk.id}"])
    risolvi(p)
    assert trisk.segnalini == 3 and trisk.forza_attuale == 3  # 1+3-1


def test_comando_con_la_creatura_nel_cimitero_avversario():
    from app.regia import esegui_comando
    p, io, lei = tavolo()
    orso = in_cimitero(lei, ORSO)
    io[Zona.MANO].append(carta(ANIMATE))
    esegui_comando(p, UMANO, AI, f"gioca animate dead su {orso.id}")
    risolvi(p)
    assert orso in io[Zona.CAMPO]


def test_l_avversaria_rianima_la_creatura_migliore():
    p, io, lei = tavolo()
    p.attivo = p.priorita = 1
    in_cimitero(io, ORSO)
    djinn = in_cimitero(io, MAHAMOTI)  # anche dal cimitero avversario
    lei[Zona.MANO].append(carta(ANIMATE))
    avversaria.agisci(p, AI)
    risolvi(p)
    assert djinn in lei[Zona.CAMPO]


# ---------------------------------------------------------------------------------------------- Bazaar of Baghdad

def test_bazaar_pesca_due_e_scarta_tre():
    p, io, lei = tavolo()
    bazaar = in_campo(io, BAZAAR)
    mano = [carta(ORSO) for _ in range(2)]
    io[Zona.MANO].extend(mano)
    ab = next(a for a in analizza_abilita(bazaar) if a.tipo == "bazar")
    azioni.attiva(p, UMANO, bazaar, ab)
    risolvi(p)
    assert len(io[Zona.MANO]) == 4
    for _ in range(3):
        assert p.scelta and p.scelta.tipo == "scegli" and p.scelta.giocatore == UMANO
        azioni.rispondi_scegli(p, UMANO, next(iter(p.scelta.dati["carte"])))
    assert p.scelta is None and len(io[Zona.MANO]) == 1 and len(io[Zona.CIMITERO]) == 3
    assert bazaar.tappata


def test_bazaar_con_poche_carte_scarta_quelle_che_ha():
    p, io, lei = tavolo()
    io[Zona.GRIMORIO].clear()
    io[Zona.GRIMORIO].append(carta(ORSO))
    bazaar = in_campo(io, BAZAAR)
    ab = analizza_abilita(bazaar)[0]
    azioni.attiva(p, UMANO, bazaar, ab)
    risolvi(p)
    assert not io[Zona.MANO] and len(io[Zona.CIMITERO]) == 1


def test_l_avversaria_con_bazaar_scarta_le_creature_grosse_da_rianimare():
    p, io, lei = tavolo()
    p.attivo = p.priorita = 1
    bazaar = in_campo(lei, BAZAAR)
    lei[Zona.MANO].extend([carta(ANIMATE), carta(("Island", "Basic Land — Island", "", None, None, ""))])
    lei[Zona.GRIMORIO].extend([carta(MAHAMOTI), carta(ORSO)])
    ab = analizza_abilita(bazaar)[0]
    azioni.attiva(p, AI, bazaar, ab)
    risolvi(p)
    nomi = [c.nome for c in lei[Zona.CIMITERO]]
    assert "Mahamoti Djinn" in nomi and "Animate Dead" in [c.nome for c in lei[Zona.MANO]]


# ------------------------------------------------------------------------------------------- Rasputin Dreamweaver

def test_rasputin_entra_con_sette_segnalini_sogno():
    p, io, lei = tavolo(("Tundra", "Land — Plains Island"))
    r = carta(RASPUTIN)
    io[Zona.MANO].append(r)
    io[Zona.CAMPO].extend([carta(SOL_RING), carta(SOL_RING)])
    azioni.lancia(p, UMANO, r)
    risolvi(p)
    assert r in io[Zona.CAMPO] and r.sogni == 7


def test_i_segnalini_sogno_danno_mana_anche_appena_entrato():
    p, io, lei = tavolo()
    r = in_campo(io, RASPUTIN)
    r.sogni, r.entrata_nel_turno, r.tappata = 3, p.turno, True
    fonti = [f for f in fonti_di_mana(p, UMANO) if f.carta is r]
    assert len(fonti) == 3
    azioni.tappa(p, UMANO, r)
    assert r.sogni == 2 and io.riserva["C"] == 1
    # pagano anche un costo: Sol Ring ({1}) con un segnalino, senza toccare le terre
    for t in io[Zona.CAMPO]:
        t.tappata = True
    ring = carta(SOL_RING)
    io[Zona.MANO].append(ring)
    io.riserva["C"] = 0
    azioni.lancia(p, UMANO, ring)
    assert r.sogni == 1


def test_lo_scudo_previene_un_danno():
    p, io, lei = tavolo(("Volcanic Island", "Land — Mountain Island"))
    r = in_campo(io, RASPUTIN)
    r.sogni = 2
    scudo = next(a for a in analizza_abilita(r) if a.tipo == "previeni")
    azioni.attiva(p, UMANO, r, scudo)
    risolvi(p)
    assert r.sogni == 1 and r.scudi_danno == 1
    bolt = carta(BOLT)
    lei[Zona.MANO].append(bolt)
    p.priorita = 1
    azioni.lancia(p, AI, bolt, [f"carta:{r.id}"])
    risolvi(p)
    assert r in io[Zona.CIMITERO]  # 3 danni, 1 prevenuto: 2 bastano per una 4/1
    r2 = in_campo(io, RASPUTIN)
    r2.scudi_danno = 1
    azioni.danni_a_creatura(p, carta(BOLT), r2, 1)
    assert r2.danni == 0 and r2.scudi_danno == 0


def test_senza_segnalini_niente_scudo():
    p, io, lei = tavolo()
    r = in_campo(io, RASPUTIN)
    r.sogni = 0
    scudo = next(a for a in analizza_abilita(r) if a.tipo == "previeni")
    with pytest.raises(AzioneIllegale):
        azioni.attiva(p, UMANO, r, scudo)


def _al_mantenimento(p, chi):
    p.attivo = p.priorita = 0 if chi == UMANO else 1
    p.fase = Fase.STAP
    azioni._automatismi_fase(p)
    p.fase = Fase.MANTENIMENTO
    azioni._automatismi_fase(p)
    risolvi(p)


def test_un_segnalino_nel_mantenimento_se_era_stappato():
    p, io, lei = tavolo()
    r = in_campo(io, RASPUTIN)
    r.sogni = 5
    _al_mantenimento(p, UMANO)
    assert r.sogni == 6
    r.tappata = True  # ha attaccato: il turno dopo parte tappato
    _al_mantenimento(p, UMANO)
    assert r.sogni == 6
    r.sogni = 7
    _al_mantenimento(p, UMANO)
    assert r.sogni == 7  # al massimo sette


def test_l_avversaria_alza_gli_scudi_in_combattimento():
    p, io, lei = tavolo()
    r = in_campo(lei, RASPUTIN)
    r.sogni = 3
    orso = in_campo(io, ORSO)
    p.fase = Fase.COMBATTIMENTO
    p.combattimento = None
    from app.engine import combattimento
    combattimento.inizia(p)
    combattimento.dichiara_attaccanti(p, UMANO, [orso])
    p.combattimento.bloccanti_dichiarati = True
    p.combattimento.attesa_bloccanti = False
    p.combattimento.blocchi = {orso.id: [r.id]}
    p.priorita = 1
    assert avversaria.scudo_da_alzare(p, AI) is not None  # l'orso fa 2 danni, Rasputin ha 1 di costituzione
    avversaria.agisci(p, AI)
    avversaria.agisci(p, AI)
    assert r.sogni == 1  # due scudi in pila, non di più
    assert avversaria.scudo_da_alzare(p, AI) is None


def test_l_avversaria_non_spreca_gli_scudi_se_non_bastano():
    p, io, lei = tavolo()
    r = in_campo(lei, RASPUTIN)
    r.sogni = 1
    bolt = carta(BOLT)
    io[Zona.MANO].append(bolt)
    io[Zona.CAMPO].append(carta(("Mountain", "Basic Land — Mountain", "", None, None, "")))
    azioni.lancia(p, UMANO, bolt, [f"carta:{r.id}"])
    p.priorita = 1
    assert avversaria.scudo_da_alzare(p, AI) is None


# ----------------------------------------------------------------------------------- Triskelion che sta per andarsene

def test_triskelion_spara_i_segnalini_contro_divine_offering():
    p, io, lei = tavolo(("Tundra", "Land — Plains Island"))
    trisk = in_campo(lei, TRISKELION)
    trisk.segnalini = 3
    orso = in_campo(io, ORSO)
    offering = carta(("Divine Offering", "Instant", "{1}{W}", None, None,
                      "Destroy target artifact. You gain life equal to its mana value."))
    io[Zona.MANO].append(offering)
    azioni.lancia(p, UMANO, offering, [f"carta:{trisk.id}"])
    p.priorita = 1
    for _ in range(3):
        avversaria.agisci(p, AI)
    assert trisk.segnalini == 0
    bersagli = [o.bersagli[0] for o in p.pila if o.abilita]
    assert bersagli.count(f"carta:{orso.id}") == 2 and bersagli.count(f"giocatore:{UMANO}") == 1
    risolvi(p)
    assert orso in io[Zona.CIMITERO] and io.vita == 19 + 6  # 1 in faccia, poi +6 da Divine Offering
    assert trisk in lei[Zona.CIMITERO]


def test_triskelion_spara_anche_se_distruggono_il_suo_animate_dead():
    p, io, lei = tavolo(("Scrubland", "Land — Plains Swamp"))
    trisk = in_cimitero(lei, TRISKELION)
    animate = carta(ANIMATE)
    lei[Zona.MANO].append(animate)
    p.attivo = p.priorita = 1
    azioni.lancia(p, AI, animate, [f"cimitero:{trisk.id}"])
    risolvi(p)
    p.attivo = p.priorita = 0
    disenchant = carta(DISENCHANT)
    io[Zona.MANO].append(disenchant)
    azioni.lancia(p, UMANO, disenchant, [f"carta:{animate.id}"])
    p.priorita = 1
    avversaria.agisci(p, AI)
    assert trisk.segnalini == 2


def test_triskelion_tranquillo_non_spara():
    p, io, lei = tavolo()
    trisk = in_campo(lei, TRISKELION)
    trisk.segnalini = 3
    in_campo(io, ORSO)
    p.attivo, p.priorita = 0, 1
    assert avversaria.spara_i_segnalini(p, AI) is None


# ----------------------------------------------------------------------------------------------------- Karakas

def test_karakas_rimanda_in_mano_una_leggendaria():
    p, io, lei = tavolo()
    karakas = in_campo(io, KARAKAS)
    r = in_campo(lei, RASPUTIN)
    orso = in_campo(lei, ORSO)
    ab = next(a for a in analizza_abilita(karakas) if a.tipo == "rimbalza")
    with pytest.raises(AzioneIllegale):
        azioni.attiva(p, UMANO, karakas, ab, [f"carta:{orso.id}"])
    azioni.attiva(p, UMANO, karakas, ab, [f"carta:{r.id}"])
    risolvi(p)
    assert r in lei[Zona.MANO] and karakas.tappata


def test_karakas_da_anche_mana_bianco():
    p, io, lei = tavolo()
    karakas = in_campo(io, KARAKAS)
    assert mana.mana_prodotto(karakas).colori == "W"


def test_rimbalzare_una_creatura_rianimata_manda_l_aura_al_cimitero():
    p, io, lei = tavolo()
    r = in_cimitero(io, RASPUTIN)
    animate = carta(ANIMATE)
    io[Zona.MANO].append(animate)
    azioni.lancia(p, UMANO, animate, [f"cimitero:{r.id}"])
    risolvi(p)
    assert r.sogni == 7
    azioni.torna_in_mano(p, r)
    azioni.azioni_di_stato(p)
    assert r in io[Zona.MANO] and animate in io[Zona.CIMITERO] and r.sogni == 0


# ---------------------------------------------------------------------------------------------- All Hallow's Eve

def test_all_hallows_eve_dopo_due_mantenimenti_riporta_tutte_le_creature():
    p, io, lei = tavolo()
    eve = carta(ALL_HALLOWS)
    io[Zona.MANO].append(eve)
    djinn = in_cimitero(io, MAHAMOTI)
    orso = in_cimitero(lei, ORSO)
    azioni.lancia(p, UMANO, eve)
    risolvi(p)
    assert eve in io[Zona.RIMOSSE] and eve.urla == 2
    _al_mantenimento(p, AI)  # il mantenimento dell'avversaria non conta
    assert eve.urla == 2
    _al_mantenimento(p, UMANO)
    assert eve.urla == 1 and djinn in io[Zona.CIMITERO]
    _al_mantenimento(p, UMANO)
    assert eve in io[Zona.CIMITERO]
    assert djinn in io[Zona.CAMPO] and orso in lei[Zona.CAMPO]  # ognuno le sue


def test_la_vista_segnala_le_riesumazioni_per_l_animazione():
    p, io, lei = tavolo()
    djinn = in_cimitero(lei, MAHAMOTI)
    animate = carta(ANIMATE)
    io[Zona.MANO].append(animate)
    azioni.lancia(p, UMANO, animate, [f"cimitero:{djinn.id}"])
    risolvi(p)
    riesumazioni = vista(p)["riesumazioni"]
    assert [(r["fonte"], r["creature"]) for r in riesumazioni] == [("Animate Dead", [djinn.id])]
