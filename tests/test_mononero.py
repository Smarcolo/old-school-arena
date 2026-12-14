"""Carte del mazzo Mononero: Royal Assassin («{T}: Destroy target tapped creature»), Drain Life (X pagata solo con mana
nero, guadagni vita pari ai danni con un tetto) e Underworld Dreams (1 danno all'avversario per ogni carta che pesca).
I testi sono quelli Oracle di Scryfall presenti nel database carte."""
import pytest

from app.api.main import UMANO, vista
from app.cards import mazzi
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona
from app.regia import esegui_comando

AI = "Avversaria"
ASSASSIN = ("Royal Assassin", "Creature — Human Assassin", "{1}{B}{B}", 1, 1, "{T}: Destroy target tapped creature.")
DRAIN = ("Drain Life", "Sorcery", "{X}{1}{B}", None, None,
         "Spend only black mana on X.\nDrain Life deals X damage to any target. You gain life equal to the damage dealt, "
         "but not more life than the player's life total before the damage was dealt, the planeswalker's loyalty before "
         "the damage was dealt, or the creature's toughness.")
DREAMS = ("Underworld Dreams", "Enchantment", "{B}{B}{B}", None, None,
          "Whenever an opponent draws a card, Underworld Dreams deals 1 damage to that player.")


def carta(dati):
    c = Carta(*dati)
    c.entrata_nel_turno = 0
    return c


def terra(n):
    return Carta(n, f"Basic Land — {n}")


def creatura(nome="Hill Giant", f=3, c=3, tappata=False):
    x = Carta(nome, "Creature — Test", "{3}", f, c)
    x.entrata_nel_turno, x.tappata = 0, tappata
    return x


def tavolo(terre=("Swamp",) * 4):
    """Tua fase principale 1 del turno 3, nessuna carta in mano all'avversaria."""
    p = nuova_partita({UMANO: [terra("Swamp") for _ in range(20)], AI: [terra("Mountain") for _ in range(20)]}, seed=5)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    p.giocatore(UMANO)[Zona.CAMPO].extend(terra(n) for n in terre)
    p.giocatore(AI)[Zona.MANO].clear()
    return p, p.giocatore(UMANO), p.giocatore(AI)


def cmd(p, testo):
    return esegui(p, UMANO, analizza(testo))


def risolvi(p):
    for _ in range(40):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


# ---------------------------------------------------------------------- Royal Assassin
def test_royal_assassin_distrugge_una_creatura_tappata():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(carta(ASSASSIN))
    gigante = creatura(tappata=True)
    lei[Zona.CAMPO].append(gigante)
    cmd(p, f"attiva royal assassin su {gigante.id}")
    risolvi(p)
    assert gigante in lei[Zona.CIMITERO]


def test_royal_assassin_non_bersaglia_una_creatura_stappata():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(carta(ASSASSIN))
    gigante = creatura(tappata=False)
    lei[Zona.CAMPO].append(gigante)
    messaggio = cmd(p, f"attiva royal assassin su {gigante.id}")
    assert gigante in lei[Zona.CAMPO] and not p.pila, messaggio


def test_royal_assassin_bersaglio_stappato_prima_della_risoluzione():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(carta(ASSASSIN))
    gigante = creatura(tappata=True)
    lei[Zona.CAMPO].append(gigante)
    cmd(p, f"attiva royal assassin su {gigante.id}")
    gigante.tappata = False  # es. stappata in risposta: non è più un bersaglio legale
    risolvi(p)
    assert gigante in lei[Zona.CAMPO]


def test_royal_assassin_con_debolezza_da_evocazione_non_si_attiva():
    p, io, lei = tavolo()
    assassino = carta(ASSASSIN)
    assassino.entrata_nel_turno = p.turno
    io[Zona.CAMPO].append(assassino)
    lei[Zona.CAMPO].append(creatura(tappata=True))
    assert azioni.puo_attivare(p, UMANO, assassino, analizza_abilita(assassino)[0]) is not None


def test_dal_tavolo_royal_assassin_propone_solo_le_creature_tappate():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(carta(ASSASSIN))
    stappata = creatura("Grizzly Bears", 2, 2)
    lei[Zona.CAMPO].append(stappata)
    (ra,) = [c for c in vista(p)["giocatori"][0]["campo"] if c["nome"] == "Royal Assassin"]
    assert ra["attivabili"][0]["ora"] is False  # nessuna creatura tappata
    tappata = creatura(tappata=True)
    lei[Zona.CAMPO].append(tappata)
    mia_tappata = creatura("Mio Orco", 2, 2, tappata=True)
    io[Zona.CAMPO].append(mia_tappata)
    (ra,) = [c for c in vista(p)["giocatori"][0]["campo"] if c["nome"] == "Royal Assassin"]
    assert ra["attivabili"][0]["ora"]
    assert sorted(ra["attivabili"][0]["bersagli"]) == sorted([f"carta:{tappata.id}", f"carta:{mia_tappata.id}"])


def test_l_avversaria_usa_royal_assassin_sul_tuo_attaccante():
    p, io, lei = tavolo()
    lei[Zona.CAMPO].append(carta(ASSASSIN))
    gigante = creatura()
    io[Zona.CAMPO].append(gigante)
    esegui_comando(p, UMANO, AI, "passa")  # vai al combattimento
    esegui_comando(p, UMANO, AI, f"attacca con {gigante.id}")
    for _ in range(5):
        if gigante in io[Zona.CIMITERO] or not p.pila:
            break
        esegui_comando(p, UMANO, AI, "passa")
    assert gigante in io[Zona.CIMITERO]


# ---------------------------------------------------------------------- Drain Life
def test_drain_life_sull_avversaria():
    p, io, lei = tavolo()
    io[Zona.MANO].append(carta(DRAIN))
    cmd(p, "gioca drain life x=2 su avversaria")
    risolvi(p)
    assert lei.vita == 18 and io.vita == 22
    assert all(c.tappata for c in io[Zona.CAMPO])


def test_drain_life_non_guadagni_piu_della_vita_dell_avversaria():
    p, io, lei = tavolo(("Swamp",) * 7)
    lei.vita = 2
    io[Zona.MANO].append(carta(DRAIN))
    cmd(p, "gioca drain life x=5 su avversaria")
    risolvi(p)
    assert io.vita == 22 and p.vincitore == UMANO


def test_drain_life_su_una_creatura_guadagni_al_massimo_la_costituzione():
    p, io, lei = tavolo(("Swamp",) * 6)
    orso = creatura("Grizzly Bears", 2, 2)
    lei[Zona.CAMPO].append(orso)
    io[Zona.MANO].append(carta(DRAIN))
    cmd(p, f"gioca drain life x=4 su {orso.id}")
    risolvi(p)
    assert orso in lei[Zona.CIMITERO] and io.vita == 22


@pytest.mark.parametrize("terre, x, lanciabile", [
    (("Swamp", "Swamp", "Mountain", "Mountain"), 1, True),   # {1} dalla Mountain, {B} e X=1 dalle Swamp
    (("Swamp", "Swamp", "Mountain", "Mountain"), 2, False),  # X=2 vorrebbe una terza fonte nera
    (("Swamp",) * 4, 2, True),
])
def test_drain_life_la_x_si_paga_solo_con_mana_nero(terre, x, lanciabile):
    p, io, lei = tavolo(terre)
    drain = carta(DRAIN)
    io[Zona.MANO].append(drain)
    motivo = azioni.puo_lanciare(p, UMANO, drain, [f"giocatore:{AI}"], x)
    assert (motivo is None) == lanciabile, motivo


def test_drain_life_con_dark_ritual():
    p, io, lei = tavolo(("Swamp", "Swamp"))
    io[Zona.MANO].append(Carta("Dark Ritual", "Instant", "{B}", None, None, "Add {B}{B}{B}."))
    io[Zona.MANO].append(carta(DRAIN))
    cmd(p, "gioca dark ritual")
    risolvi(p)
    assert io.riserva["B"] == 3
    drain = io[Zona.MANO][-1]
    assert azioni.puo_lanciare(p, UMANO, drain, [f"giocatore:{AI}"], 2) is None  # {1}{B}+XX: BBB in riserva + una Swamp
    assert azioni.puo_lanciare(p, UMANO, drain, [f"giocatore:{AI}"], 3) is not None


# ---------------------------------------------------------------------- Underworld Dreams
def test_underworld_dreams_un_danno_per_ogni_carta_pescata_dall_avversaria():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(carta(DREAMS))
    azioni.pesca(p, AI, 3)  # es. Braingeyser per 3
    assert len(p.pila) == 3
    risolvi(p)
    assert lei.vita == 17 and io.vita == 20


def test_underworld_dreams_non_colpisce_chi_la_controlla():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(carta(DREAMS))
    azioni.pesca(p, UMANO, 2)
    assert not p.pila and io.vita == 20


def test_due_underworld_dreams_due_danni_per_carta():
    p, io, lei = tavolo()
    io[Zona.CAMPO].extend([carta(DREAMS), carta(DREAMS)])
    azioni.pesca(p, AI, 1)
    risolvi(p)
    assert lei.vita == 18


def test_underworld_dreams_grimorio_vuoto_nessun_danno():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(carta(DREAMS))
    lei[Zona.GRIMORIO].clear()
    azioni.pesca(p, AI, 1)
    assert not p.pila and lei.pescato_da_vuoto


def test_underworld_dreams_nella_pescata_dell_avversaria_dal_tavolo():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(carta(DREAMS))
    esegui_comando(p, UMANO, AI, "fine turno")  # turno dell'AI: pesca nella sua fase di pescata
    assert p.turno == 5 or p.giocatore_attivo.nome == UMANO
    assert lei.vita == 19 and io.vita == 20


def test_underworld_dreams_dell_avversaria_ti_colpisce_quando_peschi():
    p, io, lei = tavolo()
    lei[Zona.CAMPO].append(carta(DREAMS))
    esegui_comando(p, UMANO, AI, "fine turno")
    assert p.giocatore_attivo.nome == UMANO and p.fase == Fase.PRINCIPALE_1
    assert io.vita == 19 and lei.vita == 20


# ---------------------------------------------------------------------- analisi del mazzo
@pytest.fixture
def conn_mononero(conn):
    for dati in (ASSASSIN, DRAIN, DREAMS):
        conn.execute("INSERT OR REPLACE INTO carte (nome, tipo, costo, forza, costituzione, testo) VALUES (?,?,?,?,?,?)", dati)
    return conn


def test_analisi_mazzo_mononero_senza_avvisi_sulle_tre_carte(conn_mononero):
    a = mazzi.analizza(conn_mononero, {"Royal Assassin": 4, "Drain Life": 4, "Underworld Dreams": 4, "Swamp": 48}, {})
    assert not any(n in x for x in a["avvisi"] for n in ("Royal Assassin", "Drain Life", "Underworld Dreams")), a["avvisi"]
    assert not any("{B}" in x or "terre" in x for x in a["avvisi"])


def test_analisi_mazzo_senza_terre_lo_dice(conn_mononero):
    a = mazzi.analizza(conn_mononero, {"Royal Assassin": 4, "Drain Life": 4, "Underworld Dreams": 4}, {})
    assert any("non contiene terre" in x for x in a["avvisi"])
    assert any("{B}" in x for x in a["avvisi"])
