"""Il Maestro del Dojo: a fine partita rivede le mosse e dice cosa hai sbagliato e cosa avresti dovuto fare."""
import time
from collections import Counter

from fastapi.testclient import TestClient

from app import maestro
from app.api import main
from app.engine import azioni
from app.engine.stato import Fase
from tests.test_allenatore import LEI, TU, in_mano, posizione

client = TestClient(main.app)


def _incontro(p, allenamento=False):
    r = client.post("/api/partite", json={"allenamento": allenamento}).json()
    inc = main.partite[r["id"]]
    p.scelte_manuali = {TU}
    inc.partita = p
    return r["id"], inc


def _rivedi_tutto(id_):
    for _ in range(50):
        r = client.post(f"/api/partite/{id_}/maestro?numero=1").json()
        if r["finito"]:
            return r
    raise AssertionError("il Maestro non finisce mai")


def test_il_maestro_trova_la_terra_dimenticata_anche_ad_allenatore_spento():
    p = posizione(mano=["Mountain"], campo=["Mountain", "Mountain"], fase=Fase.PRINCIPALE_2)
    id_, inc = _incontro(p)
    r = client.post(f"/api/partite/{id_}/comando", json={"testo": "fine turno"}).json()
    assert r["allenatore"] is None and r["messaggio"].startswith("Turno passato")  # durante la partita: silenzio
    assert [v["esito"] for v in main.diario[id_]] == [None]  # da rivedere a fine partita
    rec = _rivedi_tutto(id_)
    assert rec["quanti_errori"] == 1 and rec["totale"] == 1
    errore = rec["errori"][0]
    assert errore["tua"] == "finire il turno senza fare altro"
    assert errore["consiglio"].endswith("gioca la terra Mountain")
    assert errore["perche"][0].startswith("Hai dimenticato la terra!")
    assert errore["sicuro"] and errore["grave"] and errore["turno"] == 5
    assert (errore["kata"], errore["titolo_kata"]) == (14, "Il ritmo")
    assert rec["lezione"]["kata"] == 14 and rec["detto"]
    assert main.diario[id_][0]["stato"] is None  # rivista: la posizione non resta in memoria


def test_mossa_giusta_nessun_errore():
    p = posizione(mano=["Mountain"], campo=["Mountain", "Mountain"], fase=Fase.PRINCIPALE_2)
    id_, inc = _incontro(p)
    client.post(f"/api/partite/{id_}/comando", json={"testo": f"gioca {in_mano(p, 'Mountain').id}"})
    rec = _rivedi_tutto(id_)
    assert rec["totale"] == 1 and rec["quanti_errori"] == 0 and rec["errori"] == []


def test_mosse_rifiutate_e_domande_non_vanno_nel_diario():
    p = posizione(mano=["Serra Angel"], campo=["Mountain"])
    id_, inc = _incontro(p)
    client.post(f"/api/partite/{id_}/comando", json={"testo": f"gioca {in_mano(p, 'Serra Angel').id}"})  # 1 mana
    client.post(f"/api/partite/{id_}/comando", json={"testo": "giudice cosa fa il volare?"})
    assert main.diario.get(id_, []) == []


def test_con_l_allenatore_il_consiglio_ignorato_e_gia_un_errore():
    p = posizione(mano=["Mountain"], campo=["Mountain", "Mountain"], fase=Fase.PRINCIPALE_2)
    id_, inc = _incontro(p, allenamento=True)
    assert client.post(f"/api/partite/{id_}/comando", json={"testo": "fine turno"}).json()["allenatore"]["ferma"]
    client.post(f"/api/partite/{id_}/comando", json={"testo": "fine turno", "forza": True})  # «Gioco la mia»
    voce, = main.diario[id_]
    assert voce["esito"] == "errore" and voce["stato"] is None  # niente da ripensare a fine partita
    rec = client.post(f"/api/partite/{id_}/maestro?numero=1").json()
    assert rec["finito"] and rec["errori"][0]["consiglio"].endswith("gioca la terra Mountain")
    assert "maestro" not in inc.note_allenatore[0]  # la pagella resta com'era


def test_con_l_allenatore_il_consiglio_seguito_non_e_un_errore():
    p = posizione(mano=["Mountain"], campo=["Mountain", "Mountain"], fase=Fase.PRINCIPALE_2)
    id_, inc = _incontro(p, allenamento=True)
    r = client.post(f"/api/partite/{id_}/comando", json={"testo": "fine turno"}).json()
    client.post(f"/api/partite/{id_}/comando", json={"testo": r["allenatore"]["comandi"][0], "forza": True})
    assert [v["esito"] for v in main.diario[id_]] == ["ok"]
    assert client.post(f"/api/partite/{id_}/maestro?numero=1").json()["quanti_errori"] == 0


def test_annulla_toglie_la_mossa_dal_diario():
    p = posizione(mano=["Mountain"], campo=["Mountain", "Mountain"], fase=Fase.PRINCIPALE_2)
    id_, inc = _incontro(p)
    client.post(f"/api/partite/{id_}/comando", json={"testo": "fine turno"})
    assert len(main.diario[id_]) == 1
    client.post(f"/api/partite/{id_}/annulla")
    assert main.diario[id_] == []


def test_il_ripasso_si_fa_a_pezzi():
    """Ogni chiamata rivede almeno una mossa e si ferma dopo il tempo concesso: il server non resta bloccato."""
    voci = []
    for _ in range(3):
        p = posizione(mano=["Mountain"], campo=["Mountain", "Mountain"], fase=Fase.PRINCIPALE_2)
        voci.append(maestro.voce_da_rivedere(1, "fine turno", p, Counter()))
    assert maestro.rivedi(voci, TU, LEI, tempo=0) == 1
    rec = maestro.recensione(voci, 1, None, TU)
    assert (rec["fatte"], rec["totale"], rec["finito"], rec["detto"]) == (1, 3, False, "")
    assert maestro.rivedi(voci, TU, LEI) == 2
    assert maestro.recensione(voci, 1, LEI, TU)["finito"]


def test_una_posizione_rovinata_non_ferma_il_ripasso():
    voce = {"partita": 1, "testo": "passa", "turno": 1, "eventi": 0, "stato": b"rotto", "viste": Counter(),
            "esito": None, "dettagli": None}
    assert maestro.rivedi([voce], TU, LEI) == 1 and voce["esito"] == "ok"


def test_il_kata_giusto_per_ogni_errore():
    # letale mancato: non hai attaccato quando dovevi → «Conta i danni»
    p = posizione(campo=["Hill Giant", "Hill Giant"], vita_lei=6)
    azioni.passa_priorita(p, TU)
    azioni.passa_priorita(p, LEI)
    voce = maestro.voce_da_rivedere(1, "non attacco", p, Counter())
    maestro.rivedi([voce], TU, LEI)
    assert voce["esito"] == "errore" and voce["dettagli"]["kata"] == 22  # letale mancato: «Conta i danni»
    assert voce["dettagli"]["consiglio"].startswith("attacca con")


def test_il_detto_finale():
    errore = {"tipo": "errore", "turno": 3, "tua": "x", "consiglio": "y", "perche": [], "differenza": 0.3,
              "grave": True, "sicuro": False, "kata": 7, "titolo_kata": "La fabbrica che osserva", "detto": ""}
    voci = [{"partita": 1, "turno": 1, "esito": "ok", "dettagli": None},
            {"partita": 1, "turno": 3, "esito": "errore", "dettagli": errore}]
    vinta = maestro.recensione(voci, 1, TU, TU)
    assert vinta["risultato"] == "vinta" and vinta["detto"].startswith("Hai vinto, ma ho visto un errore")
    assert not vinta["parziale"] and vinta["lezione"]["titolo"] == "La fabbrica che osserva"
    persa = maestro.recensione(voci[:1], 1, LEI, TU)
    assert persa["risultato"] == "persa" and persa["quanti_errori"] == 0 and "perso lo stesso" in persa["detto"]


def test_il_maestro_racconta_una_sola_mossa_la_piu_importante():
    def errore(turno, differenza, sicuro=False):
        return {"tipo": "errore", "turno": turno, "tua": f"mossa {turno}", "consiglio": "y", "perche": [],
                "differenza": differenza, "grave": differenza >= 0.2, "sicuro": sicuro, "kata": 14,
                "titolo_kata": "Il ritmo", "detto": ""}
    voci = [{"partita": 1, "turno": t, "esito": "errore", "dettagli": e}
            for t, e in ((2, errore(2, 0.10)), (4, errore(4, 0.35)), (6, errore(6, 0.25)))]
    assert maestro.recensione(voci, 1, LEI, TU)["mossa"]["turno"] == 4  # la differenza più grande
    voci.append({"partita": 1, "turno": 8, "esito": "errore", "dettagli": errore(8, 0.05, sicuro=True)})
    assert maestro.recensione(voci, 1, LEI, TU)["mossa"]["turno"] == 8  # un errore sicuro viene prima
    voci.append({"partita": 1, "turno": 9, "esito": None, "dettagli": None})
    assert maestro.recensione(voci, 1, LEI, TU)["mossa"] is None  # a metà ripasso non si sbilancia
    assert maestro.recensione([{"partita": 1, "turno": 1, "esito": "ok", "dettagli": None}], 1, TU, TU)["mossa"] is None


def test_i_kata_del_maestro_sono_quelli_del_dojo():
    """Ogni errore rimanda a dojo.html#kata-N: titolo e detto devono essere quelli della pagina."""
    import html
    import re
    pagina = client.get("/dojo.html").text
    for n, (titolo, detto) in maestro.KATA.items():
        sezione = re.search(rf'<section class="kata" id="kata-{n}">(.*?)</section>', pagina, re.S)
        assert sezione, n
        testo = html.unescape(re.sub(r"<[^>]+>", "", sezione.group(1)))
        assert titolo in testo and detto in testo, (n, titolo)
    assert 'id="maestro"' in client.get("/index.html").text


def test_il_ripasso_in_parallelo_da_lo_stesso_giudizio(monkeypatch):
    """Le mosse si rivedono appena fatte in processi a parte: a fine partita il Maestro le ha già pronte."""
    monkeypatch.setattr(maestro, "_parallelo", True)
    p = posizione(campo=["Hill Giant", "Hill Giant"], vita_lei=6)
    azioni.passa_priorita(p, TU)
    azioni.passa_priorita(p, LEI)
    voce = maestro.voce_da_rivedere(1, "non attacco", p, Counter())
    maestro.avvia(voce, TU, LEI)
    assert voce["futuro"] is not None and voce["esito"] is None
    voce["futuro"].result(timeout=120)  # pronta mentre si gioca
    inizio = time.monotonic()
    assert maestro.rivedi([voce], TU, LEI) == 1
    assert time.monotonic() - inizio < 0.5  # a fine partita: solo raccolta
    assert voce["esito"] == "errore" and voce["dettagli"]["kata"] == 22 and voce["stato"] is None
    annullata = maestro.voce_da_rivedere(1, "non attacco", p, Counter())
    maestro.avvia(annullata, TU, LEI)
    maestro.dimentica(annullata)  # «Annulla mossa»: non serve più (se è già partita finisce e basta)
