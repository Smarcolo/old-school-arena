"""Controlla l'impaginazione del tavolo su più schermi (PC e iPad) e salva le schermate.
Uso: impagina.py <scenari.json> <cartella screenshot>  (server di prova su 127.0.0.1:8765, vedi prova.py)"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

SCENARI, CARTELLA = json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2])
CARTELLA.mkdir(parents=True, exist_ok=True)
SCHERMI = {  # nome: (browser, opzioni del contesto)
    "pc_1366x768": ("chromium", {"viewport": {"width": 1366, "height": 768}}),
    "pc_1920x1080": ("chromium", {"viewport": {"width": 1920, "height": 1080}}),
    "ipad_pro11_orizzontale": ("webkit", "iPad Pro 11 landscape"),
    "ipad_pro11_verticale": ("webkit", "iPad Pro 11"),
    "ipad_10_orizzontale": ("webkit", "iPad (gen 7) landscape"),
}
MISURE = """() => {
  const m = document.querySelector('main'), vita = [...document.querySelectorAll('.scheda-giocatore .vita')];
  const mano = document.querySelector('#mano').getBoundingClientRect();
  const carta = document.querySelector('#tu .fila.permanenti .carta');
  return {
    larghezza: innerWidth, altezza: innerHeight,
    scorre_orizzontale: document.documentElement.scrollWidth > innerWidth + 1,
    main_scorre: m.scrollHeight > m.clientHeight + 1,
    vuoto_sotto: Math.round(innerHeight - mano.bottom),
    vita_destra: vita.map((v) => Math.round(v.getBoundingClientRect().right / innerWidth * 100)),
    vita_px: vita.map((v) => parseFloat(getComputedStyle(v).fontSize)),
    altezza_carta: carta ? Math.round(carta.getBoundingClientRect().height) : null,
  };
}"""
esiti = []
with sync_playwright() as pw:
    for nome, (motore, opzioni) in SCHERMI.items():
        browser = getattr(pw, motore).launch()
        contesto = browser.new_context(**(pw.devices[opzioni] if isinstance(opzioni, str) else opzioni))
        page = contesto.new_page()
        for scenario in ("pieno", "disenchant"):
            page.goto(f"http://127.0.0.1:8765/index.html?incontro={SCENARI[scenario]}")
            page.wait_for_selector("#turno:not([hidden])")
            page.wait_for_timeout(1500)  # immagini delle carte
            page.screenshot(path=str(CARTELLA / f"{nome}_{scenario}.png"))
            if scenario != "pieno":
                continue
            m = page.evaluate(MISURE)
            ok = (not m["scorre_orizzontale"] and not m["main_scorre"] and 0 <= m["vuoto_sotto"] <= 24
                  and all(d >= 90 for d in m["vita_destra"]) and all(px >= 38 for px in m["vita_px"]))
            esiti.append((nome, ok, m))
        browser.close()
for nome, ok, m in esiti:
    print(("OK   " if ok else "NO   ") + nome, m)
