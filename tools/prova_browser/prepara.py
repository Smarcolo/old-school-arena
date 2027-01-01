"""Prepara situazioni di gioco vere (motore e carte del database) e le salva come incontri nella copia dei dati
indicata da OSA_DATI (MAI la cartella data/ vera). Stampa in JSON gli id degli incontri, uno per scenario.
Si lancia dalla cartella dell'app; istruzioni complete nel CLAUDE.md («Prova nel browser»)."""
import json
import os
import sys

sys.path.insert(0, os.getcwd())  # la cartella dell'app

from app.cards import database  # noqa: E402
from app.config import DATI  # noqa: E402
from app.engine import azioni, combattimento  # noqa: E402
from app.engine.stato import Fase  # noqa: E402
from app.engine.zone import Zona  # noqa: E402
from app.incontro import Incontro, Lista  # noqa: E402
from app.regia import avanza  # noqa: E402
from app.salvataggio import Archivio  # noqa: E402

UMANO, AI = "Tu", "Avversaria"
assert "OSA_DATI" in os.environ, "imposta OSA_DATI su una COPIA della cartella data/"
conn = database.connetti(str(DATI / "carte.sqlite"))
archivio = Archivio()


def c(nome, tappata=False):
    carta = database.cerca(conn, nome)
    assert carta is not None, nome
    carta.entrata_nel_turno = 0
    carta.tappata = tappata
    return carta


def incontro(nome_scenario, di_turno, mio_campo, suo_campo, mia_mano=(), sua_mano=(), fase=Fase.PRINCIPALE_1):
    lista = Lista({"Island": 60}, {})
    inc = Incontro([UMANO, AI], {UMANO: lista, AI: lista}, database.CostruttoreMazzi(),
                   opzioni={"mana_burn": False, "mulligan": True}, scelte_manuali={UMANO}, avversaria=nome_scenario)
    p = inc.partita
    p.mulligan = {}
    p.scelte_manuali = {UMANO}
    i = 0 if di_turno == UMANO else 1
    p.turno, p.fase, p.attivo, p.priorita, p.passaggi = 3, fase, i, i, 0
    for g, campo, mano in ((p.giocatore(UMANO), mio_campo, mia_mano), (p.giocatore(AI), suo_campo, sua_mano)):
        g[Zona.MANO].clear()
        g[Zona.CAMPO].clear()
        g[Zona.CAMPO].extend(campo)
        g[Zona.MANO].extend(c(n) for n in mano)
        g.terre_giocate_nel_turno = 1
    return inc


def salva(inc, avanza_ora=False):
    if avanza_ora:
        avanza(inc.partita, UMANO, AI)
    archivio.salva("incontro", inc.id, inc, f"PROVA {inc.avversaria}")
    return inc.id


scenari = {}

# 1. Il Disco dell'avversaria: tu hai un campo grosso, lei il Disco pronto. Tu premi «Fine turno».
scenari["disco_ai"] = salva(incontro(
    "disco_ai", UMANO,
    [c("Plains"), c("Plains"), c("Plains"), c("Serra Angel"), c("Hill Giant"), c("Millstone"), c("Mox Pearl")],
    [c("Mountain"), c("Mountain"), c("Mountain"), c("Nevinyrral's Disk")]))

# 2. Il tuo Disco: lo attivi tu dal tavolo.
scenari["disco_tu"] = salva(incontro(
    "disco_tu", UMANO,
    [c("Island"), c("Island"), c("Nevinyrral's Disk")],
    [c("Mountain"), c("Serra Angel"), c("Hill Giant"), c("Sol Ring")]))

# 3. Attacchi tu con due creature, l'avversaria ha Maze of Ith.
scenari["maze_ai"] = salva(incontro(
    "maze_ai", UMANO,
    [c("Plains"), c("Plains"), c("Forest"), c("Serra Angel"), c("Grizzly Bears")],
    [c("Mountain"), c("Mountain"), c("Maze of Ith")]))

# 4. Ti attacca l'avversaria, tu hai Maze of Ith (la regia ti ferma dopo la dichiarazione degli attaccanti).
scenari["maze_tu"] = salva(incontro(
    "maze_tu", AI,
    [c("Mountain"), c("Mountain"), c("Maze of Ith")],
    [c("Plains"), c("Plains"), c("Serra Angel"), c("Hill Giant")]), avanza_ora=True)

# 5. Field of Dreams con Mox Sapphire e Fellwar Stone, avversaria con Underground Sea e Volcanic Island.
scenari["field"] = salva(incontro(
    "field", UMANO,
    [c("Mox Sapphire"), c("Fellwar Stone"), c("Library of Alexandria")],
    [c("Underground Sea"), c("Volcanic Island")], mia_mano=["Field of Dreams"]))

# 6. L'avversaria lancia Sedge Troll con Sol Ring e Chaos Orb in campo; tu hai Disenchant e una Plains.
scenari["disenchant"] = salva(incontro(
    "disenchant", AI,
    [c("Plains"), c("Plains"), c("Island")],
    [c("Badlands"), c("Swamp"), c("Mountain"), c("Sol Ring"), c("Chaos Orb")],
    mia_mano=["Disenchant"], sua_mano=["Sedge Troll"]), avanza_ora=True)

# 7. Stessa giocata, ma tu hai Lightning Bolt: quella sì è una risposta sensata.
scenari["bolt"] = salva(incontro(
    "bolt", AI,
    [c("Mountain"), c("Mountain")],
    [c("Badlands"), c("Swamp"), c("Mountain"), c("Sol Ring"), c("Chaos Orb")],
    mia_mano=["Lightning Bolt"], sua_mano=["Sedge Troll"]), avanza_ora=True)

# 8. Partita a metà, tavolo pieno (per l'impaginazione): tante carte in campo, 7 in mano.
pieno = incontro(
    "pieno", UMANO,
    [c("Serra Angel"), c("Mox Sapphire"), c("Fellwar Stone", tappata=True), c("Millstone"), c("Field of Dreams"),
     c("Tundra"), c("Tundra", tappata=True), c("Underground Sea"), c("City of Brass"), c("Mishra's Factory"),
     c("Library of Alexandria"), c("Island")],
    [c("Hypnotic Specter"), c("Sedge Troll"), c("Sol Ring"), c("Chaos Orb"), c("Nevinyrral's Disk"),
     c("Badlands"), c("Swamp"), c("Underground Sea", tappata=True), c("Maze of Ith"), c("Volcanic Island"), c("Swamp")],
    mia_mano=["Counterspell", "Disenchant", "Swords to Plowshares", "Ancestral Recall", "Moat", "Balance", "Tundra"])
pieno.partita.giocatore(AI).vita = 13
pieno.partita.giocatore(UMANO).vita = 9
for nome in ("Lightning Bolt", "Stone Rain", "Sinkhole"):
    pieno.partita.giocatore(AI)[Zona.CIMITERO].append(c(nome))
scenari["pieno"] = salva(pieno)

# 9. Vittoria: l'avversaria è a 3 vite, tu hai Lightning Bolt e una Mountain.
vittoria = incontro("vittoria", UMANO, [c("Mountain")], [c("Swamp")], mia_mano=["Lightning Bolt"])
vittoria.partita.giocatore(AI).vita = 3
scenari["vittoria"] = salva(vittoria)

# 10. Sconfitta: sei a 2 vite e l'avversaria, nel suo turno, ha Lightning Bolt e una Mountain.
sconfitta = incontro("sconfitta", AI, [c("Island")], [c("Mountain")], sua_mano=["Lightning Bolt"])
sconfitta.partita.giocatore(UMANO).vita = 2
scenari["sconfitta"] = salva(sconfitta, avanza_ora=True)

# 11. Annulla mossa: tuo turno, Lightning Bolt in mano, l'avversaria a 20 vite con un Grizzly Bears.
scenari["annulla"] = salva(incontro("annulla", UMANO, [c("Mountain"), c("Mountain")], [c("Forest"), c("Grizzly Bears")],
                                    mia_mano=["Lightning Bolt", "Lightning Bolt"]))

# 12. Regrowth: due Forest e tre carte nel tuo cimitero.
regrowth = incontro("regrowth", UMANO, [c("Forest"), c("Forest")], [c("Swamp")], mia_mano=["Regrowth"])
for nome in ("Ancestral Recall", "Lightning Bolt", "Island"):
    regrowth.partita.giocatore(UMANO)[Zona.CIMITERO].append(c(nome))
scenari["regrowth"] = salva(regrowth)

# 13. Recall con X=1: quattro Island, due carte in mano oltre a Recall, Time Walk e Ancestral nel cimitero.
recall = incontro("recall", UMANO, [c("Island"), c("Island"), c("Island"), c("Island")], [c("Swamp")],
                  mia_mano=["Recall", "Grizzly Bears", "Plains"])
for nome in ("Time Walk", "Ancestral Recall", "Swamp"):
    recall.partita.giocatore(UMANO)[Zona.CIMITERO].append(c(nome))
scenari["recall"] = salva(recall)

# 14. Sylvan Library: è il tuo mantenimento, alla pescata scatta Sylvan (grimorio con carte diverse).
sylvan = incontro("sylvan", UMANO, [c("Forest"), c("Sylvan Library")], [c("Swamp")], fase=Fase.MANTENIMENTO)
grimorio = sylvan.partita.giocatore(UMANO)[Zona.GRIMORIO]
grimorio[-3:] = [c("Lightning Bolt"), c("Serra Angel"), c("Black Lotus")]  # la cima è in fondo alla lista
scenari["sylvan"] = salva(sylvan)

# 15. Veleno: tu hai 7 segnalini veleno, l'avversaria 3 (si vedono nelle schede dei giocatori).
veleno = incontro("veleno", UMANO, [c("Swamp"), c("Pit Scorpion")], [c("Forest"), c("Marsh Viper")])
veleno.partita.giocatore(UMANO).veleno = 7
veleno.partita.giocatore(AI).veleno = 3
scenari["veleno"] = salva(veleno)

# 16. Time Vault tappato: finisce il turno dell'avversaria e ti chiede se salti il turno per stapparlo.
vault = incontro("vault", AI, [c("Island"), c("Time Vault", tappata=True)], [c("Swamp")], fase=Fase.FINALE)
scenari["vault"] = salva(vault, avanza_ora=True)

# 17. Serpent Generator con quattro Island: lo attivi e compare la pedina Snake (senza immagine).
serpente = incontro("serpente", UMANO, [c("Island"), c("Island"), c("Island"), c("Island"), c("Serpent Generator")],
                    [c("Swamp")])
scenari["serpente"] = salva(serpente)

# 19. Mishra's Factory in risposta: l'avversaria lancia Sedge Troll, tu tocchi la Factory nel riquadro «Puoi lanciare
# ora» e il menu delle abilità deve comparire accanto alla Factory sul tavolo (non dove stava il riquadro).
scenari["mishra"] = salva(incontro(
    "mishra", AI,
    [c("Island"), c("Plains"), c("Mishra's Factory")],
    [c("Badlands"), c("Swamp"), c("Mountain")],
    sua_mano=["Sedge Troll"]), avanza_ora=True)

# 18. Sideboard: la partita 1 è appena finita (vinta da te); mazzo e sideboard veri da scambiare con «−» e «+».
mazzo = {"Island": 16, "Plains": 4, "Counterspell": 4, "Mox Pearl": 1, "Serra Angel": 2, "Swords to Plowshares": 4}
side = {"Disenchant": 3, "Tranquility": 2, "Serra Angel": 1}
sideboard = Incontro([UMANO, AI], {UMANO: Lista(mazzo, side), AI: Lista({"Swamp": 31}, {})}, database.CostruttoreMazzi(),
                     opzioni={"mana_burn": False, "mulligan": False}, scelte_manuali={UMANO}, avversaria="sideboard")
sideboard.partita.vincitore = UMANO
sideboard.registra_esito()
scenari["sideboard"] = salva(sideboard)

# 20. Jade Statue (2026-11-21, «jade statue non va ancora»): il tuo turno, principale 1, la statua e quattro terre.
# «Vai al combattimento», tocchi la statua (si anima 3/6), la ritocchi per l'attacco, «Attacca».
scenari["statua"] = salva(incontro(
    "statua", UMANO,
    [c("Plains"), c("Plains"), c("Plains"), c("Plains"), c("Jade Statue")],
    [c("Swamp"), c("Swamp"), c("Grizzly Bears")]))
# 21. La statua in difesa: lei ha appena attaccato con Grizzly Bears, tocca a te prima dei blocchi.
difesa = incontro("statua_difesa", AI, [c("Plains"), c("Plains"), c("Plains"), c("Jade Statue")],
                  [c("Swamp"), c("Swamp"), c("Grizzly Bears")], fase=Fase.COMBATTIMENTO)
combattimento.inizia(difesa.partita)
combattimento.dichiara_attaccanti(difesa.partita, AI, [difesa.partita.giocatore(AI)[Zona.CAMPO][2]])
difesa.partita.priorita, difesa.partita.passaggi = 0, 1
scenari["statua_difesa"] = salva(difesa)

# 22. Paga il mana (2026-11-28, «voglio selezionare io il mana»): Serra Angel in mano, Library of Alexandria, Black Lotus,
# Sol Ring e terre. Tocchi Serra Angel: si apre «Paga il mana» senza Library segnata; scegli Lotus bianco + Sol Ring.
scenari["mana"] = salva(incontro(
    "mana", UMANO,
    [c("Plains"), c("Plains"), c("Island"), c("Library of Alexandria"), c("Black Lotus"), c("Sol Ring")],
    [c("Swamp")], mia_mano=["Serra Angel", "Wrath of God"]))
# 23. Balance dell'avversaria (2026-11-28, «quando fa Balance devo poter rispondere con un instant»): tu hai solo
# Disenchant, lei un Mox Pearl. Il riquadro deve proporre Disenchant.
scenari["balance"] = salva(incontro(
    "balance", AI,
    [c("Plains"), c("Plains"), c("Plains"), c("Plains"), c("Plains"), c("Plains")],
    [c("Plains"), c("Plains"), c("Mox Pearl")],
    mia_mano=["Disenchant", "Plains", "Plains", "Plains", "Plains"], sua_mano=["Balance"]), avanza_ora=True)

# 24. Black Lotus per due magie (2026-11-28, «voglio usarli per 2 magie distinte»): Prodigal Sorcerer con Lotus e due
# Plains, poi Ancestral Recall con il blu rimasto nella riserva.
scenari["lotus"] = salva(incontro(
    "lotus", UMANO, [c("Plains"), c("Plains"), c("Black Lotus")], [c("Swamp")],
    mia_mano=["Prodigal Sorcerer", "Ancestral Recall"]))

# 25. Mono Blue (2026-12-22): Ashnod's Transmogrant sulla sua Serra Angel, poi Steal Artifact per rubarla, poi Diamond
# Valley per sacrificarla (5 vite).
scenari["mono_blue"] = salva(incontro(
    "mono_blue", UMANO,
    [c("Island"), c("Island"), c("Island"), c("Island"), c("Diamond Valley"), c("Ashnod's Transmogrant"), c("Grizzly Bears")],
    [c("Swamp"), c("Serra Angel"), c("Mox Jet")], mia_mano=["Steal Artifact"]))

# 26. Old Man of the Sea e Amnesia (2026-12-22): prendi Hypnotic Specter, lancia Amnesia, poi «Fine turno»: al tuo
# prossimo stap due pulsanti, resta tappato o stappa.
scenari["vecchio"] = salva(incontro(
    "vecchio", UMANO, [c("Island") for _ in range(6)] + [c("Old Man of the Sea")],
    [c("Swamp"), c("Hypnotic Specter"), c("Serra Angel", tappata=True)], mia_mano=["Amnesia"],
    sua_mano=["Swamp", "Juzám Djinn", "Terror"]))

# 27. Bersagli e scelte sempre toccando la carta (2026-12-24): Relic Barrier, Chaos Orb, Atog, Millstone, poi Rukh Egg
# da sacrificare; Balance (scelte tra carte in campo e in mano) e Demonic Tutor (pop-up del grimorio).
scenari["bersagli"] = salva(incontro(
    "bersagli", UMANO, [c("Island"), c("Island"), c("Island"), c("Relic Barrier"), c("Chaos Orb"), c("Atog"),
                        c("Millstone"), c("Mox Pearl"), c("Rukh Egg"), c("Diamond Valley")],
    [c("Swamp"), c("Sol Ring"), c("Serra Angel")]))
scenari["scelte"] = salva(incontro(
    "scelte", UMANO, [c("Plains"), c("Plains"), c("Plains"), c("Swamp"), c("Swamp"), c("Swamp"), c("Serra Angel"), c("Grizzly Bears")],
    [c("Plains"), c("Hill Giant")], mia_mano=["Balance", "Demonic Tutor", "Terror"]))

# 28. L'avversaria bersaglia uno dei tuoi tre Serendib Efreet: si deve capire quale (2026-12-24).
tiro = incontro("tiro", AI, [c("Island"), c("Serendib Efreet"), c("Serendib Efreet"), c("Serendib Efreet"), c("Mox Pearl")],
                [c("Island"), c("Island"), c("Island")], mia_mano=["Counterspell"], sua_mano=["Psionic Blast"])
_p = tiro.partita
azioni.lancia(_p, AI, _p.giocatore(AI)[Zona.MANO][0], [f"carta:{_p.giocatore(UMANO)[Zona.CAMPO][2].id}"])
scenari["tiro"] = salva(tiro, avanza_ora=True)

# 29. Fase finale dell'avversaria con Winter Orb: il pulsante «Tappa Winter Orb» (2026-12-25).
scenari["winter_orb"] = salva(incontro(
    "winter_orb", AI, [c("Plains", tappata=True), c("Plains", tappata=True), c("Island", tappata=True), c("Winter Orb"), c("Relic Barrier")],
    [c("Swamp")], fase=Fase.FINALE), avanza_ora=True)

# 30. Mazzo «Occhio per Occhio» (2027-01-01): Lightning Bolt poi Fork (bersaglio nuovo toccandolo), monete di Mijae Djinn e
# Bottle of Suleiman.
scenari["fork"] = salva(incontro(
    "fork", UMANO, [c("Mountain") for _ in range(7)] + [c("Mijae Djinn"), c("Bottle of Suleiman")],
    [c("Grizzly Bears"), c("Plains")], mia_mano=["Lightning Bolt", "Fork"]))

# Fireball divisa: 2 danni all'avversaria e 2 all'orso = 6 mana su 7
scenari["fireball"] = salva(incontro(
    "fireball", UMANO, [c("Mountain") for _ in range(7)], [c("Grizzly Bears"), c("Grizzly Bears"), c("Plains")],
    mia_mano=["Fireball"]))

print(json.dumps(scenari))
