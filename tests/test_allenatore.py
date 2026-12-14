"""Allenatore (richiesta del 2026-10-26): in modalità allenamento guarda le mosse dell'umano prima di eseguirle e lo
ferma quando c'è di meglio («✋ Aspetta!»), spiegando perché; consigli da pro, «Cosa farebbe un pro?», guida al mazzo e
pagella. Non conosce le carte nascoste dell'avversaria e non tocca la partita vera finché l'umano non sceglie."""
import json
import pickle
import random
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

from app import allenatore, regia, sapere_da_pro
from app.ai import ricerca
from app.api import main
from app.engine import azioni, combattimento
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

BASE = {c["nome"]: c for c in json.loads(Path("app/cards/carte_base.json").read_text(encoding="utf-8"))}
TU, LEI = "Tu", "Avversaria"


def carta(nome):
    d = BASE[nome]
    return Carta(d["nome"], d["tipo"], d.get("costo", ""), d.get("forza"), d.get("costituzione"), d.get("testo", ""))


def posizione(mano=(), campo=(), campo_lei=(), mano_lei=("Island", "Island", "Island"), fase=Fase.PRINCIPALE_1,
              vita=20, vita_lei=20, attivo=TU):
    """Turno 5 di `attivo`, con le carte indicate (per nome). Il resto dei mazzi: terre base."""
    p = nuova_partita({TU: [carta("Mountain") for _ in range(30)], LEI: [carta("Island") for _ in range(30)]}, seed=7)
    p.turno, p.fase = 5, fase
    p.attivo = p.priorita = 0 if attivo == TU else 1
    io, lei = p.giocatore(TU), p.giocatore(LEI)
    io.vita, lei.vita = vita, vita_lei
    io[Zona.MANO][:] = [carta(n) for n in mano]
    lei[Zona.MANO][:] = [carta(n) for n in mano_lei]
    io[Zona.CAMPO][:] = [carta(n) for n in campo]
    lei[Zona.CAMPO][:] = [carta(n) for n in campo_lei]
    return p


def in_mano(p, nome, chi=TU):
    return next(c for c in p.giocatore(chi)[Zona.MANO] if c.nome == nome)


def in_campo(p, nome, chi=TU):
    return next(c for c in p.giocatore(chi)[Zona.CAMPO] if c.nome == nome)


def foto(p):
    """Tutto lo stato della partita (per controllare che l'allenatore non la tocchi)."""
    return pickle.dumps((p.giocatori, p.turno, p.fase, p.pila, p.priorita, p.combattimento, p.vincitore,
                         len(p.registro.eventi)))


# --- leggere le mosse ---------------------------------------------------------------------------------------------

def test_la_tua_mossa_si_legge_dal_motore_senza_toccare_la_partita():
    p = posizione(mano=["Lightning Bolt", "Mountain"], campo=["Mountain"], campo_lei=["Serra Angel"])
    prima = foto(p)
    bolt, angelo = in_mano(p, "Lightning Bolt"), in_campo(p, "Serra Angel", LEI)
    m = allenatore.tua_mossa(p, TU, f"gioca {bolt.id} su {angelo.id}")
    assert (m.tipo, m.carta.nome, m.nomi_bersagli) == ("lancia", "Lightning Bolt", ["Serra Angel"])
    assert allenatore.tua_mossa(p, TU, f"gioca {in_mano(p, 'Mountain').id}").tipo == "terra"
    assert allenatore.tua_mossa(p, TU, "passa").tipo == "passa"
    assert allenatore.tua_mossa(p, TU, "gioca Shivan Dragon") is None  # non ce l'hai: niente mossa
    assert foto(p) == prima
    assert azioni.lancia.__module__ == "app.engine.azioni"  # le funzioni spiate tornano quelle vere


def test_la_spia_guarda_solo_la_sua_partita():
    """Le prove della ricerca giocano su altre copie: le loro mosse non sono la mossa dell'esperta."""
    p = posizione(mano=["Mountain"], campo=["Mountain"])
    prova = pickle.loads(pickle.dumps(p))
    with allenatore._spia(p, TU) as reg:
        azioni.passa_priorita(prova, TU)  # come farebbe una prova della ricerca, prima della decisione vera
        azioni.gioca_terra(p, TU, in_mano(p, "Mountain"))
    assert reg.mossa.tipo == "terra"


def test_mossa_illegale_non_resta_registrata():
    p = posizione(mano=["Serra Angel"], campo=["Mountain"])  # 1 mana per un costo da 5
    assert allenatore.tua_mossa(p, TU, f"gioca {in_mano(p, 'Serra Angel').id}") is None


def test_il_comando_del_consiglio_rifa_la_stessa_mossa():
    """«Fai come dico io» manda il comando della mossa: rieseguito, deve dare la stessa mossa (bersagli, X, abilità)."""
    p = posizione(mano=["Fireball", "Lightning Bolt"], campo=["Mountain"] * 4 + ["Mishra's Factory"],
                  campo_lei=["Serra Angel"])
    fireball, bolt = in_mano(p, "Fireball"), in_mano(p, "Lightning Bolt")
    for testo in (f"gioca {fireball.id} x=3 su avversaria", f"gioca {bolt.id} su {in_campo(p, 'Serra Angel', LEI).id}",
                  f"gioca {bolt.id} su me", f"attiva {in_campo(p, 'Mishra' + chr(39) + 's Factory').id} 1"):
        m = allenatore.tua_mossa(p, TU, testo)
        assert m is not None, testo
        assert allenatore.tua_mossa(p, TU, m.comando()).chiave == m.chiave, testo


def test_comandi_di_attacco_e_blocco():
    p = posizione(campo=["Hill Giant", "Grizzly Bears"], campo_lei=["Wall of Stone"])
    azioni.passa_priorita(p, TU)
    azioni.passa_priorita(p, LEI)
    assert combattimento.deve_dichiarare_attaccanti(p, TU)
    m = allenatore.tua_mossa(p, TU, "attacca con tutto")
    assert m.tipo == "attacca" and sorted(c.nome for c in m.carte) == ["Grizzly Bears", "Hill Giant"]
    assert allenatore.tua_mossa(p, TU, m.comando()).chiave == m.chiave
    assert allenatore.tua_mossa(p, TU, "non attacco").comando() == "non attacco"


# --- quando ti ferma (errori sicuri) ------------------------------------------------------------------------------

def test_terra_dimenticata_a_fine_turno():
    p = posizione(mano=["Mountain"], campo=["Mountain", "Mountain"], fase=Fase.PRINCIPALE_2)
    prima = foto(p)
    v = allenatore.esamina(p, TU, LEI, "fine turno")
    assert v.ferma and v.consiglio.endswith("gioca la terra Mountain")
    assert v.perche[0].startswith("Hai dimenticato la terra!")
    assert v.comandi == [f"gioca {in_mano(p, 'Mountain').id}"]
    assert foto(p) == prima


def test_terra_gia_giocata_niente_da_dire():
    p = posizione(mano=["Mountain"], campo=["Mountain", "Mountain"], fase=Fase.PRINCIPALE_2)
    p.giocatore(TU).terre_giocate_nel_turno = 1
    v = allenatore.esamina(p, TU, LEI, "fine turno")
    assert v is None or not v.ferma


def test_bolt_sulla_tua_creatura():
    p = posizione(mano=["Lightning Bolt"], campo=["Mountain", "Grizzly Bears"], campo_lei=["Island"])
    orso = in_campo(p, "Grizzly Bears")
    v = allenatore.esamina(p, TU, LEI, f"gioca {in_mano(p, 'Lightning Bolt').id} su {orso.id}")
    assert v.ferma and v.perche[0] == "Occhio al bersaglio: Grizzly Bears è tua!"
    v = allenatore.esamina(p, TU, LEI, f"gioca {in_mano(p, 'Lightning Bolt').id} su me")
    assert v.ferma and "stai mirando a te stesso" in v.perche[0]


def test_bolt_sulla_sua_creatura_va_bene():
    p = posizione(mano=["Lightning Bolt"], campo=["Mountain"], campo_lei=["Hypnotic Specter"])
    specter = in_campo(p, "Hypnotic Specter", LEI)
    v = allenatore.esamina(p, TU, LEI, f"gioca {in_mano(p, 'Lightning Bolt').id} su {specter.id}")
    assert v is not None and not v.ferma


def test_letale_mancato():
    p = posizione(campo=["Hill Giant", "Hill Giant"], vita_lei=6)
    azioni.passa_priorita(p, TU)
    azioni.passa_priorita(p, LEI)
    v = allenatore.esamina(p, TU, LEI, "non attacco")
    assert v.ferma and v.perche[0].startswith("Hai il letale!")
    assert v.comandi[0].startswith("attacca con")


def test_blocco_che_ti_salva_la_vita():
    p = posizione(campo=["Wall of Stone"], campo_lei=["Hill Giant"], vita=3, attivo=LEI)
    azioni.passa_priorita(p, LEI)
    azioni.passa_priorita(p, TU)
    combattimento.dichiara_attaccanti(p, LEI, [in_campo(p, "Hill Giant", LEI)])
    while not combattimento.deve_dichiarare_bloccanti(p, TU):
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    v = allenatore.esamina(p, TU, LEI, "nessun blocco")
    assert v.ferma and v.perche[0].startswith("Così muori")
    assert v.comandi[0].startswith("blocca ")


def test_mossa_uguale_a_quella_dell_esperta_non_si_ferma():
    p = posizione(mano=["Mountain"], campo=["Mountain"])
    v = allenatore.esamina(p, TU, LEI, f"gioca {in_mano(p, 'Mountain').id}")
    assert v is not None and not v.ferma and v.stima_tua is None  # stessa mossa: nessun confronto


def test_comandi_che_non_si_controllano():
    p = posizione(mano=["Mountain"], campo=["Mountain"])
    for testo in ("mano", "stato", f"tappa {in_campo(p, 'Mountain').id}", "giudice che cos'è il banding"):
        assert allenatore.esamina(p, TU, LEI, testo) is None


# --- non bara ---------------------------------------------------------------------------------------------------

def test_non_dipende_dalle_carte_nascoste():
    """Stessa posizione vista da te, ma la mano dell'avversaria e l'ordine dei grimori sono diversi: stesso giudizio."""
    originale = posizione(mano=["Mountain", "Lightning Bolt"], campo=["Mountain", "Grizzly Bears"],
                          campo_lei=["Island", "Island"], mano_lei=["Counterspell", "Island", "Island"],
                          fase=Fase.PRINCIPALE_2)

    def fatta(mischia):
        p = pickle.loads(pickle.dumps(originale))  # stesse carte (stessi id), stesso registro
        if mischia:
            lei, io = p.giocatore(LEI), p.giocatore(TU)
            lei[Zona.MANO][0], lei[Zona.GRIMORIO][5] = lei[Zona.GRIMORIO][5], lei[Zona.MANO][0]
            random.Random(3).shuffle(lei[Zona.GRIMORIO])
            random.Random(4).shuffle(io[Zona.GRIMORIO])
        return p
    for testo in ("fine turno", "passa"):
        a, b = fatta(False), fatta(True)
        assert sorted(c.nome for c in a.giocatore(LEI)[Zona.MANO]) != sorted(c.nome for c in b.giocatore(LEI)[Zona.MANO])
        va, vb = allenatore.esamina(a, TU, LEI, testo), allenatore.esamina(b, TU, LEI, testo)
        assert (va and va.vista()) == (vb and vb.vista()), testo
    assert allenatore.consiglio_ora(fatta(False), TU, LEI) == allenatore.consiglio_ora(fatta(True), TU, LEI)


# --- spiegazioni e malizia ----------------------------------------------------------------------------------------

def test_trucco_attacca_prima_di_lanciare():
    p = posizione(mano=["Hill Giant"], campo=["Mountain"] * 4 + ["Grizzly Bears"])
    v = allenatore.esamina(p, TU, LEI, f"gioca {in_mano(p, 'Hill Giant').id}")
    assert any(t.startswith("Da pro: prima attacca") for t in v.trucchi)


def test_trucco_bolt_in_faccia_alla_fine_del_suo_turno():
    p = posizione(mano=["Lightning Bolt"], campo=["Mountain"])
    v = allenatore.esamina(p, TU, LEI, f"gioca {in_mano(p, 'Lightning Bolt').id} su avversaria")
    assert any("alla fine del turno di lei" in t for t in v.trucchi + v.perche)


def test_mana_aperto_dell_avversaria_anche_senza_priorita():
    p = posizione(campo_lei=["Island", "Island", "Mountain"])
    in_campo(p, "Mountain", LEI).tappata = True
    aperto = allenatore._mana_aperto(p, LEI)
    assert aperto["U"] == 2 and aperto["R"] == 0 and aperto["totale"] == 2


def test_attenzione_alle_carte_gia_viste():
    p = posizione(campo_lei=["Island", "Island"])
    attenzioni = allenatore._attenzioni(p, TU, Counter({"Counterspell": 1, "Wrath of God": 1}))
    assert any("contromagie" in a for a in attenzioni) and any("Wrath of God" in a for a in attenzioni)
    assert allenatore._attenzioni(p, TU, Counter()) == []  # niente visto: niente sospetti


def test_confronto_statistico():
    sicuro = [[0.4, 0.6]] * 10
    assert allenatore._confronto(sicuro)[2] == float("inf")
    fortuna = [[1.0, 0.0], [0.0, 1.0], [0.0, 1.0], [1.0, 1.0]]  # media +0,25 ma tutto caso
    tua, mia, t = allenatore._confronto(fortuna)
    assert mia - tua == 0.25 and t < allenatore.T_MINIMO
    assert allenatore._confronto([[0.5, 0.5]] * 5)[2] == 0.0


def test_pagella():
    note = [{"tipo": "fermata", "partita": 1, "turno": 3, "tua": "a", "consiglio": "b", "esito": "seguito"},
            {"tipo": "fermata", "partita": 1, "turno": 5, "tua": "c", "consiglio": "d", "esito": "ignorato",
             "differenza": 0.3, "perche": ["perché sì"]},
            {"tipo": "lode", "partita": 2, "turno": 2}]
    p1 = allenatore.pagella(note, 1)
    assert (p1["fermate"], p1["seguiti"], p1["ignorati"], p1["lodi"]) == (2, 1, 1, 0)
    assert p1["da_rivedere"][0]["turno"] == 5
    assert allenatore.pagella(note)["lodi"] == 1
    assert "come avrei giocato io" in allenatore.pagella([], 1)["giudizio"]


def test_guida_del_mazzo():
    info = {n: carta(n) for n in BASE}
    aggro = {"Savannah Lions": 4, "Kird Ape": 4, "Grizzly Bears": 4, "Lightning Bolt": 4, "Mountain": 10, "Plains": 6}
    controllo = {"Counterspell": 4, "Mana Drain": 1, "Swords to Plowshares": 4, "Wrath of God": 1, "Island": 12,
                 "Plains": 8, "Serra Angel": 2}
    g = sapere_da_pro.guida_mazzo(aggro, info)
    assert g["tipo"] == "Aggro" and g["numeri"]["creature"] == 12
    assert any(c["nome"] == "Lightning Bolt" for c in g["carte"])
    assert sapere_da_pro.guida_mazzo(controllo, info)["tipo"] == "Controllo"
    assert "16 terre" in g["mulligan"]


def test_i_consigli_sulle_carte_parlano_di_carte_vere():
    """I nomi del sapere da pro esistono tra le carte di prova o sono carte Old School note al motore dei mazzi."""
    for nome in ("Ancestral Recall", "Lightning Bolt", "Swords to Plowshares", "Mishra's Factory", "Time Walk"):
        assert nome in sapere_da_pro.CONSIGLI_CARTE and nome in BASE


# --- dal tavolo (API) ----------------------------------------------------------------------------------------------

client = TestClient(main.app)


def _incontro_in_posizione(p, allenamento=True):
    r = client.post("/api/partite", json={"allenamento": allenamento}).json()
    inc = main.partite[r["id"]]
    p.scelte_manuali = {TU}
    inc.partita = p
    return r["id"], inc


def test_api_ferma_la_mossa_e_non_la_esegue():
    p = posizione(mano=["Mountain"], campo=["Mountain", "Mountain"], fase=Fase.PRINCIPALE_2)
    id_, inc = _incontro_in_posizione(p)
    eventi = len(p.registro.eventi)
    r = client.post(f"/api/partite/{id_}/comando", json={"testo": "fine turno"}).json()
    assert r["allenatore"]["ferma"] and r["messaggio"] == ""
    assert len(inc.partita.registro.eventi) == eventi and inc.partita.turno == 5  # la mossa non è partita
    assert r["partita"]["incontro"]["annullabili"] == 0
    # «Fai come dico io»: il primo comando del consiglio, senza controllo
    r = client.post(f"/api/partite/{id_}/comando", json={"testo": r["allenatore"]["comandi"][0], "forza": True}).json()
    assert "Hai giocato Mountain" in r["messaggio"]
    pagella = client.get(f"/api/partite/{id_}/allenatore/pagella").json()["partita"]
    assert (pagella["fermate"], pagella["seguiti"], pagella["ignorati"]) == (1, 1, 0)


def test_api_gioco_la_mia():
    p = posizione(mano=["Mountain"], campo=["Mountain", "Mountain"], fase=Fase.PRINCIPALE_2)
    id_, inc = _incontro_in_posizione(p)
    assert client.post(f"/api/partite/{id_}/comando", json={"testo": "fine turno"}).json()["allenatore"]["ferma"]
    r = client.post(f"/api/partite/{id_}/comando", json={"testo": "fine turno", "forza": True}).json()
    assert r["messaggio"].startswith("Turno passato") and inc.partita.turno > 5
    pagella = client.get(f"/api/partite/{id_}/allenatore/pagella").json()["partita"]
    assert (pagella["ignorati"], pagella["da_rivedere"][0]["tua"]) == (1, "finire il turno senza fare altro")


def test_api_allenatore_spento_non_controlla_niente():
    p = posizione(mano=["Mountain"], campo=["Mountain", "Mountain"], fase=Fase.PRINCIPALE_2)
    id_, inc = _incontro_in_posizione(p, allenamento=False)
    r = client.post(f"/api/partite/{id_}/comando", json={"testo": "fine turno"}).json()
    assert r["allenatore"] is None and r["messaggio"].startswith("Turno passato")


def test_api_interruttore_consiglio_e_guida():
    p = posizione(mano=["Mountain"], campo=["Mountain"])
    id_, inc = _incontro_in_posizione(p, allenamento=False)
    r = client.post(f"/api/partite/{id_}/allenatore", json={"attivo": True}).json()
    assert r["incontro"]["allenamento"] and inc.allenamento
    c = client.get(f"/api/partite/{id_}/allenatore/consiglio").json()
    assert c["consiglio"] == "gioca la terra Mountain" and c["comandi"] == [f"gioca {in_mano(p, 'Mountain').id}"]
    g = client.get(f"/api/partite/{id_}/allenatore/mazzo").json()
    assert g["tipo"] in ("Aggro", "Controllo", "Midrange") and g["mulligan"]


def test_incontri_salvati_prima_dell_allenatore():
    """Un incontro salvato con la versione precedente (senza i campi dell'allenatore) si legge lo stesso."""
    inc = main.partite[client.post("/api/partite").json()["id"]]
    for campo in ("allenamento", "fermata", "_note_allenatore"):
        inc.__dict__.pop(campo, None)
    vecchio = pickle.loads(pickle.dumps(inc))
    assert vecchio.allenamento is False and vecchio.fermata is None and vecchio.note_allenatore == []


# --- da campione (richiesta del 2026-10-26: «un coach come un campione del mondo») ------------------------------

def test_lettura_della_mano_dopo_una_terra_saltata():
    """Nel suo turno lei non gioca terre: le carte che aveva allora non sono terre. Se ne gioca una, nessuna lettura."""
    def dopo_il_suo_turno(mano_lei):
        p = posizione(campo=["Mountain"], mano_lei=mano_lei, fase=Fase.FINALE)
        p.giocatore(LEI)[Zona.GRIMORIO][:] = [carta("Giant Growth") for _ in range(10)]  # pesca solo non-terre
        regia.esegui_comando(p, TU, LEI, "fine turno")  # turno 6 di lei, poi di nuovo tu
        assert p.giocatore_attivo.nome == TU and p.turno == 7
        return p
    p = dopo_il_suo_turno(["Counterspell", "Giant Growth"])
    lettura = allenatore.lettura_mano(p, TU)
    assert lettura == {"turno": 6, "pescate": 0, "senza_terre": len(p.giocatore(LEI)[Zona.MANO])}
    assert any("Al turno 6 non ha giocato terre" in r for r in allenatore.lettura_partita(p, TU, Counter()))
    azioni.pesca(p, LEI, 2)  # carte pescate dopo (per esempio con Ancestral Recall): quelle possono essere terre
    assert allenatore.lettura_mano(p, TU) == {"turno": 6, "pescate": 2, "senza_terre": len(p.giocatore(LEI)[Zona.MANO]) - 2}
    assert allenatore.lettura_mano(dopo_il_suo_turno(["Island", "Counterspell"]), TU) == {}


def test_le_prove_immaginano_mani_senza_terre():
    p = posizione(mano_lei=["Island", "Island", "Island", "Island"])
    p.giocatore(LEI)[Zona.GRIMORIO][:5] = [carta("Counterspell") for _ in range(5)]
    dati = ricerca._copia(p)
    for seme in range(20):
        mano = ricerca._immagina(dati, TU, random.Random(seme), senza_terre=4).giocatore(LEI)[Zona.MANO]
        assert len(mano) == 4 and not any(c.is_terra for c in mano)
        parziale = ricerca._immagina(dati, TU, random.Random(seme), senza_terre=2).giocatore(LEI)[Zona.MANO]
        assert not any(c.is_terra for c in parziale[:2])


def _bolt_letale(monkeypatch):
    """Lei ha 3 vite, tu hai Lightning Bolt alla fine del suo turno; l'esperta (finta) lo tirerebbe sul suo orso."""
    p = posizione(mano=["Lightning Bolt"], campo=["Mountain"], campo_lei=["Grizzly Bears"], vita_lei=3, attivo=LEI,
                  fase=Fase.FINALE)
    p.priorita = 0
    sull_orso = f"gioca {in_mano(p, 'Lightning Bolt').id} su {in_campo(p, 'Grizzly Bears', LEI).id}"
    monkeypatch.setattr(allenatore, "mossa_esperta", lambda partita, umano: allenatore.tua_mossa(partita, umano, sull_orso))
    return p


def test_il_campione_trova_la_mossa_che_l_esperta_non_vede(monkeypatch):
    """Provando tutte le mosse l'allenatore trova il Bolt letale in faccia, che l'esperta (finta) non vede."""
    p = _bolt_letale(monkeypatch)
    bolt = in_mano(p, "Lightning Bolt")
    v = allenatore.esamina(p, TU, LEI, f"gioca {bolt.id} su {in_campo(p, 'Grizzly Bears', LEI).id}")
    assert v.ferma and v.comandi == [f"gioca {bolt.id} su avversaria"] and any("campione" in x for x in v.perche)
    c = allenatore.consiglio_ora(p, TU, LEI)
    assert c["consiglio"] == "lancia Lightning Bolt su l'avversaria" and c["comandi"] == v.comandi
    assert any("campione" in x for x in c["perche"])
    v = allenatore.esamina(p, TU, LEI, f"gioca {bolt.id} su avversaria")
    assert not v.ferma and v.lode.startswith("Mossa da campione!")


def test_l_analisi_di_una_posizione_si_ricorda(monkeypatch):
    """«Ci ripenso» o «Cosa farebbe un pro?» nella stessa posizione non rifanno le prove già fatte."""
    p = _bolt_letale(monkeypatch)
    allenatore.consiglio_ora(p, TU, LEI)

    def vietato(*args, **kwargs):
        raise AssertionError("prove rifatte")
    monkeypatch.setattr(ricerca, "valori", vietato)
    assert allenatore.esamina(p, TU, LEI, f"gioca {in_mano(p, 'Lightning Bolt').id} su avversaria").lode
    assert allenatore.consiglio_ora(p, TU, LEI)["consiglio"].startswith("lancia Lightning Bolt")


def test_mosse_candidate():
    p = posizione(mano=["Mountain", "Lightning Bolt", "Hill Giant", "Mind Twist"], campo=["Swamp"] * 6 + ["Mountain"],
                  campo_lei=["Grizzly Bears", "Serra Angel"])
    io = p.giocatore(TU)
    comandi = allenatore._candidate(p, TU)
    bolt = in_mano(p, "Lightning Bolt")
    assert f"gioca {in_mano(p, 'Mountain').id}" in comandi and comandi[-1] == "fine turno"
    # Bolt: sulle cose di lei (la creatura più forte per prima), non sulle tue
    su_bolt = [c for c in comandi if c.startswith(f"gioca {bolt.id}")]
    assert su_bolt == [f"gioca {bolt.id} su {in_campo(p, 'Serra Angel', LEI).id}",
                       f"gioca {bolt.id} su {in_campo(p, 'Grizzly Bears', LEI).id}", f"gioca {bolt.id} su avversaria"]
    # Mind Twist: X non oltre le carte che ha in mano (3), anche con 7 mana
    assert f"gioca {in_mano(p, 'Mind Twist').id} x=3 su avversaria" in comandi
    assert not any("su me" in c for c in comandi) and len(io[Zona.MANO]) == 4


def test_lettura_della_partita_chi_attacca_e_chi_difende():
    p = posizione(campo=["Hill Giant", "Hill Giant"], vita_lei=12)
    assert allenatore.lettura_partita(p, TU, Counter())[0].startswith("Sei tu l'aggressore: con quello che hai in campo "
                                                                      "la uccidi in 2 turni")
    p = posizione(campo=["Grizzly Bears"], campo_lei=["Shivan Dragon"], vita=10)
    assert allenatore.lettura_partita(p, TU, Counter())[0].startswith("Sei tu a doverti difendere: lei ti uccide in 2 "
                                                                      "turni.")
    p = posizione(campo=["Grizzly Bears"])  # un 2/2 contro 20 vite: 10 turni non sono pressione
    assert allenatore.lettura_partita(p, TU, Counter())[0].startswith("Nessuno dei due ha pressione")


def test_il_conto_delle_sue_carte():
    p = posizione()
    p.giocatore(LEI)[Zona.CIMITERO][:] = [carta("Balance"), carta("Lightning Bolt"), carta("Lightning Bolt")]
    lettura = allenatore.lettura_partita(p, TU, Counter({"Wrath of God": 1, "Balance": 1, "Grizzly Bears": 2}))
    assert "Ha già usato Balance, che è ristretta: un'altra copia non ce l'ha." in lettura
    assert "Ha già usato 2 Lightning Bolt: al massimo ne ha ancora 2." in lettura
    assert any(r.startswith("Nelle partite prima ha mostrato Wrath of God:") for r in lettura)
    assert not any("Grizzly Bears" in r for r in lettura)


def test_api_consiglio_con_lettura():
    p = posizione(mano=["Mountain"], campo=["Mountain", "Hill Giant", "Hill Giant"])
    id_, inc = _incontro_in_posizione(p)
    c = client.get(f"/api/partite/{id_}/allenatore/consiglio").json()
    assert c["lettura"] and c["lettura"][0].startswith("Sei tu l'aggressore")


def test_gli_errori_sicuri_vengono_prima_delle_prove(monkeypatch):
    """Anche se le prove (rumorose, o con un giudizio storto) preferissero la tua mossa, la terra dimenticata ti ferma."""
    monkeypatch.setattr(allenatore, "_migliore", lambda a, umano, tua=None: tua)  # le prove darebbero ragione a te
    p = posizione(mano=["Mountain"], campo=["Mountain", "Mountain"], fase=Fase.PRINCIPALE_2)
    v = allenatore.esamina(p, TU, LEI, "fine turno")
    assert v.ferma and v.perche[0].startswith("Hai dimenticato la terra!") and not v.lode


def test_per_l_allenatore_una_terra_in_mano_vale_meno_che_in_campo():
    p = posizione(mano=["Mountain"], campo=["Mountain"])
    in_mano_ = ricerca.valuta(p, TU, allenatore.PESO_TERRA_IN_MANO)
    azioni.gioca_terra(p, TU, in_mano(p, "Mountain"))
    assert ricerca.valuta(p, TU, allenatore.PESO_TERRA_IN_MANO) > in_mano_


def test_tutte_le_mosse_si_giudicano_allo_stesso_turno(monkeypatch):
    """«Fine turno» fa scorrere anche il turno di lei: con l'orizzonte fisso non per questo si guarda un turno più avanti."""
    p = posizione(mano=["Mountain"], campo=["Mountain"], fase=Fase.PRINCIPALE_2)
    monkeypatch.setattr(ricerca, "valuta", lambda q, nome, peso=1.0: q.turno)

    def applica(q, comando):
        regia.esegui_comando(q, TU, LEI, comando)
    righe = ricerca.valori(p, TU, [f"gioca {in_mano(p, 'Mountain').id}", "fine turno"], applica, prove=2,
                           orizzonte_fisso=True)
    assert all(a == b == 5 + ricerca.TURNI_AVANTI for a, b in righe)
