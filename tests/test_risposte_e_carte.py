"""Riquadro «Puoi lanciare ora» nel turno avversario, nomi delle carte con accenti rovinati, codice di Summer Magic.

Regressione: l'avversaria lancia una creatura e tra le risposte compariva Disenchant, perché in campo c'erano
artefatti e un incantesimo... tutti tuoi (Moxen, Fellwar Stone, Millstone, Moat).
"""
import pytest

from app.api.main import UMANO, _giocabile, _risposta_sensata
from app.cards import database, mazzi
from app.cards.regole_swedish import carica_regole
from app.engine.stato import Carta, nuova_partita
from app.engine.zone import Zona

AVV = "Avversaria"


def terra(nome):
    return Carta(nome, f"Basic Land — {nome}")


def carta(nome, tipo, costo="", forza=None, costituzione=None):
    return Carta(nome, tipo, costo, forza, costituzione)


DISENCHANT = ("Disenchant", "Instant", "{W}")
SHATTER = ("Shatter", "Instant", "{1}{R}")
TERROR = ("Terror", "Instant", "{1}{B}")
GROWTH = ("Giant Growth", "Instant", "{G}")
COUNTERSPELL = ("Counterspell", "Instant", "{U}{U}")
MOX = ("Mox Sapphire", "Artifact", "{0}")
MOAT = ("Moat", "Enchantment", "{2}{W}{W}")
SOL_RING = ("Sol Ring", "Artifact", "{1}")
ORSO = ("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2)
CAVALIERE_NERO = ("Black Knight", "Creature — Human Knight", "{B}{B}", 2, 2)


def tavolo(mano, miei=(), suoi=()):
    p = nuova_partita({UMANO: [terra("Plains") for _ in range(20)], AVV: [terra("Forest") for _ in range(20)]}, seed=1)
    io, lei = p.giocatore(UMANO), p.giocatore(AVV)
    io[Zona.CAMPO].extend([terra("Plains"), terra("Plains"), terra("Swamp"), terra("Mountain"), terra("Forest"),
                           terra("Island"), terra("Island")] + [carta(*c) for c in miei])
    lei[Zona.CAMPO].extend(carta(*c) for c in suoi)
    c = carta(*mano)
    io[Zona.MANO].append(c)
    return p, c


@pytest.mark.parametrize("mano, miei, suoi, atteso", [
    (DISENCHANT, (MOX, MOAT), (ORSO,), False),  # il caso segnalato: solo artefatti e incantesimi tuoi
    (DISENCHANT, (MOX,), (ORSO, SOL_RING), True),  # Sol Ring dell'avversaria
    (DISENCHANT, (), (MOAT,), True),  # incantesimo dell'avversaria
    (DISENCHANT, (), (ORSO,), False),  # nessun bersaglio
    (SHATTER, (), (MOAT, ORSO), False),  # Shatter non colpisce gli incantesimi
    (SHATTER, (MOX,), (SOL_RING,), True),
    (TERROR, (ORSO,), (CAVALIERE_NERO,), False),  # Terror non colpisce le creature nere
    (TERROR, (), (ORSO,), True),
    (GROWTH, (ORSO,), (), True),  # Giant Growth sulla tua creatura è una risposta sensata
    (COUNTERSPELL, (), (), True),  # bersaglia la magia in pila
])
def test_risposte_proposte(mano, miei, suoi, atteso):
    p, c = tavolo(mano, miei, suoi)
    assert _risposta_sensata(p, c) is atteso


def test_disenchant_resta_lanciabile_dalla_mano_sui_tuoi_permanenti():
    """Non sparisce dalle regole: è solo tolto dal riquadro delle risposte."""
    p, c = tavolo(DISENCHANT, (MOX, MOAT), (ORSO,))
    assert _giocabile(p, c, in_mano=True) and not _risposta_sensata(p, c)


def test_vista_manda_il_campo_risposta():
    from app.api.main import vista
    p, c = tavolo(DISENCHANT, (MOX,), (ORSO,))
    mano = vista(p)["giocatori"][0]["mano"]
    voce = next(v for v in mano if v["nome"] == "Disenchant")
    assert voce["risposta"] is False


# ---------------------------------------------------------------------- legate alla giocata in pila
# Regressione (2026-10-24): l'avversaria lancia Sedge Troll con Sol Ring e Chaos Orb in campo e il riquadro proponeva
# Disenchant. Con una giocata avversaria in pila si propone solo ciò che colpisce la sua fonte o un suo bersaglio.
CHAOS_ORB = ("Chaos Orb", "Artifact", "{2}")
TROLL = ("Sedge Troll", "Creature — Troll", "{2}{R}", 2, 2)


def in_pila(p, nome_carta=None, fonte=None, bersagli=()):
    """Mette in pila una giocata dell'avversaria: una magia nuova (`nome_carta`) o l'abilità di `fonte` in campo."""
    from app.engine.stato import OggettoPila
    if fonte is not None:
        oggetto = OggettoPila(fonte, AVV, list(bersagli), abilita=object())
    else:
        oggetto = OggettoPila(carta(*nome_carta), AVV, list(bersagli))
    p.pila.append(oggetto)
    return oggetto


def suo(p, nome):
    return next(c for c in p.giocatore(AVV)[Zona.CAMPO] if c.nome == nome)


def test_disenchant_non_proposto_contro_una_creatura_anche_con_artefatti_avversari():
    p, c = tavolo(DISENCHANT, (MOX,), (SOL_RING, CHAOS_ORB))
    in_pila(p, TROLL)
    assert not _risposta_sensata(p, c)
    assert _giocabile(p, c, in_mano=True)  # resta lanciabile dalla mano su Sol Ring


def test_disenchant_proposto_contro_l_abilita_di_un_artefatto_avversario():
    p, c = tavolo(DISENCHANT, (), (SOL_RING, CHAOS_ORB))
    in_pila(p, fonte=suo(p, "Chaos Orb"))
    assert _risposta_sensata(p, c)


def test_disenchant_proposto_se_la_giocata_bersaglia_un_artefatto():
    p, c = tavolo(DISENCHANT, (), (SOL_RING,))
    in_pila(p, ("Giant Growth", "Instant", "{G}"), bersagli=[f"carta:{suo(p, 'Sol Ring').id}"])
    assert _risposta_sensata(p, c)


def test_disenchant_non_proposto_se_la_giocata_bersaglia_un_tuo_artefatto():
    """Shatter dell'avversaria sul tuo Mox: Disenchant sul tuo Mox non è una risposta da proporre."""
    p, c = tavolo(DISENCHANT, (MOX,), (ORSO,))
    mio_mox = next(x for x in p.giocatore(UMANO)[Zona.CAMPO] if x.nome == "Mox Sapphire")
    in_pila(p, SHATTER, bersagli=[f"carta:{mio_mox.id}"])
    assert not _risposta_sensata(p, c)


def test_terror_proposto_sulla_creatura_che_l_avversaria_pompa():
    p, c = tavolo(TERROR, (), (ORSO,))
    in_pila(p, GROWTH, bersagli=[f"carta:{suo(p, 'Grizzly Bears').id}"])
    assert _risposta_sensata(p, c)


def test_terror_non_proposto_contro_un_altra_creatura_lanciata():
    p, c = tavolo(TERROR, (), (ORSO,))
    in_pila(p, TROLL)
    assert not _risposta_sensata(p, c)


@pytest.mark.parametrize("mano", [COUNTERSPELL, GROWTH, ("Swords to Plowshares", "Instant", "{W}")])
def test_le_altre_risposte_restano_proposte(mano):
    p, c = tavolo(mano, (ORSO,), (SOL_RING, ORSO))
    in_pila(p, TROLL)
    assert _risposta_sensata(p, c)


def test_vista_con_creatura_in_pila_toglie_disenchant_dalle_risposte():
    from app.api.main import vista
    p, c = tavolo(DISENCHANT, (), (SOL_RING, CHAOS_ORB))
    in_pila(p, TROLL)
    voce = next(v for v in vista(p)["giocatori"][0]["mano"] if v["nome"] == "Disenchant")
    assert voce["risposta"] is False


# ---------------------------------------------------------------------- nomi con accenti
@pytest.fixture
def conn_juzam(conn):
    database.salva(conn, [{"nome": "Juzám Djinn", "tipo": "Creature — Djinn", "costo": "{2}{B}{B}",
                           "forza": 5, "costituzione": 5}])
    return conn


@pytest.mark.parametrize("scritto", [
    "Juzám Djinn", "juzám djinn", "Juzam Djinn", "JUZAM DJINN",
    "Juzám Djinn".encode("utf-8").decode("cp1252"),  # «JuzÃ¡m Djinn»: copia-incolla rovinato
    "Juzám Djinn".encode("utf-8").decode("cp1252").encode("utf-8").decode("cp1252"),  # rovinato due volte
])
def test_juzam_riconosciuto(conn_juzam, scritto):
    trovata = database.cerca(conn_juzam, scritto)
    assert trovata is not None and trovata.nome == "Juzám Djinn"


def test_mazzo_con_juzam_rovinato_corretto(conn_juzam):
    lista, sconosciute = mazzi.normalizza(conn_juzam, {"JuzÃ¡m Djinn": 4, "Forest": 56})
    assert not sconosciute and lista == {"Juzám Djinn": 4, "Forest": 56}


@pytest.mark.parametrize("scritto", ["Juzim Djinn", "Djinn", "Forest Bear"])
def test_nomi_sbagliati_restano_sconosciuti(conn_juzam, scritto):
    assert database.cerca(conn_juzam, scritto) is None


# ---------------------------------------------------------------------- set ammessi
def test_summer_magic_ha_il_codice_scryfall_giusto():
    """Su Scryfall Summer Magic / Edgar è «sum» (306 stampe); «psum» non esiste (verificato il 2026-10-23)."""
    ammessi = carica_regole().set_ammessi
    assert "sum" in ammessi and "psum" not in ammessi
    assert set(ammessi) == {"lea", "leb", "2ed", "sum", "arn", "atq", "leg", "drk"}
