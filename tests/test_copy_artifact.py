"""Copy Artifact (2026-12-10, Marco: «copy artifact non va: quando viene lanciato deve prendere un bersaglio e prendere
le abilità di quell'artefatto»). Prima non aveva regole: entrava come incantesimo che non faceva niente.
Testi Oracle come nel database (Scryfall)."""
import pytest

from app.ai import avversaria
from app.api.main import UMANO, vista
from app.engine import azioni, mana
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.validazione import AzioneIllegale, tipo_bersaglio
from app.engine.zone import Zona

AI = "Avversaria"
COPIA = ("Copy Artifact", "Enchantment", "{1}{U}", None, None,
         "You may have Copy Artifact enter as a copy of any artifact on the battlefield, except it's an enchantment "
         "in addition to its other types.")
SOL_RING = ("Sol Ring", "Artifact", "{1}", None, None, "{T}: Add {C}{C}.")
JUGGERNAUT = ("Juggernaut", "Artifact Creature — Juggernaut", "{4}", 5, 3,
              "Juggernaut attacks each combat if able.\nJuggernaut can't be blocked by Walls.")
DISCO = ("Nevinyrral's Disk", "Artifact", "{4}", None, None,
         "Nevinyrral's Disk enters the battlefield tapped.\n{1}, {T}: Destroy all artifacts, creatures, and enchantments.")
ICY = ("Icy Manipulator", "Artifact", "{4}", None, None, "{1}, {T}: Tap target artifact, creature, or land.")
MOX = ("Mox Sapphire", "Artifact", "{0}", None, None, "{T}: Add {U}.")
ORB = ("Winter Orb", "Artifact", "{2}", None, None,
       "As long as Winter Orb is untapped, players can't untap more than one land during their untap steps.")
SHATTER = ("Shatter", "Instant", "{1}{R}", None, None, "Destroy target artifact.")
DISENCHANT = ("Disenchant", "Instant", "{W}", None, None, "Destroy target artifact or enchantment.")


def carta(dati):
    c = Carta(*dati)
    c.entrata_nel_turno = 0
    return c


def tavolo():
    def isole():
        return [Carta("Island", "Basic Land — Island") for _ in range(20)]
    p = nuova_partita({UMANO: isole(), AI: isole()}, seed=3)
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    p.turno, p.fase, p.attivo, p.priorita = 3, Fase.PRINCIPALE_1, 0, 0
    io, lei = p.giocatore(UMANO), p.giocatore(AI)
    for g in (io, lei):
        g[Zona.MANO].clear()
        for _ in range(4):
            t = Carta("Island", "Basic Land — Island")
            t.entrata_nel_turno = 0
            g[Zona.CAMPO].append(t)
    return p, io, lei


def in_campo(g, dati):
    c = carta(dati)
    g[Zona.CAMPO].append(c)
    return c


def risolvi(p):
    for _ in range(30):
        if not p.pila or p.scelta:
            return
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)


def lancia_copia(p, io, modello):
    copia = carta(COPIA)
    io[Zona.MANO].append(copia)
    azioni.lancia(p, UMANO, copia, [f"carta:{modello.id}"])
    risolvi(p)
    return copia


def test_vuole_un_artefatto_come_bersaglio():
    p, io, lei = tavolo()
    ring = in_campo(lei, SOL_RING)
    orso = in_campo(lei, ("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2, ""))
    copia = carta(COPIA)
    io[Zona.MANO].append(copia)
    assert tipo_bersaglio(copia) == "artefatto"
    dati = next(c for c in vista(p)["giocatori"][0]["mano"] if c["id"] == copia.id)
    assert dati["bersagli"] == [f"carta:{ring.id}"] and dati["giocabile"]
    with pytest.raises(AzioneIllegale):
        azioni.lancia(p, UMANO, copia, [])
    with pytest.raises(AzioneIllegale):
        azioni.lancia(p, UMANO, copia, [f"carta:{orso.id}"])


def test_senza_artefatti_in_campo_non_si_lancia():
    p, io, lei = tavolo()
    copia = carta(COPIA)
    io[Zona.MANO].append(copia)
    dati = next(c for c in vista(p)["giocatori"][0]["mano"] if c["id"] == copia.id)
    assert not dati["giocabile"]


def test_copia_di_sol_ring_da_mana_ed_e_anche_incantesimo():
    p, io, lei = tavolo()
    ring = in_campo(lei, SOL_RING)
    copia = lancia_copia(p, io, ring)
    assert copia in io[Zona.CAMPO] and ring in lei[Zona.CAMPO]
    assert copia.nome == "Sol Ring" and copia.costo == "{1}"
    assert "Artifact" in copia.tipo_attuale and "Enchantment" in copia.tipo_attuale
    assert copia.colori == set()  # ha il costo del Sol Ring: incolore
    fonte = mana.mana_prodotto(copia)
    assert fonte is not None and fonte.quantita == 2
    assert vista(p)["giocatori"][0]["campo"][-1]["copia_di"] == "Copy Artifact"
    assert any("come copia di Sol Ring" in e.descrizione for e in p.registro.eventi)


def test_copia_di_una_creatura_artefatto_avversaria():
    p, io, lei = tavolo()
    jugg = in_campo(lei, JUGGERNAUT)
    jugg.danni, jugg.bonus_forza = 2, 3  # danni e bonus non si copiano
    copia = lancia_copia(p, io, jugg)
    assert copia.is_creatura and (copia.forza_attuale, copia.costituzione_attuale) == (5, 3) and copia.danni == 0
    assert copia.tipo_attuale == "Enchantment Artifact Creature — Juggernaut"
    assert p.ha_debolezza_da_evocazione(copia)


def test_copia_prende_le_abilita_e_entra_tappata_come_il_disco():
    p, io, lei = tavolo()
    disco = in_campo(lei, DISCO)
    copia = lancia_copia(p, io, disco)
    assert copia.tappata
    assert [a.tipo for a in analizza_abilita(copia)] == ["distruggi_tutto"]
    icy = in_campo(lei, ICY)
    altra = lancia_copia(p, io, icy)
    assert [a.bersaglio for a in analizza_abilita(altra)] == ["artefatto_creatura_o_terra"]


def test_artefatto_sparito_entra_senza_copiare():
    p, io, lei = tavolo()
    ring = in_campo(lei, SOL_RING)
    copia = carta(COPIA)
    io[Zona.MANO].append(copia)
    azioni.lancia(p, UMANO, copia, [f"carta:{ring.id}"])
    azioni.distruggi(p, ring)
    risolvi(p)
    assert copia in io[Zona.CAMPO] and copia.nome == "Copy Artifact" and copia.copia_da is None


def test_distrutta_torna_copy_artifact_nel_cimitero():
    p, io, lei = tavolo()
    ring = in_campo(lei, SOL_RING)
    copia = lancia_copia(p, io, ring)
    for dati in (SHATTER, DISENCHANT):  # è un artefatto e un incantesimo
        magia = carta(dati)
        assert tipo_bersaglio(magia) and azioni.bersaglio_legale(p, tipo_bersaglio(magia), f"carta:{copia.id}", magia)
    azioni.distruggi(p, copia)
    assert copia in io[Zona.CIMITERO]
    assert (copia.nome, copia.tipo, copia.costo, copia.testo) == COPIA[:3] + (COPIA[5],)
    assert any("Sol Ring (Copy Artifact) va al cimitero" in e.descrizione for e in p.registro.eventi)


def test_copia_di_una_copia():
    p, io, lei = tavolo()
    ring = in_campo(lei, SOL_RING)
    prima = lancia_copia(p, io, ring)
    seconda = lancia_copia(p, io, prima)
    assert seconda.nome == "Sol Ring" and seconda.tipo == "Enchantment Artifact"


def test_ai_copia_l_artefatto_migliore_e_non_winter_orb():
    p, io, lei = tavolo()
    p.attivo = p.priorita = 1
    in_campo(io, ORB)
    in_campo(lei, MOX)
    icy = in_campo(io, ICY)
    copia = carta(COPIA)
    lei[Zona.MANO].append(copia)
    assert avversaria.artefatto_da_copiare(p, AI, copia) is icy
    avversaria.agisci(p, AI)
    assert p.pila and p.pila[-1].carta is copia and p.pila[-1].bersagli == [f"carta:{icy.id}"]


def test_ai_senza_artefatti_buoni_tiene_copy_artifact():
    p, io, lei = tavolo()
    p.attivo = p.priorita = 1
    in_campo(io, ORB)
    copia = carta(COPIA)
    lei[Zona.MANO].append(copia)
    assert avversaria.artefatto_da_copiare(p, AI, copia) is None
    avversaria.agisci(p, AI)  # non deve provare a lanciarla senza bersaglio
    assert copia in lei[Zona.MANO]
