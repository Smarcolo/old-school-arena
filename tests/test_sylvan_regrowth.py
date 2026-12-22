"""Sylvan Library (scelta completa con «Indietro»/«Conferma», vite insufficienti, ordine) e Regrowth (solo il tuo
cimitero, cimitero vuoto, bersaglio sparito). Bersagli legali mandati al tavolo (Mishra's Factory)."""
import pytest

from app.api.main import UMANO, _giocabile, _ora_e_bersagli, vista
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni
from app.engine.abilita import analizza_abilita
from app.engine.effetti import bersaglio_legale
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import AzioneIllegale
from app.engine.zone import Zona

SYLVAN = Carta("Sylvan Library", "Enchantment", "{1}{G}", None, None,
               "At the beginning of your draw step, you may draw two additional cards. If you do, choose two cards in "
               "your hand drawn this turn. For each of those cards, pay 4 life or put the card on top of your library.")


def nuova(vita=20):
    p = nuova_partita({UMANO: [Carta(f"T{i}", "Instant", "{U}") for i in range(30)],
                       "Avversaria": [Carta(f"B{i}", "Instant", "{U}") for i in range(30)]}, seed=4)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.giocatore(UMANO).vita = vita
    return p


def fino_a_sylvan(vita=20, fase="scegli", sua=()):
    """Turno dell'avversaria in fase finale: passando si arriva alla tua pescata con Sylvan Library in campo.
    Di solito le due carte in più si pescano subito (fase "scegli"); si chiede prima (fase "pesca") solo se
    pescare può far male (`sua`: carte in campo all'avversaria, es. Underworld Dreams)."""
    p = nuova(vita)
    p.giocatore("Avversaria")[Zona.CAMPO].extend(sua)
    s = Carta(SYLVAN.nome, SYLVAN.tipo, SYLVAN.costo, None, None, SYLVAN.testo)
    s.entrata_nel_turno = 0
    p.giocatore(UMANO)[Zona.CAMPO].append(s)
    p.turno, p.fase = 4, Fase.FINALE
    p.attivo = p.priorita = 1
    for _ in range(30):
        if p.scelta:
            break
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert p.scelta and p.scelta.tipo == "sylvan" and p.scelta.dati["fase"] == fase
    return p


def pescate(p):
    io = p.giocatore(UMANO)
    return [c for c in io[Zona.MANO] if c.pescata_nel_turno == p.turno]


def cmd(p, testo):
    return esegui(p, UMANO, analizza(testo))


# ---------------------------------------------------------------------- Sylvan Library
DREAMS = Carta("Underworld Dreams", "Enchantment", "{B}{B}{B}", None, None,
                "Whenever an opponent draws a card, Underworld Dreams deals 1 damage to that player.")


def test_puoi_non_pescare():
    p = fino_a_sylvan(fase="pesca", sua=[DREAMS])
    mano = len(p.giocatore(UMANO)[Zona.MANO])
    assert "Non peschi" in cmd(p, "sylvan non pesco")
    assert p.scelta is None and len(p.giocatore(UMANO)[Zona.MANO]) == mano and p.giocatore(UMANO).vita == 20


def test_pesca_subito_e_mostra_le_tre_carte():
    p = fino_a_sylvan()
    v = vista(p)["scelta"]
    assert v["tipo"] == "sylvan" and v["fase"] == "scegli" and v["da_scegliere"] == 2 and v["vita"] == 20
    assert len(v["carte"]) == 3 and {c["id"] for c in v["carte"]} == {c.id for c in pescate(p)}


@pytest.mark.parametrize("ordine", [(0, 1), (1, 0)])
def test_nessuna_pagata_due_in_cima_nell_ordine_scelto(ordine):
    p = fino_a_sylvan()
    c = pescate(p)
    primo, secondo = c[ordine[0]], c[ordine[1]]
    cmd(p, f"sylvan cima {primo.id}, {secondo.id}")
    io = p.giocatore(UMANO)
    assert p.scelta is None and io.vita == 20
    assert io[Zona.GRIMORIO][-1] is primo and io[Zona.GRIMORIO][-2] is secondo  # la prima indicata sta sopra
    assert primo not in io[Zona.MANO] and secondo not in io[Zona.MANO]


def test_una_pagata():
    p = fino_a_sylvan()
    c = pescate(p)
    cmd(p, f"sylvan tieni {c[0].id} cima {c[1].id}")
    io = p.giocatore(UMANO)
    assert io.vita == 16 and c[0] in io[Zona.MANO] and io[Zona.GRIMORIO][-1] is c[1]


def test_due_pagate():
    p = fino_a_sylvan()
    c = pescate(p)
    cmd(p, f"sylvan tieni {c[0].id}, {c[2].id}")
    io = p.giocatore(UMANO)
    assert io.vita == 12 and all(x in io[Zona.MANO] for x in c)


@pytest.mark.parametrize("vita, tieni, ok, dopo", [
    (7, 2, False, None), (7, 1, True, 3), (8, 2, True, 0), (4, 1, True, 0), (3, 1, False, None), (3, 0, True, 3),
])
def test_vite_insufficienti(vita, tieni, ok, dopo):
    p = fino_a_sylvan(vita)
    c = pescate(p)
    ids_tieni, ids_cima = [x.id for x in c[:tieni]], [x.id for x in c[tieni:2]]
    if not ok:
        with pytest.raises(AzioneIllegale, match="non puoi pagare"):
            azioni.rispondi_sylvan(p, UMANO, tieni=ids_tieni, in_cima=ids_cima)
        assert p.scelta and p.scelta.dati["fase"] == "scegli" and p.giocatore(UMANO).vita == vita  # niente cambiato
        return
    azioni.rispondi_sylvan(p, UMANO, tieni=ids_tieni, in_cima=ids_cima)
    assert p.giocatore(UMANO).vita == dopo


def test_scelta_sbagliata_non_cambia_niente_e_si_rifa():
    """«Indietro»: il tavolo manda la scelta solo con «Conferma»; una scelta non valida lascia tutto com'era."""
    p = fino_a_sylvan()
    c = pescate(p)
    io = p.giocatore(UMANO)
    mano, grimorio = list(io[Zona.MANO]), list(io[Zona.GRIMORIO])
    for sbagliata in (f"sylvan cima {c[0].id}",  # una sola carta
                      f"sylvan tieni {c[0].id} cima {c[1].id}, {c[2].id}",  # tre carte
                      f"sylvan cima {c[0].id}, {c[0].id}"):  # la stessa due volte
        assert cmd(p, sbagliata).startswith(("Mossa non valida", "«"))
        assert io[Zona.MANO] == mano and io[Zona.GRIMORIO] == grimorio and io.vita == 20 and p.scelta
    cmd(p, f"sylvan tieni {c[2].id} cima {c[1].id}")
    assert p.scelta is None and io.vita == 16
    assert cmd(p, f"sylvan cima {c[0].id}, {c[1].id}").startswith("Ora non c'è")  # dopo la conferma è definitivo


def test_si_chiede_se_pescare_col_grimorio_quasi_vuoto():
    p = nuova()
    del p.giocatore(UMANO)[Zona.GRIMORIO][2:]  # dopo la pescata normale ne resta una sola
    s = Carta(SYLVAN.nome, SYLVAN.tipo, SYLVAN.costo, None, None, SYLVAN.testo)
    p.giocatore(UMANO)[Zona.CAMPO].append(s)
    p.turno, p.fase = 4, Fase.FINALE
    p.attivo = p.priorita = 1
    while not p.scelta:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert p.scelta.dati["fase"] == "pesca"


def test_pescare_con_underworld_dreams_si_chiede_e_poi_si_sceglie():
    p = fino_a_sylvan(fase="pesca", sua=[DREAMS])
    cmd(p, "sylvan pesco")
    assert p.scelta and p.scelta.dati["fase"] == "scegli" and len(p.scelta.dati["carte"]) == 3


def test_solo_carte_pescate_in_questo_turno():
    p = fino_a_sylvan()
    vecchia = Carta("Vecchia", "Instant", "{U}")
    p.giocatore(UMANO)[Zona.MANO].append(vecchia)  # in mano da prima: non pescata in questo turno
    c = pescate(p)
    with pytest.raises(AzioneIllegale):
        azioni.rispondi_sylvan(p, UMANO, in_cima=[vecchia.id, c[0].id])


def test_ai_non_ha_il_pop_up():
    p = nuova()
    p.scelte_manuali = set()
    b = p.giocatore("Avversaria")
    s = Carta(SYLVAN.nome, SYLVAN.tipo, SYLVAN.costo, None, None, SYLVAN.testo)
    b[Zona.CAMPO].append(s)
    mano = len(b[Zona.MANO])
    p.fase = Fase.FINALE
    while not (p.giocatore_attivo.nome == "Avversaria" and p.fase == Fase.PRINCIPALE_1):
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert p.scelta is None and len(b[Zona.MANO]) == mano + 1


@pytest.mark.parametrize("nel_grimorio,sogni,vita,pesca", [(1, 0, 20, False), (2, 0, 20, True),
                                                            (30, 1, 3, False), (30, 1, 4, True)])
def test_ai_non_pesca_se_cosi_perde(nel_grimorio, sogni, vita, pesca):
    """Il mazzo Twiddle Vault (Howling Mine + Sylvan Library) perdeva da solo: l'AI pescava le due carte in più anche
    col grimorio vuoto. Ora non pesca se perderebbe (grimorio < 2, o vita finita dagli Underworld Dreams)."""
    p = nuova()
    p.scelte_manuali = set()
    b = p.giocatore("Avversaria")
    b.vita = vita
    s = Carta(SYLVAN.nome, SYLVAN.tipo, SYLVAN.costo, None, None, SYLVAN.testo)
    b[Zona.CAMPO].append(s)
    p.giocatore(UMANO)[Zona.CAMPO].extend(Carta(DREAMS.nome, DREAMS.tipo, DREAMS.costo, None, None, DREAMS.testo)
                                          for _ in range(sogni))
    del b[Zona.GRIMORIO][nel_grimorio + 1:]  # una la pesca normale
    mano, grimorio = len(b[Zona.MANO]), len(b[Zona.GRIMORIO])
    p.fase = Fase.FINALE
    while not (p.giocatore_attivo.nome == "Avversaria" and p.fase == Fase.PRINCIPALE_1):
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert p.vincitore is None and len(b[Zona.MANO]) == mano + 1
    assert len(b[Zona.GRIMORIO]) == grimorio - 1  # se ha pescato, le due sono tornate in cima
    pescato = [e for e in p.registro.eventi if e.tipo == "pesca" and e.giocatore == "Avversaria"]
    assert any("2" in e.descrizione for e in pescato) == pesca


# ---------------------------------------------------------------------- Regrowth
REGROWTH = ("Regrowth", "Sorcery", "{1}{G}")


def con_regrowth(mio_cimitero=(), suo_cimitero=()):
    p = nuova()
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    io, lei = p.giocatore(UMANO), p.giocatore("Avversaria")
    io[Zona.CAMPO].extend(Carta("Forest", "Basic Land — Forest") for _ in range(2))
    r = Carta(*REGROWTH, None, None, "Return target card from your graveyard to your hand.")
    io[Zona.MANO].append(r)
    io[Zona.CIMITERO].extend(Carta(n, "Instant", "{R}") for n in mio_cimitero)
    lei[Zona.CIMITERO].extend(Carta(n, "Instant", "{U}") for n in suo_cimitero)
    return p, r


def test_regrowth_cimitero_vuoto_non_si_lancia():
    p, r = con_regrowth(suo_cimitero=["Counterspell"])  # c'è solo il cimitero avversario
    assert not _giocabile(p, r, in_mano=True)
    voce = next(v for v in vista(p)["giocatori"][0]["mano"] if v["nome"] == "Regrowth")
    assert voce["bersagli"] == [] and not voce["giocabile"]


def test_regrowth_solo_carte_del_tuo_cimitero():
    p, r = con_regrowth(["Lightning Bolt", "Giant Growth"], ["Counterspell"])
    voce = next(v for v in vista(p)["giocatori"][0]["mano"] if v["nome"] == "Regrowth")
    io, lei = p.giocatore(UMANO), p.giocatore("Avversaria")
    assert sorted(voce["bersagli"]) == sorted(f"cimitero:{c.id}" for c in io[Zona.CIMITERO])
    assert not bersaglio_legale(p, "carta_tuo_cimitero", f"cimitero:{lei[Zona.CIMITERO][0].id}", r)


def test_regrowth_riprende_la_carta_scelta():
    p, r = con_regrowth(["Lightning Bolt", "Giant Growth"])
    io = p.giocatore(UMANO)
    growth = io[Zona.CIMITERO][1]
    cmd(p, f"gioca regrowth su {growth.id}")
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert growth in io[Zona.MANO] and r in io[Zona.CIMITERO]


def test_regrowth_senza_effetto_se_il_bersaglio_lascia_il_cimitero():
    p, r = con_regrowth(["Lightning Bolt"])
    io = p.giocatore(UMANO)
    bolt = io[Zona.CIMITERO][0]
    cmd(p, f"gioca regrowth su {bolt.id}")
    io[Zona.CIMITERO].remove(bolt)  # es. rimossa dal gioco in risposta
    io[Zona.RIMOSSE].append(bolt)
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert bolt not in io[Zona.MANO] and bolt in io[Zona.RIMOSSE] and r in io[Zona.CIMITERO]


# ---------------------------------------------------------------------- Mishra's Factory: bersagli legali
FACTORY = ("{T}: Add {C}.\n{1}: Mishra's Factory becomes a 2/2 Assembly-Worker artifact creature until end of turn. "
           "It's still a land.\n{T}: Target Assembly-Worker creature gets +1/+1 until end of turn.")


def test_pompa_della_factory_bersaglia_solo_assembly_worker():
    p = nuova()
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    io = p.giocatore(UMANO)
    fac = Carta("Mishra's Factory", "Land", "", None, None, FACTORY)
    fac.entrata_nel_turno = 0
    orso = Carta("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2)
    orso.entrata_nel_turno = 0
    io[Zona.CAMPO].extend([fac, orso, Carta("Forest", "Basic Land — Forest")])
    anima, pompa = analizza_abilita(fac)
    g = io
    prima = _ora_e_bersagli(p, g, Zona.CAMPO, fac, pompa)  # non ancora creatura: nessun bersaglio, e lo dice
    assert not prima["ora"] and prima["bersagli"] == [] and prima["senza_bersagli"] and "Assembly-Worker" in prima["motivo"]
    azioni.attiva(p, UMANO, fac, anima)
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert fac.is_creatura
    assert _ora_e_bersagli(p, g, Zona.CAMPO, fac, pompa) == {"ora": True, "bersagli": [f"carta:{fac.id}"], "in_combattimento": False, "motivo": None, "senza_bersagli": False}


def test_avviso_sylvan_senza_paga_non_pago():
    from app.regia import suggerimento
    p = fino_a_sylvan()
    testo = suggerimento(p, UMANO)
    assert "carte che tieni" in testo and "non pago" not in testo


# ---------------------------------------------------------------------- Recall
def test_recall_riprendi_apre_il_cimitero_scarta_no():
    """La scelta tra carte del tuo cimitero (Recall) va nel pop-up del cimitero; quella tra carte della mano no."""
    p = nuova()
    io = p.giocatore(UMANO)
    vecchie = [Carta("Time Walk", "Sorcery", "{1}{U}"), Carta("Swamp", "Land", "")]
    io[Zona.CIMITERO].extend(vecchie)
    azioni.scegli_o_decidi(p, UMANO, "Recall", "riprendi", list(io[Zona.CIMITERO]), "Recall: scegli una carta")
    v = vista(p)["scelta"]
    assert v["dal_cimitero"] is True and {c["id"] for c in v["carte"]} == {c.id for c in vecchie}
    cmd(p, f"scelgo {vecchie[0].id}")
    assert vecchie[0] in io[Zona.MANO] and p.scelta is None
    azioni.scegli_o_decidi(p, UMANO, "Recall", "scarta", list(io[Zona.MANO]), "Recall: scegli una carta da scartare")
    assert vista(p)["scelta"]["dal_cimitero"] is False
