"""Lo studio del Maestro a fine partita (thread) lascia passare il tavolo: niente rallentamenti della partita dopo."""
import threading
import time

from app.ai import previsione


def test_cedi_chiama_l_attesa_solo_nel_thread_dello_studio():
    chiamate = []
    previsione.cedi()  # fuori dallo studio non fa niente
    with previsione.cedendo(lambda: chiamate.append(threading.current_thread().name)):
        previsione.cedi()
        altro = threading.Thread(target=previsione.cedi, name="tavolo")
        altro.start(); altro.join()
    previsione.cedi()
    assert chiamate == [threading.current_thread().name]


def test_l_orologio_dello_studio_non_conta_le_pause():
    with previsione.cedendo(lambda: time.sleep(0.2)):
        inizio = previsione.orologio()
        previsione.cedi()
        assert previsione.orologio() - inizio < 0.1
    assert abs(previsione.orologio() - time.monotonic()) < 0.01


def test_lo_studio_aspetta_le_richieste_del_tavolo():
    from fastapi.testclient import TestClient

    from app.api import main
    visto = {}

    @main.app.get("/api/prova-studio")
    def durante() -> dict:
        visto["libero"] = main.tavolo_libero.is_set()
        return {}
    main.app.router.routes.insert(0, main.app.router.routes.pop())
    try:
        TestClient(main.app).get("/api/prova-studio")
    finally:
        main.app.router.routes.pop(0)
    assert visto["libero"] is False and main.tavolo_libero.is_set()

    # tavolo occupato: lo studio aspetta, ma non se è proprio «Dove ho sbagliato?» ad aspettare lui
    chiave = ("x", 1)
    main.tavolo_libero.clear()
    try:
        fatto = threading.Event()
        t = threading.Thread(target=lambda: (main._aspetta_il_tavolo(chiave), fatto.set()))
        t.start()
        assert not fatto.wait(0.3)
        main.studio_atteso.add(chiave)
        assert fatto.wait(1)
    finally:
        main.studio_atteso.discard(chiave)
        main.tavolo_libero.set()
