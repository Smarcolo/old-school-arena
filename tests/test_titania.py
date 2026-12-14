"""Titania's Song (richiesta del 2026-11-20, «implementa titania»). Testo Oracle come nel database carte: «Each
noncreature artifact loses all abilities and becomes an artifact creature with power and toughness each equal to its
mana value. If this enchantment leaves the battlefield, this effect continues until end of turn.»"""
from app.ai import avversaria
from app.api.main import UMANO
from app.cards import mazzi
from app.engine import azioni, combattimento, mana, speciali, statici
from app.engine.abilita import analizza_abilita
from app.engine.inneschi import analizza_inneschi
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import fonti_di_mana
from app.engine.zone import Zona

AI = "Avversaria"
CANZONE = ("Titania's Song", "Enchantment", "{3}{G}", None, None,
           "Each noncreature artifact loses all abilities and becomes an artifact creature with power and toughness "
           "each equal to its mana value. If Titania's Song leaves the battlefield, this effect continues until end "
           "of turn.")
MOX = ("Mox Emerald", "Artifact", "{0}", None, None, "{T}: Add {G}.")
SOL_RING = ("Sol Ring", "Artifact", "{1}", None, None, "{T}: Add {C}{C}.")
ICY = ("Icy Manipulator", "Artifact", "{4}", None, None, "{1}, {T}: Tap target artifact, creature, or land.")
VAULT = ("Time Vault", "Artifact", "{2}", None, None,
         "Time Vault enters the battlefield tapped.\nTime Vault doesn't untap during your untap step.\n"
         "If you would begin your turn while Time Vault is tapped, you may skip that turn instead. If you do, untap "
         "Time Vault.\n{T}: Take an extra turn after this one. Activate only if Time Vault is untapped.")
HOWLING = ("Howling Mine", "Artifact", "{2}", None, None,
           "At the beginning of each player's draw step, if Howling Mine is untapped, that player draws an "
           "additional card.")
JUGGERNAUT = ("Juggernaut", "Artifact Creature — Juggernaut", "{4}", 5, 3,
              "Juggernaut attacks each combat if able.\nJuggernaut can't be blocked by Walls.")


def carta(dati):
    c = Carta(*dati)
    c.entrata_nel_turno = 0
    return c


def terra(n="Forest"):
    return carta((n, f"Basic Land — {n}", "", None, None, ""))


def tavolo():
    p = nuova_partita({UMANO: [terra() for _ in range(20)], AI: [terra() for _ in range(20)]}, seed=5)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    for g in (io, lei):
        g[Zona.MANO].clear()
        g[Zona.CAMPO].extend(terra() for _ in range(4))
    return p, io, lei


def risolvi(p):
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def in_campo_con_canzone(p, io, *carte):
    io[Zona.CAMPO].extend(carte)
    canzone = carta(CANZONE)
    io[Zona.MANO].append(canzone)
    azioni.lancia(p, UMANO, canzone)
    risolvi(p)
    return canzone


def test_artefatti_diventano_creature_e_i_mox_muoiono():
    p, io, lei = tavolo()
    mox, sol, icy = carta(MOX), carta(SOL_RING), carta(ICY)
    lei[Zona.CAMPO].append(icy)
    in_campo_con_canzone(p, io, mox, sol)
    assert mox in io[Zona.CIMITERO]  # 0/0
    assert sol.is_creatura and (sol.forza_attuale, sol.costituzione_attuale) == (1, 1)
    assert icy.is_creatura and (icy.forza_attuale, icy.costituzione_attuale) == (4, 4)
    assert "Artifact Creature" in icy.tipo_attuale


def test_perdono_tutte_le_abilita():
    p, io, lei = tavolo()
    sol, icy, miniera = carta(SOL_RING), carta(ICY), carta(HOWLING)
    lei[Zona.CAMPO].append(icy)
    in_campo_con_canzone(p, io, sol, miniera)
    assert mana.mana_prodotto(sol) is None and all(f.carta is not sol for f in fonti_di_mana(p, UMANO))
    sol.tappata = False  # la canzone si è pagata con Sol Ring (il generico prima con le fonti incolori)
    azioni.tappa(p, UMANO, sol)
    assert sum(io.riserva.values()) == 0
    assert analizza_abilita(icy) == [] and analizza_inneschi(miniera) == []


def test_time_vault_si_stappa():
    p, io, _ = tavolo()
    vault = carta(VAULT)
    vault.tappata = True
    in_campo_con_canzone(p, io, vault)
    assert not speciali.resta_tappata(p, vault)
    assert (vault.forza_attuale, vault.costituzione_attuale) == (2, 2)


def test_le_creature_artefatto_non_cambiano():
    p, io, _ = tavolo()
    jugg = carta(JUGGERNAUT)
    in_campo_con_canzone(p, io, jugg)
    assert (jugg.forza_attuale, jugg.costituzione_attuale) == (5, 3) and speciali.deve_attaccare(jugg)


def test_l_artefatto_animato_attacca():
    p, io, lei = tavolo()
    icy = carta(ICY)
    in_campo_con_canzone(p, io, icy)
    p.fase = Fase.COMBATTIMENTO
    combattimento.inizia(p)
    assert combattimento.puo_attaccare(p, UMANO, icy) is None
    combattimento.dichiara_attaccanti(p, UMANO, [icy])
    while p.fase == Fase.COMBATTIMENTO:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert lei.vita == 16


def test_mox_lanciato_dopo_muore():
    p, io, _ = tavolo()
    in_campo_con_canzone(p, io)
    mox = carta(MOX)
    io[Zona.MANO].append(mox)
    azioni.lancia(p, UMANO, mox)
    risolvi(p)
    assert mox in io[Zona.CIMITERO]


def test_dura_fino_a_fine_turno_dopo_che_se_ne_va():
    p, io, _ = tavolo()
    sol = carta(SOL_RING)
    canzone = in_campo_con_canzone(p, io, sol)
    azioni.distruggi(p, canzone, "(prova)")
    azioni.azioni_di_stato(p)
    assert canzone in io[Zona.CIMITERO]
    assert sol.is_creatura and mana.mana_prodotto(sol) is None  # ancora in questo turno
    p.turno += 1
    azioni.azioni_di_stato(p)
    assert not sol.is_creatura and mana.mana_prodotto(sol) is not None


def test_l_analisi_del_mazzo_la_capisce():
    canzone = Carta(*CANZONE[:5], CANZONE[5].replace("If Titania's Song", "If this enchantment"))
    assert statici.riga_capita(canzone, canzone.testo)
    assert mazzi._limiti_motore(carta(CANZONE)) is None


def test_ai_la_lancia_contro_i_mox_non_contro_i_suoi():
    p, io, lei = tavolo()
    canzone = carta(CANZONE)
    io[Zona.CAMPO].extend([carta(MOX), carta(MOX)])
    assert avversaria.permanente_utile(p, AI, canzone)
    lei[Zona.CAMPO].extend(carta(MOX) for _ in range(3))
    assert not avversaria.permanente_utile(p, AI, canzone)


def test_ai_non_gioca_mox_sotto_la_canzone():
    p, io, lei = tavolo()
    in_campo_con_canzone(p, io)
    mox = carta(MOX)
    lei[Zona.MANO].append(mox)
    p.attivo = p.priorita = 1
    avversaria.agisci(p, AI)
    assert mox in lei[Zona.MANO]
    assert not avversaria.permanente_utile(p, AI, mox)
