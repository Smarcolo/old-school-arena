"""Mazzi del negozio per il PC di casa (2026-11-07). Da lanciare col Python del progetto:

    .venv\\Scripts\\python.exe tools\\pubblica_mazzi.py [--forza]
        esporta la tabella `mazzi` di data/carte.sqlite in data/mazzi.json (`app.sincro_mazzi.esporta`) e, se qualcosa
        è cambiato dall'ultima esportazione (impronta in data/pubblica_mazzi.json) o l'allegato manca, lo carica con
        `gh release upload --clobber` nella release fissa «mazzi» dell'archivio privato (la crea se non c'è, come
        pre-release e mai «latest»: gli aggiornamenti del gioco chiedono la latest).
    .venv\\Scripts\\python.exe tools\\pubblica_mazzi.py registra
        crea (o rifà) l'operazione pianificata di Windows `OPERAZIONE`: il 1° del mese alle 9:00, appena possibile se
        il PC era spento, lancia tools\\pubblica_mazzi.bat, che scrive in data\\pubblica_mazzi.log.

Il gioco installato a casa li scarica all'avvio (`app/sincro_mazzi.py`). gh deve essere autenticato su questo PC."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))
from app.aggiornamento import REPO  # noqa: E402
from app.cards import database  # noqa: E402
from app.config import DATI  # noqa: E402
from app.sincro_mazzi import NOME_ALLEGATO, TAG, esporta  # noqa: E402

FILE_STATO = DATI / "pubblica_mazzi.json"
FILE_MAZZI = DATI / NOME_ALLEGATO
BAT = Path(__file__).resolve().with_suffix(".bat")
OPERAZIONE = "Old School Arena - pubblica mazzi"


def _gh() -> str:
    return shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"


def _esegui(*argomenti: str, controlla: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run([_gh(), *argomenti], capture_output=True, text=True, encoding="utf-8", check=controlla)


def allegato_presente() -> bool | None:
    """True/False se la release «mazzi» ha mazzi.json; None se la release non esiste."""
    r = _esegui("release", "view", TAG, "--repo", REPO, "--json", "assets", controlla=False)
    if r.returncode != 0:
        return None
    return any(a.get("name") == NOME_ALLEGATO for a in json.loads(r.stdout).get("assets", []))


def pubblica(forza: bool = False) -> int:
    print(f"--- {datetime.now():%d/%m/%Y %H:%M} pubblicazione dei mazzi")
    conn = database.connetti()
    try:
        dati = esporta(conn)
    finally:
        conn.close()
    try:
        prima = json.loads(FILE_STATO.read_text(encoding="utf-8")).get("impronta")
    except (OSError, ValueError):
        prima = None
    presente = allegato_presente()
    if not forza and presente and prima == dati["impronta"]:
        print(f"Niente di cambiato nei {len(dati['mazzi'])} mazzi dall'ultima esportazione: non carico niente.")
        return 0
    FILE_MAZZI.write_text(json.dumps(dati, ensure_ascii=False, indent=1), encoding="utf-8")
    if presente is None:
        _esegui("release", "create", TAG, "--repo", REPO, "--title", "Mazzi del negozio", "--prerelease",
                "--latest=false", "--notes", "mazzi.json per il PC di casa (tools/pubblica_mazzi.py): non è una "
                "versione del gioco.")
        print(f"Creata la release «{TAG}».")
    _esegui("release", "upload", TAG, str(FILE_MAZZI), "--clobber", "--repo", REPO)
    FILE_STATO.write_text(json.dumps({"impronta": dati["impronta"], "esportato": dati["esportato"]}), encoding="utf-8")
    print(f"Pubblicati {len(dati['mazzi'])} mazzi ({', '.join(m['nome'] for m in dati['mazzi'])}).")
    return 0


def xml_operazione(utente: str, inizio: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Old School Arena: pubblica i mazzi del negozio per il PC di casa ({BAT}).</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{inizio}</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByMonth>
        <DaysOfMonth><Day>1</Day></DaysOfMonth>
        <Months><January/><February/><March/><April/><May/><June/><July/><August/><September/><October/><November/><December/></Months>
      </ScheduleByMonth>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{utente}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <ExecutionTimeLimit>PT30M</ExecutionTimeLimit>
    <RestartOnFailure>
      <Interval>PT1H</Interval>
      <Count>3</Count>
    </RestartOnFailure>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{BAT}</Command>
      <WorkingDirectory>{RADICE}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def registra() -> None:
    adesso = datetime.now()
    mese, anno = (adesso.month % 12) + 1, adesso.year + (adesso.month == 12)
    inizio = f"{anno:04d}-{mese:02d}-01T09:00:00"
    utente = f"{os.environ.get('USERDOMAIN', '')}\\{os.environ['USERNAME']}".lstrip("\\")
    with tempfile.TemporaryDirectory() as cartella:
        file = Path(cartella) / "operazione.xml"
        file.write_text(xml_operazione(utente, inizio), encoding="utf-16")
        subprocess.run(["schtasks", "/create", "/tn", OPERAZIONE, "/xml", str(file), "/f"], check=True)
    print(f"Operazione pianificata «{OPERAZIONE}»: il 1° di ogni mese alle 9:00 (la prima il {inizio[:10]}).")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cosa", nargs="?", choices=["pubblica", "registra"], default="pubblica")
    p.add_argument("--forza", action="store_true", help="carica anche se non è cambiato niente")
    a = p.parse_args()
    if a.cosa == "registra":
        registra()
        return 0
    try:
        return pubblica(a.forza)
    except subprocess.CalledProcessError as e:
        print(f"gh non è riuscito ({e.returncode}): {(e.stderr or '').strip()}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
