"""Old Man of the Sea e Amnesia (2026-12-22, sideboard del Mono Blue di Marco). Testi Oracle come nel database."""
import pickle

import pytest

from app import regia
from app.ai import avversaria, politiche
from app.api.main import UMANO, _vista_scelta, vista
from app.cards.mazzi import _limiti_motore
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni, speciali
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Combattimento, Fase
from app.engine.validazione import AzioneIllegale
from app.engine.zone import Zona
from tests.test_mono_blue import AI, BOLT, CONTROL, FACTORY, ORSO, SERRA, TWIDDLE, in_campo, in_mano, risolvi, ruba, tavolo

VECCHIO = ("Old Man of the Sea", "Creature — Djinn", "{1}{U}{U}", 2, 3,
           "You may choose not to untap Old Man of the Sea during your untap step.\n{T}: Gain control of target creature "
           "with power less than or equal to Old Man of the Sea's power for as long as Old Man of the Sea remains tapped "
           "and that creature's power remains less than or equal to Old Man of the Sea's power.")
AMNESIA = ("Amnesia", "Sorcery", "{3}{U}{U}{U}", None, None,
           "Target player reveals their hand and discards all nonland cards.")
PURGE = ("Psychic Purge", "Sorcery", "{U}", None, None,
         "Psychic Purge deals 1 damage to any target.\n" + speciali.PURGA.replace("NAME", "Psychic Purge"))
ORB = ("Winter Orb", "Artifact", "{2}", None, None, "As long as Winter Orb is untapped, players can't untap more than "
                                                    "one land during their untap steps.")
MONTAGNA = ("Mountain", "Basic Land — Mountain", "", None, None, "")


def prendi(p, chi, vecchio, preda):
    azioni.attiva(p, chi, vecchio, analizza_abilita(vecchio)[0], [f"carta:{preda.id}"])
    risolvi(p)


def al_mio_stap(p):
    """Fa finire il turno dell'avversaria e arriva al mio stap."""
    p.attivo = p.priorita = 1
    p.fase = Fase.FINALE
    azioni.passa_fase(p)


@pytest.mark.parametrize("dati", [VECCHIO, AMNESIA])
def test_il_motore_capisce_le_carte(dati):
    assert _limiti_motore(Carta(*dati)) is None


def test_prende_solo_creature_non_piu_forti():
    p, io, lei = tavolo()
    vecchio, orso, angelo = in_campo(io, VECCHIO), in_campo(lei, ORSO), in_campo(lei, SERRA)
    with pytest.raises(AzioneIllegale):
        prendi(p, UMANO, vecchio, angelo)
    prendi(p, UMANO, vecchio, orso)
    assert orso in io[Zona.CAMPO] and vecchio.tappata and p.ha_debolezza_da_evocazione(orso)
    v = {c["id"]: c for c in vista(p)["giocatori"][0]["campo"]}
    assert v[vecchio.id]["trattiene"] == "Grizzly Bears" and v[orso.id]["rubata"]


@pytest.mark.parametrize("come", ["stappato", "morto", "piu_forte", "vecchio_indebolito"])
def test_la_creatura_torna_quando_la_condizione_finisce(come):
    p, io, lei = tavolo()
    vecchio, orso = in_campo(io, VECCHIO), in_campo(lei, ORSO)
    prendi(p, UMANO, vecchio, orso)
    if come == "stappato":
        azioni.lancia(p, UMANO, in_mano(io, TWIDDLE), [f"carta:{vecchio.id}"])
        risolvi(p)
    elif come == "morto":
        azioni.distruggi(p, vecchio)
    elif come == "piu_forte":
        orso.bonus_forza = 1
    else:
        vecchio.bonus_forza = -1
    azioni.azioni_di_stato(p)
    assert orso in lei[Zona.CAMPO] and orso.rubata_da is None and vecchio.trattiene is None
    orso.bonus_forza = vecchio.bonus_forza = 0
    vecchio.tappata = True
    azioni.azioni_di_stato(p)
    assert orso in lei[Zona.CAMPO]  # finita è finita


def test_stappato_o_ucciso_in_risposta_non_prende_niente():
    p, io, lei = tavolo()
    vecchio, orso = in_campo(io, VECCHIO), in_campo(lei, ORSO)
    azioni.attiva(p, UMANO, vecchio, analizza_abilita(vecchio)[0], [f"carta:{orso.id}"])
    azioni.distruggi(p, vecchio)
    risolvi(p)
    assert orso in lei[Zona.CAMPO]


def test_nello_stap_scelgo_se_tenerla():
    for tieni in (True, False):
        p, io, lei = tavolo()
        vecchio, orso = in_campo(io, VECCHIO), in_campo(lei, ORSO)
        prendi(p, UMANO, vecchio, orso)
        io[Zona.CAMPO][0].tappata = orso.tappata = True
        al_mio_stap(p)
        s = _vista_scelta(p)
        assert p.fase == Fase.STAP and "Grizzly Bears" in s["testo"] and len(s["carte"]) == 2
        scelta = next(c["id"] for c in s["carte"] if c["id"].startswith("resta" if tieni else "stappa"))
        assert esegui(p, UMANO, analizza(f"scelgo {scelta}")) == "Fatto."
        assert p.fase == Fase.MANTENIMENTO and p.scelta is None
        assert not io[Zona.CAMPO][0].tappata and not orso.tappata
        assert vecchio.tappata is tieni and (orso in io[Zona.CAMPO]) is tieni


def test_senza_creatura_presa_si_stappa_e_basta():
    p, io, _ = tavolo()
    vecchio = in_campo(io, VECCHIO)
    vecchio.tappata = True
    al_mio_stap(p)
    assert not vecchio.tappata and p.scelta is None and p.fase == Fase.MANTENIMENTO


def test_due_vecchi_e_winter_orb_una_scelta_alla_volta():
    p, io, lei = tavolo()
    a, b, x, y = in_campo(io, VECCHIO), in_campo(io, VECCHIO), in_campo(lei, ORSO), in_campo(lei, ORSO)
    prendi(p, UMANO, a, x)
    prendi(p, UMANO, b, y)
    in_campo(lei, ORB)
    in_campo(io, MONTAGNA).tappata = True
    io[Zona.CAMPO][0].tappata = True
    al_mio_stap(p)
    azioni.rispondi_scegli(p, UMANO, next(iter(p.scelta.dati["carte"])))  # la terra
    azioni.rispondi_scegli(p, UMANO, f"stappa_vecchio:{a.id}")
    azioni.rispondi_scegli(p, UMANO, f"resta_tappato:{b.id}")
    assert p.fase == Fase.MANTENIMENTO and x in lei[Zona.CAMPO] and y in io[Zona.CAMPO]


def test_vale_l_ultimo_effetto_di_controllo_anche_nello_stesso_turno():
    p, io, lei = tavolo()
    vecchio, orso = in_campo(lei, VECCHIO), in_campo(io, ORSO)
    p.priorita = 1
    prendi(p, AI, vecchio, orso)
    assert orso in lei[Zona.CAMPO]
    p.priorita = 0
    aura = ruba(p, UMANO, orso, CONTROL)
    assert orso in io[Zona.CAMPO]
    azioni.distruggi(p, aura)
    azioni.azioni_di_stato(p)
    assert orso in lei[Zona.CAMPO]  # il vecchio la tiene ancora
    p2, io2, lei2 = tavolo()
    vecchio, orso = in_campo(io2, VECCHIO), in_campo(io2, ORSO)
    p2.attivo = p2.priorita = 1
    ruba(p2, AI, orso, CONTROL)
    p2.priorita = 0
    prendi(p2, UMANO, vecchio, orso)
    assert orso in io2[Zona.CAMPO]


def test_l_attaccante_e_il_bloccante_presi_escono_dal_combattimento():
    p, io, lei = tavolo(attivo=1)
    vecchio, orso = in_campo(io, VECCHIO), in_campo(lei, ORSO)
    p.fase, p.priorita = Fase.COMBATTIMENTO, 0
    p.combattimento = Combattimento(attaccanti=[orso.id], attaccanti_dichiarati=True)
    prendi(p, UMANO, vecchio, orso)
    assert p.combattimento is None or orso.id not in p.combattimento.attaccanti
    p, io, lei = tavolo()
    vecchio, mio, suo = in_campo(io, VECCHIO), in_campo(io, SERRA), in_campo(lei, ORSO)
    p.fase = Fase.COMBATTIMENTO
    p.combattimento = comb = Combattimento(attaccanti=[mio.id], blocchi={mio.id: [suo.id]}, attaccanti_dichiarati=True,
                                           bloccanti_dichiarati=True)
    azioni.attiva(p, UMANO, vecchio, analizza_abilita(vecchio)[0], [f"carta:{suo.id}"])
    azioni.passa_priorita(p, UMANO)
    azioni.passa_priorita(p, AI)
    assert comb.blocchi == {mio.id: []} and suo in io[Zona.CAMPO]  # l'attaccante resta bloccato


def test_factory_presa_torna_quando_ridiventa_terra():
    p, io, lei = tavolo()
    vecchio, factory = in_campo(io, VECCHIO), in_campo(lei, FACTORY)
    factory.animata = (2, 2, "Artifact Creature — Assembly-Worker")
    prendi(p, UMANO, vecchio, factory)
    assert factory in io[Zona.CAMPO]
    factory.animata = None
    azioni.azioni_di_stato(p)
    assert factory in lei[Zona.CAMPO]


def test_la_regia_non_si_ferma_se_non_c_e_niente_da_prendere():
    p, io, lei = tavolo()
    in_campo(io, VECCHIO)
    assert not regia.ha_istantanei(p, UMANO)
    in_campo(lei, ORSO)
    assert regia.ha_istantanei(p, UMANO)


def test_si_salva_a_meta():
    p, io, lei = tavolo()
    vecchio, orso = in_campo(io, VECCHIO), in_campo(lei, ORSO)
    prendi(p, UMANO, vecchio, orso)
    al_mio_stap(p)
    copia = pickle.loads(pickle.dumps(p))
    azioni.rispondi_scegli(copia, UMANO, f"resta_tappato:{vecchio.id}")
    assert copia.trova_in_campo(orso.id)[0].nome == UMANO


def test_ai_prende_la_migliore_e_la_tiene():
    p, io, lei = tavolo(attivo=1)
    vecchio, orso = in_campo(lei, VECCHIO), in_campo(io, ORSO)
    in_campo(io, SERRA)
    avversaria.agisci(p, AI)
    risolvi(p)
    assert orso in lei[Zona.CAMPO]
    p.attivo = p.priorita = 0
    p.fase = Fase.FINALE
    azioni.passa_fase(p)
    assert vecchio.tappata and orso in lei[Zona.CAMPO] and p.fase == Fase.MANTENIMENTO


def test_ai_prende_chi_la_attacca():
    p, io, lei = tavolo()
    vecchio, orso = in_campo(lei, VECCHIO), in_campo(io, ORSO)
    p.fase, p.priorita = Fase.COMBATTIMENTO, 1
    p.combattimento = Combattimento(attaccanti=[orso.id], attaccanti_dichiarati=True)
    assert avversaria.vecchio_da_usare(p, AI)[2] == [f"carta:{orso.id}"]


def test_amnesia_scarta_tutto_tranne_le_terre():
    p, io, lei = tavolo()
    in_campo(io, MONTAGNA)
    for _ in range(3):
        in_campo(io, ("Terra di prova", "Land", "", None, None, "{T}: Add one mana of any color."))
    terra, orso, purga = in_mano(lei, MONTAGNA), in_mano(lei, ORSO), in_mano(lei, PURGE)
    in_mano(io, AMNESIA)
    esegui(p, UMANO, analizza("gioca amnesia su avversaria"))
    risolvi(p)
    assert lei[Zona.MANO] == [terra] and orso in lei[Zona.CIMITERO] and purga in lei[Zona.CIMITERO]
    assert io.vita == 15  # Psychic Purge scartata per colpa mia
    assert any("mostra la mano" in e.descrizione and "Mountain" in e.descrizione for e in p.registro.ultimi(20))


def test_ai_lancia_amnesia_solo_contro_una_mano_piena():
    p, io, lei = tavolo(attivo=1)
    in_campo(lei, MONTAGNA)
    a = in_mano(lei, AMNESIA)
    in_mano(io, BOLT)
    assert politiche.amnesia(p, AI, a) is None
    in_mano(io, BOLT), in_mano(io, ORSO)
    assert politiche.amnesia(p, AI, a) == ([f"giocatore:{UMANO}"], 0)
