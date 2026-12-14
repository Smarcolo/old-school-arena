"""Promemoria di sideboard: archetipo dell'avversaria, studio del banco per i mazzi di Marco, storico del Dojo."""
from app.ai import consigli
from app.engine.stato import Carta


def _info():
    return {"Counterspell": Carta("Counterspell", "Instant", "{U}{U}", testo="Counter target spell."),
            "Mana Drain": Carta("Mana Drain", "Instant", "{U}{U}", testo="Counter target spell. ..."),
            "Serra Angel": Carta("Serra Angel", "Creature — Angel", "{3}{W}{W}", 4, 4),
            "Juzám Djinn": Carta("Juzám Djinn", "Creature — Djinn", "{2}{B}{B}", 5, 5),
            "Hymn to Tourach": Carta("Hymn to Tourach", "Sorcery", "{B}{B}"),
            "Island": Carta("Island", "Basic Land — Island")}


def test_archetipi():
    info = _info()
    assert consigli.archetipo({"Counterspell": 4, "Mana Drain": 2, "Serra Angel": 2, "Island": 20}, info) == "The Deck"
    assert consigli.archetipo({"Juzám Djinn": 4, "Hymn to Tourach": 4, "Island": 20}, info) == "Nero"


def test_promemoria_con_studio_e_storico():
    storico = [{"avversaria": "Nero di Bob", "esito": "persa", "errori": [{"chiave": "attacco"}]},
               {"avversaria": "Nero di Bob", "esito": "vinta", "errori": [{"chiave": "attacco"}]},
               {"avversaria": "Altro", "esito": "vinta", "errori": []}]
    righe = consigli.promemoria("Erhnamgeddon v2", {"Red Elemental Blast": 2}, "Nero di Bob",
                                {"Juzám Djinn": 4, "Hymn to Tourach": 4}, _info(), storico)
    testo = " ".join(righe)
    assert "tipo Nero" in testo and "+1 Balance" in testo and "non hai: Balance" in testo
    assert "2 partite analizzate: 1 vinte, 1 perse" in testo and "attacco (2 volte)" in testo
