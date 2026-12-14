"""Jade Statue e Mishra's Workshop (segnalazione del 2026-11-20: «jade statue non si abilita e neanche mishra
workshop»). Testi Oracle come nel database carte:
- Jade Statue: «{2}: Jade Statue becomes a 3/6 Golem artifact creature until end of combat. Activate only during
  combat.» Prima la riga non era riconosciuta («until end of combat», niente «It's still a land»).
- Mishra's Workshop: «{T}: Add {C}{C}{C}. Spend this mana only to cast artifact spells.» Prima non era una fonte di
  mana (la frase in più faceva fallire la lettura)."""
import pytest

from app.ai import avversaria
from app.api.main import UMANO
from app.engine import azioni, combattimento, mana
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import AzioneIllegale, puo_attivare, puo_lanciare
from app.engine.zone import Zona
from app.regia import avanza, deve_fermarsi

AI = "Avversaria"
STATUA = ("Jade Statue", "Artifact", "{4}", None, None,
          "{2}: Jade Statue becomes a 3/6 Golem artifact creature until end of combat. Activate only during combat.")
WORKSHOP = ("Mishra's Workshop", "Land", "", None, None,
            "{T}: Add {C}{C}{C}. Spend this mana only to cast artifact spells.")
ORSO = ("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2, "")
FACTORY = ("Mishra's Factory", "Land", "", None, None,
           "{T}: Add {C}.\n{1}: Mishra's Factory becomes a 2/2 Assembly-Worker artifact creature until end of turn. "
           "It's still a land.\n{T}: Target Assembly-Worker creature gets +1/+1 until end of turn.")


def carta(dati):
    c = Carta(*dati)
    c.entrata_nel_turno = 0
    return c


def terra(n):
    c = Carta(n, f"Basic Land — {n}")
    c.entrata_nel_turno = 0
    return c


def tavolo(di_turno=UMANO, terre=4):
    p = nuova_partita({UMANO: [terra("Forest") for _ in range(20)], AI: [terra("Forest") for _ in range(20)]}, seed=3)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    indice = 0 if di_turno == UMANO else 1
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, indice, indice
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    for g in (io, lei):
        g[Zona.MANO].clear()
        g[Zona.CAMPO].extend(terra("Forest") for _ in range(terre))
    return p, io, lei


def risolvi(p):
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


# --- Jade Statue

def test_statua_abilita_letta():
    [ab] = analizza_abilita(carta(STATUA))
    assert ab.tipo == "anima" and (ab.forza, ab.costituzione) == (3, 6) and ab.costo_mana == "{2}"
    assert ab.solo_in_combattimento and ab.fino_a_fine_combattimento
    assert ab.tipo_animato == "Artifact Creature — Golem"
    # la Factory resta com'era: fino a fine turno, in ogni momento
    anima = next(a for a in analizza_abilita(carta(FACTORY)) if a.tipo == "anima")
    assert not anima.solo_in_combattimento and not anima.fino_a_fine_combattimento


def test_statua_solo_in_combattimento():
    p, io, _ = tavolo()
    statua = carta(STATUA)
    io[Zona.CAMPO].append(statua)
    [ab] = analizza_abilita(statua)
    assert "combattimento" in puo_attivare(p, UMANO, statua, ab)
    p.fase = Fase.COMBATTIMENTO
    combattimento.inizia(p)
    assert puo_attivare(p, UMANO, statua, ab) is None


def test_statua_attacca_e_torna_artefatto_a_fine_combattimento():
    p, io, lei = tavolo()
    statua = carta(STATUA)
    io[Zona.CAMPO].append(statua)
    p.fase = Fase.COMBATTIMENTO
    combattimento.inizia(p)
    azioni.attiva(p, UMANO, statua, analizza_abilita(statua)[0])
    risolvi(p)
    assert statua.is_creatura and (statua.forza_attuale, statua.costituzione_attuale) == (3, 6)
    combattimento.dichiara_attaccanti(p, UMANO, [statua])
    for _ in range(10):
        if p.fase != Fase.COMBATTIMENTO:
            break
        if combattimento.deve_dichiarare_bloccanti(p, AI):
            combattimento.dichiara_bloccanti(p, AI, [])
            continue
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert lei.vita == 17
    assert p.fase == Fase.PRINCIPALE_2
    assert not statua.is_creatura and statua.animata is None


def test_regia_si_ferma_nel_tuo_combattimento_per_la_statua():
    """Senza creature non c'è niente da dichiarare: la regia faceva scorrere il combattimento e la statua non si
    poteva mai animare."""
    p, io, _ = tavolo()
    statua = carta(STATUA)
    io[Zona.CAMPO].append(statua)
    azioni.passa_fase(p)  # principale 1 -> combattimento
    assert p.fase == Fase.COMBATTIMENTO
    assert deve_fermarsi(p, UMANO)
    statua.tappata = True  # tappata non potrebbe attaccare: si va avanti come prima
    assert not deve_fermarsi(p, UMANO)
    statua.tappata = False
    statua.entrata_nel_turno = p.turno  # appena lanciata: animata non potrebbe attaccare
    assert not deve_fermarsi(p, UMANO)


def test_statua_blocca_nel_turno_avversario():
    p, io, lei = tavolo(di_turno=AI)
    statua = carta(STATUA)
    io[Zona.CAMPO].append(statua)
    orso = carta(ORSO)
    lei[Zona.CAMPO].append(orso)
    p.fase = Fase.COMBATTIMENTO
    combattimento.inizia(p)
    combattimento.dichiara_attaccanti(p, AI, [orso])
    p.priorita = 0
    [ab] = analizza_abilita(statua)
    assert puo_attivare(p, UMANO, statua, ab) is None
    azioni.attiva(p, UMANO, statua, ab)
    risolvi(p)
    assert statua in combattimento.possibili_bloccanti(p, UMANO)


def test_ai_anima_la_statua_per_attaccare():
    p, _, lei = tavolo(di_turno=AI)
    statua = carta(STATUA)
    lei[Zona.CAMPO].append(statua)
    avanza(p, UMANO, AI, fino_a_fine_turno=True)  # il turno dell'AI, l'umano lascia risolvere tutto
    assert any(e.tipo == "anima" and "Jade Statue" in e.descrizione for e in p.registro.eventi)
    assert p.giocatore(UMANO).vita == 17  # ha attaccato con la statua 3/6


# --- Mishra's Workshop

def test_workshop_fonte_solo_artefatti():
    fonte = mana.mana_prodotto(carta(WORKSHOP))
    assert fonte and fonte.colori == "C" and fonte.quantita == 3 and fonte.solo_artefatti
    assert mana.riga_di_mana(WORKSHOP[5])


def test_workshop_paga_un_artefatto_non_una_creatura():
    p, io, _ = tavolo(terre=0)
    io[Zona.CAMPO].extend([carta(WORKSHOP), terra("Forest")])
    statua, orso = carta(STATUA), carta(ORSO)
    io[Zona.MANO].extend([statua, orso])
    assert puo_lanciare(p, UMANO, orso) is not None  # {1}{G}: il Workshop non paga il generico
    assert puo_lanciare(p, UMANO, statua) is None  # {4}: Workshop + Forest
    azioni.lancia(p, UMANO, statua)
    assert all(c.tappata for c in io[Zona.CAMPO])


def test_workshop_tappato_a_mano_resta_solo_per_artefatti():
    p, io, _ = tavolo(terre=0)
    workshop = carta(WORKSHOP)
    io[Zona.CAMPO].extend([workshop, terra("Forest")])
    orso, statua = carta(ORSO), carta(STATUA)
    io[Zona.MANO].extend([orso, statua])
    azioni.tappa(p, UMANO, workshop, "C")
    assert io.riserva.get("A") == 3 and io.riserva["C"] == 0
    assert "solo per artefatti" in mana.formatta(io.riserva)
    with pytest.raises(AzioneIllegale):
        azioni.lancia(p, UMANO, orso)
    azioni.lancia(p, UMANO, statua)  # 3 dalla riserva + la Forest
    assert io.riserva.get("A") == 0


def test_workshop_non_paga_le_abilita():
    p, io, _ = tavolo(terre=0)
    statua = carta(STATUA)
    io[Zona.CAMPO].extend([carta(WORKSHOP), statua])
    p.fase = Fase.COMBATTIMENTO
    combattimento.inizia(p)
    assert "mana" in puo_attivare(p, UMANO, statua, analizza_abilita(statua)[0])


def test_ai_usa_il_workshop_per_gli_artefatti():
    p, _, lei = tavolo(di_turno=AI, terre=1)
    lei[Zona.CAMPO].append(carta(WORKSHOP))
    statua = carta(STATUA)
    lei[Zona.MANO].append(statua)
    avversaria.agisci(p, AI)
    assert statua in lei[Zona.CAMPO] or any(o.carta is statua for o in p.pila)


def test_dal_tavolo_la_statua_si_tocca_anche_nella_principale():
    """2026-11-21, «jade statue non va ancora»: nella principale 1 la statua si toccava come le creature per attaccare
    e il tavolo rispondeva «ora non può...». La vista dice `in_combattimento`: il tavolo offre «Anima e vai al
    combattimento» (passa, poi attiva)."""
    from app.api.main import vista
    from app.regia import esegui_comando
    p, io, _ = tavolo()
    statua = carta(STATUA)
    io[Zona.CAMPO].append(statua)

    def ab():
        (s,) = [c for c in vista(p)["giocatori"][0]["campo"] if c["nome"] == "Jade Statue"]
        return s["attivabili"][0]
    assert ab()["in_combattimento"] and not ab()["ora"]
    assert p.fase == Fase.PRINCIPALE_1  # chiedere alla validazione non cambia la fase
    esegui_comando(p, UMANO, AI, "passa")
    assert p.fase == Fase.COMBATTIMENTO and ab()["ora"] and not ab()["in_combattimento"]
    esegui_comando(p, UMANO, AI, f"attiva {statua.id} 1")
    esegui_comando(p, UMANO, AI, "attacca con jade statue")
    esegui_comando(p, UMANO, AI, "passa")  # «vai ai danni»
    assert p.giocatore(AI).vita == 17


def test_la_statua_non_offre_il_combattimento_se_non_si_puo():
    from app.api.main import vista
    p, io, _ = tavolo(terre=1)  # un solo mana: l'abilità costa {2}
    statua = carta(STATUA)
    io[Zona.CAMPO].append(statua)
    (s,) = [c for c in vista(p)["giocatori"][0]["campo"] if c["nome"] == "Jade Statue"]
    assert not s["attivabili"][0]["in_combattimento"]
    io[Zona.CAMPO].append(terra("Forest"))
    statua.entrata_nel_turno = p.turno  # appena lanciata: animata non potrebbe attaccare
    (s,) = [c for c in vista(p)["giocatori"][0]["campo"] if c["nome"] == "Jade Statue"]
    assert not s["attivabili"][0]["in_combattimento"]
