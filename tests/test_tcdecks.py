import random
import sqlite3

from app.cards import database, mazzi, scryfall, tcdecks

FORMATO = """
<table class="tourney_list">
<tr><th>Tournament Name</th><th>Players</th><th>Date</th></tr>
<tr><td><a href="deck.php?id=43448">X-point Old School Online Monthly #62</a></td><td>24</td><td>10/10/2026</td></tr>
<tr><td><a href="https://www.tcdecks.net/deck.php?id=43400">Hurloon Battle</a></td><td>30</td><td>03/10/2026</td></tr>
<tr><td><a href="deck.php?id=43448">X-point Old School Online Monthly #62</a></td><td>24</td><td>10/10/2026</td></tr>
</table>"""

TORNEO = """
<table>
<tr><th>Position</th><th>Archetype</th><th>Player</th></tr>
<tr><td>2</td><td><a href="deck.php?id=43448&amp;iddeck=900002">Atog</a></td><td>Ivan V.</td></tr>
<tr><td>1</td><td><a href="deck.php?id=43448&amp;iddeck=900001">Disco Troll</a></td><td>Oleg E.</td></tr>
<tr><td>3</td><td><a href="deck.php?id=43448&iddeck=900003">Lion Dib</a></td><td>Grigoriy K.</td></tr>
</table>"""

# Due forme diverse di pagina del mazzo: righe di tabella e testo con <br>
MAZZO_TABELLA = """
<table><tr><th>Creatures (4)</th></tr>
<tr><td>4 <a href="#">Savannah Lions</a></td></tr>
<tr><th>Instants (8)</th></tr>
<tr><td>4 <a>Lightning Bolt</a></td></tr><tr><td>4 <a>Swords to Plowshares</a></td></tr>
<tr><th>Lands (20)</th></tr><tr><td>20 <a>Plateau</a></td></tr>
<tr><td>28 cards</td></tr>
<tr><th>Sideboard (3)</th></tr><tr><td>3 <a>Disenchant</a></td></tr></table>"""
MAZZO_BR = """<div class="deck">4 Savannah Lions<br>4 Lightning Bolt<br/>4 Swords to Plowshares<br>
20 Plateau<br>Sideboard<br>3 Disenchant<br></div>"""


def test_tornei_recenti():
    tornei = tcdecks.tornei_recenti(FORMATO)
    assert [(t.id, t.nome) for t in tornei] == [("43448", "X-point Old School Online Monthly #62"), ("43400", "Hurloon Battle")]


def test_mazzi_del_torneo_ordinati_per_posizione():
    voci = tcdecks.mazzi_del_torneo(TORNEO, "43448", quanti=2)
    assert [(v.iddeck, v.nome, v.posizione, v.giocatore) for v in voci] == [
        ("900001", "Disco Troll", 1, "Oleg E."), ("900002", "Atog", 2, "Ivan V.")]


def test_lista_dal_mazzo_in_due_formati():
    for pagina in (MAZZO_TABELLA, MAZZO_BR):
        mazzo, side = tcdecks.lista_dal_mazzo(pagina)
        assert mazzo == {"Savannah Lions": 4, "Lightning Bolt": 4, "Swords to Plowshares": 4, "Plateau": 20}
        assert side == {"Disenchant": 3}


class Pagina:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass


def finto_get(pagine):
    def get(url, **kw):
        for chiave, testo in pagine.items():
            if url.endswith(chiave):
                return Pagina(testo)
        raise OSError(f"404 {url}")
    return get


def test_importa_e_scelta_automatica(conn):
    lista = MAZZO_BR.replace("20 Plateau", "48 Plateau")  # 60 carte
    get = finto_get({"format=Old+School": FORMATO, "deck.php?id=43448": TORNEO, "deck.php?id=43400": "<p>vuoto</p>",
                     "iddeck=900001": lista, "iddeck=900002": lista.replace("Savannah Lions", "Carta Ignota"),
                     "iddeck=900003": "<p>niente</p>"})
    res = tcdecks.importa(conn, tornei=2, get=get, pausa=0)
    assert len(res.salvati) == 2 and res.carte_sconosciute == {"Carta Ignota"}
    assert any("lista non letta" in e for e in res.errori)
    voci = mazzi.elenco(conn, "tcdecks")
    assert {v["info"]["posizione"] for v in voci} == {1, 2} and voci[0]["info"]["url"].startswith("https://www.tcdecks.net/")
    # dal 2026-10-29 l'avversaria automatica sceglie solo tra i mazzi caricati dall'utente, mai quelli di TCDecks
    assert mazzi.scegli_mazzo_avversaria(conn, random.Random(1)) is None


def test_nessun_mazzo_tcdecks(conn):
    assert mazzi.scegli_mazzo_avversaria(conn, random.Random(1)) is None


def test_errore_di_rete(conn):
    res = tcdecks.importa(conn, get=finto_get({}), pausa=0)
    assert res.salvati == [] and "non raggiungibile" in res.errori[0]


def test_migrazione_database_vecchio(tmp_path):
    vecchio = sqlite3.connect(tmp_path / "v.sqlite")
    vecchio.execute("CREATE TABLE mazzi (nome TEXT PRIMARY KEY, mazzo TEXT NOT NULL, "
                    "sideboard TEXT NOT NULL DEFAULT '{}', aggiornato TEXT)")
    vecchio.execute("INSERT INTO mazzi VALUES ('Vecchio', ?, '{}', NULL)", ('{"Forest": 20}',))
    vecchio.commit()
    conn = database.connetti(tmp_path / "v.sqlite")
    assert mazzi.elenco(conn)[0]["origine"] == ""


class Json:
    def __init__(self, dati):
        self.dati = dati

    def json(self):
        return self.dati

    def raise_for_status(self):
        pass


def test_import_scryfall_a_pagine(conn):
    pagine = [
        {"data": [{"name": "Lightning Bolt", "set": "lea", "type_line": "Instant", "mana_cost": "{R}", "oracle_text": "x"}],
         "has_more": True, "next_page": "https://api.scryfall.com/cards/search?page=2"},
        {"data": [{"name": "Lightning Bolt", "set": "2ed", "type_line": "Instant", "mana_cost": "{R}", "oracle_text": "x"},
                  {"name": "Juzám Djinn", "set": "arn", "type_line": "Creature — Djinn", "mana_cost": "{2}{B}{B}",
                   "power": "5", "toughness": "5", "oracle_text": "y"}], "has_more": False}]
    chiamate = []

    def get(url, params=None, **kw):
        chiamate.append((url, params))
        return Json(pagine[len(chiamate) - 1])

    n = scryfall.importa(conn, get=get, pausa=0)
    assert n == 2 and "e:sum" in chiamate[0][1]["q"] and chiamate[1][1] is None
    assert database.cerca(conn, "Lightning Bolt") and conn.execute(
        "SELECT set_codici FROM carte WHERE nome='Lightning Bolt'").fetchone()[0] == "2ed,lea"


def test_importa_url(conn):
    lista = MAZZO_BR.replace("20 Plateau", "48 Plateau")
    get = finto_get({"iddeck=5": "<title>Lion Dib - TC Decks</title>" + lista})
    res = tcdecks.importa_url(conn, "https://www.tcdecks.net/deck.php?id=4&iddeck=5", get=get)
    assert res.salvati == ["TC Lion Dib - TC Decks"]
    assert "serve l'indirizzo" in tcdecks.importa_url(conn, "https://example.com", get=get).errori[0]


def test_nomi_con_accenti_arabi_e_pari_merito():
    mazzo, _ = tcdecks.lista_dal_mazzo("<div>4 Dandân</div><div>1 Ring of Ma'rûf</div><div>1 El-Hajjâj</div>")
    assert mazzo == {"Dandân": 4, "Ring of Ma'rûf": 1, "El-Hajjâj": 1}
    righe = "".join(f'<tr><td>5</td><td><a href="deck.php?id=9&iddeck={i}">M{i}</a></td></tr>' for i in range(4))
    assert [v.posizione for v in tcdecks.mazzi_del_torneo(righe, "9")] == [1, 2, 3, 4]


# Scelta del torneo dentro il gioco (2026-10-28): gli ultimi tornei con il nome completo e la top 8 per id
SEI_TORNEI = "".join(f'<tr><td><a href="deck.php?id={44800 - i}">Torneo numero {i} (Swedish) 2026</a></td></tr>'
                     for i in range(1, 7))


def test_ultimi_cinque_tornei_con_il_nome_completo():
    tornei = tcdecks.ultimi_tornei(get=finto_get({"format=Old+School": SEI_TORNEI}))
    assert [t.nome for t in tornei] == [f"Torneo numero {i} (Swedish) 2026" for i in range(1, 6)]
    assert tornei[0].id == "44799"


def test_ultimi_tornei_senza_rete_solleva_l_errore():
    import pytest
    with pytest.raises(OSError):
        tcdecks.ultimi_tornei(get=finto_get({}))


def test_carica_torneo_per_id_non_per_nome(conn):
    """Due tornei con nomi simili: vale l'id scelto dall'elenco, non la ricerca per parte del nome."""
    lista = MAZZO_BR.replace("20 Plateau", "48 Plateau")
    elenco = ('<a href="deck.php?id=1">Old School Monthly #2</a><a href="deck.php?id=2">Old School Monthly #1</a>')
    get = finto_get({"format=Old+School": elenco, "deck.php?id=2": TORNEO.replace("43448", "2"),
                     "deck.php?id=1": "<p>vuoto</p>", "iddeck=900001": lista, "iddeck=900002": lista,
                     "iddeck=900003": lista})
    top = tcdecks.carica_torneo(conn, "Old School Monthly", get=get, pausa=0, id_torneo="2")
    assert top.torneo == "Old School Monthly #1" and [v.posizione for v, _, _ in top.mazzi] == [1, 2, 3]


# Import ogni 15 giorni (2026-10-28): intestazioni standard, tornei già salvati non riscaricati
from datetime import date

LISTA_60 = MAZZO_BR.replace("20 Plateau", "48 Plateau")
OTTO = "".join(f'<tr><td>{i}</td><td><a href="deck.php?id=43448&amp;iddeck={900000 + i}">Mazzo {i}</a></td>'
               f'<td>G{i}</td></tr>' for i in range(1, 9))
PAGINE_UN_TORNEO = {"format=Old+School": '<a href="deck.php?id=43448">Old School Monthly #62</a>',
                    "deck.php?id=43448": OTTO, **{f"iddeck={900000 + i}": LISTA_60 for i in range(1, 9)}}


def contatore(pagine):
    get, richieste = finto_get(pagine), []
    def conta(url, **kw):
        richieste.append((url, kw.get("headers", {})))
        return get(url, **kw)
    return conta, richieste


def test_intestazioni_standard_con_nome_riconoscibile(conn):
    get, richieste = contatore(PAGINE_UN_TORNEO)
    tcdecks.importa(conn, get=get, pausa=0)
    assert len(richieste) == 10  # elenco, torneo, 8 mazzi
    for _, h in richieste:
        assert h["User-Agent"].startswith("OldSchoolArena/") and "Mozilla" not in h["User-Agent"]
        assert h["Accept"].startswith("text/html") and h["Accept-Language"].startswith("it")


def test_torneo_gia_salvato_non_si_riscarica(conn):
    get, richieste = contatore(PAGINE_UN_TORNEO)
    assert len(tcdecks.importa(conn, get=get, pausa=0).salvati) == 8
    richieste.clear()
    res = tcdecks.importa(conn, get=get, pausa=0)
    assert res.salvati == [] and res.gia_salvati == ["Old School Monthly #62"] and len(richieste) == 1
    richieste.clear()
    top = tcdecks.carica_torneo(conn, "", get=get, pausa=0)  # la top 8 per il torneo: dai mazzi salvati
    assert len(richieste) == 1 and not top.errori and [v.posizione for v, _, _ in top.mazzi] == list(range(1, 9))


def test_import_ogni_15_giorni(conn, tmp_path, monkeypatch):
    file = tmp_path / "ultimo.txt"
    monkeypatch.setattr(tcdecks, "_file_ultimo_import", lambda: file)
    get, richieste = contatore(PAGINE_UN_TORNEO)
    assert tcdecks.importa_se_scaduto(conn, oggi=date(2026, 10, 28), get=get, pausa=0).salvati
    assert file.read_text().strip() == "2026-10-28"
    for giorno in (29, 31):  # 1 e 3 giorni dopo: niente
        assert tcdecks.importa_se_scaduto(conn, oggi=date(2026, 10, giorno), get=get, pausa=0) is None
    assert tcdecks.importa_se_scaduto(conn, oggi=date(2026, 11, 11), get=get, pausa=0) is None  # 14 giorni
    assert tcdecks.importa_se_scaduto(conn, oggi=date(2026, 11, 12), get=get, pausa=0) is not None  # 15 giorni
    assert file.read_text().strip() == "2026-11-12"


def test_senza_rete_si_riprova_al_prossimo_avvio(conn, tmp_path, monkeypatch):
    file = tmp_path / "ultimo.txt"
    file.write_text("2026-09-01\n")
    monkeypatch.setattr(tcdecks, "_file_ultimo_import", lambda: file)
    res = tcdecks.importa_se_scaduto(conn, oggi=date(2026, 10, 28), get=finto_get({}), pausa=0)
    assert res.errori and file.read_text().strip() == "2026-09-01"  # data non aggiornata
    file.write_text("rovinato")
    assert tcdecks.importa_se_scaduto(conn, oggi=date(2026, 10, 28), get=finto_get({}), pausa=0) is not None


# La pagina che TCDecks dava il 2026-10-28 al posto del torneo (verifica anti-bot con JavaScript): non si aggira
VERIFICA = """<!DOCTYPE html><html lang="es"><head><meta charset="UTF-8"><title>Verificación en curso...</title>
<script>document.cookie = "verificado=1; path=/; max-age=3600"; location.reload();</script></head>
<body><p>Verificando que no eres un bot...</p></body></html>"""


def test_verifica_anti_bot_riconosciuta_e_non_insiste(conn, tmp_path, monkeypatch):
    file = tmp_path / "ultimo.txt"
    monkeypatch.setattr(tcdecks, "_file_ultimo_import", lambda: file)
    get, richieste = contatore({"format=Old+School": SEI_TORNEI, **{f"deck.php?id={44800 - i}": VERIFICA for i in range(1, 7)}})
    res = tcdecks.importa_se_scaduto(conn, oggi=date(2026, 10, 28), get=get, pausa=0)
    assert res.salvati == [] and len(res.errori) == 1 and "non sei un bot" in res.errori[0]
    assert len(richieste) == 2  # elenco + primo torneo, poi si ferma
    assert all("Cookie" not in h and "cookie" not in h for _, h in richieste)  # nessun cookie finto
    assert not file.exists()  # si riprova al prossimo avvio
    top = tcdecks.carica_torneo(conn, "", get=get, pausa=0)
    assert not top.mazzi and "non sei un bot" in top.errori[0]


def test_pagina_del_torneo_senza_mazzi_e_un_errore(conn):
    get, _ = contatore({"format=Old+School": PAGINE_UN_TORNEO["format=Old+School"], "deck.php?id=43448": "<p>vuota</p>"})
    res = tcdecks.importa(conn, get=get, pausa=0)
    assert res.errori == ["Old School Monthly #62: nessun mazzo trovato nella pagina del torneo"]


def test_top_otto_dall_elenco_e_copia_locale(conn, tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(tcdecks, "FILE_TORNEI", tmp_path / "tornei.json")
    lista = {"Plateau": 48, "Savannah Lions": 12}
    dati = {"tornei": [{"id": "43448", "nome": "Monthly #62", "url": "u", "mazzi": [
        {"posizione": i, "nome": f"Mazzo {i}", "giocatore": "G", "mazzo": lista, "sideboard": {}} for i in range(1, 9)]}]}

    class Risposta:
        status_code = 200
        def json(self):
            return dati
    assert tcdecks.elenco_tornei(get=lambda url, **kw: Risposta())["tornei"][0]["nome"] == "Monthly #62"
    senza_rete = finto_get({})
    assert json.loads((tmp_path / "tornei.json").read_text())["tornei"]  # copia locale per quando manca la rete
    top = tcdecks.top_otto_dall_elenco(conn, "43448", get=senza_rete)
    assert top.torneo == "Monthly #62" and len(top.mazzi) == 8
    assert len(mazzi.elenco(conn, tcdecks.ORIGINE)) == 8  # salvati: l'avversaria li può usare
    assert tcdecks.top_otto_dall_elenco(conn, "1", get=senza_rete).errori


def test_lista_nella_tabella_vera_di_tcdecks():
    """Intestazione «Sideboard» sopra le colonne; mazzo diviso in sezioni, sideboard senza (e ripetuta, annidata)."""
    carta = lambda n, nome: f'{n} <a class="screenshot" href="x" name="{nome}">{nome}</a><br />'
    pagina = ('<table class="table_deck"><tr><th colspan="2"> Mario playing Mardu </th><th>Position: 1 </th></tr>'
              '<tr><th colspan="2"> Deck Name: Kiwisdu </th><th scope="hide"> Sideboard </th></tr><tr align="left">'
              f'<td><h6>Creatures [4]</h6>{carta(4, "Hypnotic Specter")}<h6>Instants [4]</h6>{carta(4, "Lightning Bolt")}</td>'
              f'<td><h6>Land [52]</h6>{carta(52, "Swamp")}</td>'
              f'<td><table><tr><td>{carta(3, "Disenchant")}{carta(2, "Terror")}</td></tr><tr><td>5 Cards</td></tr></table></td>'
              '</tr></table>')
    mazzo, side = tcdecks.lista_dal_mazzo(pagina)
    assert mazzo == {"Hypnotic Specter": 4, "Lightning Bolt": 4, "Swamp": 52}
    assert side == {"Disenchant": 3, "Terror": 2}


TORNEO_OTTO = "<title>X-point Old School Online Monthly #62 - TCDecks</title><table>" + "".join(
    f'<tr><td>{i}</td><td><a href="deck.php?id=43448&amp;iddeck=9000{i}">Mazzo {i}</a></td><td>Giocatore {i}</td></tr>'
    for i in range(1, 9)) + "</table>"


def test_raccogli_tornei_per_il_file_su_github(tmp_path, monkeypatch):
    lista = MAZZO_BR.replace("20 Plateau", "48 Plateau")
    pagine = {"format=Old+School": FORMATO, "deck.php?id=43448": TORNEO_OTTO, "deck.php?id=43400": "<p>vuoto</p>"}
    pagine |= {f"iddeck=9000{i}": lista for i in range(1, 9)}
    dati = tcdecks.raccogli_tornei(5, get=finto_get(pagine), pausa=0)
    (torneo,) = dati["tornei"]
    assert torneo["nome"] == "X-point Old School Online Monthly #62"
    assert torneo["data"] == "10/10/2026" and torneo["giocatori"] == 24
    assert [m["posizione"] for m in torneo["mazzi"]] == list(range(1, 9))
    assert torneo["mazzi"][0]["sideboard"] == {"Disenchant": 3}
    assert any("Hurloon Battle" in e for e in dati["errori"])  # senza mazzi: saltato e spiegato
