"""Avversaria da giocatore esperto (richiesta del 2026-10-24): carte che prima non usava (Balance, Earthquake,
Dark Ritual, Scavenger Folk), City of Brass che non la uccide, Armageddon quando conviene, contromagie che non
bloccano lo sviluppo, mulligan con i Mox, scarto e Strip Mine che non la lasciano senza mana, difensori tenuti a casa
contro un contrattacco letale e la ricerca (ricerca.py) che prova le opzioni senza conoscere le carte nascoste."""
import json
import pickle
from pathlib import Path

import pytest

from app.ai import avversaria, politiche, ricerca
from app.ai.avversaria import agisci
from app.engine import azioni, combattimento
from app.engine.stato import Carta, Fase, nuova_partita
from app.engine.zone import Zona

BASE = {c["nome"]: c for c in json.loads(Path("app/cards/carte_base.json").read_text(encoding="utf-8"))}


def carta(nome):
    d = BASE[nome]
    return Carta(d["nome"], d["tipo"], d.get("costo", ""), d.get("forza"), d.get("costituzione"), d.get("testo", ""))


def cr(nome, f, c, testo="", costo="{1}"):
    return Carta(nome, "Creature — Test", costo, f, c, testo)


def p_base(terre_ai="Island", terre_b="Forest"):
    p = nuova_partita({"AI": [carta(terre_ai) for _ in range(30)], "B": [carta(terre_b) for _ in range(30)]}, seed=40)
    p.turno = 5
    for g in p.giocatori:
        g[Zona.MANO][:] = []
    return p


def lanciata(p):
    return p.pila[-1].carta.nome if p.pila else None


# --- City of Brass ------------------------------------------------------------------------------------------------

def test_non_si_uccide_con_city_of_brass():
    p = p_base()
    ai = p.giocatore("AI")
    ai.vita = 1
    ai[Zona.CAMPO][:] = [carta("City of Brass")]
    ai[Zona.MANO][:] = [carta("Savannah Lions")]
    agisci(p, "AI")
    assert not p.pila and ai.vita == 1 and p.giocatore_con_priorita.nome == "B"  # passa invece di morire
    ai.vita = 2
    p.priorita = 0
    agisci(p, "AI")
    assert lanciata(p) == "Savannah Lions" and ai.vita == 1  # a 2 vite si può


def test_millstone_non_vale_la_vita_con_city_of_brass():
    p = p_base()
    ai = p.giocatore("AI")
    ai[Zona.CAMPO][:] = [carta("Millstone"), carta("City of Brass"), carta("City of Brass")]
    p.attivo, p.priorita, p.fase = 1, 0, Fase.FINALE  # fine del turno avversario: il momento di Millstone
    ai.vita = 7
    agisci(p, "AI")
    assert not p.pila  # 7 - 2 = 5: troppo poco per macinare
    ai.vita = 8
    p.priorita = 0
    agisci(p, "AI")
    assert p.pila and p.pila[-1].carta.nome == "Millstone"


# --- Balance, Earthquake, Armageddon, Dark Ritual, Scavenger Folk -------------------------------------------------

def test_balance_quando_le_creature_avversarie_la_ucciderebbero():
    p = p_base("Plains")
    ai, b = p.giocatore("AI"), p.giocatore("B")
    ai.vita = 5
    ai[Zona.CAMPO][:] = [carta("Plains"), carta("Plains")]
    b[Zona.CAMPO][:] = [carta("Forest"), carta("Forest"), cr("Orso", 2, 2), cr("Lupo", 2, 2), cr("Ape", 2, 2)]
    ai[Zona.MANO][:] = [carta("Balance")]
    agisci(p, "AI")
    assert lanciata(p) == "Balance"


def test_balance_non_se_perde_piu_lei():
    p = p_base("Plains")
    ai, b = p.giocatore("AI"), p.giocatore("B")
    ai[Zona.CAMPO][:] = [carta("Plains") for _ in range(5)] + [cr("Angelo", 4, 4), cr("Orso", 2, 2)]
    b[Zona.CAMPO][:] = [carta("Forest"), carta("Forest")]
    ai[Zona.MANO][:] = [carta("Balance"), carta("Plains"), carta("Plains")]
    b[Zona.MANO][:] = [carta("Forest")]
    assert politiche.esito_balance(p, "AI") < 0
    assert politiche.balance(p, "AI", ai[Zona.MANO][0]) is None


def test_earthquake_spazza_le_creature_avversarie_ma_non_le_sue_volanti():
    p = p_base("Mountain")
    ai, b = p.giocatore("AI"), p.giocatore("B")
    ai[Zona.CAMPO][:] = [carta("Mountain") for _ in range(4)] + [cr("Drago", 4, 4, "Flying")]
    b[Zona.CAMPO][:] = [cr("Orso", 2, 2), cr("Ape", 2, 2), cr("Lupo", 2, 2)]
    quake = carta("Earthquake")
    ai[Zona.MANO][:] = [quake]
    assert politiche.terremoto(p, "AI", quake) == ([], 2)  # il più piccolo X che le uccide tutte
    b[Zona.CAMPO][:] = []
    assert politiche.terremoto(p, "AI", quake) is None  # niente da uccidere
    b.vita = 3
    assert politiche.terremoto(p, "AI", quake) == ([], 3)  # letale per l'avversario, lei resta in piedi


def test_earthquake_mai_letale_per_lei():
    p = p_base("Mountain")
    ai, b = p.giocatore("AI"), p.giocatore("B")
    ai[Zona.CAMPO][:] = [carta("Mountain") for _ in range(6)]
    ai.vita, b.vita = 3, 3
    ai[Zona.MANO][:] = [carta("Earthquake")]
    assert politiche.terremoto(p, "AI", ai[Zona.MANO][0]) is None  # sarebbe un pareggio, non una vittoria


def test_armageddon_quando_e_avanti_sul_tavolo():
    p = p_base("Plains")
    ai, b = p.giocatore("AI"), p.giocatore("B")
    geddon = carta("Armageddon")
    ai[Zona.CAMPO][:] = [carta("Plains") for _ in range(4)] + [cr("Leoni", 2, 1), cr("Angelo", 4, 4)]
    b[Zona.CAMPO][:] = [carta("Forest") for _ in range(4)] + [cr("Orso", 2, 2)]
    assert politiche.spazza(p, "AI", geddon) == ([], 0)
    b[Zona.CAMPO].append(cr("Mammut", 3, 3))  # 6 contro 5: non abbastanza avanti
    assert politiche.spazza(p, "AI", geddon) is None
    b[Zona.CAMPO].pop()
    b[Zona.CAMPO].extend([carta("Mox Emerald"), carta("Sol Ring")])  # a lui restano più fonti di mana
    assert politiche.spazza(p, "AI", geddon) is None


def test_dark_ritual_solo_se_fa_lanciare_qualcosa_e_nella_fase_principale():
    p = p_base("Swamp")
    ai = p.giocatore("AI")
    ai[Zona.CAMPO][:] = [carta("Swamp")]
    ai[Zona.MANO][:] = [carta("Dark Ritual"), carta("Hypnotic Specter")]
    p.fase = Fase.PESCATA
    assert avversaria.rituale_utile(p, "AI") is None  # nella pescata il mana andrebbe perso
    p.fase = Fase.PRINCIPALE_1
    agisci(p, "AI")
    assert lanciata(p) == "Dark Ritual"
    p2 = p_base("Swamp")
    p2.giocatore("AI")[Zona.CAMPO][:] = [carta("Swamp")]
    p2.giocatore("AI")[Zona.MANO][:] = [carta("Dark Ritual"), carta("Savannah Lions")]
    assert avversaria.rituale_utile(p2, "AI") is None  # niente da 3 o più da sbloccare


def test_scavenger_folk_distrugge_il_suo_artefatto_migliore():
    p = p_base("Forest")
    ai, b = p.giocatore("AI"), p.giocatore("B")
    folk = Carta("Scavenger Folk", "Creature — Human", "{G}", 1, 1,
                 "{G}, {T}, Sacrifice Scavenger Folk: Destroy target artifact.")
    ai[Zona.CAMPO][:] = [carta("Forest"), folk]
    b[Zona.CAMPO][:] = [carta("Millstone"), carta("Sol Ring")]
    scelta = politiche.scegli_abilita(p, "AI")
    assert scelta and scelta[0] is folk and scelta[2] == [f"carta:{b[Zona.CAMPO][1].id}"]  # Sol Ring vale di più


# --- Contromagie, mulligan, scarto, Strip Mine --------------------------------------------------------------------

def test_birds_e_acceleratori_anche_tenendo_una_contromagia():
    p = p_base()
    ai = p.giocatore("AI")
    ai[Zona.CAMPO][:] = [carta("Island"), carta("Island")]
    ai[Zona.CAMPO].append(cr("Già in campo", 3, 3))
    ai[Zona.MANO][:] = [carta("Counterspell")]
    p.giocatore("B")[Zona.MANO][:] = [carta("Forest"), carta("Forest")]
    birds = Carta("Birds of Paradise", "Creature — Bird", "{G}", 0, 1, "Flying\n{T}: Add one mana of any color.")
    orso = cr("Orso", 2, 2)
    assert avversaria.lascia_contromagia(p, "AI", birds)
    assert not avversaria.lascia_contromagia(p, "AI", orso)


def _mano_mulligan(carte):
    p = nuova_partita({"AI": [carta("Island") for _ in range(30)], "B": [carta("Forest") for _ in range(30)]},
                      seed=3, mulligan=True)
    p.giocatore("AI")[Zona.MANO][:] = carte
    avversaria.decidi_mulligan(p, "AI")
    return p.mulligan["AI"]


def test_mulligan_tiene_una_terra_con_due_mox():
    tenuta = _mano_mulligan([carta("Island"), carta("Mox Sapphire"), carta("Mox Jet"), carta("Counterspell"),
                             carta("Ancestral Recall"), carta("Serra Angel"), carta("Time Walk")])
    assert tenuta.tenuta and tenuta.fatti == 0
    rifatta = _mano_mulligan([carta("Island"), carta("Mox Sapphire"), carta("Counterspell"), carta("Serra Angel"),
                              carta("Ancestral Recall"), carta("Shivan Dragon"), carta("Time Walk")])
    assert not rifatta.tenuta and rifatta.fatti == 1


def test_con_poche_terre_scarta_una_magia_cara_e_tiene_la_terra():
    p = p_base()
    ai = p.giocatore("AI")
    ai[Zona.CAMPO][:] = [carta("Island"), carta("Island")]
    mano = [carta("Island"), carta("Shivan Dragon"), carta("Savannah Lions")]
    assert avversaria.scelta_automatica(p, "AI", "scarta", mano).nome == "Shivan Dragon"
    ai[Zona.CAMPO][:] = [carta("Island") for _ in range(6)]
    assert avversaria.scelta_automatica(p, "AI", "scarta", mano).nome == "Island"  # con tante terre la terra va


def test_strip_mine_non_la_lascia_indietro_col_mana():
    p = p_base()
    ai, b = p.giocatore("AI"), p.giocatore("B")
    ai[Zona.CAMPO][:] = [carta("Strip Mine"), carta("Island")]
    b[Zona.CAMPO][:] = [carta("Tropical Island"), carta("Forest"), carta("Forest"), carta("Forest")]
    assert politiche.scegli_abilita(p, "AI") is None  # 2 fonti contro 4: Strip Mine resta una terra
    ai[Zona.CAMPO].extend([carta("Island"), carta("Island")])
    scelta = politiche.scegli_abilita(p, "AI")
    assert scelta and scelta[0].nome == "Strip Mine"


# --- Combattimento -------------------------------------------------------------------------------------------------

def test_tiene_a_casa_il_difensore_contro_un_contrattacco_letale():
    p = p_base()
    ai, b = p.giocatore("AI"), p.giocatore("B")
    ai.vita = 4
    muro = cr("Guardiano", 1, 5)
    leoni = cr("Leoni", 2, 1)
    ai[Zona.CAMPO][:] = [muro, leoni]
    b[Zona.CAMPO][:] = [cr("Orso", 2, 2), cr("Ape", 2, 2)]
    # attaccare con tutti lascerebbe passare 4 danni al prossimo turno: il guardiano resta a casa
    assert avversaria._trattieni_difensori(p, "AI", [muro, leoni]) == [leoni]
    ai.vita = 5
    assert avversaria._trattieni_difensori(p, "AI", [muro, leoni]) == [muro, leoni]
    ai.vita = 1  # a casa tutti e due bloccano entrambi gli attaccanti: nessuno attacca
    assert avversaria._trattieni_difensori(p, "AI", [muro, leoni]) == []
    b[Zona.CAMPO].append(cr("Lupo", 2, 2))  # tre attaccanti: morirebbe comunque, tanto vale attaccare
    assert avversaria._trattieni_difensori(p, "AI", [muro, leoni]) == [muro, leoni]


# --- Ricerca ---------------------------------------------------------------------------------------------------------

@pytest.fixture
def con_ricerca():
    prima = ricerca.attiva
    ricerca.attiva = True
    yield
    ricerca.attiva = prima


def test_la_ricerca_sceglie_l_opzione_che_vince(con_ricerca):
    p = p_base()

    def applica(copia, opzione):
        if opzione == "vinci":
            azioni.modifica_vita(copia, "B", -20, "(prova)")
            azioni.azioni_di_stato(copia)
    assert ricerca.scegli(p, "AI", ["niente", "vinci"], applica) == 1
    assert ricerca.scegli(p, "AI", ["vinci", "niente"], applica) == 0


def test_la_ricerca_tiene_la_scelta_delle_regole_se_le_altre_non_sono_nettamente_migliori(con_ricerca):
    p = p_base()
    assert ricerca.scegli(p, "AI", ["regole", "uguale"], lambda copia, o: None) == 0


def test_la_ricerca_non_tocca_la_partita_vera_ed_e_ripetibile(con_ricerca):
    p = p_base()
    p.giocatore("AI")[Zona.CAMPO][:] = [cr("Leoni", 2, 1)]
    p.giocatore("B")[Zona.CAMPO][:] = [cr("Orso", 2, 2)]
    prima, eventi = pickle.dumps(p), len(p.registro.eventi)
    scelte = [ricerca.scegli(p, "AI", ["a", "b"], lambda copia, o: copia.giocatore("B").__setattr__("vita", 1)
                             if o == "b" else None) for _ in range(2)]
    assert scelte[0] == scelte[1] == 1
    assert len(p.registro.eventi) == eventi and pickle.dumps(p) == prima


def test_nelle_prove_non_conosce_le_carte_nascoste():
    """La copia immaginata ha le stesse carte, ma mano avversaria e grimori rimescolati (stesso numero)."""
    import random
    p = p_base()
    b = p.giocatore("B")
    b[Zona.MANO][:] = [carta("Lightning Bolt"), carta("Lightning Bolt")]
    dati = ricerca._copia(p)
    viste = set()
    for seme in range(30):
        copia = ricerca._immagina(dati, "AI", random.Random(seme))
        cb = copia.giocatore("B")
        assert len(cb[Zona.MANO]) == 2 and len(cb[Zona.GRIMORIO]) == len(b[Zona.GRIMORIO])
        assert copia.scelte_manuali == set()
        viste.add(tuple(sorted(c.nome for c in cb[Zona.MANO])))
    assert len(viste) > 1  # i Bolt veri non sono sempre in mano: la sua mano non la conosce
    assert [c.nome for c in b[Zona.MANO]] == ["Lightning Bolt", "Lightning Bolt"]  # la partita vera non cambia


def test_attacco_e_blocchi_con_ricerca_restano_legali(con_ricerca):
    p = p_base()
    ai, b = p.giocatore("AI"), p.giocatore("B")
    ai[Zona.CAMPO][:] = [cr("Leoni", 2, 1), cr("Orso", 2, 2)]
    b[Zona.CAMPO][:] = [cr("Muro", 0, 4), cr("Ape", 2, 3)]
    b.vita = 3
    azioni.passa_fase(p)  # combattimento
    assert p.fase == Fase.COMBATTIMENTO
    attaccanti = avversaria.attacco_da_esperta(p, "AI")
    assert {c.id for c in attaccanti} <= {c.id for c in ai[Zona.CAMPO]}
    combattimento.dichiara_attaccanti(p, "AI", attaccanti, avversaria.scegli_bande(attaccanti))
    if attaccanti:
        p.priorita = 1
        azioni.passa_priorita(p, "B")
        azioni.passa_priorita(p, "AI")
        assert combattimento.deve_dichiarare_bloccanti(p, "B")
        blocchi = avversaria.blocchi_da_esperta(p, "B")
        combattimento.dichiara_bloccanti(p, "B", blocchi)  # legali: altrimenti solleverebbe AzioneIllegale
