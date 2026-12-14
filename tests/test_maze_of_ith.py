"""Maze of Ith: «{T}: Untap target attacking creature. Prevent all combat damage that would be dealt to and dealt by
that creature this turn.» (testo Oracle di Scryfall nel database carte). Prima il motore non la sapeva usare:
l'avversaria non la usava mai per parare (segnalazione del 2026-10-24)."""
from app.ai import avversaria
from app.api.main import UMANO, vista
from app.engine import azioni, combattimento
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import puo_attivare
from app.engine.zone import Zona
from app.regia import avanza, esegui_comando, ha_istantanei

AI = "Avversaria"
MAZE = ("Maze of Ith", "Land", "", None, None,
        "{T}: Untap target attacking creature. Prevent all combat damage that would be dealt to and dealt by that "
        "creature this turn.")
BOLT = ("Lightning Bolt", "Instant", "{R}", None, None, "Lightning Bolt deals 3 damage to any target.")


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


def tavolo(di_turno=UMANO):
    """Fase principale 1 del turno 3 di `di_turno`, mani vuote, quattro Mountain a testa."""
    p = nuova_partita({UMANO: [terra("Mountain") for _ in range(20)], AI: [terra("Mountain") for _ in range(20)]}, seed=7)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    indice = 0 if di_turno == UMANO else 1
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, indice, indice
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    for g in (io, lei):
        g[Zona.MANO].clear()
        g[Zona.CAMPO].extend(terra("Mountain") for _ in range(4))
    return p, io, lei


def in_combattimento(p, attivo, attaccanti, blocchi=()):
    """Porta la partita dopo la dichiarazione degli attaccanti (e, se dati, dei bloccanti), con il motore."""
    p.fase = Fase.COMBATTIMENTO
    p.priorita = p.attivo
    combattimento.inizia(p)
    combattimento.dichiara_attaccanti(p, attivo, attaccanti)
    if blocchi is not None:
        combattimento.inizia_blocchi(p)  # se nessuno può bloccare dichiara da solo «non blocca»
        if p.combattimento.attesa_bloccanti:
            combattimento.dichiara_bloccanti(p, p.avversario_di(attivo).nome, list(blocchi))


def maze_su(campo):
    m = carta(MAZE)
    campo.append(m)
    return m


def risolvi(p):
    for _ in range(40):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


# ---------------------------------------------------------------------- motore
def test_stappa_l_attaccante_e_non_ti_fa_danni():
    p, io, lei = tavolo()
    gigante = creatura()
    io[Zona.CAMPO].append(gigante)
    maze = maze_su(lei[Zona.CAMPO])
    in_combattimento(p, UMANO, [gigante])
    assert gigante.tappata
    p.priorita = 1
    azioni.attiva(p, AI, maze, analizza_abilita(maze)[0], [f"carta:{gigante.id}"])
    risolvi(p)
    assert not gigante.tappata and gigante.senza_danni_da_combattimento
    combattimento.infliggi_danni(p)
    assert lei.vita == 20


def test_gli_altri_attaccanti_fanno_danni_normalmente():
    p, io, lei = tavolo()
    gigante, orso = creatura(), creatura("Grizzly Bears", 2, 2)
    io[Zona.CAMPO].extend([gigante, orso])
    maze = maze_su(lei[Zona.CAMPO])
    in_combattimento(p, UMANO, [gigante, orso])
    p.priorita = 1
    azioni.attiva(p, AI, maze, analizza_abilita(maze)[0], [f"carta:{gigante.id}"])
    risolvi(p)
    combattimento.infliggi_danni(p)
    assert lei.vita == 18


def test_attaccante_bloccato_ne_da_ne_riceve_danni():
    p, io, lei = tavolo()
    gigante, muro = creatura(), creatura("Wall", 0, 2)
    io[Zona.CAMPO].append(gigante)
    lei[Zona.CAMPO].append(muro)
    maze = maze_su(lei[Zona.CAMPO])
    sparviero = creatura("Sparviero", 2, 1)
    lei[Zona.CAMPO].append(sparviero)
    in_combattimento(p, UMANO, [gigante], [(sparviero, gigante)])
    p.priorita = 1
    azioni.attiva(p, AI, maze, analizza_abilita(maze)[0], [f"carta:{gigante.id}"])
    risolvi(p)
    combattimento.infliggi_danni(p)
    assert sparviero in lei[Zona.CAMPO] and sparviero.danni == 0 and gigante.danni == 0


def test_i_danni_non_da_combattimento_restano():
    p, io, lei = tavolo()
    gigante = creatura()
    io[Zona.CAMPO].append(gigante)
    maze = maze_su(lei[Zona.CAMPO])
    in_combattimento(p, UMANO, [gigante])
    p.priorita = 1
    azioni.attiva(p, AI, maze, analizza_abilita(maze)[0], [f"carta:{gigante.id}"])
    risolvi(p)
    bolt = Carta(*BOLT)
    lei[Zona.MANO].append(bolt)
    p.priorita = 1
    azioni.lancia(p, AI, bolt, [f"carta:{gigante.id}"])
    risolvi(p)
    assert gigante in io[Zona.CIMITERO]


def test_solo_su_una_creatura_che_attacca():
    p, io, lei = tavolo()
    gigante = creatura()
    io[Zona.CAMPO].append(gigante)
    maze = maze_su(lei[Zona.CAMPO])
    (ab,) = analizza_abilita(maze)
    p.priorita = 1
    assert puo_attivare(p, AI, maze, ab, [f"carta:{gigante.id}"]) is not None  # non c'è combattimento
    in_combattimento(p, UMANO, [], None)
    p.priorita = 1
    assert puo_attivare(p, AI, maze, ab, [f"carta:{gigante.id}"]) is not None  # non attacca


def test_l_effetto_dura_solo_questo_turno():
    p, io, lei = tavolo()
    gigante = creatura()
    io[Zona.CAMPO].append(gigante)
    gigante.senza_danni_da_combattimento = True
    gigante.azzera_stato_in_campo()  # fine del turno
    assert not gigante.senza_danni_da_combattimento


# ---------------------------------------------------------------------- tu, dal tavolo
def test_dal_tavolo_ti_fermi_e_maze_propone_solo_gli_attaccanti():
    p, io, lei = tavolo(di_turno=AI)
    maze = maze_su(io[Zona.CAMPO])
    gigante, fermo = creatura(), creatura("Grizzly Bears", 2, 2)
    fermo.entrata_nel_turno = 3  # appena entrato: non attacca
    lei[Zona.CAMPO].extend([gigante, fermo])
    avanza(p, UMANO, AI)  # l'avversaria attacca; tu ti fermi prima dei blocchi
    assert p.combattimento and gigante.id in p.combattimento.attaccanti
    (voce,) = [c for c in vista(p)["giocatori"][0]["campo"] if c["id"] == maze.id]
    assert voce["attivabili"][0]["ora"] and voce["attivabili"][0]["bersagli"] == [f"carta:{gigante.id}"]
    esegui_comando(p, UMANO, AI, f"attiva {maze.id} 1 su {gigante.id}")
    for _ in range(8):
        if p.fase != Fase.COMBATTIMENTO:
            break
        esegui_comando(p, UMANO, AI, "passa")
    assert io.vita == 20


def test_senza_attaccanti_maze_non_ti_ferma():
    p, io, lei = tavolo(di_turno=AI)
    maze_su(io[Zona.CAMPO])
    p.priorita = 0
    assert not ha_istantanei(p, UMANO)


# ---------------------------------------------------------------------- avversaria
def test_l_avversaria_usa_maze_sul_tuo_attaccante_piu_forte():
    p, io, lei = tavolo()
    maze = maze_su(lei[Zona.CAMPO])
    gigante, orso = creatura(), creatura("Grizzly Bears", 2, 2)
    io[Zona.CAMPO].extend([gigante, orso])
    esegui_comando(p, UMANO, AI, "passa")  # al combattimento
    esegui_comando(p, UMANO, AI, "attacca con tutto")
    for _ in range(8):
        if p.fase != Fase.COMBATTIMENTO:
            break
        esegui_comando(p, UMANO, AI, "passa")
    assert maze.tappata and lei.vita == 18  # passa solo l'orso


def test_l_avversaria_non_sacrifica_creature_se_maze_basta():
    """A 4 vite, contro due 3/3: senza Maze bloccherebbe per non morire; con Maze ne ferma uno e prende 3."""
    p, io, lei = tavolo()
    maze_su(lei[Zona.CAMPO])
    piccola = creatura("Goblin", 1, 1)
    lei[Zona.CAMPO].append(piccola)
    lei.vita = 4
    uno, due = creatura("Orco", 3, 3), creatura("Orco bis", 3, 3)
    io[Zona.CAMPO].extend([uno, due])
    in_combattimento(p, UMANO, [uno, due], None)
    assert avversaria.scegli_bloccanti(p, AI) == []
    lei[Zona.CAMPO].remove(next(c for c in lei[Zona.CAMPO] if c.nome == "Maze of Ith"))
    assert avversaria.scegli_bloccanti(p, AI) != []  # senza Maze blocca


def test_l_avversaria_usa_maze_per_salvare_un_bloccante():
    p, io, lei = tavolo()
    maze_su(lei[Zona.CAMPO])
    gigante, orso = creatura("Gigante", 4, 4), creatura("Grizzly Bears", 2, 2)
    io[Zona.CAMPO].append(gigante)
    lei[Zona.CAMPO].append(orso)
    in_combattimento(p, UMANO, [gigante], [(orso, gigante)])
    p.priorita = 1
    scelta = avversaria.labirinto_da_usare(p, AI)
    assert scelta and scelta[2] == [f"carta:{gigante.id}"]


def test_l_avversaria_non_usa_maze_se_il_blocco_le_conviene():
    p, io, lei = tavolo()
    maze_su(lei[Zona.CAMPO])
    orso, gigante = creatura("Grizzly Bears", 2, 2), creatura("Gigante", 4, 4)
    io[Zona.CAMPO].append(orso)
    lei[Zona.CAMPO].append(gigante)
    in_combattimento(p, UMANO, [orso], [(gigante, orso)])
    p.priorita = 1
    assert avversaria.labirinto_da_usare(p, AI) is None  # il suo bloccante uccide l'orso e sopravvive


def test_l_avversaria_non_usa_maze_se_il_blocco_e_uno_scambio():
    """Muoiono tutti e due: Maze salverebbe anche il tuo attaccante, quindi non la usa."""
    p, io, lei = tavolo()
    maze_su(lei[Zona.CAMPO])
    suo, mio = creatura("Orco", 3, 3), creatura("Gigante", 3, 3)
    io[Zona.CAMPO].append(mio)
    lei[Zona.CAMPO].append(suo)
    in_combattimento(p, UMANO, [mio], [(suo, mio)])
    p.priorita = 1
    assert avversaria.labirinto_da_usare(p, AI) is None


def test_l_avversaria_non_usa_maze_prima_dei_blocchi_ne_nel_suo_turno():
    p, io, lei = tavolo()
    maze_su(lei[Zona.CAMPO])
    gigante = creatura()
    io[Zona.CAMPO].append(gigante)
    in_combattimento(p, UMANO, [gigante], None)
    p.priorita = 1
    assert avversaria.labirinto_da_usare(p, AI) is None  # bloccanti non ancora dichiarati
    p2, io2, lei2 = tavolo(di_turno=AI)
    maze_su(lei2[Zona.CAMPO])
    suo = creatura()
    lei2[Zona.CAMPO].append(suo)
    in_combattimento(p2, AI, [suo], [])
    assert avversaria.labirinto_da_usare(p2, AI) is None


def test_analisi_mazzo_maze_e_gestita(conn):
    from app.cards import mazzi
    conn.execute("INSERT OR REPLACE INTO carte (nome, tipo, costo, forza, costituzione, testo) VALUES (?,?,?,?,?,?)", MAZE)
    a = mazzi.analizza(conn, {"Maze of Ith": 1, "Mountain": 59}, {})
    assert not any("Maze" in x for x in a["avvisi"]), a["avvisi"]


def test_analisi_mazzo_terra_con_abilita_sconosciuta_resta_segnalata(conn):
    from app.cards import mazzi
    strana = ("Terra strana", "Land", "", None, None, "{T}: Each player shuffles their hand into their library.")
    conn.execute("INSERT OR REPLACE INTO carte (nome, tipo, costo, forza, costituzione, testo) VALUES (?,?,?,?,?,?)", strana)
    a = mazzi.analizza(conn, {"Terra strana": 1, "Mountain": 59}, {})
    assert any("Terra strana" in x and "non produce mana" in x for x in a["avvisi"]), a["avvisi"]
