// Versione per il browser (iPad): il programma Python gira nella pagina con Pyodide, senza il PC.
// Le pagine restano quelle di app/web: qui si intercettano le richieste a /api/... e si passano ad app/browser.py.
// I dati (mazzi, salvataggi, carte) stanno nel browser (IndexedDB, cartella /dati di Pyodide).
"use strict";

const PYODIDE = "pyodide/";
window.PONTE = true;  // app.js: l'avviso «sta pensando» lo mostra il ponte
let py = null;
let indirizzi = {};  // nome carta in minuscolo -> immagine Scryfall (cornice 1993), dal database delle carte
const fetchVero = window.fetch.bind(window);

// --- Schermata di attesa -------------------------------------------------------------------------------
const attesa = document.createElement("div");
attesa.id = "attesa-ponte";
attesa.innerHTML = `<div><h2>Old School Arena</h2><p id="attesa-testo">Preparo il tavolo…</p>
  <p class="attesa-nota">La prima volta ci vuole qualche secondo in più.</p></div>`;
const stileAttesa = document.createElement("style");
stileAttesa.textContent = `#attesa-ponte{position:fixed;inset:0;z-index:9999;display:grid;place-items:center;
  background:#1d1a16;color:#f2e8d5;font:16px/1.5 Georgia,serif;text-align:center;padding:24px}
  #attesa-ponte h2{margin:0 0 12px;font-size:28px}#attesa-ponte .attesa-nota{opacity:.7;font-size:14px}
  #attesa-ponte button{font:inherit;padding:10px 18px;margin:6px;border:0;border-radius:8px;background:#c9a24a;color:#1d1a16}`;
document.head.appendChild(stileAttesa);
const mostraAttesa = () => document.body && !attesa.isConnected && document.body.appendChild(attesa);
const scriviAttesa = (testo) => { document.getElementById("attesa-testo")?.replaceChildren(testo); };
if (document.body) mostraAttesa(); else document.addEventListener("DOMContentLoaded", mostraAttesa);

// --- Avviso mentre l'avversaria pensa --------------------------------------------------------------------
const avvisoPensiero = document.createElement("div");
avvisoPensiero.id = "pensiero-ponte";
avvisoPensiero.textContent = "L'avversaria sta pensando…";
function mostraPensiero(si) {
  if (si && !avvisoPensiero.isConnected) document.body.appendChild(avvisoPensiero);
  else if (!si) avvisoPensiero.remove();
}

// --- Salvataggio dei dati nel browser -----------------------------------------------------------------
let coda = Promise.resolve();
let senzaDati = false;  // «Gioca senza i dati salvati»: niente letture né scritture, quelli veri restano come sono
function salvaDati() {
  if (senzaDati) return coda;
  coda = coda.then(() => conLimite(new Promise((ok) => py.FS.syncfs(false, (err) => { if (err) console.warn("salvataggio", err); ok(); })),
    10, "il salvataggio").catch((e) => console.warn(e.message)));  // Safari a volte non risponde: il gioco non aspetta per sempre
  return coda;
}

// --- Niente attese infinite --------------------------------------------------------------------------------
// Safari a volte lascia in sospeso l'apertura di IndexedDB (WebKit 226547: si sblocca ricaricando) o uno scaricamento.
class TempoScaduto extends Error {}
function conLimite(promessa, secondi, cosa) {
  let sveglia;
  return Promise.race([promessa, new Promise((_, ko) => {
    sveglia = setTimeout(() => ko(new TempoScaduto(`${cosa}: nessuna risposta in ${secondi} secondi`)), secondi * 1000); })])
    .finally(() => clearTimeout(sveglia));
}

async function scarica(indirizzo, tipo, secondi, tentativi) {
  for (let i = 1; ; i++) {
    const stop = new AbortController();
    try {
      return await conLimite((async () => {
        const r = await fetchVero(indirizzo, { cache: "no-cache", signal: stop.signal });
        if (!r.ok) throw new Error(`${indirizzo}: errore ${r.status}`);
        return r[tipo]();
      })(), secondi, `scaricamento di ${indirizzo}`);
    } catch (e) {
      stop.abort();
      if (i >= tentativi) throw e;
    }
  }
}

// La prima volta che qualcosa resta appeso si ricarica da soli; la seconda si chiede (mai un giro senza fine).
const RICARICATA = "osa-ricaricata";
const giaRicaricata = () => { try { return sessionStorage.getItem(RICARICATA) === "1"; } catch { return true; } };
const segnaRicaricata = (si) => { try { si ? sessionStorage.setItem(RICARICATA, "1") : sessionStorage.removeItem(RICARICATA); } catch { /* niente */ } };
function ricarica() {
  segnaRicaricata(true);
  scriviAttesa("Safari non risponde: ricarico il gioco…");
  setTimeout(() => location.reload(), 300);
  return new Promise(() => {});  // la pagina sta per sparire
}

function pulsantiAttesa(...voci) {
  attesa.querySelector(".attesa-pulsanti")?.remove();
  const riga = document.createElement("p");
  riga.className = "attesa-pulsanti";
  for (const [testo, azione] of voci) {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = testo; b.onclick = azione;
    riga.append(b, " ");
  }
  attesa.firstElementChild.append(riga);
}
const riprova = ["Riprova", () => location.reload()];

/** Legge mazzi, carte e partite salvate nel browser. Restituisce la cartella dei dati da usare. */
async function leggiDati() {
  py.FS.mkdirTree("/dati");
  py.FS.mount(py.FS.filesystems.IDBFS, {}, "/dati");
  try {
    await conLimite(new Promise((ok) => py.FS.syncfs(true, (err) => { if (err) console.warn("lettura dati", err); ok(); })),
      giaRicaricata() ? 30 : 12, "lettura dei dati salvati");
    return "/dati";
  } catch (e) {
    console.warn(e.message);
    if (!giaRicaricata()) return ricarica();
  }
  // Mai andare avanti in /dati vuota: il primo salvataggio cancellerebbe i dati veri.
  scriviAttesa("Safari non riesce a leggere mazzi e partite salvati. Chiudi del tutto il gioco e Safari, poi riapri.");
  await new Promise((ok) => pulsantiAttesa(riprova, ["Gioca senza i dati salvati", ok]));
  attesa.querySelector(".attesa-pulsanti")?.remove();
  senzaDati = true;
  py.FS.mkdirTree("/dati_provvisori");  // se la lettura vecchia arriva in ritardo scrive in /dati, non qui
  return "/dati_provvisori";
}

// --- Carte da Scryfall (dal browser Scryfall si raggiunge; dal Python no) -------------------------------
async function importaCarte() {
  const set = JSON.parse(py.globals.get("browser").set_ammessi());
  let url = "https://api.scryfall.com/cards/search?" + new URLSearchParams(
    { q: `(${set.map((s) => `e:${s}`).join(" or ")})`, unique: "prints", order: "name" });
  const carte = [];
  while (url) {
    scriviAttesa(`Scarico le carte da Scryfall (una volta sola)… ${carte.length}`);
    const pagina = JSON.parse(await scarica(url, "text", 25, 2));
    for (const c of pagina.data) {
      carte.push({ name: c.name, set: c.set, type_line: c.type_line, mana_cost: c.mana_cost, power: c.power,
        toughness: c.toughness, oracle_text: c.oracle_text, image_uris: c.image_uris && { normal: c.image_uris.normal },
        ...(c.card_faces ? { card_faces: true } : {}) });
    }
    url = pagina.has_more ? pagina.next_page : null;
    await new Promise((ok) => setTimeout(ok, 120));  // Scryfall chiede di non superare ~10 richieste al secondo
  }
  const n = py.globals.get("browser").importa_carte_da_json(JSON.stringify(carte));
  indirizzi = JSON.parse(py.globals.get("browser").indirizzi_immagini());
  await salvaDati();
  return n;
}

// --- Avvio ---------------------------------------------------------------------------------------------
async function avvia() {
  const script = document.createElement("script");
  script.src = PYODIDE + "pyodide.js";
  await conLimite(new Promise((ok, ko) => { script.onload = ok; script.onerror = () => ko(new Error("pyodide.js non trovato")); document.head.appendChild(script); }),
    30, "caricamento di Python");
  py = await conLimite(loadPyodide({ indexURL: new URL(PYODIDE, location.href).href }), 90, "avvio di Python");
  scriviAttesa("Scarico il programma… (2/3)");
  await conLimite(py.loadPackage("sqlite3"), 40, "caricamento di sqlite3");
  py.unpackArchive(await scarica("app.zip", "arrayBuffer", 20, 2), "zip", { extractDir: "/progetto" });
  scriviAttesa("Leggo i mazzi e le partite salvate… (2/3)");
  const dati = await leggiDati();
  // Facoltativi: gli ultimi tornei TCDecks preparati su GitHub (li legge app/cards/tcdecks.py) e i mazzi del PC
  // (app/cards/condivisione.py: li importa browser.avvia). Se non arrivano si gioca lo stesso.
  await Promise.all(["tornei_tcdecks.json", "mazzi_pc.json"].map(async (nome) => {
    try { py.FS.writeFile(`${dati}/${nome}`, await scarica(nome, "text", 10, 1)); }
    catch (e) { console.warn(`${nome} non disponibile`, e); }
  }));
  scriviAttesa("Preparo il tavolo… (3/3)");
  await py.runPythonAsync(`
import os, sys
sys.path.insert(0, "/progetto")
os.environ["OSA_DATI"] = "${dati}"
from app import browser
browser.avvia()`);
  await salvaDati();
  const browser = py.globals.get("browser");
  indirizzi = JSON.parse(browser.indirizzi_immagini());
  if (browser.serve_import()) {
    try { await importaCarte(); } catch (e) { console.warn("import Scryfall non riuscito", e); }
  }
  segnaRicaricata(false);
  attesa.remove();
  cartellaDati = dati;
  setTimeout(studiaInDisparte, 20000);  // partite rimaste da studiare dall'ultima volta: con calma, a gioco avviato
}
const pronto = avvia().catch(async (e) => {
  if (e instanceof TempoScaduto && !giaRicaricata()) await ricarica();
  scriviAttesa(`Non sono riuscito ad avviare il programma: ${e.message}. Controlla la connessione e riprova.`);
  pulsantiAttesa(riprova);
  throw e;
});

// --- Lo studio delle partite, in disparte ------------------------------------------------------------------
// L'avversaria impara da ogni partita rigiocandola: in questa pagina fermerebbe il tavolo per minuti, quindi lo fa un
// Web Worker (studio.js) con un Python suo. Una partita alla volta; finita, il Worker si chiude e libera la memoria.
let cartellaDati = "/dati";
let studioInCorso = false;
const LIMITE_STUDIO = 8 * 60;  // secondi
async function studiaInDisparte() {
  if (studioInCorso || !window.Worker || !py) return;
  studioInCorso = true;
  const browser = py.globals.get("browser");
  try {
    for (let nome; (nome = JSON.parse(browser.studi_in_attesa())[0]);) {
      const memorie = {};
      for (const f of ["dojo.json", "memoria_lezioni.jsonl"]) {
        try { memorie[f] = py.FS.readFile(`${cartellaDati}/${f}`); } catch { /* non c'è ancora */ }
      }
      const lavoratore = new Worker("studio.js");
      try {
        const r = await conLimite(new Promise((ok, ko) => {
          lavoratore.onmessage = (e) => ok(e.data);
          lavoratore.onerror = (e) => ko(new Error(e.message || "il Worker non parte"));
          lavoratore.postMessage({ partita: py.FS.readFile(`${cartellaDati}/studio/${nome}`), memorie });
        }), LIMITE_STUDIO, "lo studio della partita");
        if (r.errore) throw new Error(r.errore);
        browser.applica_studio(nome, r.risultato);
      } catch (e) {
        console.warn("studio non riuscito", nome, e);  // non si riprova: impara dalla prossima
        browser.togli_studio(nome);
      } finally {
        lavoratore.terminate();
      }
      await salvaDati();
    }
  } finally {
    studioInCorso = false;
  }
}
window.studiaInDisparte = studiaInDisparte;

// --- Le richieste della pagina --------------------------------------------------------------------------
window.fetch = async function (risorsa, opzioni = {}) {
  const url = new URL(typeof risorsa === "string" ? risorsa : risorsa.url, location.href);
  const i = url.pathname.indexOf("/api/");
  if (url.origin !== location.origin || i < 0) return fetchVero(risorsa, opzioni);
  await pronto;
  const metodo = (opzioni.method || "GET").toUpperCase();
  const percorso = url.pathname.slice(i) + url.search;
  let risposta;
  if (percorso.startsWith("/api/carte/importa")) {
    try { risposta = { stato: 200, dati: { importate: await importaCarte() } }; }
    catch (e) { risposta = { stato: 502, dati: { detail: `Scryfall non raggiungibile: ${e.message}` } }; }
  } else {
    // Python blocca la pagina finché lavora: prima si mostra l'avviso e si lascia al browser il tempo di disegnarlo
    const pensa = metodo !== "GET" && percorso.startsWith("/api/partite");
    if (pensa) { mostraPensiero(true); await new Promise((ok) => requestAnimationFrame(() => setTimeout(ok, 0))); }
    try { risposta = JSON.parse(py.globals.get("browser").chiama(metodo, percorso, opzioni.body ?? null)); }
    finally { if (pensa) mostraPensiero(false); }
  }
  if (metodo !== "GET") salvaDati();
  return new Response(JSON.stringify(risposta.dati), { status: risposta.stato, headers: { "Content-Type": "application/json" } });
};

// Immagini: direttamente da Scryfall, la stampa con la cornice del 1993 salvata nel database delle carte.
window.urlImmagine = function (nome) {
  return indirizzi[nome.toLowerCase()]
    || `https://api.scryfall.com/cards/named?format=image&version=normal&exact=${encodeURIComponent(nome)}`;
};
