"""Lezioni dai report dei tornei portate dal repository pubblico (2026-11-24): Sindbad, Wrath urgente,
Underworld Dreams con le pescate forzate, Twiddle per chiudere."""
from app.ai import politiche
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

CAMPO_DEI_SOGNI = "Players play with the top card of their libraries revealed."
SINDBAD = "{T}: Draw a card and reveal it. If it isn't a land card, discard it."


def terra(nome, colore):
    return Carta(nome, f"Basic Land — {nome}", "", None, None, f"({{T}}: Add {{{colore}}}.)")


def cr(nome, forza, costituzione):
    return Carta(nome, "Creature — Test", "{1}", forza, costituzione, "")


def p_base():
    p = nuova_partita({"AI": [terra("Island", "U") for _ in range(30)], "B": [terra("Forest", "G") for _ in range(30)]},
                      seed=7)
    p.mulligan = None
    p.turno = 5
    for g in p.giocatori:
        g[Zona.MANO].clear()
    return p


def metti(p, chi, c):
    c.entrata_nel_turno = 1
    p.giocatore(chi)[Zona.CAMPO].append(c)
    return c


def test_ai_sindbad_con_field_of_dreams_solo_su_una_terra():
    p = p_base()
    ai = p.giocatore("AI")
    metti(p, "AI", Carta("Field of Dreams", "World Enchantment", "{W}{U}", None, None, CAMPO_DEI_SOGNI))
    ai[Zona.CAMPO].extend([terra("Island", "U"), terra("Island", "U")])
    ai[Zona.GRIMORIO].append(Carta("Ancestral Recall", "Instant", "{U}", None, None,
                                   "Target player draws three cards."))
    assert not politiche.sindbad_conviene(p, "AI")  # non si butta via l'Ancestral
    ai[Zona.GRIMORIO].append(terra("Island", "U"))
    assert politiche.sindbad_conviene(p, "AI")


def test_ai_usa_sindbad_a_fine_turno_avversario():
    p = p_base()
    sindbad = metti(p, "AI", Carta("Sindbad", "Creature — Human", "{1}{U}", 1, 1, SINDBAD))
    p.attivo, p.priorita = 1, 0  # turno di B, priorità a lei
    p.fase = Fase.FINALE
    scelta = politiche.scegli_abilita(p, "AI")
    assert scelta and scelta[0] is sindbad and scelta[1].tipo == "sindbad"


def test_wrath_anche_quando_e_urgente():
    """Una sola creatura avversaria ma letale (o vita bassa): Wrath subito, non si aspetta il momento ideale."""
    p = p_base()
    ai, b = p.giocatore("AI"), p.giocatore("B")
    wrath = Carta("Wrath of God", "Sorcery", "{2}{W}{W}", None, None, "Destroy all creatures. They can't be regenerated.")
    p.attivo = p.priorita = 0
    p.fase = Fase.PRINCIPALE_1
    b[Zona.CAMPO][:] = [cr("Drago", 5, 5)]
    ai.vita = 15
    assert politiche.spazza(p, "AI", wrath) is None  # 5 di forza a 15 vita: si aspetta
    ai.vita = 5
    assert politiche.spazza(p, "AI", wrath) == ([], 0)


def test_con_underworld_dreams_ancestral_sull_avversario_per_chiudere():
    p = p_base()
    b = p.giocatore("B")
    metti(p, "AI", Carta("Underworld Dreams", "Enchantment", "{B}{B}{B}", None, None,
                         "Whenever an opponent draws a card, Underworld Dreams deals 1 damage to that player."))
    ancestral = Carta("Ancestral Recall", "Instant", "{U}", None, None, "Target player draws three cards.")
    p.giocatore("AI")[Zona.MANO].append(ancestral)
    b.vita = 3
    assert politiche.pescate(p, "AI", ancestral) == (["giocatore:B"], 0)


def test_twiddle_tappa_l_unico_bloccante_per_chiudere():
    p = p_base()
    ai, b = p.giocatore("AI"), p.giocatore("B")
    p.attivo = p.priorita = 0
    p.fase = Fase.PRINCIPALE_1
    attaccante = metti(p, "AI", cr("Gigante", 4, 4))
    attaccante.entrata_nel_turno = 0
    muro = metti(p, "B", cr("Muro", 0, 5))
    twiddle = Carta("Twiddle", "Instant", "{U}", None, None,
                    "You may tap or untap target artifact, creature, or land.")
    b.vita = 4
    assert politiche.twiddle(p, "AI", twiddle) == ([f"carta:{muro.id}"], 0)
    b.vita = 10
    assert politiche.twiddle(p, "AI", twiddle) is None  # non è letale: non si spreca


# --- l'AI non si svuota il grimorio da sola (2026-11-25: Twiddle Vault perdeva il 100% delle partite simulate) ---
BRAINGEYSER = Carta("Braingeyser", "Sorcery", "{X}{U}{U}", None, None, "Target player draws X cards.")


def con_braingeyser(mio, suo, isole=10):
    p = p_base()
    p.attivo = p.priorita = 0
    p.fase = Fase.PRINCIPALE_1
    ai = p.giocatore("AI")
    del ai[Zona.GRIMORIO][mio:]
    del p.giocatore("B")[Zona.GRIMORIO][suo:]
    for _ in range(isole):
        metti(p, "AI", terra("Island", "U"))
    b = Carta(BRAINGEYSER.nome, BRAINGEYSER.tipo, BRAINGEYSER.costo, None, None, BRAINGEYSER.testo)
    ai[Zona.MANO].append(b)
    return p, b


def test_braingeyser_mai_fino_a_svuotare_il_proprio_grimorio():
    p, b = con_braingeyser(mio=6, suo=20)
    assert politiche.pescate(p, "AI", b) == (["giocatore:AI"], 4)  # 8 possibili, ne restano 2
    p, b = con_braingeyser(mio=4, suo=20)
    assert politiche.pescate(p, "AI", b) is None


def test_braingeyser_sull_avversario_se_gli_svuota_il_grimorio():
    p, b = con_braingeyser(mio=20, suo=7)
    assert politiche.pescate(p, "AI", b) == (["giocatore:B"], 8)


def test_ancestral_sull_avversario_col_grimorio_quasi_vuoto():
    p, _ = con_braingeyser(mio=20, suo=2)
    a = Carta("Ancestral Recall", "Instant", "{U}", None, None, "Target player draws three cards.")
    p.giocatore("AI")[Zona.MANO].append(a)
    assert politiche.pescate(p, "AI", a) == (["giocatore:B"], 0)
    p, _ = con_braingeyser(mio=2, suo=20)
    p.giocatore("AI")[Zona.MANO].append(a)
    assert politiche.pescate(p, "AI", a) is None
