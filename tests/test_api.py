from fastapi.testclient import TestClient

from app.api.main import app

client = TestClient(app)


def comando(id_partita, testo):
    return client.post(f"/api/partite/{id_partita}/comando", json={"testo": testo}).json()


def gioca_fino_al_tuo_prossimo_turno(p):
    """Passa e risponde finché non è di nuovo il tuo turno, in una fase principale, dopo almeno un turno dell'AI."""
    turno_iniziale = p["turno"]
    r = {"partita": p}
    for _ in range(40):
        q = r["partita"]
        if q["vincitore"]:
            return q
        if q["attivo"] == "Tu" and q["turno"] > turno_iniziale and q["richiesta"] is None and not q["pila"]:
            return q
        if q["richiesta"] == "bloccanti":
            testo = "nessun blocco"
        elif q["richiesta"] == "attaccanti":
            testo = "non attacco"
        elif q["richiesta"] == "scelta":
            sc = q["scelta"]
            testo = ("non pago" if sc["tipo"] == "paga" else f"scelgo {sc['carte'][0]['id']}" if sc["tipo"] == "cerca"
                     else f"danni su {sc['candidate'][0]['id']}")
        elif q["pila"] or q["attivo"] != "Tu":
            testo = "passa"
        else:
            testo = "fine turno"
        r = comando(q["id"], testo)
    raise AssertionError("la partita non avanza")


def test_partita_completa_via_api():
    p = client.post("/api/partite").json()
    assert isinstance(p["giocatori"][1]["mano"], int)  # mano avversaria nascosta
    assert p["incontro"]["numero"] == 1 and p["incontro"]["lancio_moneta"] in ("Tu", "Avversaria")
    assert p["richiesta"] == "mulligan"
    assert "mulligan" in comando(p["id"], "fine turno")["messaggio"]
    p = comando(p["id"], "tengo")["partita"]
    assert p["richiesta"] != "mulligan"
    assert comando(p["id"], "mano")["messaggio"].startswith("Mano:")
    p = gioca_fino_al_tuo_prossimo_turno(p)
    assert p["attivo"] == "Tu" and p["turno"] >= 2


def test_incontro_al_meglio_di_tre():
    p = client.post("/api/partite").json()
    id_ = p["id"]
    assert client.post(f"/api/partite/{id_}/prossima").status_code == 400  # la prima non è finita
    comando(id_, "tengo")
    r = comando(id_, "concedo")
    assert r["partita"]["vincitore"] == "Avversaria" and r["partita"]["incontro"]["vittorie"]["Avversaria"] == 1
    assert comando(id_, "passa")["partita"]["incontro"]["vittorie"]["Avversaria"] == 1  # contata una volta sola
    p2 = client.post(f"/api/partite/{id_}/prossima").json()
    assert p2["incontro"]["numero"] == 2 and p2["vincitore"] is None
    assert p2["attivo"] == "Tu" and p2["turno"] == 1  # inizia chi ha perso: tu (e si parte dal mulligan)
    assert any("ha perso la partita precedente" in e for e in p2["eventi"])
    comando(id_, "tengo")
    r = comando(id_, "concedo")
    inc = r["partita"]["incontro"]
    assert inc["vincitore"] == "Avversaria" and not inc["prossima_possibile"]
    assert client.post(f"/api/partite/{id_}/prossima").status_code == 400


def test_giudice_api():
    assert "risposta" in client.get("/api/giudice", params={"q": "terra per turno"}).json()


def test_frontend():
    assert "Old School Arena" in client.get("/").text


def test_sideboard_via_api():
    client.put("/api/mazzi/Con sideboard", json={"testo": "20 Forest\n20 Grizzly Bears\nSideboard\n2 Giant Growth"})
    p = client.post("/api/partite", json={"mazzo": "Con sideboard"}).json()
    id_ = p["id"]
    comando(id_, "tengo")
    r = comando(id_, "concedo")["partita"]
    assert r["incontro"]["liste"]["sideboard"] == {"Giant Growth": 2}
    assert client.post(f"/api/partite/{id_}/sideboard", json={"entra": {"Giant Growth": 2}, "esce": {"Forest": 1}}).status_code == 400
    r = client.post(f"/api/partite/{id_}/sideboard", json={"entra": {"Giant Growth": 2}, "esce": {"Grizzly Bears": 2}}).json()
    assert r["incontro"]["liste"]["mazzo"]["Giant Growth"] == 2
    p2 = client.post(f"/api/partite/{id_}/prossima").json()
    assert p2["incontro"]["numero"] == 2 and p2["incontro"]["liste"] is None


def test_avversaria_automatica_dai_tuoi_mazzi():
    """«Automatico»: un mazzo a caso tra quelli caricati dall'utente, non quello che gioca lui, mai quelli di TCDecks."""
    from app.api.main import conn_carte
    from app.cards import mazzi
    mazzi.salva(conn_carte, "TC 1° Rossi · Torneo di prova", {"Mountain": 24, "Gray Ogre": 16}, {}, origine="tcdecks",
                info={"torneo": "Torneo di prova", "posizione": 1, "giocatore": "", "url": ""})
    for _ in range(5):
        p = client.post("/api/partite", json={"mazzo": "Verde (prova)"}).json()
        scelto = p["incontro"]["mazzo_avversaria"]
        assert scelto != "Verde (prova)" and not scelto.startswith("TC ")
        assert scelto in mazzi.tuoi_mazzi_giocabili(conn_carte)
    assert any("L'avversaria gioca" in e for e in p["eventi"])
    mazzi.elimina(conn_carte, "TC 1° Rossi · Torneo di prova")


def test_mazzo_con_barra_nel_nome():
    testo = "20 Forest\n20 Grizzly Bears"
    assert client.put("/api/mazzi/R%2FG Orsi", json={"testo": testo}).status_code == 200
    assert client.get("/api/mazzi/R%2FG Orsi").status_code == 200
    assert client.delete("/api/mazzi/R%2FG Orsi").status_code == 200


def test_pesca_e_vita_bloccate_a_partita_finita():
    p = client.post("/api/partite").json()
    comando(p["id"], "concedo")
    r = comando(p["id"], "pesca 80")
    assert "Ora no" in r["messaggio"] and r["partita"]["vincitore"] == "Avversaria"


def test_file_del_sito_sempre_ricontrollati_e_versione():
    from app.versione import VERSIONE
    for percorso in ("/index.html", "/app.js", "/stile.css", "/comune.js"):
        assert client.get(percorso).headers["cache-control"] == "no-cache"
    assert client.get("/api/versione").json() == {"versione": VERSIONE}


def test_annulla_l_ultima_mossa():
    p = client.post("/api/partite").json()
    assert p["incontro"]["annullabili"] == 0
    r = comando(p["id"], "tengo")
    assert r["partita"]["incontro"]["annullabili"] == 1
    comando(p["id"], "mano")  # una domanda non si annulla
    assert client.get(f"/api/partite/{p['id']}").json()["incontro"]["annullabili"] == 1
    r = client.post(f"/api/partite/{p['id']}/annulla").json()
    assert r["partita"]["richiesta"] == "mulligan" and r["partita"]["incontro"]["annullabili"] == 0
    assert client.post(f"/api/partite/{p['id']}/annulla").status_code == 400


def test_consiglio_sideboard_anche_dopo_una_partita_corta():
    p = client.post("/api/partite", json={"mazzo": "Millstone Dreams (Mr. Pox)", "mazzo_avversaria": "Rosso (prova)"}).json()
    comando(p["id"], "concedo")
    c = client.get(f"/api/partite/{p['id']}/consiglio-sideboard").json()
    assert "lista del mazzo" in c["base"] and c["entra"] and sum(c["entra"].values()) == sum(c["esce"].values())


def test_a_fine_partita_il_maestro_studia_da_solo(monkeypatch):
    """Finita una partita, il Maestro rigioca le decisioni di Marco in un thread e impara (esperienza comune
    con l'avversaria) anche se Marco non chiede «Dove ho sbagliato?»; poi il pulsante riusa quello studio."""
    import pickle
    from app.ai import maestro
    from app.api import main
    chiamate = []
    monkeypatch.setattr(main, "STUDIO_AUTOMATICO", True)
    monkeypatch.setattr(maestro, "analizza_partita",
                        lambda voci, umano, impara=False: chiamate.append(impara) or {"decisioni": 1, "errori": []})
    from app import dojo
    monkeypatch.setattr(dojo, "salva_analisi", lambda r, info: info)
    p = client.post("/api/partite").json()
    inc = main.partite[p["id"]]
    main.decisioni_dojo[(inc.id, inc.numero)] = [(pickle.dumps(inc.partita), "passa")]
    inc.partita.vincitore = "Tu"
    client.post(f"/api/partite/{p['id']}/comando", json={"testo": "mano"})
    r = client.post(f"/api/partite/{p['id']}/analisi").json()  # aspetta lo studio già partito
    assert chiamate == [True] and r == {"decisioni": 1, "errori": []}
