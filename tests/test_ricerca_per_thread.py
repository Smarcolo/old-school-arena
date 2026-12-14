"""La ricerca si spegne per un thread solo (2026-12-14): lo studio a fine partita del Maestro Miyagi gira in un thread
mentre l'avversaria gioca la partita successiva; con una variabile globale l'uno la spegneva o riaccendeva all'altra."""
import threading

from app.ai import previsione, ricerca


def test_spenta_vale_solo_nel_suo_thread():
    prima = ricerca.attiva
    ricerca.attiva = True
    try:
        dentro, fuori = threading.Event(), threading.Event()
        visto = {}

        def studio():
            with previsione.spenta():  # come maestro._punteggia: le copie giocano solo con le regole
                visto["studio"] = ricerca.accesa()
                dentro.set()
                fuori.wait(5)

        t = threading.Thread(target=studio)
        t.start()
        dentro.wait(5)
        visto["partita"] = ricerca.accesa()
        fuori.set()
        t.join(5)
        assert visto == {"studio": False, "partita": True}
        assert ricerca.accesa()
    finally:
        ricerca.attiva = prima


def test_spenta_annidata_si_riaccende_alla_fine():
    prima = ricerca.attiva
    ricerca.attiva = True
    try:
        with ricerca.spenta():
            with ricerca.spenta():
                assert not ricerca.accesa()
            assert not ricerca.accesa()
        assert ricerca.accesa()
    finally:
        ricerca.attiva = prima
