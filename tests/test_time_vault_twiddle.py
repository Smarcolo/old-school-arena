"""Time Vault (entra tappato, non si stappa da solo, {T}: un turno in più, puoi saltare il turno per stapparlo) e
Twiddle (tappa o stappa un artefatto, una creatura o una terra). Insieme: turni in più finché hai Twiddle."""
import pytest

from app.ai import politiche
from app.api.main import UMANO, vista
from app.cards import mazzi
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona
from app.regia import avanza

AI = "Avversaria"
VAULT_TESTO = ("Time Vault enters the battlefield tapped.\nTime Vault doesn't untap during your untap step.\n"
               "If you would begin your turn while Time Vault is tapped, you may skip that turn instead. If you do, "
               "untap Time Vault.\n{T}: Take an extra turn after this one.")


def terra(n="Island"):
    return Carta(n, f"Basic Land — {n}")


def vault(tappato=False):
    c = Carta("Time Vault", "Artifact", "{2}", None, None, VAULT_TESTO)
    c.entrata_nel_turno = 0
    c.tappata = tappato
    return c


def twiddle():
    return Carta("Twiddle", "Instant", "{U}", None, None, "You may tap or untap target artifact, creature, or land.")


def tavolo(di_turno=UMANO):
    p = nuova_partita({UMANO: [terra() for _ in range(30)], AI: [terra() for _ in range(30)]}, seed=4)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    i = 0 if di_turno == UMANO else 1
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, i, i
    for g in p.giocatori:
        g[Zona.MANO].clear()
    return p, p.giocatore(UMANO), p.giocatore(AI)


def cmd(p, testo, chi=UMANO):
    return esegui(p, chi, analizza(testo))


def risolvi(p):
    for _ in range(20):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def fine_turno(p):
    """Passano tutti finché non inizia un altro turno (o arriva una scelta)."""
    turno = p.turno
    for _ in range(100):
        if p.turno != turno or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def test_l_abilita_si_legge_e_l_analisi_capisce_tutte_le_righe():
    assert [ab.tipo for ab in analizza_abilita(vault())] == ["turno_extra"]
    assert mazzi._limiti_motore(vault()) is None
    assert mazzi._limiti_motore(twiddle()) is None


def test_entra_tappato_e_non_si_stappa_da_solo():
    p, io, lei = tavolo()
    io[Zona.CAMPO].extend([terra(), terra()])
    io[Zona.MANO].append(Carta("Time Vault", "Artifact", "{2}", None, None, VAULT_TESTO))
    cmd(p, "gioca time vault")
    risolvi(p)
    tv = next(c for c in io[Zona.CAMPO] if c.nome == "Time Vault")
    assert tv.tappata
    p.scelte_manuali = set()  # niente domanda «salti il turno?»: qui si guarda solo lo stap
    fine_turno(p)  # turno di lei
    fine_turno(p)  # di nuovo tuo: le terre si stappano, il Vault no
    assert p.giocatore_attivo.nome == UMANO and tv.tappata
    assert not any(c.tappata for c in io[Zona.CAMPO] if c.is_terra)


def test_tappato_da_un_turno_in_piu():
    p, io, lei = tavolo()
    tv = vault()
    io[Zona.CAMPO].append(tv)
    turno = p.turno
    cmd(p, f"attiva {tv.id}")
    risolvi(p)
    assert tv.tappata and p.turni_extra == [UMANO]
    p.scelte_manuali = set()
    fine_turno(p)
    assert p.giocatore_attivo.nome == UMANO and p.turno == turno + 1
    fine_turno(p)
    assert p.giocatore_attivo.nome == AI


def test_attivato_nel_turno_avversario_giochi_due_turni_di_fila():
    p, io, lei = tavolo(di_turno=AI)
    tv = vault()
    io[Zona.CAMPO].append(tv)
    p.priorita = 0
    azioni.attiva(p, UMANO, tv, analizza_abilita(tv)[0], [])
    risolvi(p)
    p.scelte_manuali = set()
    chi = []
    for _ in range(3):
        fine_turno(p)
        chi.append(p.giocatore_attivo.nome)
    assert chi == [UMANO, UMANO, AI]  # il turno extra, poi il tuo normale, poi lei


def test_time_walk_resta_come_prima():
    p, io, lei = tavolo()
    p.turni_extra.append(UMANO)
    chi = []
    for _ in range(3):
        fine_turno(p)
        chi.append(p.giocatore_attivo.nome)
    assert chi == [UMANO, AI, UMANO]


def test_twiddle_stappa_il_vault_e_si_prende_un_altro_turno():
    p, io, lei = tavolo()
    tv = vault()
    io[Zona.CAMPO].extend([tv, terra()])
    io[Zona.MANO].append(twiddle())
    cmd(p, f"attiva {tv.id}")
    risolvi(p)
    cmd(p, f"gioca twiddle su {tv.id}")
    risolvi(p)
    assert not tv.tappata
    cmd(p, f"attiva {tv.id}")
    risolvi(p)
    assert p.turni_extra == [UMANO, UMANO]


def test_twiddle_tappa_una_creatura_stappata():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(terra())
    io[Zona.MANO].append(twiddle())
    orso = Carta("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2)
    lei[Zona.CAMPO].append(orso)
    carta = next(c for c in vista(p)["giocatori"][0]["mano"] if c["nome"] == "Twiddle")
    assert carta["giocabile"] and f"carta:{orso.id}" in carta["bersagli"]
    cmd(p, f"gioca twiddle su {orso.id}")
    risolvi(p)
    assert orso.tappata


def test_twiddle_non_colpisce_gli_incantesimi():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(terra())
    io[Zona.MANO].append(twiddle())
    moat = Carta("Moat", "Enchantment", "{2}{W}{W}")
    lei[Zona.CAMPO].append(moat)
    cmd(p, f"gioca twiddle su {moat.id}")
    assert not p.pila and twiddle().nome in [c.nome for c in io[Zona.MANO]]


@pytest.mark.parametrize("salto", [True, False])
def test_puoi_saltare_il_turno_per_stappare_il_vault(salto):
    p, io, lei = tavolo(di_turno=AI)
    tv = vault(tappato=True)
    io[Zona.CAMPO].append(tv)
    turno = p.turno
    fine_turno(p)
    assert p.scelta and p.scelta.tipo == "salta_turno" and p.scelta.giocatore == UMANO
    assert vista(p)["scelta"]["tipo"] == "salta_turno"
    messaggio = cmd(p, "salto il turno" if salto else "gioco il turno")
    if salto:
        assert not tv.tappata and p.giocatore_attivo.nome == AI and p.turno == turno + 1, messaggio
    else:
        assert tv.tappata and p.giocatore_attivo.nome == UMANO and p.turno == turno + 1, messaggio


def test_l_ai_non_salta_il_turno_e_usa_vault_e_twiddle():
    p, io, lei = tavolo(di_turno=AI)
    tv = vault()
    lei[Zona.CAMPO].extend([tv, terra()])
    lei[Zona.MANO].append(twiddle())
    scelta = politiche.scegli_abilita(p, AI)
    assert scelta and scelta[0] is tv and scelta[1].tipo == "turno_extra"
    tv.tappata = True
    assert politiche.POLITICHE["Twiddle"](p, AI, lei[Zona.MANO][0]) == ([f"carta:{tv.id}"], 0)


def test_la_regia_non_si_blocca_con_la_scelta_dell_ai():
    p, io, lei = tavolo()
    lei[Zona.CAMPO].append(vault(tappato=True))
    fine_turno(p)
    avanza(p, UMANO, AI)
    assert p.scelta is None and p.giocatore_attivo.nome in (UMANO, AI)
