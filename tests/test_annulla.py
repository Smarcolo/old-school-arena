"""«Annulla mossa» (/api/partite/{id}/annulla): torna a prima dell'ultimo comando dell'umano che ha cambiato la partita,
comprese le risposte dell'avversaria; il caso è dentro lo stato, quindi rigiocando la stessa mossa esce lo stesso
risultato. Richiesta del 2026-10-24."""
from fastapi.testclient import TestClient

from app.api.main import MAX_ANNULLABILI, app

client = TestClient(app)


def comando(id_partita, testo):
    return client.post(f"/api/partite/{id_partita}/comando", json={"testo": testo}).json()


def annulla(id_partita):
    return client.post(f"/api/partite/{id_partita}/annulla")


def foto(p):
    """Lo stato visibile della partita, senza il registro (che dopo un annullamento ha una riga in più)."""
    stato = {k: p[k] for k in ("turno", "fase", "attivo", "priorita", "vincitore", "giocatori", "richiesta")}
    # l'id di un oggetto in pila nasce a caso quando si lancia: conta cosa c'è, non il numero di serie
    stato["pila"] = [{k: v for k, v in o.items() if k != "id"} for o in p["pila"]]
    return stato


def nuova():
    p = client.post("/api/partite").json()
    assert p["incontro"]["annullabili"] == 0
    return p


def test_annulla_il_mulligan_e_ritrovi_la_stessa_mano():
    p = nuova()
    prima = foto(p)
    r = comando(p["id"], "mulligan")
    assert r["partita"]["incontro"]["annullabili"] == 1 and r["partita"]["incontro"]["da_annullare"] == "mulligan"
    r = annulla(p["id"])
    assert r.status_code == 200 and r.json()["messaggio"] == "Mossa annullata: «mulligan»."
    assert foto(r.json()["partita"]) == prima
    assert r.json()["partita"]["incontro"]["annullabili"] == 0


def test_annulla_fine_turno_annulla_anche_il_turno_dell_avversaria():
    p = nuova()
    p = comando(p["id"], "tengo")["partita"]
    prima = foto(p)
    dopo = comando(p["id"], "passa")["partita"]
    assert foto(dopo) != prima
    tornato = annulla(p["id"]).json()["partita"]
    assert foto(tornato) == prima
    assert "Tu annulla la mossa «passa»" in tornato["eventi"][-1]


def test_rigiocando_la_stessa_mossa_esce_lo_stesso_risultato():
    """Niente «ritenta la fortuna»: pescate, mescolate e scelte dell'avversaria si ripetono uguali."""
    p = nuova()
    p = comando(p["id"], "tengo")["partita"]
    prima = comando(p["id"], "passa")["partita"]
    annulla(p["id"])
    di_nuovo = comando(p["id"], "passa")["partita"]
    assert foto(di_nuovo) == foto(prima)


def test_annulla_una_sconfitta_e_l_incontro_torna_pari():
    p = nuova()
    comando(p["id"], "tengo")
    r = comando(p["id"], "concedo")["partita"]
    assert r["vincitore"] == "Avversaria" and r["incontro"]["vittorie"]["Avversaria"] == 1
    r = annulla(p["id"]).json()["partita"]
    assert r["vincitore"] is None and r["incontro"]["vittorie"] == {"Tu": 0, "Avversaria": 0}
    r = comando(p["id"], "concedo")["partita"]
    assert r["incontro"]["vittorie"]["Avversaria"] == 1  # contata una volta sola


def test_mosse_rifiutate_e_domande_non_si_annullano():
    p = nuova()
    p = comando(p["id"], "tengo")["partita"]
    assert p["incontro"]["annullabili"] == 1
    r = comando(p["id"], "gioca Carta Che Non Esiste")
    assert r["partita"]["incontro"]["annullabili"] == 1
    r = comando(p["id"], "mano")
    assert r["partita"]["incontro"]["annullabili"] == 1


def test_piu_annullamenti_di_fila_poi_niente():
    p = nuova()
    p0 = foto(p)
    p1 = foto(comando(p["id"], "tengo")["partita"])
    comando(p["id"], "passa")  # «fine turno» è rifiutato se l'avversaria ha iniziato con una magia in pila
    assert foto(annulla(p["id"]).json()["partita"]) == p1
    assert foto(annulla(p["id"]).json()["partita"]) == p0
    r = annulla(p["id"])
    assert r.status_code == 400 and "nessuna mossa" in r.json()["detail"]


def test_dopo_la_partita_successiva_non_si_torna_indietro():
    p = nuova()
    comando(p["id"], "tengo")
    comando(p["id"], "concedo")
    p2 = client.post(f"/api/partite/{p['id']}/prossima").json()
    assert p2["incontro"]["annullabili"] == 0
    assert annulla(p["id"]).status_code == 400


def test_la_mano_dell_avversaria_resta_nascosta():
    p = nuova()
    comando(p["id"], "tengo")
    r = annulla(p["id"]).json()["partita"]
    assert isinstance(r["giocatori"][1]["mano"], int)


def test_al_massimo_venti_mosse():
    p = nuova()
    q = comando(p["id"], "tengo")["partita"]
    for _ in range(MAX_ANNULLABILI + 5):  # mosse valide: risponde anche alle scelte (scarto a fine turno, blocchi)
        richiesta = q["richiesta"]
        testo = (f"scelgo {q['scelta']['carte'][0]['id']}" if richiesta == "scelta" and q["scelta"].get("carte")
                 else "non pago" if richiesta == "scelta" else "nessun blocco" if richiesta == "bloccanti"
                 else "non attacco" if richiesta == "attaccanti" else "passa")
        q = comando(p["id"], testo)["partita"]
    q = client.get(f"/api/partite/{p['id']}").json()
    assert q["incontro"]["annullabili"] == MAX_ANNULLABILI


def test_partita_inesistente():
    assert annulla("nessuna").status_code == 404
