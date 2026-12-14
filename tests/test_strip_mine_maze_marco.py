"""Strip Mine: Maze of Ith o mana base? Le regole di Marco (2026-12-05)."""
from app.ai.politiche import terra_da_distruggere
from app.engine.stato import Carta
from app.engine.zone import Zona
from tests.test_ai_migliorata import _terra, carta, cr, p_base

SPECTER = ("Flying\nWhenever Hypnotic Specter deals damage to an opponent, that player discards a card at random.")


def _tavolo():
    p = p_base()
    b = p.giocatore("B")
    citta = carta("City of Brass")
    maze = _terra("Maze of Ith", "Land")
    b[Zona.CAMPO][:] = [citta, maze, _terra("Island", "Basic Land — Island")]
    b[Zona.CIMITERO][:] = [carta("Counterspell")]
    return p, citta, maze


def test_con_hypnotic_specter_toglie_il_maze():
    p, citta, maze = _tavolo()
    p.giocatore("AI")[Zona.CAMPO].append(Carta("Hypnotic Specter", "Creature — Specter", "{1}{B}{B}", 2, 2, SPECTER))
    assert terra_da_distruggere(p, "AI", carta("Strip Mine")) is maze


def test_un_1_1_con_giant_growth_e_berserk_toglie_il_maze():
    p, citta, maze = _tavolo()
    ai = p.giocatore("AI")
    ai[Zona.CAMPO].append(cr("Folletto", 1, 1))
    ai[Zona.MANO][:] = [carta("Giant Growth"), Carta("Berserk", "Instant", "{G}")]
    assert terra_da_distruggere(p, "AI", carta("Strip Mine")) is maze


def test_un_1_1_senza_trucchi_colpisce_il_mana():
    p, citta, maze = _tavolo()
    p.giocatore("AI")[Zona.CAMPO].append(cr("Folletto", 1, 1))
    assert terra_da_distruggere(p, "AI", carta("Strip Mine")) is not maze
