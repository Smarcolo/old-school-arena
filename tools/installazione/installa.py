"""Installa Old School Arena per questo utente in %LOCALAPPDATA%\\OldSchoolArena e crea i collegamenti sul Desktop
e nel menu Start. Gira con il Python che sta nel pacchetto (cartella python/), quindi usa solo la libreria standard.

Reinstallare non cancella niente: i dati (mazzi, salvataggi, password) si copiano solo se mancano, e il gioco si
sostituisce solo se quello del pacchetto non è più vecchio di quello già installato (che si aggiorna da solo)."""
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

QUI = Path(__file__).resolve().parent
DEST = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "OldSchoolArena"
PROVA = "--prova" in sys.argv  # nelle prove: niente collegamenti veri sul Desktop, il gioco acceso non importa
COLLEGAMENTI = [("Old School Arena", ""), ("Old School Arena (iPhone e iPad)", "--rete")]


def numeri(testo: str) -> tuple[int, ...]:
    trovata = re.search(r'VERSIONE\s*=\s*"([^"]+)"', testo)
    return tuple(int(n) for n in re.findall(r"\d+", trovata.group(1))) if trovata else ()


def acceso() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/api/salute", timeout=2):
            return True
    except OSError:
        return False


def installa_gioco() -> None:
    pacchetto = QUI / "gioco.zip"
    with zipfile.ZipFile(pacchetto) as z:
        nuova = numeri(z.read("app/versione.py").decode("utf-8"))
    attuale = DEST / "gioco" / "app" / "versione.py"
    if attuale.exists() and numeri(attuale.read_text(encoding="utf-8")) > nuova:
        print("Il gioco installato è già più nuovo di questo pacchetto: lo lascio com'è.")
        return
    shutil.rmtree(DEST / "gioco", ignore_errors=True)
    with zipfile.ZipFile(pacchetto) as z:
        z.extractall(DEST / "gioco")


def copia_dati() -> None:
    """Solo i file che mancano: un mazzo fatto su questo PC non si perde reinstallando."""
    origine = QUI / "dati"
    if not origine.exists():
        return
    for file in origine.rglob("*"):
        arrivo = DEST / "dati" / file.relative_to(origine)
        if file.is_dir():
            arrivo.mkdir(parents=True, exist_ok=True)
        elif not arrivo.exists() or file.name == "aggiornamenti.json":  # un codice di accesso nuovo sostituisce il vecchio
            arrivo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, arrivo)


def crea_collegamenti() -> None:
    def q(p) -> str:
        return "'" + str(p).replace("'", "''") + "'"
    righe = ["$sh = New-Object -ComObject WScript.Shell",
             "$cartelle = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))"]
    for nome, argomenti in COLLEGAMENTI:
        righe += ["foreach ($c in $cartelle) {",
                  f"  $s = $sh.CreateShortcut((Join-Path $c {q(nome + '.lnk')}))",
                  f"  $s.TargetPath = {q(DEST / 'Avvia.bat')}",
                  f"  $s.Arguments = {q(argomenti)}",
                  f"  $s.WorkingDirectory = {q(DEST)}",
                  f"  $s.IconLocation = {q(DEST / 'gioco' / 'icona.ico')}",
                  "  $s.Save()", "}"]
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "\n".join(righe)],
                   check=True)


def main() -> int:
    print(f"Installo Old School Arena in {DEST}")
    if acceso() and not PROVA:
        print("Old School Arena è aperta: chiudi la sua finestra nera e rilancia Installa.")
        return 1
    DEST.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(DEST / "python", ignore_errors=True)
    shutil.copytree(QUI / "python", DEST / "python")
    installa_gioco()
    copia_dati()
    shutil.copy2(QUI / "Avvia.bat", DEST / "Avvia.bat")
    if not PROVA:
        crea_collegamenti()
    print()
    print("Fatto! Sul Desktop trovi «Old School Arena» e «Old School Arena (iPhone e iPad)».")
    print("A ogni avvio il gioco controlla da solo se c'è una versione nuova e la installa.")
    print("Puoi cancellare questa cartella e il file scaricato.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
