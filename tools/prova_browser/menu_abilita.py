"""Il menu delle abilità (Mishra's Factory) deve comparire ACCANTO alla carta sul tavolo: cliccata direttamente
(scenario «pieno») e cliccata nel riquadro «Puoi lanciare ora» mentre l'avversaria lancia Sedge Troll (scenario
«mishra»). Non manda comandi: si può rilanciare senza rifare prepara.py.
Uso (server di prova avviato come per prova.py): menu_abilita.py <pc|ipad|iphone> <scenari.json> [cartella screenshot]"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

MODO, SCENARI = sys.argv[1], json.loads(Path(sys.argv[2]).read_text())
CARTELLA = Path(sys.argv[3]) if len(sys.argv) > 3 else None
FACTORY = '#tu .carta[data-carta="Mishra\'s Factory"]'
errori = []


def tocca(loc):
    loc.tap() if MODO != "pc" else loc.click()


def vicino(page, nome):
    carta = page.locator(FACTORY).first.bounding_box()
    menu = page.locator("#menu-carta")
    if not menu.is_visible():
        errori.append(f"{nome}: menu non visibile")
        return
    m = menu.bounding_box()
    distanza = min(abs(m["y"] + m["height"] - carta["y"]), abs(m["y"] - (carta["y"] + carta["height"])))
    sovrapposti = m["x"] < carta["x"] + carta["width"] and carta["x"] < m["x"] + m["width"]
    ok = distanza <= 20 and sovrapposti
    print(f"{'OK' if ok else 'NO'}  {nome}: carta {carta}, menu {m}")
    if not ok:
        errori.append(f"{nome}: menu lontano dalla carta")
    if CARTELLA:
        CARTELLA.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(CARTELLA / f"menu_{nome}_{MODO}.png"))


with sync_playwright() as p:
    if MODO == "pc":
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1366, "height": 768})
    else:
        browser = p.webkit.launch()
        ctx = browser.new_context(**p.devices["iPad Pro 11" if MODO == "ipad" else "iPhone 13"])
    page = ctx.new_page()
    page.on("pageerror", lambda e: errori.append(f"errore js: {e}"))
    for nome in ("pieno", "mishra"):
        page.goto(f"http://127.0.0.1:8765/index.html?incontro={SCENARI[nome]}")
        page.wait_for_function("() => typeof partita !== 'undefined' && partita && partita.giocatori")
        page.wait_for_timeout(800)
        riquadro = page.locator("#giocata-avversaria:not([hidden])")
        if nome == "mishra":
            if not riquadro.count():
                errori.append("mishra: il riquadro della giocata avversaria non c'è")
                continue
            tocca(riquadro.locator('.carta[data-carta="Mishra\'s Factory"]').first)
        else:
            tocca(page.locator(FACTORY).first)
        page.wait_for_timeout(400)
        vicino(page, nome)
    browser.close()

print("ERRORI:", errori if errori else "nessuno")
sys.exit(1 if errori else 0)
