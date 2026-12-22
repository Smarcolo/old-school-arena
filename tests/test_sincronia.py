"""PC e iPad sullo stesso server restano allineati (2026-11-02, Marco: «voglio che iPad e PC siano aggiornati sempre
l'un l'altro»): ogni modifica fa un giro in più in /api/sincronia, con l'ultima cosa cambiata e la revisione
dell'incontro, che il tavolo confronta con quella della sua vista."""
from fastapi.testclient import TestClient

from app.api import main

client = TestClient(main.app)


def test_una_mossa_cambia_giro_e_revisione():
    p = client.post("/api/partite").json()
    s = client.get(f"/api/sincronia?id={p['id']}").json()
    assert s["tipo"] == "incontro" and s["id"] == p["id"] and s["revisione"] == p["revisione"] and s["esiste"]
    r = client.post(f"/api/partite/{p['id']}/comando", json={"testo": "tengo"}).json()["partita"]
    dopo = client.get(f"/api/sincronia?id={p['id']}").json()
    assert dopo["giro"] > s["giro"] and dopo["revisione"] == r["revisione"] > p["revisione"]
    # l'altro dispositivo, che aveva la vista vecchia, vede la revisione cambiata e rilegge la stessa partita
    assert client.get(f"/api/partite/{p['id']}").json()["revisione"] == dopo["revisione"]


def test_leggere_non_cambia_niente():
    p = client.post("/api/partite").json()
    s = client.get("/api/sincronia").json()
    client.get(f"/api/partite/{p['id']}")
    client.get(f"/api/partite/{p['id']}/consiglio-sideboard")
    assert client.get("/api/sincronia").json()["giro"] == s["giro"]


def test_un_nuovo_incontro_diventa_l_ultimo():
    a = client.post("/api/partite").json()
    b = client.post("/api/partite").json()
    s = client.get(f"/api/sincronia?id={a['id']}").json()
    assert s["id"] == b["id"] and s["id"] != a["id"]  # il tavolo con «a» aperto passa a «b»


def test_incontro_eliminato():
    p = client.post("/api/partite").json()
    assert client.delete(f"/api/salvataggi/{p['id']}").json()["ok"]
    s = client.get(f"/api/sincronia?id={p['id']}").json()
    assert s["esiste"] is False and s["tipo"] == "eliminato"


def test_avvio_non_parte_due_volte(monkeypatch):
    """Due server insieme (uno solo per il PC, uno per la rete) terrebbero due partite diverse in memoria."""
    from app import avvio
    aperti = []
    monkeypatch.setattr(avvio, "gia_aperta", lambda: {"ok": True, "rete": False})
    monkeypatch.setattr(avvio, "versione_accesa", lambda: "")  # non quella del gioco vero acceso sul PC
    monkeypatch.setattr(avvio.webbrowser, "open", aperti.append)
    import uvicorn
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("secondo server")))
    monkeypatch.setattr(avvio.sys, "argv", ["avvio"])
    avvio.main()
    assert aperti  # usa quello già aperto
    monkeypatch.setattr(avvio.sys, "argv", ["avvio", "--rete"])
    avvio.main()  # chiede di chiudere quello solo per il PC, non ne apre un altro
