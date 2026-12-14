"""Mazzo Land Destruction di Marco (2026-12-08, «certe carte come Blight non funzionano»): Blight, Evil Presence,
Cursed Land, Nether Void, Worms of the Earth, Dingus Egg, Winter Orb. Testi Oracle come nel database (Scryfall)."""
from app.ai import avversaria
from app.api.main import UMANO
from app.cards import mazzi
from app.engine import azioni, mana
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import AzioneIllegale, puo_giocare_terra
from app.engine.zone import Zona

import pytest

AI = "Avversaria"
BLIGHT = ("Blight", "Enchantment — Aura", "{B}{B}", None, None,
          "Enchant land\nWhen enchanted land becomes tapped, destroy it.")
PRESENZA = ("Evil Presence", "Enchantment — Aura", "{B}", None, None, "Enchant land\nEnchanted land is a Swamp.")
MALEDETTA = ("Cursed Land", "Enchantment — Aura", "{2}{B}{B}", None, None,
             "Enchant land\nAt the beginning of the upkeep of enchanted land's controller, this Aura deals 1 damage to "
             "that player.")
VUOTO = ("Nether Void", "World Enchantment", "{3}{B}", None, None,
         "Whenever a player casts a spell, counter it unless that player pays {3}.")
VERMI = ("Worms of the Earth", "Enchantment", "{2}{B}{B}{B}", None, None,
         "Players can't play lands.\nLands can't enter the battlefield.\nAt the beginning of each upkeep, any player "
         "may sacrifice two lands of their choice or have Worms of the Earth deal 5 damage to that player. If a player "
         "does either, destroy Worms of the Earth.")
UOVO = ("Dingus Egg", "Artifact", "{4}", None, None,
        "Whenever a land is put into a graveyard from the battlefield, Dingus Egg deals 2 damage to that land's "
        "controller.")
ORB = ("Winter Orb", "Artifact", "{2}", None, None,
       "As long as Winter Orb is untapped, players can't untap more than one land during their untap steps.")
STRIP = ("Strip Mine", "Land", "", None, None, "{T}: Add {C}.\n{T}, Sacrifice Strip Mine: Destroy target land.")
SINKHOLE = ("Sinkhole", "Sorcery", "{B}{B}", None, None, "Destroy target land.")
ORSO = ("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2, "")
BAYOU = ("Bayou", "Land — Swamp Forest", "", None, None, "({T}: Add {B} or {G}.)")
TUNDRA = ("Tundra", "Land — Plains Island", "", None, None, "({T}: Add {W} or {U}.)")


def terra(n, tipo=None):
    c = Carta(n, tipo or f"Basic Land — {n}")
    c.entrata_nel_turno = 0
    return c


def carta(dati):
    c = Carta(*dati)
    c.entrata_nel_turno = 0
    return c


def tavolo():
    p = nuova_partita({UMANO: [terra("Swamp") for _ in range(20)], AI: [terra("Island") for _ in range(20)]}, seed=3)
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


def lancia_aura(p, io, dati, su):
    aura = carta(dati)
    io[Zona.CAMPO].extend(terra("Swamp") for _ in range(4))
    io[Zona.MANO].append(aura)
    azioni.lancia(p, UMANO, aura, [f"carta:{su.id}"])
    risolvi(p)
    return aura


def al_turno_di_lei(p):
    """Dalla fase finale dell'umano al mantenimento dell'avversaria."""
    p.fase, p.attivo, p.priorita = Fase.FINALE, 0, 0
    azioni.passa_fase(p)


def test_nessuna_carta_del_mazzo_resta_senza_regole():
    for dati in (BLIGHT, PRESENZA, MALEDETTA, VUOTO, VERMI, UOVO, ORB):
        assert mazzi._limiti_motore(Carta(*dati)) is None, dati[0]


# --- Blight ---------------------------------------------------------------------------------------

def test_blight_distrugge_la_terra_quando_si_tappa():
    p, io, lei = tavolo()
    bayou = terra("Bayou", "Land — Swamp Forest")
    lei[Zona.CAMPO].append(bayou)
    blight = lancia_aura(p, io, BLIGHT, bayou)
    assert blight in io[Zona.CAMPO] and blight.attaccata_a == bayou.id
    p.attivo = p.priorita = 1
    azioni.tappa(p, AI, bayou, "G")
    assert lei.riserva.get("G") == 1  # il mana resta
    assert p.pila and p.pila[-1].innesco.effetto == "blight"
    risolvi(p)
    assert bayou in lei[Zona.CIMITERO]
    assert blight in io[Zona.CIMITERO]  # senza terra l'aura va al cimitero


# --- Evil Presence --------------------------------------------------------------------------------

def test_evil_presence_rende_la_terra_una_swamp():
    p, io, lei = tavolo()
    tundra, strip = carta(TUNDRA), carta(STRIP)
    lei[Zona.CAMPO].extend([tundra, strip])
    assert mana.mana_prodotto(tundra).colori == "WU"
    presenza = lancia_aura(p, io, PRESENZA, tundra)
    assert mana.mana_prodotto(tundra).colori == "B"
    assert "Swamp" in tundra.tipo_attuale and "Plains" not in tundra.tipo_attuale
    lancia_aura(p, io, PRESENZA, strip)
    assert analizza_abilita(strip) == []  # non può più distruggere terre
    assert mana.mana_prodotto(strip).colori == "B"
    azioni.distruggi(p, presenza, "(prova)")
    azioni.azioni_di_stato(p)
    assert mana.mana_prodotto(tundra).colori == "WU"


def test_l_ai_mette_evil_presence_sulla_terra_che_conta_non_su_una_swamp():
    p, io, lei = tavolo()
    palude, tundra = terra("Swamp"), carta(TUNDRA)
    io[Zona.CAMPO][:] = [palude, tundra]
    io[Zona.CIMITERO].append(carta(("Counterspell", "Instant", "{U}{U}", None, None, "Counter target spell.")))
    assert avversaria.bersaglio_aura(p, AI, carta(PRESENZA)) is tundra
    io[Zona.CAMPO][:] = [palude]
    assert avversaria.bersaglio_aura(p, AI, carta(PRESENZA)) is None


# --- Cursed Land ----------------------------------------------------------------------------------

def test_cursed_land_fa_un_danno_nel_mantenimento_di_chi_controlla_la_terra():
    p, io, lei = tavolo()
    isola = terra("Island")
    lei[Zona.CAMPO].append(isola)
    lancia_aura(p, io, MALEDETTA, isola)
    vita_mia = io.vita
    al_turno_di_lei(p)
    assert p.fase == Fase.MANTENIMENTO and p.giocatore_attivo is lei
    risolvi(p)
    assert lei.vita == 19 and io.vita == vita_mia


# --- Nether Void ----------------------------------------------------------------------------------

def test_nether_void_neutralizza_chi_non_paga_3():
    p, io, lei = tavolo()
    lei[Zona.CAMPO].append(carta(VUOTO))
    io[Zona.CAMPO].extend(terra("Forest") for _ in range(5))
    orso = carta(ORSO)
    io[Zona.MANO].append(orso)
    azioni.lancia(p, UMANO, orso)
    risolvi(p)
    assert p.scelta and p.scelta.giocatore == UMANO and "{3}" in p.scelta.costo
    azioni.rispondi_scelta(p, UMANO, False)
    assert orso in io[Zona.CIMITERO] and not p.pila


def test_nether_void_pagando_la_magia_si_risolve():
    p, io, lei = tavolo()
    lei[Zona.CAMPO].append(carta(VUOTO))
    io[Zona.CAMPO].extend(terra("Forest") for _ in range(5))
    orso = carta(ORSO)
    io[Zona.MANO].append(orso)
    azioni.lancia(p, UMANO, orso)
    risolvi(p)
    azioni.rispondi_scelta(p, UMANO, True)
    risolvi(p)
    assert orso in io[Zona.CAMPO]
    assert all(c.tappata for c in io[Zona.CAMPO] if c.is_terra)


def test_nether_void_senza_mana_per_pagare_neutralizza_subito():
    p, io, lei = tavolo()
    lei[Zona.CAMPO].append(carta(VUOTO))
    io[Zona.CAMPO].extend(terra("Forest") for _ in range(2))
    orso = carta(ORSO)
    io[Zona.MANO].append(orso)
    azioni.lancia(p, UMANO, orso)
    risolvi(p)
    assert p.scelta is None and orso in io[Zona.CIMITERO]


def test_l_ai_non_lancia_quello_che_il_vuoto_neutralizzerebbe():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(carta(VUOTO))
    lei[Zona.CAMPO].extend(terra("Forest") for _ in range(2))
    orso = carta(ORSO)
    lei[Zona.MANO].append(orso)
    p.attivo = p.priorita = 1
    assert avversaria._lancia(p, AI, orso) is False
    lei[Zona.CAMPO].extend(terra("Forest") for _ in range(3))
    assert avversaria._lancia(p, AI, orso) is True


# --- Worms of the Earth ---------------------------------------------------------------------------

def test_con_worms_nessuno_gioca_terre():
    p, io, lei = tavolo()
    lei[Zona.CAMPO].append(carta(VERMI))
    palude = terra("Swamp")
    io[Zona.MANO].append(palude)
    assert "nessuno può giocare terre" in puo_giocare_terra(p, UMANO, palude)
    with pytest.raises(AzioneIllegale):
        azioni.gioca_terra(p, UMANO, palude)


def _worms_nel_mio_mantenimento(p, io, lei):
    vermi = carta(VERMI)
    lei[Zona.CAMPO].append(vermi)
    io[Zona.CAMPO].extend(terra("Swamp") for _ in range(4))
    p.fase, p.attivo, p.priorita = Fase.FINALE, 1, 1
    azioni.passa_fase(p)  # turno dell'umano
    risolvi(p)
    return vermi


def test_worms_l_umano_subisce_5_danni_e_li_distrugge():
    p, io, lei = tavolo()
    vermi = _worms_nel_mio_mantenimento(p, io, lei)
    assert p.scelta and p.scelta.giocatore == UMANO and f"vermi_danni:{vermi.id}" in p.scelta.dati["carte"]
    azioni.rispondi_scegli(p, UMANO, f"vermi_danni:{vermi.id}")
    assert io.vita == 15 and vermi in lei[Zona.CIMITERO]


def test_worms_l_umano_sacrifica_due_terre():
    p, io, lei = tavolo()
    vermi = _worms_nel_mio_mantenimento(p, io, lei)
    azioni.rispondi_scegli(p, UMANO, f"vermi_terre:{vermi.id}")
    for _ in range(2):
        assert p.scelta and p.scelta.dati["azione"] == "sacrifica"
        azioni.rispondi_scegli(p, UMANO, next(iter(p.scelta.dati["carte"])))
    assert sum(c.is_terra for c in io[Zona.CAMPO]) == 2
    assert vermi in lei[Zona.CIMITERO] and p.scelta is None


def test_worms_se_l_umano_non_fa_niente_decide_l_avversaria():
    p, io, lei = tavolo()
    vermi = _worms_nel_mio_mantenimento(p, io, lei)
    azioni.rispondi_scegli(p, UMANO, "nessuna")
    assert vermi in lei[Zona.CAMPO]  # sono suoi: non li toglie
    assert p.scelta is None


def test_worms_avversari_l_ai_li_toglie_se_le_servono_terre():
    p, io, lei = tavolo()
    vermi = carta(VERMI)
    io[Zona.CAMPO].append(vermi)
    lei[Zona.CAMPO].extend(terra("Island") for _ in range(3))
    assert avversaria.decidi_vermi(p, AI, vermi) is None  # niente terre in mano
    lei[Zona.MANO].append(terra("Island"))
    assert avversaria.decidi_vermi(p, AI, vermi) == "vermi_danni"


# --- Dingus Egg -----------------------------------------------------------------------------------

def test_dingus_egg_fa_2_danni_a_chi_perde_una_terra():
    p, io, lei = tavolo()
    io[Zona.CAMPO].extend([carta(UOVO), *(terra("Swamp") for _ in range(2))])
    isola = terra("Island")
    lei[Zona.CAMPO].append(isola)
    sink = carta(SINKHOLE)
    io[Zona.MANO].append(sink)
    azioni.lancia(p, UMANO, sink, [f"carta:{isola.id}"])
    risolvi(p)
    assert isola in lei[Zona.CIMITERO] and lei.vita == 18 and io.vita == 20


def test_dingus_egg_anche_strip_mine_sacrificata_fa_danni_a_chi_la_usa():
    p, io, lei = tavolo()
    strip = carta(STRIP)
    io[Zona.CAMPO].extend([carta(UOVO), strip])
    isola = terra("Island")
    lei[Zona.CAMPO].append(isola)
    ab = next(a for a in analizza_abilita(strip) if a.tipo != "mana")
    azioni.attiva(p, UMANO, strip, ab, [f"carta:{isola.id}"])
    risolvi(p)
    assert io.vita == 18 and lei.vita == 18


# --- Winter Orb -----------------------------------------------------------------------------------

def test_winter_orb_l_ai_stappa_una_sola_terra():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(carta(ORB))
    terre = [terra("Island") for _ in range(3)]
    for t in terre:
        t.tappata = True
    lei[Zona.CAMPO].extend(terre)
    al_turno_di_lei(p)
    assert sum(not t.tappata for t in terre) == 1


def test_winter_orb_l_umano_sceglie_quale_terra_stappare():
    p, io, lei = tavolo()
    lei[Zona.CAMPO].append(carta(ORB))
    palude, bayou = terra("Swamp"), carta(BAYOU)
    sol = carta(("Sol Ring", "Artifact", "{1}", None, None, "{T}: Add {C}{C}."))
    for c in (palude, bayou, sol):
        c.tappata = True
    io[Zona.CAMPO].extend([palude, bayou, sol])
    p.fase, p.attivo, p.priorita = Fase.FINALE, 1, 1
    azioni.passa_fase(p)
    assert not sol.tappata  # gli artefatti si stappano tutti
    assert p.scelta and p.scelta.dati["azione"] == "stappa_terra" and p.fase == Fase.STAP
    azioni.rispondi_scegli(p, UMANO, bayou.id)
    assert not bayou.tappata and palude.tappata
    assert p.fase == Fase.MANTENIMENTO


def test_winter_orb_tappato_non_ferma_lo_stap():
    p, io, lei = tavolo()
    orb = carta(ORB)
    orb.tappata = True
    io[Zona.CAMPO].append(orb)
    terre = [terra("Island") for _ in range(3)]
    for t in terre:
        t.tappata = True
    lei[Zona.CAMPO].extend(terre)
    al_turno_di_lei(p)
    assert not any(t.tappata for t in terre)
