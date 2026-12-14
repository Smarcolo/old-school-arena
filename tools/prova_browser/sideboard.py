"""Prova del pannello Sideboard tra una partita e l'altra (scenario «sideboard» di prepara.py), sul tavolo vero:
«+» e «−» parlano del mazzo in tutte e due le colonne, e «Partita 2» applica i cambi non confermati.
Uso (server di prova avviato come per prova.py): sideboard.py <pc|ipad> <scenari.json>"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

MODO, ID = sys.argv[1], json.loads(Path(sys.argv[2]).read_text())["sideboard"]
QUI = Path(sys.argv[2]).parent
errori = []


def riga(page, colonna, nome):
    col = page.locator("#pannello-sideboard .colonna").nth(0 if colonna == "mazzo" else 1)
    return col.locator(".riga-side", has=page.locator(f'span[data-carta="{nome}"]')).first


def testo(page, colonna, nome):
    return riga(page, colonna, nome).locator("span").first.inner_text()


def premi(page, colonna, nome, segno):
    b = riga(page, colonna, nome).locator("button", has_text=segno)
    b.tap() if MODO == "ipad" else b.click()


def controlla(cosa, ok):
    print(("OK  " if ok else "NO  ") + cosa)
    if not ok:
        errori.append(cosa)


with sync_playwright() as p:
    if MODO == "ipad":
        browser = p.webkit.launch()
        ctx = browser.new_context(**p.devices["iPad Pro 11"])
    else:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1366, "height": 768})
    page = ctx.new_page()
    page.on("pageerror", lambda e: errori.append(f"errore js: {e}"))
    page.goto(f"http://127.0.0.1:8765/index.html?incontro={ID}")
    page.wait_for_function("() => typeof partita !== 'undefined' && partita && partita.incontro")
    page.wait_for_timeout(800)
    # via l'animazione di fine partita e il consiglio
    for _ in range(3):
        if page.locator("#fine-partita:not([hidden])").count():
            page.locator("#fine-partita").click(force=True)
            page.wait_for_timeout(600)
        for t in ("Ho capito: ora la sideboard", "Faccio io", "Ok", "Chiudi"):
            b = page.locator("#maestro:not([hidden]) button", has_text=t)
            if b.count() and b.first.is_visible():
                b.first.click()
        page.wait_for_timeout(400)
    b = page.locator("#barra-combattimento").get_by_role("button", name="Sideboard", exact=True)
    b.tap() if MODO == "ipad" else b.click()
    page.wait_for_timeout(300)

    premi(page, "mazzo", "Mox Pearl", "−")
    controlla("− sul Mox nel mazzo lo toglie", testo(page, "mazzo", "Mox Pearl") == "0 Mox Pearl")
    controlla("il Mox va in sideboard", testo(page, "side", "Mox Pearl") == "1 Mox Pearl")
    controlla("mazzo con una carta in meno: Conferma spenta",
              page.locator("#pannello-sideboard button", has_text="Conferma").is_disabled())
    controlla("avviso «aggiungine 1»", "aggiungine 1" in page.locator("#pannello-sideboard p.ko").inner_text())

    premi(page, "side", "Disenchant", "+")
    controlla("+ su Disenchant in sideboard lo mette nel mazzo", testo(page, "mazzo", "Disenchant") == "1 Disenchant")
    controlla("in sideboard ne restano 2", testo(page, "side", "Disenchant") == "2 Disenchant")
    controlla("pari: Conferma accesa", page.locator("#pannello-sideboard button", has_text="Conferma").is_enabled())

    premi(page, "mazzo", "Serra Angel", "+")  # terza Serra dalla sideboard
    premi(page, "mazzo", "Counterspell", "−")
    controlla("+ Serra nel mazzo: 3", testo(page, "mazzo", "Serra Angel") == "3 Serra Angel")
    controlla("+ disabilitato se la sideboard non ne ha più",
              riga(page, "mazzo", "Serra Angel").locator("button", has_text="+").is_disabled())
    premi(page, "mazzo", "Counterspell", "+")  # ci ripenso
    premi(page, "mazzo", "Serra Angel", "−")
    controlla("ripensamento: Serra 2 e Counterspell 4",
              testo(page, "mazzo", "Serra Angel") == "2 Serra Angel" and testo(page, "mazzo", "Counterspell") == "4 Counterspell")
    page.screenshot(path=str(QUI / f"side_{MODO}.png"), full_page=True)

    # niente Conferma: «Partita 2» deve applicare lo stesso i cambi
    page.locator("#barra-combattimento button", has_text="Partita 2").click()
    page.wait_for_function("() => partita.incontro.numero === 2")
    page.wait_for_timeout(500)
    print(page.locator("#messaggio, .avviso").all_inner_texts()[:3])
    browser.close()

print("ERRORI:", errori if errori else "nessuno")
