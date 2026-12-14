"""Aggiornamenti del gioco installato (PC di casa, 2026-11-02, Marco: «installarla sul PC di casa e che riceva gli
aggiornamenti quando li facciamo qui»).

Il gioco installato sta in una cartella così (la crea `Installa.bat`, vedi `tools/installatore.py`):

    OldSchoolArena/
        python/   Python «embeddable», che trova il gioco grazie al suo file ._pth
        gioco/    questo codice + lib/ (FastAPI, uvicorn...) + data/regole: si sostituisce tutto a ogni versione
        dati/     mazzi, carte, salvataggi, password (OSA_DATI): non si tocca mai
        Avvia.bat lancia `python -m app.aggiornamento` e poi `python -m app.avvio`

Qui, a ogni avvio (dal 2026-12-14, versione unita PC + browser): legge `VERSIONE` nel ramo `RAMO` dell'archivio
`REPO_CODICE` (lo stesso che segue `app/aggiorna.py` nella cartella del negozio e da cui si costruisce il sito per
l'iPad); se è più nuova scarica lo zip del ramo, ne apre app/, data/regole e l'icona in gioco.nuovo, ci copia le
librerie che ci sono già (gioco/lib: lo zip del ramo non le ha) e lo scambia con gioco (la precedente resta in
gioco.vecchio). L'archivio è pubblico: per il codice non serve nessun codice di accesso.
Il codice di accesso (dati/aggiornamenti.json, {"token": "..."}, token GitHub di sola lettura dell'archivio privato
`REPO`) serve ancora ai mazzi del negozio: se manca lo chiede nella finestra nera e lo salva (`chiedi_codice`: Invio
vuoto = salta). Il codice non si stampa mai e non va nei pacchetti.
Prima (fino alla 2026.12.10-2) il codice arrivava dalle release di `REPO` (`gioco.zip` con lib/, `aggiorna_da_release`):
la 2026.12.14-12 è stata pubblicata anche lì, così il gioco di casa riceve questo file e da allora segue il ramo.
Senza rete o con qualunque errore si gioca con la versione che c'è.
Durante lo sviluppo (cartella del progetto, niente python/ accanto) non fa niente.
Dopo questo controllo `app.avvio` sincronizza i mazzi del negozio con lo stesso codice (`app/sincro_mazzi.py`)."""
import json
import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

from app.config import DATI, RADICE
from app.versione import VERSIONE

REPO = "Smarcolo/old-school-arena-pc"  # privato: i mazzi del negozio (sincro_mazzi) e le vecchie release del gioco
REPO_CODICE = "Smarcolo/old-school-arena"  # pubblico: la versione unica del gioco, PC e iPad
RAMO = "claude/old-school-arena-setup-o0x9qi"
URL_VERSIONE = f"https://raw.githubusercontent.com/{REPO_CODICE}/{RAMO}/app/versione.py"
URL_ZIP = f"https://github.com/{REPO_CODICE}/archive/refs/heads/{RAMO}.zip"
DAL_RAMO = ("app/", "data/regole/", "icona.ico", "requirements.txt")  # quello che va in gioco/ (lib/ resta la sua)
FILE_ACCESSO = DATI / "aggiornamenti.json"
NOME_PACCHETTO = "gioco.zip"
API = "https://api.github.com"
TENTATIVI = 3  # codici incollati e rifiutati di fila prima di lasciar perdere fino al prossimo avvio


def numeri(versione: str) -> tuple[int, ...]:
    """«v2026.11.02-1» → (2026, 11, 2, 1): così «2026.11.10-1» viene dopo «2026.11.02-3»."""
    return tuple(int(n) for n in re.findall(r"\d+", versione))


def installazione(radice: Path = RADICE) -> Path | None:
    """La cartella dell'installazione, se questo codice gira dal gioco installato (gioco/ accanto a python/)."""
    if radice.name == "gioco" and (radice.parent / "python" / "python.exe").exists():
        return radice.parent
    return None


def codice_di_accesso(file: Path | None = None) -> str | None:
    try:
        return json.loads((file or FILE_ACCESSO).read_text(encoding="utf-8-sig")).get("token") or None
    except (OSError, ValueError, AttributeError):
        return None


def salva_codice(token: str, file: Path | None = None) -> None:
    file = file or FILE_ACCESSO
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"token": token}), encoding="utf-8")


def _interattivo() -> bool:
    return sys.stdin is not None and sys.stdin.isatty()


def chiedi_codice(motivo: str, leggi=None) -> str | None:
    """Chiede nella finestra nera di incollare il codice di accesso e lo salva; None = saltato (o niente finestra)."""
    print(motivo)
    if not _interattivo():
        print(f"Il codice di accesso va scritto in {FILE_ACCESSO} come {{\"token\": \"...\"}}.")
        return None
    print("Incolla qui il codice di accesso di GitHub (tasto destro oppure Ctrl+V) e premi Invio.")
    print("Solo Invio = salta, si gioca con la versione che c'è.")
    try:
        token = (leggi or input)("Codice: ").strip().strip("\"'").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None
    if not token:
        print("Va bene: niente aggiornamenti per questa volta.")
        return None
    if any(c.isspace() for c in token) or not token.isascii():
        print("Questo non sembra un codice di accesso: lo salto (te lo richiedo al prossimo avvio).")
        return None
    salva_codice(token)
    print(f"Codice salvato in {FILE_ACCESSO}.")
    return token


def _richiesta(url: str, token: str, accetta: str) -> urllib.request.Request:
    r = urllib.request.Request(url, headers={"Accept": accetta, "User-Agent": "OldSchoolArena-aggiornamenti",
                                             "X-GitHub-Api-Version": "2022-11-28"})
    # non ripetuta nei reindirizzamenti: il file vero sta su un altro server, che rifiuta il token di GitHub
    r.add_unredirected_header("Authorization", f"Bearer {token}")
    return r


def ultima_pubblicata(token: str) -> tuple[str, str] | None:
    """(versione, indirizzo del pacchetto) dell'ultima versione pubblicata, None se non ce n'è."""
    with urllib.request.urlopen(_richiesta(f"{API}/repos/{REPO}/releases/latest", token,
                                           "application/vnd.github+json"), timeout=8) as r:
        dati = json.loads(r.read().decode("utf-8"))
    for allegato in dati.get("assets", []):
        if allegato.get("name") == NOME_PACCHETTO:
            return dati["tag_name"].lstrip("v"), allegato["url"]
    return None


def scarica(url: str, token: str, dove: Path) -> None:
    with urllib.request.urlopen(_richiesta(url, token, "application/octet-stream"), timeout=120) as r, \
            open(dove, "wb") as f:
        shutil.copyfileobj(r, f)


def versione_nel_pacchetto(pacchetto: Path) -> str | None:
    with zipfile.ZipFile(pacchetto) as z:
        try:
            testo = z.read("app/versione.py").decode("utf-8")
        except KeyError:
            return None
    trovata = re.search(r'VERSIONE\s*=\s*"([^"]+)"', testo)
    return trovata.group(1) if trovata else None


def installa(pacchetto: Path, cartella: Path) -> None:
    """Apre il pacchetto in gioco.nuovo e lo mette al posto di gioco; se lo scambio non riesce torna com'era."""
    nuovo = cartella / "gioco.nuovo"
    shutil.rmtree(nuovo, ignore_errors=True)
    with zipfile.ZipFile(pacchetto) as z:
        z.extractall(nuovo)
    _scambia(cartella)


def _scambia(cartella: Path) -> None:
    """gioco.nuovo (già pronto) al posto di gioco; la precedente in gioco.vecchio."""
    nuovo, gioco, vecchio = cartella / "gioco.nuovo", cartella / "gioco", cartella / "gioco.vecchio"
    if not (nuovo / "app" / "avvio.py").exists():
        shutil.rmtree(nuovo, ignore_errors=True)
        raise ValueError("pacchetto incompleto")
    shutil.rmtree(vecchio, ignore_errors=True)
    gioco.rename(vecchio)
    try:
        nuovo.rename(gioco)
    except OSError:
        vecchio.rename(gioco)
        raise


def versione_del_ramo(timeout: float = 10) -> str | None:
    with urllib.request.urlopen(urllib.request.Request(URL_VERSIONE, headers={"User-Agent": "OldSchoolArena-aggiornamenti"}),
                                timeout=timeout) as r:
        trovata = re.search(r'VERSIONE\s*=\s*"([^"]+)"', r.read().decode("utf-8"))
    return trovata.group(1) if trovata else None


def scarica_ramo(dove: Path) -> None:
    richiesta = urllib.request.Request(URL_ZIP, headers={"User-Agent": "OldSchoolArena-aggiornamenti"})
    with urllib.request.urlopen(richiesta, timeout=180) as r, open(dove, "wb") as f:
        shutil.copyfileobj(r, f)


def installa_dal_ramo(zip_ramo: Path, cartella: Path, attesa: str) -> None:
    """Dallo zip del ramo (tutto dentro «old-school-arena-<ramo>/») solo app/, data/regole e l'icona, più le librerie
    del gioco installato; controlla che dentro ci sia la versione attesa, poi lo scambio."""
    nuovo = cartella / "gioco.nuovo"
    shutil.rmtree(nuovo, ignore_errors=True)
    with zipfile.ZipFile(zip_ramo) as z:
        for voce in z.infolist():
            parti = voce.filename.split("/", 1)
            if len(parti) < 2 or not parti[1] or voce.is_dir() or "__pycache__" in parti[1]:
                continue
            if not (parti[1].startswith(DAL_RAMO[:2]) or parti[1] in DAL_RAMO[2:]):
                continue
            dove = nuovo / parti[1]
            dove.parent.mkdir(parents=True, exist_ok=True)
            with z.open(voce) as sorgente, open(dove, "wb") as f:
                shutil.copyfileobj(sorgente, f)
    versione = nuovo / "app" / "versione.py"
    trovata = re.search(r'VERSIONE\s*=\s*"([^"]+)"', versione.read_text(encoding="utf-8")) if versione.exists() else None
    if not trovata or trovata.group(1) != attesa:
        shutil.rmtree(nuovo, ignore_errors=True)
        raise ValueError("il pacchetto scaricato non è quello giusto")
    if (cartella / "gioco" / "lib").is_dir():
        shutil.copytree(cartella / "gioco" / "lib", nuovo / "lib")
    _scambia(cartella)


def aggiorna(cartella: Path, versione: str = VERSIONE) -> str | None:
    """Dal ramo pubblico: scarica e installa la versione se è più nuova. Ritorna la versione installata (None = niente)."""
    nuova = versione_del_ramo()
    if nuova is None or numeri(nuova) <= numeri(versione):
        return None
    print(f"È uscita la versione {nuova} (questa è la {versione}): la scarico...")
    zip_ramo = cartella / "gioco.zip.scarico"
    try:
        scarica_ramo(zip_ramo)
        installa_dal_ramo(zip_ramo, cartella, nuova)
    finally:
        zip_ramo.unlink(missing_ok=True)
    return nuova


def aggiorna_da_release(cartella: Path, token: str, versione: str = VERSIONE) -> str | None:
    """Il modo di prima (fino alla 2026.12.10-2): ultima release di `REPO` con `gioco.zip`. Non più usato da `main`."""
    ultima = ultima_pubblicata(token)
    if ultima is None or numeri(ultima[0]) <= numeri(versione):
        return None
    nuova, url = ultima
    print(f"È uscita la versione {nuova} (questa è la {versione}): la scarico...")
    pacchetto = cartella / "gioco.zip.scarico"
    try:
        scarica(url, token, pacchetto)
        if versione_nel_pacchetto(pacchetto) != nuova:
            raise ValueError("il pacchetto scaricato non è quello giusto")
        installa(pacchetto, cartella)
    finally:
        pacchetto.unlink(missing_ok=True)
    return nuova


def main() -> int:
    cartella = installazione()
    if cartella is None:
        return 0
    from app.avvio import gia_aperta
    if gia_aperta() is not None:
        return 0  # il gioco è già acceso: i suoi file sono in uso, si aggiorna alla prossima apertura
    print("Controllo se c'è una versione nuova...")
    try:
        nuova = aggiorna(cartella)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
        print(f"Non riesco ad aggiornare ({e}): gioco con la versione {VERSIONE}.")
    else:
        print(f"Aggiornata alla versione {nuova}." if nuova else f"Hai già l'ultima versione ({VERSIONE}).")
    if codice_di_accesso() is None:  # serve ai mazzi del negozio (app/sincro_mazzi.py), subito dopo
        chiedi_codice(f"Mazzi del negozio spenti: manca il codice di accesso in {FILE_ACCESSO}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
