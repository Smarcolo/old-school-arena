"""Avvio del server. `python -m app.avvio` = solo su questo PC (avvia.bat); `python -m app.avvio --rete` = anche
dagli altri dispositivi della rete di casa, per esempio l'iPad (avvia_ipad.bat), con una password.

La password si crea la prima volta in data/password.txt: si può cambiare scrivendone un'altra nel file."""
import os
import secrets
import socket
import sys
import time
import webbrowser

from app.config import DATI

PORTA = 8000
FILE_PASSWORD = DATI / "password.txt"


def password() -> str:
    if FILE_PASSWORD.exists() and (scritta := FILE_PASSWORD.read_text(encoding="utf-8").strip()):
        return scritta
    nuova = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(8))
    FILE_PASSWORD.parent.mkdir(parents=True, exist_ok=True)
    FILE_PASSWORD.write_text(nuova + "\n", encoding="utf-8")
    return nuova


def ip_di_casa() -> str:
    """L'indirizzo di questo PC nella rete di casa (non manda niente: serve solo a sapere quale scheda di rete esce)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.168.1.1", 80))
            return s.getsockname()[0]
        except OSError:
            return socket.gethostbyname(socket.gethostname())


def gia_aperta() -> dict | None:
    """Se il gioco è già acceso su questo PC, cosa risponde /api/salute (None se non c'è). Due server insieme
    terrebbero due partite diverse in memoria (il PC su uno, l'iPad sull'altro) e non si vedrebbero mai."""
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORTA}/api/salute", timeout=2) as r:
            return json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError):
        return None


def versione_accesa() -> str:
    """La versione del gioco già acceso ("" se non lo dice)."""
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORTA}/api/versione", timeout=2) as r:
            return str(json.loads(r.read().decode("utf-8")).get("versione", ""))
    except (OSError, ValueError, AttributeError):
        return ""


def e_vecchia(accesa: str) -> bool:
    """Il gioco acceso è di una versione precedente a quella su disco: le carte nuove lì dentro non ci sono."""
    from app.aggiorna import numeri
    from app.versione import VERSIONE
    return bool(accesa) and numeri(accesa) < numeri(VERSIONE)


def aspetta_che_si_chiuda(accesa: str) -> None:
    """Il gioco vecchio non si chiude da qui: lo chiude chi gioca, e appena è chiuso parte quello nuovo."""
    from app.versione import VERSIONE
    print("=" * 64)
    print(f"  È ANCORA ACCESO IL GIOCO VECCHIO ({accesa}).")
    print("  Chiudi l'ALTRA finestra nera di Old School Arena: appena la chiudi")
    print(f"  parte da sola la versione nuova ({VERSIONE}).")
    print("  Le partite sono salvate: le ritrovi in «Riprendi».")
    print("=" * 64, flush=True)
    mancate = 0
    while mancate < 2:  # due di fila: una risposta lenta non vuol dire che è chiuso
        time.sleep(1)
        mancate = mancate + 1 if gia_aperta() is None else 0


def main() -> None:
    import uvicorn
    rete = "--rete" in sys.argv
    acceso = gia_aperta()
    if acceso is not None and e_vecchia(accesa := versione_accesa()):
        aspetta_che_si_chiuda(accesa)
        rete = rete or bool(acceso.get("rete"))  # se c'era l'iPad collegato, resta collegato
        acceso = gia_aperta()
    if acceso is not None:
        if rete and not acceso.get("rete"):
            print("Old School Arena è già aperta, ma SOLO per questo PC (avviata con «Old School Arena»).")
            print("Chiudi quella finestra nera e riapri «Old School Arena (iPhone e iPad)»: così PC e iPad")
            print("giocano sulla stessa partita.")
        else:
            print("Old School Arena è già aperta: uso quella (PC e iPad vedono la stessa partita).")
            if "--senza-browser" not in sys.argv:
                webbrowser.open(f"http://127.0.0.1:{PORTA}")
        return
    from app import aggiornamento
    if aggiornamento.installazione() is not None:  # gioco installato (PC di casa): i mazzi del negozio
        from app import sincro_mazzi
        sincro_mazzi.all_avvio()
    if rete:
        os.environ["OSA_PASSWORD"] = password()
        print("=" * 64)
        print("  OLD SCHOOL ARENA - aperta alla rete di casa")
        print(f"  Sull'iPad (stesso Wi-Fi) apri in Safari:  http://{ip_di_casa()}:{PORTA}")
        print(f"  Password: {os.environ['OSA_PASSWORD']}   (nome utente: quello che vuoi)")
        print(f"  La password si cambia nel file {FILE_PASSWORD}")
        print("  Se Windows chiede il permesso per Python sulle reti private: Consenti.")
        print("  Per fermare il gioco chiudi questa finestra.")
        print("=" * 64)
    if "--senza-browser" not in sys.argv:
        webbrowser.open(f"http://127.0.0.1:{PORTA}")
    uvicorn.run("app.api.main:app", host="0.0.0.0" if rete else "127.0.0.1", port=PORTA)


if __name__ == "__main__":
    main()
