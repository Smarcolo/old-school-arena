"""Mazzo Mono Blue di Marco (2026-12-22): Steal Artifact, Ashnod's Transmogrant e Diamond Valley, che l'analisi del
mazzo segnalava come non attive. Testi Oracle come nel database (Scryfall passato da `testo_classico`)."""
import pickle

import pytest

from app.ai import avversaria
from app.api.main import UMANO, vista
from app.cards.database import testo_classico as _classico
from app.cards.mazzi import _limiti_motore
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import AzioneIllegale, fonti_di_mana, puo_lanciare
from app.engine.zone import Zona

AI = "Avversaria"

STEAL = ("Steal Artifact", "Enchantment — Aura", "{2}{U}{U}", None, None,
         "Enchant artifact\nYou control enchanted artifact.")
CONTROL = ("Control Magic", "Enchantment — Aura", "{2}{U}{U}", None, None,
           "Enchant creature\nYou control enchanted creature.")
TRANSMOGRANT = ("Ashnod's Transmogrant", "Artifact", "{1}", None, None, _classico(
    "Ashnod's Transmogrant", "{T}, Sacrifice this artifact: Put a +1/+1 counter on target nonartifact creature. That "
                             "creature becomes an artifact in addition to its other types."))
VALLEY = ("Diamond Valley", "Land", "", None, None,
          "{T}, Sacrifice a creature: You gain life equal to the sacrificed creature's toughness.")
SOL_RING = ("Sol Ring", "Artifact", "{1}", None, None, "{T}: Add {C}{C}.")
MOX = ("Mox Ruby", "Artifact", "{0}", None, None, "{T}: Add {R}.")
SU_CHI = ("Su-Chi", "Artifact Creature — Construct", "{4}", 4, 4, "When Su-Chi dies, add {C}{C}{C}{C}.")
MIRROR = ("Mirror Universe", "Artifact", "{6}", None, None,
          "{T}, Sacrifice Mirror Universe: Exchange life totals with target opponent. Activate only during your upkeep.")
FACTORY = ("Mishra's Factory", "Land", "", None, None,
           "{T}: Add {C}.\n{1}: Mishra's Factory becomes a 2/2 Assembly-Worker artifact creature until end of turn. "
           "It's still a land.\n{T}: Target Assembly-Worker creature gets +1/+1 until end of turn.")
BEAST = ("Guardian Beast", "Creature — Beast", "{3}{B}", 2, 4,
         "As long as Guardian Beast is untapped, noncreature artifacts you control can't be enchanted, they have "
         "indestructible, and other players can't gain control of them. This effect doesn't remove Auras already "
         "attached to those artifacts.")
ORSO = ("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2, "")
SERRA = ("Serra Angel", "Creature — Angel", "{3}{W}{W}", 4, 4, "Flying, vigilance")
DISENCHANT = ("Disenchant", "Instant", "{1}{W}", None, None, "Destroy target artifact or enchantment.")
TERROR = ("Terror", "Instant", "{1}{B}", None, None,
          "Destroy target nonartifact, nonblack creature. It can't be regenerated.")
BOLT = ("Lightning Bolt", "Instant", "{R}", None, None, "Lightning Bolt deals 3 damage to any target.")
TWIDDLE = ("Twiddle", "Instant", "{U}", None, None, "You may tap or untap target artifact, creature, or land.")
QUATTRO_COLORI = ("Terra di prova", "Land", "", None, None, "{T}: Add one mana of any color.")


def carta(dati):
    c = Carta(*dati)
    c.entrata_nel_turno = 0
    return c


def tavolo(attivo=0):
    def mazzo():
        return [Carta("Island", "Basic Land — Island") for _ in range(20)]
    p = nuova_partita({UMANO: mazzo(), AI: mazzo()}, seed=5)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, attivo, attivo
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    for g in (io, lei):
        g[Zona.MANO].clear()
        for _ in range(5):
            in_campo(g, QUATTRO_COLORI)
    return p, io, lei


def in_campo(g, dati):
    c = carta(dati)
    c.proprietario = g.nome
    g[Zona.CAMPO].append(c)
    return c


def in_mano(g, dati):
    c = carta(dati)
    c.proprietario = g.nome
    g[Zona.MANO].append(c)
    return c


def risolvi(p):
    for _ in range(40):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def ruba(p, chi, bersaglio, dati=STEAL):
    aura = in_mano(p.giocatore(chi), dati)
    azioni.lancia(p, chi, aura, [f"carta:{bersaglio.id}"])
    risolvi(p)
    return aura


def trasmuta(p, chi, bersaglio):
    t = in_campo(p.giocatore(chi), TRANSMOGRANT)
    azioni.attiva(p, chi, t, analizza_abilita(t)[0], [f"carta:{bersaglio.id}"])
    risolvi(p)
    return t


@pytest.mark.parametrize("dati", [STEAL, TRANSMOGRANT, VALLEY])
def test_il_motore_capisce_tutte_le_righe(dati):
    assert _limiti_motore(Carta(*dati)) is None


def test_le_altre_aure_per_artefatti_restano_segnalate():
    power = ("Power Artifact", "Enchantment — Aura", "{U}{U}", None, None,
             "Enchant artifact\nEnchanted artifact's activated abilities cost {2} less to activate.")
    p, io, _ = tavolo()
    assert _limiti_motore(Carta(*power)) is not None
    assert "non è ancora gestito" in puo_lanciare(p, UMANO, in_mano(io, power))


# ------------------------------------------------------------------------------------------------- Steal Artifact

def test_steal_artifact_prende_l_artefatto_e_si_usa_subito():
    p, io, lei = tavolo()
    anello, orso = in_campo(lei, SOL_RING), in_campo(lei, ORSO)
    aura = in_mano(io, STEAL)
    mano = next(c for c in vista(p)["giocatori"][0]["mano"] if c["id"] == aura.id)
    assert mano["bersagli"] == [f"carta:{anello.id}"] and mano["giocabile"]
    with pytest.raises(AzioneIllegale):
        azioni.lancia(p, UMANO, aura, [f"carta:{orso.id}"])
    azioni.lancia(p, UMANO, aura, [f"carta:{anello.id}"])
    risolvi(p)
    assert anello in io[Zona.CAMPO] and anello not in lei[Zona.CAMPO] and aura.attaccata_a == anello.id
    assert anello in [f.carta for f in fonti_di_mana(p, UMANO)]
    assert next(c for c in vista(p)["giocatori"][0]["campo"] if c["id"] == anello.id)["rubata"]


def test_disenchant_sull_aura_ridà_l_artefatto():
    p, io, lei = tavolo()
    anello = in_campo(lei, SOL_RING)
    aura = ruba(p, UMANO, anello)
    azioni.distruggi(p, aura)
    azioni.azioni_di_stato(p)
    assert anello in lei[Zona.CAMPO] and anello.rubata_da is None


def test_artefatto_rubato_distrutto_va_al_cimitero_del_proprietario():
    p, io, lei = tavolo()
    anello = in_campo(lei, SOL_RING)
    aura = ruba(p, UMANO, anello)
    azioni.distruggi(p, anello)
    azioni.azioni_di_stato(p)
    assert anello in lei[Zona.CIMITERO] and aura in io[Zona.CIMITERO]


def test_guardian_beast_stappato_protegge_gli_artefatti_non_creatura():
    p, io, lei = tavolo()
    anello, su_chi, bestia = in_campo(lei, SOL_RING), in_campo(lei, SU_CHI), in_campo(lei, BEAST)
    aura = in_mano(io, STEAL)
    assert puo_lanciare(p, UMANO, aura, [f"carta:{anello.id}"]) is not None
    assert puo_lanciare(p, UMANO, aura, [f"carta:{su_chi.id}"]) is None
    bestia.tappata = True
    assert puo_lanciare(p, UMANO, aura, [f"carta:{anello.id}"]) is None


def test_factory_rubata_torna_quando_smette_di_essere_un_artefatto():
    p, io, lei = tavolo()
    factory = in_campo(lei, FACTORY)
    factory.animata = (2, 2, "Artifact Creature — Assembly-Worker")
    aura = ruba(p, UMANO, factory)
    assert factory in io[Zona.CAMPO]
    factory.animata = None
    azioni.azioni_di_stato(p)
    assert aura in io[Zona.CIMITERO] and factory in lei[Zona.CAMPO]


def test_mirror_universe_rubato_scambia_con_l_avversaria():
    p, io, lei = tavolo()
    specchio = in_campo(lei, MIRROR)
    ruba(p, UMANO, specchio)
    io.vita, lei.vita, p.fase = 3, 18, Fase.MANTENIMENTO
    ab = analizza_abilita(specchio)[0]
    with pytest.raises(AzioneIllegale):
        azioni.attiva(p, UMANO, specchio, ab, [f"giocatore:{UMANO}"])
    azioni.attiva(p, UMANO, specchio, ab, [f"giocatore:{AI}"])
    risolvi(p)  # lo Specchio è già stato sacrificato: conta chi ha attivato, non il proprietario
    assert (io.vita, lei.vita) == (18, 3) and specchio in lei[Zona.CIMITERO]


def test_due_aure_di_controllo_vale_l_ultima():
    p, io, lei = tavolo()
    su_chi = in_campo(lei, SU_CHI)
    ruba(p, UMANO, su_chi, CONTROL)
    p.turno, p.attivo, p.priorita = 4, 1, 1
    eventi = len(p.registro.ultimi(10000))
    sua = ruba(p, AI, su_chi)
    assert su_chi in lei[Zona.CAMPO]
    assert len(p.registro.ultimi(10000)) - eventi < 12  # niente rimpalli da una parte all'altra
    azioni.distruggi(p, sua)
    azioni.azioni_di_stato(p)
    assert su_chi in io[Zona.CAMPO]  # c'è ancora la mia Control Magic


def test_persa_una_delle_mie_due_aure_l_artefatto_resta_mio():
    p, io, lei = tavolo()
    su_chi = in_campo(lei, SU_CHI)
    prima = ruba(p, UMANO, su_chi, CONTROL)
    for c in io[Zona.CAMPO]:
        c.tappata = False
    ruba(p, UMANO, su_chi)
    p.turno = 5
    azioni.distruggi(p, prima)
    azioni.azioni_di_stato(p)
    assert su_chi in io[Zona.CAMPO] and su_chi.entrata_nel_turno == 3


# ----------------------------------------------------------------------------------------- Ashnod's Transmogrant

def test_transmogrant_segnalino_e_artefatto_per_sempre():
    p, io, lei = tavolo()
    orso, su_chi = in_campo(io, ORSO), in_campo(io, SU_CHI)
    t = in_campo(io, TRANSMOGRANT)
    ab = analizza_abilita(t)[0]
    with pytest.raises(AzioneIllegale):
        azioni.attiva(p, UMANO, t, ab, [f"carta:{su_chi.id}"])  # è già un artefatto
    azioni.attiva(p, UMANO, t, ab, [f"carta:{orso.id}"])
    assert t in io[Zona.CIMITERO]
    risolvi(p)
    assert (orso.forza_attuale, orso.costituzione_attuale) == (3, 3) and "Artifact" in orso.tipo_attuale
    orso.azzera_stato_in_campo()  # fine turno
    assert (orso.forza_attuale, orso.costituzione_attuale) == (3, 3) and "Artifact" in orso.tipo_attuale
    terror = in_mano(lei, TERROR)
    p.priorita = 1
    assert puo_lanciare(p, AI, terror, [f"carta:{orso.id}"]) is not None  # Terror: solo non artefatto
    azioni.torna_in_mano(p, orso)
    assert "Artifact" not in orso.tipo_attuale and orso.segnalini == 0


def test_transmogrant_e_steal_artifact_rubano_una_creatura():
    p, io, lei = tavolo()
    angelo = in_campo(lei, SERRA)
    trasmuta(p, UMANO, angelo)
    aura = ruba(p, UMANO, angelo)
    assert angelo in io[Zona.CAMPO] and (angelo.forza_attuale, angelo.costituzione_attuale) == (5, 5)
    assert aura in io[Zona.CAMPO] and p.ha_debolezza_da_evocazione(angelo)


# ------------------------------------------------------------------------------------------------ Diamond Valley

def test_diamond_valley_dal_tavolo_con_i_segnalini():
    p, io, _ = tavolo()
    valle, orso, angelo = in_campo(io, VALLEY), in_campo(io, ORSO), in_campo(io, SERRA)
    angelo.segnalini, angelo.danni = 1, 2  # la costituzione è 5: i danni non la abbassano
    messaggio = esegui(p, UMANO, analizza(f"attiva {valle.id} 1 su {angelo.id}"))
    assert "sacrificato Serra Angel" in messaggio
    assert angelo in io[Zona.CIMITERO] and valle.tappata and io.vita == 20
    risolvi(p)
    assert io.vita == 25 and orso in io[Zona.CAMPO]


def test_diamond_valley_senza_creature_non_si_attiva():
    p, io, _ = tavolo()
    valle = in_campo(io, VALLEY)
    with pytest.raises(AzioneIllegale):
        azioni.attiva(p, UMANO, valle, analizza_abilita(valle)[0])


def test_la_partita_si_salva_con_le_carte_nuove_in_gioco():
    p, io, lei = tavolo()
    angelo = in_campo(lei, SERRA)
    trasmuta(p, UMANO, angelo)
    ruba(p, UMANO, angelo)
    copia = pickle.loads(pickle.dumps(p))
    assert "Artifact" in copia.trova_in_campo(angelo.id)[1].tipo_attuale


# ------------------------------------------------------------------------------------------------- l'avversaria

def test_ai_trasmuta_e_ruba_la_creatura_migliore():
    p, io, lei = tavolo(attivo=1)
    in_campo(io, ORSO)
    angelo = in_campo(io, SERRA)
    in_campo(lei, TRANSMOGRANT)
    in_mano(lei, STEAL)
    for _ in range(12):
        if angelo in lei[Zona.CAMPO]:
            break
        (avversaria.agisci(p, AI) if p.giocatore_con_priorita.nome == AI else azioni.passa_priorita(p, UMANO))
    assert angelo in lei[Zona.CAMPO] and p.turno == 3


def test_ai_non_spreca_steal_su_un_mox_con_la_mano_piena():
    p, io, lei = tavolo(attivo=1)
    in_campo(io, MOX)
    aura = in_mano(lei, STEAL)
    assert avversaria.bersaglio_aura(p, AI, aura) is not None
    for _ in range(4):
        in_mano(lei, SERRA)
    assert avversaria.bersaglio_aura(p, AI, aura) is None


def test_ai_sacrifica_la_creatura_colpita_ma_non_quella_solo_tappata():
    p, io, lei = tavolo()
    in_campo(lei, VALLEY)
    angelo = in_campo(lei, SERRA)
    azioni.lancia(p, UMANO, in_mano(io, TWIDDLE), [f"carta:{angelo.id}"])
    azioni.passa_priorita(p, UMANO)
    assert avversaria.valle_da_usare(p, AI) is None
    p, io, lei = tavolo()
    in_campo(lei, VALLEY)
    orso = in_campo(lei, ORSO)
    azioni.lancia(p, UMANO, in_mano(io, BOLT), [f"carta:{orso.id}"])
    azioni.passa_priorita(p, UMANO)
    avversaria.agisci(p, AI)
    risolvi(p)
    assert lei.vita == 22 and orso in lei[Zona.CIMITERO]


def test_ai_usa_la_valle_per_non_morire():
    p, io, lei = tavolo()
    in_campo(lei, VALLEY)
    in_campo(lei, ORSO)
    lei.vita = 3
    azioni.lancia(p, UMANO, in_mano(io, BOLT), [f"giocatore:{AI}"])
    azioni.passa_priorita(p, UMANO)
    avversaria.agisci(p, AI)
    risolvi(p)
    assert lei.vita == 2 and p.vincitore is None


def test_ai_pompa_col_transmogrant_dopo_i_blocchi():
    p, io, lei = tavolo()
    mio, suo = in_campo(io, ORSO), in_campo(lei, ORSO)
    in_campo(lei, TRANSMOGRANT)
    p.fase = Fase.COMBATTIMENTO
    from app.engine.stato import Combattimento
    p.combattimento = Combattimento(attaccanti=[mio.id], blocchi={mio.id: [suo.id]}, attaccanti_dichiarati=True,
                                    bloccanti_dichiarati=True)
    p.priorita = 1
    scelta = avversaria.transmogrant_da_usare(p, AI)
    assert scelta and scelta[2] == [f"carta:{suo.id}"]


def test_secondo_transmogrant_sulla_stessa_creatura_dice_perche_no():
    """Marco, 2026-12-22: «più di uno non va su una creatura, perché?». La carta dice «target nonartifact creature»."""
    p = nuova_partita({UMANO: [Carta("Island", "Basic Land — Island") for _ in range(20)],
                       AI: [Carta("Island", "Basic Land — Island") for _ in range(20)]}, seed=3)
    p.mulligan = {}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    orso, uno, due = Carta(*ORSO), Carta(*TRANSMOGRANT), Carta(*TRANSMOGRANT)
    p.giocatore(UMANO)[Zona.CAMPO].extend([orso, uno, due])
    esegui(p, UMANO, analizza(f"attiva {uno.id} 1 su {orso.id}"))
    azioni.passa_priorita(p, UMANO)
    azioni.passa_priorita(p, AI)
    assert orso.segnalini == 1 and orso.anche_artefatto
    campo = next(g for g in vista(p)["giocatori"] if g["nome"] == UMANO)["campo"]
    (ab,) = next(c for c in campo if c["id"] == due.id)["attivabili"]
    assert not ab["ora"] and ab["senza_bersagli"] and "un secondo non la può bersagliare" in ab["motivo"]
