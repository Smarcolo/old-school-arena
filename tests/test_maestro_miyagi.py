"""Il Maestro consiglia all'umano la mossa dell'avversaria esperta, senza cambiare la partita."""
import pickle

from app.ai import maestro
from app.engine.stato import Carta, nuova_partita
from app.engine.zone import Zona


def terra(nome, colore):
    return Carta(nome, f"Basic Land — {nome}", "", None, None, f"({{T}}: Add {{{colore}}}.)")


def test_il_maestro_consiglia_il_bolt_letale_e_non_tocca_la_partita():
    p = nuova_partita({"Tu": [terra("Mountain", "R") for _ in range(30)],
                       "AI": [terra("Island", "U") for _ in range(30)]}, seed=5)
    p.turno = 5
    tu = p.giocatore("Tu")
    tu[Zona.CAMPO][:] = [terra("Mountain", "R")]
    tu[Zona.MANO][:] = [Carta("Lightning Bolt", "Instant", "{R}", None, None, "Lightning Bolt deals 3 damage to any target.")]
    tu.terre_giocate_nel_turno = 1
    p.giocatore("AI").vita = 3
    prima = pickle.dumps(p)
    r = maestro.consiglio(p, "Tu")
    assert "Lightning Bolt" in r["mossa"] and r["perche"]
    assert pickle.dumps(p) == prima  # la partita vera non cambia


def test_il_maestro_nel_turno_avversario():
    p = nuova_partita({"Tu": [terra("Mountain", "R") for _ in range(30)],
                       "AI": [terra("Island", "U") for _ in range(30)]}, seed=5)
    p.attivo = p.priorita = 1
    assert maestro.consiglio(p, "Tu")["mossa"] == "Adesso tocca all'avversaria."


def test_l_allenatore_prova_le_mosse_e_mette_prima_il_bolt_letale():
    p = nuova_partita({"Tu": [terra("Mountain", "R") for _ in range(30)],
                       "AI": [terra("Island", "U") for _ in range(30)]}, seed=5)
    p.turno = 5
    tu = p.giocatore("Tu")
    tu[Zona.CAMPO][:] = [terra("Mountain", "R")]
    tu[Zona.MANO][:] = [Carta("Lightning Bolt", "Instant", "{R}", None, None, "Lightning Bolt deals 3 damage to any target.")]
    tu.terre_giocate_nel_turno = 1
    p.giocatore("AI").vita = 3
    prima = pickle.dumps(p)
    r = maestro.allenatore(p, "Tu", {"Counterspell": 2})
    assert pickle.dumps(p) == prima  # la partita vera (e il suo caso) non cambiano
    migliore = r["opzioni"][0]
    assert "Lightning Bolt" in migliore["mossa"] and migliore["comando"] == "gioca Lightning Bolt su avversaria"
    assert "Vinci" in migliore["esito"] and migliore["lezione"]
    assert "Counterspell" in r["situazione"]  # lo storico delle partite precedenti
    from app.regia import esegui_comando
    esegui_comando(p, "Tu", "AI", migliore["comando"])  # il pulsante «Fai questa mossa» funziona
    assert p.vincitore == "Tu"


def test_l_allenatore_negli_attacchi():
    p = nuova_partita({"Tu": [terra("Forest", "G") for _ in range(30)],
                       "AI": [terra("Island", "U") for _ in range(30)]}, seed=5)
    p.turno = 5
    tu = p.giocatore("Tu")
    orso = Carta("Grizzly Bears", "Creature — Bear", "{1}{G}", 2, 2)
    orso.entrata_nel_turno = 1
    tu[Zona.CAMPO][:] = [orso]
    from app.engine import azioni, combattimento
    azioni.passa_priorita(p, "Tu")  # dalla fase principale al combattimento: tocca dichiarare gli attaccanti
    azioni.passa_priorita(p, "AI")
    assert combattimento.deve_dichiarare_attaccanti(p, "Tu")
    r = maestro.allenatore(p, "Tu")
    mosse = [o["mossa"] for o in r["opzioni"]]
    assert any("Attacca con Grizzly Bears" in m for m in mosse) and "Non attaccare" in mosse
    assert r["opzioni"][0]["comando"] in ("attacca con " + orso.id, "non attacco")


def test_l_analisi_trova_l_errore_e_il_dojo_lo_ricorda(tmp_path, monkeypatch):
    """Bolt sull'elfo quando l'avversaria era a 3 vita: l'analisi dice che era meglio in faccia, e il Dojo se lo
    ricorda (la volta dopo lo segnala accanto al consiglio)."""
    from app import dojo
    monkeypatch.setattr(dojo, "DATI", tmp_path)
    dojo.dimentica_cache()
    p = nuova_partita({"Tu": [terra("Mountain", "R") for _ in range(30)],
                       "AI": [terra("Island", "U") for _ in range(30)]}, seed=5)
    p.turno = 5
    tu, ai = p.giocatore("Tu"), p.giocatore("AI")
    tu[Zona.CAMPO][:] = [terra("Mountain", "R")]
    bolt = Carta("Lightning Bolt", "Instant", "{R}", None, None, "Lightning Bolt deals 3 damage to any target.")
    tu[Zona.MANO][:] = [bolt]
    tu.terre_giocate_nel_turno = 1
    elfo = Carta("Llanowar Elves", "Creature — Elf", "{G}", 1, 1)
    ai[Zona.CAMPO][:] = [elfo]
    ai.vita = 3
    risultato = maestro.analizza_partita([(p, f"gioca lightning bolt su {elfo.id}")], "Tu", impara=True)
    assert risultato["decisioni"] == 1 and risultato["errori"]
    # «Rivedi la partita»: il momento con il tavolo, la tua mossa e quella che vinceva (qui: Bolt in faccia vince sempre)
    (momento,) = risultato["momenti"]
    assert momento["errore"] and momento["vita"] == [20, 3] and momento["campo_avversaria"] == ["Llanowar Elves (1/1)"]
    assert momento["vinte_meglio"] == momento["prove"] > momento["vinte_fatto"] and risultato["svolta"] == 0
    # la stessa analisi insegna a Maestro e avversaria: con l'avversaria a 3 vita il Bolt in faccia rende di più
    from app.ai import esperienza
    faccia = esperienza.valore("gioca Lightning Bolt sull'avversario")[1]
    assert faccia > 0 > esperienza.valore("gioca Lightning Bolt su una creatura avversaria")[1]
    errore = risultato["errori"][0]
    assert "Lightning Bolt" in errore["meglio"] and "avversaria" in errore["meglio"]
    assert errore["chiave"] == "Lightning Bolt" and "Llanowar Elves" in errore["fatto"]
    for _ in range(2):
        dojo.salva_analisi(risultato, {"esito": "persa"})
    dojo.dimentica_cache()
    assert dojo.riassunto()["errori_ricorrenti"][0]["chiave"] == "Lightning Bolt"
    assert "hai già sbagliato 2 volte" in maestro._ricordo("Lightning Bolt")
    dojo.registra_carte({"Wrath of God": 3})
    assert "Wrath of God" in dojo.carte_frequenti()
    dojo.dimentica_cache()


def test_una_mossa_buona_non_e_un_errore():
    p = nuova_partita({"Tu": [terra("Mountain", "R") for _ in range(30)],
                       "AI": [terra("Island", "U") for _ in range(30)]}, seed=5)
    p.turno = 5
    tu = p.giocatore("Tu")
    tu[Zona.CAMPO][:] = [terra("Mountain", "R")]
    tu[Zona.MANO][:] = [Carta("Lightning Bolt", "Instant", "{R}", None, None, "Lightning Bolt deals 3 damage to any target.")]
    tu.terre_giocate_nel_turno = 1
    p.giocatore("AI").vita = 3
    assert maestro.analizza_partita([(p, "gioca lightning bolt su avversaria")], "Tu")["errori"] == []


def test_il_maestro_da_il_comando_anche_nel_mulligan():
    p = nuova_partita({"Tu": [terra("Mountain", "R") for _ in range(30)],
                       "AI": [terra("Island", "U") for _ in range(30)]}, seed=5, mulligan=True)
    r = maestro.allenatore(p, "Tu")
    assert r["opzioni"][0]["comando"] in ("tengo", "mulligan")  # 7 terre: mulligan
    assert r["opzioni"][0]["comando"] == "mulligan"
