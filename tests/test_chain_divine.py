"""Chain Lightning (3 danni, poi chi è colpito può pagare {R}{R} e copiarla con un nuovo bersaglio) e Divine Offering
(distrugge un artefatto, guadagni vita pari al suo costo di mana convertito). Servono al mazzo UWR Atog."""
import pytest

from app.api.main import UMANO, vista
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import AzioneIllegale
from app.engine.zone import Zona

AI = "Avversaria"
CHAIN_TESTO = ("Chain Lightning deals 3 damage to any target. Then that player or that permanent's controller may pay "
               "{R}{R}. If the player does, they may copy this spell and may choose a new target for that copy.")


def terra(n):
    return Carta(n, f"Basic Land — {n}")


def chain():
    return Carta("Chain Lightning", "Sorcery", "{R}", None, None, CHAIN_TESTO)


def tavolo(mie_terre=1, sue_montagne=0, sue_creature=(), mie_creature=()):
    """Tua fase principale: hai Chain Lightning in mano e Mountain in campo; l'avversaria ha Mountain stappate."""
    p = nuova_partita({UMANO: [terra("Mountain") for _ in range(20)], AI: [terra("Mountain") for _ in range(20)]}, seed=3)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    io[Zona.CAMPO].extend(terra("Mountain") for _ in range(mie_terre))
    lei[Zona.CAMPO].extend(terra("Mountain") for _ in range(sue_montagne))
    for nome, f, c in sue_creature:
        x = Carta(nome, "Creature — Test", "{1}", f, c)
        x.entrata_nel_turno = 0
        lei[Zona.CAMPO].append(x)
    for nome, f, c in mie_creature:
        x = Carta(nome, "Creature — Test", "{1}", f, c)
        x.entrata_nel_turno = 0
        io[Zona.CAMPO].append(x)
    io[Zona.MANO].append(chain())
    lei[Zona.MANO].clear()
    return p, io, lei


def risolvi(p):
    for _ in range(20):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def cmd(p, testo, chi=UMANO):
    return esegui(p, chi, analizza(testo))


def test_chain_all_avversaria_senza_mana_rosso():
    p, io, lei = tavolo()
    cmd(p, "gioca chain lightning su avversaria")
    risolvi(p)
    assert lei.vita == 17 and not p.pila and p.scelta is None
    assert [c.nome for c in io[Zona.CIMITERO]] == ["Chain Lightning"]


def test_chain_l_avversaria_paga_e_ricopia_su_di_te():
    p, io, lei = tavolo(sue_montagne=2, sue_creature=[("Hill Giant", 3, 3)])
    gigante = lei[Zona.CAMPO][-1]
    cmd(p, f"gioca chain lightning su {gigante.id}")
    risolvi(p)
    assert gigante in lei[Zona.CIMITERO]  # 3 danni su un 3/3
    assert io.vita == 17  # la copia pagata dall'avversaria ({R}{R}) ti ha colpito
    assert all(c.tappata for c in lei[Zona.CAMPO] if c.nome == "Mountain")
    assert [c.nome for c in io[Zona.CIMITERO]].count("Chain Lightning") == 1  # la copia non è una carta


def test_chain_su_di_te_scegli_se_copiare_e_il_bersaglio():
    p, io, lei = tavolo(mie_terre=2)
    io[Zona.MANO].clear()
    lei[Zona.CAMPO].append(terra("Mountain"))
    lei[Zona.MANO].append(chain())
    p.attivo = p.priorita = 1  # turno dell'avversaria
    azioni.lancia(p, AI, lei[Zona.MANO][0], [f"giocatore:{UMANO}"])
    risolvi(p)
    assert io.vita == 17 and p.scelta and p.scelta.tipo == "chain"
    v = vista(p)["scelta"]
    assert v["tipo"] == "chain" and v["costo"] == "{R}{R}" and f"giocatore:{AI}" in v["bersagli"]
    cmd(p, "chain copia su avversaria")
    assert p.scelta is None and p.pila and p.pila[-1].copia
    risolvi(p)
    assert lei.vita == 17 and all(c.tappata for c in io[Zona.CAMPO])
    assert [c.nome for c in lei[Zona.CIMITERO]].count("Chain Lightning") == 1


def test_chain_puoi_non_copiare():
    p, io, lei = tavolo(mie_terre=2)
    io[Zona.MANO].clear()
    lei[Zona.CAMPO].append(terra("Mountain"))
    lei[Zona.MANO].append(chain())
    p.attivo = p.priorita = 1
    azioni.lancia(p, AI, lei[Zona.MANO][0], [f"giocatore:{UMANO}"])
    risolvi(p)
    cmd(p, "chain non copio")
    assert p.scelta is None and not p.pila and lei.vita == 20
    assert not any(c.tappata for c in io[Zona.CAMPO])


def test_chain_senza_rr_non_si_chiede_niente():
    p, io, lei = tavolo(mie_terre=1)  # una sola Mountain: {R}{R} non si paga
    io[Zona.MANO].clear()
    lei[Zona.CAMPO].append(terra("Mountain"))
    lei[Zona.MANO].append(chain())
    p.attivo = p.priorita = 1
    azioni.lancia(p, AI, lei[Zona.MANO][0], [f"giocatore:{UMANO}"])
    risolvi(p)
    assert io.vita == 17 and p.scelta is None


def test_chain_bersaglio_della_copia_non_valido():
    p, io, lei = tavolo(mie_terre=2)
    io[Zona.MANO].clear()
    lei[Zona.CAMPO].append(terra("Mountain"))
    lei[Zona.MANO].append(chain())
    p.attivo = p.priorita = 1
    azioni.lancia(p, AI, lei[Zona.MANO][0], [f"giocatore:{UMANO}"])
    risolvi(p)
    with pytest.raises(AzioneIllegale):
        azioni.rispondi_chain(p, UMANO, f"carta:{lei[Zona.CAMPO][0].id}")  # una terra non è «any target»
    assert p.scelta and p.scelta.tipo == "chain" and not any(c.tappata for c in io[Zona.CAMPO])


def test_copia_neutralizzata_non_finisce_nel_cimitero():
    p, io, lei = tavolo(mie_terre=2)
    carta = chain()
    p.pila.append(azioni.OggettoPila(carta, UMANO, bersagli=[f"giocatore:{AI}"], copia=True))
    azioni.neutralizza(p, p.pila[-1], "Counterspell")
    assert carta not in io[Zona.CIMITERO] and not p.pila


# ---------------------------------------------------------------------- Divine Offering
@pytest.mark.parametrize("nome, costo, vita", [("Sol Ring", "{1}", 21), ("Juggernaut", "{4}", 24),
                                               ("Mox Pearl", "{0}", 20)])
def test_divine_offering(nome, costo, vita):
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(terra("Plains"))
    tipo = "Artifact Creature — Juggernaut" if nome == "Juggernaut" else "Artifact"
    artefatto = Carta(nome, tipo, costo, 5 if nome == "Juggernaut" else None, 3 if nome == "Juggernaut" else None)
    artefatto.entrata_nel_turno = 0
    lei[Zona.CAMPO].append(artefatto)
    io[Zona.MANO].append(Carta("Divine Offering", "Instant", "{1}{W}", None, None,
                               "Destroy target artifact. You gain life equal to its mana value."))
    cmd(p, f"gioca divine offering su {artefatto.id}")
    risolvi(p)
    assert artefatto in lei[Zona.CIMITERO] and io.vita == vita


def test_divine_offering_non_colpisce_gli_incantesimi():
    p, io, lei = tavolo()
    io[Zona.CAMPO].append(terra("Plains"))
    moat = Carta("Moat", "Enchantment", "{2}{W}{W}")
    lei[Zona.CAMPO].append(moat)
    io[Zona.MANO].append(Carta("Divine Offering", "Instant", "{1}{W}", None, None,
                               "Destroy target artifact. You gain life equal to its mana value."))
    messaggio = cmd(p, f"gioca divine offering su {moat.id}")
    assert moat in lei[Zona.CAMPO] and not p.pila, messaggio
