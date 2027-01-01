// Web Worker: lo studio di una partita finita, con un Python tutto suo (app/studio.py). Così la pagina non si ferma.
// Riceve {partita: byte del file, memorie: {nome file: byte}}, risponde {risultato} o {errore}; poi ponte.js lo chiude.
"use strict";
importScripts("pyodide/pyodide.js");

onmessage = async ({ data }) => {
  try {
    const py = await loadPyodide({ indexURL: new URL("pyodide/", location.href).href });
    await py.loadPackage("sqlite3");
    const r = await fetch("app.zip", { cache: "no-cache" });
    if (!r.ok) throw new Error(`app.zip: errore ${r.status}`);
    py.unpackArchive(await r.arrayBuffer(), "zip", { extractDir: "/progetto" });
    py.FS.mkdirTree("/dati");
    for (const [nome, byte] of Object.entries(data.memorie)) py.FS.writeFile(`/dati/${nome}`, byte);
    py.FS.writeFile("/partita.studio", data.partita);
    const risultato = await py.runPythonAsync(`
import os, sys
sys.path.insert(0, "/progetto")
os.environ["OSA_DATI"] = "/dati"
from app import browser
browser.installa_sostituti()
from app import studio
studio.studia(open("/partita.studio", "rb").read(), "Tu", "Avversaria")`);
    postMessage({ risultato });
  } catch (e) {
    postMessage({ errore: String(e && e.message || e).slice(-600) });
  }
};
