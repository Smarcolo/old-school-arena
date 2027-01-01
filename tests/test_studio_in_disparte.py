"""Lo studio di una partita finita nel Worker dell'iPad (app/studio.py): prepara, studia e applica, senza toccare i dati
del gioco finché non si applica."""
import json

import pytest
from fastapi.testclient import TestClient

from app import dojo, memoria, studio
from app.ai import esperienza
from app.api import main


@pytest.fixture
def partita_finita(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "CARTELLA", tmp_path / "studio")
    monkeypatch.setattr(studio, "TEMPO_RIPASSO", 1.0)
    monkeypatch.setattr(studio, "TEMPO_ANALISI", 3.0)
    c = TestClient(main.app)
    id_ = c.post("/api/partite").json()["id"]
    for testo in ("tengo", "passa", "fine turno", "concedo"):
        c.post(f"/api/partite/{id_}/comando", json={"testo": testo})
    return c, id_


def test_prepara_studia_applica(partita_finita):
    c, id_ = partita_finita
    assert main.decisioni_dojo.get((id_, 1))
    file = c.post(f"/api/partite/{id_}/studio?numero=1").json()["file"]
    assert studio.in_attesa() == [file]
    assert not main.decisioni_dojo.get((id_, 1)) and not main.diario.get(id_)
    prima = json.dumps(dojo.carica(), sort_keys=True)
    risultato = studio.studia((studio.CARTELLA / file).read_bytes(), main.UMANO, main.AI)
    assert json.dumps(dojo.carica(), sort_keys=True) == prima  # il Worker non scrive niente
    r = json.loads(risultato)
    assert r["info"]["esito"] == "persa" and r["analisi"] is not None
    r["esperienza"].append(["gioca Prova", 10.0])
    r["righe"]["errori"].append({"kata": 1, "titolo": "prova"})
    n = len(memoria.leggi(memoria.FILE_ERRORI))
    studio.applica(file, json.dumps(r))
    assert studio.in_attesa() == [] and esperienza.valore("gioca Prova")[0] >= 1
    assert len(memoria.leggi(memoria.FILE_ERRORI)) == n + len(r["righe"]["errori"])
    partite = len(dojo.carica()["partite"])
    studio.applica(file, json.dumps(r))  # una seconda volta non conta
    assert len(dojo.carica()["partite"]) == partite


def test_si_tengono_solo_le_ultime(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "CARTELLA", tmp_path / "studio")
    for i in range(5):
        studio.prepara(f"p{i}", [], [(b"x", "passa")], {})
    assert len(studio.in_attesa()) == studio.MASSIMO_IN_ATTESA
    assert studio.prepara("vuota", [], [], {}) is None
