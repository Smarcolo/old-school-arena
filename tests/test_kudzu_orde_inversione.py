"""Carte del mazzo verde-nero di Marco (2026-11-07): Kudzu, Demonic Hordes, Dark Heart of the Wood, Reverse Damage e
Sindbad. Testi Oracle come nel database (Scryfall)."""
from app.api.main import UMANO, vista
from app.cards import mazzi
from app.engine import azioni, combattimento
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import puo_lanciare
from app.engine.zone import Zona

AI = "Avversaria"
KUDZU = Carta("Kudzu", "Enchantment — Aura", "{1}{G}{G}", None, None,
              "Enchant land\nWhen enchanted land becomes tapped, destroy it. That land's controller may attach this "
              "Aura to a land of their choice.")
ORDE = ("Demonic Hordes", "Creature — Demon", "{3}{B}{B}{B}", 5, 5,
        "{T}: Destroy target land.\nAt the beginning of your upkeep, unless you pay {B}{B}{B}, tap Demonic Hordes and "
        "sacrifice a land of an opponent's choice.")
CUORE = ("Dark Heart of the Wood", "Enchantment", "{B}{G}", None, None, "Sacrifice a Forest: You gain 3 life.")
INVERSIONE = ("Reverse Damage", "Instant", "{1}{W}{W}", None, None,
              "The next time a source of your choice would deal damage to you this turn, prevent that damage. You gain "
              "life equal to the damage prevented this way.")
SINDBAD = ("Sindbad", "Creature — Human", "{1}{U}", 1, 1,
           "{T}: Draw a card and reveal it. If it isn't a land card, discard it.")
BOLT = ("Lightning Bolt", "Instant", "{R}", None, None, "Lightning Bolt deals 3 damage to any target.")


def terra(n, tipo=None):
    return Carta(n, tipo or f"Basic Land — {n}")


def carta(dati):
    c = Carta(*dati)
    c.entrata_nel_turno = 0
    return c


def kudzu():
    return Carta(KUDZU.nome, KUDZU.tipo, KUDZU.costo, None, None, KUDZU.testo)


def tavolo():
    p = nuova_partita({UMANO: [terra("Forest") for _ in range(20)], AI: [terra("Swamp") for _ in range(20)]}, seed=3)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    io[Zona.MANO].clear()
    lei[Zona.MANO].clear()
    return p, io, lei


def risolvi(p):
    for _ in range(30):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def test_le_carte_non_danno_piu_avvisi_nel_mazzo():
    for dati in (ORDE, CUORE, INVERSIONE, SINDBAD):
        assert mazzi._limiti_motore(Carta(*dati)) is None, dati[0]
    assert mazzi._limiti_motore(kudzu()) is None


# --- Kudzu ---------------------------------------------------------------------------------------

def _kudzu_in_campo(p, io, lei, su):
    k = kudzu()
    io[Zona.CAMPO].extend([terra("Forest") for _ in range(3)])
    io[Zona.MANO].append(k)
    azioni.lancia(p, UMANO, k, [f"carta:{su.id}"])
    risolvi(p)
    return k


def test_kudzu_si_lancia_su_una_terra_e_resta_in_campo():
    p, io, lei = tavolo()
    savana = terra("Bayou", "Land — Swamp Forest")
    lei[Zona.CAMPO].append(savana)
    assert puo_lanciare(p, UMANO, kudzu(), None) is not None  # non in mano
    k = _kudzu_in_campo(p, io, lei, savana)
    assert k in io[Zona.CAMPO] and k.attaccata_a == savana.id
    azioni.azioni_di_stato(p)
    assert k in io[Zona.CAMPO]  # una terra va bene: non è «senza creatura»


def test_kudzu_non_si_lancia_su_una_creatura():
    p, io, lei = tavolo()
    orso = carta(("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2, ""))
    lei[Zona.CAMPO].append(orso)
    io[Zona.CAMPO].extend([terra("Forest") for _ in range(3)])
    k = kudzu()
    io[Zona.MANO].append(k)
    assert puo_lanciare(p, UMANO, k, [f"carta:{orso.id}"])


def test_kudzu_quando_lei_tappa_la_terra_la_distrugge_e_l_ai_lo_sposta_su_una_tua():
    p, io, lei = tavolo()
    bayou = terra("Bayou", "Land — Swamp Forest")
    lei[Zona.CAMPO].append(bayou)
    k = _kudzu_in_campo(p, io, lei, bayou)
    p.attivo = p.priorita = 1  # turno di lei
    azioni.tappa(p, AI, bayou, "B")
    assert p.pila and p.pila[-1].innesco.effetto == "kudzu"
    risolvi(p)
    assert bayou in lei[Zona.CIMITERO]
    mia = p.trova_in_campo(k.attaccata_a)
    assert k in io[Zona.CAMPO] and mia and mia[0] is io  # l'AI lo sposta su una terra tua, mai su una sua


def test_kudzu_sulla_tua_terra_scegli_dove_spostarlo_o_nessuna():
    p, io, lei = tavolo()
    mia = terra("Forest")
    io[Zona.CAMPO].append(mia)
    palude = terra("Swamp")
    lei[Zona.CAMPO].append(palude)
    k = _kudzu_in_campo(p, io, lei, mia)
    mia.tappata = False  # forse usata per pagare Kudzu stesso
    azioni.tappa(p, UMANO, mia, "G")
    risolvi(p)
    assert mia in io[Zona.CIMITERO]
    assert p.scelta and p.scelta.tipo == "scegli" and "nessuna" in p.scelta.dati["carte"]
    assert k in io[Zona.CAMPO]  # mentre scegli non va al cimitero
    assert vista(p)["scelta"]["carte"]
    azioni.rispondi_scegli(p, UMANO, palude.id)
    assert k.attaccata_a == palude.id and k in io[Zona.CAMPO]


def test_kudzu_nessuna_va_al_cimitero():
    p, io, lei = tavolo()
    mia = terra("Forest")
    io[Zona.CAMPO].append(mia)
    lei[Zona.CAMPO].append(terra("Swamp"))
    k = _kudzu_in_campo(p, io, lei, mia)
    mia.tappata = False  # forse usata per pagare Kudzu stesso
    azioni.tappa(p, UMANO, mia, "G")
    risolvi(p)
    azioni.rispondi_scegli(p, UMANO, "nessuna")
    assert p.scelta is None and k in io[Zona.CIMITERO]


def test_kudzu_tappando_per_una_magia_l_innesco_si_risolve_prima():
    p, io, lei = tavolo()
    bayou = terra("Bayou", "Land — Swamp Forest")
    io[Zona.CAMPO].append(bayou)
    lei[Zona.CAMPO].append(terra("Swamp"))
    _kudzu_in_campo(p, io, lei, bayou)  # sopra le tre Forest usate per Kudzu stesso
    for c in io[Zona.CAMPO]:
        if c is not bayou:
            c.tappata = True
    orso = carta(("Grizzly Bears", "Creature — Bear", "{G}", 2, 2, ""))
    io[Zona.MANO].append(orso)
    azioni.lancia(p, UMANO, orso)
    assert p.pila[-1].innesco and p.pila[0].carta is orso


# --- Demonic Hordes ------------------------------------------------------------------------------

def test_orde_distruggono_una_terra():
    p, io, lei = tavolo()
    orde = carta(ORDE)
    io[Zona.CAMPO].append(orde)
    palude = terra("Swamp")
    lei[Zona.CAMPO].append(palude)
    ab = analizza_abilita(orde)[0]
    azioni.attiva(p, UMANO, orde, ab, [f"carta:{palude.id}"])
    risolvi(p)
    assert palude in lei[Zona.CIMITERO] and orde.tappata


def _mantenimento_con_orde(chi_controlla):
    p, io, lei = tavolo()
    orde = carta(ORDE)
    g = io if chi_controlla == UMANO else lei
    g[Zona.CAMPO].append(orde)
    g[Zona.CAMPO].extend([terra("Swamp") for _ in range(2)] + [terra("Badlands", "Land — Swamp Mountain")])
    p.attivo = p.priorita = 0 if chi_controlla == UMANO else 1
    p.fase = Fase.MANTENIMENTO
    azioni.metti_inneschi(p, "mantenimento")
    risolvi(p)
    return p, io, lei, orde


def test_orde_pagando_BBB_restano_stappate():
    p, io, lei, orde = _mantenimento_con_orde(UMANO)
    assert p.scelta and p.scelta.tipo == "paga" and p.scelta.costo == "{B}{B}{B}"
    azioni.rispondi_scelta(p, UMANO, True)
    assert not orde.tappata and sum(c.is_terra for c in io[Zona.CAMPO]) == 3


def test_orde_senza_pagare_si_tappano_e_l_ai_sceglie_la_tua_terra_migliore():
    p, io, lei, orde = _mantenimento_con_orde(UMANO)
    azioni.rispondi_scelta(p, UMANO, False)
    assert orde.tappata
    assert any(c.nome == "Badlands" for c in io[Zona.CIMITERO])  # la non base, scelta dall'avversaria


def test_orde_dell_ai_senza_mana_scegli_tu_la_sua_terra():
    p, io, lei, orde = _mantenimento_con_orde(AI)
    azioni.rispondi_scelta(p, AI, False)
    assert orde.tappata
    assert p.scelta and p.scelta.giocatore == UMANO and p.scelta.dati["azione"] == "sacrifica_scelta_avversario"
    badlands = next(c for c in lei[Zona.CAMPO] if c.nome == "Badlands")
    azioni.rispondi_scegli(p, UMANO, badlands.id)
    assert badlands in lei[Zona.CIMITERO]


def test_orde_dell_ai_paga_se_puo():
    from app.ai import avversaria
    p, io, lei, orde = _mantenimento_con_orde(AI)
    avversaria.decidi_scelta(p, AI)
    assert not orde.tappata and p.scelta is None


# --- Dark Heart of the Wood ----------------------------------------------------------------------

def test_cuore_sacrifica_una_foresta_tappata_e_da_3_vite():
    p, io, lei = tavolo()
    cuore = carta(CUORE)
    stappata, tappata, palude = terra("Forest"), terra("Forest"), terra("Swamp")
    tappata.tappata = True
    io[Zona.CAMPO].extend([cuore, stappata, tappata, palude])
    ab = analizza_abilita(cuore)[0]
    assert ab.sacrifica_tipo == "foresta"
    azioni.attiva(p, UMANO, cuore, ab)
    risolvi(p)
    assert io.vita == 23 and tappata in io[Zona.CIMITERO] and stappata in io[Zona.CAMPO]


def test_cuore_senza_foreste_non_si_attiva():
    from app.engine.validazione import puo_attivare
    p, io, lei = tavolo()
    cuore = carta(CUORE)
    io[Zona.CAMPO].extend([cuore, terra("Swamp")])
    assert "Foresta" in puo_attivare(p, UMANO, cuore, analizza_abilita(cuore)[0])


def test_cuore_l_ai_lo_usa_per_non_morire_al_bolt():
    from app.ai import politiche
    p, io, lei = tavolo()
    cuore = carta(CUORE)
    lei[Zona.CAMPO].extend([cuore, terra("Forest")])
    lei.vita = 3
    assert politiche.scegli_abilita(p, AI) is None or p.giocatore_con_priorita.nome != AI
    bolt = carta(BOLT)
    io[Zona.MANO].append(bolt)
    io[Zona.CAMPO].append(terra("Mountain"))
    azioni.lancia(p, UMANO, bolt, [f"giocatore:{AI}"])
    azioni.passa_priorita(p, UMANO)
    scelta = politiche.scegli_abilita(p, AI)
    assert scelta and scelta[0] is cuore


# --- Reverse Damage ------------------------------------------------------------------------------

def test_inversione_contro_un_bolt_in_pila():
    p, io, lei = tavolo()
    p.attivo = p.priorita = 1
    bolt = carta(BOLT)
    lei[Zona.MANO].append(bolt)
    lei[Zona.CAMPO].append(terra("Mountain"))
    inv = carta(INVERSIONE)
    io[Zona.MANO].append(inv)
    io[Zona.CAMPO].extend([terra("Plains") for _ in range(3)])
    azioni.lancia(p, AI, bolt, [f"giocatore:{UMANO}"])
    azioni.passa_priorita(p, AI)
    azioni.lancia(p, UMANO, inv)
    risolvi(p)  # Reverse Damage si risolve: con una sola fonte possibile (il Bolt) la sceglie da sola
    if p.scelta:
        azioni.rispondi_scegli(p, UMANO, bolt.id)
    risolvi(p)
    assert io.vita == 23


def test_inversione_in_combattimento_e_una_volta_sola():
    p, io, lei = tavolo()
    p.attivo = p.priorita = 1
    p.fase = Fase.COMBATTIMENTO
    djinn = carta(("Juzam Djinn", "Creature — Djinn", "{2}{B}{B}", 5, 5, ""))
    orso = carta(("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2, ""))
    lei[Zona.CAMPO].extend([djinn, orso])
    inv = carta(INVERSIONE)
    io[Zona.MANO].append(inv)
    io[Zona.CAMPO].extend([terra("Plains") for _ in range(3)])
    p.combattimento = combattimento.Combattimento()
    combattimento.dichiara_attaccanti(p, AI, [djinn, orso])
    azioni.passa_priorita(p, AI)
    azioni.lancia(p, UMANO, inv)
    risolvi(p)
    assert p.scelta and p.scelta.dati["azione"] == "inversione"
    azioni.rispondi_scegli(p, UMANO, djinn.id)
    for _ in range(10):
        if p.combattimento is None or p.combattimento.danni_inflitti:
            break
        if combattimento.deve_dichiarare_bloccanti(p, UMANO):
            combattimento.dichiara_bloccanti(p, UMANO, [])
        else:
            azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert io.vita == 20 + 5 - 2
    assert io.inversioni == []


def test_inversione_svanisce_a_fine_turno():
    p, io, lei = tavolo()
    io.inversioni = ["qualcosa"]
    p.fase = Fase.FINALE
    azioni.passa_fase(p)
    assert io.inversioni == []


def test_inversione_l_ai_la_lancia_contro_un_bolt():
    from app.ai import politiche
    p, io, lei = tavolo()
    inv = carta(INVERSIONE)
    lei[Zona.MANO].append(inv)
    lei[Zona.CAMPO].extend([terra("Plains") for _ in range(3)])
    bolt = carta(BOLT)
    io[Zona.MANO].append(bolt)
    io[Zona.CAMPO].append(terra("Mountain"))
    azioni.lancia(p, UMANO, bolt, [f"giocatore:{AI}"])
    azioni.passa_priorita(p, UMANO)
    scelta = politiche.scegli_magia(p, AI)
    assert scelta and scelta[0] is inv
    azioni.lancia(p, AI, inv)
    risolvi(p)
    assert lei.vita == 23


# --- Sindbad -------------------------------------------------------------------------------------

def test_sindbad_tiene_le_terre_e_scarta_il_resto():
    p, io, lei = tavolo()
    sindbad = carta(SINDBAD)
    io[Zona.CAMPO].append(sindbad)
    ab = analizza_abilita(sindbad)[0]
    assert ab.tipo == "sindbad"
    io[Zona.GRIMORIO].append(terra("Island"))
    azioni.attiva(p, UMANO, sindbad, ab)
    risolvi(p)
    assert [c.nome for c in io[Zona.MANO]] == ["Island"]
    sindbad.tappata = False
    io[Zona.GRIMORIO].append(carta(BOLT))
    azioni.attiva(p, UMANO, sindbad, ab)
    risolvi(p)
    assert [c.nome for c in io[Zona.MANO]] == ["Island"] and io[Zona.CIMITERO][-1].nome == "Lightning Bolt"


# --- Circle of Protection ------------------------------------------------------------------------

def _cop(colore="Red", costo="{1}"):
    sorgente = "an artifact" if colore == "Artifacts" else f"a {colore.lower()}"
    return carta((f"Circle of Protection: {colore}", "Enchantment", "{1}{W}", None, None,
                  f"{costo}: The next time {sorgente} source of your choice would deal damage to you this turn, "
                  "prevent that damage."))


def test_circolo_rosso_previene_un_bolt_senza_guadagnare_vita():
    p, io, lei = tavolo()
    p.attivo = p.priorita = 1
    bolt = carta(BOLT)
    lei[Zona.MANO].append(bolt)
    lei[Zona.CAMPO].append(terra("Mountain"))
    cop = _cop()
    io[Zona.CAMPO].extend([cop, terra("Plains")])
    azioni.lancia(p, AI, bolt, [f"giocatore:{UMANO}"])
    azioni.passa_priorita(p, AI)
    ab = analizza_abilita(cop)[0]
    assert ab.tipo == "circolo" and ab.tipo_animato == "R"
    azioni.attiva(p, UMANO, cop, ab)
    risolvi(p)
    assert io.vita == 20


def test_circolo_sceglie_solo_fonti_del_suo_colore():
    p, io, lei = tavolo()
    p.attivo = p.priorita = 1
    p.fase = Fase.COMBATTIMENTO
    djinn = carta(("Juzam Djinn", "Creature — Djinn", "{2}{B}{B}", 5, 5, ""))
    orso = carta(("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2, ""))
    orco = carta(("Hill Giant", "Creature — Giant", "{3}{R}", 3, 3, ""))
    lei[Zona.CAMPO].extend([djinn, orso, orco])
    cop = _cop("Black")
    io[Zona.CAMPO].extend([cop, terra("Plains")])
    p.combattimento = combattimento.Combattimento()
    combattimento.dichiara_attaccanti(p, AI, [djinn, orso, orco])
    azioni.passa_priorita(p, AI)
    azioni.attiva(p, UMANO, cop, analizza_abilita(cop)[0])
    risolvi(p)  # una sola fonte nera: scelta da sola
    assert io.circoli == [djinn.id]
    for _ in range(10):
        if p.combattimento is None or p.combattimento.danni_inflitti:
            break
        if combattimento.deve_dichiarare_bloccanti(p, UMANO):
            combattimento.dichiara_bloccanti(p, UMANO, [])
        else:
            azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert io.vita == 20 - 2 - 3


def test_circolo_artefatti():
    from app.engine.azioni import fonte_del_colore
    cop = _cop("Artifacts", "{2}")
    ab = analizza_abilita(cop)[0]
    assert ab.tipo_animato == "A" and ab.costo_mana == "{2}"
    assert fonte_del_colore(Carta("Juggernaut", "Artifact Creature — Juggernaut", "{4}", 5, 3), "A")


def test_circolo_l_ai_lo_usa_contro_il_bolt():
    from app.ai import politiche
    p, io, lei = tavolo()
    cop = _cop()
    lei[Zona.CAMPO].extend([cop, terra("Plains")])
    bolt = carta(BOLT)
    io[Zona.MANO].append(bolt)
    io[Zona.CAMPO].append(terra("Mountain"))
    assert politiche.scegli_abilita(p, AI) is None
    azioni.lancia(p, UMANO, bolt, [f"giocatore:{AI}"])
    azioni.passa_priorita(p, UMANO)
    scelta = politiche.scegli_abilita(p, AI)
    assert scelta and scelta[0] is cop
    azioni.attiva(p, AI, cop, scelta[1])
    assert politiche.scegli_abilita(p, AI) is None  # una volta basta
    risolvi(p)
    assert lei.vita == 20
