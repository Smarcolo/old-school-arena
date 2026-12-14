"""Chaos Orb (richiesta del 2026-10-28): «If Chaos Orb is on the battlefield» alla risoluzione, e l'avversaria che lo
usa da giocatrice esperta: in risposta al Chaos Orb avversario (sull'Orb che la colpisce), quando il suo sta per
andarsene, e di sua iniziativa sui motori come Sylvan Library."""
import pytest

from app.ai import avversaria, ricerca
from app.engine import azioni
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

MULTI = "Land — Plains Island Swamp Mountain Forest"
TESTO_ORB = ("{1}, {T}: If Chaos Orb is on the battlefield, flip Chaos Orb onto the battlefield from a height of at "
             "least one foot. Destroy each nontoken permanent touched by Chaos Orb. Then destroy Chaos Orb.")


def orb():
    return Carta("Chaos Orb", "Artifact", "{2}", None, None, TESTO_ORB)


def specter():
    return Carta("Hypnotic Specter", "Creature — Specter", "{1}{B}{B}", 2, 2, "Flying")


def angelo():
    return Carta("Serra Angel", "Creature — Angel", "{3}{W}{W}", 4, 4, "Flying, vigilance")


def orso():
    return Carta("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2)


def biblioteca():
    return Carta("Sylvan Library", "Enchantment", "{1}{G}", None, None,
                 "At the beginning of your draw step, you may draw two additional cards.")


@pytest.fixture
def p():
    """A = l'umano, B = l'avversaria AI. Turno di A, fase principale, otto terre per uno."""
    partita = nuova_partita({"A": [Carta(f"A{i}", "Instant", "{U}") for i in range(30)],
                             "B": [Carta(f"B{i}", "Instant", "{U}") for i in range(30)]}, seed=4)
    partita.turno = 3
    partita.fase = Fase.PRINCIPALE_1
    for g in partita.giocatori:
        g[Zona.CAMPO].extend(Carta("Terra", MULTI) for _ in range(8))
    return partita


@pytest.fixture(autouse=True)
def senza_ricerca():
    with ricerca.spenta():
        yield


def in_campo(p, chi, c):
    c.proprietario, c.entrata_nel_turno = chi, 1
    p.giocatore(chi)[Zona.CAMPO].append(c)
    return c


def lancia_orb(p, chi, o, bersaglio):
    azioni.attiva(p, chi, o, analizza_abilita(o)[0], [f"carta:{bersaglio.id}"])


def risolvi(p):
    while p.pila and not p.scelta:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def cimitero(p, chi):
    return p.giocatore(chi)[Zona.CIMITERO]


# --- regola ---------------------------------------------------------------------------------------------------------

def test_orb_distrutto_in_risposta_non_cade_su_niente(p):
    mio, suo, drago = in_campo(p, "A", orb()), in_campo(p, "B", orb()), in_campo(p, "B", angelo())
    lancia_orb(p, "A", mio, drago)
    azioni.passa_priorita(p, "A")
    lancia_orb(p, "B", suo, mio)  # in risposta: il suo Orb cade sul mio
    risolvi(p)
    assert drago in p.giocatore("B")[Zona.CAMPO]
    assert mio in cimitero(p, "A") and suo in cimitero(p, "B")


def test_orb_in_campo_distrugge_il_bersaglio_e_se_stesso(p):
    mio, drago = in_campo(p, "A", orb()), in_campo(p, "B", angelo())
    lancia_orb(p, "A", mio, drago)
    risolvi(p)
    assert drago in cimitero(p, "B") and mio in cimitero(p, "A")


def test_bersaglio_sparito_l_orb_resta_in_campo(p):
    """Se il bersaglio non c'è più l'abilità non ha effetto: l'Orb (tappato) non si distrugge."""
    mio, suo, drago = in_campo(p, "A", orb()), in_campo(p, "B", orb()), in_campo(p, "A", angelo())
    p.priorita = 1
    lancia_orb(p, "B", suo, mio)
    azioni.passa_priorita(p, "B")
    lancia_orb(p, "A", mio, drago)  # il mio cade sul mio angelo prima che arrivi il suo (solo per la prova)
    risolvi(p)
    assert suo in p.giocatore("B")[Zona.CAMPO]


# --- avversaria in risposta -----------------------------------------------------------------------------------------

def test_risponde_al_mio_orb_sul_suo_specter_colpendo_il_mio_orb(p):
    """La segnalazione: Chaos Orb sul suo Hypnotic Specter, lei aveva il suo Orb e lo lasciava morire."""
    mio, suo, spettro = in_campo(p, "A", orb()), in_campo(p, "B", orb()), in_campo(p, "B", specter())
    lancia_orb(p, "A", mio, spettro)
    azioni.passa_priorita(p, "A")
    avversaria.agisci(p, "B")
    assert p.pila[-1].controllore == "B" and p.pila[-1].bersagli == [f"carta:{mio.id}"]
    risolvi(p)
    assert spettro in p.giocatore("B")[Zona.CAMPO]
    assert mio in cimitero(p, "A") and suo in cimitero(p, "B")


def test_risponde_anche_per_un_suo_angelo(p):
    mio, _, suo_angelo = in_campo(p, "A", orb()), in_campo(p, "B", orb()), in_campo(p, "B", angelo())
    in_campo(p, "A", orso())
    lancia_orb(p, "A", mio, suo_angelo)
    azioni.passa_priorita(p, "A")
    avversaria.agisci(p, "B")
    risolvi(p)
    assert suo_angelo in p.giocatore("B")[Zona.CAMPO]


def test_se_il_suo_permanente_vale_poco_colpisce_il_mio_migliore(p):
    """Il mio Orb sulla sua terra mentre io ho Serra Angel: meglio far cadere il suo sull'angelo."""
    mio, _ = in_campo(p, "A", orb()), in_campo(p, "B", orb())
    mio_angelo = in_campo(p, "A", angelo())
    sua_terra = p.giocatore("B")[Zona.CAMPO][0]
    lancia_orb(p, "A", mio, sua_terra)
    azioni.passa_priorita(p, "A")
    avversaria.agisci(p, "B")
    assert p.pila[-1].controllore == "B" and p.pila[-1].bersagli == [f"carta:{mio_angelo.id}"]
    risolvi(p)
    assert mio_angelo in cimitero(p, "A") and sua_terra in cimitero(p, "B")


def test_se_il_mio_orb_colpisce_il_suo_lo_usa_sul_mio_migliore(p):
    mio, suo = in_campo(p, "A", orb()), in_campo(p, "B", orb())
    mio_angelo = in_campo(p, "A", angelo())
    lancia_orb(p, "A", mio, suo)
    azioni.passa_priorita(p, "A")
    avversaria.agisci(p, "B")
    assert p.pila[-1].controllore == "B" and p.pila[-1].bersagli == [f"carta:{mio_angelo.id}"]
    risolvi(p)
    assert mio_angelo in cimitero(p, "A") and suo in cimitero(p, "B")


def test_se_disenchant_colpisce_il_suo_orb_lo_lancia_prima(p):
    suo, mia_biblioteca = in_campo(p, "B", orb()), in_campo(p, "A", biblioteca())
    disenchant = Carta("Disenchant", "Instant", "{W}", None, None, "Destroy target artifact or enchantment.")
    disenchant.proprietario = "A"
    p.giocatore("A")[Zona.MANO].append(disenchant)
    azioni.lancia(p, "A", disenchant, [f"carta:{suo.id}"])
    azioni.passa_priorita(p, "A")
    avversaria.agisci(p, "B")
    assert p.pila[-1].controllore == "B" and p.pila[-1].bersagli == [f"carta:{mia_biblioteca.id}"]
    risolvi(p)
    assert mia_biblioteca in cimitero(p, "A") and suo in cimitero(p, "B")


def test_non_risponde_alle_proprie_magie_ne_senza_orb_pronto(p):
    suo, spettro = in_campo(p, "B", orb()), in_campo(p, "B", specter())
    mio = in_campo(p, "A", orb())
    suo.tappata = True  # già usato: non può rispondere
    lancia_orb(p, "A", mio, spettro)
    azioni.passa_priorita(p, "A")
    assert avversaria.orb_da_lanciare(p, "B") is None


# --- avversaria di sua iniziativa -----------------------------------------------------------------------------------

def suo_turno(p):
    p.attivo = p.priorita = 1  # B


@pytest.mark.parametrize("bersaglio", [biblioteca, angelo, specter])
def test_nella_sua_principale_colpisce_i_bersagli_che_valgono(p, bersaglio):
    suo_turno(p)
    in_campo(p, "B", orb())
    in_campo(p, "A", orso())
    scelto = in_campo(p, "A", bersaglio())
    fonte, ab, bersagli, _ = avversaria.orb_da_lanciare(p, "B")
    assert bersagli == [f"carta:{scelto.id}"]


def test_sylvan_library_prima_di_un_orso_e_senza_ricerca(p):
    suo_turno(p)
    in_campo(p, "B", orb())
    in_campo(p, "A", orso())
    lib = in_campo(p, "A", biblioteca())
    _, _, bersagli, pensaci = avversaria.orb_da_lanciare(p, "B")
    assert bersagli == [f"carta:{lib.id}"] and pensaci is False


def test_non_spreca_l_orb_su_un_orso_o_su_una_terra(p):
    suo_turno(p)
    in_campo(p, "B", orb())
    in_campo(p, "A", orso())
    assert avversaria.orb_da_lanciare(p, "B") is None


def test_di_sua_iniziativa_solo_nel_suo_turno(p):
    in_campo(p, "B", orb())
    in_campo(p, "A", biblioteca())
    assert p.giocatore_attivo.nome == "A"
    assert avversaria.orb_da_lanciare(p, "B") is None


# --- Mishra's Factory (richiesta del 2026-11-07: «non ha lanciato Chaos Orb sulla mia Mishra») ----------------------

def factory():
    return Carta("Mishra's Factory", "Land", "", None, None,
                 "{T}: Add {C}.\n{1}: Mishra's Factory becomes a 2/2 Assembly-Worker artifact creature until end of "
                 "turn. It's still a land.\n{T}: Target Assembly-Worker creature gets +1/+1 until end of turn.")


def test_nella_sua_principale_colpisce_la_factory(p):
    suo_turno(p)
    in_campo(p, "B", orb())
    in_campo(p, "A", orso())
    fab = in_campo(p, "A", factory())
    _, _, bersagli, pensaci = avversaria.orb_da_lanciare(p, "B")
    assert bersagli == [f"carta:{fab.id}"] and pensaci is True  # la ricerca conferma


def test_factory_animata_che_attacca_e_la_uccide_colpita_dopo_i_blocchi(p):
    from app.engine import combattimento
    in_campo(p, "B", orb())
    fab = in_campo(p, "A", factory())
    angel = in_campo(p, "A", angelo())
    p.giocatore("B").vita = 2
    azioni.attiva(p, "A", fab, next(a for a in analizza_abilita(fab) if a.tipo == "anima"))
    risolvi(p)
    p.fase = Fase.COMBATTIMENTO
    p.combattimento = combattimento.Combattimento()
    combattimento.dichiara_attaccanti(p, "A", [fab])
    azioni.passa_priorita(p, "A")  # B riceve la priorità dopo gli attaccanti: non ha creature per bloccare
    _, _, bersagli, _ = avversaria.orb_da_lanciare(p, "B")
    assert bersagli == [f"carta:{fab.id}"]  # non l'angelo (vale di più ma non attacca)
