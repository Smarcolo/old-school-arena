"""Gioca le situazioni preparate sul tavolo vero, in un browser vero: «ipad» = WebKit (motore di Safari) con schermo
e tocco di iPad, «pc» = Chromium con mouse. Uso: prova.py <ipad|pc> <scenari.json> <cartella screenshot>"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

MODO, SCENARI, CARTELLA = sys.argv[1], json.loads(Path(sys.argv[2]).read_text()), Path(sys.argv[3])
CARTELLA.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8765/index.html?incontro="
AVANTI = ["Continua", "Vai ai blocchi", "Vai ai danni", "Lascia risolvere", "Avanti", "Passa al mio turno",
          "Nessun blocco"]
esiti = []


def tocca(loc):
    loc.tap() if MODO == "ipad" else loc.click()


def attendi(page):
    page.wait_for_function("() => typeof inAttesa !== 'undefined' && !inAttesa && partita !== null")
    page.wait_for_timeout(250)


def stato(page):
    return page.evaluate("() => partita")


def bottone(page, testo):
    """Il pulsante visibile con quel testo: prima nel riquadro in primo piano, poi nelle barre (come farebbe una persona)."""
    for zona in ("#giocata-avversaria:not([hidden]) button", "#barra-combattimento:not([hidden]) button", "#azioni-vicine:not([hidden]) button",
                 "#azioni-vicine button"):
        b = page.locator(zona, has_text=testo)
        if b.count() and b.first.is_visible():
            return b.first
    return page.locator("#azioni-vicine button", has_text=testo).first


def avanti_finche(page, condizione, massimo=15):
    for _ in range(massimo):
        if condizione(stato(page)):
            return True
        for t in AVANTI:
            b = bottone(page, t)
            if b.count() and b.is_visible():
                tocca(b)
                attendi(page)
                break
        else:
            return condizione(stato(page))
    return condizione(stato(page))


def carta(page, zona, nome):
    return page.locator(f"#{zona} .carta[data-carta=\"{nome}\"]").first


def nomi(campo):
    return [c["nome"] for c in campo]


def controlla(nome, ok, dettaglio=""):
    esiti.append((nome, bool(ok), dettaglio))


def apri(page, scenario):
    page.goto(BASE + SCENARI[scenario])
    page.wait_for_selector("#turno:not([hidden])")
    attendi(page)


with sync_playwright() as pw:
    if MODO == "ipad":
        browser = pw.webkit.launch()
        contesto = browser.new_context(**pw.devices["iPad Pro 11 landscape"])
    else:
        browser = pw.chromium.launch()
        contesto = browser.new_context(viewport={"width": 1366, "height": 768})
    page = contesto.new_page()
    errori_js = []
    page.on("pageerror", lambda e: errori_js.append(str(e)))

    # 1. Disco dell'avversaria: premi «Fine turno», lei lo fa saltare
    apri(page, "disco_ai")
    tocca(bottone(page, "Fine turno"))
    attendi(page)
    saltato = avanti_finche(page, lambda s: any("Nevinyrral's Disk distrugge" in e for e in s["eventi"]))
    s = stato(page)
    page.screenshot(path=str(CARTELLA / "1_disco_ai.png"))
    controlla("Disco dell'avversaria: salta", saltato)
    controlla("Disco dell'avversaria: il tuo campo resta con le sole terre",
              not [c for c in s["giocatori"][0]["campo"] if "Land" not in c["tipo"]], nomi(s["giocatori"][0]["campo"]))

    # 2. Il tuo Disco: lo tocchi e lo attivi
    apri(page, "disco_tu")
    disco = carta(page, "tu", "Nevinyrral's Disk")
    controlla("Il tuo Disco è illuminato (giocabile)", "giocabile" in (disco.get_attribute("class") or ""))
    tocca(disco)
    attendi(page)
    if page.locator("#menu-carta:not([hidden]) button").count():  # menu, se ci sono più voci
        page.screenshot(path=str(CARTELLA / "2_disco_menu.png"))
        tocca(page.locator("#menu-carta button", has_text="Destroy all").first)
        attendi(page)
    avanti_finche(page, lambda s: not s["pila"])
    s = stato(page)
    page.screenshot(path=str(CARTELLA / "2_disco_tu.png"))
    controlla("Il tuo Disco: distrugge le creature e il Sol Ring avversari",
              nomi(s["giocatori"][1]["campo"]) == ["Mountain"], nomi(s["giocatori"][1]["campo"]))

    # 3. Attacchi con Serra Angel e Grizzly Bears, l'avversaria usa Maze of Ith
    apri(page, "maze_ai")
    for n in ("Serra Angel", "Grizzly Bears"):
        tocca(carta(page, "tu", n))
        attendi(page)
        if page.locator("#menu-carta:not([hidden])").count():
            tocca(page.locator("#menu-carta button", has_text="Attacca").first)
            attendi(page)
    page.screenshot(path=str(CARTELLA / "3_maze_ai_scelti.png"))
    tocca(bottone(page, "Attacca con 2"))
    attendi(page)
    finito = avanti_finche(page, lambda s: s["fase"] not in ("combattimento",) and s["turno"] == 3
                           and any("Maze of Ith:" in e for e in s["eventi"]) or s["fase"] == "principale 2")
    s = stato(page)
    page.screenshot(path=str(CARTELLA / "3_maze_ai.png"))
    controlla("Maze dell'avversaria: la usa sul Serra Angel", any("Maze of Ith: Serra Angel" in e for e in s["eventi"]),
              [e for e in s["eventi"] if "Maze" in e or "vita" in e][:4])
    controlla("Maze dell'avversaria: prende solo i 2 danni dell'orso", s["giocatori"][1]["vita"] == 18,
              s["giocatori"][1]["vita"])

    # 4. Ti attaccano Serra Angel e Hill Giant: tocchi Maze, poi il Serra Angel
    apri(page, "maze_tu")
    maze = carta(page, "tu", "Maze of Ith")
    controlla("La tua Maze è illuminata durante l'attacco", "giocabile" in (maze.get_attribute("class") or ""))
    tocca(maze)
    attendi(page)
    if page.locator("#menu-carta:not([hidden])").count():
        tocca(page.locator("#menu-carta button", has_text="Untap").first)
        attendi(page)
    page.screenshot(path=str(CARTELLA / "4_maze_mirino.png"))
    validi = page.locator("#avversaria .carta.bersaglio-valido")
    controlla("Maze: evidenziati solo i due attaccanti", sorted(validi.evaluate_all("l => l.map(e => e.dataset.carta)"))
              == ["Hill Giant", "Serra Angel"], validi.evaluate_all("l => l.map(e => e.dataset.carta)"))
    tocca(carta(page, "avversaria", "Serra Angel"))
    attendi(page)
    avanti_finche(page, lambda s: s["fase"] != "combattimento")
    s = stato(page)
    page.screenshot(path=str(CARTELLA / "4_maze_tu.png"))
    controlla("La tua Maze: prendi solo i 3 danni del gigante", s["giocatori"][0]["vita"] == 17, s["giocatori"][0]["vita"])

    # 5. Field of Dreams senza mana bianco
    apri(page, "field")
    tocca(carta(page, "mano", "Field of Dreams"))
    attendi(page)
    messaggio = page.locator("#messaggio").inner_text()
    page.screenshot(path=str(CARTELLA / "5_field.png"))
    controlla("Field of Dreams: il messaggio dice che manca il bianco", "mana bianco" in messaggio, messaggio)

    # 6. L'avversaria lancia Sedge Troll (ha Sol Ring e Chaos Orb): il riquadro non propone Disenchant
    apri(page, "disenchant")
    riquadro = page.locator("#giocata-avversaria:not([hidden])")
    page.screenshot(path=str(CARTELLA / "6_disenchant.png"))
    controlla("Sedge Troll in pila: compare il riquadro della giocata avversaria", riquadro.count() == 1,
              stato(page)["pila"] and stato(page)["pila"][-1]["nome"])
    controlla("Sedge Troll in pila: Disenchant NON è tra le risposte",
              page.locator("#giocata-avversaria .risposte .carta[data-carta=\"Disenchant\"]").count() == 0)
    controlla("Disenchant resta lanciabile dalla mano",
              "giocabile" in (carta(page, "mano", "Disenchant").get_attribute("class") or ""))

    frase = page.locator("#turno .cosa-fare").inner_text()
    controlla("Sedge Troll in pila: la frase in alto non suggerisce Disenchant", "Disenchant" not in frase, frase)

    # 7. Con Lightning Bolt in mano: risposta sensata, proposta nel riquadro e nella frase
    apri(page, "bolt")
    page.screenshot(path=str(CARTELLA / "7_bolt.png"))
    controlla("Sedge Troll in pila: Lightning Bolt è tra le risposte",
              page.locator("#giocata-avversaria .risposte .carta[data-carta=\"Lightning Bolt\"]").count() == 1)
    frase = page.locator("#turno .cosa-fare").inner_text()
    controlla("Sedge Troll in pila: la frase in alto suggerisce Lightning Bolt", "Lightning Bolt" in frase, frase)

    # 9. Vittoria: Lightning Bolt sull'avversaria a 3 vite
    apri(page, "vittoria")
    tocca(carta(page, "mano", "Lightning Bolt"))
    attendi(page)
    tocca(page.locator("#avversaria .scheda-giocatore"))
    attendi(page)
    fine = page.locator("#fine-partita:not([hidden])")
    page.wait_for_timeout(1500)
    page.screenshot(path=str(CARTELLA / "9_vittoria.png"))
    controlla("Vittoria: parte l'animazione di vittoria", fine.count() == 1 and fine.get_attribute("class") == "vittoria",
              fine.count() and fine.get_attribute("class"))
    controlla("Vittoria: scritta e risultato", fine.count() == 1 and "VITTORIA" in fine.inner_text().upper()
              and "Hai vinto la partita 1" in fine.inner_text(), fine.count() and fine.inner_text())
    controlla("Vittoria: coriandoli", page.locator("#fine-partita .particella").count() == 80)
    controlla("Vittoria: nell'animazione c'è «Annulla l'ultima mossa»",
              page.locator("#fine-partita button.annulla-fine").count() == 1)
    tocca(page.locator("#fine-partita"))
    attendi(page)
    controlla("Vittoria: un tocco chiude l'animazione", page.locator("#fine-partita").is_hidden())
    controlla("Vittoria: dopo compare il consiglio di sideboard", page.locator("#maestro").is_visible())

    # 10. Sconfitta: l'avversaria ti finisce con Lightning Bolt
    apri(page, "sconfitta")
    tocca(bottone(page, "Lascia risolvere"))  # il Bolt dell'avversaria è in pila
    attendi(page)
    fine = page.locator("#fine-partita:not([hidden])")
    page.wait_for_timeout(1800)
    page.screenshot(path=str(CARTELLA / "10_sconfitta.png"))
    controlla("Sconfitta: parte l'animazione di sconfitta", fine.count() == 1 and fine.get_attribute("class") == "sconfitta",
              fine.count() and fine.get_attribute("class"))
    controlla("Sconfitta: il tavolo si spegne", "fine-sconfitta" in (page.locator("body").get_attribute("class") or ""))
    controlla("Sconfitta: scritta e risultato", fine.count() == 1 and "SCONFITTA" in fine.inner_text().upper()
              and "Hai perso la partita 1" in fine.inner_text(), fine.count() and fine.inner_text())
    page.wait_for_timeout(5000)
    controlla("Sconfitta: sparisce da sola", page.locator("#fine-partita").is_hidden())
    controlla("Sconfitta: il tavolo torna a colori", "fine-sconfitta" not in (page.locator("body").get_attribute("class") or ""))
    consiglio = page.locator("#maestro button", has_text="Annulla l'ultima mossa")
    controlla("Sconfitta: il consiglio di sideboard (che copre l'intestazione) offre l'annullamento", consiglio.count() == 1)
    tocca(consiglio)
    attendi(page)
    s = stato(page)
    controlla("Sconfitta annullata: sei di nuovo a 2 vite con il Bolt in pila",
              s["vincitore"] is None and s["giocatori"][0]["vita"] == 2 and s["pila"] and s["pila"][-1]["nome"] == "Lightning Bolt",
              (s["vincitore"], s["giocatori"][0]["vita"], s["pila"]))

    # 11. Annulla mossa: Bolt sull'avversaria, poi indietro (pulsante; su PC anche Ctrl+Z)
    apri(page, "annulla")
    controlla("Annulla: il pulsante non c'è finché non hai fatto mosse", page.locator("#annulla-mossa").is_hidden())
    for giro in ("pulsante", "tastiera") if MODO == "pc" else ("pulsante",):
        tocca(carta(page, "mano", "Lightning Bolt"))
        attendi(page)
        tocca(page.locator("#avversaria .scheda-giocatore"))
        attendi(page)
        avanti_finche(page, lambda s: not s["pila"])
        controlla(f"Annulla ({giro}): il Bolt ha colpito (17 vite)", stato(page)["giocatori"][1]["vita"] == 17,
                  stato(page)["giocatori"][1]["vita"])
        if giro == "pulsante":
            controlla("Annulla: il pulsante compare", page.locator("#annulla-mossa").is_visible())
            tocca(page.locator("#annulla-mossa"))
        else:
            page.keyboard.press("Control+z")
        attendi(page)
        s = stato(page)
        controlla(f"Annulla ({giro}): l'avversaria torna a 20 e i due Bolt sono in mano",
                  s["giocatori"][1]["vita"] == 20 and nomi(s["giocatori"][0]["mano"]).count("Lightning Bolt") == 2,
                  (s["giocatori"][1]["vita"], nomi(s["giocatori"][0]["mano"])))
        controlla(f"Annulla ({giro}): il messaggio lo dice", "Mossa annullata" in page.locator("#messaggio").inner_text())
    page.screenshot(path=str(CARTELLA / "11_annulla.png"))

    controlla("Nessun errore JavaScript nella pagina", not errori_js, errori_js)
    browser.close()

for nome, ok, dettaglio in esiti:
    print(("OK   " if ok else "NO   ") + nome + (f"  [{dettaglio}]" if dettaglio not in ("", None) and not ok else ""))
print(f"{MODO}: {sum(ok for _, ok, _ in esiti)}/{len(esiti)} controlli superati")
