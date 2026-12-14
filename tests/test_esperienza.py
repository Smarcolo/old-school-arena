"""L'esperienza comune di Maestro e avversaria: impara dalle decisioni rigiocate e sposta i casi incerti."""
import pytest

from app import dojo
from app.ai import esperienza, previsione
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona


@pytest.fixture(autouse=True)
def dojo_vuoto(tmp_path, monkeypatch):
    monkeypatch.setattr(dojo, "_file", lambda: tmp_path / "dojo.json")
    dojo.dimentica_cache()
    yield
    dojo.dimentica_cache()


@pytest.fixture
def p():
    partita = nuova_partita({"A": [Carta(f"A{i}", "Instant", "{U}") for i in range(20)],
                             "B": [Carta(f"B{i}", "Instant", "{U}") for i in range(20)]}, seed=3)
    partita.turno, partita.fase = 3, Fase.PRINCIPALE_1
    return partita


def _in_campo(p, chi, carta):
    p.giocatore(chi)[Zona.CAMPO].append(carta)
    return carta


def test_chiavi_delle_mosse(p):
    serra = _in_campo(p, "A", Carta("Serra Angel", "Creature — Angel", "{3}{W}{W}", 4, 4))
    orso = _in_campo(p, "B", Carta("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2))
    wrath = Carta("Wrath of God", "Sorcery", "{2}{W}{W}")
    p.giocatore("A")[Zona.MANO].append(wrath)
    assert esperienza.chiavi(p, "A", ("attacca", (serra.id,))) == ["attacca con Serra Angel"]
    assert esperienza.chiavi(p, "A", ("attacca", ())) == ["non attaccare"]
    assert esperienza.chiavi(p, "B", ((orso.id, serra.id),), "blocco") == ["blocca con Grizzly Bears"]
    assert esperienza.chiavi(p, "A", ("lancia", wrath.id, (), 0)) == ["gioca Wrath of God"]
    assert esperienza.chiavi(p, "A", ("lancia", wrath.id, (f"carta:{orso.id}",), 0)) == ["gioca Wrath of God su una creatura avversaria"]
    assert esperienza.chiavi(p, "A", ("lancia", wrath.id, (f"carta:{serra.id}",), 0)) == ["gioca Wrath of God sulla tua creatura"]
    assert esperienza.chiavi(p, "A", ("lancia", wrath.id, ("giocatore:B",), 0)) == ["gioca Wrath of God sull'avversario"]
    assert esperienza.chiavi(p, "A", ("passa",)) == ["passa"]
    assert esperienza.chiavi(p, "A", ("regole",)) == []


def test_impara_e_sposta_le_mosse(p):
    serra = _in_campo(p, "A", Carta("Serra Angel", "Creature — Angel", "{3}{W}{W}", 4, 4))
    opzioni = [("attacca", (serra.id,)), ("attacca", ())]
    for _ in range(10):  # attaccare con la Serra ha sempre reso 20 punti più di stare fermi
        esperienza.impara(p, "A", opzioni, {0: 70, 1: 50})
    assert esperienza.valore("attacca con Serra Angel") == (10, 10.0)
    assert esperienza.valore("non attaccare") == (10, -10.0)
    piu = esperienza.spinta(p, "A", opzioni[0])
    meno = esperienza.spinta(p, "A", (serra.id,), "attacco")
    assert piu == meno > 0 > esperienza.spinta(p, "A", opzioni[1])
    assert piu <= esperienza.MASSIMO
    assert "Serra Angel" in esperienza.nota(p, "A", opzioni[0])
    assert [v["mossa"] for v in dojo.riassunto()["imparate"]["buone"]] == ["attacca con Serra Angel"]


def test_la_previsione_usa_l_esperienza_nei_casi_incerti(p, monkeypatch):
    """Due attacchi che nelle prove rendono uguale: vince quello che l'esperienza dice migliore."""
    serra = _in_campo(p, "A", Carta("Serra Angel", "Creature — Angel", "{3}{W}{W}", 4, 4))
    for _ in range(20):
        esperienza.impara(p, "A", [("attacca", (serra.id,)), ("attacca", ())], {0: 80, 1: 50})
    monkeypatch.setattr(previsione, "valuta", lambda c, nome: 0.0)
    monkeypatch.setattr(previsione, "_gioca_avanti", lambda c, fino: None)
    scelta = previsione.migliore(p, "A", [(), (serra.id,)], lambda c, o: None, "attacco")
    assert scelta == (serra.id,)
