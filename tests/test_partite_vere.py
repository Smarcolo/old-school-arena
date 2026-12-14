"""Il Maestro più preparato (2026-11-23, Marco: «più preparato e pertinente studiando magic fandom e le partite che
trova online»): lezioni dalle partite vere dei tornei (`app/partite_vere.py`) scelte per le stesse carte e lo stesso
errore, piani contro ogni tipo di mazzo, e il Dojo allineato."""
from pathlib import Path

from app import allenatore, maestro, partite_vere, sapere_da_pro
from tests.test_allenatore import LEI, TU, in_campo, in_mano, posizione

DOJO = Path(__file__).resolve().parents[1] / "app" / "web" / "dojo.html"


def mossa(p, comando):
    m = allenatore._leggi(p, TU, comando)
    assert m is not None, comando
    return m


def chiave(p, tua, mia, kata=None):
    lz = partite_vere.lezione_per(p, TU, tua, mia, kata)
    return lz and lz["chiave"]


def test_strip_sulla_factory_e_un_esca():
    p = posizione(campo=["Strip Mine", "Mountain"], campo_lei=["Mishra's Factory", "Island"])
    factory = in_campo(p, "Mishra's Factory", LEI)
    tua = mossa(p, f"attiva {in_campo(p, 'Strip Mine').id} 1 su {factory.id}")
    assert tua.tipo == "attiva" and tua.nomi_bersagli == ["Mishra's Factory"]
    assert chiave(p, tua, mossa(p, "passa")) == "strip-esca"


def test_orb_prima_sulla_library():
    p = posizione(campo=["Chaos Orb", "Mountain"], campo_lei=["Library of Alexandria", "Island"])
    lib = in_campo(p, "Library of Alexandria", LEI)
    mia = mossa(p, f"attiva {in_campo(p, 'Chaos Orb').id} 1 su {lib.id}")
    assert chiave(p, mossa(p, "passa"), mia) == "orb-library"


def test_orb_sul_troll():
    p = posizione(campo=["Chaos Orb", "Mountain"], campo_lei=["Sedge Troll", "Swamp"])
    troll = in_campo(p, "Sedge Troll", LEI)
    mia = mossa(p, f"attiva {in_campo(p, 'Chaos Orb').id} 1 su {troll.id}")
    assert chiave(p, mossa(p, "passa"), mia) == "orb-troll"


def test_bolt_contro_due_isole_aperte():
    p = posizione(mano=["Lightning Bolt"], campo=["Mountain"], campo_lei=["Hypnotic Specter", "Island", "Island"])
    specter = in_campo(p, "Hypnotic Specter", LEI)
    tua = mossa(p, f"gioca {in_mano(p, 'Lightning Bolt').id} su {specter.id}")
    assert chiave(p, tua, mossa(p, "passa")) == "bolt-uu"
    p = posizione(mano=["Lightning Bolt"], campo=["Mountain"], campo_lei=["Hypnotic Specter", "Swamp", "Swamp"])
    specter = in_campo(p, "Hypnotic Specter", LEI)
    tua = mossa(p, f"gioca {in_mano(p, 'Lightning Bolt').id} su {specter.id}")
    assert chiave(p, tua, mossa(p, "passa")) != "bolt-uu"  # senza isole non c'è contromagia da temere


def test_mulligan_con_una_terra():
    p = posizione(mano=["Mountain", "Lightning Bolt", "Lightning Bolt", "Hypnotic Specter", "Serendib Efreet",
                        "Armageddon", "Moat"])
    assert chiave(p, allenatore.Mossa("tengo", umano=TU), allenatore.Mossa("mulligan", umano=TU), 23) \
        == "mulligan-una-terra"


def test_niente_lezione_se_non_c_entra():
    p = posizione(mano=["Mountain"], campo=["Mountain"])
    assert partite_vere.lezione_per(p, TU, mossa(p, "passa"), mossa(p, f"gioca {in_mano(p, 'Mountain').id}"), 14) \
        is None


def test_il_maestro_porta_la_lezione_e_il_piano():
    p = posizione(campo=["Strip Mine", "Mountain"],
                  campo_lei=["Mishra's Factory", "Moat", "Island", "Plains"])
    factory = in_campo(p, "Mishra's Factory", LEI)
    tua = mossa(p, f"attiva {in_campo(p, 'Strip Mine').id} 1 su {factory.id}")
    v = allenatore.Verdetto(ferma=True, tua="x", consiglio="y", differenza=0.1, perche=["Uno."],
                            mossa_tua=tua, mossa_mia=mossa(p, "passa"))
    g = maestro.giudizio(v, p, TU)
    assert g["vera"]["chiave"] == "strip-esca" and g["vera"]["url"].startswith("https://")


def test_archetipo_dalle_carte_viste():
    p = posizione(campo_lei=["Moat", "Island", "Plains"])
    assert partite_vere.archetipo_di(p, TU) is None  # una carta sola non basta
    p = posizione(campo_lei=["Hypnotic Specter", "Juzám Djinn", "Swamp"])
    a = partite_vere.archetipo_di(p, TU)
    assert a["nome"] == "Mononero" and "picchia" in a["piano"]


def test_il_dojo_ha_tutte_le_partite_vere():
    testo = DOJO.read_text(encoding="utf-8")
    for lz in partite_vere.LEZIONI:
        assert f'id="vera-{lz.chiave}"' in testo, lz.chiave
    import importlib.util
    spec = importlib.util.spec_from_file_location("dpv", DOJO.parents[2] / "tools" / "dojo_partite_vere.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    assert modulo.sezione() in testo, "rilanciare tools/dojo_partite_vere.py"


def test_chiavi_uniche_e_fonti():
    chiavi = [lz.chiave for lz in partite_vere.LEZIONI]
    assert len(chiavi) == len(set(chiavi))
    assert all(lz.url.startswith("http") and lz.chi for lz in partite_vere.LEZIONI)


def test_consigli_nuovi_dai_ruling():
    assert "Terror" in sapere_da_pro.CONSIGLI_CARTE and "Juzám" in sapere_da_pro.consiglio_carta("Terror")
    assert "Black Knight" in sapere_da_pro.consiglio_carta("Swords to Plowshares")
    for nome in ("Power Sink", "Twiddle", "Field of Dreams", "City in a Bottle", "Kudzu"):
        assert sapere_da_pro.consiglio_carta(nome), nome


def test_factory_e_bolt_solo_se_c_entra_la_factory():
    """Caso visto in una partita simulata: «non attaccare» invece di attaccare con Serra Angel citava la lezione della
    Factory, che non blocca i volanti."""
    p = posizione(campo=["Serra Angel", "Savannah Lions"], campo_lei=["Mishra's Factory", "Mountain"])
    serra, leoni = in_campo(p, "Serra Angel"), in_campo(p, "Savannah Lions")
    non_attacco = allenatore.Mossa("attacca", umano=TU)
    assert chiave(p, non_attacco, allenatore.Mossa("attacca", carte=[serra], umano=TU), 1) != "factory-bolt"
    assert chiave(p, allenatore.Mossa("attacca", carte=[serra], umano=TU), non_attacco, 1) != "factory-bolt"
    assert chiave(p, allenatore.Mossa("attacca", carte=[leoni], umano=TU), non_attacco, 1) == "factory-bolt"
