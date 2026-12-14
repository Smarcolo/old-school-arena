"""Mirror Universe dal tavolo: la regia faceva scorrere da sola il tuo mantenimento, quindi un'abilità «Activate only
during your upkeep» non trovava mai il momento per essere attivata. Ora la regia si ferma nel TUO mantenimento solo se
hai un'abilità del genere attivabile adesso."""
from app.api.main import vista
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona
from app.regia import deve_fermarsi, esegui_comando, suggerimento

MU_TESTO = ("{T}, Sacrifice Mirror Universe: Exchange life totals with target opponent. "
            "Activate only during your upkeep.")


def mirror_universe():
    c = Carta("Mirror Universe", "Artifact", "{6}", None, None, MU_TESTO)
    c.entrata_nel_turno = 0
    return c


def partita(mia_mu=True, sua_mu=False, vite=(3, 18)):
    """Tua fase principale 1 del turno 1; l'avversaria ha solo terre (niente da lanciare)."""
    p = nuova_partita({"Tu": [Carta("Forest", "Basic Land — Forest") for _ in range(30)],
                       "AI": [Carta("Mountain", "Basic Land — Mountain") for _ in range(30)]}, seed=3)
    p.mulligan = {}
    p.giocatore("AI")[Zona.MANO].clear()
    if mia_mu:
        p.giocatore("Tu")[Zona.CAMPO].append(mirror_universe())
    if sua_mu:
        p.giocatore("AI")[Zona.CAMPO].append(mirror_universe())
    p.giocatore("Tu").vita, p.giocatore("AI").vita = vite
    return p


def nel_mio_mantenimento(p):
    esegui_comando(p, "Tu", "AI", "fine turno")


def test_la_regia_si_ferma_nel_tuo_mantenimento_con_mirror_universe():
    p = partita()
    nel_mio_mantenimento(p)
    assert (p.giocatore_attivo.nome, p.fase, p.turno) == ("Tu", Fase.MANTENIMENTO, 3)
    assert p.giocatore_con_priorita.nome == "Tu"
    assert "Mirror Universe" in suggerimento(p, "Tu")


def test_dal_tavolo_la_carta_risulta_attivabile_sull_avversaria():
    p = partita()
    assert not [a for c in vista(p)["giocatori"][0]["campo"] for a in c["attivabili"] if a["ora"]]  # principale 1
    nel_mio_mantenimento(p)
    (mu,) = [c for c in vista(p)["giocatori"][0]["campo"] if c["nome"] == "Mirror Universe"]
    (ab,) = mu["attivabili"]
    assert ab["ora"] and ab["bersaglio"] == "avversario"  # il tavolo manda «attiva ... su avversaria» (app.js)


def test_attivi_mirror_universe_e_scambi_le_vite():
    p = partita()
    nel_mio_mantenimento(p)
    esegui_comando(p, "Tu", "AI", "attiva mirror universe su avversaria")
    assert (p.giocatore("Tu").vita, p.giocatore("AI").vita) == (18, 3)
    assert [c.nome for c in p.giocatore("Tu")[Zona.CIMITERO]] == ["Mirror Universe"]
    assert p.fase == Fase.PRINCIPALE_1  # risolta, il mantenimento scorre: niente altro da attivare lì


def test_se_passi_nel_mantenimento_la_carta_resta_e_le_vite_no():
    p = partita()
    nel_mio_mantenimento(p)
    esegui_comando(p, "Tu", "AI", "passa")
    assert p.fase == Fase.PRINCIPALE_1 and p.turno == 3
    assert (p.giocatore("Tu").vita, p.giocatore("AI").vita) == (3, 18)
    assert any(c.nome == "Mirror Universe" for c in p.giocatore("Tu")[Zona.CAMPO])


def test_fuori_dal_mantenimento_resta_vietata():
    p = partita()
    messaggio = esegui_comando(p, "Tu", "AI", "attiva mirror universe su avversaria")
    assert "mantenimento" in messaggio
    assert (p.giocatore("Tu").vita, p.giocatore("AI").vita) == (3, 18)


def test_senza_mirror_universe_il_mantenimento_scorre_come_prima():
    p = partita(mia_mu=False)
    nel_mio_mantenimento(p)
    assert (p.giocatore_attivo.nome, p.fase, p.turno) == ("Tu", Fase.PRINCIPALE_1, 3)


def test_mirror_universe_tappata_non_ferma_il_mantenimento():
    p = partita()
    nel_mio_mantenimento(p)
    assert deve_fermarsi(p, "Tu")
    p.giocatore("Tu")[Zona.CAMPO][-1].tappata = True  # es. tappata da un effetto: l'abilità ha {T} nel costo
    assert not deve_fermarsi(p, "Tu") and suggerimento(p, "Tu") == ""


def test_nel_mantenimento_dell_avversaria_non_ti_fermi():
    p = partita(vite=(18, 3))  # all'avversaria converrebbe, ma tu non vuoi fermarti nel suo turno
    esegui_comando(p, "Tu", "AI", "fine turno")
    assert p.turno == 3 and p.giocatore_attivo.nome == "Tu"  # il turno 2 (dell'AI) è passato tutto


def test_l_avversaria_usa_la_sua_mirror_universe_nel_suo_mantenimento():
    p = partita(mia_mu=False, sua_mu=True, vite=(18, 3))
    messaggio = esegui_comando(p, "Tu", "AI", "fine turno")
    assert "Mirror Universe" in messaggio and p.fase == Fase.MANTENIMENTO  # puoi rispondere prima che si risolva
    esegui_comando(p, "Tu", "AI", "passa")
    assert (p.giocatore("Tu").vita, p.giocatore("AI").vita) == (3, 18)
    assert [c.nome for c in p.giocatore("AI")[Zona.CIMITERO]] == ["Mirror Universe"]
