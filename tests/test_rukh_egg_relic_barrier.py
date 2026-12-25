"""Rukh Egg e Relic Barrier (2026-12-24, Marco: «rukh egg non va, e neanche relic barrier»), e le scelte del tavolo
senza menu a tendina. Testi Oracle controllati su Scryfall."""
import pickle
from pathlib import Path

import pytest

from app.ai import politiche
from app.api.main import UMANO, vista
from app.cards.database import testo_classico as _classico
from app.cards.mazzi import _limiti_motore
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona
from app.regia import avanza, deve_fermarsi

AI = "Avversaria"
EGG = ("Rukh Egg", "Creature — Bird Egg", "{3}{R}", 0, 3, _classico(
    "Rukh Egg", "When this creature dies, create a 4/4 red Bird creature token with flying at the beginning of the next "
                "end step."))
BARRIER = ("Relic Barrier", "Artifact", "{2}", None, None, "{T}: Tap target artifact.")
VAULT = ("Mana Vault", "Artifact", "{1}", None, None, "{T}: Add {C}{C}{C}.")
MOX = ("Mox Ruby", "Artifact", "{0}", None, None, "{T}: Add {R}.")
VISE = ("Black Vise", "Artifact", "{1}", None, None, "")
ORSO = ("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2, "")
SWORDS = ("Swords to Plowshares", "Instant", "{W}", None, None, "")


def partita(attivo=UMANO, fase=Fase.PRINCIPALE_1):
    mazzi = {n: [Carta("Island", "Basic Land — Island", testo="({T}: Add {U}.)") for _ in range(30)] for n in (UMANO, AI)}
    p = nuova_partita(mazzi, seed=1)
    p.attivo = p.priorita = [UMANO, AI].index(attivo)
    p.fase, p.turno = fase, 5
    p.scelte_manuali = {UMANO}
    for g in p.giocatori:
        g[Zona.MANO].clear()
    return p


def metti(p, chi, dati, proprietario=None):
    c = Carta(*dati[:3], *dati[3:5], dati[5], proprietario=proprietario or chi)
    c.entrata_nel_turno = 0
    p.giocatore(chi)[Zona.CAMPO].append(c)
    return c


def risolvi(p):
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def fino_a(p, fase):
    for _ in range(40):
        if p.fase == fase:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    raise AssertionError(p.fase)


def uccelli(p, chi):
    return [c for c in p.giocatore(chi)[Zona.CAMPO] if c.nome == "Rukh"]


@pytest.mark.parametrize("dati", [EGG, BARRIER])
def test_il_motore_capisce_la_carta(dati):
    assert not _limiti_motore(Carta(*dati[:3], *dati[3:5], dati[5]))


def test_il_rukh_nasce_alla_fase_finale():
    p = partita()
    uovo = metti(p, UMANO, EGG)
    azioni.distruggi(p, uovo)
    risolvi(p)
    assert not uccelli(p, UMANO)  # non subito
    p = pickle.loads(pickle.dumps(p))  # e la partita si salva con l'innesco in attesa
    fino_a(p, Fase.FINALE)
    risolvi(p)
    [bird] = uccelli(p, UMANO)
    assert (bird.forza_attuale, bird.costituzione_attuale, bird.colori) == (4, 4, {"R"})
    assert bird.ha("flying") and bird.pedina and p.uova_schiuse == ()


def test_uovo_morto_nella_fase_finale_aspetta_la_prossima():
    p = partita(fase=Fase.PRINCIPALE_2)
    uovo = metti(p, UMANO, EGG)
    fino_a(p, Fase.FINALE)
    azioni.distruggi(p, uovo)
    risolvi(p)
    assert not uccelli(p, UMANO)
    turno = p.turno
    fino_a(p, Fase.MANTENIMENTO)
    fino_a(p, Fase.FINALE)
    risolvi(p)
    assert p.turno == turno + 1 and len(uccelli(p, UMANO)) == 1


def test_uovo_rimosso_dal_gioco_niente_rukh():
    p = partita()
    uovo = metti(p, UMANO, EGG)
    azioni.rimuovi_dal_gioco(p, uovo)
    fino_a(p, Fase.FINALE)
    risolvi(p)
    assert not uccelli(p, UMANO)


def test_uovo_rubato_il_rukh_va_a_chi_lo_controllava():
    p = partita()
    uovo = metti(p, AI, EGG, proprietario=UMANO)
    azioni.distruggi(p, uovo)
    risolvi(p)
    assert uovo in p.giocatore(UMANO)[Zona.CIMITERO]
    p.giocatore(UMANO)[Zona.CIMITERO].remove(uovo)  # anche se l'uovo lascia il cimitero
    fino_a(p, Fase.FINALE)
    risolvi(p)
    assert len(uccelli(p, AI)) == 1 and not uccelli(p, UMANO)


def test_due_uova_due_rukh():
    p = partita()
    for uovo in [metti(p, UMANO, EGG), metti(p, UMANO, EGG)]:
        azioni.distruggi(p, uovo)
    risolvi(p)
    fino_a(p, Fase.FINALE)
    risolvi(p)
    assert len(uccelli(p, UMANO)) == 2


def test_rukh_egg_sacrificato_a_diamond_valley():
    p = partita()
    valle = metti(p, UMANO, ("Diamond Valley", "Land", "", None, None,
                             "{T}, Sacrifice a creature: You gain life equal to the sacrificed creature's toughness."))
    uovo = metti(p, UMANO, EGG)
    esegui(p, UMANO, analizza(f"attiva {valle.id} 1 su {uovo.id}"))
    risolvi(p)
    assert p.giocatore(UMANO).vita == 23 and vista(p)["giocatori"][0]["rukh_in_arrivo"] == 1
    fino_a(p, Fase.FINALE)
    risolvi(p)
    [rukh] = uccelli(p, UMANO)
    assert rukh.forza_attuale == 4 and rukh.ha("flying") and vista(p)["giocatori"][0]["rukh_in_arrivo"] == 0


def test_relic_barrier_tappa_solo_artefatti():
    p = partita()
    barriera, vault, orso = metti(p, UMANO, BARRIER), metti(p, AI, VAULT), metti(p, AI, ORSO)
    [ab] = next(c for c in vista(p)["giocatori"][0]["campo"] if c["id"] == barriera.id)["attivabili"]
    assert ab["ora"] and set(ab["bersagli"]) == {f"carta:{barriera.id}", f"carta:{vault.id}"}
    assert "non valida" in esegui(p, UMANO, analizza(f"attiva {barriera.id} 1 su {orso.id}"))
    esegui(p, UMANO, analizza(f"attiva {barriera.id} 1 su {vault.id}"))
    risolvi(p)
    assert barriera.tappata and vault.tappata and not orso.tappata


def test_ci_si_ferma_nel_mantenimento_dell_avversaria_solo_se_serve():
    p = partita(AI, Fase.MANTENIMENTO)
    p.priorita = 0
    metti(p, UMANO, BARRIER)
    metti(p, AI, ORSO)
    assert not deve_fermarsi(p, UMANO)
    p.fase = Fase.FINALE
    assert not deve_fermarsi(p, UMANO)  # solo sé stessa da tappare: il turno scorre
    p.fase = Fase.MANTENIMENTO
    vault = metti(p, AI, VAULT)
    assert deve_fermarsi(p, UMANO)
    vault.tappata = True
    assert not deve_fermarsi(p, UMANO)


def test_nel_turno_vero_l_avversaria_non_salta_il_mantenimento():
    p = partita(fase=Fase.PRINCIPALE_2)
    metti(p, UMANO, BARRIER)
    metti(p, AI, VAULT)
    azioni.passa_priorita(p, UMANO)
    avanza(p, UMANO, AI)
    if p.fase == Fase.FINALE:  # nella tua fase finale puoi già usarla
        azioni.passa_priorita(p, UMANO)
        avanza(p, UMANO, AI)
    assert (p.giocatore_attivo.nome, p.fase, p.giocatore_con_priorita.nome) == (AI, Fase.MANTENIMENTO, UMANO)


def test_l_ai_tappa_la_fonte_di_mana_migliore():
    p = partita(UMANO, Fase.MANTENIMENTO)
    p.priorita = 1
    barriera = metti(p, AI, BARRIER)
    metti(p, UMANO, VISE)
    assert politiche.artefatto_da_tappare(p, AI, barriera) is None
    metti(p, UMANO, MOX)
    vault = metti(p, UMANO, VAULT)
    carta, _, bersagli = politiche.scegli_abilita(p, AI)
    assert carta is barriera and bersagli == [f"carta:{vault.id}"]


def test_ai_con_relic_barrier_contro_un_artefatto_con_abilita():
    """2026-12-25: «int + tuple» fermava il sorteggio della top 8 con Prison Song."""
    p = partita(attivo=UMANO, fase=Fase.MANTENIMENTO)
    p.priorita = 1
    barriera = metti(p, AI, BARRIER)
    metti(p, UMANO, VAULT)
    icy = metti(p, UMANO, ("Icy Manipulator", "Artifact", "{4}", None, None,
                           "{1}, {T}: Tap target artifact, creature, or land."))
    assert politiche.artefatto_da_tappare(p, AI, barriera) is icy


def test_nessun_menu_a_tendina_per_le_scelte():
    js = Path("app/web/app.js").read_text(encoding="utf-8")
    assert 'el("select"' not in js
    assert "Lancia su ${" not in js and "Sacrifica ${x.nome}" not in js


def test_le_carte_del_grimorio_da_scegliere_hanno_i_dati_per_il_pop_up():
    p = partita()
    azioni.cerca_nel_grimorio(p, UMANO, Carta("Demonic Tutor", "Sorcery"), None)
    [carta] = vista(p)["scelta"]["carte"]
    assert carta["nome"] == "Island" and carta["tipo"] == "Basic Land — Island"


def test_la_pila_dice_quale_copia_e_bersagliata():
    p = partita(AI)
    tre = [metti(p, UMANO, ORSO) for _ in range(3)]
    barriera = metti(p, AI, ("Prova", "Artifact", "", None, None, "{T}: Prova deals 2 damage to any target."))
    from app.engine.abilita import analizza_abilita
    azioni.attiva(p, AI, barriera, analizza_abilita(barriera)[0], [f"carta:{tre[1].id}"])
    assert vista(p)["pila"][0]["bersagli"] == [f"carta:{tre[1].id}"]
