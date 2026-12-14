"""Versioni del gioco per il PC di casa (2026-11-02). Da lanciare col Python del progetto:

    .venv\\Scripts\\python.exe tools\\distribuzione.py pubblica [--note "cosa cambia"]
        commit + tag v<VERSIONE> + push su GitHub (archivio privato Smarcolo/old-school-arena-pc) e una «release» con
        gioco.zip allegato: il gioco installato la scarica al prossimo avvio (`app/aggiornamento.py`).
    .venv\\Scripts\\python.exe tools\\distribuzione.py installatore [--drive]
        dist/Old School Arena - installazione.zip: Python embeddable, gioco.zip, i dati di adesso (carte e mazzi,
        immagini; non salvataggi, password né codice di accesso, che il gioco chiede al primo avvio) e Installa.bat.
        Con --drive lo copia anche in Google Drive (G:\\Il mio Drive\\Old School Arena).

gioco.zip = app/ (senza __pycache__), lib/ (FastAPI e il resto, da requisiti_gioco.txt con le versioni del .venv),
data/regole, icona.ico. Il Python embeddable (stessa versione del .venv: le librerie compilate come pydantic_core
dipendono da quella) si scarica una volta in dist/scarichi."""
import argparse
import shutil
import sqlite3
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))
from app.aggiornamento import NOME_PACCHETTO, REPO  # noqa: E402
from app.versione import VERSIONE  # noqa: E402

DIST = RADICE / "dist"
INSTALLAZIONE = Path(__file__).resolve().parent / "installazione"
REQUISITI = RADICE / "requisiti_gioco.txt"
PYTHON_EMBED = f"python-{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}-embed-amd64.zip"
FILE_PTH = f"python{sys.version_info.major}{sys.version_info.minor}._pth"
DRIVE = Path(r"G:\Il mio Drive\Old School Arena")
NOME_INSTALLATORE = "Old School Arena - installazione.zip"


def librerie() -> Path:
    """dist/lib con le librerie del gioco, rifatta solo se requisiti_gioco.txt o il .venv sono cambiati."""
    lib = DIST / "lib"
    vincoli = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True,
                             check=True).stdout
    impronta = REQUISITI.read_text(encoding="utf-8") + vincoli
    segno = lib / ".fatta_con"
    if segno.exists() and segno.read_text(encoding="utf-8") == impronta:
        return lib
    shutil.rmtree(lib, ignore_errors=True)
    DIST.mkdir(exist_ok=True)
    file_vincoli = DIST / "vincoli.txt"
    file_vincoli.write_text(vincoli, encoding="utf-8")
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", str(lib), "--only-binary=:all:",
                    "-r", str(REQUISITI), "-c", str(file_vincoli)], check=True)
    shutil.rmtree(lib / "bin", ignore_errors=True)  # comandi con il percorso di questo PC: non servono
    segno.write_text(impronta, encoding="utf-8")
    return lib


def _metti(z: zipfile.ZipFile, cartella: Path, dentro: str) -> None:
    for file in sorted(cartella.rglob("*")):
        if file.is_file() and "__pycache__" not in file.parts and file.suffix != ".pyc":
            z.write(file, f"{dentro}/{file.relative_to(cartella).as_posix()}")


def crea_pacchetto(dove: Path, lib: Path | None) -> Path:
    """gioco.zip: tutto quello che va nella cartella gioco/ dell'installazione."""
    dove.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dove, "w", zipfile.ZIP_DEFLATED) as z:
        _metti(z, RADICE / "app", "app")
        _metti(z, RADICE / "data" / "regole", "data/regole")
        if lib is not None:
            _metti(z, lib, "lib")
        z.write(RADICE / "icona.ico", "icona.ico")
        z.write(REQUISITI, "requisiti_gioco.txt")
    return dove


def _git(*argomenti: str, controlla: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *argomenti], cwd=RADICE, capture_output=True, text=True, check=controlla)


def pubblica(note: str) -> None:
    tag = f"v{VERSIONE}"
    if subprocess.run(["gh", "release", "view", tag, "--repo", REPO], capture_output=True).returncode == 0:
        sys.exit(f"La versione {VERSIONE} è già pubblicata: aggiorna app/versione.py prima di pubblicare.")
    _git("add", "-A")
    if _git("diff", "--cached", "--quiet", controlla=False).returncode != 0:
        _git("commit", "-m", f"Versione {VERSIONE}\n\n{note}\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
    if _git("tag", "--list", tag).stdout.strip() == "":
        _git("tag", tag)
    _git("push", "origin", "HEAD", "--tags")
    pacchetto = crea_pacchetto(DIST / NOME_PACCHETTO, librerie())
    subprocess.run(["gh", "release", "create", tag, str(pacchetto), "--repo", REPO, "--title", VERSIONE,
                    "--notes", note or f"Versione {VERSIONE}"], cwd=RADICE, check=True)
    print(f"Pubblicata la versione {VERSIONE}: il PC di casa la prende al prossimo avvio del gioco.")


def python_embed() -> Path:
    file = DIST / "scarichi" / PYTHON_EMBED
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(f"https://www.python.org/ftp/python/{PYTHON_EMBED.split('-')[1]}/{PYTHON_EMBED}",
                                   file)
    return file


def installatore(drive: bool) -> Path:
    cartella = DIST / "installatore" / "Old School Arena"
    shutil.rmtree(cartella.parent, ignore_errors=True)
    with zipfile.ZipFile(python_embed()) as z:
        z.extractall(cartella / "python")
    # il Python embeddable cerca i moduli solo dove dice il suo ._pth: anche nel gioco e nelle sue librerie
    (cartella / "python" / FILE_PTH).write_text(
        f"python{sys.version_info.major}{sys.version_info.minor}.zip\n.\n..\\gioco\n..\\gioco\\lib\n", encoding="utf-8")
    crea_pacchetto(cartella / NOME_PACCHETTO, librerie())
    dati = cartella / "dati"
    dati.mkdir()
    da, a = sqlite3.connect(RADICE / "data" / "carte.sqlite"), sqlite3.connect(dati / "carte.sqlite")
    da.backup(a)  # copia coerente anche col gioco acceso
    da.close()
    a.close()
    if (RADICE / "data" / "immagini").exists():
        shutil.copytree(RADICE / "data" / "immagini", dati / "immagini")
    # mai il codice di accesso nel pacchetto (sta in Google Drive): il gioco lo chiede al primo avvio (2026-11-07)
    for nome in ("Installa.bat", "installa.py", "Avvia.bat"):
        shutil.copy2(INSTALLAZIONE / nome, cartella / nome)
    finale = DIST / NOME_INSTALLATORE
    with zipfile.ZipFile(finale, "w", zipfile.ZIP_DEFLATED) as z:
        _metti(z, cartella, cartella.name)
    print(f"Installatore pronto: {finale} ({finale.stat().st_size // 1_000_000} MB)")
    if drive:
        DRIVE.mkdir(parents=True, exist_ok=True)
        shutil.copy2(finale, DRIVE / NOME_INSTALLATORE)
        print(f"Copiato in {DRIVE}")
    return finale


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sotto = p.add_subparsers(dest="cosa", required=True)
    sotto.add_parser("pubblica").add_argument("--note", default="")
    sotto.add_parser("installatore").add_argument("--drive", action="store_true")
    sotto.add_parser("pacchetto")
    a = p.parse_args()
    if a.cosa == "pubblica":
        pubblica(a.note)
    elif a.cosa == "installatore":
        installatore(a.drive)
    else:
        print(crea_pacchetto(DIST / NOME_PACCHETTO, librerie()))


if __name__ == "__main__":
    main()
