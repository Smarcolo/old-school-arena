"""Fase di stap: il giocatore attivo stappa i suoi permanenti e nessuno riceve la priorità, quindi in quella fase non si
lanciano magie né si attivano abilità; si passa subito al mantenimento (prima il motore si fermava nello stap e
l'avversaria ci faceva saltare Nevinyrral's Disk). Vale anche per i turni extra di Time Walk."""
from app.api.main import UMANO
from app.engine import azioni
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona
from app.regia import esegui_comando

AI = "Avversaria"


def terra(n):
    c = Carta(n, f"Basic Land — {n}")
    c.entrata_nel_turno = 0
    return c


def tavolo():
    p = nuova_partita({UMANO: [terra("Island") for _ in range(30)], AI: [terra("Mountain") for _ in range(30)]}, seed=4)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.FINALE, 1, 1
    return p, p.giocatore(UMANO), p.giocatore(AI)


def fasi_del_registro(p, turno):
    return [e.descrizione for e in p.registro.eventi if e.turno == turno]


def test_dal_turno_nuovo_si_arriva_al_mantenimento_senza_priorita_nello_stap():
    p, io, _ = tavolo()
    mia = terra("Island")
    mia.tappata = True
    io[Zona.CAMPO].append(mia)
    azioni.passa_fase(p)  # fine del turno dell'avversaria
    assert p.turno == 4 and p.giocatore_attivo.nome == UMANO
    assert p.fase == Fase.MANTENIMENTO and not mia.tappata
    righe = fasi_del_registro(p, 4)
    assert righe.index("Tu stappa i suoi permanenti") < righe.index("Fase: mantenimento")


def test_nessuno_ha_la_priorita_nello_stap():
    """Dal giocatore attivo nessuna «passa» in stap: si arriva già al mantenimento, sia per te sia per l'avversaria."""
    for attivo_prima in (0, 1):
        p, _, _ = tavolo()
        p.attivo = p.priorita = attivo_prima
        azioni.passa_fase(p)
        assert p.fase == Fase.MANTENIMENTO
        assert not any(e.fase == "stap" and e.tipo in ("lancia", "attiva") for e in p.registro.eventi)


def test_turno_extra_di_time_walk_salta_lo_stap_come_gli_altri():
    p, _, _ = tavolo()
    p.attivo = p.priorita = 0
    p.turni_extra.append(UMANO)
    azioni.passa_fase(p)
    assert p.giocatore_attivo.nome == UMANO and p.fase == Fase.MANTENIMENTO and p.turno == 4


def test_dal_tavolo_fine_turno_non_si_ferma_mai_nello_stap():
    p, io, lei = tavolo()
    p.attivo, p.priorita, p.fase = 0, 0, Fase.PRINCIPALE_1
    bolt = Carta("Lightning Bolt", "Instant", "{R}", None, None, "Lightning Bolt deals 3 damage to any target.")
    io[Zona.MANO].append(bolt)
    io[Zona.CAMPO].append(terra("Mountain"))  # avresti un istantaneo da usare: prima la regia ti fermava anche nello stap
    for _ in range(6):
        esegui_comando(p, UMANO, AI, "fine turno")
        assert p.fase != Fase.STAP
        if p.turno >= 6:
            break
