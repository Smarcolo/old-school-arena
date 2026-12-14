"""Psychic Venom e il mazzo «Psichic Venom» di Marco (2026-12-10, «verifica anche psichic venom»): l'aura si lanciava
sulla terra ma non faceva niente. Testi Oracle come nel database (Scryfall)."""
from app.ai import avversaria, politiche
from app.api.main import UMANO
from app.cards import mazzi
from app.engine import azioni, mana
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import fonti_di_mana
from app.engine.zone import Zona

AI = "Avversaria"
VELENO = ("Psychic Venom", "Enchantment — Aura", "{1}{U}", None, None,
          "Enchant land\nWhenever enchanted land becomes tapped, this Aura deals 2 damage to that land's controller.")
ICY = ("Icy Manipulator", "Artifact", "{4}", None, None, "{1}, {T}: Tap target artifact, creature, or land.")
TWIDDLE = ("Twiddle", "Instant", "{U}", None, None, "You may tap or untap target artifact, creature, or land.")
TUNDRA = ("Tundra", "Land — Plains Island", "", None, None, "({T}: Add {W} or {U}.)")


def carta(dati):
    c = Carta(*dati)
    c.entrata_nel_turno = 0
    return c


def isola():
    return carta(("Island", "Basic Land — Island", "", None, None, ""))


def tavolo():
    p = nuova_partita({UMANO: [isola() for _ in range(20)], AI: [isola() for _ in range(20)]}, seed=3)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    for g in (io, lei):
        g[Zona.MANO].clear()
        g[Zona.CAMPO].extend(isola() for _ in range(3))
    return p, io, lei


def risolvi(p):
    for _ in range(30):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def avvelena(p, chi, terra):
    """Psychic Venom di `chi` sulla terra, già in campo."""
    aura = carta(VELENO)
    aura.attaccata_a = terra.id
    p.giocatore(chi)[Zona.CAMPO].append(aura)
    return aura


def test_lanciata_e_tappata_fa_due_danni_a_chi_controlla_la_terra():
    p, io, lei = tavolo()
    tundra = carta(TUNDRA)
    lei[Zona.CAMPO].append(tundra)
    aura = carta(VELENO)
    io[Zona.MANO].append(aura)
    azioni.lancia(p, UMANO, aura, [f"carta:{tundra.id}"])
    risolvi(p)
    assert aura.attaccata_a == tundra.id
    p.attivo = p.priorita = 1
    azioni.tappa(p, AI, tundra, "U")
    assert p.pila and p.pila[-1].innesco.effetto == "veleno_terra"  # è un innesco: si può rispondere
    risolvi(p)
    assert lei.vita == 18 and io.vita == 20


def test_icy_avversario_sulla_terra_avvelenata():
    p, io, lei = tavolo()
    tundra = carta(TUNDRA)
    lei[Zona.CAMPO].append(tundra)
    avvelena(p, UMANO, tundra)
    icy = carta(ICY)
    io[Zona.CAMPO].append(icy)
    azioni.attiva(p, UMANO, icy, analizza_abilita(icy)[0], [f"carta:{tundra.id}"])
    risolvi(p)
    assert tundra.tappata and lei.vita == 18


def test_niente_danni_se_la_terra_era_gia_tappata():
    p, io, lei = tavolo()
    tundra = carta(TUNDRA)
    tundra.tappata = True
    lei[Zona.CAMPO].append(tundra)
    avvelena(p, UMANO, tundra)
    azioni.diventa_tappata(p, tundra)
    assert not p.pila and lei.vita == 20


def test_il_pagamento_automatico_usa_la_terra_avvelenata_per_ultima():
    p, io, lei = tavolo()
    tundra = carta(TUNDRA)
    io[Zona.CAMPO].append(tundra)
    avvelena(p, AI, tundra)
    fonte = next(f for f in fonti_di_mana(p, UMANO) if f.carta is tundra)
    assert fonte.danno == 2
    orso = carta(("Merfolk", "Creature — Merfolk", "{1}{U}", 1, 1, ""))
    io[Zona.MANO].append(orso)
    azioni.lancia(p, UMANO, orso)
    assert not tundra.tappata and io.vita == 20


def test_ai_avvelena_una_tua_terra():
    p, io, lei = tavolo()
    p.attivo = p.priorita = 1
    tundra = carta(TUNDRA)
    io[Zona.CAMPO].append(tundra)
    aura = carta(VELENO)
    lei[Zona.MANO].append(aura)
    assert avversaria.bersaglio_aura(p, AI, aura) in io[Zona.CAMPO]
    avversaria.agisci(p, AI)
    assert p.pila and p.pila[-1].carta is aura


def test_ai_icy_sulla_terra_avvelenata_a_fine_turno_e_nel_mantenimento():
    p, io, lei = tavolo()
    tundra = carta(TUNDRA)
    io[Zona.CAMPO].append(tundra)
    avvelena(p, AI, tundra)
    icy = carta(ICY)
    lei[Zona.CAMPO].append(icy)
    p.fase, p.priorita = Fase.FINALE, 1  # fine del tuo turno: Icy si stappa nel suo
    scelta = politiche.scegli_abilita(p, AI)
    assert scelta and scelta[0] is icy and scelta[2] == [f"carta:{tundra.id}"]
    p.fase = Fase.MANTENIMENTO  # tuo mantenimento, senza creature da fermare
    scelta = politiche.scegli_abilita(p, AI)
    assert scelta and scelta[2] == [f"carta:{tundra.id}"]


def test_ai_twiddle_quando_il_veleno_e_letale():
    p, io, lei = tavolo()
    io.vita = 2
    tundra = carta(TUNDRA)
    io[Zona.CAMPO].append(tundra)
    avvelena(p, AI, tundra)
    twiddle = carta(TWIDDLE)
    p.attivo = p.priorita = 1
    assert politiche.twiddle(p, AI, twiddle) == ([f"carta:{tundra.id}"], 0)
    io.vita = 10
    assert politiche.twiddle(p, AI, twiddle) is None  # nel suo turno, non letale: aspetta


def test_mazzo_psichic_venom_tutte_le_carte_capite():
    from tests.test_copy_artifact import COPIA
    for dati in (VELENO, COPIA, ICY, TWIDDLE):  # prima l'analisi del mazzo segnalava Psychic Venom e Copy Artifact
        assert mazzi._limiti_motore(carta(dati)) is None, dati[0]
