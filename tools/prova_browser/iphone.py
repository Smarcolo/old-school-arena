"""iPhone (verticale, SE, orizzontale): la pagina non sborda, il banner non copre il campo, le carte in campo si
toccano (Serpent Generator crea la pedina), il «☰ Menu» si apre. Uso: iphone.py <scenari.json> <cartella> [dispositivi]
Scenari «pieno» e «serpente» di prepara.py; server di prova su 127.0.0.1:8765."""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

SCENARI = json.loads(Path(sys.argv[1]).read_text())
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
DISPOSITIVI = sys.argv[3:] or ["iPhone 13", "iPhone SE", "iPhone 13 landscape"]
MISURA = """() => {
  const turno = document.querySelector('#turno').getBoundingClientRect();
  const carte = [...document.querySelectorAll('#tu .campo .carta, #avversaria .campo .carta')];
  const coperte = carte.filter((c) => {
    const r = c.getBoundingClientRect();
    if (r.bottom < 0 || r.top > innerHeight) return false;  // fuori schermo: si scorre
    const x = r.left + r.width / 2, y = Math.max(r.top + 5, 1);
    const sopra = document.elementFromPoint(x, y);
    return !(sopra && c.contains(sopra));
  }).map((c) => c.dataset.carta);
  const h = document.querySelector('header').getBoundingClientRect();
  return {larghezza: innerWidth, altezza: innerHeight, pagina: document.documentElement.scrollWidth,
          intestazione: Math.round(h.height), banner: Math.round(turno.height), coperte,
          primo_campo: Math.round(document.querySelector('#avversaria').getBoundingClientRect().top)};
}"""

with sync_playwright() as pw:
    for disp in DISPOSITIVI:
        b = pw.webkit.launch()
        ctx = b.new_context(**pw.devices[disp])
        ctx.add_init_script("sessionStorage.setItem('intro-vista','1')")
        page = ctx.new_page()
        errori = []
        page.on("pageerror", lambda e: errori.append(str(e)))
        nome = disp.replace(" ", "_")
        for sc in ("pieno", "serpente"):
            page.goto(f"http://127.0.0.1:8765/index.html?incontro={SCENARI[sc]}")
            page.wait_for_selector("#turno:not([hidden])")
            page.wait_for_function("() => typeof inAttesa !== 'undefined' && !inAttesa && partita !== null")
            page.wait_for_timeout(1200)
            page.screenshot(path=str(OUT / f"{nome}_{sc}.png"))
            page.screenshot(path=str(OUT / f"{nome}_{sc}_intera.png"), full_page=True)
            print(disp, sc, json.dumps(page.evaluate(MISURA), ensure_ascii=False))
        # la carta in campo si tocca davvero: Serpent Generator crea la pedina
        page.locator("#tu .carta[data-carta='Serpent Generator']").first.tap(timeout=5000)
        page.wait_for_function("() => !inAttesa")
        page.wait_for_timeout(600)
        pedine = page.evaluate("() => partita.giocatori[0].campo.filter(c => c.pedina).length")
        # il menu si apre e mostra i comandi
        menu = page.locator("#apri-menu")
        visibile = menu.is_visible()
        if visibile:
            menu.tap()
            page.wait_for_timeout(300)
            page.screenshot(path=str(OUT / f"{nome}_menu.png"))
        print(disp, "pedine dopo il tocco:", pedine, "| menu visibile:", visibile,
              "| Mazzi visibile:", page.locator("a[href='mazzi.html']").is_visible(), "| errori JS:", errori)
        b.close()
