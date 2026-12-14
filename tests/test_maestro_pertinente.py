"""Il Maestro deve parlare a proposito (Marco, 2026-11-22: «il dojo va bene graficamente ma i consigli non sono
pertinenti»). Casi visti in una partita simulata dal tavolo: «hai giocato Mox Emerald, dovevi Paralyze su Hypnotic
Specter» (il Mox costa 0: si potevano fare tutte e due), «Hypnotic Specter è una minaccia da 2/2», e quasi ogni errore
mandato al kata «Il ritmo»."""
from collections import Counter

from app import allenatore, maestro
from app.engine import azioni, combattimento
from app.engine.abilita import analizza_abilita
from app.engine.stato import Carta, Fase
from app.sapere_da_pro import perche_minaccia
from tests.test_allenatore import LEI, TU, in_campo, in_mano, posizione


def mossa(p, comando):
    m = allenatore._leggi(p, TU, comando)
    assert m is not None, comando
    return m


# --- un ordine diverso non è un errore ----------------------------------------------------------------------------

def test_il_mox_prima_del_bolt_non_e_un_errore():
    p = posizione(mano=["Mox Ruby", "Lightning Bolt"], campo=["Mountain"], campo_lei=["Hypnotic Specter"])
    specter = in_campo(p, "Hypnotic Specter", LEI)
    testo = f"gioca {in_mano(p, 'Mox Ruby').id}"
    tua, mia = mossa(p, testo), mossa(p, f"gioca {in_mano(p, 'Lightning Bolt').id} su {specter.id}")
    assert allenatore._si_puo_ancora(p, TU, LEI, testo, tua, mia)


def test_se_la_tua_mossa_toglie_il_mana_resta_un_errore():
    p = posizione(mano=["Lightning Bolt", "Lightning Bolt"], campo=["Mountain"],
                  campo_lei=["Hypnotic Specter", "Savannah Lions"])
    bolt1, bolt2 = in_mano_tutte(p, "Lightning Bolt")
    specter, leoni = in_campo(p, "Hypnotic Specter", LEI), in_campo(p, "Savannah Lions", LEI)
    testo = f"gioca {bolt1.id} su {leoni.id}"
    tua, mia = mossa(p, testo), mossa(p, f"gioca {bolt2.id} su {specter.id}")
    assert not allenatore._si_puo_ancora(p, TU, LEI, testo, tua, mia)


def in_mano_tutte(p, nome):
    from app.engine.zone import Zona
    return [c for c in p.giocatore(TU)[Zona.MANO] if c.nome == nome]


def test_passare_non_e_mai_solo_un_ordine_diverso():
    p = posizione(mano=["Lightning Bolt"], campo=["Mountain"], campo_lei=["Hypnotic Specter"])
    specter = in_campo(p, "Hypnotic Specter", LEI)
    mia = mossa(p, f"gioca {in_mano(p, 'Lightning Bolt').id} su {specter.id}")
    assert not allenatore._si_puo_ancora(p, TU, LEI, "passa", mossa(p, "passa"), mia)


# --- perché: cosa fa la minaccia, non la sua forza ----------------------------------------------------------------

def test_perche_la_minaccia_va_tolta():
    p = posizione(campo_lei=["Hypnotic Specter"])
    assert "scarti" in perche_minaccia(in_campo(p, "Hypnotic Specter", LEI))
    juzam = Carta("Juzám Djinn", "Creature — Djinn", "{2}{B}{B}", 5, 5, "")
    assert "5 danni" in perche_minaccia(juzam)
    p = posizione(mano=["Lightning Bolt"], campo=["Mountain"], campo_lei=["Hypnotic Specter"])
    specter = in_campo(p, "Hypnotic Specter", LEI)
    mia = mossa(p, f"gioca {in_mano(p, 'Lightning Bolt').id} su {specter.id}")
    perche = allenatore._perche(p, TU, mossa(p, "passa"), mia, Counter())
    assert any("scarti una carta a caso" in r for r in perche)
    assert not any("minaccia da 2/2" in r for r in perche)


def test_rimozione_sprecata_si_spiega():
    p = posizione(mano=["Swords to Plowshares"], campo=["Plains"], campo_lei=["Savannah Lions", "Mishra's Factory"])
    leoni = in_campo(p, "Savannah Lions", LEI)
    tua = mossa(p, f"gioca {in_mano(p, 'Swords to Plowshares').id} su {leoni.id}")
    perche = allenatore._perche(p, TU, tua, mossa(p, "passa"), Counter())
    assert any("minaccia vera" in r and "Mishra's Factory" in r for r in perche)
    assert maestro.kata(p, TU, tua, mossa(p, "passa"), perche) == 20


def test_niente_gergo_della_ricerca_nel_maestro():
    v = allenatore.Verdetto(ferma=True, tua="x", consiglio="y", differenza=0.1,
                            perche=["Uno.", "Questa è una giocata da campione: non è quella che farebbe..."])
    p = posizione()
    assert maestro.giudizio(v, p, TU)["perche"] == ["Uno."]


# --- il kata giusto -----------------------------------------------------------------------------------------------

def test_kata_mulligan():
    p = posizione(mano=["Mountain"] * 7)
    m = allenatore.Mossa("tengo", umano=TU)
    assert maestro.kata(p, TU, m, allenatore.Mossa("mulligan", umano=TU), []) == 23


def test_kata_minaccia_non_tolta():
    p = posizione(mano=["Lightning Bolt"], campo=["Mountain"], campo_lei=["Hypnotic Specter"])
    specter = in_campo(p, "Hypnotic Specter", LEI)
    mia = mossa(p, f"gioca {in_mano(p, 'Lightning Bolt').id} su {specter.id}")
    assert maestro.kata(p, TU, mossa(p, "passa"), mia, []) == 20


def test_kata_factory_animata():
    p = posizione(mano=["Shatter"], campo=["Mountain", "Mountain"], campo_lei=["Mishra's Factory", "Island"],
                  attivo=LEI)
    factory = in_campo(p, "Mishra's Factory", LEI)
    azioni.attiva(p, LEI, factory, next(a for a in analizza_abilita(factory) if a.tipo == "anima"))
    while p.pila:
        azioni.passa_priorita(p, p.giocatore_con_priorita.nome)
    p.fase = Fase.COMBATTIMENTO
    combattimento.inizia(p)
    combattimento.dichiara_attaccanti(p, LEI, [factory])
    p.priorita = 0
    mia = mossa(p, f"gioca {in_mano(p, 'Shatter').id} su {factory.id}")
    assert maestro.kata(p, TU, mossa(p, "passa"), mia, []) == 21
    perche = allenatore._perche(p, TU, mossa(p, "passa"), mia, Counter())
    assert "mentre è animata" in perche[0]


def test_kata_terra_sbagliata_e_spazzata_sprecata():
    p = posizione(mano=["Plains", "Mountain", "Wrath of God"], campo=["Plains"] * 4, campo_lei=["Savannah Lions"])
    assert maestro.kata(p, TU, mossa(p, f"gioca {in_mano(p, 'Mountain').id}"),
                        mossa(p, f"gioca {in_mano(p, 'Plains').id}"), []) == 25
    assert maestro.kata(p, TU, mossa(p, f"gioca {in_mano(p, 'Wrath of God').id}"), mossa(p, "passa"), []) == 24


def test_titoli_nuovi_nel_dojo():
    assert maestro.KATA[21][0] == "La fabbrica è un artefatto" and maestro.KATA[23][0] == "La mano che parte"


def test_prima_la_minaccia_poi_le_terre():
    p = posizione(mano=["Sinkhole", "Hypnotic Specter"], campo=["Swamp"] * 3, campo_lei=["Island", "Island"])
    tua = mossa(p, f"gioca {in_mano(p, 'Sinkhole').id} su {in_campo(p, 'Island', LEI).id}")
    mia = mossa(p, f"gioca {in_mano(p, 'Hypnotic Specter').id}")
    perche = allenatore._perche(p, TU, tua, mia, Counter())
    assert perche[0].startswith("Prima la minaccia, poi le terre")
    assert maestro.kata(p, TU, tua, mia, perche) != 6


def test_rimozione_sulla_tua_carta_va_alla_minaccia_vera():
    p = posizione(mano=["Shatter"], campo=["Mountain", "Mountain", "Mox Ruby"], campo_lei=["Mox Emerald"])
    tua = mossa(p, f"gioca {in_mano(p, 'Shatter').id} su {in_campo(p, 'Mox Ruby').id}")
    certo = allenatore._bersaglio_sbagliato(p, TU, tua)
    assert certo and certo.startswith("Occhio al bersaglio")
    assert maestro.kata(p, TU, tua, mossa(p, "passa"), [certo]) == 20
