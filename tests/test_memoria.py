"""Il gioco impara dalle partite giocate (app/memoria.py, Marco 2026-12-05)."""
from collections import Counter

from app import memoria
from app.ai.consigli import consiglia
from app.engine.stato import Carta


def _riga(carte_tu, contro_tu, vince_tu, carte_ai=("Juzám Djinn",), contro_ai="Controllo"):
    return {"giocatori": {
        "Tu": {"carte": {c: 1 for c in carte_tu}, "contro": contro_tu, "mazzo": "", "vince": vince_tu},
        "Avversaria": {"carte": {c: 1 for c in carte_ai}, "contro": contro_ai, "mazzo": "", "vince": not vince_tu}}}


def test_impara_quale_carta_fa_vincere(tmp_path):
    f = tmp_path / "memoria.jsonl"
    for i in range(8):  # con Serra Angel vince, senza perde
        memoria.registra(_riga(["Serra Angel", "Island"], "Aggro", True), f)
        memoria.registra(_riga(["Erhnam Djinn", "Island"], "Aggro", False), f)
    su, motivo = memoria.correzione("Serra Angel", "Aggro", f)
    giu, _ = memoria.correzione("Erhnam Djinn", "Aggro", f)
    assert su > 0.5 and "vince spesso" in motivo
    assert giu < -0.5
    assert memoria.correzione("Serra Angel", "Controllo", f) == (0.0, "")  # contro un altro tipo non sa niente
    assert memoria.correzione("Island", "Aggro", f)[0] == 0.0  # sempre in campo: né buona né cattiva


def test_poche_partite_nessuna_correzione(tmp_path):
    f = tmp_path / "memoria.jsonl"
    memoria.registra(_riga(["Serra Angel"], "Aggro", True), f)
    memoria.registra(_riga(["Serra Angel"], "Aggro", True), f)
    assert memoria.correzione("Serra Angel", "Aggro", f) == (0.0, "")


def test_chi_vince_sempre_non_fa_sembrare_buone_tutte_le_carte(tmp_path):
    f = tmp_path / "memoria.jsonl"
    for _ in range(10):
        memoria.registra(_riga(["Serra Angel", "Counterspell"], "Aggro", True), f)
    assert abs(memoria.correzione("Serra Angel", "Aggro", f)[0]) < 0.6


def test_il_consiglio_di_sideboard_usa_quello_che_ha_imparato(tmp_path, monkeypatch):
    f = tmp_path / "memoria.jsonl"
    monkeypatch.setattr(memoria, "FILE_MEMORIA", f)
    orso = Carta("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2)
    info = {"Grizzly Bears": orso, "Grizzly Bears 2": orso}
    viste = Counter({"Grizzly Bears": 8})
    angelo = Carta("Serra Angel", "Creature — Angel", "{3}{W}{W}", 4, 4, "Flying, vigilance")
    lupo = Carta("Gray Ogre", "Creature — Ogre", "{2}{R}", 2, 2)
    info.update({"Serra Angel": angelo, "Gray Ogre": lupo, "Plains": Carta("Plains", "Basic Land — Plains"),
                 "Mountain": Carta("Mountain", "Basic Land — Mountain")})
    mazzo = {"Gray Ogre": 4, "Plains": 10, "Mountain": 10}
    prima = consiglia({"Serra Angel": 4}, mazzo, viste, info)
    for _ in range(12):
        memoria.registra(_riga(["Serra Angel"], "Aggro", True), f)
        memoria.registra(_riga(["Gray Ogre"], "Aggro", False), f)
    dopo = consiglia({"Serra Angel": 4}, mazzo, viste, info)
    assert sum(dopo["entra"].values()) >= sum(prima["entra"].values())
    assert dopo["entra"].get("Serra Angel")
    assert "vostre partite" in dopo["motivi_entra"]["Serra Angel"] or "vostre partite" in str(dopo["motivi_esce"])


def test_una_partita_finita_finisce_nella_memoria(tmp_path, monkeypatch, partita):
    f = tmp_path / "memoria.jsonl"
    monkeypatch.setattr(memoria, "FILE_MEMORIA", f)
    partita.vincitore = "A"
    riga = memoria.riga_partita(partita)
    memoria.registra(riga, f)
    righe = memoria.leggi(f)
    assert len(righe) == 1 and righe[0]["giocatori"]["A"]["vince"] and not righe[0]["giocatori"]["B"]["vince"]


def test_l_avversaria_impara_dai_suoi_errori(tmp_path, monkeypatch, partita):
    """Lo stesso errore dell'esperta visto due volte diventa una lezione; la terza volta fa la mossa migliore."""
    from app.allenatore import Mossa
    f = tmp_path / "lezioni.jsonl"
    monkeypatch.setattr(memoria, "FILE_LEZIONI", f)
    bolt, orb = Carta("Lightning Bolt", "Instant", "{R}"), Carta("Chaos Orb", "Artifact", "{2}")
    esperta, meglio = Mossa("lancia", carta=bolt), Mossa("attiva", carta=orb)
    assert memoria.lezione_per(partita.fase.value, esperta) is None
    memoria.registra_lezione(partita, "A", esperta, meglio, 0.1)
    assert memoria.lezione_per(partita.fase.value, esperta) is None  # una volta sola non basta
    partita.turno += 1
    memoria.registra_lezione(partita, "A", esperta, meglio, 0.08)
    lezione = memoria.lezione_per(partita.fase.value, esperta)
    assert lezione and lezione["meglio"] == memoria.firma(meglio) and lezione["volte"] == 2


def test_la_stessa_posizione_rivista_due_volte_conta_una(tmp_path, monkeypatch, partita):
    from app.allenatore import Mossa
    f = tmp_path / "lezioni.jsonl"
    monkeypatch.setattr(memoria, "FILE_LEZIONI", f)
    esperta = Mossa("lancia", carta=Carta("Lightning Bolt", "Instant", "{R}"))
    meglio = Mossa("passa")
    memoria.registra_lezione(partita, "A", esperta, meglio, 0.1)
    memoria.registra_lezione(partita, "A", esperta, meglio, 0.1)
    assert memoria.lezione_per(partita.fase.value, esperta) is None


def test_gli_errori_dell_umano_vanno_al_dojo(tmp_path, monkeypatch):
    monkeypatch.setattr(memoria, "FILE_ERRORI", tmp_path / "errori.jsonl")
    monkeypatch.setattr(memoria, "FILE_LEZIONI", tmp_path / "lezioni.jsonl")
    for _ in range(3):
        memoria.registra_errore({"tipo": "errore", "kata": 4, "titolo_kata": "Chi è il beatdown", "tua": "attacca",
                                 "consiglio": "non attacco", "perche": ["muore il tuo Juzám"]})
    memoria.registra_errore({"tipo": "errore", "kata": 7, "titolo_kata": "Altro", "tua": "x", "consiglio": "y"})
    r = memoria.riepilogo_errori()
    assert r["errori"] == 4 and r["ricorrenti"][0]["kata"] == 4 and r["ricorrenti"][0]["volte"] == 3


def test_lezioni_spente_nelle_prove(partita):
    from app.ai import lezioni, ricerca
    with ricerca.spenta():
        assert lezioni.agisci_da_lezione(partita, "A") is False


def test_l_avversaria_usa_la_lezione_nella_partita_vera(tmp_path, monkeypatch):
    """Con la lezione «Bolt in faccia invece che sul Leone» vista due volte, l'avversaria la segue davvero."""
    from app import allenatore
    from app.ai import lezioni
    from app.engine.zone import Zona
    from tests.test_ai_migliorata import carta, cr, p_base
    monkeypatch.setattr(memoria, "FILE_LEZIONI", tmp_path / "lezioni.jsonl")
    p = p_base()
    ai, b = p.giocatore("AI"), p.giocatore("B")
    ai[Zona.CAMPO][:] = [carta("Mountain"), carta("Mountain")]
    ai[Zona.MANO][:] = [carta("Lightning Bolt"), cr("Orso", 2, 2)]
    b[Zona.CAMPO][:] = [cr("Leone", 2, 1)]
    esperta = allenatore.mossa_esperta(p, "AI")
    meglio = allenatore._leggi(p, "AI", f"gioca {ai[Zona.MANO][0].id} su avversaria")
    turno = p.turno
    for t in (1, 2):
        p.turno = turno + t
        memoria.registra_lezione(p, "AI", esperta, meglio, 0.1)
    p.turno = turno
    assert lezioni.agisci_da_lezione(p, "AI")
    assert p.pila and p.pila[-1].carta.nome == "Lightning Bolt" and p.pila[-1].bersagli == ["giocatore:B"]
