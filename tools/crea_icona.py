"""Icona dello Juzam Djinn con i cinque Mox, dal disegno SVG dell'intro (app/web/intro.js), in più misure (.ico)."""
import io
import sys
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

INTRO, USCITA = Path(sys.argv[1]), Path(sys.argv[2])
pagina = """<!doctype html><html><body style="margin:0;background:transparent">
<script>window.sulloSchermoVisibile = () => {}; window.matchMedia = () => ({matches: true});</script>
<script>""" + INTRO.read_text(encoding="utf-8") + "</script></body></html>"
with sync_playwright() as pw:
    b = pw.chromium.launch()
    page = b.new_page(viewport={"width": 512, "height": 512}, device_scale_factor=1)
    page.set_content(pagina)
    page.evaluate("""() => {
      const svg = document.querySelector('#intro svg');
      svg.pauseAnimations(); svg.setCurrentTime(0.9);
      const NS = 'http://www.w3.org/2000/svg';
      // inquadratura: dalle corna alle gemme più basse
      svg.setAttribute('viewBox', '110 30 580 580');
      // niente movimento: braccia ferme e Mox a ventaglio, più grandi per leggersi anche a 32 pixel
      svg.querySelectorAll('animateTransform, animate').forEach(a => a.remove());
      const angoli = [-4, -28, 4, 38, 6];  // pearl, sapphire | jet, ruby, emerald
      const lunghezze = [72, 150, 72, 135, 160];
      [...svg.querySelectorAll('g > line')].forEach((linea, i) => {
        const pendolo = linea.parentNode, gemma = linea.nextElementSibling;
        pendolo.setAttribute('transform', `rotate(${angoli[i]})`);
        linea.setAttribute('y2', lunghezze[i] - 34);
        gemma.setAttribute('transform', `translate(0 ${lunghezze[i]}) scale(1.75)`);
      });
      const fondo = document.createElementNS(NS, 'g');
      fondo.innerHTML = `<defs><radialGradient id="notte" cx="50%" cy="35%" r="75%"><stop offset="0" stop-color="#4a2c7a"/>
        <stop offset=".6" stop-color="#1e1038"/><stop offset="1" stop-color="#0a0514"/></radialGradient></defs>
        <rect x="128" y="48" width="544" height="544" rx="96" fill="url(#notte)" stroke="#e6bf5a" stroke-width="14"/>`;
      svg.insertBefore(fondo, svg.firstChild);
      document.body.replaceChildren(svg);
      Object.assign(svg.style, {width: '512px', height: '512px', display: 'block'});
      // la coda di fumo e i riccioli in basso non servono nell'icona
      svg.querySelectorAll('g[filter], g[stroke="#7d4a8f"]').forEach(e => e.remove());
    }""")
    png = page.locator("svg").screenshot(omit_background=True)
    b.close()
img = Image.open(io.BytesIO(png)).convert("RGBA")
img.save(USCITA / "icona.png")
img.save(USCITA / "icona.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
for lato in (32, 64):
    img.resize((lato, lato), Image.LANCZOS).save(USCITA / f"prova_{lato}.png")
print("ok", img.size)
