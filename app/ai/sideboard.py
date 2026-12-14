"""Sideboard dell'avversaria tra una partita e l'altra: ragiona come il consiglio che riceve l'umano
(`ai/consigli.py`), guardando solo le carte dell'umano viste finora. Così non toglie mai il mana veloce e la Power
(prima toglieva per primi i Mox, che costano 0) e cambia una carta solo se in questo confronto ne vale davvero un'altra."""
from collections import Counter

from app.ai.consigli import consiglia


def scegli_cambi(sideboard: dict[str, int], mazzo: dict[str, int], viste_avversario: Counter,
                 info: dict) -> tuple[dict[str, int], dict[str, int]]:
    """info: {nome carta: Carta} per conoscere tipi, colori e testo. Ritorna (entra, esce)."""
    r = consiglia(sideboard, mazzo, viste_avversario, info)
    return r["entra"], r["esce"]
