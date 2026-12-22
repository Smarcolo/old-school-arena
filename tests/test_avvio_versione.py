"""L'icona del gioco non deve riaprire una versione vecchia rimasta accesa (2026-12-22, Marco: «Steal Artifact e
Ashnod's Transmogrant non vanno»: era ancora acceso il gioco del mattino, senza le carte nuove)."""
import pytest

from app import avvio
from app.versione import VERSIONE


@pytest.fixture
def banco(monkeypatch):
    fatto = {"partita": [], "browser": 0, "domande": 0}
    import uvicorn
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: fatto["partita"].append(k["host"]))
    monkeypatch.setattr(avvio.webbrowser, "open", lambda *a: fatto.__setitem__("browser", fatto["browser"] + 1))
    monkeypatch.setattr(avvio.sys, "argv", ["avvio"])
    monkeypatch.setattr(avvio.time, "sleep", lambda s: None)
    monkeypatch.setattr(avvio, "password", lambda: "prova")
    monkeypatch.setattr(avvio, "ip_di_casa", lambda: "192.168.1.2")
    monkeypatch.setenv("OSA_PASSWORD", "")  # rimesso com'era a fine test

    def prepara(versione, risposte, rete=False):
        """risposte: per ogni controllo, True = il gioco acceso risponde; l'ultima vale per sempre."""
        def aperta():
            r = risposte[min(fatto["domande"], len(risposte) - 1)]
            fatto["domande"] += 1
            return {"ok": True, "rete": rete} if r else None
        monkeypatch.setattr(avvio, "gia_aperta", aperta)
        monkeypatch.setattr(avvio, "versione_accesa", lambda: versione)
        return fatto
    return prepara


def test_aspetta_la_chiusura_e_parte_la_nuova(banco, capsys):
    fatto = banco("2026.12.16-3", [True, True, False, True, False, False])  # una mancata risposta non basta
    avvio.main()
    assert fatto["partita"] == ["127.0.0.1"] and fatto["browser"] == 1 and fatto["domande"] == 7
    detto = capsys.readouterr().out
    assert "2026.12.16-3" in detto and VERSIONE in detto


def test_se_era_in_rete_resta_in_rete(banco):
    fatto = banco("2026.12.16-3", [True, False], rete=True)
    avvio.main()
    assert fatto["partita"] == ["0.0.0.0"]


@pytest.mark.parametrize("versione", [VERSIONE, "2999.01.01-1", ""])
def test_versione_non_vecchia_si_riusa(banco, versione):
    fatto = banco(versione, [True])
    avvio.main()
    assert fatto["partita"] == [] and fatto["browser"] == 1
