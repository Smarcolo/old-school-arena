"""Le carte del mazzo Twiddle Vault (e di Backwater Poison) che mancavano: Hurkyl's Recall, Mana Short, Transmute
Artifact, Mana Vault, Guardian Beast, Serpent Generator (pedine)."""
import pytest

from app.ai import avversaria, politiche
from app.cards import mazzi
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni
from app.engine.abilita import analizza_abilita
from app.engine.inneschi import analizza_inneschi
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

TU, AI = "Tu", "Avversaria"
TESTI = {
    "Hurkyl's Recall": ("Instant", "{1}{U}", "Return all artifacts target player owns to their hand."),
    "Mana Short": ("Instant", "{2}{U}", "Tap all lands target player controls and that player loses all unspent mana."),
    "Transmute Artifact": ("Sorcery", "{U}{U}", (
        "Sacrifice an artifact. If you do, search your library for an artifact card. If that card's mana value is less "
        "than or equal to the sacrificed artifact's mana value, put it onto the battlefield. If it's greater, you may "
        "pay {X}, where X is the difference. If you do, put it onto the battlefield. If you don't, put it into its "
        "owner's graveyard. Then shuffle.")),
    "Mana Vault": ("Artifact", "{1}", (
        "Mana Vault doesn't untap during your untap step.\nAt the beginning of your upkeep, you may pay {4}. If you "
        "do, untap Mana Vault.\nAt the beginning of your draw step, if Mana Vault is tapped, it deals 1 damage to "
        "you.\n{T}: Add {C}{C}{C}.")),
    "Guardian Beast": ("Creature — Beast", "{3}{B}", (
        "As long as Guardian Beast is untapped, noncreature artifacts you control can't be enchanted, they have "
        "indestructible, and other players can't gain control of them. This effect doesn't remove Auras already "
        "attached to those artifacts.")),
    "Serpent Generator": ("Artifact", "{6}", (
        '{4}, {T}: Create a 1/1 colorless Snake artifact creature token. It has "Whenever Serpent Generator deals '
        'damage to a player, that player gets a poison counter."')),
}


def carta(nome, in_campo=True):
    tipo, costo, testo = TESTI[nome]
    f, c = (2, 4) if nome == "Guardian Beast" else (None, None)
    x = Carta(nome, tipo, costo, f, c, testo)
    if in_campo:
        x.entrata_nel_turno = 0
    return x


def artefatto(nome, costo):
    c = Carta(nome, "Artifact", costo)
    c.entrata_nel_turno = 0
    return c


def terra(n="Island"):
    return Carta(n, f"Basic Land — {n}")


def tavolo(isole=4, di_turno=TU):
    p = nuova_partita({TU: [terra() for _ in range(30)], AI: [terra() for _ in range(30)]}, seed=9)
    p.mulligan = {}
    p.scelte_manuali = {TU}
    i = 0 if di_turno == TU else 1
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, i, i
    for g in p.giocatori:
        g[Zona.MANO].clear()
    p.giocatore(TU)[Zona.CAMPO].extend(terra() for _ in range(isole))
    return p, p.giocatore(TU), p.giocatore(AI)


def cmd(p, testo, chi=TU):
    return esegui(p, chi, analizza(testo))


def risolvi(p):
    for _ in range(30):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def test_l_analisi_del_mazzo_le_capisce_tutte():
    for nome in TESTI:
        assert mazzi._limiti_motore(carta(nome)) is None, nome


# ------------------------------------------------------------------------------------------- Hurkyl's Recall
def test_hurkyls_recall_rimanda_in_mano_gli_artefatti_del_proprietario():
    p, io, lei = tavolo()
    ring, mox = artefatto("Sol Ring", "{1}"), artefatto("Mox Jet", "{0}")
    mio = artefatto("Jayemdae Tome", "{4}")
    rubato = artefatto("Black Vise", "{1}")
    rubato.proprietario = AI  # suo, ma lo controllo io
    lei[Zona.CAMPO].extend([ring, mox])
    io[Zona.CAMPO].extend([mio, rubato])
    io[Zona.MANO].append(carta("Hurkyl's Recall", in_campo=False))
    messaggio = cmd(p, f"gioca hurkyl's recall su avversaria")
    risolvi(p)
    assert {c.nome for c in lei[Zona.MANO]} == {"Sol Ring", "Mox Jet", "Black Vise"}, messaggio
    assert mio in io[Zona.CAMPO] and not any(c.nome in ("Sol Ring", "Mox Jet") for c in lei[Zona.CAMPO])


# ------------------------------------------------------------------------------------------- Mana Short
def test_mana_short_tappa_le_terre_e_svuota_la_riserva():
    p, io, lei = tavolo()
    lei[Zona.CAMPO].extend(terra("Swamp") for _ in range(3))
    lei.riserva["B"] = 2
    io[Zona.MANO].append(carta("Mana Short", in_campo=False))
    cmd(p, "gioca mana short su avversaria")
    risolvi(p)
    assert all(c.tappata for c in lei[Zona.CAMPO]) and sum(lei.riserva.values()) == 0


def test_l_ai_usa_mana_short_nel_tuo_mantenimento():
    p, io, lei = tavolo()
    p.fase = Fase.MANTENIMENTO
    ms = carta("Mana Short", in_campo=False)
    assert politiche.POLITICHE["Mana Short"](p, AI, ms) == ([f"giocatore:{TU}"], 0)
    p.fase = Fase.PRINCIPALE_1
    assert politiche.POLITICHE["Mana Short"](p, AI, ms) is None


# ------------------------------------------------------------------------------------------- Transmute Artifact
def _transmute(p, io, cercata_costo, sacrificabili):
    for a in sacrificabili:
        io[Zona.CAMPO].append(a)
    cercata = Carta("Time Vault", "Artifact", cercata_costo)
    io[Zona.GRIMORIO].insert(0, cercata)
    io[Zona.MANO].append(carta("Transmute Artifact", in_campo=False))
    cmd(p, "gioca transmute artifact")
    risolvi(p)
    return cercata


def test_transmute_costo_minore_o_uguale_va_in_campo_senza_pagare():
    p, io, lei = tavolo(isole=2)
    ring, mox = artefatto("Sol Ring", "{1}"), artefatto("Mox Jet", "{0}")
    vault = _transmute(p, io, "{1}", [ring, mox])
    assert p.scelta.tipo == "scegli"  # quale artefatto sacrificare
    cmd(p, f"scelgo {ring.id}")
    assert p.scelta.tipo == "cerca" and list(p.scelta.dati["carte"].values()) == ["Time Vault"]
    cmd(p, f"scelgo {vault.id}")
    assert ring in io[Zona.CIMITERO] and vault in io[Zona.CAMPO]
    assert not p.scelta and vault not in io[Zona.GRIMORIO]


@pytest.mark.parametrize("pago", [True, False])
def test_transmute_costo_maggiore_paghi_la_differenza_o_va_al_cimitero(pago):
    p, io, lei = tavolo(isole=4)
    mox = artefatto("Mox Jet", "{0}")
    vault = _transmute(p, io, "{2}", [mox])  # un solo artefatto: si sacrifica senza chiedere
    assert mox in io[Zona.CIMITERO] and p.scelta.tipo == "cerca"
    cmd(p, f"scelgo {vault.id}")
    assert p.scelta.tipo == "paga" and p.scelta.costo == "{2}"
    cmd(p, "paga" if pago else "non pago")
    assert (vault in io[Zona.CAMPO]) == pago and (vault in io[Zona.CIMITERO]) == (not pago)
    assert sum(1 for c in io[Zona.CAMPO] if c.is_terra and c.tappata) == (4 if pago else 2)


def test_l_ai_fa_tutto_da_sola_con_transmute():
    p, io, lei = tavolo(di_turno=AI, isole=0)
    lei[Zona.CAMPO].extend([terra(), terra(), terra(), terra(), artefatto("Mox Jet", "{0}")])
    lei[Zona.GRIMORIO].insert(0, Carta("Black Lotus", "Artifact", "{0}"))
    trasmuta = carta("Transmute Artifact", in_campo=False)
    lei[Zona.MANO].append(trasmuta)
    assert politiche.POLITICHE["Transmute Artifact"](p, AI, trasmuta) == ([], 0)
    azioni.lancia(p, AI, trasmuta, [])
    risolvi(p)
    assert any(c.nome == "Black Lotus" for c in lei[Zona.CAMPO]) and not p.scelta


# ------------------------------------------------------------------------------------------- Mana Vault
def test_mana_vault_inneschi_e_mana():
    v = carta("Mana Vault")
    inn = {(i.momento, i.effetto): i for i in analizza_inneschi(v)}
    assert inn[("mantenimento", "stappa_se_paga")].costo == "{4}"
    assert inn[("pescata", "danno_te")].se_tappata


def _al_mio_mantenimento(p):
    p.attivo = p.priorita = 1
    p.fase = Fase.FINALE
    for _ in range(50):
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
        if p.giocatore_attivo.nome == TU and (p.scelta or p.fase != Fase.STAP):
            return


@pytest.mark.parametrize("pago", [True, False])
def test_mana_vault_resta_tappato_puoi_pagare_4_e_se_tappato_fa_1_danno(pago):
    p, io, lei = tavolo(isole=4)
    v = carta("Mana Vault")
    v.tappata = True
    io[Zona.CAMPO].append(v)
    _al_mio_mantenimento(p)
    risolvi(p)
    assert p.scelta and p.scelta.costo == "{4}" and v.tappata  # nello stap non si è stappato
    cmd(p, "paga" if pago else "non pago")
    assert v.tappata == (not pago)
    for _ in range(20):  # fino alla pescata, con l'innesco risolto
        if p.fase == Fase.PRINCIPALE_1:
            break
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert io.vita == (20 if pago else 19)


def test_l_ai_paga_mana_vault_solo_con_tanto_mana():
    for terre, paga in ((4, False), (8, True)):
        p, io, lei = tavolo(di_turno=AI, isole=0)
        v = carta("Mana Vault")
        v.tappata = True
        lei[Zona.CAMPO].extend([v] + [terra() for _ in range(terre)])
        p.fase = Fase.MANTENIMENTO
        azioni.metti_inneschi(p, "mantenimento")
        risolvi(p)
        avversaria.decidi_scelta(p, AI)
        assert v.tappata == (not paga)


# ------------------------------------------------------------------------------------------- Guardian Beast
def test_guardian_beast_stappato_rende_indistruttibili_gli_artefatti_non_creatura():
    p, io, lei = tavolo()
    beast, ring = carta("Guardian Beast"), artefatto("Sol Ring", "{1}")
    golem = Carta("Golem", "Artifact Creature — Golem", "{3}", 3, 3)
    lei[Zona.CAMPO].extend([beast, ring, golem])
    azioni.distruggi(p, ring, "(Shatter)")
    azioni.distruggi(p, golem, "(Shatter)")
    assert ring in lei[Zona.CAMPO] and golem in lei[Zona.CIMITERO]  # la creatura artefatto no
    azioni.distruggi(p, ring, "(sacrificata)", rigenerabile=False, sacrificio=True)  # sacrificarlo si può
    assert ring in lei[Zona.CIMITERO]


def test_guardian_beast_tappato_non_protegge():
    p, io, lei = tavolo()
    beast, ring = carta("Guardian Beast"), artefatto("Sol Ring", "{1}")
    beast.tappata = True
    lei[Zona.CAMPO].extend([beast, ring])
    azioni.distruggi(p, ring, "(Shatter)")
    assert ring in lei[Zona.CIMITERO]


# ------------------------------------------------------------------------------------------- Serpent Generator
def test_serpent_generator_crea_una_pedina_che_avvelena_e_poi_sparisce():
    p, io, lei = tavolo(isole=4)
    gen = carta("Serpent Generator")
    io[Zona.CAMPO].append(gen)
    ab = analizza_abilita(gen)
    assert [a.tipo for a in ab] == ["pedina"]
    cmd(p, f"attiva {gen.id}")
    risolvi(p)
    serpente = next(c for c in io[Zona.CAMPO] if c.nome == "Snake")
    assert serpente.pedina and (serpente.forza, serpente.costituzione) == (1, 1) and serpente.is_creatura
    assert [(i.momento, i.effetto) for i in analizza_inneschi(serpente)] == [("danno_giocatore", "veleno")]
    azioni.distruggi(p, serpente, "(Terror)")
    azioni.azioni_di_stato(p)
    assert all(c.nome != "Snake" for z in io.zone.values() for c in z)  # fuori dal campo smette di esistere
