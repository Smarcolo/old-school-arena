"""Greed (2026-12-25, Marco: «Greed non funziona») e tempo dell'avversaria («da casa l'avversario è lentissimo»)."""
import time

import pytest

from app.ai import politiche, ricerca
from app.cards.mazzi import _limiti_motore
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import AzioneIllegale, puo_attivare
from app.engine.zone import Zona

TU, AI = "Tu", "Avversaria"
GREED = ("Greed", "Enchantment", "{3}{B}", None, None, "{B}, Pay 2 life: Draw a card.")


def partita(chi=TU, paludi=2):
    p = nuova_partita({n: [Carta("Swamp", "Basic Land — Swamp", testo="({T}: Add {B}.)") for _ in range(30)]
                       for n in (TU, AI)}, seed=1)
    p.fase, p.turno, p.attivo, p.priorita = Fase.PRINCIPALE_1, 5, 0, [TU, AI].index(chi)
    p.scelte_manuali = {TU}
    for g in p.giocatori:
        g[Zona.MANO].clear()
    g = p.giocatore(chi)
    greed = Carta(*GREED[:5], testo=GREED[5])
    g[Zona.CAMPO].extend([greed] + [g[Zona.GRIMORIO].pop() for _ in range(paludi)])
    return p, greed, g


def test_greed_paga_due_vite_e_pesca():
    p, greed, g = partita()
    assert _limiti_motore(greed) is None
    vita = g.vita
    esegui(p, TU, analizza(f"attiva {greed.id}"), AI)
    assert g.vita == vita - 2 and len(p.pila) == 1 and not g[Zona.MANO]  # la vita è un costo: si paga subito
    azioni.passa_priorita(p, TU)
    azioni.passa_priorita(p, AI)
    assert len(g[Zona.MANO]) == 1
    esegui(p, TU, analizza(f"attiva {greed.id}"), AI)  # niente {T}: ancora, finché c'è mana
    assert g.vita == vita - 4


def test_greed_senza_vita_o_senza_mana():
    p, greed, g = partita()
    ab = analizza_abilita(greed)[0]
    g.vita = 1
    assert "servono 2 punti vita" in puo_attivare(p, TU, greed, ab)
    with pytest.raises(AzioneIllegale):
        azioni.attiva(p, TU, greed, ab)
    p, greed, g = partita(paludi=0)
    assert "mana" in puo_attivare(p, TU, greed, analizza_abilita(greed)[0])


def test_ai_usa_greed_solo_se_ha_vita():
    p, greed, g = partita(chi=AI)
    p.fase = Fase.FINALE
    assert politiche.scegli_abilita(p, AI)[0] is greed
    g.vita = 9
    assert politiche.scegli_abilita(p, AI) is None


def _lenta(monkeypatch, durata):
    fatte = []

    def prova(dati, nome, seme, opzione, applica, *a, **k):
        time.sleep(durata)
        fatte.append(opzione)
        return 0.9 if opzione == "b" else 0.1
    monkeypatch.setattr(ricerca, "_prova", prova)
    return fatte


def test_la_risposta_ha_un_limite_di_tempo(monkeypatch):
    p, _, _ = partita(chi=AI)
    monkeypatch.setattr(ricerca, "TEMPO_RISPOSTA", 0.5)
    monkeypatch.setattr(ricerca, "TEMPO_SCELTA", 0.3)
    fatte = _lenta(monkeypatch, 0.02)
    inizio = time.monotonic()
    with ricerca.risposta():
        assert ricerca.scegli(p, AI, ["a", "b"], None) == 1  # poche prove ma chiare
        for _ in range(20):
            ricerca.scegli(p, AI, ["a", "b"], None)
        assert ricerca.scegli(p, AI, ["a", "b"], None) == 0  # tempo finito: le regole
    assert time.monotonic() - inizio < 1.0
    fatte.clear()
    ricerca.scegli(p, AI, ["a", "b"], None)  # fuori dal tavolo nessun limite
    assert len(fatte) == 2 * ricerca.PROVE


def test_regia_mette_il_limite(monkeypatch):
    from app import regia
    visto = []
    monkeypatch.setattr(ricerca, "TEMPO_RISPOSTA", 1.0)
    monkeypatch.setattr(regia, "_avanza", lambda *a: visto.append(ricerca._stato.scadenza))
    regia.avanza(None, TU, AI)
    assert visto[0] is not None and ricerca._stato.scadenza is None
