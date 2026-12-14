"""Prova nel browser del riquadro «Paga il mana» (scenario «mana») e della risposta al Balance dell'avversaria
(scenario «balance"). Manda comandi: dopo ogni giro rifare prepara.py e riavviare il server di prova.
Uso: mana.py <pc|ipad|iphone> <scenari.json> [cartella screenshot]"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

MODO, SCENARI = sys.argv[1], json.loads(Path(sys.argv[2]).read_text())
CARTELLA = Path(sys.argv[3]) if len(sys.argv) > 3 else None
errori = []


def tocca(loc):
    loc.tap() if MODO != "pc" else loc.click()


def foto(page, nome):
    if CARTELLA:
        CARTELLA.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(CARTELLA / f"{nome}_{MODO}.png"))


def controlla(ok, testo):
    print(("OK  " if ok else "NO  ") + testo)
    if not ok:
        errori.append(testo)


def apri(page, nome):
    page.goto(f"http://127.0.0.1:8765/index.html?incontro={SCENARI[nome]}")
    page.wait_for_function("() => typeof partita !== 'undefined' && partita && partita.giocatori")
    page.wait_for_timeout(800)
    page.evaluate("localStorage.removeItem('osa-mana-da-solo')")


def mio_campo(page):
    return page.evaluate("partita.giocatori[0].campo.map((c) => [c.nome, c.tappata])")


with sync_playwright() as p:
    if MODO == "pc":
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1366, "height": 768})
    else:
        browser = p.webkit.launch()
        ctx = browser.new_context(**p.devices["iPad Pro 11" if MODO == "ipad" else "iPhone 13"])
    page = ctx.new_page()
    page.on("pageerror", lambda e: errori.append(f"errore js: {e}"))

    # --- Paga il mana ---
    apri(page, "mana")
    tocca(page.locator('#mano .carta[data-carta="Serra Angel"]').first)
    popup = page.locator("#popup-mana:not([hidden])")
    popup.wait_for(timeout=5000)
    foto(page, "mana_proposta")
    library = popup.locator('.voce-mana:has(.carta[data-carta="Library of Alexandria"])')
    controlla(library.count() == 1 and "scelta" not in (library.get_attribute("class") or ""),
              "Library of Alexandria c'è e il gioco non la sceglie")
    controlla(popup.locator(".conto-mana.ok").count() == 1, "la scelta automatica paga Serra Angel")
    # scelgo io: tolgo tutto, poi Black Lotus bianco + Sol Ring
    for _ in range(10):  # il riquadro si ridisegna a ogni tocco: sempre la prima scelta
        scelte = page.locator("#popup-mana .voce-mana.scelta .carta")
        if not scelte.count():
            break
        tocca(scelte.first)
        page.wait_for_timeout(100)
    controlla(page.locator("#popup-mana .conto-mana:not(.ok)").count() == 1, "senza fonti scelte manca il mana")
    controlla(page.locator("#popup-mana button:text-is('Paga')").is_disabled(), "«Paga» spento finché manca mana")
    tocca(page.locator('#popup-mana .carta[data-carta="Black Lotus"]'))
    page.wait_for_timeout(100)
    tocca(page.locator('#popup-mana .voce-mana:has(.carta[data-carta="Black Lotus"]) .colori-fonte button[title="bianco"]'))
    page.wait_for_timeout(100)
    tocca(page.locator('#popup-mana .carta[data-carta="Sol Ring"]'))
    page.wait_for_timeout(200)
    foto(page, "mana_scelto")
    controlla(page.locator("#popup-mana .conto-mana.ok").count() == 1, "Lotus bianco + Sol Ring pagano")
    tocca(page.locator("#popup-mana button:text-is('Paga')"))
    page.wait_for_timeout(1500)
    campo = mio_campo(page)
    nomi = [n for n, _ in campo]
    controlla("Black Lotus" not in nomi, "Black Lotus sacrificato")
    controlla(["Library of Alexandria", False] in campo, "Library of Alexandria resta stappata")
    controlla(all(not t for n, t in campo if n in ("Plains", "Island")), "le terre restano stappate")
    controlla("Serra Angel" in nomi or page.evaluate("partita.pila.some((o) => o.carta === 'Serra Angel')"),
              "Serra Angel lanciata")
    foto(page, "mana_dopo")

    # --- Risposta al Balance ---
    apri(page, "balance")
    riquadro = page.locator("#giocata-avversaria:not([hidden])")
    controlla(riquadro.count() == 1 and "Balance" in riquadro.inner_text(), "riquadro della giocata: Balance")
    dis = riquadro.locator('.risposte .carta[data-carta="Disenchant"]')
    controlla(dis.count() == 1, "Disenchant proposto in risposta a Balance")
    foto(page, "balance")
    if dis.count():
        tocca(dis.first)
        page.wait_for_timeout(400)
        tocca(page.locator('#avversaria .carta[data-carta="Mox Pearl"]').first)
        page.wait_for_timeout(1500)
        pila = page.evaluate("partita.pila.map((o) => o.carta)")
        suoi = page.evaluate("partita.giocatori[1].campo.map((c) => c.nome)")
        controlla("Disenchant" in pila or "Mox Pearl" not in suoi, f"Disenchant lanciato sul Mox (pila {pila})")
        foto(page, "balance_risposta")
    # --- Black Lotus per due magie ---
    apri(page, "lotus")
    tocca(page.locator('#mano .carta[data-carta="Prodigal Sorcerer"]').first)
    page.locator("#popup-mana:not([hidden])").wait_for(timeout=5000)
    testo = page.locator("#popup-mana .conto-mana").inner_text()
    controlla("Pagato" in testo and "avanza" in testo, f"Sorcerer: Lotus + Plains, avanza il blu ({testo!r})")
    foto(page, "lotus_sorcerer")
    tocca(page.locator("#popup-mana button:text-is('Paga')"))
    page.wait_for_timeout(1500)
    riserva = page.evaluate("partita.giocatori[0].riserva")
    controlla("{U}{U}" in riserva, f"dopo il Sorcerer restano due blu ({riserva})")
    tocca(page.locator('#mano .carta[data-carta="Ancestral Recall"]').first)
    page.wait_for_timeout(400)
    tocca(page.locator("#tu .nome-giocatore, #tu .scheda-giocatore").first)
    page.wait_for_timeout(1000)
    foto(page, "lotus_ancestral")
    if page.locator("#popup-mana:not([hidden])").count():  # senza altre fonti non c'è niente da scegliere
        tocca(page.locator("#popup-mana button:text-is('Paga')"))
    page.wait_for_timeout(1500)
    eventi = page.evaluate("partita.eventi.join(' | ')")
    controlla("Ancestral Recall" in eventi, "Ancestral Recall lanciato con il blu del Lotus")
    browser.close()

print("\n".join(errori) if errori else "tutto bene")
sys.exit(1 if errori else 0)
