"""Aggiornamenti del gioco installato sul PC di casa (2026-11-02, Marco: «installarla sul PC di casa e che riceva gli
aggiornamenti quando li facciamo qui»): `app/aggiornamento.py` scarica da GitHub la versione più nuova e la mette al
posto della cartella gioco/, senza toccare i dati."""
import io
import json
import urllib.error
import zipfile

import pytest

from app import aggiornamento as ag


def _pacchetto(dove, versione, completo=True):
    with zipfile.ZipFile(dove, "w") as z:
        z.writestr("app/versione.py", f'"""Versione."""\nVERSIONE = "{versione}"\n')
        if completo:
            z.writestr("app/avvio.py", "")
        z.writestr("data/regole/01.md", "## Regola\ntesto\n")
    return dove


def _installazione(tmp_path, versione="2026.11.02-1"):
    cartella = tmp_path / "OldSchoolArena"
    (cartella / "python").mkdir(parents=True)
    (cartella / "python" / "python.exe").write_bytes(b"")
    (cartella / "gioco" / "app").mkdir(parents=True)
    (cartella / "gioco" / "app" / "versione.py").write_text(f'VERSIONE = "{versione}"\n', encoding="utf-8")
    (cartella / "gioco" / "app" / "avvio.py").write_text("", encoding="utf-8")
    (cartella / "dati").mkdir()
    (cartella / "dati" / "carte.sqlite").write_bytes(b"i miei mazzi")
    return cartella


def test_ordine_delle_versioni():
    assert ag.numeri("v2026.11.10-1") > ag.numeri("2026.11.02-3") > ag.numeri("2026.11.02-1")
    assert ag.numeri("2026.12.01-1") > ag.numeri("2026.11.30-9")
    assert ag.numeri("2026.11.02-1") == ag.numeri("v2026.11.02-1")


def test_solo_dal_gioco_installato(tmp_path):
    cartella = _installazione(tmp_path)
    assert ag.installazione(cartella / "gioco") == cartella
    assert ag.installazione(ag.RADICE) is None  # nella cartella del progetto non si aggiorna niente
    assert ag.main() == 0


def test_codice_di_accesso(tmp_path):
    f = tmp_path / "aggiornamenti.json"
    assert ag.codice_di_accesso(f) is None
    f.write_text("non è json", encoding="utf-8")
    assert ag.codice_di_accesso(f) is None
    f.write_text(json.dumps({"token": "github_pat_x"}), encoding="utf-8")
    assert ag.codice_di_accesso(f) == "github_pat_x"


def test_il_token_non_va_al_server_del_file():
    """GitHub rimanda il download a un altro server, che rifiuta le richieste con il token di GitHub."""
    r = ag._richiesta("https://api.github.com/x", "segreto", "application/octet-stream")
    assert r.unredirected_hdrs.get("Authorization") == "Bearer segreto"
    assert "Authorization" not in r.headers


def _zip_del_ramo(dove, versione, completo=True):
    """Come lo zip di GitHub: tutto dentro «old-school-arena-<ramo>/», con anche cose che non vanno nel gioco."""
    radice = "old-school-arena-claude-old-school-arena-setup-o0x9qi/"
    with zipfile.ZipFile(dove, "w") as z:
        z.writestr(radice + "app/versione.py", f'"""Versione."""\nVERSIONE = "{versione}"\n')
        if completo:
            z.writestr(radice + "app/avvio.py", "")
        z.writestr(radice + "data/regole/01.md", "## Regola\ntesto\n")
        z.writestr(radice + "icona.ico", b"ico")
        z.writestr(radice + "docs/index.html", "sito per l'iPad")
        z.writestr(radice + "tests/test_x.py", "")
        z.writestr(radice + "data/immagini/.gitkeep", "")
    return dove


def _con_lib(cartella):
    (cartella / "gioco" / "lib" / "fastapi").mkdir(parents=True)
    (cartella / "gioco" / "lib" / "fastapi" / "__init__.py").write_text("# libreria", encoding="utf-8")
    return cartella


def test_installa_la_versione_nuova_dal_ramo_e_tiene_dati_lib_e_vecchia(tmp_path, monkeypatch):
    cartella = _con_lib(_installazione(tmp_path))
    sorgente = _zip_del_ramo(tmp_path / "ramo.zip", "2026.12.14-13")
    monkeypatch.setattr(ag, "versione_del_ramo", lambda: "2026.12.14-13")
    monkeypatch.setattr(ag, "scarica_ramo", lambda dove: dove.write_bytes(sorgente.read_bytes()))
    assert ag.aggiorna(cartella, versione="2026.11.02-1") == "2026.12.14-13"
    gioco = cartella / "gioco"
    assert '"2026.12.14-13"' in (gioco / "app" / "versione.py").read_text(encoding="utf-8")
    assert (gioco / "data" / "regole" / "01.md").exists() and (gioco / "icona.ico").exists()
    assert (gioco / "lib" / "fastapi" / "__init__.py").exists()  # le librerie restano (lo zip del ramo non le ha)
    assert not (gioco / "docs").exists() and not (gioco / "tests").exists() and not (gioco / "data" / "immagini").exists()
    assert '"2026.11.02-1"' in (cartella / "gioco.vecchio" / "app" / "versione.py").read_text(encoding="utf-8")
    assert (cartella / "dati" / "carte.sqlite").read_bytes() == b"i miei mazzi"
    assert not (cartella / "gioco.nuovo").exists() and not (cartella / "gioco.zip.scarico").exists()


@pytest.mark.parametrize("nel_ramo", ["2026.11.02-1", "2026.11.01-4", None])
def test_niente_da_fare_se_non_e_piu_nuova(tmp_path, monkeypatch, nel_ramo):
    cartella = _installazione(tmp_path)
    monkeypatch.setattr(ag, "versione_del_ramo", lambda: nel_ramo)
    monkeypatch.setattr(ag, "scarica_ramo", lambda *a: pytest.fail("non doveva scaricare"))
    assert ag.aggiorna(cartella, versione="2026.11.02-1") is None


@pytest.mark.parametrize("versione, completo", [("2026.11.09-9", True), ("2026.11.03-1", False)])
def test_pacchetto_sbagliato_non_si_installa(tmp_path, monkeypatch, versione, completo):
    """Uno zip con un'altra versione dentro o senza il gioco non tocca quello installato."""
    cartella = _con_lib(_installazione(tmp_path))
    sorgente = _zip_del_ramo(tmp_path / "ramo.zip", versione, completo)
    monkeypatch.setattr(ag, "versione_del_ramo", lambda: "2026.11.03-1")
    monkeypatch.setattr(ag, "scarica_ramo", lambda dove: dove.write_bytes(sorgente.read_bytes()))
    with pytest.raises(ValueError):
        ag.aggiorna(cartella, versione="2026.11.02-1")
    assert '"2026.11.02-1"' in (cartella / "gioco" / "app" / "versione.py").read_text(encoding="utf-8")
    assert (cartella / "gioco" / "lib" / "fastapi" / "__init__.py").exists()
    assert not (cartella / "gioco.nuovo").exists()


def test_la_vecchia_strada_delle_release_funziona_ancora(tmp_path, monkeypatch):
    cartella = _installazione(tmp_path)
    sorgente = _pacchetto(tmp_path / "nuovo.zip", "2026.11.03-1")
    monkeypatch.setattr(ag, "ultima_pubblicata", lambda token: ("2026.11.03-1", "url"))
    monkeypatch.setattr(ag, "scarica", lambda url, token, dove: dove.write_bytes(sorgente.read_bytes()))
    assert ag.aggiorna_da_release(cartella, "t", versione="2026.11.02-1") == "2026.11.03-1"
    assert '"2026.11.03-1"' in (cartella / "gioco" / "app" / "versione.py").read_text(encoding="utf-8")


def _main_installato(tmp_path, monkeypatch, token="t"):
    cartella = _installazione(tmp_path)
    monkeypatch.setattr(ag, "installazione", lambda: cartella)
    monkeypatch.setattr("app.avvio.gia_aperta", lambda: None)
    accesso = tmp_path / "aggiornamenti.json"
    if token:
        accesso.write_text(json.dumps({"token": token}), encoding="utf-8")
    monkeypatch.setattr(ag, "FILE_ACCESSO", accesso)
    return cartella


def test_senza_rete_si_gioca_lo_stesso(tmp_path, monkeypatch, capsys):
    _main_installato(tmp_path, monkeypatch)
    monkeypatch.setattr(ag, "versione_del_ramo", lambda: (_ for _ in ()).throw(OSError("niente rete")))
    assert ag.main() == 0 and "Non riesco ad aggiornare" in capsys.readouterr().out
    errore = urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b""))
    monkeypatch.setattr(ag, "versione_del_ramo", lambda: (_ for _ in ()).throw(errore))
    assert ag.main() == 0 and "Non riesco ad aggiornare" in capsys.readouterr().out


def test_il_codice_non_serve_per_aggiornare(tmp_path, monkeypatch, capsys):
    """Il codice arriva dall'archivio pubblico: si aggiorna anche senza codice di accesso (serve solo ai mazzi)."""
    _main_installato(tmp_path, monkeypatch, token=None)
    usate = []
    monkeypatch.setattr(ag, "aggiorna", lambda cartella: usate.append(cartella) or "2026.12.14-13")
    assert ag.main() == 0 and usate
    uscita = capsys.readouterr().out
    assert "Aggiornata alla versione 2026.12.14-13" in uscita and "Mazzi del negozio spenti" in uscita


def test_gioco_acceso_non_si_aggiorna(tmp_path, monkeypatch):
    """I file del gioco acceso sono in uso: si aggiorna alla prossima apertura."""
    _main_installato(tmp_path, monkeypatch)
    monkeypatch.setattr("app.avvio.gia_aperta", lambda: {"ok": True})
    monkeypatch.setattr(ag, "versione_del_ramo", lambda: pytest.fail("non doveva chiedere a GitHub"))
    assert ag.main() == 0


def test_salva_codice_e_legge_anche_con_bom(tmp_path):
    f = tmp_path / "dati" / "aggiornamenti.json"
    ag.salva_codice("github_pat_abc", f)
    assert json.loads(f.read_text(encoding="utf-8")) == {"token": "github_pat_abc"}
    assert ag.codice_di_accesso(f) == "github_pat_abc"
    f.write_text('{"token": "github_pat_bom"}', encoding="utf-8-sig")  # come lo salva il Blocco note o PowerShell
    assert ag.codice_di_accesso(f) == "github_pat_bom"


def _finestra(monkeypatch, *risposte):
    """Finestra nera finta: `input` risponde con `risposte`, una alla volta."""
    restano = list(risposte)
    monkeypatch.setattr(ag, "_interattivo", lambda: True)
    monkeypatch.setattr(ag, "input", lambda domanda: restano.pop(0), raising=False)
    return restano


def test_codice_mancante_si_incolla_e_si_salva(tmp_path, monkeypatch, capsys):
    _main_installato(tmp_path, monkeypatch, token=None)
    _finestra(monkeypatch, '  "github_pat_nuovo"  ')
    monkeypatch.setattr(ag, "aggiorna", lambda cartella: None)
    assert ag.main() == 0
    assert json.loads(ag.FILE_ACCESSO.read_text(encoding="utf-8")) == {"token": "github_pat_nuovo"}
    uscita = capsys.readouterr().out
    assert "Codice salvato" in uscita and "github_pat_nuovo" not in uscita  # il codice non si stampa


def test_invio_vuoto_salta(tmp_path, monkeypatch, capsys):
    _main_installato(tmp_path, monkeypatch, token=None)
    _finestra(monkeypatch, "")
    monkeypatch.setattr(ag, "aggiorna", lambda cartella: None)
    assert ag.main() == 0
    assert not ag.FILE_ACCESSO.exists() and "niente aggiornamenti" in capsys.readouterr().out


def test_con_il_codice_non_lo_richiede(tmp_path, monkeypatch):
    _main_installato(tmp_path, monkeypatch, token="github_pat_buono")
    monkeypatch.setattr(ag, "_interattivo", lambda: pytest.fail("non doveva chiedere il codice"))
    monkeypatch.setattr(ag, "aggiorna", lambda cartella: None)
    assert ag.main() == 0 and ag.codice_di_accesso() == "github_pat_buono"


def test_non_sembra_un_codice(tmp_path, monkeypatch):
    _main_installato(tmp_path, monkeypatch, token=None)
    _finestra(monkeypatch, "non lo so")
    monkeypatch.setattr(ag, "aggiorna", lambda cartella: None)
    assert ag.main() == 0 and not ag.FILE_ACCESSO.exists()


def test_il_codice_non_va_nei_pacchetti(tmp_path):
    """gioco.zip contiene app/, data/regole, lib/ e l'icona: mai dati/, aggiornamenti.json o mazzi.json."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import distribuzione
    with zipfile.ZipFile(distribuzione.crea_pacchetto(tmp_path / "gioco.zip", None)) as z:
        nomi = z.namelist()
    assert "app/sincro_mazzi.py" in nomi
    assert not [n for n in nomi if "aggiornamenti.json" in n or n.endswith(".sqlite") or "mazzi.json" in n
                or n.startswith(("dati/", "data/immagini"))]
