"""Nevinyrral's Disk: «enters the battlefield tapped» e «{1}, {T}: Destroy all artifacts, creatures, and enchantments.»
(testo Oracle di Scryfall nel database carte, riportato alla forma classica). Prima il motore non sapeva attivarlo:
l'avversaria lo lanciava e non lo faceva mai saltare (segnalazione del 2026-10-24)."""
import pytest

from app.ai import avversaria
from app.api.main import UMANO, vista
from app.cards import mazzi
from app.engine import azioni
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import puo_attivare
from app.engine.zone import Zona
from app.regia import esegui_comando

AI = "Avversaria"
DISK = ("Nevinyrral's Disk", "Artifact", "{4}", None, None,
        "Nevinyrral's Disk enters the battlefield tapped.\n{1}, {T}: Destroy all artifacts, creatures, and enchantments.")
MOX = ("Mox Sapphire", "Artifact", "{0}", None, None, "{T}: Add {U}.")
MILLSTONE = ("Millstone", "Artifact", "{2}", None, None, "{2}, {T}: Target player mills two cards.")
MOAT = ("Moat", "Enchantment", "{2}{W}{W}", None, None, "Creatures without flying can't attack.")
FACTORY = ("Mishra's Factory", "Land", "", None, None,
           "{T}: Add {C}.\n{1}: Mishra's Factory becomes a 2/2 Assembly-Worker artifact creature until end of turn. "
           "It's still a land.\n{T}: Target Assembly-Worker creature gets +1/+1 until end of turn.")
TROLL = ("Sedge Troll", "Creature — Troll", "{2}{R}", 2, 2,
         "Sedge Troll gets +1/+1 as long as you control a Swamp.\n{B}: Regenerate Sedge Troll.")


def carta(dati):
    c = Carta(*dati)
    c.entrata_nel_turno = 0
    return c


def terra(n):
    c = Carta(n, f"Basic Land — {n}")
    c.entrata_nel_turno = 0
    return c


def creatura(nome="Hill Giant", f=3, c=3):
    x = Carta(nome, "Creature — Test", "{3}", f, c)
    x.entrata_nel_turno = 0
    return x


def tavolo(di_turno=UMANO, terre_mie=("Island",) * 4, terre_sue=("Mountain",) * 4):
    """Fase principale 1 del turno 3 di `di_turno`, mani vuote."""
    p = nuova_partita({UMANO: [terra("Island") for _ in range(20)], AI: [terra("Mountain") for _ in range(20)]}, seed=5)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    indice = 0 if di_turno == UMANO else 1
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, indice, indice
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    io[Zona.MANO].clear()
    lei[Zona.MANO].clear()
    io[Zona.CAMPO].extend(terra(n) for n in terre_mie)
    lei[Zona.CAMPO].extend(terra(n) for n in terre_sue)
    return p, io, lei


def risolvi(p):
    for _ in range(40):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def disco_su(campo):
    d = carta(DISK)
    campo.append(d)
    return d


# ---------------------------------------------------------------------- motore
def test_il_disco_entra_in_campo_tappato():
    p, io, _ = tavolo()
    d = Carta(*DISK)
    io[Zona.MANO].append(d)
    azioni.lancia(p, UMANO, d)
    risolvi(p)
    assert d in io[Zona.CAMPO] and d.tappata


def test_le_altre_carte_entrano_stappate():
    p, io, _ = tavolo()
    m = Carta(*MILLSTONE)
    io[Zona.MANO].append(m)
    azioni.lancia(p, UMANO, m)
    risolvi(p)
    assert m in io[Zona.CAMPO] and not m.tappata


def test_appena_entrato_non_si_puo_attivare():
    p, io, _ = tavolo()
    d = Carta(*DISK)
    io[Zona.MANO].append(d)
    io[Zona.CAMPO].append(terra("Island"))
    azioni.lancia(p, UMANO, d)
    risolvi(p)
    (ab,) = analizza_abilita(d)
    assert puo_attivare(p, UMANO, d, ab) is not None


def test_distrugge_artefatti_creature_e_incantesimi_di_tutti_ma_non_le_terre():
    p, io, lei = tavolo()
    d = disco_su(io[Zona.CAMPO])
    miei = [carta(MOX), carta(MOAT), creatura("Mio Orso", 2, 2)]
    suoi = [carta(MILLSTONE), creatura(), carta(FACTORY)]
    io[Zona.CAMPO].extend(miei)
    lei[Zona.CAMPO].extend(suoi)
    esegui_comando(p, UMANO, AI, f"attiva {d.id} 1")
    risolvi(p)
    assert all(c in io[Zona.CIMITERO] for c in miei + [d])
    assert all(c in lei[Zona.CIMITERO] for c in suoi[:2])
    assert suoi[2] in lei[Zona.CAMPO]  # Mishra's Factory non animata è solo una terra
    assert all(t.is_terra for g in (io, lei) for t in g[Zona.CAMPO])


def test_distrugge_mishra_s_factory_animata():
    p, io, lei = tavolo()
    d = disco_su(io[Zona.CAMPO])
    factory = carta(FACTORY)
    factory.animata = (2, 2, "Artifact Creature — Assembly-Worker")
    lei[Zona.CAMPO].append(factory)
    azioni.attiva(p, UMANO, d, analizza_abilita(d)[0])
    risolvi(p)
    assert factory in lei[Zona.CIMITERO]


def test_una_creatura_con_lo_scudo_di_rigenerazione_sopravvive():
    p, io, lei = tavolo()
    d = disco_su(io[Zona.CAMPO])
    troll = carta(TROLL)
    troll.scudi_rigenerazione = 1
    lei[Zona.CAMPO].append(troll)
    azioni.attiva(p, UMANO, d, analizza_abilita(d)[0])
    risolvi(p)
    assert troll in lei[Zona.CAMPO] and troll.tappata
    assert d in io[Zona.CIMITERO]


def test_costa_uno_e_va_tappato():
    p, io, _ = tavolo(terre_mie=())
    d = disco_su(io[Zona.CAMPO])
    (ab,) = analizza_abilita(d)
    assert puo_attivare(p, UMANO, d, ab) is not None  # niente mana
    io[Zona.CAMPO].append(terra("Island"))
    assert puo_attivare(p, UMANO, d, ab) is None
    d.tappata = True
    assert puo_attivare(p, UMANO, d, ab) is not None


# ---------------------------------------------------------------------- tavolo e analisi del mazzo
def test_dal_tavolo_il_disco_si_puo_attivare():
    p, io, _ = tavolo()
    disco_su(io[Zona.CAMPO])
    (voce,) = [c for c in vista(p)["giocatori"][0]["campo"] if c["nome"] == "Nevinyrral's Disk"]
    assert voce["giocabile"] and voce["attivabili"][0]["ora"] and voce["attivabili"][0]["bersaglio"] is None


@pytest.fixture
def conn_disco(conn):
    conn.execute("INSERT OR REPLACE INTO carte (nome, tipo, costo, forza, costituzione, testo) VALUES (?,?,?,?,?,?)", DISK)
    return conn


def test_analisi_mazzo_il_disco_e_gestito(conn_disco):
    a = mazzi.analizza(conn_disco, {"Nevinyrral's Disk": 1, "Island": 59}, {})
    assert not any("Nevinyrral" in x for x in a["avvisi"]), a["avvisi"]


# ---------------------------------------------------------------------- avversaria
def test_l_avversaria_fa_saltare_il_disco_quando_perdi_di_piu():
    p, io, lei = tavolo(di_turno=AI)
    d = disco_su(lei[Zona.CAMPO])
    io[Zona.CAMPO].extend([creatura(), creatura("Serra Angel", 4, 4), carta(MILLSTONE), carta(MOX)])
    avversaria.agisci(p, AI)
    assert p.pila and p.pila[-1].carta is d
    risolvi(p)
    assert not [c for c in io[Zona.CAMPO] if not c.is_terra]


def test_l_avversaria_non_fa_saltare_il_disco_nella_fase_di_stap():
    """Nella fase di stap nessuno ha la priorità: anche se ci si trovasse lì, l'avversaria non lo usa."""
    p, io, lei = tavolo(di_turno=AI)
    disco_su(lei[Zona.CAMPO])
    io[Zona.CAMPO].extend([creatura(), creatura("Serra Angel", 4, 4), carta(MILLSTONE), carta(MOX)])
    p.fase = Fase.STAP
    assert avversaria.disco_da_far_saltare(p, AI) is None
    p.fase = Fase.MANTENIMENTO
    assert avversaria.disco_da_far_saltare(p, AI) is not None


def test_l_avversaria_non_fa_saltare_il_disco_se_e_in_vantaggio():
    p, io, lei = tavolo(di_turno=AI)
    d = disco_su(lei[Zona.CAMPO])
    lei[Zona.CAMPO].extend([creatura(), creatura("Serra Angel", 4, 4)])
    io[Zona.CAMPO].append(carta(MOX))
    assert avversaria.disco_da_far_saltare(p, AI) is None
    avversaria.agisci(p, AI)
    assert not any(o.carta is d for o in p.pila)


def test_l_avversaria_fa_saltare_il_disco_se_le_tue_creature_la_uccidono():
    """Scambio alla pari, ma le tue creature bastano a ucciderla: meglio far saltare tutto."""
    p, io, lei = tavolo(di_turno=AI)
    disco_su(lei[Zona.CAMPO])
    lei.vita = 5
    io[Zona.CAMPO].extend([creatura("Orco", 3, 3), creatura("Orso", 2, 2)])
    lei[Zona.CAMPO].extend([creatura("Gigante", 3, 3), creatura("Lupo", 2, 2)])
    assert avversaria.disco_da_far_saltare(p, AI) is not None
    lei.vita = 20
    assert avversaria.disco_da_far_saltare(p, AI) is None


def test_l_avversaria_fa_saltare_il_disco_prima_di_lanciare_la_sua_creatura():
    p, io, lei = tavolo(di_turno=AI)
    d = disco_su(lei[Zona.CAMPO])
    io[Zona.CAMPO].extend([creatura(), creatura("Serra Angel", 4, 4)])
    gigante = Carta("Hill Giant", "Creature — Giant", "{3}{R}", 3, 3)
    lei[Zona.MANO].append(gigante)
    avversaria.agisci(p, AI)
    assert p.pila[-1].carta is d and gigante in lei[Zona.MANO]


def test_l_avversaria_rigenera_il_suo_troll_quando_fa_saltare_il_disco():
    p, io, lei = tavolo(di_turno=AI, terre_sue=("Swamp", "Swamp", "Mountain"))
    d = disco_su(lei[Zona.CAMPO])
    troll = carta(TROLL)
    lei[Zona.CAMPO].append(troll)
    io[Zona.CAMPO].extend([creatura(), creatura("Serra Angel", 4, 4), carta(MILLSTONE)])
    avversaria.agisci(p, AI)  # fa saltare il Disco
    avversaria.agisci(p, AI)  # e, con la priorità, attiva la rigenerazione sopra
    assert [o.carta for o in p.pila] == [d, troll]
    risolvi(p)
    assert troll in lei[Zona.CAMPO] and d in lei[Zona.CIMITERO]
    assert not [c for c in io[Zona.CAMPO] if not c.is_terra]


def test_l_avversaria_fa_saltare_il_disco_nel_tuo_turno_dal_tavolo():
    """Partita vera dal tavolo: attacchi con creature grosse e l'avversaria, con il Disco pronto, lo fa saltare."""
    p, io, lei = tavolo()
    d = disco_su(lei[Zona.CAMPO])
    angelo, gigante = creatura("Serra Angel", 4, 4), creatura()
    io[Zona.CAMPO].extend([angelo, gigante, carta(MILLSTONE)])
    for _ in range(6):
        if d in lei[Zona.CIMITERO]:
            break
        esegui_comando(p, UMANO, AI, "passa")
    assert d in lei[Zona.CIMITERO] and angelo in io[Zona.CIMITERO] and gigante in io[Zona.CIMITERO]
