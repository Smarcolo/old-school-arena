import pytest
from fastapi.testclient import TestClient

from app.api import main
from app.cards import database, mazzi, tcdecks
from app.engine import azioni
from app.engine.stato import Carta
from app.incontro import Lista
from app.simulazione import gioca_da_sola
from app.torneo import Partecipante, Torneo

ROSSO = {"Mountain": 18, "Gray Ogre": 10, "Lightning Bolt": 12}
VERDE = {"Forest": 18, "Grizzly Bears": 12, "War Mammoth": 10}


def costruttore(conn):
    return lambda lista: database.mazzo_da_lista(conn, lista)


def partecipanti(posto_umano=8):
    ps = [Partecipante(i, f"Mazzo {i}", f"G{i}", Lista(ROSSO if i % 2 else VERDE)) for i in range(1, 9) if i != posto_umano]
    ps.append(Partecipante(posto_umano, "Mio", "", Lista(VERDE), umano=True))
    return ps


def perdi(inc):
    while not inc.vincitore:
        azioni.concedi(inc.partita, "Tu")
        inc.registra_esito()
        if not inc.vincitore:
            inc.prossima()


def vinci(inc):
    while not inc.vincitore:
        azioni.concedi(inc.partita, "Avversaria")
        inc.registra_esito()
        if not inc.vincitore:
            inc.prossima()


def test_tabellone_e_quarti_simulati(conn):
    t = Torneo("Prova", partecipanti(), costruttore(conn), seed=1)
    quarti = t.turni[0]
    assert [(s.a.posto, s.b.posto) for s in quarti] == [(1, 8), (4, 5), (2, 7), (3, 6)]
    assert quarti[0].con_umano and quarti[0].vincitore is None
    assert all(s.vincitore and s.punteggio in ("2-0", "2-1") for s in quarti[1:])
    assert t.fase == "Quarti di finale" and t.sfida_umano() is quarti[0]


def test_eliminato_si_simula_il_resto(conn):
    t = Torneo("Prova", partecipanti(), costruttore(conn), seed=2)
    perdi(t.crea_incontro_umano({"Tu"}))
    t.registra_incontro(t.incontri[t.turni[0][0].id_incontro])
    assert t.fase == "Finito" and t.campione and not t.campione.umano and len(t.turni) == 3


def test_vincere_il_torneo(conn):
    t = Torneo("Prova", partecipanti(posto_umano=3), costruttore(conn), seed=3)
    for fase in ("Quarti di finale", "Semifinali", "Finale"):
        assert t.fase == fase
        inc = t.crea_incontro_umano({"Tu"})
        assert t.crea_incontro_umano({"Tu"}) is inc  # stessa sfida, stesso incontro
        vinci(inc)
        t.registra_incontro(inc)
    assert t.campione.umano and t.stato()["campione"] == "Tu (Mio)" and t.stato()["campione_umano"]
    with pytest.raises(ValueError):
        t.crea_incontro_umano({"Tu"})


def test_torneo_vinto_solo_dalla_finale_dell_umano(conn, monkeypatch):
    """Animazione da campione nel tavolo (2026-10-28): `torneo_vinto` solo nell'incontro della finale vinta."""
    t = Torneo("Prova", partecipanti(posto_umano=3), costruttore(conn), seed=3)
    monkeypatch.setitem(main.tornei, t.id, t)
    giocati = []
    for _ in range(3):
        inc = t.crea_incontro_umano({"Tu"})
        inc.torneo = t.id
        assert not main.vista_incontro(inc)["incontro"]["torneo_vinto"]
        vinci(inc)
        t.registra_incontro(inc)
        giocati.append(inc)
    viste = [main.vista_incontro(inc)["incontro"] for inc in giocati]
    assert [v["torneo_vinto"] for v in viste] == [False, False, True] and viste[2]["nome_torneo"] == "Prova"
    perso = Torneo("Prova", partecipanti(), costruttore(conn), seed=2)
    monkeypatch.setitem(main.tornei, perso.id, perso)
    inc = perso.crea_incontro_umano({"Tu"})
    inc.torneo = perso.id
    perdi(inc)
    perso.registra_incontro(inc)
    assert not main.vista_incontro(inc)["incontro"]["torneo_vinto"] and not perso.stato()["campione_umano"]


def test_partita_ai_contro_ai_finisce(conn):
    from app.engine.stato import nuova_partita
    p = nuova_partita({"A": database.mazzo_da_lista(conn, ROSSO), "B": database.mazzo_da_lista(conn, VERDE)}, seed=4, mulligan=True)
    assert gioca_da_sola(p) in ("A", "B")


def test_top_otto_dai_mazzi_salvati(conn):
    for i in range(1, 9):
        mazzi.salva(conn, f"TC {i}° Mazzo{i} · The Plague 5 (Swe)", ROSSO, {}, origine="tcdecks",
                    info={"torneo": "The Plague 5 (Swe)", "posizione": i, "giocatore": f"G{i}", "url": ""})
    def rotto(url, **kw):
        raise OSError("niente rete")
    top = tcdecks.carica_torneo(conn, "plague 5", get=rotto, pausa=0)
    assert top.torneo == "The Plague 5 (Swe)" and [v.posizione for v, _, _ in top.mazzi] == list(range(1, 9))
    assert "uso i mazzi già salvati" in top.errori[0]


def test_api_torneo_con_i_tuoi_mazzi():
    """La top 8 si fa solo con i mazzi caricati dall'utente: il suo più 7 a caso, posti sorteggiati, niente TCDecks."""
    for i in range(7):
        mazzi.salva(main.conn_carte, f"Torneo {i}", ROSSO if i % 2 else VERDE, {})
    mazzi.salva(main.conn_carte, "Il mio", VERDE, {})
    mazzi.salva(main.conn_carte, "TC 1° Importato · Torneo vero", ROSSO, {}, origine="tcdecks",
                info={"torneo": "Torneo vero", "posizione": 1, "giocatore": "", "url": ""})
    client = TestClient(main.app)
    r = client.post("/api/tornei", json={"mazzo": "Il mio"})
    assert r.status_code == 200, r.text
    r = r.json()
    assert r["nome"] == "Top 8 dei tuoi mazzi" and r["da_giocare"] and not r["avvisi"]
    assert sorted(p["posto"] for p in r["partecipanti"]) == list(range(1, 9))
    avversari = [p["nome"] for p in r["partecipanti"] if not p["umano"]]
    assert len(avversari) == 7 and not any("Il mio" in n or "Importato" in n for n in avversari)
    salvato = next(s for s in main.archivio.elenco() if s["id"] == r["id"])
    assert salvato["descrizione"].startswith("Top 8 dei tuoi mazzi: ")
    inc = client.post(f"/api/tornei/{r['id']}/gioca").json()
    assert inc["incontro"]["torneo"] == r["id"]
    for _ in range(6):  # perdi il tuo incontro: il resto del torneo si gioca da solo
        if inc["incontro"]["vincitore"]:
            break
        if inc["richiesta"] == "mulligan":
            inc = client.post(f"/api/partite/{inc['id']}/comando", json={"testo": "tengo"}).json()["partita"]
        inc = client.post(f"/api/partite/{inc['id']}/comando", json={"testo": "concedo"}).json()["partita"]
        if inc["incontro"]["prossima_possibile"]:
            inc = client.post(f"/api/partite/{inc['id']}/prossima").json()
    stato = client.get(f"/api/tornei/{r['id']}").json()
    assert stato["fase"] == "Finito" and stato["campione"] and not stato["da_giocare"]


def test_api_torneo_con_pochi_mazzi(monkeypatch):
    monkeypatch.setattr(main.mazzi, "tuoi_mazzi_giocabili", lambda conn, escludi=None: ["Rosso (prova)"])
    r = TestClient(main.app).post("/api/tornei", json={"mazzo": "Verde (prova)"})
    assert r.status_code == 200, r.text
    r = r.json()
    assert len([p for p in r["partecipanti"] if not p["umano"]]) == 7  # 7 volte lo stesso mazzo
    assert all("Rosso (prova)" in p["nome"] for p in r["partecipanti"] if not p["umano"])
    assert any("compare più di una volta" in a for a in r["avvisi"])


def test_api_torneo_senza_altri_mazzi(monkeypatch):
    monkeypatch.setattr(main.mazzi, "tuoi_mazzi_giocabili", lambda conn, escludi=None: [])
    r = TestClient(main.app).post("/api/tornei", json={"mazzo": "Verde (prova)"})
    assert r.status_code == 400 and "altri mazzi" in r.json()["detail"]


def test_la_sideboard_non_passa_al_turno_dopo():
    lista = Lista({"Forest": 20, "Grizzly Bears": 20}, {"War Mammoth": 2})
    from app.incontro import Incontro
    inc = Incontro(["Tu", "Avversaria"], {"Tu": lista, "Avversaria": Lista(VERDE)},
                   lambda l: [Carta(n, "Basic Land — Forest") for n, q in l.items() for _ in range(q)], seed=1)
    azioni.concedi(inc.partita, "Avversaria")
    inc.registra_esito()
    inc.cambia_sideboard("Tu", {"War Mammoth": 2}, {"Grizzly Bears": 2})
    assert lista.mazzo == {"Forest": 20, "Grizzly Bears": 20} and lista.sideboard == {"War Mammoth": 2}


def _risposta_403(url, **kw):
    import httpx
    if "format.php" in url:
        return httpx.Response(200, text='<a href="deck.php?id=44640">The Plague 5 (Swe)</a>', request=httpx.Request("GET", url))
    return httpx.Response(403, request=httpx.Request("GET", url))


def test_pagina_del_torneo_rifiutata_usa_i_mazzi_salvati(conn):
    for i in range(1, 8):  # sette su otto: la top 8 non è completa, quindi si prova a scaricarla
        mazzi.salva(conn, f"TC {i}° Mazzo{i} · The Plague 5 (Swe)", ROSSO, {}, origine="tcdecks",
                    info={"torneo": "The Plague 5 (Swe)", "posizione": i, "giocatore": f"G{i}", "url": ""})
    top = tcdecks.carica_torneo(conn, "plague", get=_risposta_403, pausa=0)
    assert [v.posizione for v, _, _ in top.mazzi] == list(range(1, 8))
    assert "errore 403" in top.errori[0] and "uso i mazzi già salvati" in top.errori[0]


def test_top_otto_completa_non_si_riscarica(conn):
    for i in range(1, 9):
        mazzi.salva(conn, f"TC {i}° Mazzo{i} · The Plague 5 (Swe)", ROSSO, {}, origine="tcdecks",
                    info={"torneo": "The Plague 5 (Swe)", "posizione": i, "giocatore": f"G{i}", "url": ""})
    richieste = []
    def get(url, **kw):
        richieste.append(url)
        return _risposta_403(url, **kw)
    top = tcdecks.carica_torneo(conn, "plague", get=get, pausa=0)
    assert [v.posizione for v, _, _ in top.mazzi] == list(range(1, 9)) and not top.errori
    assert len(richieste) == 1 and "format.php" in richieste[0]  # solo l'elenco dei tornei


def test_i_mazzi_di_prova_solo_se_non_ce_ne_sono_altri(conn):
    mazzi.salva(conn, "Verde (prova)", VERDE, {})
    assert mazzi.tuoi_mazzi_giocabili(conn) == ["Verde (prova)"]
    mazzi.salva(conn, "Il mio", ROSSO, {})
    assert mazzi.tuoi_mazzi_giocabili(conn) == ["Il mio"]
    assert mazzi.tuoi_mazzi_giocabili(conn, escludi="Il mio") == ["Verde (prova)"]
