"""Mazzo «Occhio per occhio» (2027-01-01): Fork, Eye for an Eye, Righteousness, Mana Clash, Aladdin, Mijae Djinn, Ydwen
Efreet, King Suleiman, Witch Hunter, Brothers of Fire, Bottle of Suleiman, Karma. Testi di carte_base.json (Scryfall)."""
import json
import pickle
from pathlib import Path

import pytest

from app import regia
from app.ai import avversaria, politiche
from app.api.main import UMANO, vista
from app.cards import database
from app.cards.database import testo_classico as _classico
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni, combattimento
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

AI = "Avversaria"
BASE = {c["nome"]: c for c in json.loads((Path(database.__file__).parent / "carte_base.json").read_text(encoding="utf-8"))}
BASE["Terra di prova"] = {"nome": "Terra di prova", "tipo": "Land", "testo": "{T}: Add one mana of any color."}


class Dado:
    """Monete decise dal test: True = testa (lancio vinto)."""
    def __init__(self, *esiti):
        self.esiti = list(esiti)

    def random(self):
        return 0.1 if self.esiti.pop(0) else 0.9


def metti(g, nome, zona=Zona.CAMPO):
    d = BASE[nome]
    c = Carta(nome, d["tipo"], d.get("costo", ""), d.get("forza"), d.get("costituzione"), _classico(nome, d["testo"]))
    c.entrata_nel_turno, c.proprietario = 0, g.nome
    g[zona].append(c)
    return c


def tavolo(attivo=0, terre=8):
    p = nuova_partita({n: [Carta("Sol Ring", "Artifact", "{1}", testo="{T}: Add {C}{C}.") for _ in range(20)]
                       for n in (UMANO, AI)}, seed=5)
    p.mulligan, p.scelte_manuali = {}, {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, attivo, attivo
    for g in p.giocatori:
        g[Zona.MANO].clear()
        for _ in range(terre):
            metti(g, "Terra di prova")
    return p, p.giocatore(UMANO), p.giocatore(AI)


def lancia(p, g, nome, *bersagli, x=0):
    c = metti(g, nome, Zona.MANO)
    p.priorita = p.giocatori.index(g)
    azioni.lancia(p, g.nome, c, list(bersagli), x)
    return c


def risolvi(p):
    while p.pila and not p.scelta:
        azioni.risolvi_pila(p)


def attiva(p, g, c, i, *bersagli):
    p.priorita = p.giocatori.index(g)
    azioni.attiva(p, g.nome, c, analizza_abilita(c)[i], list(bersagli))
    risolvi(p)


def attacca(p, g, *carte):
    p.fase = Fase.COMBATTIMENTO
    p.attivo = p.priorita = p.giocatori.index(g)
    combattimento.inizia(p)
    combattimento.dichiara_attaccanti(p, g.nome, list(carte))


def passa_due(p):
    for _ in range(2):
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


# --- Fork ------------------------------------------------------------------------------------------

def test_fork_sul_mio_bolt_ti_fermi_scegli_e_la_copia_sparisce():
    p, io, lei = tavolo()
    orso = metti(lei, "Grizzly Bears")
    metti(io, "Fork", Zona.MANO), metti(io, "Lightning Bolt", Zona.MANO)
    regia.esegui_comando(p, UMANO, AI, "gioca lightning bolt su avversaria")
    assert len(p.pila) == 1  # col Fork in mano la tua magia non si risolve da sola
    messaggio = regia.esegui_comando(p, UMANO, AI, f"gioca fork su {p.pila[0].id}")
    assert p.scelta and "Fork" in messaggio
    assert [c["nome"] for c in vista(p)["scelta"]["carte"]][0].startswith("Stesso bersaglio")
    esegui(p, UMANO, analizza(f"scelgo {orso.id}"))
    assert p.pila[-1].copia and p.pila[-1].carta.colori == {"R"}
    risolvi(p)
    assert orso in lei[Zona.CIMITERO] and lei.vita == 17
    assert sorted(c.nome for c in io[Zona.CIMITERO]) == ["Fork", "Lightning Bolt"]


def test_fork_stesso_bersaglio_e_fireball_con_la_stessa_x():
    p, io, lei = tavolo(terre=10)
    lancia(p, io, "Fireball", f"giocatore:{AI}", x=5)
    lancia(p, io, "Fork", f"pila:{p.pila[0].id}")
    risolvi(p)
    esegui(p, UMANO, analizza("scelgo " + next(k for k in p.scelta.dati["carte"] if k.startswith("fork_uguale"))))
    risolvi(p)
    assert lei.vita == 10


def test_fork_sulla_magia_avversaria_contro_un_giocatore():
    p, io, lei = tavolo(attivo=1)
    lancia(p, lei, "Ancestral Recall", f"giocatore:{AI}")
    lancia(p, io, "Fork", f"pila:{p.pila[0].id}")
    risolvi(p)
    esegui(p, UMANO, analizza("scelgo Tu"))
    risolvi(p)
    assert len(io[Zona.MANO]) == 3 and len(lei[Zona.MANO]) == 3


def test_fork_di_counterspell_neutralizza_il_counterspell_ed_e_rossa():
    p, io, lei = tavolo()
    bolt = lancia(p, io, "Lightning Bolt", f"giocatore:{AI}")
    contro = lancia(p, lei, "Counterspell", f"pila:{p.pila[0].id}")
    lancia(p, io, "Fork", f"pila:{p.pila[1].id}")
    risolvi(p)
    esegui(p, UMANO, analizza(f"scelgo {contro.id}"))
    risolvi(p)
    assert contro in lei[Zona.CIMITERO] and bolt in io[Zona.CIMITERO] and lei.vita == 17


def test_fork_non_copia_creature_ne_abilita_e_regge_il_salvataggio():
    p, io, lei = tavolo()
    lancia(p, io, "Grizzly Bears")
    assert not vista(p)["pila"][0]["bersagli"]
    f = metti(io, "Fork", Zona.MANO)
    from app.engine.validazione import puo_lanciare
    assert "bersaglio" in puo_lanciare(p, UMANO, f, [f"pila:{p.pila[0].id}"])
    p.pila.clear()
    lancia(p, io, "Lightning Bolt", f"giocatore:{AI}")
    lancia(p, io, "Fork", f"pila:{p.pila[0].id}")
    risolvi(p)
    pickle.loads(pickle.dumps(p))


def test_ai_copia_il_suo_bolt_e_sceglie_da_sola():
    p, io, lei = tavolo(attivo=1)
    lancia(p, lei, "Lightning Bolt", f"giocatore:{UMANO}")
    f = metti(lei, "Fork", Zona.MANO)
    assert politiche.fork(p, AI, f) == ([f"pila:{p.pila[0].id}"], 0)
    azioni.lancia(p, AI, f, [f"pila:{p.pila[0].id}"])
    risolvi(p)
    assert io.vita == 14 and p.scelta is None


# --- Eye for an Eye --------------------------------------------------------------------------------

def test_occhio_per_occhio_su_un_bolt():
    p, io, lei = tavolo(attivo=1)
    bolt = lancia(p, lei, "Lightning Bolt", f"giocatore:{UMANO}")
    lancia(p, io, "Eye for an Eye")
    risolvi(p)
    if p.scelta:
        esegui(p, UMANO, analizza(f"scelgo {bolt.id}"))
    risolvi(p)
    assert (io.vita, lei.vita) == (17, 17) and not io.occhi


def test_occhio_con_reverse_damage_sulla_stessa_fonte():
    p, io, lei = tavolo(attivo=1)
    bolt = lancia(p, lei, "Lightning Bolt", f"giocatore:{UMANO}")
    for nome in ("Eye for an Eye", "Reverse Damage"):
        lancia(p, io, nome)
        azioni.risolvi_pila(p)
        if p.scelta:
            esegui(p, UMANO, analizza(f"scelgo {bolt.id}"))
    risolvi(p)
    assert (io.vita, lei.vita) == (23, 17)


def test_occhio_su_un_attaccante_vale_una_volta_e_finisce_col_turno():
    p, io, lei = tavolo(attivo=1)
    orso = metti(lei, "Grizzly Bears")
    attacca(p, lei, orso)
    passa_due(p)
    lancia(p, io, "Eye for an Eye")
    risolvi(p)
    if p.scelta:
        esegui(p, UMANO, analizza(f"scelgo {orso.id}"))
    passa_due(p)
    assert (io.vita, lei.vita) == (18, 18)
    azioni.danni_a_giocatore(p, orso, UMANO, 2)
    assert (io.vita, lei.vita) == (16, 18)
    io.occhi = [(orso.id, orso)]
    p.fase = Fase.FINALE
    azioni.passa_fase(p)
    assert not io.occhi


def test_occhio_con_ali_restituisce_tutti_i_danni():
    p, io, lei = tavolo(attivo=1)
    metti(io, "Ali from Cairo")
    io.vita = 1
    f = lancia(p, lei, "Fireball", f"giocatore:{UMANO}", x=7)
    lancia(p, io, "Eye for an Eye")
    risolvi(p)
    if p.scelta:
        esegui(p, UMANO, analizza(f"scelgo {f.id}"))
    risolvi(p)
    assert (io.vita, lei.vita) == (1, 13)


# --- Monete ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("vinta", [True, False])
def test_mijae_djinn(vinta):
    p, io, lei = tavolo()
    djinn = metti(io, "Mijae Djinn")
    p.rng = Dado(vinta)
    attacca(p, io, djinn)
    assert p.pila[-1].innesco
    risolvi(p)
    assert (djinn.id in p.combattimento.attaccanti) == vinta and djinn.tappata
    assert vista(p)["monete"][-1]["testa"] == vinta
    for _ in range(3):
        if p.fase == Fase.COMBATTIMENTO:
            passa_due(p)
    assert lei.vita == (14 if vinta else 20)


@pytest.mark.parametrize("vinta", [True, False])
def test_ydwen_efreet_blocca_o_lascia_passare(vinta):
    p, io, lei = tavolo(attivo=1)
    orso, ydwen = metti(lei, "Grizzly Bears"), metti(io, "Ydwen Efreet")
    p.rng = Dado(vinta)
    attacca(p, lei, orso)
    passa_due(p)
    combattimento.dichiara_bloccanti(p, UMANO, [(ydwen, orso)])
    risolvi(p)
    passa_due(p)
    assert io.vita == (20 if vinta else 18) and (orso in lei[Zona.CIMITERO]) == vinta


def test_ydwen_con_un_altro_bloccante_l_attaccante_resta_bloccato():
    p, io, lei = tavolo(attivo=1)
    orso, ydwen, altro = metti(lei, "Grizzly Bears"), metti(io, "Ydwen Efreet"), metti(io, "Yotian Soldier")
    p.rng = Dado(False)
    attacca(p, lei, orso)
    passa_due(p)
    combattimento.dichiara_bloccanti(p, UMANO, [(ydwen, orso), (altro, orso)])
    risolvi(p)
    passa_due(p)
    assert io.vita == 20


def test_mana_clash_e_ali():
    p, io, lei = tavolo()
    metti(io, "Ali from Cairo")
    io.vita = 1
    p.rng = Dado(False, False, False, True, True, False, True, True)
    lancia(p, io, "Mana Clash", f"giocatore:{AI}")
    risolvi(p)
    assert (io.vita, lei.vita) == (1, 18)


@pytest.mark.parametrize("vinta", [True, False])
def test_bottle_of_suleiman(vinta):
    p, io, lei = tavolo()
    bottiglia = metti(io, "Bottle of Suleiman")
    p.rng = Dado(vinta)
    attiva(p, io, bottiglia, 0)
    assert bottiglia in io[Zona.CIMITERO]
    djinn = [c for c in io[Zona.CAMPO] if c.nome == "Djinn"]
    assert io.vita == (20 if vinta else 15) and len(djinn) == int(vinta)
    if vinta:
        assert djinn[0].ha("flying") and djinn[0].forza_attuale == 5 and not djinn[0].colori


# --- Le altre --------------------------------------------------------------------------------------

def test_aladdin_tiene_piu_artefatti_finche_resta():
    p, io, lei = tavolo()
    aladino, anello, toro = metti(io, "Aladdin"), metti(lei, "Sol Ring"), metti(lei, "Yotian Soldier")
    for bersaglio in (anello, toro):
        aladino.tappata = False
        for t in io[Zona.CAMPO]:
            t.tappata = False
        attiva(p, io, aladino, 0, f"carta:{bersaglio.id}")
    assert anello in io[Zona.CAMPO] and toro in io[Zona.CAMPO]
    aladino.tappata = False  # non dipende dal restare tappato
    azioni.azioni_di_stato(pickle.loads(pickle.dumps(p)))
    azioni.azioni_di_stato(p)
    assert anello in io[Zona.CAMPO]
    azioni.distruggi(p, aladino)
    azioni.azioni_di_stato(p)
    assert anello in lei[Zona.CAMPO] and toro in lei[Zona.CAMPO]


def test_aladdin_riprende_un_artefatto_rubato_da_un_altro_aladdin():
    p, io, lei = tavolo()
    mio, suo, anello = metti(io, "Aladdin"), metti(lei, "Aladdin"), metti(lei, "Sol Ring")
    attiva(p, io, mio, 0, f"carta:{anello.id}")
    attiva(p, lei, suo, 0, f"carta:{anello.id}")
    assert anello in lei[Zona.CAMPO]
    azioni.distruggi(p, suo)
    azioni.azioni_di_stato(p)
    assert anello in io[Zona.CAMPO]


def test_king_suleiman_solo_djinn_ed_efreet():
    p, io, lei = tavolo()
    re, efreet, orso = metti(io, "King Suleiman"), metti(lei, "Ydwen Efreet"), metti(lei, "Grizzly Bears")
    v = next(c for c in vista(p)["giocatori"][0]["campo"] if c["id"] == re.id)
    assert v["attivabili"][0]["bersagli"] == [f"carta:{efreet.id}"]
    attiva(p, io, re, 0, f"carta:{efreet.id}")
    assert efreet in lei[Zona.CIMITERO] and orso in lei[Zona.CAMPO]


def test_witch_hunter_le_due_abilita():
    p, io, lei = tavolo()
    strega, orso, mio = metti(io, "Witch Hunter"), metti(lei, "Grizzly Bears"), metti(io, "Grizzly Bears")
    attiva(p, io, strega, 0, f"giocatore:{AI}")
    assert lei.vita == 19
    strega.tappata = False
    with pytest.raises(azioni.AzioneIllegale):
        attiva(p, io, strega, 1, f"carta:{mio.id}")
    attiva(p, io, strega, 1, f"carta:{orso.id}")
    assert orso in lei[Zona.MANO]


def test_brothers_of_fire():
    p, io, lei = tavolo()
    attiva(p, io, metti(io, "Brothers of Fire"), 0, f"giocatore:{AI}")
    assert (io.vita, lei.vita) == (19, 19)


def test_righteousness_solo_su_chi_blocca():
    p, io, lei = tavolo(attivo=1)
    djinn, soldato = metti(lei, "Juggernaut") if "Juggernaut" in BASE else metti(lei, "Ydwen Efreet"), metti(io, "Yotian Soldier")
    with pytest.raises(azioni.AzioneIllegale):
        lancia(p, io, "Righteousness", f"carta:{soldato.id}")
    io[Zona.MANO].clear()
    attacca(p, lei, djinn)
    passa_due(p)
    combattimento.dichiara_bloccanti(p, UMANO, [(soldato, djinn)])
    lancia(p, io, "Righteousness", f"carta:{soldato.id}")
    risolvi(p)
    passa_due(p)
    assert djinn in lei[Zona.CIMITERO] and soldato in io[Zona.CAMPO]


def test_yotian_soldier_attacca_senza_tapparsi():
    p, io, lei = tavolo()
    soldato = metti(io, "Yotian Soldier")
    attacca(p, io, soldato)
    assert not soldato.tappata


def test_karma_conta_le_paludi():
    p, io, lei = tavolo(attivo=1)
    metti(io, "Karma"), metti(lei, "Badlands"), metti(lei, "Scrubland")
    azioni.metti_inneschi(p, "mantenimento")
    risolvi(p)
    assert (io.vita, lei.vita) == (20, 18)


def test_ai_righteousness_e_occhio():
    p, io, lei = tavolo(attivo=0)
    efreet, soldato = metti(io, "Ydwen Efreet"), metti(lei, "Yotian Soldier")
    attacca(p, io, efreet)
    passa_due(p)
    combattimento.dichiara_bloccanti(p, AI, [(soldato, efreet)])
    assert politiche.rettitudine(p, AI, metti(lei, "Righteousness", Zona.MANO)) == ([f"carta:{soldato.id}"], 0)
    p.combattimento, p.fase = None, Fase.PRINCIPALE_2
    lancia(p, io, "Fireball", f"giocatore:{AI}", x=4)
    assert politiche.occhio(p, AI, metti(lei, "Eye for an Eye", Zona.MANO)) == ([], 0)
    assert avversaria.scelta_automatica(p, AI, "occhio", azioni.fonti_da_scegliere(p, AI)).nome == "Fireball"
