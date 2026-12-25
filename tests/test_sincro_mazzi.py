"""Mazzi dal negozio al PC di casa (2026-11-07, Marco: «sincronizzare i miei mazzi una volta al mese»):
`app/sincro_mazzi.py` (casa) e `tools/pubblica_mazzi.py` (negozio)."""
import io
import json
import urllib.error
from datetime import datetime, timezone

import pytest

from app import sincro_mazzi as sm
from app.cards import mazzi

BOLT = {"Lightning Bolt": 4, "Mountain": 16}
ORSI = {"Grizzly Bears": 4, "Forest": 16}


def _negozio(conn_negozio, quando=datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)):
    return json.loads(json.dumps(sm.esporta(conn_negozio, quando)))  # come dopo il viaggio in mazzi.json


@pytest.fixture(autouse=True)
def _copie_a_parte(tmp_path, monkeypatch):
    monkeypatch.setattr(sm, "FILE_COPIE", tmp_path / "copie.json")


@pytest.fixture
def negozio(tmp_path):
    from app.cards import database
    c = database.connetti(tmp_path / "negozio.sqlite")
    mazzi.salva(c, "Rossi", BOLT, {"Shatter": 2})
    mazzi.salva(c, "Verdi", ORSI, {})
    mazzi.salva(c, "Vecchio", ORSI, {})
    return c


def test_esporta(negozio):
    dati = sm.esporta(negozio, datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc))
    assert dati["formato"] == 1 and dati["esportato"] == "2026-11-01T09:00:00Z"
    assert [m["nome"] for m in dati["mazzi"]] == ["Rossi", "Vecchio", "Verdi"]
    rossi = dati["mazzi"][0]
    assert rossi["mazzo"] == BOLT and rossi["sideboard"] == {"Shatter": 2}
    assert rossi["origine"] == "" and rossi["info"] == {} and rossi["aggiornato"]
    # l'impronta dipende dalle liste, non dalla data
    assert sm.esporta(negozio)["impronta"] == dati["impronta"]
    mazzi.salva(negozio, "Rossi", BOLT, {"Shatter": 3})
    assert sm.esporta(negozio)["impronta"] != dati["impronta"]


def _copie():
    return [c["nome"] for c in json.loads(sm.FILE_COPIE.read_text(encoding="utf-8"))]


def test_la_casa_diventa_uguale_al_negozio(negozio, conn):
    mazzi.salva(conn, "Rossi", {"Lightning Bolt": 1, "Mountain": 19}, {})  # diverso
    mazzi.salva(conn, "Solo a casa", ORSI, {})
    mazzi.salva(conn, "Vecchio", ORSI, {})
    mazzi.elimina(conn, "Vecchio")  # eliminato a casa ma al negozio c'è: torna
    stato = {}
    esito = sm.importa(conn, _negozio(negozio), stato)
    assert esito["nuovi"] == ["Vecchio", "Verdi"] and esito["aggiornati"] == ["Rossi"]
    assert esito["tolti"] == ["Solo a casa"]
    assert sm.esporta(conn)["impronta"] == sm.esporta(negozio)["impronta"]
    assert _copie() == ["Rossi", "Solo a casa"]  # niente va perso

    esito = sm.importa(conn, _negozio(negozio), stato)  # stesso file un'altra volta: tutto uguale
    assert esito["uguali"] == ["Rossi", "Vecchio", "Verdi"]
    assert esito["nuovi"] == esito["aggiornati"] == esito["tolti"] == [] and len(_copie()) == 2


def test_eliminato_e_rifatto_al_negozio(negozio, conn):
    stato = {}
    sm.importa(conn, _negozio(negozio), stato)
    mazzi.elimina(negozio, "Vecchio")
    assert sm.importa(conn, _negozio(negozio), stato)["tolti"] == ["Vecchio"]
    assert mazzi.leggi(conn, "Vecchio") is None and mazzi.eliminato(conn, "Vecchio")  # non lo ricrea l'avvio
    assert not sm.FILE_COPIE.exists()  # era del negozio, non di casa: nessuna copia
    mazzi.salva(negozio, "Vecchio", BOLT, {})
    assert sm.importa(conn, _negozio(negozio), stato)["nuovi"] == ["Vecchio"]


def test_se_la_copia_non_riesce_non_si_tocca_niente(negozio, conn, monkeypatch):
    mazzi.salva(conn, "Solo a casa", ORSI, {})
    monkeypatch.setattr(sm, "_metti_da_parte", lambda voci: (_ for _ in ()).throw(OSError("disco pieno")))
    with pytest.raises(OSError):
        sm.importa(conn, _negozio(negozio), {})
    assert mazzi.leggi(conn, "Solo a casa") and mazzi.leggi(conn, "Rossi") is None


def test_mazzi_illeggibili_scartati(conn):
    dati = {"formato": 1, "esportato": "2026-11-01T09:00:00Z", "mazzi": [
        {"nome": "Buono", "mazzo": ORSI, "sideboard": {}},
        {"nome": "x" * 81, "mazzo": ORSI, "sideboard": {}},
        {"nome": "Copie strane", "mazzo": {"Forest": "venti"}, "sideboard": {}},
        "non è un mazzo"]}
    esito = sm.importa(conn, dati, {})
    assert esito["nuovi"] == ["Buono"] and len(esito["scartati"]) == 3
    with pytest.raises(ValueError):
        sm.importa(conn, {"formato": 99, "mazzi": []}, {})


class _GitHub:
    """Finto GitHub: l'allegato della release «mazzi» e quante volte è stato scaricato."""

    def __init__(self, monkeypatch, dati, id_allegato=7, aggiornato="2026-11-01T09:00:05Z"):
        self.dati, self.scaricati = dati, 0
        self.allegato = {"url": "https://api.github.com/x/assets/7", "id": id_allegato, "aggiornato": aggiornato}
        monkeypatch.setattr(sm, "allegato_pubblicato", lambda token: self.allegato)
        monkeypatch.setattr(sm, "scarica", self._scarica)

    def _scarica(self, url, token):
        self.scaricati += 1
        return json.loads(json.dumps(self.dati))


def test_sincronizza_solo_se_piu_nuovo(negozio, conn, tmp_path, monkeypatch):
    file_stato = tmp_path / "sincro_mazzi.json"
    gh = _GitHub(monkeypatch, _negozio(negozio))
    r = sm.sincronizza(conn, "t", file_stato)
    assert r["esito"] == "fatto" and len(r["nuovi"]) == 3
    assert sm.riepilogo(r).startswith("Mazzi sincronizzati: 3 nuovi, 0 aggiornati")
    salvato = json.loads(file_stato.read_text(encoding="utf-8"))
    assert salvato["esportato"] == "2026-11-01T09:00:00Z" and salvato["allegato"]["id"] == 7

    # allegato uguale: niente da fare, senza nemmeno scaricare
    r = sm.sincronizza(conn, "t", file_stato)
    assert r["esito"] == "niente" and gh.scaricati == 1
    assert "niente di nuovo" in sm.riepilogo(r) and "01/11/2026" in sm.riepilogo(r)

    # allegato ricaricato ma esportato prima dell'ultimo importato: niente
    gh.allegato = {**gh.allegato, "id": 8}
    gh.dati = {**gh.dati, "esportato": "2026-10-01T09:00:00Z"}
    assert sm.sincronizza(conn, "t", file_stato)["esito"] == "niente" and gh.scaricati == 2

    # esportazione nuova con un mazzo cambiato
    mazzi.salva(negozio, "Verdi", ORSI, {"Tranquility": 2})
    gh.allegato = {**gh.allegato, "id": 9}
    gh.dati = _negozio(negozio, datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc))
    r = sm.sincronizza(conn, "t", file_stato)
    assert r["aggiornati"] == ["Verdi"] and sm.riepilogo(r).startswith("Mazzi sincronizzati: 0 nuovi, 1 aggiornato")


def test_negozio_senza_mazzi_pubblicati(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(sm, "allegato_pubblicato", lambda token: None)
    r = sm.sincronizza(conn, "t", tmp_path / "s.json")
    assert r == {"esito": "mancano"} and "non li ha ancora pubblicati" in sm.riepilogo(r)


def _avvio(tmp_path, monkeypatch, token="t"):
    from app import aggiornamento
    from app.cards import database
    monkeypatch.setattr(aggiornamento, "codice_di_accesso", lambda: token)
    originale = database.connetti
    monkeypatch.setattr(database, "connetti", lambda: originale(tmp_path / "casa.sqlite"))
    monkeypatch.setattr(sm, "FILE_STATO", tmp_path / "sincro_mazzi.json")


@pytest.mark.parametrize("errore, frase", [
    (OSError("niente rete"), "Non riesco a sincronizzare i mazzi"),
    (urllib.error.HTTPError("u", 401, "Bad credentials", {}, io.BytesIO(b"")), "non accetta il codice"),
    (urllib.error.HTTPError("u", 500, "Errore", {}, io.BytesIO(b"")), "non risponde bene (500)"),
    (ValueError("json rotto"), "Non riesco a sincronizzare i mazzi"),
])
def test_errori_di_rete_non_fermano_l_avvio(tmp_path, monkeypatch, capsys, errore, frase):
    _avvio(tmp_path, monkeypatch)
    monkeypatch.setattr(sm, "allegato_pubblicato", lambda token: (_ for _ in ()).throw(errore))
    sm.all_avvio()
    assert frase in capsys.readouterr().out
    assert not (tmp_path / "sincro_mazzi.json").exists()


def test_senza_codice_non_chiede_niente(tmp_path, monkeypatch, capsys):
    _avvio(tmp_path, monkeypatch, token=None)
    monkeypatch.setattr(sm, "allegato_pubblicato", lambda token: pytest.fail("non doveva chiedere a GitHub"))
    sm.all_avvio()
    assert capsys.readouterr().out == ""


def test_pulsante_della_pagina_mazzi(monkeypatch):
    from fastapi.testclient import TestClient
    from app import aggiornamento
    from app.api.main import app
    client = TestClient(app)
    assert client.get("/api/sincro-mazzi").json()["disponibile"] is False  # nella cartella del progetto no
    monkeypatch.setattr(aggiornamento, "codice_di_accesso", lambda: None)
    r = client.post("/api/sincro-mazzi")
    assert r.status_code == 400 and "codice di accesso" in r.json()["detail"]
    monkeypatch.setattr(aggiornamento, "codice_di_accesso", lambda: "t")
    monkeypatch.setattr(sm, "sincronizza", lambda conn, token: {"esito": "niente", "esportato": "2026-11-01T09:00:00Z"})
    assert "niente di nuovo" in client.post("/api/sincro-mazzi").json()["messaggio"]
    monkeypatch.setattr(sm, "sincronizza", lambda conn, token: (_ for _ in ()).throw(OSError("niente rete")))
    r = client.post("/api/sincro-mazzi")
    assert r.status_code == 502 and "niente rete" in r.json()["detail"]
    assert 'id="sincronizza"' in client.get("/mazzi.html").text


def test_negozio_carica_solo_se_cambiato(negozio, tmp_path, monkeypatch, capsys):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import pubblica_mazzi as pm
    originale = pm.database.connetti
    monkeypatch.setattr(pm.database, "connetti", lambda: originale(tmp_path / "negozio.sqlite"))
    monkeypatch.setattr(pm, "FILE_STATO", tmp_path / "pubblica_mazzi.json")
    monkeypatch.setattr(pm, "FILE_MAZZI", tmp_path / "mazzi.json")
    chiamate = []
    release = {"esiste": False, "allegato": False}

    class Risultato:
        def __init__(self, codice=0, uscita=""):
            self.returncode, self.stdout = codice, uscita

    def finto_gh(*argomenti, controlla=True):
        chiamate.append(argomenti[:2])
        if argomenti[:2] == ("release", "view"):
            return Risultato(0, json.dumps({"assets": [{"name": "mazzi.json"}] if release["allegato"] else []})) \
                if release["esiste"] else Risultato(1)
        if argomenti[:2] == ("release", "create"):
            assert "--prerelease" in argomenti and "--latest=false" in argomenti  # mai la «latest» degli aggiornamenti
            release["esiste"] = True
        if argomenti[:2] == ("release", "upload"):
            assert "--clobber" in argomenti
            release["allegato"] = True
        return Risultato()

    monkeypatch.setattr(pm, "_esegui", finto_gh)
    assert pm.pubblica() == 0
    assert ("release", "create") in chiamate and ("release", "upload") in chiamate
    caricato = json.loads((tmp_path / "mazzi.json").read_text(encoding="utf-8"))
    assert len(caricato["mazzi"]) == 3

    chiamate.clear()
    assert pm.pubblica() == 0 and "Niente di cambiato" in capsys.readouterr().out
    assert ("release", "upload") not in chiamate

    mazzi.salva(negozio, "Nuovo", BOLT, {})
    chiamate.clear()
    assert pm.pubblica() == 0
    assert ("release", "upload") in chiamate and ("release", "create") not in chiamate
    assert "<StartWhenAvailable>true</StartWhenAvailable>" in pm.xml_operazione("PC\\marco", "2026-12-01T09:00:00")


def test_file_vuoto_non_svuota_la_casa(negozio, conn):
    stato = {}
    sm.importa(conn, _negozio(negozio), stato)
    assert sm.importa(conn, {"formato": 1, "mazzi": []}, stato)["tolti"] == [] and mazzi.leggi(conn, "Rossi")


def test_stato_di_prima_si_rilegge_una_volta(negozio, conn, tmp_path, monkeypatch):
    file_stato = tmp_path / "s.json"
    gh = _GitHub(monkeypatch, _negozio(negozio))
    sm.sincronizza(conn, "t", file_stato)
    stato = json.loads(file_stato.read_text(encoding="utf-8"))
    del stato["specchio"]
    mazzi.salva(conn, "Recall", ORSI, {})  # importato mesi fa, poi eliminato al negozio
    stato["mazzi"]["Recall"] = sm.impronta_mazzo(sm._locale(conn, "Recall"))
    sm.scrivi_stato(stato, file_stato)
    r = sm.sincronizza(conn, "t", file_stato)
    assert r["tolti"] == ["Recall"] and "1 tolto" in sm.riepilogo(r) and "Tolti: Recall." in sm.riepilogo(r)
    assert sm.sincronizza(conn, "t", file_stato)["esito"] == "niente" and gh.scaricati == 2


def test_invio_automatico_solo_dal_negozio(tmp_path, monkeypatch):
    import time
    from fastapi.testclient import TestClient
    from app.api.main import app
    script = tmp_path / "tools" / "pubblica.py"
    script.parent.mkdir()
    script.write_text("print('inviato è')", encoding="utf-8")
    monkeypatch.setattr(sm, "PUBBLICA", script)
    monkeypatch.setattr(sm, "FILE_NEGOZIO", tmp_path / "pubblica_mazzi.json")
    monkeypatch.setattr(sm, "FILE_REGISTRO", tmp_path / "pubblica_mazzi.log")
    monkeypatch.setattr(sm, "ATTESA_INVIO", 0.3)
    assert sm.pubblica_dal_negozio() is False  # un PC che non ha mai pubblicato
    sm.FILE_NEGOZIO.write_text("{}", encoding="utf-8")
    client = TestClient(app)
    assert client.put("/api/mazzi/Prova invio", json={"testo": "20 Forest"}).status_code == 200
    assert client.delete("/api/mazzi/Prova invio").status_code == 200
    fine = time.time() + 10
    while time.time() < fine and not (sm.FILE_REGISTRO.exists() and sm.FILE_REGISTRO.stat().st_size):
        time.sleep(0.05)
    time.sleep(0.5)
    assert sm.FILE_REGISTRO.read_text(encoding="utf-8").count("inviato è") == 1  # due modifiche vicine, un invio
