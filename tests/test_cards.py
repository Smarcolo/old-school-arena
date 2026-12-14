from app.cards import database
from app.cards.regole_swedish import RegoleMazzo, valida_mazzo
from app.cards.scryfall import converti


def test_cerca_carta(conn):
    assert database.cerca(conn, "grizzly bears").forza == 2
    assert database.cerca(conn, "Carta Inesistente") is None


def test_mazzo_da_lista(conn):
    assert len(database.mazzo_da_lista(conn, {"Forest": 3, "Lightning Bolt": 1})) == 4


def test_validazione_mazzo():
    regole = RegoleMazzo(set_ammessi=["lea"], bandite=["Chaos Orb"], ristrette=["Black Lotus"])
    ok = {"Forest": 56, "Grizzly Bears": 4}
    assert valida_mazzo(ok, {}, regole) == []
    problemi = valida_mazzo({"Forest": 50, "Grizzly Bears": 5, "Black Lotus": 2, "Chaos Orb": 1}, {"Grizzly Bears": 1}, regole)
    assert any("minimo 60" in p for p in problemi)
    assert any("Grizzly Bears" in p for p in problemi)
    assert any("Black Lotus" in p and "ristretta" in p for p in problemi)
    assert any("Chaos Orb" in p and "bandita" in p for p in problemi)


def test_converti_scryfall_filtra_set():
    dati = [
        {"name": "Lightning Bolt", "set": "lea", "type_line": "Instant", "mana_cost": "{R}", "oracle_text": "x"},
        {"name": "Lightning Bolt", "set": "3ed", "type_line": "Instant", "mana_cost": "{R}", "oracle_text": "x"},
        {"name": "Lightning Bolt", "set": "m10", "type_line": "Instant", "mana_cost": "{R}", "oracle_text": "x"},
        {"name": "Tarmogoyf", "set": "fut", "type_line": "Creature", "power": "*", "toughness": "1+*"},
    ]
    righe = converti(dati, {"lea", "3ed"})
    assert len(righe) == 1 and righe[0]["set_codici"] == "3ed,lea"


def test_le_carte_di_prova_non_cancellano_quelle_di_scryfall(conn):
    from app.cards import database
    database.salva(conn, [{"nome": "Counterspell", "tipo": "Instant", "costo": "{U}{U}", "testo": "Counter target spell.",
                           "set_codici": "lea,leb", "immagine_url": "https://cards.scryfall.io/leb/counterspell.jpg"}])
    database.carica_carte_base(conn)  # come a ogni avvio
    riga = conn.execute("SELECT set_codici, immagine_url FROM carte WHERE nome = 'Counterspell'").fetchone()
    assert riga["immagine_url"] == "https://cards.scryfall.io/leb/counterspell.jpg" and riga["set_codici"] == "lea,leb"
def test_le_carte_di_prova_non_coprono_quelle_di_scryfall(conn):
    """Regressione (2026-10-28): a ogni avvio carte_base.json sovrascriveva i dati di Scryfall di 119 carte, e Field of
    Dreams (blu, {U}) risultava {W}."""
    database.salva(conn, [{"nome": "Serra Angel", "tipo": "Creature — Angel", "costo": "{3}{W}{W}", "forza": 4,
                           "costituzione": 4, "testo": "Flying\nVigilance", "set_codici": "lea,leb",
                           "immagine_url": "https://cards.scryfall.io/x.jpg"}])
    conn.execute("DELETE FROM carte WHERE nome = 'Grizzly Bears'")
    conn.execute("UPDATE carte SET costo = '{9}' WHERE nome = 'Llanowar Elves'")  # carta di prova rimasta di prova
    database.carica_carte_base(conn)  # come all'avvio del server
    angelo = conn.execute("SELECT testo, set_codici FROM carte WHERE nome = 'Serra Angel'").fetchone()
    assert tuple(angelo) == ("Flying\nVigilance", "lea,leb")  # Scryfall resta
    assert database.cerca(conn, "Grizzly Bears").forza == 2  # la mancante si aggiunge
    assert database.cerca(conn, "Llanowar Elves").costo == "{G}"  # una carta di prova si aggiorna dal JSON


def test_field_of_dreams_e_blu(conn):
    carta = database.cerca(conn, "Field of Dreams")
    assert carta.costo == "{U}" and carta.colori == {"U"}
