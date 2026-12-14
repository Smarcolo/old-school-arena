"""Mai più di 4 copie (1 per le ristrette) in partita, anche con una lista salvata sbagliata (l'avversaria giocava 5+
Counterspell portandole dentro con la sideboard); «Sideboard [15]» di TCDecks apre la sideboard. E Desert Twister."""
from app.ai import politiche
from app.cards import mazzi
from app.cards.regole_swedish import RegoleMazzo
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

REGOLE = RegoleMazzo([], ristrette=["Time Walk"])


def test_la_sideboard_non_supera_il_limite_contando_il_mazzo():
    mazzo = {"Counterspell": 2, "Island": 30, "Time Walk": 1}
    side = {"Counterspell": 6, "Guardian Beast": 8, "Time Walk": 1, "Island": 5}
    assert mazzi.sideboard_nei_limiti(mazzo, side, REGOLE) == {"Counterspell": 2, "Guardian Beast": 4, "Island": 5}


def test_l_intestazione_sideboard_di_tcdecks_apre_la_sideboard():
    testo = ("Deck Name: Twiddle Vault\nInstants [2]\n2 Counterspell\nLand [58]\n58 Island\nSideboard [15]\n"
             "4 Guardian Beast\n3 Counterspell\n8 Blue Elemental Blast")
    mazzo, side, errori = mazzi.analizza_testo(testo)
    assert mazzo == {"Counterspell": 2, "Island": 58}
    assert side == {"Guardian Beast": 4, "Counterspell": 3, "Blue Elemental Blast": 8} and not errori


def test_in_partita_la_lista_arriva_nei_limiti(monkeypatch):
    from app.api import main
    monkeypatch.setattr(main.mazzi, "leggi", lambda conn, nome: ({"Counterspell": 2, "Island": 58},
                                                                  {"Counterspell": 6, "Guardian Beast": 8}))
    monkeypatch.setattr(main.mazzi, "analizza", lambda conn, m, s: {"giocabile": True, "problemi": [], "mazzo": m,
                                                                    "sideboard": s})
    monkeypatch.setattr(main.database, "cerca", lambda conn, nome: True)
    lista = main._carica_lista("Twiddle Vault")
    assert lista.sideboard == {"Counterspell": 2, "Guardian Beast": 4}


TWISTER = Carta("Desert Twister", "Sorcery", "{4}{G}{G}", None, None, "Destroy target permanent.")


def _tavolo():
    p = nuova_partita({"Tu": [Carta("Forest", "Basic Land — Forest") for _ in range(20)],
                       "Avversaria": [Carta("Forest", "Basic Land — Forest") for _ in range(20)]}, seed=2)
    p.mulligan = {}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    io, lei = p.giocatore("Tu"), p.giocatore("Avversaria")
    io[Zona.CAMPO].extend(Carta("Forest", "Basic Land — Forest") for _ in range(6))
    io[Zona.MANO].append(Carta(TWISTER.nome, TWISTER.tipo, TWISTER.costo, None, None, TWISTER.testo))
    return p, io, lei


def test_desert_twister_distrugge_un_permanente_qualsiasi():
    p, io, lei = _tavolo()
    moat = Carta("Moat", "Enchantment", "{2}{W}{W}")
    lei[Zona.CAMPO].append(moat)
    messaggio = esegui(p, "Tu", analizza(f"gioca desert twister su {moat.id}"))
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    assert moat in lei[Zona.CIMITERO], messaggio


def test_l_ai_usa_desert_twister_sul_tuo_permanente_migliore():
    p, io, lei = _tavolo()
    p.attivo = p.priorita = 1
    ring = Carta("Sol Ring", "Artifact", "{1}")
    lei[Zona.CAMPO].append(Carta("Forest", "Basic Land — Forest"))
    p.giocatore("Tu")[Zona.CAMPO].append(ring)
    twister = io[Zona.MANO][-1]
    assert politiche.POLITICHE["Desert Twister"](p, "Avversaria", twister) == ([f"carta:{ring.id}"], 0)
