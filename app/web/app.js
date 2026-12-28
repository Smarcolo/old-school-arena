let partita = null;
const orbGiaVisti = new Set();  // lanci di Chaos Orb già animati (o già sul tavolo)
let magiaInAttesa = null; // comando ("gioca X" o "attiva X") che aspetta il clic sul bersaglio
let sceltaCimitero = null; // Regrowth: id della carta scelta nel pop-up del cimitero, prima di «Conferma»
let attaccantiScelti = new Set(); // id delle tue creature scelte per attaccare
let bloccanteScelto = null; // id della tua creatura che sta per bloccare
let blocchiScelti = []; // coppie [id attaccante, id bloccante]
let inFondoScelte = new Set(); // id delle carte da mettere in fondo dopo il mulligan
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...figli) => {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...figli);
  return e;
};

// Se la risposta tarda (l'avversaria sta ragionando) compare un avviso. Nella versione per iPad lo mostra ponte.js.
const pensiero = el("div", { id: "pensiero", textContent: "L'avversaria sta pensando…" });
async function api(percorso, opzioni = {}) {
  const timer = !window.PONTE && opzioni.method && setTimeout(() => document.body.append(pensiero), 300);
  let r;
  try { r = await fetch(percorso, { headers: { "Content-Type": "application/json" }, ...opzioni }); }
  finally { clearTimeout(timer); pensiero.remove(); }
  const testo = await r.text();
  let dati = null;
  try { dati = testo ? JSON.parse(testo) : null; } catch { /* risposta non JSON, es. errore 500 in testo */ }
  if (!r.ok) throw new Error((dati && dati.detail) || testo || r.statusText);
  return dati;
}

// I messaggi compaiono in basso e spariscono da soli, così non rubano spazio al tavolo.
let timerAvviso = null;
function avvisa(testo) {
  const m = $("messaggio");
  m.textContent = testo;
  m.classList.toggle("visibile", Boolean(testo));
  clearTimeout(timerAvviso);
  timerAvviso = setTimeout(() => m.classList.remove("visibile"), Math.max(4000, testo.length * 60));
}

// Bersagli legali mandati dal server («carta:<id>», «giocatore:Tu», «pila:<id>», «cimitero:<id>»): mentre si sceglie
// si evidenziano solo questi e un clic su altro non manda niente.
let bersagliValidi = null;

function argomentoBersaglio(rif) {
  const i = rif.indexOf(":");
  const tipo = rif.slice(0, i), valore = rif.slice(i + 1);
  if (tipo === "giocatore") return valore === "Tu" ? "me" : "avversaria";
  return valore;
}

function eBersaglioValido(arg) {
  return !bersagliValidi || [...bersagliValidi].some((r) => argomentoBersaglio(r) === arg);
}

// Le scelte tra carte che si vedono (Balance, The Abyss, Erhnam Djinn, scarti...) si fanno toccando la carta: id della
// carta → comando da mandare. null se non c'è una scelta così (le carte del grimorio e del cimitero hanno un pop-up).
function sceltaInGioco() {
  const sc = partita && partita.richiesta === "scelta" ? partita.scelta : null;
  if (!sc) return null;
  if (sc.tipo === "danni") return new Map(sc.candidate.map((c) => [c.id, `danni su ${c.id}`]));  // banding
  if (sc.tipo !== "cerca" || sc.dal_cimitero) return null;
  const visibili = new Set([...partita.giocatori.flatMap((g) => g.campo), ...partita.giocatori[0].mano].map((c) => c.id)
    .concat(partita.pila.map((o) => o.id_carta)));
  const carte = sc.carte.filter((c) => visibili.has(c.id));
  return carte.length ? new Map(carte.map((c) => [c.id, `scelgo ${c.id}`])) : null;
}

// Demonic Tutor, Transmute Artifact: le carte da scegliere stanno nel grimorio, si vedono solo nel pop-up
function sceltaDalGrimorio() {
  const sc = partita && partita.richiesta === "scelta" ? partita.scelta : null;
  return Boolean(sc && sc.tipo === "cerca" && !sc.dal_cimitero && !sceltaInGioco() && sc.carte.some((c) => c.tipo));
}

// Classe di una carta (o di una magia in pila) mentre si sceglie toccando: illuminata se si può scegliere, spenta se no.
function classeScelta(id, idCarta = id) {
  if (bersagliValidi) return eBersaglioValido(id) ? "bersaglio-valido" : "non-bersaglio";
  const scelta = magiaInAttesa ? null : sceltaInGioco();
  return scelta ? (scelta.has(idCarta) ? "bersaglio-valido" : "non-bersaglio") : "";
}

function toccaScelta(id) {
  const comando = sceltaInGioco().get(id);
  if (!comando) return avvisa("Questa carta non si può scegliere: tocca una di quelle illuminate.");
  invia(comando);
}

// Inizia la scelta del bersaglio, sempre toccando la carta (o il giocatore, o la magia in pila) sul tavolo: mai un menu,
// e mai da solo anche se il bersaglio possibile è uno (Marco, 2026-12-24). `cosa`: la frase, se non è un bersaglio.
function chiediBersaglio(cmd, bersagli, nome, cosa = "") {
  if (!bersagli || !bersagli.length) return avvisa(`${nome}: in questo momento non c'è nessun bersaglio legale.`);
  magiaInAttesa = cmd;
  bersagliValidi = new Set(bersagli);
  document.body.classList.add("mirino");
  avvisa(`${cosa || `Tocca il bersaglio di ${nome}`}: sono illuminati quelli possibili (Esc o «Annulla» per tornare indietro).`);
  disegna();
}

// Ashnod's Transmogrant su una creatura che è già un artefatto (anche per un Transmogrant di prima): dice perché no
function giaArtefatto(rif) {
  const campo = partita.giocatori.flatMap((g) => g.campo);
  const fonte = campo.find((c) => magiaInAttesa && magiaInAttesa.startsWith(`attiva ${c.id} `));
  const scelta = campo.find((c) => c.id === rif);
  if (!fonte || !scelta || scelta.forza == null || !(fonte.attivabili || []).some((a) => a.tipo === "trasmuta")) return "";
  return `${scelta.nome} è già un artefatto: ${fonte.nome} può bersagliare solo una creatura che non lo è.`;
}

function scegliBersaglio(rif) {
  if (!eBersaglioValido(rif)) return avvisa(giaArtefatto(rif) || "Non è un bersaglio possibile: scegli tra quelli evidenziati, oppure «Annulla».");
  const magia = magiaInAttesa;
  magiaInAttesa = null;
  bersagliValidi = null;
  sceltaCimitero = null;
  document.body.classList.remove("mirino");
  invia(`${magia} su ${rif}`);
}

function azzeraScelteCombattimento() {
  inFondoScelte = new Set();
  attaccantiScelti = new Set();
  bloccanteScelto = null;
  blocchiScelti = [];
}

// Chi blocca chi: ogni attaccante bloccato ha un numero e un colore, uguali sui suoi bloccanti.
const COLORI_BLOCCO = ["#4f9be0", "#e0b33f", "#b46be0", "#3fc4c4", "#e07fb8", "#8fd05b"];  // non rosso: è degli attaccanti
function coppieBlocco() {
  const comb = partita.combattimento, coppie = new Map();  // id carta -> {n, colore, con: [id]}
  if (!comb || !comb.bloccanti_dichiarati) return coppie;
  let n = 0;
  for (const a of comb.attaccanti) {
    const bl = comb.blocchi[a] || [];
    if (!bl.length) continue;
    const segno = { n: ++n, colore: COLORI_BLOCCO[(n - 1) % COLORI_BLOCCO.length] };
    coppie.set(a, { ...segno, con: bl });
    for (const b of bl) {
      const prima = coppie.get(b);
      coppie.set(b, prima ? { ...prima, con: [...prima.con, a] } : { ...segno, con: [a] });
    }
  }
  return coppie;
}

function descriviBlocchi() {
  const comb = partita.combattimento, coppie = coppieBlocco();
  return comb.attaccanti.map((a) => {
    const c = coppie.get(a);
    return c ? `${c.con.map(nomeCarta).join(" + ")} blocca ${nomeCarta(a)} (${c.n})` : `${nomeCarta(a)} non bloccato`;
  }).join(" · ");
}

function nomeCarta(id) {
  for (const g of partita.giocatori) {
    const c = g.campo.find((x) => x.id === id);
    if (c) return c.nome;
  }
  return id;
}

// Le carte si mostrano con la loro immagine (cornice 1993, dal server). Se l'immagine non c'è (niente rete),
// resta una carta disegnata con nome, costo, tipo e testo.
const immaginiNonDisponibili = new Set();

function facciaTestuale(c) {
  return el("div", { className: "faccia-testo" + (c.colori_pedina ? ` pedina-${c.colori_pedina}` : "") },
    el("div", { className: "riga-nome" }, el("b", { textContent: c.nome }), el("span", { textContent: c.costo || "" })),
    el("div", { className: "riga-tipo", textContent: c.tipo || "" }),
    el("div", { className: "riga-testo", textContent: c.testo || "" }));
}

function faccia(c) {
  // sotto c'è sempre la carta disegnata: si vede mentre l'immagine arriva o se non arriva affatto
  const contenitore = el("div", { className: "faccia" }, facciaTestuale(c));
  // le pedine non hanno un'immagine su Scryfall con la cornice vecchia: solo quelle disegnate da noi (Rukh)
  if ((c.pedina && !IMMAGINI_PEDINE[c.nome]) || immaginiNonDisponibili.has(c.nome)) return contenitore;
  const img = el("img", { src: immagineDi(c.nome), alt: c.nome, draggable: false });
  img.onload = () => img.classList.add("caricata");
  img.onerror = () => { immaginiNonDisponibili.add(c.nome); img.remove(); };
  if (img.complete && img.naturalWidth) img.classList.add("caricata");
  contenitore.append(img);
  return contenitore;
}

// Le magie e abilità in pila che bersagliano questa carta: con più copie uguali in campo si vede quale (Marco,
// 2026-12-24: «quando bersagliano un Serendib e ne ho in campo 3, devo capire quale»).
function sottoTiro(id) {
  return partita.pila.filter((o) => (o.bersagli || []).includes(`carta:${id}`));
}

function cartaEl(c, azione) {
  const comb = partita.combattimento;
  const inBanda = comb && comb.bande && comb.bande.some((b) => b.includes(c.id));
  const classi = ["carta", c.giocabile && "giocabile", inBanda && "in-banda", c.tappata && "tappata", c.appena_entrata && "appena-entrata", c.danni && "ferita",
    comb && comb.attaccanti.includes(c.id) && "attaccante", comb && comb.bloccanti.includes(c.id) && "bloccante",
    (attaccantiScelti.has(c.id) || inFondoScelte.has(c.id) || bloccanteScelto === c.id || blocchiScelti.some(([, b]) => b === c.id)
      || sceltaCimitero === c.id) && "selezionata",
    classeScelta(c.id)];
  const e = el("div", { className: classi.filter(Boolean).join(" ") }, faccia(c));
  e.dataset.carta = c.nome;
  e.dataset.id = c.id;
  if (c.forza != null) e.append(el("span", { className: "pt", textContent: `${c.forza}/${c.costituzione - c.danni}` }));
  const blocco = coppieBlocco().get(c.id);
  const attacca = comb && comb.attaccanti.includes(c.id);
  const nota_combattimento = blocco ? (attacca ? `bloccato da ${blocco.con.map(nomeCarta).join(" + ")}` : `blocca ${blocco.con.map(nomeCarta).join(" + ")}`)
    : attacca ? (comb.bloccanti_dichiarati ? "non bloccato" : "attacca") : comb && comb.bloccanti.includes(c.id) && "blocca";
  const note = [c.copia_di && `${c.copia_di} (copia)`, c.incanta && `incanta ${c.incanta}`,
    c.scudi && (c.scudi > 1 ? `scudo ×${c.scudi}` : "scudo"),
    c.sogni && `💤 ${c.sogni} sogni`, c.scudi_danno && `previene ${c.scudi_danno}`,  // Rasputin Dreamweaver
    c.anche_artefatto && "⚙ artefatto", c.rubata && "rubata",  // Ashnod's Transmogrant; Control Magic, Steal Artifact
    c.terra_e && `è una ${c.terra_e}`,  // Phantasmal Terrain, Evil Presence
    c.testo_cambiato && `✎ ${c.tipo.includes("Land") ? c.tipo.split("—").pop().trim() : "testo cambiato"}`,  // Magical Hack
    c.passaterre && c.passaterre.length && `🌊 passa-${c.passaterre.join(", ")}`,  // Lord of Atlantis, War Barge
    c.trattiene && `tiene ${c.trattiene}`,  // Old Man of the Sea
    nota_combattimento].filter(Boolean);
  if (note.length) e.append(el("span", { className: "nota", textContent: note.join(" · ") }));
  const mire = sottoTiro(c.id);
  if (mire.length) {
    e.classList.add("sotto-tiro", mire.some((o) => o.controllore !== "Tu") ? "tiro-suo" : "tiro-mio");
    e.append(el("span", { className: "segno-tiro", textContent: "🎯" }));
  }
  if (blocco) {
    e.style.setProperty("--colore-blocco", blocco.colore);
    e.classList.add("in-blocco");
    e.append(el("span", { className: "segno-blocco", textContent: `⚔${blocco.n}` }));
  }
  e.title = [c.copia_di ? `${c.copia_di}, copia di ${c.nome}` : c.nome, c.tipo, c.costo, (c.abilita || []).join(", "), ...(c.attivabili || []).map((a) => "clic: " + a.testo),
    c.danni ? `${c.danni} danni` : "", c.appena_entrata ? "appena entrata" : "", c.tappata ? "tappata" : ""]
    .filter(Boolean).join(" · ");
  e.onclick = () => azione(c);
  return e;
}

function suCampo(c, mio) {
  ancoraVicine = c.id;
  if (magiaInAttesa) return scegliBersaglio(c.id);
  if (sceltaInGioco()) return toccaScelta(c.id);
  if (partita.richiesta === "attaccanti" && mio && c.forza != null) {
    attaccantiScelti.has(c.id) ? attaccantiScelti.delete(c.id) : attaccantiScelti.add(c.id);
    return disegna();
  }
  if (partita.richiesta === "bloccanti") {
    if (mio && c.forza != null && !c.tappata) {
      bloccanteScelto = c.id;
      blocchiScelti = blocchiScelti.filter(([, b]) => b !== c.id);
      avvisa(`Ora clicca la creatura attaccante che ${c.nome} deve bloccare.`);
    } else if (!mio && bloccanteScelto && partita.combattimento.attaccanti.includes(c.id)) {
      blocchiScelti.push([c.id, bloccanteScelto]);
      bloccanteScelto = null;
      avvisa("Blocco aggiunto. Conferma quando hai finito.");
    }
    return disegna();
  }
  if (!mio) return;
  const opzioni = [];
  if (c.puo_attaccare) opzioni.push([attaccantiScelti.has(c.id) ? "Non attaccare" : "⚔ Attacca", () => scegliAttaccante(c)]);
  (c.attivabili || []).forEach((a, i) => {
    if (a.ora) opzioni.push([`Attiva ${descriviAbilita(a.testo)}`, () => attivaAbilita(c, a, i)]);
    // abilità che ora non si può usare per mancanza di mana: si vede lo stesso, con il motivo
    else if (a.motivo && a.motivo.includes("mana")) opzioni.push([`✕ ${descriviAbilita(a.testo)}`, () => avvisa(a.motivo)]);
    if (a.in_combattimento) opzioni.push(["⚔ Anima e vai al combattimento", () => animaInCombattimento(c, i)]);
  });
  // mana a mano: tappi tu le terre (scegliendo il colore) e poi lanci; la magia usa prima il mana in riserva
  // per le terre (Mishra's Factory, City of Brass...) il mana viene per primo nel menu: è l'uso più frequente
  const voci_mana = c.mana_ora ? [...c.mana].map((col) => [[pallino(col), ` mana ${NOMI_MANA[col] || ""}`],
    () => invia(`tappa ${c.id} per ${col.toLowerCase()}`)]) : [];
  if (/\bLand\b/.test(c.tipo)) opzioni.unshift(...voci_mana); else opzioni.push(...voci_mana);
  if (!opzioni.length) {
    const senza = (c.attivabili || []).find((a) => a.senza_bersagli);
    if (senza && !c.tappata) return avvisa(`${c.nome}: ${senza.motivo}.`);
    return avvisa(c.tappata ? `${c.nome} è già tappata.` : `${c.nome} ora non può attaccare, usare abilità o dare mana.`);
  }
  if (opzioni.length === 1) return opzioni[0][1]();
  apriMenu(c, opzioni);
}

// «{1}: Mishra's Factory becomes a 2/2 ...» -> «{1}: becomes a 2/2 ...» accorciato per il menu
function descriviAbilita(testo) {
  const [costo, ...resto] = testo.split(":");
  const effetto = resto.join(":").trim();
  return `${costo}: ${effetto.length > 55 ? effetto.slice(0, 52) + "…" : effetto}`;
}

function scegliAttaccante(c) {
  attaccantiScelti.has(c.id) ? attaccantiScelti.delete(c.id) : attaccantiScelti.add(c.id);
  avvisa(attaccantiScelti.size ? `Attaccanti scelti: ${attaccantiScelti.size}. Premi «⚔ Attacca» accanto alle carte.` : "Nessun attaccante scelto.");
  disegna();
}

// Jade Statue si anima solo durante il combattimento: dalla principale 1 si passa al combattimento e la si anima
// subito, prima degli attacchi (poi la si tocca per attaccare, come le altre creature).
async function animaInCombattimento(c, i) {
  const anima = async () => {
    const ora = partita.giocatori[0].campo.find((x) => x.id === c.id);
    if (partita.fase === "combattimento" && ora && ora.attivabili[i] && ora.attivabili[i].ora) {
      const r = await invia(`attiva ${c.id} ${i + 1}`);
      if (r && !r.messaggio.startsWith("Mossa non valida")) avvisa(`${c.nome} è una creatura fino a fine combattimento: toccala per attaccare.`);
    } else avvisa(`${c.nome}: non si è arrivati al combattimento. ` + ($("messaggio").textContent || ""));
  };
  const r = await invia("passa");
  if (!r) return;
  await anima();
}

function attivaAbilita(c, a, i) {
  const cmd = `attiva ${c.id} ${i + 1}`;
  // «Sacrifice an artifact / a creature» (Atog...): tocchi sul tavolo il tuo artefatto (o la creatura) da sacrificare
  if (a.sacrifica && !a.bersaglio) {
    const adatte = partita.giocatori[0].campo.filter((x) => a.sacrifica === "artefatto"
      ? /Artifact/.test(x.tipo_attuale || x.tipo) : x.forza != null);
    if (!adatte.length) return avvisa(`Non hai ${a.sacrifica === "artefatto" ? "artefatti" : "creature"} da sacrificare.`);
    return chiediBersaglio(cmd, adatte.map((x) => `carta:${x.id}`), c.nome,
      `Tocca ${a.sacrifica === "artefatto" ? "l'artefatto" : "la creatura"} da sacrificare per ${c.nome}`
        + (a.tipo === "vita_costituzione" ? " (guadagni vita pari alla sua costituzione)" : ""));
  }
  if (a.bersaglio === "avversario" || (a.bersaglio && BERSAGLIO_OVVIO[c.nome])) return invia(`${cmd} su avversaria`);
  // Chaos Orb: tocchi la carta, poi l'Orb vola e la distrugge
  if (a.tipo === "chaos_orb") return chiediBersaglio(cmd, a.bersagli, c.nome, `Tocca la carta su cui far cadere ${c.nome}`);
  if (a.bersaglio === "creatura_tuo_cimitero") {  // Hell's Caretaker: il pop-up del tuo cimitero, come Regrowth
    if (!a.bersagli || !a.bersagli.length) return avvisa(`${c.nome}: nel tuo cimitero non ci sono creature.`);
    magiaInAttesa = cmd;
    titoloCimitero = `${c.nome}: scegli la creatura del tuo cimitero da rimettere in campo`;
    bersagliValidi = new Set(a.bersagli);
    sceltaCimitero = null;
    cimiteroAperto = "tu";
    return disegna();
  }
  if (a.bersaglio) return chiediBersaglio(cmd, a.bersagli, c.nome);
  invia(cmd);
}

// Menu sopra la carta quando un clic può voler dire più cose (attaccare, mana, abilità come Mishra's Factory).
// Si aggancia alla carta VERA sul tavolo (`menuPer`), non a una sua copia: cliccata nel riquadro «Puoi lanciare ora»,
// il riquadro si chiude e il menu restava a mezz'aria lontano dalla carta. Dopo ogni ridisegno lo si rimette a posto.
let menuPer = null;

function apriMenu(c, opzioni) {
  const menu = $("menu-carta");
  menu.replaceChildren(el("div", { className: "titolo-menu", textContent: c.nome }),
    ...opzioni.map(([testo, fai]) => {
      const b = bottone("", () => { chiudiMenu(); fai(); });
      b.append(...(Array.isArray(testo) ? testo : [testo]));  // testo o elementi (pallini del mana)
      return b;
    }));
  menuPer = c.id;
  menu.hidden = false;
  const carta = document.querySelector(`main .carta[data-id="${c.id}"]`);
  if (carta) carta.scrollIntoView({ block: "nearest", inline: "nearest" });
  posizionaMenu();
  if (carta && anteprima.classList.contains("visibile")) posizionaAnteprima(null, carta);  // non sotto il menu
}

function posizionaMenu() {
  if (menuPer == null) return;
  const menu = $("menu-carta");
  const carta = document.querySelector(`main .carta[data-id="${menuPer}"]`);
  if (!carta) return chiudiMenu();  // la carta non è più sul tavolo
  const r = carta.getBoundingClientRect();
  menu.style.left = `${Math.max(8, Math.min(r.left + scrollX, innerWidth + scrollX - menu.offsetWidth - 8))}px`;
  menu.style.top = `${r.top - menu.offsetHeight - 6 < 0 ? r.bottom + scrollY + 6 : r.top + scrollY - menu.offsetHeight - 6}px`;
}
document.querySelector("main").addEventListener("scroll", posizionaMenu, { passive: true });
addEventListener("resize", posizionaMenu);

function chiudiMenu() {
  menuPer = null;
  $("menu-carta").hidden = true;
}

async function attaccaConScelte() {
  const ids = [...attaccantiScelti];
  const attacca = async () => {
    if (partita.richiesta === "attaccanti") await invia(`attacca con ${ids.join(", ")}`);
    else avvisa("Non si è arrivati alla dichiarazione degli attaccanti: " + ($("messaggio").textContent || ""));
  };
  if (partita.richiesta !== "attaccanti") {  // dalla principale 1 si va al combattimento
    await invia("passa");
  }
  await attacca();
}

function bottone(testo, azione) {
  return el("button", { type: "button", textContent: testo, onclick: azione });
}

// Sideboard tra una partita e l'altra: `sb` = mazzo e sideboard come saranno dopo i cambi (null = nessun cambio).
// «+» e «−» parlano sempre del MAZZO, in tutte e due le colonne: «+» mette nel mazzo una copia dalla sideboard,
// «−» toglie una copia dal mazzo e la manda in sideboard.
let sb = null;
const conCarta = (e, nome) => { e.dataset.carta = nome; return e; };
const totale = (d) => Object.values(d).reduce((a, b) => a + b, 0);

function apriSideboard() {
  disegnaSideboard();
}

// i cambi valgono solo per l'incontro e la partita in cui si sono fatti (non dopo «Riprendi» un altro incontro)
function sbCorrente() {
  const inc = partita && partita.incontro;
  if (sb && (!inc || !inc.liste || sb.per !== `${partita.id}:${inc.numero}`)) sb = null;
  return sb;
}

function sbInPreparazione() {
  const l = partita.incontro.liste;
  return sbCorrente() || (sb = { per: `${partita.id}:${partita.incontro.numero}`, mazzo: { ...l.mazzo }, side: { ...l.sideboard } });
}

// da `sb` agli scambi che vuole il server: entra = dalla sideboard al mazzo, esce = dal mazzo alla sideboard
function cambiSideboard() {
  const cambi = { entra: {}, esce: {} };
  if (!sbCorrente()) return cambi;
  const prima = partita.incontro.liste.mazzo;
  for (const nome of new Set([...Object.keys(prima), ...Object.keys(sb.mazzo)])) {
    const d = (sb.mazzo[nome] || 0) - (prima[nome] || 0);
    if (d > 0) cambi.entra[nome] = d;
    if (d < 0) cambi.esce[nome] = -d;
  }
  return cambi;
}

function spostaCopia(da, a, nome) {
  const s = sbInPreparazione();
  if (!(s[da][nome] > 0)) return;
  s[da][nome] -= 1;
  s[a][nome] = (s[a][nome] || 0) + 1;
  disegnaSideboard();
}

// null se il mazzo ha ancora lo stesso numero di carte, altrimenti cosa manca
function sideboardSbilanciata() {
  if (!sbCorrente()) return null;
  const prima = totale(partita.incontro.liste.mazzo), dopo = totale(sb.mazzo);
  if (dopo === prima) return null;
  return dopo > prima ? `Il mazzo ha ${dopo} carte invece di ${prima}: togline ${dopo - prima}.`
    : `Il mazzo ha ${dopo} carte invece di ${prima}: aggiungine ${prima - dopo} dalla sideboard.`;
}

function disegnaSideboard() {
  const pannello = $("pannello-sideboard");
  const liste = partita.incontro && partita.incontro.liste;
  if (!liste) { pannello.hidden = true; return; }
  pannello.hidden = false;
  const ora = sbCorrente() || { mazzo: liste.mazzo, side: liste.sideboard };
  const prima = { mazzo: liste.mazzo, side: liste.sideboard };
  const colonna = (titolo, dove) => {
    const nomi = [...new Set([...Object.keys(prima[dove]), ...Object.keys(ora[dove])])].sort((a, b) => a.localeCompare(b));
    return el("div", { className: "colonna" },
      el("h3", { textContent: `${titolo} (${totale(ora[dove])})` }),
      ...nomi.map((nome) => {
        const q = ora[dove][nome] || 0, d = (ora.mazzo[nome] || 0) - (prima.mazzo[nome] || 0);  // cambio nel mazzo
        const meno = bottone("−", () => spostaCopia("mazzo", "side", nome));
        const piu = bottone("+", () => spostaCopia("side", "mazzo", nome));
        meno.disabled = !(ora.mazzo[nome] > 0);
        piu.disabled = !(ora.side[nome] > 0);
        meno.title = "Togli una copia dal mazzo (va in sideboard)";
        piu.title = "Metti nel mazzo una copia dalla sideboard";
        return el("div", { className: "riga-side" + (q ? "" : " esaurita") },
          conCarta(el("span", { textContent: `${q} ${nome}` }), nome),
          el("span", { className: "cambio", textContent: d ? (d > 0 ? `+${d} nel mazzo` : `−${-d} dal mazzo`) : "" }),
          meno, piu);
      }));
  };
  const scambi = totale(cambiSideboard().entra);
  const problema = sideboardSbilanciata();
  const conferma = bottone("Conferma", confermaSideboard);
  conferma.disabled = Boolean(problema) || !scambi;
  pannello.replaceChildren(
    el("h2", { textContent: `Sideboard prima della partita ${partita.incontro.numero + 1}` }),
    el("p", { className: "dettaglio", textContent: "«+» mette una copia nel mazzo (dalla sideboard), «−» la toglie dal mazzo (va in sideboard)." }),
    el("div", { className: "colonne" }, colonna("Mazzo", "mazzo"), colonna("Sideboard", "side")),
    el("p", { className: problema ? "ko" : "", textContent: problema || (scambi
      ? `${scambi} ${scambi === 1 ? "carta scambiata" : "carte scambiate"}: premi «Conferma» (o gioca la prossima partita, si applicano da soli).`
      : "Nessun cambio.") }),
    conferma,
    ...(sb ? [bottone("Azzera", () => { sb = null; disegnaSideboard(); })] : []),
    bottone("Chiudi", () => { $("pannello-sideboard").hidden = true; }));
}

async function confermaSideboard() {
  const problema = sideboardSbilanciata();
  if (problema) { avvisa(problema); return false; }
  const cambi = cambiSideboard();
  if (!totale(cambi.entra)) { sb = null; return true; }
  try {
    partita = await api(`/api/partite/${partita.id}/sideboard`, { method: "POST", body: JSON.stringify(cambi) });
    sb = null;
    avvisa(`Sideboard fatta: ${totale(cambi.entra)} ${totale(cambi.entra) === 1 ? "carta scambiata" : "carte scambiate"}.`);
    disegna();
    disegnaSideboard();
    return true;
  } catch (e) {
    avvisa("Errore: " + e.message);
    return false;
  }
}

async function prossimaPartita() {
  if (inAttesa) return;
  // cambi di sideboard non ancora confermati: si applicano prima di iniziare (o si resta qui se il mazzo non torna)
  if (sbCorrente() && !(await confermaSideboard())) { disegnaSideboard(); return; }
  inAttesa = true;
  $("pannello-sideboard").hidden = true;
  sb = null;
  try {
    partita = await api(`/api/partite/${partita.id}/prossima`, { method: "POST" });
    azzeraScelteCombattimento();
    avvisa(partita.richiesta === "mulligan" ? "Nuova partita: tieni la mano o fai mulligan." : "Nuova partita.");
    disegna();
  } catch (e) {
    avvisa("Errore: " + e.message);
  } finally {
    inAttesa = false;
  }
}

function disegnaBarraCombattimento() {
  const barra = $("barra-combattimento");
  const inc = partita.incontro;
  if (inc && partita.vincitore) {
    barra.hidden = false;
    const fine = inc.vincitore
      ? `Incontro finito: vince ${inc.vincitore} (${inc.vittorie["Tu"]}-${inc.vittorie["Avversaria"]}).`
      : partita.vincitore === "Pareggio"
        ? `Partita ${inc.numero} finita pari (non conta). Incontro ${inc.vittorie["Tu"]}-${inc.vittorie["Avversaria"]}.`
        : `Partita ${inc.numero} vinta da ${partita.vincitore}. Incontro ${inc.vittorie["Tu"]}-${inc.vittorie["Avversaria"]}.`;
    barra.replaceChildren(el("span", { textContent: fine }),
      bottone("🥋 Dove ho sbagliato?", () => apriMaestro("analisi")),
      ...(inc.prossima_possibile ? [bottone("Consiglio sideboard", mostraConsiglio), bottone("Sideboard", apriSideboard),
        bottone(`Partita ${inc.numero + 1}`, prossimaPartita)] : []),
      ...(inc.torneo && inc.vincitore ? [bottone("Torna al torneo", () => { location.href = `torneo.html?id=${inc.torneo}`; })] : []));
    disegnaAzioniVicine([]);
    return;
  }
  barra.hidden = true;  // le richieste stanno nella barra accanto alle carte (disegnaAzioniVicine)
  let contenuto = [];
  const riempi = (...n) => { contenuto = n; };
  if (partita.richiesta === "mulligan") {
    const m = partita.mulligan;
    riempi(...(m.tenuta
      ? [el("span", { textContent: `Clicca ${m.da_mettere_in_fondo} ${m.da_mettere_in_fondo === 1 ? "carta" : "carte"} della mano da mettere in fondo al mazzo.` }),
         bottone(`Metti in fondo (${inFondoScelte.size}/${m.da_mettere_in_fondo})`, () => invia(`in fondo ${[...inFondoScelte].join(", ")}`))]
      : [el("span", { textContent: m.fatti ? `Mano iniziale (mulligan fatti: ${m.fatti}).` : "Mano iniziale: la tieni?" }),
         bottone("Tengo", () => invia("tengo")),
         bottone("Mulligan", () => invia("mulligan"))]));
  } else if (partita.richiesta === "scelta" && partita.scelta.tipo === "cerca" && partita.scelta.dal_cimitero) {
    riempi(el("span", { textContent: `${partita.scelta.fonte}: scegli la carta nel riquadro in primo piano.` }));
  } else if (partita.richiesta === "scelta" && partita.scelta.tipo === "cerca") {
    // niente menu a tendina: le carte che si vedono si toccano, quelle del grimorio stanno nel pop-up; restano pulsanti
    // solo le risposte che non sono una carta (Worms of the Earth, Old Man of the Sea, «nessuna» di Kudzu)
    const sc = partita.scelta, inGioco = sceltaInGioco(), dalGrimorio = sceltaDalGrimorio();
    const testo = (sc.testo ? sc.testo.charAt(0).toUpperCase() + sc.testo.slice(1) : `${sc.fonte}: scegli una carta`)
      .replace(/([^.?!])$/, "$1.");
    riempi(el("span", { textContent: testo + (inGioco ? " Tocca la carta illuminata." : "") }),
      ...(dalGrimorio ? [bottone("Scegli la carta", () => { grimorioNascosto = false; disegna(); })]
        : sc.carte.filter((c) => !inGioco || !inGioco.has(c.id)).map((c) => bottone(c.nome, () => invia(`scelgo ${c.id}`)))));
  } else if (partita.richiesta === "scelta" && partita.scelta.tipo === "chain") {
    const sc = partita.scelta;
    riempi(el("span", { textContent: sc.testo }),
      bottone("Non copiare", () => invia("chain non copio")),
      bottone(`Paga ${sc.costo} e scegli il bersaglio`, () => chiediBersaglio("chain copia", sc.bersagli, "la copia di Chain Lightning")));
  } else if (partita.richiesta === "scelta" && partita.scelta.tipo === "sylvan") {
    riempi(el("span", { textContent: "Sylvan Library: rispondi nel riquadro in primo piano." }));
  } else if (partita.richiesta === "scelta" && partita.scelta.tipo === "salta_turno") {
    riempi(el("span", { textContent: partita.scelta.testo }),
      bottone(`Salto il turno e stappo ${partita.scelta.fonte}`, () => invia("salto il turno")),
      bottone("Gioco il turno", () => invia("gioco il turno")));
  } else if (partita.richiesta === "scelta" && partita.scelta.tipo === "danni") {
    const sc = partita.scelta;
    riempi(
      el("span", { textContent: `Banding: dividi i ${sc.danni} danni di ${sc.fonte}. Tocca la creatura che li prende tutti, oppure scrivi «danni 2 su …, 1 su …».` }));
  } else if (partita.richiesta === "scelta") {
    riempi(
      el("span", { textContent: `${partita.scelta.carta}: ${partita.scelta.testo}` }),
      bottone(`Paga ${partita.scelta.costo}`, () => invia("paga")),
      bottone("Non pago", () => invia("non pago")));
  } else if (partita.richiesta === "attaccanti") {
    riempi(
      el("span", { textContent: "Combattimento: clicca le creature che attaccano." }),
      bottone(`Attacca con le scelte (${attaccantiScelti.size})`, () => attaccantiScelti.size
        ? invia(`attacca con ${[...attaccantiScelti].join(", ")}`)
        : avvisa("Clicca prima le creature che attaccano (o «Non attacco»).")),
      ...(attaccantiScelti.size > 1 ? [bottone("Attacca in banda", () => invia(`attacca con ${[...attaccantiScelti].join(" + ")}`))] : []),
      bottone("Attacca con tutto", () => invia("attacca con tutto")),
      bottone("Nessun attacco", () => invia("non attacco")));
  } else if (partita.richiesta === "bloccanti") {
    const descrizione = blocchiScelti.map(([a, b]) => `${nomeCarta(b)} blocca ${nomeCarta(a)}`).join("; ");
    riempi(
      el("span", { textContent: descrizione || "Ti attaccano: clicca una tua creatura, poi l'attaccante da bloccare." }),
      bottone("Conferma blocchi", () => invia(blocchiScelti.length
        ? "blocca " + blocchiScelti.map(([a, b]) => `${a} con ${b}`).join("; ") : "nessun blocco")),
      bottone("Nessun blocco", () => invia("nessun blocco")),
      bottone("Ricomincia", () => { azzeraScelteCombattimento(); disegna(); }));
  }
  disegnaAzioniVicine(contenuto);
}

// Le azioni del momento ACCANTO ALLE CARTE (Marco, 2026-12-27: «vorrei muovere il mouse il meno possibile... vorrei
// tutto vicino alle carte»): una barra sul confine tra il tuo campo e quello dell'avversaria, allineata all'ultima carta
// toccata (attaccante, bloccante, carta con il menu), con i pulsanti del turno, delle richieste (attacchi, blocchi,
// mulligan, «paga»...) e «↶ Annulla». Prima stavano in alto a destra nel riquadro del turno e nella barra sopra il tavolo.
let ancoraVicine = null;  // id dell'ultima carta toccata sul tavolo

function disegnaAzioniVicine(richiesta) {
  const box = $("azioni-vicine");
  const pulsanti = partita.vincitore ? [] : azioniTurno();
  const annulla = partita.incontro && partita.incontro.annullabili && !partita.vincitore
    ? [el("button", { type: "button", className: "secondario", textContent: "↶ Annulla",
      title: "Torna a prima della tua ultima mossa (Ctrl+Z)", onclick: annullaMossa })] : [];
  const testo = richiesta.filter((n) => n.tagName === "SPAN");
  const bottoni = richiesta.filter((n) => n.tagName !== "SPAN");
  box.replaceChildren(...testo.map((t) => { t.className = "testo-vicino"; return t; }),
    el("div", { className: "azioni-turno" }, ...bottoni, ...pulsanti, ...annulla));
  box.hidden = !(bottoni.length || pulsanti.length || testo.length);
  posizionaVicine();
}

// Subito a destra delle tue creature e dei tuoi permanenti, all'altezza della loro fila (lì c'è posto: le carte
// partono da sinistra, il grimorio sta in fondo a destra); se non ci sta, accanto alle terre o alla mano. Se tutte le
// file sono piene: sul confine tra i due campi, sotto l'ultima carta toccata, senza coprire la pila. Ricalcolata dopo ogni disegno, allo scroll e al resize.
function posizionaVicine() {
  const box = $("azioni-vicine"), main = document.querySelector("main");
  if (!box || box.hidden || getComputedStyle(box).position === "fixed") return;  // telefono: fissa in basso (stile.css)
  const m = main.getBoundingClientRect(), tu = $("tu").getBoundingClientRect();
  const dx = main.scrollLeft - m.left, dy = main.scrollTop - m.top;
  // nell'ordine: accanto ai tuoi permanenti, alle tue terre, alla tua mano (la prima fila dove ci sta)
  const mucchi = $("tu").querySelector(".mucchi, .scheda-giocatore");
  const limite = (mucchi ? mucchi.getBoundingClientRect().left : m.right) - 10;
  const file = [$("tu").querySelector(".fila.permanenti"), $("tu").querySelector(".fila.terre"), $("mano").querySelector(".mano-carte")];
  for (const fila of file.filter(Boolean)) {
    const f = fila.getBoundingClientRect(), carte = [...fila.querySelectorAll(":scope > .carta")];
    const fine = carte.length ? Math.max(...carte.map((c) => c.getBoundingClientRect().right)) : f.left;
    const fineFila = fila === file[2] ? m.right - 10 : limite, posto = fineFila - fine - 14;
    if (posto < 200) continue;
    box.style.maxWidth = `${posto}px`;
    if (box.offsetHeight > f.height + 24) continue;
    box.style.left = `${fine + 14 + dx}px`;
    box.style.top = `${f.top + f.height / 2 - box.offsetHeight / 2 + dy}px`;
    return;
  }
  box.style.maxWidth = "";
  const carte = [...$("tu").querySelectorAll(".fila .carta")];
  const largo = box.offsetWidth, alto = box.offsetHeight;
  const carta = ancoraVicine != null && document.querySelector(`main .carta[data-id="${ancoraVicine}"]`);
  const r = (carta || carte[0] || $("tu")).getBoundingClientRect();
  let x = (carta ? r.left + r.width / 2 - largo / 2 : r.left) + dx;
  x = Math.max(main.scrollLeft + 8, Math.min(x, main.scrollLeft + main.clientWidth - largo - 8));
  const pila = $("sezione-pila");
  if (!pila.hidden) {  // non sopra la pila: accanto, dal lato dove c'è posto
    const p = pila.getBoundingClientRect(), pl = p.left + dx, pr = p.right + dx;
    if (x < pr + 8 && x + largo > pl - 8) x = pl - largo - 8 >= main.scrollLeft + 8 ? pl - largo - 8 : pr + 8;
  }
  box.style.left = `${x}px`;
  box.style.top = `${Math.max(main.scrollTop + 4, tu.top + dy - alto / 2)}px`;
}
document.querySelector("main").addEventListener("scroll", posizionaVicine, { passive: true });
addEventListener("resize", posizionaVicine);

// Pallino colorato al posto della lettera del mana (W bianco, U blu, B nero, R rosso, G verde, C incolore)
function pallino(colore) {
  return el("span", { className: `pallino pallino-${colore}`, title: NOMI_MANA[colore] || colore });
}

const NOMI_MANA = { W: "bianco", U: "blu", B: "nero", R: "rosso", G: "verde", C: "incolore" };

// Bersagli ovvi: non serve cliccarli (Mind Twist si gioca sempre sull'avversaria). Millstone NO: si può macinare
// anche il proprio grimorio (Field of Dreams, Sylvan Library), quindi si sceglie il giocatore.
const BERSAGLIO_OVVIO = { "Mind Twist": "avversaria", "Amnesia": "avversaria", "Mirror Universe": "avversaria" };

function chiediX(c) {
  if (!c.x) return "";
  const x = prompt(`${c.nome}: quanto vale X?`, "1");
  return x === null ? null : ` x=${parseInt(x, 10) || 0}`;
}

function suMano(c) {
  // scelte tra le carte della mano (scarto a fine turno, Recall...): basta cliccare la carta
  const sc = partita.scelta;
  if (partita.richiesta === "scelta" && sc && sc.carte && sc.carte.some((x) => x.id === c.id)) return invia(`scelgo ${c.id}`);
  if (!magiaInAttesa && sceltaInGioco()) return toccaScelta(c.id);
  if (partita.richiesta === "mulligan") {
    if (!partita.mulligan.tenuta) return;
    inFondoScelte.has(c.id) ? inFondoScelte.delete(c.id) : inFondoScelte.add(c.id);
    return disegna();
  }
  // Con un bersaglio da scegliere il motivo si dice subito: prima si illuminava il Sol Ring avversario, lo si toccava
  // e solo dopo arrivava «non hai abbastanza mana» (sembrava che Steal Artifact non funzionasse)
  if (c.bersaglio && c.motivo) return avvisa(`${c.nome} adesso non si può lanciare: ${c.motivo}.`);
  const x = chiediX(c);
  if (x === null) return;
  if (c.bersaglio && BERSAGLIO_OVVIO[c.nome]) return invia(`gioca ${c.nome}${x} su ${BERSAGLIO_OVVIO[c.nome]}`);
  if (c.bersaglio === "creatura_in_un_cimitero") {  // Animate Dead: il pop-up con tutti e due i cimiteri
    if (!c.bersagli || !c.bersagli.length) return avvisa(`${c.nome}: non ci sono creature nei cimiteri.`);
    magiaInAttesa = `gioca ${c.nome}${x}`;
    titoloCimitero = `${c.nome}: scegli la creatura da riportare in campo (dal tuo cimitero o da quello dell'avversaria)`;
    bersagliValidi = new Set(c.bersagli);
    sceltaCimitero = null;
    cimiteroAperto = "tutti";
    return disegna();
  }
  if (c.bersaglio === "carta_tuo_cimitero") {  // Regrowth: pop-up con il tuo cimitero, «Indietro» e «Conferma»
    if (!c.bersagli || !c.bersagli.length) return avvisa(`${c.nome}: il tuo cimitero è vuoto, non c'è niente da riprendere.`);
    magiaInAttesa = `gioca ${c.nome}${x}`;
    titoloCimitero = null;
    bersagliValidi = new Set(c.bersagli);
    sceltaCimitero = null;
    cimiteroAperto = "tu";
    return disegna();
  }
  if (c.bersaglio) return chiediBersaglio(`gioca ${c.nome}${x}`, c.bersagli, c.nome);
  invia(`gioca ${c.nome}${x}`);
}

const FASI = ["stap", "mantenimento", "pescata", "principale 1", "combattimento", "principale 2", "finale"];
const NOMI_FASI = { "stap": "Stap", "mantenimento": "Mantenimento", "pescata": "Pescata", "principale 1": "Principale 1",
  "combattimento": "Combattimento", "principale 2": "Principale 2", "finale": "Finale" };

// Spiegazione a parole di dove siamo nel turno, per chi non conosce le fasi.
function fase() {
  const p = partita, comb = p.combattimento, mio = p.attivo === "Tu";
  switch (p.fase) {
    case "stap": return "Stap: si stappano le carte di chi è di turno.";
    case "mantenimento": return mio && p.priorita === "Tu" && !p.pila.length
      ? "Mantenimento: è il momento delle abilità «solo nel mantenimento» (es. Mirror Universe): clicca la carta, oppure «Avanti»."
      : "Mantenimento: scattano gli effetti di inizio turno.";
    case "pescata": return mio ? "Pescata: peschi una carta." : "Pescata: l'avversaria pesca.";
    case "principale 1": return mio
      ? "Fase principale 1: gioca una terra (una per turno), creature, artefatti, incantesimi e stregonerie."
      : "Fase principale 1 dell'avversaria: sta giocando le sue carte.";
    case "combattimento":
      if (!comb || !comb.attaccanti_dichiarati) return mio ? "Combattimento: scegli chi attacca." : "Combattimento: l'avversaria sceglie chi attacca.";
      if (!comb.attaccanti.length) return "Combattimento: nessun attacco.";
      if (!comb.bloccanti_dichiarati) return mio ? "Combattimento: l'avversaria sceglie i bloccanti."
        : partita.richiesta === "bloccanti" ? "Combattimento: ti attaccano, scegli i bloccanti."
        : "Ti attaccano! Prima dei blocchi puoi usare abilità (es. animare Mishra's Factory) o istantanei.";
      if (!comb.danni_inflitti) return (comb.primo_passo_fatto ? "Danni di «attacca per primo» fatti. " : "Blocchi: ")
        + descriviBlocchi() + ". Ultima occasione per gli istantanei (es. Giant Growth) prima dei danni.";
      return "Danni del combattimento fatti.";
    case "principale 2": return mio ? "Fase principale 2: dopo il combattimento puoi ancora giocare carte." : "Fase principale 2 dell'avversaria.";
    case "finale": return mio ? "Fase finale: il turno sta per finire (con più di 7 carte in mano scarti)."
      : "Fase finale dell'avversaria: ultimo momento per i tuoi istantanei (es. Ancestral Recall) prima del tuo turno.";
  }
  return "";
}

// Con una giocata dell'avversaria in cima alla pila si suggeriscono solo le risposte che c'entrano (`risposta`):
// «In pila c'è Sedge Troll. Ora puoi usare: Disenchant» sembrava proporre Disenchant contro la creatura.
function giocabiliInMano() {
  const cima = partita.pila[partita.pila.length - 1];
  const contro = cima && cima.controllore !== "Tu";
  const mano = partita.giocatori[0].mano.filter((c) => c.giocabile && !/\bLand\b/.test(c.tipo) && (!contro || c.risposta));
  // anche le abilità dei permanenti in campo (Time Vault, Serpent Generator...), non quelle di mana
  const campo = contro ? [] : partita.giocatori[0].campo.filter((c) => (c.attivabili || []).some((a) => a.ora));
  return [...mano, ...campo].map((c) => c.nome);
}

function cosaFare() {
  const p = partita;
  if (p.richiesta === "mulligan") return "Guarda la tua mano: «Tengo» o «Mulligan».";
  if (p.richiesta === "attaccanti") return "Clicca le tue creature che attaccano, poi «Attacca con le scelte» (o «Nessun attacco»).";
  if (p.richiesta === "bloccanti") return "Clicca una tua creatura e poi l'attaccante che deve bloccare, poi «Conferma blocchi».";
  if (p.richiesta === "scelta") return sceltaInGioco()
    ? "Tocca la carta che scegli: sono illuminate quelle possibili." : "Rispondi alla scelta qui sotto.";
  if (p.priorita !== "Tu") return "L'avversaria sta giocando…";
  const carte = [...new Set(giocabiliInMano())];
  const puoi = carte.length ? ` Ora puoi usare: ${carte.join(", ")} (illuminate in verde).` : "";
  if (p.pila.length) return `In pila c'è ${p.pila[p.pila.length - 1].nome}.` + puoi + " Altrimenti «Lascia risolvere».";
  if (p.attivo === "Tu" && p.fase === "mantenimento")
    return "Mantenimento: è l'unico momento per usare Mirror Universe (scambia i punti vita). Oppure «Avanti».";
  if (p.attivo === "Tu" && p.fase === "principale 1")
    return ("Clicca una carta della mano per giocarla; clicca una tua creatura per attaccare o usare un'abilità." + puoi).trim();
  if (orbDaTappare().length) return "Tappa Winter Orb adesso: nel tuo turno stappi tutte le tue terre." + puoi;
  return (puoi || "Non hai carte da giocare in questo momento.").trim();
}

// I pulsanti dicono cosa succede davvero passando la priorità in quel momento.
// Pulsanti nel riquadro del turno per le abilità del momento (animare Mishra's Factory, Mirror Universe...)
function bottoniAbilita(adatta, etichetta) {
  return partita.giocatori[0].campo.flatMap((c) => (c.attivabili || []).map((a, i) => [c, a, i]))
    .filter(([, a]) => a.ora && adatta(a)).map(([c, a, i]) => bottone(etichetta(c), () => attivaAbilita(c, a, i)));
}

// Winter Orb: per stappare tutte le tue terre va tappata nel turno dell'avversaria (il tuo stap viene prima del tuo
// mantenimento). Con Relic Barrier o Icy Manipulator pronti: [fonte, numero dell'abilità, Orb], uno per ogni Orb stappata.
function orbDaTappare() {
  if (partita.attivo === "Tu" || partita.fase !== "finale" || partita.pila.length) return [];
  if (partita.giocatori[0].campo.filter((c) => /\bLand\b/.test(c.tipo) && c.tappata).length < 2) return [];
  const fonti = partita.giocatori[0].campo.flatMap((c) => (c.attivabili || []).map((a, i) => [c, a, i]))
    .filter(([, a]) => a.ora && a.tipo === "tappa").sort(([x], [y]) => (y.nome === "Relic Barrier") - (x.nome === "Relic Barrier"));
  return partita.giocatori.flatMap((g) => g.campo).filter((o) => o.nome === "Winter Orb" && !o.tappata)
    .flatMap((o) => fonti.slice(0, 1).map(([c, , i]) => [c, i, o]));
}

function azioniTurno() {
  const p = partita, comb = p.combattimento, mio = p.attivo === "Tu";
  if (magiaInAttesa) return [bottone("Annulla", annullaBersaglio)];
  if (attaccantiScelti.size && (p.fase === "principale 1" || p.richiesta === "attaccanti"))
    return [bottone(`⚔ Attacca con ${attaccantiScelti.size}`, attaccaConScelte), bottone("Annulla attacco", () => { attaccantiScelti = new Set(); disegna(); })];
  if (p.vincitore || p.richiesta || p.priorita !== "Tu") return [];
  if (p.pila.length) return [bottone("Lascia risolvere", () => invia("passa"))];
  if (mio && p.fase === "principale 1") return [bottone("⚔ Vai al combattimento", () => invia("passa")), bottone("Fine turno", () => invia("fine turno"))];
  if (mio && p.fase === "principale 2") return [bottone("Fine turno", () => invia("fine turno"))];
  if (mio && p.fase === "combattimento" && comb && comb.bloccanti_dichiarati && !comb.danni_inflitti && comb.attaccanti.length)
    return [bottone("Vai ai danni", () => invia("passa"))];
  if (p.fase === "mantenimento") {  // Mirror Universe (solo nel tuo) e Millstone con la cima scoperta (anche nel suo)
    const mill = partita.giocatori[0].campo.flatMap((c) => (c.attivabili || []).map((a, i) => [c, a, i]))
      .filter(([, a]) => a.ora && a.tipo === "macina").flatMap(([c, , i]) => [
        bottone("Macina l'avversaria", () => invia(`attiva ${c.id} ${i + 1} su avversaria`)),
        bottone("Macina il tuo grimorio", () => invia(`attiva ${c.id} ${i + 1} su me`))]);
    return [...(mio ? bottoniAbilita((a) => a.tipo === "scambia_vita", (c) => `Usa ${c.nome}`) : []), ...mill,
      bottone("Avanti", () => invia("passa"))];
  }
  if (mio) return [bottone("Avanti", () => invia("passa")), bottone("Fine turno", () => invia("fine turno"))];
  if (comb && comb.bloccanti_dichiarati && !comb.danni_inflitti && comb.attaccanti.length) return [bottone("Vai ai danni", () => invia("passa"))];
  if (comb && comb.attaccanti_dichiarati && !comb.bloccanti_dichiarati && comb.attaccanti.length)
    return [...bottoniAbilita((a) => a.tipo === "anima", (c) => `🛡 Anima ${c.nome} per bloccare`),
      bottone("Vai ai blocchi", () => invia("passa"))];
  if (p.fase === "finale") return [
    ...orbDaTappare().map(([c, i, o]) => bottone("Tappa Winter Orb", () => invia(`attiva ${c.id} ${i + 1} su ${o.id}`))),
    bottone("Passa al mio turno", () => invia("passa"))];
  return [bottone("Continua", () => invia("passa"))];
}

function disegnaTurno() {
  const banner = $("turno");
  banner.hidden = false;
  if (partita.vincitore) {
    banner.className = "finito";
    banner.replaceChildren(el("strong", { textContent: partita.vincitore === "Pareggio" ? "PARTITA PARI"
      : partita.vincitore === "Tu" ? "HAI VINTO LA PARTITA" : "HA VINTO L'AVVERSARIA" }),
      ...(partita.incontro && partita.incontro.annullabili ? [el("div", { className: "azioni-turno" },
        bottone("↶ Annulla l'ultima mossa", annullaMossa))] : []));
    return;
  }
  const mio = partita.attivo === "Tu";
  const tocca = partita.priorita === "Tu" || ["attaccanti", "bloccanti", "scelta", "mulligan"].includes(partita.richiesta);
  banner.className = mio ? "mio" : "suo";
  banner.replaceChildren(
    el("div", { className: "chi" },
      el("strong", { textContent: mio ? `IL TUO TURNO (${partita.turno})` : `TURNO DELL'AVVERSARIA (${partita.turno})` }),
      el("span", { className: "tocca" + (tocca ? " a-te" : ""), textContent: tocca ? "● tocca a te" : "○ aspetta" }),
      el("span", { className: "incontro-info", textContent: $("info").textContent })),  // nell'intestazione non ci sta
    el("ol", { className: "fasi" }, ...FASI.map((f) => el("li", {
      className: f === partita.fase ? "corrente" : "", textContent: NOMI_FASI[f] }))),
    // una riga sola: il testo intero sta nel title (Marco: «il tuo turno deve occupare meno spazio, più spazio al campo»)
    el("div", { className: "spiegazione", title: `${fase()} ${cosaFare()}` },
      el("span", { className: "fase-ora", textContent: fase() }), " ",
      el("span", { className: "cosa-fare", textContent: cosaFare() })));
}

const vitaPrima = {};  // per far lampeggiare i punti vita quando cambiano

function vitaEl(g, umano) {
  const prima = vitaPrima[g.nome];
  vitaPrima[g.nome] = g.vita;
  const classe = prima === undefined || prima === g.vita ? "" : g.vita < prima ? " scende" : " sale";
  const e = el("span", { className: "vita" + (umano ? " mia" : "") + classe + (g.vita <= 5 ? " bassa" : ""),
    title: "Punti vita" }, el("span", { className: "cuore", textContent: "♥" }), el("b", { textContent: g.vita }));
  if (prima !== undefined && prima !== g.vita)
    e.append(el("span", { className: "delta", textContent: (g.vita > prima ? "+" : "") + (g.vita - prima) }));
  return e;
}

let cimiteroAperto = null;  // "tu" / "avversaria" / null

function disegnaGiocatore(sezione, g, umano) {
  const mioTurno = partita.attivo === g.nome && !partita.vincitore;
  sezione.classList.toggle("di-turno", mioTurno);
  const arg = umano ? "me" : "avversaria";
  // Scheda a destra: punti vita grandi, carte in mano, mana in riserva. È anche il bersaglio «giocatore».
  const scheda = el("div", {
    className: "scheda-giocatore nome-giocatore" + (bersagliValidi ? (eBersaglioValido(arg) ? " bersaglio-valido" : " non-bersaglio") : ""),
    onclick: () => magiaInAttesa && scegliBersaglio(arg),
  },
    el("span", { className: "nome", textContent: umano ? "Tu" : "Avversaria" }),
    vitaEl(g, umano),
    ...(g.veleno ? [el("span", { className: "veleno" + (g.veleno >= 7 ? " bassa" : ""),
      title: "Segnalini veleno: con 10 si perde", textContent: `☠ ${g.veleno}/10` })] : []),
    ...(g.vigilie || []).map((v) => el("span", { className: "dato",  // All Hallow's Eve rimossa con segnalini urlo
      title: `${v.nome}: a ogni mantenimento perde un segnalino; a zero tutte le creature dei cimiteri tornano in campo`,
      textContent: `🎃 ${v.nome} ${v.urla}` })),
    ...(g.rukh_in_arrivo ? [el("span", { className: "dato",
      title: "Rukh Egg rotto: la pedina 4/4 volante entra all'inizio della prossima fase finale",
      textContent: `🐉 Rukh${g.rukh_in_arrivo > 1 ? ` ×${g.rukh_in_arrivo}` : ""} a fine turno` })] : []),
    ...(umano ? [] : [el("span", { className: "dato", textContent: `mano ${g.mano}` }),
      el("span", { className: "dorsi" }, ...Array.from({ length: Math.min(g.mano, 12) }, () => el("span", { className: "dorso" })))]),
    ...(g.riserva && g.riserva !== "vuota" ? [el("span", { className: "dato riserva", title: "Mana in riserva" },
      "mana ", ...[...g.riserva.matchAll(/\{(\w)\}/g)].map((m) => pallino(m[1])))] : []),
    ...(mioTurno ? [el("span", { className: "badge-turno", textContent: umano ? "tuo turno" : "suo turno" })] : []));
  const etichetta = (t) => el("div", { className: "etichetta", textContent: t });
  const fila = (carte, azione, classe = "") => el("div", { className: "fila " + classe }, ...carte.map((c) => cartaEl(c, azione)));
  const terre = g.campo.filter((c) => /\bLand\b/.test(c.tipo) && c.forza == null);
  const altri = g.campo.filter((c) => !terre.includes(c));
  const suQuesto = (c) => suCampo(c, umano);
  const righe = umano  // le tue file nell'ordine in cui le hai messe (trascinandole)
    ? [filaSpostabile(fila(nellOrdine(altri, "permanenti"), suQuesto, "permanenti"), "permanenti"),
      filaSpostabile(fila(nellOrdine(terre, "terre"), suQuesto, "terre"), "terre")]
    : [fila(terre, suQuesto, "terre"), fila(altri, suQuesto, "permanenti")];
  const campo = el("div", { className: "campo" }, ...righe);  // le file vuote tengono il loro spazio
  sezione.replaceChildren(el("div", { className: "area-giocatore" }, campo, mucchi(g, umano), scheda));
}

// Grimorio e cimitero come sul tavolo vero: il grimorio è coperto (si vede quante carte ha; con Field of Dreams
// la prima è scoperta), il cimitero mostra l'ultima carta finita lì e si apre con un clic.
function mucchi(g, umano) {
  const chiave = umano ? "tu" : "avversaria";
  const grimorio = el("div", { className: "mucchio grimorio", title: g.cima
      ? `Grimorio: ${g.grimorio} carte. In cima, scoperta per Field of Dreams: ${g.cima}` : `Grimorio: ${g.grimorio} carte (coperte)` },
    g.cima ? conCarta(el("div", { className: "carta mucchio-carta" }, faccia({ nome: g.cima, tipo: "", costo: "", testo: "" })), g.cima)
      : el("div", { className: "carta mucchio-carta dorso-grande" }),
    el("span", { className: "conta", textContent: g.grimorio }),
    el("span", { className: "nome-mucchio", textContent: g.cima ? "Grimorio\ncima scoperta" : "Grimorio" }));
  const ultima = g.cimitero[g.cimitero.length - 1];
  const cimitero = el("div", { className: "mucchio cimitero" + (g.cimitero.length ? " pieno" : ""),
    title: g.cimitero.length ? `Cimitero: ${g.cimitero.length} carte — clic per vederle tutte` : "Cimitero vuoto",
    onclick: (e) => { e.stopPropagation(); if (!g.cimitero.length) return; cimiteroAperto = cimiteroAperto === chiave ? null : chiave; disegna(); } },
    ultima ? conCarta(el("div", { className: "carta mucchio-carta" }, faccia(ultima)), ultima.nome)
      : el("div", { className: "carta mucchio-carta vuoto-mucchio" }),
    el("span", { className: "conta", textContent: g.cimitero.length }),
    el("span", { className: "nome-mucchio", textContent: "Cimitero" }));
  return el("div", { className: "mucchi" }, grimorio, cimitero);
}

// Il cimitero si apre in un riquadro con le immagini delle carte (l'ultima entrata per prima).
// Durante la scelta di un bersaglio (Regrowth) si clicca la carta lì dentro.
function regrowthInCorso() {
  return Boolean(magiaInAttesa && bersagliValidi && (cimiteroAperto === "tu" || cimiteroAperto === "tutti")
    && [...bersagliValidi].every((r) => r.startsWith("cimitero:")));
}

// Regrowth (e magie che bersagliano una carta del tuo cimitero): il cimitero in primo piano, si sceglie la carta,
// «Indietro» annulla il lancio, «Conferma» lancia la magia su quella carta.
let titoloCimitero = null;  // titolo del pop-up quando non è una magia come Regrowth (Hell's Caretaker)

function disegnaSceltaCimitero(box, g) {
  const nome = magiaInAttesa.replace(/^gioca\s+/, "").replace(/\s+x=\d+$/, "");
  const scelta = g.cimitero.find((c) => c.id === sceltaCimitero);
  box.replaceChildren(el("div", { className: "riquadro popup-scelta" },
    el("div", { className: "testata" }, el("h2", { textContent: titoloCimitero || `${nome}: scegli la carta del tuo cimitero da riprendere in mano` })),
    el("div", { className: "griglia-cimitero" }, ...g.cimitero.slice().reverse().map((c) => cartaEl(c, () => {
      if (!eBersaglioValido(c.id)) return avvisa("Questa carta non si può scegliere.");
      sceltaCimitero = sceltaCimitero === c.id ? null : c.id;
      disegna();
    }))),
    el("p", { className: "dettaglio", textContent: scelta ? `Scelta: ${scelta.nome}.` : "Clicca una carta." }),
    el("div", { className: "azioni-popup" },
      bottone("Indietro", () => { cimiteroAperto = null; sceltaCimitero = null; annullaBersaglio(); }),
      Object.assign(bottone("Conferma", () => { cimiteroAperto = null; scegliBersaglio(sceltaCimitero); }),
        { disabled: !scelta }))));
}

function disegnaCimitero() {
  const box = $("vista-cimitero");
  // «tutti» (Animate Dead): i due cimiteri insieme, prima il tuo
  const g = cimiteroAperto === "tu" ? partita.giocatori[0] : cimiteroAperto === "avversaria" ? partita.giocatori[1]
    : cimiteroAperto === "tutti" ? { cimitero: [...partita.giocatori[1].cimitero, ...partita.giocatori[0].cimitero] } : null;
  box.hidden = !g || !g.cimitero.length;
  if (box.hidden) return;
  if (regrowthInCorso()) return disegnaSceltaCimitero(box, g);
  box.replaceChildren(el("div", { className: "riquadro" },
    el("div", { className: "testata" },
      el("h2", { textContent: `Cimitero ${cimiteroAperto === "tu" ? "tuo" : "dell'avversaria"} (${g.cimitero.length})` }),
      bottone("✕", () => { cimiteroAperto = null; disegna(); })),
    el("div", { className: "griglia-cimitero" }, ...g.cimitero.slice().reverse().map((c) => cartaEl(c, () => {
      if (magiaInAttesa) { cimiteroAperto = null; scegliBersaglio(c.id); }
    })))));
}

// Pop-up delle scelte in primo piano: Sylvan Library e le carte da riprendere dal tuo cimitero (Recall).
function disegnaPopupScelta() {
  const box = $("popup-scelta");
  const sc = partita && partita.richiesta === "scelta" ? partita.scelta : null;
  const sylvan = Boolean(sc && sc.tipo === "sylvan");
  const recall = Boolean(sc && sc.tipo === "cerca" && sc.dal_cimitero);
  const grimorio = sceltaDalGrimorio();
  if (!grimorio) { sceltaNelGrimorio = null; grimorioNascosto = false; }
  box.hidden = !(sylvan || recall || (grimorio && !grimorioNascosto));
  if (!sylvan) { sylvanTenute = []; sylvanPer = null; }
  if (!recall) sceltaDalCimitero = null;
  if (sylvan) return disegnaSylvan(box, sc);
  if (recall) return disegnaRiprendiDalCimitero(box, sc);
  if (grimorio && !grimorioNascosto) return disegnaSceltaDalGrimorio(box, sc);
}

// Demonic Tutor, Transmute Artifact: le carte del tuo grimorio (una per nome, in ordine alfabetico) in primo piano.
// «Guarda il tavolo» chiude il riquadro senza rispondere; si riapre dal pulsante nella barra.
let sceltaNelGrimorio = null, grimorioNascosto = false;

function disegnaSceltaDalGrimorio(box, sc) {
  const scelta = sc.carte.find((c) => c.id === sceltaNelGrimorio);
  const conferma = bottone("Conferma", () => invia(`scelgo ${sceltaNelGrimorio}`));
  conferma.disabled = !scelta;
  const scorsa = box.querySelector(".popup-scelta") ? box.querySelector(".popup-scelta").scrollTop : 0;
  box.replaceChildren(el("div", { className: "riquadro popup-scelta" },
    el("h2", { textContent: sc.testo.charAt(0).toUpperCase() + sc.testo.slice(1) }),
    el("div", { className: "griglia-cimitero" }, ...sc.carte.map((c) => {
      const carta = el("div", { className: "carta" + (c.id === sceltaNelGrimorio ? " selezionata" : "") }, faccia(c));
      carta.dataset.carta = c.nome;
      carta.dataset.id = c.id;
      carta.onclick = () => { sceltaNelGrimorio = sceltaNelGrimorio === c.id ? null : c.id; disegna(); };
      return carta;
    })),
    el("p", { className: "dettaglio", textContent: scelta ? `Scelta: ${scelta.nome}.` : "Tocca la carta che vuoi." }),
    el("div", { className: "azioni-popup" }, bottone("Guarda il tavolo", () => { grimorioNascosto = true; disegna(); }), conferma)));
  box.querySelector(".popup-scelta").scrollTop = scorsa;
}

// Recall (e ogni scelta tra carte del tuo cimitero mentre una magia si risolve): il cimitero in primo piano, solo le
// carte che si possono scegliere sono cliccabili; «Conferma» la riprende. Non c'è «Indietro»: la magia si sta già
// risolvendo (resta «Annulla mossa»).
let sceltaDalCimitero = null;

function disegnaRiprendiDalCimitero(box, sc) {
  const candidate = new Set(sc.carte.map((c) => c.id));
  const cimitero = partita.giocatori[0].cimitero.slice().reverse();  // l'ultima entrata per prima
  if (!candidate.has(sceltaDalCimitero)) sceltaDalCimitero = null;
  const scelta = cimitero.find((c) => c.id === sceltaDalCimitero);
  const conferma = bottone("Conferma", () => invia(`scelgo ${sceltaDalCimitero}`));
  conferma.disabled = !scelta;
  box.replaceChildren(el("div", { className: "riquadro popup-scelta" },
    el("h2", { textContent: sc.testo.charAt(0).toUpperCase() + sc.testo.slice(1) }),
    el("div", { className: "griglia-cimitero" }, ...cimitero.map((c) => {
      const carta = cartaEl(c, () => {
        if (!candidate.has(c.id)) return avvisa("Questa carta non si può scegliere.");
        sceltaDalCimitero = sceltaDalCimitero === c.id ? null : c.id;
        disegna();
      });
      carta.classList.toggle("selezionata", c.id === sceltaDalCimitero);
      carta.classList.toggle("non-bersaglio", !candidate.has(c.id));
      return carta;
    })),
    el("p", { className: "dettaglio", textContent: scelta ? `Scelta: ${scelta.nome}.` : "Clicca la carta da riprendere in mano." }),
    el("div", { className: "azioni-popup" }, conferma)));
}

// Sylvan Library: le carte pescate in questo turno (di solito 3) in primo piano. Clicchi quelle che tieni: la prima è
// gratis, ogni altra costa 4 vite; le altre tornano in cima al grimorio (con due puoi scegliere quale sta sopra).
// Niente parte finché non premi «Conferma». Se pescare può far male (grimorio quasi vuoto, Underworld Dreams) il
// motore chiede prima «peschi due carte in più?».
let sylvanTenute = [];      // id delle carte tenute, nell'ordine dei clic
let sylvanScambia = false;  // le due carte rimesse: true = la seconda va sopra
let sylvanPer = null;       // a quale decisione si riferiscono le scelte (si azzerano quando cambia)

function disegnaSylvan(box, sc) {
  const chiave = `${partita.id}:${partita.turno}:${sc.fase}`;
  if (sylvanPer !== chiave) { sylvanTenute = []; sylvanScambia = false; sylvanPer = chiave; }
  const cartaSylvan = conCarta(el("div", { className: "carta grande" },
    faccia({ nome: "Sylvan Library", tipo: "Enchantment", costo: "{1}{G}", testo: sc.testo_carta })), "Sylvan Library");
  if (sc.fase === "pesca") {
    box.replaceChildren(el("div", { className: "riquadro popup-scelta" },
      el("h2", { textContent: "Sylvan Library: peschi due carte in più?" }), cartaSylvan,
      el("p", { className: "oracle", textContent: sc.testo_carta }),
      el("p", { className: "dettaglio", textContent: "Attenzione: pescare qui può costarti (grimorio quasi vuoto o "
        + "Underworld Dreams dell'avversaria). Se peschi, poi scegli quali carte tenere." }),
      el("div", { className: "azioni-popup" },
        bottone("Non pescare", () => invia("sylvan non pesco")),
        bottone("Pesca 2 carte in più", () => invia("sylvan pesco")))));
    return;
  }
  const gratis = sc.carte.length - sc.da_scegliere;  // quante si tengono senza pagare (di solito 1)
  const pagate = Math.max(0, sylvanTenute.length - gratis);
  const vitaDopo = sc.vita - 4 * pagate;
  const rimesse = sc.carte.filter((c) => !sylvanTenute.includes(c.id));
  if (sylvanScambia && rimesse.length === 2) rimesse.reverse();
  const voci = sc.carte.map((c) => {
    const i = sylvanTenute.indexOf(c.id);
    const carta = conCarta(el("div", { className: "carta" + (i >= 0 ? " selezionata" : "") },
      faccia({ nome: c.nome, tipo: "", costo: "", testo: "" })), c.nome);
    carta.onclick = () => {
      if (i >= 0) sylvanTenute.splice(i, 1);
      else if (sylvanTenute.length >= gratis && vitaDopo < 4) return avvisa(`Non hai abbastanza vite per tenerne un'altra (${vitaDopo}).`);
      else sylvanTenute.push(c.id);
      disegna();
    };
    const etichetta = i < 0 ? "Torna in cima al grimorio" : i < gratis ? "La tieni (gratis)" : "La tieni: −4 vite";
    return el("div", { className: "voce-sylvan" + (i >= 0 ? " tenuta" : "") }, carta,
      el("span", { className: "esito-sylvan" + (i >= gratis ? " paga" : ""), textContent: etichetta }));
  });
  const ordine = rimesse.length === 2
    ? el("div", { className: "ordine-sylvan" },
      el("span", { textContent: `In cima al grimorio: sopra ${rimesse[0].nome}, sotto ${rimesse[1].nome}` }),
      bottone("Scambia l'ordine", () => { sylvanScambia = !sylvanScambia; disegna(); }))
    : null;
  const tieni = sylvanTenute.slice(gratis);
  const comando = "sylvan" + (tieni.length ? ` tieni ${tieni.join(", ")}` : "")
    + (rimesse.length ? ` cima ${rimesse.map((c) => c.id).join(", ")}` : "");
  const conferma = bottone("Conferma", () => invia(comando));
  conferma.disabled = sylvanTenute.length < gratis;
  const quante = gratis === 1 ? "la carta che tieni" : `le ${gratis} carte che tieni`;
  box.replaceChildren(el("div", { className: "riquadro popup-scelta" },
    el("h2", { textContent: gratis ? `Sylvan Library: clicca ${quante}` : "Sylvan Library: clicca le carte che tieni" }),
    el("p", { className: "dettaglio", textContent: (gratis ? (gratis === 1 ? "La prima è gratis" : `Le prime ${gratis} sono gratis`)
      + "; se ne clicchi un'altra la tieni pagando 4 vite. " : "Ogni carta che tieni costa 4 vite. ")
      + "Le altre tornano in cima al grimorio." }),
    el("div", { className: "griglia-sylvan" }, ...voci),
    ...(ordine ? [ordine] : []),
    el("p", { className: "vite-sylvan", textContent: `Vite: ${sc.vita}` + (pagate ? ` → ${vitaDopo}` : "") }),
    el("div", { className: "azioni-popup" },
      bottone("Indietro", () => {
        if (!sylvanTenute.length) return avvisa("Non c'è niente da togliere: clicca le carte che tieni.");
        sylvanTenute.pop();
        disegna();
      }),
      conferma)));
}

function disegnaMano() {
  const g = partita.giocatori[0];
  $("mano").replaceChildren(el("div", { className: "etichetta", textContent: `La tua mano (${g.mano.length})` }),
    filaSpostabile(el("div", { className: "fila mano-carte" }, ...nellOrdine(g.mano, "mano").map((c) => cartaEl(c, suMano))), "mano"));
}

// ------------------------------------------------------------------------------------------- spostare le carte
// Marco (2026-11-21): «vorrei poter spostare le carte». Le tue carte in campo (terre e permanenti, ognuna nella sua
// fila) e quelle in mano si riordinano trascinandole; una carta della mano lasciata sul tuo campo si gioca (come il
// tocco). Col mouse si trascina e basta; col dito si tiene premuta la carta (compare l'anteprima) e poi si sposta:
// uno scorrimento veloce resta lo scorrimento della fila. L'ordine è solo del tavolo (il motore non ne sa niente):
// sta in localStorage per incontro; le carte nuove vanno in fondo, a destra.
const SOGLIA_TRASCINA = 6;    // px di movimento del mouse prima che un clic diventi un trascinamento
const ATTESA_DITO = 450;      // ms di pressione prima di poter trascinare col dito (come l'anteprima di comune.js)
let ordineCarte = {};         // fila -> id nell'ordine scelto
let ordinePer = null;         // id dell'incontro a cui si riferisce ordineCarte
let trascina = null;          // il trascinamento in corso
let clicDaIgnorare = false;   // il clic che il browser manda alla fine di un trascinamento

function ordineSalvato() {
  if (ordinePer !== partita.id) {
    ordinePer = partita.id;
    try { ordineCarte = JSON.parse(localStorage.getItem(`osa-ordine-${partita.id}`)) || {}; } catch { ordineCarte = {}; }
  }
  return ordineCarte;
}

function nellOrdine(carte, chiave) {
  const ordine = ordineSalvato()[chiave] || [];
  const posto = (c) => { const i = ordine.indexOf(c.id); return i < 0 ? ordine.length + carte.indexOf(c) : i; };
  return carte.slice().sort((a, b) => posto(a) - posto(b));
}

function salvaOrdine(chiave, ids) {
  ordineSalvato()[chiave] = ids;
  try { localStorage.setItem(`osa-ordine-${partita.id}`, JSON.stringify(ordineCarte)); } catch { /* solo una comodità */ }
}

function filaSpostabile(fila, chiave) {
  fila.dataset.fila = chiave;
  fila.classList.add("spostabile");
  return fila;
}

document.addEventListener("pointerdown", (e) => {
  const carta = e.target.closest(".fila.spostabile > .carta");
  if (!carta || trascina || (e.pointerType === "mouse" && e.button !== 0)) return;
  trascina = { carta, fila: carta.parentElement, id: carta.dataset.id, x: e.clientX, y: e.clientY, puntatore: e.pointerId,
    dito: e.pointerType !== "mouse", pronto: e.pointerType === "mouse", attivo: false, prima: null };
  if (trascina.dito) trascina.timer = setTimeout(() => { if (trascina) trascina.pronto = true; }, ATTESA_DITO);
});

document.addEventListener("pointermove", (e) => {
  const t = trascina;
  if (!t || e.pointerId !== t.puntatore) return;
  const dx = e.clientX - t.x, dy = e.clientY - t.y;
  if (!t.attivo) {
    if (Math.hypot(dx, dy) < SOGLIA_TRASCINA) return;
    if (!t.pronto) return finisciTrascina();  // il dito si è mosso subito: è uno scorrimento, non un trascinamento
    if (!t.carta.isConnected) return finisciTrascina();  // il tavolo è stato ridisegnato nel frattempo
    t.attivo = true;
    if (typeof nascondiAnteprima === "function") nascondiAnteprima();
    chiudiMenu();
    // la fila scorre (overflow) e taglierebbe la carta che ne esce: si trascina una copia sopra a tutto
    const r = t.carta.getBoundingClientRect(), w = t.carta.offsetWidth, h = t.carta.offsetHeight;
    t.copia = t.carta.cloneNode(true);
    t.copia.classList.add("trascinata");
    t.copia.classList.remove("inserisci-prima", "inserisci-dopo");
    Object.assign(t.copia.style, { left: `${r.left + r.width / 2 - w / 2}px`, top: `${r.top + r.height / 2 - h / 2}px`,
      width: `${w}px`, height: `${h}px` });
    t.copia.style.setProperty("--l", `${w}px`);
    document.body.append(t.copia);
    document.body.classList.add("trascinando");
    t.carta.classList.add("in-viaggio");
    // centri delle altre carte presi ADESSO, prima che lo spazio d'inserimento le sposti (niente sobbalzi)
    const base = t.fila.getBoundingClientRect().left - t.fila.scrollLeft;
    t.centri = [...t.fila.children].filter((c) => c !== t.carta && c.classList.contains("carta"))
      .map((c) => { const b = c.getBoundingClientRect(); return [c, b.left + b.width / 2 - base]; });
  }
  t.copia.style.translate = `${dx}px ${dy}px`;
  segnaInserimento(e.clientX, e.clientY);
});

// Dove andrebbe la carta: davanti alla prima carta della sua fila con il centro a destra del puntatore.
function segnaInserimento(x, y) {
  const t = trascina;
  t.fila.querySelectorAll(".inserisci-prima, .inserisci-dopo").forEach((c) => c.classList.remove("inserisci-prima", "inserisci-dopo"));
  $("tu").classList.remove("lascia-qui");
  const r = t.fila.getBoundingClientRect();
  t.dentro = y >= r.top - 30 && y <= r.bottom + 30;
  t.sulCampo = !t.dentro && t.fila.dataset.fila === "mano" && $("tu").contains(document.elementFromPoint(x, y));
  if (t.sulCampo) return $("tu").classList.add("lascia-qui");
  if (!t.dentro) return;
  const qui = x - r.left + t.fila.scrollLeft;
  t.prima = (t.centri.find(([, centro]) => centro > qui) || [null])[0];
  if (t.prima) t.prima.classList.add("inserisci-prima");
  else if (t.centri.length) t.centri[t.centri.length - 1][0].classList.add("inserisci-dopo");
}

function finisciTrascina(e) {
  const t = trascina;
  if (!t || (e && e.pointerId !== t.puntatore)) return;
  trascina = null;
  clearTimeout(t.timer);
  if (!t.attivo) return;
  clicDaIgnorare = true;
  setTimeout(() => { clicDaIgnorare = false; }, 400);
  t.copia.remove();
  document.body.classList.remove("trascinando");
  t.carta.classList.remove("in-viaggio");
  $("tu").classList.remove("lascia-qui");
  t.fila.querySelectorAll(".inserisci-prima, .inserisci-dopo").forEach((c) => c.classList.remove("inserisci-prima", "inserisci-dopo"));
  if (!e || e.type === "pointercancel" || !t.carta.isConnected) return;
  const chiave = t.fila.dataset.fila;
  if (t.sulCampo) {  // dalla mano al campo: la giochi, come toccandola
    const c = partita.giocatori[0].mano.find((x) => x.id === t.id);
    if (c && partita.richiesta !== "mulligan") suMano(c);
    return;
  }
  if (!t.dentro) return;  // lasciata altrove: torna al suo posto
  const ids = [...t.fila.children].map((c) => c.dataset.id).filter((id) => id && id !== t.id);
  const dove = t.prima ? ids.indexOf(t.prima.dataset.id) : ids.length;
  ids.splice(dove < 0 ? ids.length : dove, 0, t.id);
  salvaOrdine(chiave, ids);
  disegna();
}
document.addEventListener("pointerup", finisciTrascina);
document.addEventListener("pointercancel", finisciTrascina);
// Col dito, dopo la pressione, il movimento sposta la carta e non fa scorrere la fila né la pagina.
document.addEventListener("touchmove", (e) => { if (trascina && trascina.pronto && trascina.dito) e.preventDefault(); }, { passive: false });
document.addEventListener("click", (e) => {
  if (clicDaIgnorare) { clicDaIgnorare = false; e.stopPropagation(); e.preventDefault(); }
}, true);
document.addEventListener("contextmenu", (e) => { if (trascina && trascina.dito) e.preventDefault(); });

function disegna() {
  (partita.chaos_orb || []).forEach((l) => orbGiaVisti.add(l.chiave));  // già sul tavolo: niente animazione
  (partita.spazzate || []).forEach((l) => orbGiaVisti.add(l.chiave));
  (partita.riesumazioni || []).forEach((l) => orbGiaVisti.add(l.chiave));
  (partita.rukh_nati || []).forEach((l) => orbGiaVisti.add(l.chiave));
  const inc = partita.incontro;
  const annulla = $("annulla-mossa");
  annulla.hidden = !(inc && inc.annullabili);
  if (inc && inc.da_annullare) annulla.title = `Annulla «${inc.da_annullare}» (Ctrl+Z)`;
  const punteggio = inc ? `Incontro ${inc.vittorie["Tu"]}-${inc.vittorie["Avversaria"]} · partita ${inc.numero}` : "";
  $("info").textContent = punteggio + (inc && inc.mazzo_avversaria ? ` · contro ${inc.mazzo_avversaria}` : "");
  document.body.classList.toggle("mirino", Boolean(magiaInAttesa || sceltaInGioco()));
  disegnaTurno();
  disegnaGiocatore($("avversaria"), partita.giocatori[1], false);
  disegnaGiocatore($("tu"), partita.giocatori[0], true);
  disegnaMano();
  $("sezione-pila").hidden = !partita.pila.length;
  // Pila: a sinistra la cima (l'ultima lanciata, si risolve per prima), con numero d'ordine, chi l'ha messa e il bersaglio
  const pila = partita.pila.slice().reverse();
  $("pila").replaceChildren(...(pila.length
    ? pila.flatMap((o, i) => {
        const tipo = o.tipo === "abilita" ? "abilità" : o.tipo === "innesco" ? "innesco" : "magia";
        const voce = el("div", { className: `oggetto-pila ${o.controllore === "Tu" ? "mia" : "sua"}`
            + ` ${classeScelta(o.id, o.id_carta)}`,
          title: o.testo || o.nome,
          onclick: () => magiaInAttesa ? scegliBersaglio(o.id) : sceltaInGioco() && toccaScelta(o.id_carta) },
          el("span", { className: "ordine-pila", textContent: i === 0 ? "1° si risolve" : `${i + 1}°` }),
          el("div", { className: "mini-carta" }, faccia({ nome: o.carta, tipo: tipo, costo: "" })),
          el("div", { className: "dida-pila" },
            el("b", { textContent: `${o.nome}${o.x ? " X=" + o.x : ""}` }),
            el("div", { textContent: `${tipo} ${o.controllore === "Tu" ? "tua" : "dell'avversaria"}` }),
            ...(o.bersaglio ? [el("div", { className: "bersaglio-pila", textContent: "🎯 " + o.bersaglio })] : [])));
        voce.dataset.carta = o.carta;
        return i < pila.length - 1 ? [voce, el("span", { className: "freccia-pila", textContent: "→" })] : [voce];
      })
    : [el("span", { className: "dettaglio", textContent: "vuota" })]));
  $("aiuto-pila").textContent = pila.length > 1
    ? "Si risolve per prima la carta più a sinistra (l'ultima giocata), poi le altre verso destra." : "";
  disegnaBarraCombattimento();
  disegnaGiocataAvversaria();
  mostraFinePartita();
  if (inc && partita.vincitore) preparaMaestro(partita.id, inc.numero, inc.prossima_possibile);
  if (inc && partita.vincitore && $("fine-partita").hidden  // il Maestro rivede la partita dopo l'animazione
      && maestroMostratoPer !== `${partita.id}:${inc.numero}`) {
    maestroMostratoPer = `${partita.id}:${inc.numero}`;
    mostraMaestro(inc.numero, true);
  }
  if (inc && inc.prossima_possibile && $("fine-partita").hidden && $("maestro").hidden  // il consiglio arriva dopo l'animazione
      && consiglioMostratoPer !== `${partita.id}:${inc.numero}`) {
    consiglioMostratoPer = `${partita.id}:${inc.numero}`;  // a fine partita il consiglio compare da solo, una volta
    mostraConsiglio();
  }
  disegnaCimitero();
  disegnaPopupScelta();
  $("eventi").replaceChildren(...partita.eventi.slice().reverse().map((t) => el("li", { textContent: t })));
  posizionaMenu();  // le carte sono state ridisegnate: il menu aperto torna accanto alla sua
  posizionaVicine();
}

let inAttesa = false;  // una richiesta di gioco alla volta: un doppio clic non manda due comandi

// opzioni.forza: senza chiedere come pagare il mana (mossa già decisa, es. dal Maestro Miyagi). Ritorna la risposta
// del server (o null).
async function invia(testo, opzioni = {}) {
  if (inAttesa) return null;
  if (!opzioni.forza && !pagamento && /^(gioca|lancia|attiva) /.test(testo) && !/ pagando /.test(testo)
      && localStorage.getItem(MANA_DA_SOLO) !== "1") {
    const pagato = await chiediMana(testo);  // il riquadro «Paga il mana», se c'è da scegliere
    if (pagato === null) return null;  // «Indietro»: niente lancio
    testo = pagato;
  }
  inAttesa = true;
  // l'avversaria esperta a volte prova le opzioni prima di decidere: se la risposta tarda, lo si dice
  $("pensiero").textContent = "L'avversaria sta pensando…";
  const pensiero = setTimeout(() => { $("pensiero").hidden = false; }, 500);
  let r = null;
  try {
    r = await api(`/api/partite/${partita.id}/comando`, { method: "POST", body: JSON.stringify({ testo, forza: Boolean(opzioni.forza) }) });
    if (r.partita.richiesta !== partita.richiesta || !r.messaggio.startsWith("Mossa non valida")) azzeraScelteCombattimento();
    await animaChaosOrb(r.partita);  // sul tavolo di prima: l'Orb vola sulla carta colpita
    await animaSpazzate(r.partita);  // Armageddon: esplosione e via tutte le terre
    const riesumate = nuoveRiesumazioni(r.partita);  // prima di disegna, che le segna come già viste
    const rukh = nuoviRukh(r.partita);
    partita = r.partita;
    avvisa(r.messaggio);
    disegna();
    for (const l of rukh) await schiudiUovo(l);  // Rukh Egg: il drago esce dall'uovo e vola sulla sua carta
    for (const l of riesumate) await riesuma(l);  // Animate Dead: sul tavolo nuovo, la creatura risale dalla fossa
  } catch (e) {
    avvisa("Errore: " + e.message);
  } finally {
    clearTimeout(pensiero);
    $("pensiero").hidden = true;
    inAttesa = false;
  }
  return r;
}

// Chaos Orb: la carta parte dal suo posto, vola in alto girando su sé stessa (il «flip» da almeno 30 cm) e
// atterra sulla carta colpita, che sobbalza e sparisce. Si anima ogni lancio una volta sola (chiave = momento).
async function animaChaosOrb(nuova) {
  const lanci = (nuova && nuova.chaos_orb) || [];
  const nuovi = lanci.filter((l) => !orbGiaVisti.has(l.chiave));
  nuovi.forEach((l) => orbGiaVisti.add(l.chiave));
  if (!nuovi.length || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  for (const l of nuovi) await volaOrb(l);
}

// Armageddon: lampo al centro del tavolo, onda d'urto, le terre tremano e volano via verso i bordi.
async function animaSpazzate(nuova) {
  const nuove = ((nuova && nuova.spazzate) || []).filter((l) => !orbGiaVisti.has(l.chiave));
  nuove.forEach((l) => orbGiaVisti.add(l.chiave));
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  for (const l of nuove) {
    if (l.carta === "Armageddon") await esplosione(l.colpite);
    else if (l.carta === "Wrath of God") await luceDivina(l.colpite);
    else if (l.carta === "Shatterstorm") await tempestaDiSchegge(l.colpite);
  }
}

// Animate Dead (e All Hallow's Eve, Hell's Caretaker): cala la notte, sale la nebbia verde, la terra trema e si
// spacca sotto il posto della creatura, che risale dalla fossa grigia e spettrale tra zolle e anime, poi riprende colore.
const SVG_LAPIDE = `<svg viewBox="0 0 100 140" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs><linearGradient id="pietra" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8d9590"/>
    <stop offset=".55" stop-color="#5c6460"/><stop offset="1" stop-color="#2f3532"/></linearGradient></defs>
  <path d="M8 140 V52 Q8 6 50 6 Q92 6 92 52 V140 Z" fill="url(#pietra)" stroke="#1d221f" stroke-width="3"/>
  <path d="M16 136 V54 Q16 15 50 15 Q84 15 84 54 V136" fill="none" stroke="#a7afaa55" stroke-width="2"/>
  <text x="50" y="62" text-anchor="middle" font-family="Georgia, serif" font-size="20" font-weight="bold"
    fill="#262b28" stroke="#9aa39d" stroke-width=".6" letter-spacing="2">R.I.P.</text>
  <path d="M30 78 H70 M38 88 H62" stroke="#2a302c" stroke-width="3" stroke-linecap="round"/>
  <path d="M70 14 L66 28 L73 34 L68 44" fill="none" stroke="#1d221f" stroke-width="2"/>
  <path d="M22 100 L30 108 L26 118" fill="none" stroke="#1d221f" stroke-width="1.6"/>
  <path d="M8 140 V118 Q14 110 22 116 Q28 104 36 114 L36 140 Z M92 140 V112 Q84 106 78 114 Q72 108 68 118 L68 140 Z"
    fill="#2f5a32" opacity=".85"/>
</svg>`;

const SVG_MANO = `<svg viewBox="0 0 60 100" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs><linearGradient id="pelle-morta" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#6f8d5e"/>
    <stop offset=".6" stop-color="#4b6540"/><stop offset="1" stop-color="#2b3a25"/></linearGradient></defs>
  <g fill="url(#pelle-morta)" stroke="#1f2a1d" stroke-width="2" stroke-linejoin="round">
    <path d="M20 100 L22 62 Q14 58 12 50 L6 34 Q4 28 9 28 Q13 28 15 34 L19 44 L17 16 Q17 10 21.5 10 Q26 10 26 16
      L27 38 L29 8 Q29 2 33.5 2 Q38 2 38 8 L37 38 L41 14 Q42 8 46 9 Q50 10 49 16 L45 42 L50 26 Q52 21 55.5 23
      Q59 25 57 31 L50 56 Q47 64 40 66 L42 100 Z"/>
  </g>
  <g fill="none" stroke="#1f2a1d" stroke-width="1.4" stroke-linecap="round" opacity=".8">
    <path d="M20 24 H24 M31 18 H36 M42 26 L46 27 M8 38 L13 37 M50 36 L54 37"/>
    <path d="M24 72 Q30 76 37 72 M26 84 L33 82"/>
  </g>
  <path d="M31 50 Q34 56 30 60" fill="none" stroke="#3d1414" stroke-width="2"/>
</svg>`;

function nuoveRiesumazioni(nuova) {
  const nuove = ((nuova && nuova.riesumazioni) || []).filter((l) => !orbGiaVisti.has(l.chiave));
  nuove.forEach((l) => orbGiaVisti.add(l.chiave));
  return matchMedia("(prefers-reduced-motion: reduce)").matches ? [] : nuove;
}

function riesuma(l) {
  const visibile = (id) => [...document.querySelectorAll(`main .carta[data-id="${id}"]`)]  // quella sul campo, non copie nascoste
    .find((c) => c.getBoundingClientRect().width > 0);
  const carte = l.creature.map(visibile).filter(Boolean);
  if (!carte.length) return Promise.resolve();
  const DURATA = 4300;
  const notte = el("div", { className: "notte-dei-morti" });
  const nebbia = [el("div", { className: "nebbia-morti" }), el("div", { className: "nebbia-morti seconda" })];
  const scritta = el("div", { className: "scritta-spazzata scritta-morti", textContent: (l.fonte || "Animate Dead").toUpperCase() });
  document.body.append(notte, ...nebbia, scritta);
  const via = [notte, ...nebbia, scritta];
  const anim = [
    notte.animate([{ opacity: 0 }, { opacity: 1, offset: .18 }, { opacity: 1, offset: .82 }, { opacity: 0 }],
      { duration: DURATA, fill: "both" }),
    ...nebbia.map((n, i) => n.animate([
      { opacity: 0, transform: `translateX(${i ? 8 : -8}%)` }, { opacity: .85, offset: .3 },
      { opacity: .7, offset: .8 }, { opacity: 0, transform: `translateX(${i ? -8 : 8}%)` }],
      { duration: DURATA, easing: "ease-in-out", fill: "both" })),
    scritta.animate([{ opacity: 0, transform: "translate(-50%,-50%) scale(1.25)", filter: "blur(8px)" },
      { opacity: 1, transform: "translate(-50%,-50%) scale(1)", filter: "blur(0)", offset: .25 },
      { opacity: .55, offset: .32 }, { opacity: 1, offset: .38 },  // tremolio, come una candela
      { opacity: 1, transform: "translate(-50%,-50%) scale(1)", offset: .75 },
      { opacity: 0, transform: "translate(-50%,-62%) scale(.96)", filter: "blur(6px)" }],
      { duration: DURATA - 300, delay: 150, fill: "both" }),
    document.querySelector("main").animate([{ transform: "translate(0,0)" }, { transform: "translate(-3px,2px)" },
      { transform: "translate(3px,-1px)" }, { transform: "translate(-2px,-2px)" }, { transform: "translate(2px,1px)" },
      { transform: "translate(0,0)" }], { duration: 700, delay: 500, iterations: 2 }),
  ];
  carte.forEach((c, i) => {
    const r = c.getBoundingClientRect();
    const ritardo = 700 + i * 220;
    const fossa = el("div", { className: "fossa" });
    Object.assign(fossa.style, { left: `${r.left - r.width * .25}px`, top: `${r.bottom - r.height * .22}px`,
      width: `${r.width * 1.5}px`, height: `${r.height * .44}px` });
    // la lapide dietro la fossa e la mano che esce dalla terra (ritagliata dal terreno: `.terreno-mano`)
    const hL = Math.max(r.height * 1.3, 120), wL = hL * .72;
    const lapide = el("div", { className: "lapide", innerHTML: SVG_LAPIDE });
    Object.assign(lapide.style, { left: `${r.left + r.width / 2 - wL / 2}px`, top: `${r.bottom - hL * .92}px`,
      width: `${wL}px`, height: `${hL}px` });
    const hM = Math.max(r.height * .85, 80), wM = hM * .62;
    const terreno = el("div", { className: "terreno-mano" });
    Object.assign(terreno.style, { left: `${r.left + r.width / 2 - wM / 2 + r.width * .28}px`, top: `${r.bottom - hM}px`,
      width: `${wM}px`, height: `${hM}px` });
    const mano = el("div", { className: "mano-morta", innerHTML: SVG_MANO });
    terreno.append(mano);
    const fantasma = c.cloneNode(true);  // la copia sta sopra la notte; la carta vera ricompare alla fine
    fantasma.classList.add("morto-che-risale");
    Object.assign(fantasma.style, { left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px` });
    document.body.append(lapide, fossa, terreno, fantasma);
    via.push(lapide, fossa, terreno, fantasma);
    c.style.visibility = "hidden";
    anim.push(lapide.animate([{ opacity: 0, transform: "translateY(18px) rotate(-6deg)" },
      { opacity: 1, transform: "translateY(0) rotate(-3deg)", offset: .2 }, { opacity: 1, offset: .82 },
      { opacity: 0, transform: "translateY(6px) rotate(-3deg)" }],
      { duration: DURATA - ritardo + 300, delay: ritardo - 600, easing: "ease-out", fill: "both" }));
    anim.push(fossa.animate([{ opacity: 0, transform: "scaleX(.2)" }, { opacity: 1, transform: "scaleX(1)", offset: .25 },
      { opacity: 1, offset: .75 }, { opacity: 0 }], { duration: DURATA - ritardo, delay: ritardo - 300, fill: "both" }));
    anim.push(mano.animate([  // la mano artiglia l'aria, scuote la terra, poi si apre e resta tesa
      { transform: "translateY(100%) rotate(0)" },
      { transform: "translateY(35%) rotate(-8deg)", offset: .25 },
      { transform: "translateY(40%) rotate(6deg)", offset: .35 },
      { transform: "translateY(0) rotate(-4deg)", offset: .55 },
      { transform: "translateY(2%) rotate(5deg)", offset: .7 },
      { transform: "translateY(0) rotate(-2deg)", offset: .85, opacity: 1 },
      { transform: "translateY(15%) rotate(0)", opacity: 0 }],
      { duration: 2600, delay: ritardo, easing: "ease-out", fill: "both" }));
    anim.push(fantasma.animate([
      { transform: `translateY(${r.height * .9}px) scale(.92)`, clipPath: "inset(0 0 100% 0)", opacity: 0,
        filter: "grayscale(1) brightness(.35) sepia(1) hue-rotate(70deg) saturate(3)" },
      { transform: `translateY(${r.height * .55}px) rotate(-2deg) scale(.95)`, clipPath: "inset(0 0 45% 0)", opacity: 1,
        filter: "grayscale(1) brightness(.5) sepia(1) hue-rotate(70deg) saturate(3)", offset: .3 },
      { transform: `translateY(${r.height * .35}px) rotate(2deg)`, clipPath: "inset(0 0 25% 0)", offset: .45 },
      { transform: `translateY(${-r.height * .3}px) scale(1.5)`, clipPath: "inset(0 0 0 0)",
        filter: "grayscale(.6) brightness(.85) sepia(.6) hue-rotate(70deg) saturate(2) drop-shadow(0 0 14px #7dff9a)", offset: .7 },
      { transform: "translateY(0) scale(1)", clipPath: "inset(0 0 0 0)", opacity: 1, filter: "none" }],
      { duration: 1900, delay: ritardo + 1000, easing: "cubic-bezier(.35,.1,.25,1)", fill: "both" }));
    for (let k = 0; k < 9; k++) {  // zolle di terra che saltano quando la mano esce dalla fossa
      const z = el("div", { className: "zolla" });
      Object.assign(z.style, { left: `${r.left + r.width * (.15 + Math.random() * .7)}px`, top: `${r.bottom - 6}px` });
      document.body.append(z); via.push(z);
      const dx = (Math.random() - .5) * r.width * 1.6, su = -(30 + Math.random() * 70);
      anim.push(z.animate([{ opacity: 0, transform: "translate(0,0)" },
        { opacity: 1, transform: `translate(${dx * .5}px, ${su}px) rotate(${Math.random() * 360}deg)`, offset: .45 },
        { opacity: 0, transform: `translate(${dx}px, 30px) rotate(${Math.random() * 720}deg)` }],
        { duration: 900, delay: ritardo + 150 + Math.random() * 500, easing: "ease-out", fill: "both" }));
    }
    for (let k = 0; k < 7; k++) {  // anime verdi che salgono a spirale dalla fossa
      const a = el("div", { className: "anima-verde" });
      Object.assign(a.style, { left: `${r.left + r.width * Math.random()}px`, top: `${r.bottom - 10}px` });
      document.body.append(a); via.push(a);
      const deriva = (Math.random() - .5) * 60;
      anim.push(a.animate([{ opacity: 0, transform: "translate(0,0) scale(.6)" },
        { opacity: .9, transform: `translate(${deriva}px, ${-r.height * .5}px) scale(1)`, offset: .4 },
        { opacity: 0, transform: `translate(${-deriva}px, ${-r.height * 1.4}px) scale(1.6)` }],
        { duration: 1800, delay: ritardo + Math.random() * 900, easing: "ease-out", fill: "both" }));
    }
  });
  return Promise.all(anim.map((a) => a.finished)).finally(() => {
    via.forEach((e) => e.remove());
    carte.forEach((c) => { c.style.visibility = ""; });
  });
}

function scrittaGrande(testo, classe, durata = 1900, ritardo = 0) {
  const s = el("div", { className: `scritta-spazzata ${classe}`, textContent: testo });
  document.body.append(s);
  return s.animate([{ opacity: 0, transform: "translate(-50%,-50%) scale(.5)" },
    { opacity: 1, transform: "translate(-50%,-50%) scale(1.05)", offset: 0.2 },
    { opacity: 1, transform: "translate(-50%,-50%) scale(1)", offset: 0.8 },
    { opacity: 0, transform: "translate(-50%,-50%) scale(1.2)" }], { duration: durata, delay: ritardo, fill: "both" })
    .finished.finally(() => s.remove());
}

// --- Animazioni delle grandi magie (2026-12-16, Marco: «allungale a 4 secondi e raffinale con più elementi») ---
const DURATA_GRANDE = 4000;
const caso = (a, b) => a + Math.random() * (b - a);

// una scena: elementi aggiunti al body e animazioni; fine() aspetta tutto e toglie gli elementi
function scena() {
  const elementi = [], attese = [];
  return {
    metti(classe, stile = {}, props = {}) {
      const e = el("div", { className: classe, ...props });
      Object.assign(e.style, stile);
      document.body.append(e); elementi.push(e);
      return e;
    },
    anima(e, fotogrammi, opzioni) {
      const a = e.animate(fotogrammi, { fill: "both", ...opzioni });
      attese.push(a.finished.catch(() => {}));
      return a;
    },
    aspetta(p) { attese.push(p); },
    fine() { return Promise.all(attese).finally(() => elementi.forEach((e) => e.remove())); },
  };
}

function carteSulTavolo(ids) {
  return ids.map((id) => [...document.querySelectorAll(`main .carta[data-id="${id}"]`)]
    .find((c) => c.getBoundingClientRect().width > 0)).filter(Boolean);
}

// Rukh Egg (2026-12-24, Marco: «fai un'animazione di un drago che esce dall'uovo»): l'uovo trema e si crepa, il guscio
// salta, spunta un draghetto, che tra le fiamme cresce fino al drago della pedina (stesso disegno di pedina_rukh.svg) e
// vola sulla sua carta. Personaggi nostri, non quelli di altri giochi.
const SVG_COLORI_DRAGO = `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
  <linearGradient id="dr-ala" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d8412a"/><stop offset="1" stop-color="#5e130e"/></linearGradient>
  <linearGradient id="dr-corpo" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#7c1a12"/><stop offset=".5" stop-color="#e2502f"/><stop offset="1" stop-color="#7c1a12"/></linearGradient>
  <radialGradient id="dr-guscio" cx=".38" cy=".3" r=".85"><stop offset="0" stop-color="#f7ecd2"/><stop offset=".55" stop-color="#c9a987"/><stop offset="1" stop-color="#5d4034"/></radialGradient>
</defs></svg>`;
const CREPA = "20 206 62 178 92 212 128 170 160 208 196 172 230 210 268 176 300 204";
const MACCHIE = `<g fill="#8b3a28" opacity=".55"><ellipse cx="110" cy="130" rx="20" ry="14"/><ellipse cx="205" cy="96" rx="15" ry="19"/>
  <ellipse cx="236" cy="160" rx="12" ry="9"/><ellipse cx="84" cy="262" rx="18" ry="13"/><ellipse cx="176" cy="292" rx="24" ry="15"/>
  <ellipse cx="248" cy="252" rx="14" ry="19"/><ellipse cx="150" cy="60" rx="11" ry="8"/></g>`;
const mezzoGuscio = (id, sopra) => `<svg viewBox="0 0 320 380" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs><clipPath id="${id}"><polygon points="${sopra ? "0,0 0,206" : "0,380 0,206"} ${CREPA} ${sopra ? "320,204 320,0" : "320,204 320,380"}"/></clipPath></defs>
  ${sopra ? "" : `<ellipse cx="160" cy="200" rx="128" ry="26" fill="#2a120d"/>`}
  <g clip-path="url(#${id})"><path d="M160 14 C238 14 296 132 296 222 C296 312 236 366 160 366 C84 366 24 312 24 222 C24 132 82 14 160 14 Z"
    fill="url(#dr-guscio)" stroke="#2c1710" stroke-width="6"/>${MACCHIE}</g>
  ${sopra ? `<polyline class="crepa-luce" points="${CREPA}" pathLength="1"/><polyline class="crepa" points="${CREPA}" pathLength="1"/>
    <path class="crepa" d="M128 170 L118 128 L138 98 M196 172 L212 134 L198 112" pathLength="1"/>` : ""}</svg>`;
const SVG_DRAGHETTO = `<svg viewBox="0 0 240 260" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <g stroke="#2c0806" stroke-width="5" stroke-linejoin="round" stroke-linecap="round">
    <g class="alina"><path d="M78 168 C56 146 36 140 16 146 C26 156 26 166 22 178 C36 174 44 180 48 192 C58 186 70 188 80 196 Z" fill="url(#dr-ala)"/></g>
    <g transform="translate(240 0) scale(-1 1)"><g class="alina"><path d="M78 168 C56 146 36 140 16 146 C26 156 26 166 22 178 C36 174 44 180 48 192 C58 186 70 188 80 196 Z" fill="url(#dr-ala)"/></g></g>
    <path d="M120 142 C84 144 70 180 74 214 C78 244 98 254 120 254 C142 254 162 244 166 214 C170 180 156 144 120 142 Z" fill="url(#dr-corpo)"/>
    <path d="M120 164 C102 166 95 186 97 212 C99 232 109 240 120 240 C131 240 141 232 143 212 C145 186 138 166 120 164 Z" fill="#ffd9a0" stroke-width="3"/>
    <path d="M86 190 C74 194 70 204 76 212 M154 190 C166 194 170 204 164 212" fill="none" stroke="#9c2417" stroke-width="13"/>
    <path d="M76 42 C66 30 64 20 68 8 C78 16 88 24 94 34 Z M164 42 C174 30 176 20 172 8 C162 16 152 24 146 34 Z" fill="#f4e3b8"/>
    <path d="M120 26 C74 26 48 58 50 94 C52 130 84 152 120 152 C156 152 188 130 190 94 C192 58 166 26 120 26 Z" fill="#cf4029"/>
    <path d="M112 28 L120 12 L128 28 Z" fill="#7c1a12"/>
    <ellipse cx="120" cy="126" rx="38" ry="22" fill="#e87449" stroke-width="3"/>
  </g>
  <g class="occhi"><ellipse cx="86" cy="88" rx="17" ry="21" fill="#2c0806"/><ellipse cx="154" cy="88" rx="17" ry="21" fill="#2c0806"/>
    <ellipse cx="86" cy="93" rx="12" ry="13" fill="#e8b020"/><ellipse cx="154" cy="93" rx="12" ry="13" fill="#e8b020"/>
    <ellipse cx="86" cy="91" rx="4.5" ry="12" fill="#2c0806"/><ellipse cx="154" cy="91" rx="4.5" ry="12" fill="#2c0806"/>
    <circle cx="92" cy="79" r="6" fill="#fff"/><circle cx="160" cy="79" r="6" fill="#fff"/></g>
  <path d="M108 118 l3 3 M132 118 l-3 3 M100 132 Q120 146 140 132" fill="none" stroke="#2c0806" stroke-width="4.5" stroke-linecap="round"/>
  <path d="M108 136 l4 9 l5 -7 Z M132 136 l-4 9 l-5 -7 Z" fill="#fff" stroke="#2c0806" stroke-width="1.5"/>
</svg>`;
const SVG_DRAGO = `<svg viewBox="44 66 400 340" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
    <path d="M250 300 C262 336 300 340 312 366 C318 380 306 392 292 384 C300 372 288 366 270 360 C246 350 232 330 230 302 Z" fill="url(#dr-corpo)" stroke="#2c0806" stroke-width="4" stroke-linejoin="round"/>
    <path d="M292 384 L272 396 L280 374 Z" fill="#f28a4b" stroke="#2c0806" stroke-width="3" stroke-linejoin="round"/>
    <g class="ala">
      <path d="M232 214 C206 176 172 134 120 106 C100 112 78 126 58 150 C70 160 74 176 70 200 C88 194 102 202 108 226 C124 214 142 222 150 248 C164 236 182 242 192 266 C204 258 220 256 234 264 Z" fill="url(#dr-ala)" stroke="#2c0806" stroke-width="4" stroke-linejoin="round"/>
      <path d="M120 106 C108 134 88 170 70 200 M120 106 C122 146 118 188 108 226 M120 106 C140 152 150 202 150 248 M120 106 C160 156 184 210 192 266" fill="none" stroke="#2c0806" stroke-width="3" opacity=".7"/>
      <path d="M232 214 C206 176 172 134 120 106" fill="none" stroke="#f28a4b" stroke-width="7" stroke-linecap="round"/>
      <path d="M120 106 L108 84 L130 100 Z" fill="#f4e3b8" stroke="#2c0806" stroke-width="2.5"/>
    </g>
    <g transform="translate(488 0) scale(-1 1)"><g class="ala">
      <path d="M232 214 C206 176 172 134 120 106 C100 112 78 126 58 150 C70 160 74 176 70 200 C88 194 102 202 108 226 C124 214 142 222 150 248 C164 236 182 242 192 266 C204 258 220 256 234 264 Z" fill="url(#dr-ala)" stroke="#2c0806" stroke-width="4" stroke-linejoin="round"/>
      <path d="M120 106 C108 134 88 170 70 200 M120 106 C122 146 118 188 108 226 M120 106 C140 152 150 202 150 248 M120 106 C160 156 184 210 192 266" fill="none" stroke="#2c0806" stroke-width="3" opacity=".7"/>
      <path d="M232 214 C206 176 172 134 120 106" fill="none" stroke="#f28a4b" stroke-width="7" stroke-linecap="round"/>
      <path d="M120 106 L108 84 L130 100 Z" fill="#f4e3b8" stroke="#2c0806" stroke-width="2.5"/>
    </g></g>
    <path d="M214 288 C202 300 200 318 208 328 M274 288 C286 300 288 318 280 328" fill="none" stroke="#9c2417" stroke-width="15" stroke-linecap="round"/>
    <path d="M198 326 l-4 15 M207 330 l0 16 M216 327 l6 14 M290 326 l4 15 M281 330 l0 16 M272 327 l-6 14" stroke="#f4e3b8" stroke-width="5" stroke-linecap="round"/>
    <path d="M244 176 C222 188 206 220 208 254 C210 288 228 312 244 316 C260 312 278 288 280 254 C282 220 266 188 244 176 Z" fill="url(#dr-corpo)" stroke="#2c0806" stroke-width="4"/>
    <path d="M226 226 Q244 236 262 226 M222 246 Q244 258 266 246 M223 266 Q244 278 265 266 M229 286 Q244 296 259 286" fill="none" stroke="#ffc27a" stroke-width="5" stroke-linecap="round"/>
    <path d="M226 212 C224 184 228 164 232 150 L256 150 C260 164 264 184 262 212 Z" fill="url(#dr-corpo)" stroke="#2c0806" stroke-width="4"/>
    <path d="M224 118 C212 104 206 90 208 76 C218 86 230 96 238 106 Z M264 118 C276 104 282 90 280 76 C270 86 258 96 250 106 Z" fill="#f4e3b8" stroke="#2c0806" stroke-width="3" stroke-linejoin="round"/>
    <path d="M244 100 C224 102 214 118 218 134 C220 146 228 152 230 164 C232 176 238 182 244 184 C250 182 256 176 258 164 C260 152 268 146 270 134 C274 118 264 102 244 100 Z" fill="#c93a24" stroke="#2c0806" stroke-width="4"/>
    <path d="M222 128 L240 137 L226 142 Z M266 128 L248 137 L262 142 Z" fill="#ffe36b" stroke="#2c0806" stroke-width="2.5" stroke-linejoin="round"/>
    <path d="M237 166 l-1 4 M251 166 l1 4" stroke="#2c0806" stroke-width="4" stroke-linecap="round"/>
  </svg>`;

const SVG_FIAMMA = `<svg viewBox="0 0 60 100" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <path d="M34 0 C38 24 58 38 56 66 C55 88 42 99 29 99 C14 99 3 87 4 68 C5 52 16 46 18 30 C24 36 26 42 26 48 C34 36 36 18 34 0 Z" fill="#f2541b"/>
  <path d="M33 34 C36 50 47 56 46 73 C45 88 38 95 29 95 C19 95 13 87 14 74 C15 64 21 62 22 54 C26 58 27 61 27 65 C32 56 34 46 33 34 Z" fill="#ffb02e"/>
  <path d="M31 62 C33 70 38 73 37 81 C36 89 33 92 29 92 C24 92 21 88 22 81 C23 75 28 72 31 62 Z" fill="#fff3b8"/></svg>`;

function nuoviRukh(nuova) {
  const nuovi = ((nuova && nuova.rukh_nati) || []).filter((l) => !orbGiaVisti.has(l.chiave));
  nuovi.forEach((l) => orbGiaVisti.add(l.chiave));
  return matchMedia("(prefers-reduced-motion: reduce)").matches ? [] : nuovi;
}

function schiudiUovo(l) {
  const [carta] = carteSulTavolo([l.carta]);
  const DURATA = 5600, s = scena();
  const vv = window.visualViewport || { offsetLeft: 0, offsetTop: 0, width: innerWidth, height: innerHeight };
  const cx = vv.offsetLeft + vv.width / 2, cy = vv.offsetTop + vv.height * .54;
  const u = Math.min(vv.height * .4, vv.width * .5, 380);  // altezza dell'uovo
  const posto = (w, h, dy = 0) => ({ left: `${cx - w / 2}px`, top: `${cy - h / 2 + dy}px`, width: `${w}px`, height: `${h}px` });
  const parte = (radice, sel) => [...radice.querySelectorAll(sel)];
  s.metti("", {}, { innerHTML: SVG_COLORI_DRAGO });
  s.anima(s.metti("notte-del-drago"), [{ opacity: 0 }, { opacity: 1, offset: .08 }, { opacity: 1, offset: .86 }, { opacity: 0 }], { duration: DURATA });
  s.anima(s.metti("bagliore-drago", posto(u * 2.4, u * 2.4)), [{ opacity: 0, transform: "scale(.4)" },
    { opacity: .5, transform: "scale(.6)", offset: .25 }, { opacity: 1, transform: "scale(1)", offset: .34 },
    { opacity: .7, transform: "scale(.8)", offset: .5 }, { opacity: 1, transform: "scale(1.25)", offset: .68 }, { opacity: 0, transform: "scale(1)" }],
    { duration: DURATA });

  // il drago adulto sta dietro, il draghetto dentro il guscio, davanti la metà di sotto e il cappuccio
  const drago = s.metti("pezzo-drago", posto(u * 1.75, u * 1.75 * .85, -u * .12), { innerHTML: SVG_DRAGO });
  const cucciolo = s.metti("pezzo-drago", posto(u * .62, u * .67, -u * .1), { innerHTML: SVG_DRAGHETTO });
  const wU = u * .842;
  const sotto = s.metti("pezzo-drago", posto(wU, u), { innerHTML: mezzoGuscio("guscio-sotto", false) });
  const sopra = s.metti("pezzo-drago", posto(wU, u), { innerHTML: mezzoGuscio("guscio-sopra", true) });

  // 0 - 1,8 s: l'uovo arriva, trema sempre di più, le crepe si aprono con la luce dentro
  const tremito = [{ transform: "scale(.3)", opacity: 0, offset: 0 }, { transform: "scale(1.06)", opacity: 1, offset: .18 }, { transform: "scale(1)", offset: .25 }];
  [[.33, -4], [.38, 4], [.43, 0], [.55, -6], [.6, 7], [.65, -5], [.7, 0], [.8, -9], [.84, 9], [.88, -9], [.92, 9], [.96, -5]]
    .forEach(([offset, gradi]) => tremito.push({ transform: `rotate(${gradi}deg)`, offset }));
  tremito.push({ transform: "rotate(0)", opacity: 1, offset: 1 });
  s.anima(sotto, tremito, { duration: 1800 });
  s.anima(sopra, tremito, { duration: 1800 });
  parte(sopra, ".crepa, .crepa-luce").forEach((c) => s.anima(c, [{ strokeDashoffset: 1 }, { strokeDashoffset: .62, offset: .3 },
    { strokeDashoffset: .55, offset: .5 }, { strokeDashoffset: .2, offset: .7 }, { strokeDashoffset: 0 }], { duration: 1200, delay: 600 }));

  // 1,8 s: il guscio salta
  s.anima(s.metti("lampo-drago"), [{ opacity: 0 }, { opacity: .85, offset: .2 }, { opacity: 0 }], { duration: 450, delay: 1750 });
  s.anima(sopra, [{ transform: "translate(0,0) rotate(0)", opacity: 1 }, { transform: `translate(${u * .35}px, ${-u * .75}px) rotate(70deg)`, opacity: 1, offset: .5 },
    { transform: `translate(${u * .8}px, ${u * .3}px) rotate(200deg)`, opacity: 0 }], { duration: 1000, delay: 1800, easing: "ease-out", fill: "forwards" });
  for (let k = 0; k < 16; k++) {
    const g = s.metti("scheggia-guscio", { left: `${cx + caso(-.35, .35) * u}px`, top: `${cy - u * .02}px`, width: `${caso(8, 20)}px`, height: `${caso(8, 18)}px` });
    const dx = caso(-1, 1) * u;
    s.anima(g, [{ opacity: 0, transform: "translate(0,0)" }, { opacity: 1, transform: `translate(${dx * .5}px, ${-caso(.3, .8) * u}px) rotate(200deg)`, offset: .4 },
      { opacity: 0, transform: `translate(${dx}px, ${u * .6}px) rotate(560deg)` }], { duration: caso(800, 1200), delay: 1800 });
  }

  // 1,9 - 3,3 s: spunta il draghetto, si guarda intorno, sbatte gli occhi e le alucce
  s.anima(cucciolo, [{ transform: `translateY(${u * .42}px) scale(.8)`, opacity: 0, offset: 0 }, { opacity: 1, offset: .04 },
    { transform: `translateY(${-u * .06}px) scale(1.04)`, offset: .2 }, { transform: "translateY(0) scale(1)", offset: .28 },
    { transform: "rotate(-7deg)", offset: .42 }, { transform: "rotate(7deg)", offset: .56 }, { transform: "rotate(0)", offset: .66 },
    { transform: `translateY(${-u * .12}px) scale(1.15)`, opacity: 1, filter: "brightness(1.2)", offset: .82 },
    { transform: `translateY(${-u * .2}px) scale(1.7)`, opacity: 0, filter: "brightness(2.2)", offset: 1 }], { duration: 1900, delay: 1850, easing: "ease-out" });
  parte(cucciolo, ".occhi").forEach((o) => s.anima(o, [{ transform: "scaleY(.1)" }, { transform: "scaleY(1)", offset: .3 }, { transform: "scaleY(1)", offset: .7 },
    { transform: "scaleY(.1)", offset: .76 }, { transform: "scaleY(1)", offset: .82 }, { transform: "scaleY(1)" }], { duration: 1000, delay: 2050 }));
  parte(cucciolo, ".alina").forEach((a) => s.anima(a, [{ transform: "rotate(0)" }, { transform: "rotate(26deg)" }, { transform: "rotate(0)" }],
    { duration: 240, delay: 2350, iterations: 5 }));
  s.anima(sotto, [{ opacity: 1, transform: "scale(1)" }, { opacity: 0, transform: `translateY(${u * .15}px) scale(1.1)` }],
    { duration: 400, delay: 3300, fill: "forwards" });

  // 3,2 - 4,6 s: le fiamme girano intorno e il draghetto diventa grande
  for (let k = 0; k < 34; k++) {
    const f = s.metti("fiamma-drago", { left: `${cx - u * .06}px`, top: `${cy}px`, width: `${u * caso(.08, .16)}px`, height: `${u * caso(.16, .3)}px` }, { innerHTML: SVG_FIAMMA });
    const giro = caso(0, 6.28), raggio = u * caso(.45, .85), passi = [];
    for (let n = 0; n <= 6; n++) {
      const a = giro + n * .75, su = u * (.45 - n * .17);
      passi.push({ transform: `translate(${Math.cos(a) * raggio}px, ${su + Math.sin(a) * raggio * .25}px) rotate(${Math.cos(a) * -18}deg) scale(${1.2 - n * .13})`,
        opacity: n === 0 || n === 6 ? 0 : .95 });
    }
    s.anima(f, passi, { duration: caso(900, 1300), delay: 3000 + caso(0, 700) });
  }
  s.anima(drago, [{ transform: "scale(.35)", opacity: 0, filter: "brightness(2.2)" }, { opacity: 1, offset: .35 },
    { transform: "scale(1.12)", opacity: 1, filter: "brightness(1.15)", offset: .8 }, { transform: "scale(1)", opacity: 1, filter: "brightness(1)" }],
    { duration: 850, delay: 3450, easing: "ease-out" });
  parte(drago, ".ala").forEach((a) => s.anima(a, [{ transform: "rotate(-34deg) scaleX(.72)" }, { transform: "rotate(6deg) scaleX(1.03)", offset: .45 },
    { transform: "rotate(0) scaleX(1)", offset: .6 }, { transform: "rotate(-20deg) scaleX(.88)", offset: .8 }, { transform: "rotate(0) scaleX(1)" }],
    { duration: 1000, delay: 3500, iterations: 2, easing: "ease-in-out" }));
  s.anima(document.querySelector("main"), [{ transform: "translate(0,0)" }, { transform: "translate(-5px,3px)" }, { transform: "translate(5px,-3px)" },
    { transform: "translate(-3px,-2px)" }, { transform: "translate(0,0)" }], { duration: 300, delay: 3900, iterations: 2, fill: "none" });
  const scritta = s.metti("scritta-spazzata scritta-drago", { left: `${cx}px`, top: `${vv.offsetTop + vv.height * .12}px` }, { textContent: "RUKH 4/4" });
  s.anima(scritta, [{ opacity: 0, transform: "translate(-50%,-50%) scale(1.8)" }, { opacity: 1, transform: "translate(-50%,-50%) scale(1)", offset: .25 },
    { opacity: 1, transform: "translate(-50%,-50%) scale(1)", offset: .75 }, { opacity: 0, transform: "translate(-50%,-50%) scale(1)" }], { duration: 1500, delay: 3800 });

  // 4,9 s: vola sulla sua carta (se nel frattempo non è già andata via)
  let arrivo = `translateY(${-vv.height}px) scale(.5)`;
  if (carta) {
    const r = carta.getBoundingClientRect();
    const centro = { x: parseFloat(drago.style.left) + parseFloat(drago.style.width) / 2, y: parseFloat(drago.style.top) + parseFloat(drago.style.height) / 2 };
    arrivo = `translate(${r.left + r.width / 2 - centro.x}px, ${r.top + r.height * .36 - centro.y}px) scale(${r.width / parseFloat(drago.style.width)})`;
    s.anima(carta, [{ opacity: 0 }, { opacity: 0, offset: .97 }, { opacity: 1 }], { duration: DURATA, fill: "none" });
    s.anima(s.metti("arrivo-drago", { left: `${r.left - r.width * .5}px`, top: `${r.top + r.height / 2 - r.width}px`, width: `${r.width * 2}px`, height: `${r.width * 2}px` }),
      [{ opacity: 0, transform: "scale(.2)" }, { opacity: 1, transform: "scale(.7)", offset: .3 }, { opacity: 0, transform: "scale(1.5)" }], { duration: 600, delay: DURATA - 150 });
  }
  s.anima(drago, [{ transform: "scale(1)", opacity: 1 }, { transform: `translateY(${-u * .12}px) scale(1.06)`, opacity: 1, offset: .25 },
    { transform: arrivo, opacity: 1, offset: .92 }, { transform: arrivo, opacity: 0 }], { duration: 800, delay: 4900, easing: "ease-in", fill: "forwards" });
  return s.fine();
}

const SVG_PIUMA = `<svg viewBox="0 0 20 60" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <path d="M10 2 Q19 18 15 40 Q12 52 10 58 Q8 52 5 40 Q1 18 10 2Z" fill="#fffdf2" opacity=".95"/>
  <path d="M10 6 V58" stroke="#d9c98f" stroke-width="1.2"/>
  <path d="M10 18 L4 24 M10 26 L3 33 M10 34 L5 40 M10 18 L16 24 M10 26 L17 33 M10 34 L15 40" stroke="#e8dcae" stroke-width=".8"/>
</svg>`;

// Wrath of God: il cielo si oscura, le nubi si aprono, raggi d'oro e la colonna di luce scendono, piovono piume;
// le creature si sbiancano, brillano e salgono in cielo dissolvendosi in scintille dorate, poi un lampo bianco.
function luceDivina(ids) {
  const carte = carteSulTavolo(ids);
  const s = scena();
  const cielo = s.metti("cielo-wrath");
  s.anima(cielo, [{ opacity: 0 }, { opacity: 1, offset: .15 }, { opacity: 1, offset: .85 }, { opacity: 0 }], { duration: DURATA_GRANDE });
  [-1, 1].forEach((lato) => {  // le nubi si aprono
    const nube = s.metti(`nube-wrath ${lato < 0 ? "sinistra" : "destra"}`);
    s.anima(nube, [{ opacity: 0, transform: "translateX(0)" }, { opacity: 1, transform: "translateX(0)", offset: .12 },
      { opacity: 1, transform: `translateX(${lato * 45}%)`, offset: .45 }, { opacity: 0, transform: `translateX(${lato * 70}%)` }],
      { duration: DURATA_GRANDE, easing: "ease-in-out" });
  });
  const raggi = s.metti("raggi-divini");
  s.anima(raggi, [{ opacity: 0, transform: "translateX(-50%) rotate(-8deg)" }, { opacity: .9, offset: .35 },
    { opacity: .9, offset: .75 }, { opacity: 0, transform: "translateX(-50%) rotate(8deg)" }], { duration: 3300, delay: 600 });
  const luce = s.metti("luce-divina");
  s.anima(luce, [{ opacity: 0, transform: "scaleY(0)" }, { opacity: 1, transform: "scaleY(1)", offset: 0.3 },
    { opacity: 1, offset: 0.75 }, { opacity: 0 }], { duration: 2600, delay: 1000, easing: "ease-out" });
  for (let k = 0; k < 22; k++) {  // piume che scendono ondeggiando
    const p = s.metti("piuma", { left: `${caso(5, 95)}vw`, top: "-8vh", width: `${caso(10, 18)}px`, height: `${caso(30, 50)}px` },
      { innerHTML: SVG_PIUMA });
    const dondola = caso(30, 70);
    s.anima(p, [{ opacity: 0, transform: "translate(0,0) rotate(-20deg)" },
      { opacity: 1, transform: `translate(${dondola}px, 30vh) rotate(25deg)`, offset: .35 },
      { opacity: 1, transform: `translate(${-dondola}px, 65vh) rotate(-25deg)`, offset: .7 },
      { opacity: 0, transform: `translate(${dondola / 2}px, 100vh) rotate(15deg)` }],
      { duration: caso(2400, 3200), delay: caso(500, 1100), easing: "ease-in-out" });
  }
  s.aspetta(scrittaGrande("WRATH OF GOD", "scritta-wrath", 3200, 500));
  carte.forEach((c, i) => {
    const r = c.getBoundingClientRect();
    const alone = s.metti("alone-sacro", { left: `${r.left - r.width * .3}px`, top: `${r.top - r.height * .3}px`,
      width: `${r.width * 1.6}px`, height: `${r.height * 1.6}px` });
    s.anima(alone, [{ opacity: 0, transform: "scale(.4)" }, { opacity: 1, transform: "scale(1)", offset: .4 },
      { opacity: 0, transform: "scale(1.6) translateY(-60px)" }], { duration: 1600, delay: 1300 + i * 90 });
    s.anima(c, [
      { transform: "translateY(0)", filter: "none", opacity: 1 },
      { transform: "translateY(0)", filter: "brightness(2.4) grayscale(1) drop-shadow(0 0 12px #fff6c8)", opacity: 1, offset: 0.35 },
      { transform: "translateY(-40px) scale(1.05)", filter: "brightness(3) grayscale(1) drop-shadow(0 0 20px #fff)", opacity: .9, offset: .6 },
      { transform: "translateY(-200px) scale(.8)", filter: "brightness(3.5) grayscale(1) blur(4px)", opacity: 0 },
    ], { duration: 2000, delay: 1300 + i * 90, easing: "ease-in" });
    for (let k = 0; k < 10; k++) {  // scintille dorate che salgono dalla creatura
      const sc = s.metti("scintilla-oro", { left: `${r.left + caso(0, r.width)}px`, top: `${r.top + caso(0, r.height)}px` });
      s.anima(sc, [{ opacity: 0, transform: "translate(0,0) scale(.5)" }, { opacity: 1, offset: .2 },
        { opacity: 0, transform: `translate(${caso(-30, 30)}px, ${caso(-180, -90)}px) scale(1.4)` }],
        { duration: caso(900, 1500), delay: 1900 + i * 90 + caso(0, 600), easing: "ease-out" });
    }
  });
  const lampo = s.metti("lampo-bianco");
  s.anima(lampo, [{ opacity: 0 }, { opacity: .55, offset: .15 }, { opacity: 0 }], { duration: 900, delay: 2300 });
  return s.fine();
}

function zigzag(x1, y1, x2, y2, pezzi = 9) {  // punti di un fulmine dal cielo alla carta
  const punti = [`${x1},${y1}`];
  for (let k = 1; k < pezzi; k++) {
    const t = k / pezzi;
    punti.push(`${x1 + (x2 - x1) * t + caso(-28, 28)},${y1 + (y2 - y1) * t + caso(-10, 10)}`);
  }
  punti.push(`${x2},${y2}`);
  return punti.join(" ");
}

// Shatterstorm: cielo di tempesta e pioggia, un fulmine su ogni artefatto, la carta si crepa, vibra e va in
// pezzi: schegge metalliche e scintille blu, lampi su tutto il tavolo.
function tempestaDiSchegge(ids) {
  const carte = carteSulTavolo(ids);
  const s = scena();
  const cielo = s.metti("cielo-tempesta");
  s.anima(cielo, [{ opacity: 0 }, { opacity: 1, offset: .12 }, { opacity: 1, offset: .85 }, { opacity: 0 }], { duration: DURATA_GRANDE });
  for (let k = 0; k < 70; k++) {  // pioggia obliqua
    const g = s.metti("goccia", { left: `${caso(-10, 105)}vw`, top: "-10vh", height: `${caso(14, 28)}px` });
    s.anima(g, [{ transform: "translate(0,0) rotate(15deg)", opacity: 0 }, { opacity: .8, offset: .1 },
      { transform: "translate(-22vh, 115vh) rotate(15deg)", opacity: .6 }],
      { duration: caso(550, 800), delay: caso(0, 700), iterations: 4 });
  }
  const lampo = s.metti("lampo-tempesta");
  s.anima(lampo, [{ opacity: 0 }, { opacity: .7, offset: .1 }, { opacity: 0, offset: .14 }, { opacity: .5, offset: .3 },
    { opacity: 0, offset: .34 }, { opacity: .8, offset: .52 }, { opacity: 0, offset: .58 }, { opacity: 0 }],
    { duration: 3000, delay: 400 });
  s.aspetta(scrittaGrande("SHATTERSTORM", "scritta-shatter", 3200, 300));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "fulmini");
  svg.setAttribute("viewBox", `0 0 ${innerWidth} ${innerHeight}`);
  document.body.append(svg);
  s.aspetta(Promise.resolve());
  carte.forEach((c, i) => {
    const r = c.getBoundingClientRect();
    const colpo = 1100 + i * 230;
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const fulmine = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
    fulmine.setAttribute("points", zigzag(cx + caso(-120, 120), -20, cx, cy));
    fulmine.setAttribute("class", "fulmine");
    svg.append(fulmine);
    s.anima(fulmine, [{ opacity: 0 }, { opacity: 1, offset: .1 }, { opacity: .2, offset: .3 }, { opacity: 1, offset: .45 },
      { opacity: 0 }], { duration: 650, delay: colpo });
    const crepe = s.metti("crepe", { left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px` },
      { innerHTML: `<svg viewBox="0 0 100 140" preserveAspectRatio="none"><path d="M52 70 L30 40 L22 8 M52 70 L80 30 L90 4
        M52 70 L20 100 L8 134 M52 70 L74 110 L70 138 M52 70 L96 84 M52 70 L4 66 M30 40 L10 46 M74 110 L94 120"/></svg>` });
    s.anima(crepe, [{ opacity: 0, clipPath: "circle(0% at 52% 50%)" }, { opacity: 1, clipPath: "circle(80% at 52% 50%)", offset: .5 },
      { opacity: 1, clipPath: "circle(80% at 52% 50%)", offset: .8 }, { opacity: 0 }], { duration: 900, delay: colpo + 120 });
    s.anima(c, [{ transform: "translate(0,0)", opacity: 1, filter: "none" },
      { transform: "translate(-4px,2px) rotate(-2deg)", filter: "brightness(2.2) contrast(1.5) hue-rotate(180deg)", opacity: 1, offset: 0.15 },
      { transform: "translate(4px,-2px) rotate(2deg)", filter: "brightness(1.4) contrast(1.4)", opacity: 1, offset: 0.35 },
      { transform: "translate(-3px,1px) rotate(-1deg)", opacity: 1, offset: 0.55 },
      { transform: "scale(.92)", opacity: 0, offset: 0.62 }, { opacity: 0 }],
      { duration: 1500, delay: colpo });
    const rompe = colpo + 900;
    for (let k = 0; k < 16; k++) {  // pezzi della carta che cadono girando
      const w = r.width * caso(.15, .35), h = r.height * caso(.12, .3);
      const p = s.metti("scheggia", { left: `${r.left + caso(0, r.width - w)}px`, top: `${r.top + caso(0, r.height - h)}px`,
        width: `${w}px`, height: `${h}px` });
      s.anima(p, [{ opacity: 0, transform: "translate(0,0) rotate(0)" }, { opacity: 1, transform: "translate(0,0) rotate(0)", offset: .05 },
        { opacity: 0, transform: `translate(${caso(-110, 110)}px, ${caso(140, 300)}px) rotate(${caso(-600, 600)}deg)` }],
        { duration: caso(1200, 1700), delay: rompe, easing: "cubic-bezier(.3,0,.8,.6)" });
    }
    for (let k = 0; k < 14; k++) {  // scintille blu dall'impatto
      const sc = s.metti("scintilla-blu", { left: `${cx}px`, top: `${cy}px` });
      const ang = caso(0, Math.PI * 2), d = caso(40, 120);
      s.anima(sc, [{ opacity: 1, transform: "translate(0,0) scale(1)" },
        { opacity: 0, transform: `translate(${Math.cos(ang) * d}px, ${Math.sin(ang) * d + 30}px) scale(.3)` }],
        { duration: caso(500, 900), delay: colpo + 60, easing: "ease-out" });
    }
  });
  return s.fine().finally(() => svg.remove());
}

// Armageddon: il cielo diventa fuoco, piovono meteore su ogni terra (impatto, la terra brucia e trema), poi la
// grande esplosione al centro con due onde d'urto, il tavolo trema, le terre volano via, braci e fumo.
function esplosione(ids) {
  const carte = carteSulTavolo(ids);
  const s = scena();
  const cielo = s.metti("cielo-fuoco");
  s.anima(cielo, [{ opacity: 0 }, { opacity: 1, offset: .15 }, { opacity: 1, offset: .8 }, { opacity: 0 }], { duration: DURATA_GRANDE });
  s.aspetta(scrittaGrande("ARMAGEDDON", "scritta-armageddon-grande", 3300, 200));
  const boato = 1900;
  carte.forEach((c, i) => {
    const r = c.getBoundingClientRect();
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const arrivo = 500 + (i % 8) * 90 + caso(0, 100);  // le meteore cadono tutte prima del boato
    const da = { x: cx + caso(200, 420), y: -80 };
    const ang = Math.atan2(cy - da.y, cx - da.x) * 180 / Math.PI;
    const meteora = s.metti("meteora", { left: `${da.x}px`, top: `${da.y}px` });
    s.anima(meteora, [{ opacity: 0, transform: `translate(0,0) rotate(${ang}deg)` }, { opacity: 1, offset: .1 },
      { opacity: 1, transform: `translate(${cx - da.x}px, ${cy - da.y}px) rotate(${ang}deg)` }],
      { duration: 550, delay: arrivo - 550, easing: "ease-in" });
    s.anima(meteora, [{ opacity: 1 }, { opacity: 0 }], { duration: 80, delay: arrivo, fill: "forwards" });
    const impatto = s.metti("impatto-fuoco", { left: `${cx}px`, top: `${cy}px` });
    s.anima(impatto, [{ opacity: 0, transform: "translate(-50%,-50%) scale(.1)" }, { opacity: 1, transform: "translate(-50%,-50%) scale(1)", offset: .3 },
      { opacity: 0, transform: "translate(-50%,-50%) scale(1.6)" }], { duration: 700, delay: arrivo, easing: "ease-out" });
    const dx = cx - innerWidth / 2, dy = cy - innerHeight / 2, d = Math.hypot(dx, dy) || 1;
    const via = 520 + caso(0, 300), giro = caso(-360, 360);
    s.anima(c, [
      { transform: "translate(0,0) rotate(0)", filter: "none", opacity: 1 },
      { transform: "translate(-3px,2px) rotate(-3deg)", filter: "brightness(2) sepia(1) saturate(4)", opacity: 1, offset: .12 },
      { transform: "translate(3px,-2px) rotate(2deg)", filter: "brightness(.9) sepia(1) saturate(3) hue-rotate(-20deg)", opacity: 1, offset: .25 },
      { transform: "translate(-2px,1px) rotate(-1deg)", filter: "brightness(.6) sepia(1) saturate(2)", opacity: 1, offset: (boato - arrivo) / (3200 - arrivo) },
      { transform: `translate(${dx / d * via}px, ${dy / d * via}px) rotate(${giro}deg) scale(.35)`, filter: "brightness(.2)", opacity: 0 },
    ], { duration: 3200 - arrivo, delay: arrivo, easing: "cubic-bezier(.5,0,.8,.6)" });
  });
  const lampo = s.metti("esplosione"), onda = s.metti("onda-urto"), onda2 = s.metti("onda-urto seconda");
  s.anima(lampo, [{ opacity: 0, transform: "translate(-50%,-50%) scale(.1)" },
    { opacity: 1, transform: "translate(-50%,-50%) scale(1)", offset: 0.25 },
    { opacity: 0, transform: "translate(-50%,-50%) scale(2)" }], { duration: 1300, delay: boato, easing: "ease-out" });
  s.anima(onda, [{ opacity: .9, transform: "translate(-50%,-50%) scale(.05)" },
    { opacity: 0, transform: "translate(-50%,-50%) scale(3.2)" }], { duration: 1300, delay: boato, easing: "ease-out" });
  s.anima(onda2, [{ opacity: .7, transform: "translate(-50%,-50%) scale(.05)" },
    { opacity: 0, transform: "translate(-50%,-50%) scale(4)" }], { duration: 1500, delay: boato + 250, easing: "ease-out" });
  s.anima(document.querySelector("main"), [{ transform: "translate(0,0)" }, { transform: "translate(-12px,7px)" },
    { transform: "translate(10px,-8px)" }, { transform: "translate(-8px,-5px)" }, { transform: "translate(6px,4px)" },
    { transform: "translate(-3px,2px)" }, { transform: "translate(0,0)" }], { duration: 800, delay: boato + 100, fill: "none" });
  for (let k = 0; k < 6; k++) {  // fumo che sale e si allarga
    const f = s.metti("fumo", { left: `${caso(25, 75)}vw`, top: `${caso(45, 70)}vh` });
    s.anima(f, [{ opacity: 0, transform: "translate(-50%,-50%) scale(.3)" }, { opacity: .75, offset: .3 },
      { opacity: 0, transform: `translate(-50%, -120%) scale(${caso(1.8, 2.6)})` }], { duration: 2000, delay: boato + caso(100, 400), easing: "ease-out" });
  }
  for (let k = 0; k < 45; k++) {  // braci che salgono
    const b = s.metti("brace", { left: `${caso(0, 100)}vw`, top: `${caso(60, 105)}vh` });
    s.anima(b, [{ opacity: 0, transform: "translate(0,0)" }, { opacity: 1, offset: .15 },
      { opacity: 0, transform: `translate(${caso(-60, 60)}px, ${caso(-50, -30)}vh)` }],
      { duration: caso(1400, 2200), delay: boato + caso(0, 900), easing: "ease-out" });
  }
  return s.fine();
}

// Chaos Orb: un vortice viola, l'Orb sale altissimo girando con una scia di scintille, la sua ombra cresce sul
// bersaglio, atterra: lampo, anello di polvere, frammenti; la carta colpita sobbalza, si ribalta e sparisce.
function volaOrb(lancio) {
  const bersaglio = carteSulTavolo([lancio.colpito])[0];
  if (!bersaglio) return Promise.resolve();
  const s = scena();
  const partenza = carteSulTavolo([lancio.orb])[0];
  const arrivo = bersaglio.getBoundingClientRect();
  const da = partenza ? partenza.getBoundingClientRect()
    : { left: innerWidth / 2 - arrivo.width / 2, top: innerHeight - arrivo.height - 20, width: arrivo.width, height: arrivo.height };
  const vortice = s.metti("vortice-caos");
  s.anima(vortice, [{ opacity: 0, transform: "rotate(0)" }, { opacity: .8, offset: .2 }, { opacity: .8, offset: .75 },
    { opacity: 0, transform: "rotate(220deg)" }], { duration: DURATA_GRANDE });
  const VOLO = 2500;
  const ombra = s.metti("ombra-orb", { left: `${arrivo.left + arrivo.width / 2}px`, top: `${arrivo.top + arrivo.height / 2}px` });
  s.anima(ombra, [{ opacity: 0, transform: "translate(-50%,-50%) scale(.2)" }, { opacity: .3, offset: .5 },
    { opacity: .85, transform: "translate(-50%,-50%) scale(1.2)" }], { duration: VOLO, easing: "ease-in" });
  const orb = el("img", { className: "orb-in-volo", src: urlImmagine("Chaos Orb"), alt: "Chaos Orb" });
  Object.assign(orb.style, { left: `${da.left}px`, top: `${da.top}px`, width: `${da.width}px`, height: `${da.height}px` });
  document.body.append(orb);
  const dx = arrivo.left - da.left, dy = arrivo.top - da.top;
  const alto = Math.max(-Math.max(260, innerHeight * 0.45), 60 - da.top);  // il punto più alto resta sullo schermo
  const volo = orb.animate([
    { transform: "translate(0, 0) rotateY(0) rotateZ(0) scale(1)" },
    { transform: `translate(${dx * 0.2}px, ${alto * .7}px) rotateY(540deg) rotateZ(240deg) scale(1.6)`, offset: 0.3 },
    { transform: `translate(${dx * 0.5}px, ${alto}px) rotateY(1080deg) rotateZ(480deg) scale(1.9)`, offset: 0.55 },
    { transform: `translate(${dx * 0.8}px, ${alto * 0.6}px) rotateY(1620deg) rotateZ(700deg) scale(1.5)`, offset: 0.8 },
    { transform: `translate(${dx}px, ${dy}px) rotateY(2160deg) rotateZ(900deg) scale(1)` },
  ], { duration: VOLO, easing: "cubic-bezier(.3,.1,.4,1)", fill: "forwards" });
  let scia = true;  // scintille di caos dietro l'Orb, lette dalla sua posizione a ogni fotogramma
  let ultimo = 0;
  const lascia = (t) => {
    if (!scia) return;
    if (t - ultimo > 45) {
      ultimo = t;
      const r = orb.getBoundingClientRect();
      const p = s.metti("scia-caos", { left: `${r.left + r.width / 2 + caso(-10, 10)}px`, top: `${r.top + r.height / 2 + caso(-10, 10)}px` });
      s.anima(p, [{ opacity: 1, transform: "translate(-50%,-50%) scale(1)" },
        { opacity: 0, transform: `translate(calc(-50% + ${caso(-25, 25)}px), calc(-50% + ${caso(-25, 25)}px)) scale(.2)` }],
        { duration: 700, easing: "ease-out" });
    }
    requestAnimationFrame(lascia);
  };
  requestAnimationFrame(lascia);
  return volo.finished.then(() => {
    scia = false;
    const cx = arrivo.left + arrivo.width / 2, cy = arrivo.top + arrivo.height / 2;
    s.aspetta(scrittaGrande("CHAOS ORB", "scritta-caos", 1400));
    const lampo = s.metti("impatto-caos", { left: `${cx}px`, top: `${cy}px` });
    s.anima(lampo, [{ opacity: 0, transform: "translate(-50%,-50%) scale(.2)" }, { opacity: 1, transform: "translate(-50%,-50%) scale(1)", offset: .2 },
      { opacity: 0, transform: "translate(-50%,-50%) scale(1.8)" }], { duration: 700, easing: "ease-out" });
    const anello = s.metti("anello-polvere", { left: `${cx}px`, top: `${cy}px` });
    s.anima(anello, [{ opacity: .9, transform: "translate(-50%,-50%) scale(.2)" },
      { opacity: 0, transform: "translate(-50%,-50%) scale(2.6)" }], { duration: 1000, easing: "ease-out" });
    for (let k = 0; k < 14; k++) {  // frammenti della carta colpita
      const f = s.metti("frammento-caos", { left: `${cx}px`, top: `${cy}px` });
      const ang = caso(0, Math.PI * 2), d = caso(50, 140);
      s.anima(f, [{ opacity: 1, transform: "translate(0,0) rotate(0)" },
        { opacity: 0, transform: `translate(${Math.cos(ang) * d}px, ${Math.sin(ang) * d + 40}px) rotate(${caso(-540, 540)}deg)` }],
        { duration: caso(700, 1100), easing: "cubic-bezier(.2,.6,.4,1)" });
    }
    bersaglio.classList.add("colpita-da-orb");
    s.anima(bersaglio, [
      { transform: "translate(0,0) rotate(0)" }, { transform: "translate(-9px,5px) rotate(-7deg)", offset: .15 },
      { transform: "translate(9px,-5px) rotate(6deg)", offset: .3 },
      { transform: "perspective(400px) rotateX(70deg) scale(.8)", opacity: .8, offset: .6 },
      { transform: "perspective(400px) rotateX(90deg) scale(.2)", opacity: 0 },
    ], { duration: 1100, easing: "ease-in" });
    s.anima(orb, [{ transform: `translate(${dx}px, ${dy}px) rotateZ(900deg) scale(1)`, opacity: 1 },
      { transform: `translate(${dx}px, ${dy - 30}px) rotateZ(960deg) scale(1.1)`, opacity: 1, offset: .35 },
      { transform: `translate(${dx}px, ${dy}px) rotateZ(1000deg) scale(1)`, opacity: 1, offset: .6 },
      { opacity: 0, transform: `translate(${dx}px, ${dy}px) rotateZ(1080deg) scale(1.2)` }], { duration: 1300 });
    return s.fine();
  }).finally(() => { scia = false; orb.remove(); });
}
// --- Paga il mana: scegli tu le fonti ---
// 2026-11-28, Marco: «dal Black Lotus o dagli altri cast voglio selezionare io il mana... spesso mi tappa la Library
// che vorrei usare per pescare, quando ho comunque libero il mana». Prima di mandare «gioca»/«attiva» il server dice
// costo, fonti e scelta automatica (/pagamento); se c'è davvero da scegliere (fonti diverse, Black Lotus) si apre il
// riquadro con la scelta automatica già segnata: tocchi le fonti, scegli il colore, «Paga». Il comando parte con
// «pagando <id>:<colore>, ...». «Paga sempre da solo» lo spegne (localStorage); il pulsante 💧 in alto lo riaccende.
const MANA_DA_SOLO = "osa-mana-da-solo";
let pagamento = null;  // { testo, proposta, scelte: Map id -> colore, risolvi }

async function chiediMana(testo) {
  let proposta = null;
  try {
    proposta = (await api(`/api/partite/${partita.id}/pagamento`, { method: "POST", body: JSON.stringify({ testo }) })).proposta;
  } catch { return testo; }  // senza risposta si paga come prima
  if (!proposta || !proposta.scelta) return testo;
  return new Promise((risolvi) => {
    pagamento = { testo, proposta, scelte: new Map(proposta.piano.map(([id, col]) => [id, col])), risolvi };
    disegnaPagamento();
  });
}

function chiudiPagamento(risultato) {
  const p = pagamento;
  pagamento = null;
  $("popup-mana").hidden = true;
  if (p) p.risolvi(risultato);
}

// Come mana.paga del motore: con la riserva e le fonti scelte si paga il costo? Dice cosa manca e cosa avanza.
// Come mana.paga_a_strati del motore: prima il mana delle carte scelte, poi la riserva (così, scegliendo le Plains
// per il generico, i {U} del Black Lotus restano per la magia dopo). Dice cosa manca e cosa avanza.
function contoMana() {
  const { proposta, scelte } = pagamento;
  const nuovo = {};
  for (const [id, col] of scelte) {
    const f = proposta.fonti.find((x) => x.id === id);
    const chiave = f.solo_artefatti ? "A" : col;
    nuovo[chiave] = (nuovo[chiave] || 0) + f.quantita;
  }
  const strati = [nuovo, { ...proposta.riserva }];
  const manca = [];
  for (const [k, n] of Object.entries(proposta.costo)) {
    if (k === "generico" || k === "X") continue;
    let resta = n;
    for (const s of strati) {
      const presi = Math.min(resta, s[k] || 0);
      s[k] = (s[k] || 0) - presi;
      resta -= presi;
    }
    for (let i = 0; i < resta; i++) manca.push(k);
  }
  let generico = proposta.costo.generico || 0;
  for (const s of strati) {
    if (proposta.artefatto) {
      const presi = Math.min(generico, s.A || 0);
      s.A = (s.A || 0) - presi;
      generico -= presi;
    }
    for (const k of Object.keys(s).filter((k) => k !== "A").sort((a, b) => (a !== "C") - (b !== "C")
      || proposta.preferiti.includes(a) - proposta.preferiti.includes(b) || s[b] - s[a])) {
      const presi = Math.min(generico, s[k]);
      s[k] -= presi;
      generico -= presi;
    }
  }
  const avanza = strati.flatMap((s) => Object.entries(s).filter(([k]) => k !== "A").flatMap(([k, n]) => Array(Math.max(0, n)).fill(k)));
  return { manca, generico, avanza };
}

function simboli(lista, generico = 0) {
  return [...(generico ? [el("span", { className: "pallino pallino-C numero", textContent: String(generico) })] : []),
    ...lista.map((c) => pallino(c))];
}

function disegnaPagamento() {
  const box = $("popup-mana");
  if (!pagamento) { box.hidden = true; return; }
  const { proposta, scelte } = pagamento;
  const campo = partita.giocatori[0].campo;
  const voci = proposta.fonti.map((f) => {
    const c = campo.find((x) => x.id === f.id) || { id: f.id, nome: f.nome, tipo: "", costo: "", testo: "" };
    const scelta = scelte.has(f.id);
    const carta = el("div", { className: "carta" + (scelta ? " selezionata" : "") }, faccia(c));
    carta.dataset.carta = f.nome;
    carta.onclick = () => {
      if (scelta) scelte.delete(f.id);
      else scelte.set(f.id, f.colori.includes("C") ? "C" : (contoMana().manca.find((k) => f.colori.includes(k)) || f.colori[0]));
      disegnaPagamento();
    };
    const colori = scelta && f.colori.length > 1 ? el("div", { className: "colori-fonte" }, ...[...f.colori].map((col) =>
      el("button", { type: "button", className: scelte.get(f.id) === col ? "attivo" : "", title: NOMI_MANA[col],
        onclick: () => { scelte.set(f.id, col); disegnaPagamento(); } }, pallino(col)))) : null;
    const note = [f.quantita > 1 && `dà ${f.quantita}`, f.sacrifica && "si sacrifica", f.danno && `${f.danno} danno a te`,
      f.altri_usi && "tappata qui, non usi l'altra abilità", f.solo_artefatti && "solo per artefatti"].filter(Boolean);
    return el("div", { className: "voce-mana" + (scelta ? " scelta" : "") }, carta, ...(colori ? [colori] : []),
      el("span", { className: "nota-mana", textContent: (scelta ? "la usi" : "libera") + (note.length ? " · " + note.join(" · ") : "") }));
  });
  const conto = contoMana();
  const pagato = !conto.manca.length && !conto.generico;
  const stato = pagato
    ? el("p", { className: "conto-mana ok" }, "Pagato ✓",
      ...(conto.avanza.length ? [" — avanza ", ...simboli(conto.avanza), " (resta nella riserva)"] : []))
    : el("p", { className: "conto-mana" }, "Manca ", ...simboli(conto.manca, conto.generico));
  // nessuna carta scelta: paga solo la riserva («pagando riserva»)
  const paga = bottone("Paga", () => chiudiPagamento(`${pagamento.testo} pagando `
    + ([...scelte].map(([id, col]) => `${id}:${col.toLowerCase()}`).join(", ") || "riserva")));
  paga.disabled = !pagato;
  const costo = Object.entries(proposta.costo).flatMap(([k, n]) => k in NOMI_MANA ? Array(n).fill(k) : []);
  const riserva = Object.entries(proposta.riserva).flatMap(([k, n]) => k in NOMI_MANA ? Array(n).fill(k) : []);
  box.replaceChildren(el("div", { className: "riquadro popup-scelta popup-mana" },
    el("h2", {}, `Paga ${proposta.carta}: `, ...simboli(costo, proposta.costo.generico)),
    el("p", { className: "dettaglio", textContent: "Tocca le carte per scegliere con cosa paghi (il colore sotto la carta). "
      + "Sono già segnate quelle che userebbe il gioco." }),
    ...(riserva.length ? [el("p", { className: "dettaglio" }, "In riserva hai ", ...simboli(riserva),
      ": paga solo quello che le carte scelte non coprono. Per tenerlo per un'altra magia, scegli altre carte.")] : []),
    el("div", { className: "griglia-mana" }, ...voci),
    stato,
    el("div", { className: "azioni-popup" },
      bottone("Indietro", () => chiudiPagamento(null)),
      bottone("Come sceglie il gioco", () => {
        pagamento.scelte = new Map(proposta.piano.map(([id, col]) => [id, col]));
        disegnaPagamento();
      }),
      paga),
    el("button", { type: "button", className: "link-mana", textContent: "Paga sempre da solo (non chiedere più)",
      onclick: () => { localStorage.setItem(MANA_DA_SOLO, "1"); aggiornaPulsanteMana(); chiudiPagamento(pagamento.testo); } })));
  box.hidden = false;
}

function aggiornaPulsanteMana() {
  const daSolo = localStorage.getItem(MANA_DA_SOLO) === "1";
  const b = $("scegli-mana");
  b.textContent = daSolo ? "💧 Mana: lo sceglie il gioco" : "💧 Mana: scegli tu";
  b.title = daSolo ? "Clic: quando lanci scegli tu con quali carte pagare" : "Clic: il gioco paga da solo, senza chiedere";
}
$("scegli-mana").addEventListener("click", () => {
  localStorage.setItem(MANA_DA_SOLO, localStorage.getItem(MANA_DA_SOLO) === "1" ? "0" : "1");
  aggiornaPulsanteMana();
  avvisa(localStorage.getItem(MANA_DA_SOLO) === "1" ? "Il mana lo sceglie il gioco."
    : "Quando puoi pagare in più modi, scegli tu con quali carte.");
});
aggiornaPulsanteMana();

async function caricaMazzi() {
  const mazzi = await api("/api/mazzi");
  const opzioni = (predefinito) => mazzi.map((m) => el("option", { value: m.nome, textContent: `${m.nome} (${m.totale})`, selected: m.nome === predefinito }));
  $("mazzo").replaceChildren(...opzioni("Verde (prova)"));
  $("mazzo-avversaria").replaceChildren(
    el("option", { value: "auto", textContent: "Automatico (a caso tra i tuoi mazzi)", selected: true }),
    ...opzioni(""));
}
caricaMazzi();

// Incontri e tornei salvati (il server li salva dopo ogni mossa e li ricarica all'avvio)
async function caricaSalvati() {
  const salvati = await api("/api/salvataggi");
  $("riquadro-salvati").hidden = !salvati.length;
  $("salvati").replaceChildren(...salvati.map((s) => {
    const o = el("option", { value: s.id,
      textContent: `${s.tipo === "torneo" ? "🏆 " : ""}${s.descrizione} · ${s.aggiornato.replace("T", " ").slice(0, 16)}` });
    o.dataset.tipo = s.tipo;
    return o;
  }));
}
caricaSalvati();

$("riprendi").onclick = () => {
  const scelta = $("salvati").selectedOptions[0];
  if (!scelta) return;
  location.href = scelta.dataset.tipo === "torneo" ? `torneo.html?id=${scelta.value}` : `index.html?incontro=${scelta.value}`;
};

$("elimina-salvato").onclick = async () => {
  const scelta = $("salvati").selectedOptions[0];
  if (!scelta || !confirm(`Eliminare «${scelta.textContent}»?`)) return;
  try {
    await api(`/api/salvataggi/${scelta.value}`, { method: "DELETE" });
  } catch (e) {
    avvisa("Errore: " + e.message);
  }
  caricaSalvati();
};

// Apertura di un incontro esistente (es. dal torneo): index.html?incontro=<id>
(async () => {
  const id = new URLSearchParams(location.search).get("incontro");
  if (!id) return;
  try {
    partita = await api(`/api/partite/${id}`);
    const contro = `${partita.incontro.torneo ? "Incontro del torneo" : "Incontro"} contro ${partita.incontro.mazzo_avversaria}`;
    avvisa(partita.richiesta === "mulligan" ? `${contro}: tieni la mano o fai mulligan.` : `${contro} ripreso.`);
    disegna();
  } catch (e) {
    avvisa("Incontro non trovato: " + e.message);
  }
})();

$("nuova").onclick = async () => {
  try {
    partita = await api("/api/partite", { method: "POST",
      body: JSON.stringify({ mazzo: $("mazzo").value, mazzo_avversaria: $("mazzo-avversaria").value }) });
  } catch (e) {
    return avvisa("Errore: " + e.message);
  }
  avvisa(partita.richiesta === "mulligan" ? "Partita iniziata: tieni la mano o fai mulligan." : "Partita iniziata.");
  disegna();
};

function annullaBersaglio() {
  magiaInAttesa = null;
  bersagliValidi = null;
  sceltaCimitero = null;
  document.body.classList.remove("mirino");
  avvisa("Annullato.");
  disegna();
}

// «Annulla mossa»: torna a prima del tuo ultimo comando (anche quello che l'avversaria ha fatto dopo).
async function annullaMossa() {
  if (inAttesa || !partita || !(partita.incontro && partita.incontro.annullabili)) return;
  inAttesa = true;
  try {
    const r = await api(`/api/partite/${partita.id}/annulla`, { method: "POST" });
    partita = r.partita;
    azzeraSceltaLocale();
    finePartitaMostrataPer = null;  // se la partita era finita e finisce di nuovo, l'animazione riparte
    consiglioMostratoPer = null;
    maestroMostratoPer = null;
    maestroInArrivo.clear();
    consiglioInArrivo.clear();
    maestroGiro++;
    $("maestro").hidden = true;
    clearTimeout(timerFinePartita);
    $("fine-partita").hidden = true;
    document.body.classList.remove("fine-vittoria", "fine-sconfitta", "fine-pareggio");
    avvisa(r.messaggio);
    disegna();
  } catch (err) {
    avvisa("Errore: " + err.message);
  } finally {
    inAttesa = false;
  }
}
$("annulla-mossa").onclick = annullaMossa;

// Scelte a metà fatte su questo dispositivo (bersaglio, attaccanti, menu): da buttare quando la partita cambia
// senza passare da qui (Annulla mossa, o una mossa fatta sull'altro dispositivo).
function azzeraSceltaLocale() {
  magiaInAttesa = null;
  bersagliValidi = null;
  sceltaCimitero = null;
  rispostaPer = null;
  document.body.classList.remove("mirino");
  azzeraScelteCombattimento();
  chiudiMenu();
}

// ------------------------------------------------------------------------------------------------ Sincronia
// PC e iPad aperti sullo stesso server restano allineati: ogni secondo e mezzo si chiede al server se qualcosa è
// cambiato (/api/sincronia). Una mossa fatta sull'altro dispositivo ridisegna il tavolo; un incontro iniziato o
// ripreso là si apre anche qui; un torneo creato là (se qui non si sta giocando) apre la sua pagina.
let giroVisto = null;
const OGNI_QUANTO = 1500;

async function controllaSincronia() {
  if (document.hidden || inAttesa) return;
  let s;
  try {
    s = await api(`/api/sincronia${partita ? "?id=" + encodeURIComponent(partita.id) : ""}`);
  } catch {
    return;  // server spento o rete assente: si riprova al giro dopo
  }
  if (inAttesa) return;  // nel frattempo è partita una mossa da qui: la sua risposta ha già lo stato giusto
  const primaVolta = giroVisto === null;
  if (s.giro === giroVisto) return;
  giroVisto = s.giro;
  if (partita && s.esiste === false) {
    avvisa("Questo incontro è stato eliminato sull'altro dispositivo.");
    return;
  }
  if (primaVolta) {  // appena aperta la pagina: ci si allinea solo se il tavolo mostra già un incontro vecchio
    if (partita && s.revisione !== partita.revisione) await ricaricaDaFuori(partita.id, null);
    return;
  }
  const inCorso = partita && !(partita.incontro && partita.incontro.vincitore);
  if (s.tipo === "incontro" && (!partita || s.id !== partita.id)) {
    await ricaricaDaFuori(s.id, "Incontro aperto sull'altro dispositivo: lo vedi anche qui.");
  } else if (s.tipo === "incontro" && s.revisione !== partita.revisione) {
    await ricaricaDaFuori(partita.id, "Mossa fatta sull'altro dispositivo.");
  } else if (s.tipo === "torneo" && !inCorso) {
    location.href = `torneo.html?id=${s.id}`;
  }
}

async function ricaricaDaFuori(id, messaggio) {
  let nuova;
  try {
    nuova = await api(`/api/partite/${id}`);
  } catch {
    return;
  }
  if (inAttesa) return;
  const cambiaIncontro = !partita || partita.id !== nuova.id;
  partita = nuova;
  azzeraSceltaLocale();
  sb = null;  // la sideboard può essere stata cambiata di là
  if (!(partita.incontro && partita.incontro.prossima_possibile) && $("maestro").dataset.vista === "sideboard") {
    $("maestro").hidden = true;  // la partita dopo è iniziata (anche sull'altro dispositivo): il consiglio non serve più
    maestroGiro++;
  }
  if (cambiaIncontro) history.replaceState(null, "", `index.html?incontro=${partita.id}`);
  if (messaggio) avvisa(messaggio);
  disegna();
}

(function giroDiSincronia() {
  controllaSincronia().finally(() => setTimeout(giroDiSincronia, OGNI_QUANTO));
})();
document.addEventListener("visibilitychange", () => { if (!document.hidden) controllaSincronia(); });

document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !e.target.closest("input, textarea, select")) {
    e.preventDefault();
    annullaMossa();
    return;
  }
  if (e.key === "Escape") {
    chiudiMenu();
    if (cimiteroAperto) { cimiteroAperto = null; disegna(); }
    if (magiaInAttesa) annullaBersaglio();
  }
});
document.addEventListener("click", (e) => {
  // una voce del menu che apre un altro menu non è più nella pagina quando il clic arriva qui: senza questo controllo il menu nuovo si richiudeva subito
  if (!e.target.isConnected) return;
  if (!e.target.closest("#menu-carta") && !e.target.closest(".carta")) chiudiMenu();
});


// Giudice e registro in pannelli che si aprono solo quando servono
function apriPannello(id) {
  for (const altro of ["pannello-registro", "pannello-maestro"]) if (altro !== id) $(altro).hidden = true;
  $(id).hidden = !$(id).hidden;
}
// «Dove ho sbagliato?»: a fine partita il Dojo rigioca le tue decisioni e ti dice dove potevi fare meglio
async function analisiDojo() {
  $("situazione-maestro").textContent = "Il Maestro sta rigiocando le tue decisioni… (qualche secondo, sull'iPad anche un minuto)";
  $("opzioni-maestro").replaceChildren();
  try {
    const r = await api(`/api/partite/${partita.id}/analisi`, { method: "POST" });
    const n = r.errori.length;
    $("situazione-maestro").textContent = r.messaggio || (n
      ? `Ho rigiocato ${r.decisioni} tue decisioni: in ${n} c'era una mossa chiaramente migliore. Il Dojo se lo ricorderà.`
      : `Ho rigiocato ${r.decisioni} tue decisioni: nessun errore chiaro. Bravo, Marco-san.`)
      + (r.non_analizzate ? ` (${r.non_analizzate} decisioni non analizzate per mancanza di tempo)` : "");
    $("opzioni-maestro").replaceChildren(...r.errori.map((e) => {
      const voce = el("li", { className: "opzione-maestro" });
      voce.append(el("strong", { textContent: `Turno ${e.turno} (${e.fase}): hai fatto «${e.fatto}»` }),
        el("div", { textContent: `Era meglio: ${e.meglio} (+${e.perdita} punti nelle prove).` }));
      if (e.mano && e.mano.length) voce.append(el("div", { className: "dettaglio", textContent: "Avevi in mano: " + e.mano.join(", ") }));
      if (e.lezione) voce.append(el("div", { className: "lezione", textContent: "📜 " + e.lezione }));
      return voce;
    }));
    if (r.momenti && r.momenti.length) {
      const svolta = r.svolta != null ? r.momenti[r.svolta] : null;
      if (svolta) $("opzioni-maestro").prepend(el("li", { className: "opzione-maestro migliore" },
        el("strong", { textContent: `⚡ La svolta: turno ${svolta.turno}` }),
        el("div", { textContent: `Hai fatto «${svolta.fatto}»; con «${svolta.meglio}» vincevi ${svolta.vinte_meglio} prove su ${svolta.prove} (con la tua ${svolta.vinte_fatto}).` })));
      $("opzioni-maestro").prepend(el("li", { className: "opzione-maestro" },
        bottone("▶ Rivedi la partita mossa per mossa", () => rivediPartita(r, r.svolta ?? 0))));
    }
  } catch (e) {
    $("situazione-maestro").textContent = `Il Maestro non risponde: ${e.message}`;
  }
}

// «Rivedi la partita»: le tue decisioni una per una, con il tavolo di quel momento, la tua mossa e quella che il
// Maestro ha trovato migliore rigiocandole (punti e prove vinte). Avanti/indietro con i pulsanti.
function rivediPartita(r, i) {
  const m = r.momenti[i], tot = r.momenti.length;
  const chips = (nomi) => nomi.length ? nomi.map((n) => {
    const c = el("span", { className: "chip-carta", textContent: n });
    c.dataset.carta = n.replace(/ \(.*\)$/, "");  // anteprima dell'immagine (comune.js)
    return c;
  }) : [el("span", { className: "dettaglio", textContent: "niente" })];
  const riga = (titolo, nomi) => el("div", { className: "riga-replay" }, el("span", { className: "etichetta", textContent: titolo }), ...chips(nomi));
  const giudizio = !m.meglio ? ["✅ La tua era la mossa migliore.", "bene"]
    : m.errore ? [`❌ Meglio: ${m.meglio} (${m.punti_meglio} contro ${m.punti_fatto} punti).`, "male"]
    : [`🟡 Quasi uguale: ${m.meglio} rendeva appena di più (${m.punti_meglio} contro ${m.punti_fatto}).`, "medio"];
  const prove = `Nelle ${m.prove} prove: con la tua mossa vincevi ${m.vinte_fatto} volte, perdevi ${m.perse_fatto}`
    + (m.meglio ? `; con quella migliore vincevi ${m.vinte_meglio}.` : ".");
  $("situazione-maestro").textContent = `Rivedi la partita · momento ${i + 1} di ${tot} · turno ${m.turno} (${m.fase})`
    + (i === r.svolta ? " · ⚡ la svolta" : "");
  const box = el("li", { className: "opzione-maestro replay" },
    el("div", { textContent: `❤ Tu ${m.vita[0]} · Avversaria ${m.vita[1]} (in mano ${m.mano_avversaria} carte)` }),
    riga("Avversaria", m.campo_avversaria), riga("Il tuo campo", m.campo), riga("La tua mano", m.mano),
    el("div", { className: "fatto-replay" }, el("strong", { textContent: `Hai fatto: «${m.fatto}»` })),
    el("div", { className: `giudizio-replay ${giudizio[1]}`, textContent: giudizio[0] }),
    el("div", { className: "dettaglio", textContent: prove }));
  if (m.lezione) box.append(el("div", { className: "lezione", textContent: "📜 " + m.lezione }));
  const nav = el("div", { className: "nav-replay" },
    bottone("◀ Prima", () => rivediPartita(r, i - 1)), bottone("Dopo ▶", () => rivediPartita(r, i + 1)),
    bottone("Errori", () => rivediPartita(r, r.momenti.findIndex((x, k) => k > i && x.errore) >= 0
      ? r.momenti.findIndex((x, k) => k > i && x.errore) : r.momenti.findIndex((x) => x.errore))));
  nav.children[0].disabled = i === 0;
  nav.children[1].disabled = i === tot - 1;
  nav.children[2].disabled = !r.momenti.some((x) => x.errore);
  nav.children[2].textContent = "Prossimo errore ⏭";
  $("opzioni-maestro").replaceChildren(box, el("li", { className: "opzione-maestro" }, nav));
}

// Il Maestro Miyagi: un solo pannello con le schede «Adesso» (le mosse provate), «Dove ho sbagliato» (analisi e
// replay), «La tua strada» (errori ricorrenti e cosa abbiamo imparato insieme) e i kata (pagina dojo.html).
function apriMaestro(scheda) {
  $("pannello-registro").hidden = true;
  $("pannello-maestro").hidden = false;
  document.querySelectorAll("#schede-maestro button").forEach((b) => b.classList.toggle("attiva", b.dataset.scheda === scheda));
  $("opzioni-maestro").replaceChildren();
  if (scheda === "analisi") return analisiDojo();
  if (scheda === "strada") return laTuaStrada();
  return mosseDiAdesso();
}
document.querySelectorAll("#schede-maestro button").forEach((b) => (b.onclick = () => apriMaestro(b.dataset.scheda)));
$("apri-miyagi").onclick = () => {
  if (!partita || inAttesa) return;
  apriMaestro(partita.vincitore ? "analisi" : "adesso");
};

async function laTuaStrada() {
  $("situazione-maestro").textContent = "La tua strada nel Dojo…";
  try {
    const r = await api("/api/dojo");
    const voci = [];
    const voce = (titolo, righe) => voci.push(el("li", { className: "opzione-maestro" }, el("strong", { textContent: titolo }),
      ...righe.map((t) => el("div", { textContent: t }))));
    $("situazione-maestro").textContent = r.totale_partite
      ? `Partite analizzate: ${r.totale_partite}.` + (r.errori_per_partita_prime_10 != null
        ? ` Errori a partita: ${r.errori_per_partita_prime_10} nelle prime 10, ${r.errori_per_partita_ultime_10} nelle ultime 10.` : "")
      : "Ancora nessuna partita analizzata: a fine partita apri «Dove ho sbagliato».";
    if (r.errori_ricorrenti.length) voce("I tuoi errori ricorrenti", r.errori_ricorrenti.map((e) =>
      `${e.chiave}: ${e.volte} volte` + (e.esempio && e.esempio.fatto ? ` (l'ultima: «${e.esempio.fatto}», meglio «${e.esempio.meglio}»)` : "")));
    const imp = r.imparate || { buone: [], cattive: [] };
    const riga = (v) => `«${v.mossa}»: ${v.punti > 0 ? "+" : ""}${v.punti} punti in media (${v.volte} volte)`;
    if (imp.buone.length) voce("🧠 Imparato insieme: rende di più", imp.buone.map(riga));
    if (imp.cattive.length) voce("🧠 Imparato insieme: rende di meno", imp.cattive.map(riga));
    if (r.carte_di_marco.length) voce("Le carte che giochi di più (anche l'avversaria lo sa)", [r.carte_di_marco.map(([n, k]) => `${n} (${k})`).join(", ")]);
    if (r.partite.length) voce("Le ultime partite", r.partite.slice(0, 8).map((p) =>
      `${p.quando} · ${p.esito}${p.avversaria ? " contro " + p.avversaria : ""} · ${p.errori.length} errori su ${p.decisioni} decisioni`));
    $("opzioni-maestro").replaceChildren(...voci);
  } catch (e) {
    $("situazione-maestro").textContent = `Il Maestro non risponde: ${e.message}`;
  }
}

async function mosseDiAdesso() {
  const pannello = $("pannello-maestro");
  $("situazione-maestro").textContent = "Sto provando le mosse possibili…";
  $("opzioni-maestro").replaceChildren();
  try {
    const r = await api(`/api/partite/${partita.id}/allenatore`);
    $("situazione-maestro").textContent = r.situazione
      + (r.regola && r.regola.perche ? ` La regola dell'esperta: ${r.regola.mossa} — ${r.regola.perche}` : "");
    $("opzioni-maestro").replaceChildren(...r.opzioni.map((o, i) => {
      const voce = el("li", { className: "opzione-maestro" + (i === 0 ? " migliore" : "") });
      voce.append(el("strong", { textContent: (i === 0 ? "★ " : "") + o.mossa }));
      if (o.punteggio != null) voce.append(el("span", { className: "punteggio", textContent: ` ${o.punteggio}/100` }));
      if (o.esito) voce.append(el("div", { textContent: o.esito }));
      if (o.risposte && o.risposte.length) voce.append(el("div", { textContent: "Nei turni dopo, l'avversaria gioca spesso: " + o.risposte.join(", ") }));
      if (o.perche) voce.append(el("div", { textContent: o.perche }));
      if (o.comando === "passa") voce.append(el("div", { className: "lezione", textContent: "«Passa» vuol dire rimandare: nelle prove la mossa giusta si fa comunque più tardi, quindi un punteggio vicino al migliore è normale." }));
      if (o.lezione) voce.append(el("div", { className: "lezione", textContent: "📜 " + o.lezione }));
      if (o.ricordo) voce.append(el("div", { className: "lezione ricordo", textContent: o.ricordo }));
      if (o.esperienza) voce.append(el("div", { className: "lezione ricordo", textContent: o.esperienza }));
      if (o.comando) voce.append(bottone("Fai questa mossa", () => { pannello.hidden = true; invia(o.comando); }));
      return voce;
    }));
  } catch (e) {
    $("situazione-maestro").textContent = `Il Maestro non risponde: ${e.message}`;
  }
}
// iPhone in verticale: durante la partita l'intestazione si chiude in «☰ Menu» (lo stile la mostra intera solo con
// body.menu-aperto); un comando del menu lo richiude.
$("apri-menu").onclick = () => {
  const aperto = document.body.classList.toggle("menu-aperto");
  $("apri-menu").setAttribute("aria-expanded", String(aperto));
};
document.querySelector("header").addEventListener("click", (e) => {
  if (e.target.closest("button") && !e.target.closest("#apri-menu")) {
    document.body.classList.remove("menu-aperto");
    $("apri-menu").setAttribute("aria-expanded", "false");
  }
});
$("apri-registro").onclick = () => apriPannello("pannello-registro");
document.querySelectorAll("[data-chiudi]").forEach((b) => (b.onclick = () => { $(b.dataset.chiudi).hidden = true; }));

// Quando l'avversaria mette qualcosa in pila la carta compare in primo piano: «Lascia risolvere» oppure
// «Rispondi» (si chiude il riquadro e si gioca un istantaneo, illuminato in verde).
let rispostaPer = null;  // id dell'oggetto in pila a cui si sta rispondendo (riquadro chiuso)

// Nel riquadro della giocata: la carta bersagliata e, se ce ne sono altre uguali, tutte in fila come sul tavolo con quella
// giusta segnata e il suo posto a parole.
function bersagliDellaGiocata(cima) {
  return (cima.bersagli || []).filter((r) => r.startsWith("carta:")).flatMap((r) => {
    const id = r.slice(6), i = partita.giocatori.findIndex((g) => g.campo.some((c) => c.id === id));
    if (i < 0) return [];
    const campo = partita.giocatori[i].campo, colpita = campo.find((c) => c.id === id);
    const terra = (c) => /\bLand\b/.test(c.tipo) && c.forza == null;
    const fila = campo.filter((c) => terra(c) === terra(colpita));
    const uguali = (i === 0 ? nellOrdine(fila, terra(colpita) ? "terre" : "permanenti") : fila).filter((c) => c.nome === colpita.nome);
    const dove = uguali.length > 1 ? `: il ${uguali.indexOf(colpita) + 1}° da sinistra dei ${i === 0 ? "tuoi" : "suoi"} ${uguali.length}` : "";
    return [el("div", { className: "bersagli-giocata" },
      el("div", { className: "etichetta", textContent: `🎯 Bersaglio: ${i === 0 ? "" : "la sua carta "}${colpita.nome}${dove}` }),
      el("div", { className: "fila" }, ...uguali.map((c) => {
        const e = cartaEl(c, () => {});
        if (c !== colpita) e.classList.add("non-colpita");
        return e;
      })))];
  });
}

function disegnaGiocataAvversaria() {
  const box = $("giocata-avversaria");
  const cima = partita.pila[partita.pila.length - 1];
  const mostra = cima && cima.controllore !== "Tu" && partita.priorita === "Tu" && !partita.richiesta
    && !partita.vincitore && rispostaPer !== cima.id && !magiaInAttesa;
  box.hidden = !mostra;
  if (!mostra) return;
  const titolo = cima.tipo === "abilita" ? `L'avversaria attiva un'abilità di ${cima.carta}`
    : cima.tipo === "innesco" ? `Si innesca ${cima.carta} dell'avversaria` : `L'avversaria lancia ${cima.carta}`;
  // le carte con cui puoi rispondere, direttamente nel riquadro: un clic e la usi
  const io = partita.giocatori[0];
  const risposte = [
    // `risposta`: niente Disenchant & co. se gli unici bersagli sono permanenti tuoi (dalla mano restano lanciabili)
    ...io.mano.filter((c) => c.giocabile && c.risposta && !/\bLand\b/.test(c.tipo)).map((c) => [c, () =>
      // contromagie e Blast su una magia in pila: il bersaglio è la magia appena lanciata
      cima.tipo === "magia" && (c.bersaglio === "magia" || (c.bersaglio === "blu" && cima.colori.includes("U"))
        || (c.bersaglio === "rosso" && cima.colori.includes("R"))) ? invia(`gioca ${c.nome} su ${cima.id}`) : suMano(c)]),
    ...io.campo.filter((c) => c.giocabile).map((c) => [c, () => suCampo(c, true)]),
  ];
  const sceltaRisposta = risposte.length ? el("div", { className: "risposte" },
    el("div", { className: "etichetta", textContent: "Puoi lanciare ora:" }),
    el("div", { className: "fila" }, ...risposte.map(([c, usa]) => cartaEl(c, () => { rispostaPer = cima.id; usa(); disegna(); })))) : null;
  const carta = el("div", { className: "carta grande" }, faccia({ nome: cima.carta, tipo: "", costo: "", testo: cima.testo }));
  carta.dataset.carta = cima.carta;
  const colpite = bersagliDellaGiocata(cima);
  box.replaceChildren(el("div", { className: "riquadro" + (colpite.length ? " con-bersagli" : "") },
    el("div", { className: "titolo-giocata", textContent: titolo }),
    carta,
    el("div", { className: "dettaglio-giocata", textContent: cima.nome
      + (cima.x ? ` (X=${cima.x})` : "") + (cima.bersaglio ? ` → ${cima.bersaglio}` : "") }),
    ...colpite,
    ...(sceltaRisposta ? [sceltaRisposta] : []),
    el("div", { className: "azioni-giocata" },
      bottone("Lascia risolvere", () => invia("passa")),
      ...(partita.incontro && partita.incontro.annullabili ? [bottone("↶ Annulla la mia ultima mossa", annullaMossa)] : []),
      // anche se nessuna carta è proposta qui: dalla mano si può sempre lanciare quello che è lanciabile (prima, senza
      // risposte proposte, il riquadro copriva la mano e contro Balance non si poteva rispondere)
      ...(colpite.length || risposte.length || io.mano.some((c) => c.giocabile && !/\bLand\b/.test(c.tipo))
        ? [bottone("Guarda il tavolo", () => { rispostaPer = cima.id; disegna();
          avvisa((colpite.length ? "🎯 segna la carta bersagliata. " : "") + "Clicca la carta con cui rispondi (illuminata in verde), oppure «Lascia risolvere» accanto alle carte."); })] : []))));
}

$("vista-cimitero").addEventListener("click", (e) => {
  if (e.target.id !== "vista-cimitero") return;  // clic fuori dal riquadro: lo chiude (con Regrowth = «Indietro»)
  const regrowth = regrowthInCorso();
  cimiteroAperto = null;
  if (regrowth) return annullaBersaglio();
  disegna();
});

// Consiglio di sideboard tra una partita e l'altra (dalle carte dell'avversaria viste finora)
let consiglioMostratoPer = null;

// Animazione di fine partita, una volta per partita: vittoria (oro, raggi e coriandoli nei colori del mana) o
// sconfitta (tavolo in grigio, scritta che cade e trema, cenere). Un tocco la chiude; sparisce comunque da sola.
let finePartitaMostrataPer = null;
sulloSchermoVisibile($("fine-partita"));  // su iPhone il tavolo è più largo dello schermo (comune.js)
let timerFinePartita = null;
const COLORI_CORIANDOLI = ["#f8f3d8", "#3f8fd9", "#2b2620", "#d9452f", "#2f9a4a", "#f6d77a"];

function chiudiFinePartita() {
  clearTimeout(timerFinePartita);
  $("fine-partita").hidden = true;
  document.body.classList.remove("fine-vittoria", "fine-sconfitta", "fine-pareggio");
  if (partita) disegna();  // ora può comparire il consiglio di sideboard
}

function mostraFinePartita() {
  const box = $("fine-partita");
  if (!partita.vincitore) {  // è iniziata un'altra partita
    if (!box.hidden) {
      box.hidden = true;
      document.body.classList.remove("fine-vittoria", "fine-sconfitta", "fine-pareggio");
    }
    return;
  }
  const inc = partita.incontro;
  const chiave = `${partita.id}:${inc ? inc.numero : 0}`;
  if (finePartitaMostrataPer === chiave) return;
  finePartitaMostrataPer = chiave;
  const esito = partita.vincitore === "Tu" ? "vittoria" : partita.vincitore === "Pareggio" ? "pareggio" : "sconfitta";
  const io = inc ? inc.vittorie["Tu"] : 0, lei = inc ? inc.vittorie["Avversaria"] : 0;
  if (inc && inc.torneo_vinto) {  // finale vinta: animazione da campione al posto della vittoria normale
    try { localStorage.setItem(`festa-${inc.torneo}`, "1"); } catch { /* senza memoria del browser: pazienza */ }
    if (!box.hidden) chiudiFinePartita();
    festaCampione([`Hai vinto «${inc.nome_torneo}»`, `Finale vinta ${io}-${lei}${inc.mazzo_avversaria ? ` contro ${inc.mazzo_avversaria}` : ""}`],
      [["Vedi il tabellone", () => { location.href = `torneo.html?id=${inc.torneo}`; }]], () => disegna());
    return;
  }
  const sotto = inc && inc.vincitore
    ? (inc.vincitore === "Tu" ? `Hai vinto l'incontro ${io}-${lei}!` : `L'avversaria vince l'incontro ${lei}-${io}`)
    : esito === "pareggio" ? "La partita non conta: si rigioca"
    : `${esito === "vittoria" ? "Hai vinto" : "Hai perso"} la partita${inc ? ` ${inc.numero} · incontro ${io}-${lei}` : ""}`;
  const quante = esito === "vittoria" ? 80 : esito === "sconfitta" ? 45 : 0;
  const particelle = Array.from({ length: quante }, () => {
    const p = el("span", { className: "particella" });
    p.style.setProperty("--x", `${Math.random() * 100}cqw`);
    p.style.setProperty("--ritardo", `${Math.random() * (esito === "vittoria" ? 1.8 : 3)}s`);
    p.style.setProperty("--durata", `${(esito === "vittoria" ? 2.6 : 5) + Math.random() * 2}s`);
    p.style.setProperty("--deriva", `${(Math.random() - .5) * 30}cqw`);
    p.style.setProperty("--giro", `${(Math.random() - .5) * 1440}deg`);
    p.style.setProperty("--colore", COLORI_CORIANDOLI[Math.floor(Math.random() * COLORI_CORIANDOLI.length)]);
    return p;
  });
  const titoli = { vittoria: "Vittoria!", sconfitta: "Sconfitta", pareggio: "Pareggio" };
  box.className = esito;
  box.replaceChildren(
    el("div", { className: "raggi" }),
    el("div", { className: "particelle" }, ...particelle),
    el("div", { className: "scritta" },
      el("div", { className: "titolo-fine", textContent: titoli[esito] }),
      el("div", { className: "sotto-fine", textContent: sotto }),
      el("div", { className: "tocca-per-chiudere", textContent: "Tocca per continuare" }),
      ...(inc && inc.annullabili ? [el("button", { type: "button", className: "annulla-fine",
        textContent: "↶ Annulla l'ultima mossa", onclick: (e) => { e.stopPropagation(); annullaMossa(); } })] : [])));
  box.onclick = chiudiFinePartita;
  box.hidden = false;
  document.body.classList.add(`fine-${esito}`);
  clearTimeout(timerFinePartita);
  timerFinePartita = setTimeout(chiudiFinePartita, esito === "vittoria" ? 4500 : 4000);
}

// Il consiglio di sideboard lo dà il Maestro, nella sua finestra (2026-11-21, Marco: «uniscilo insieme alla parte
// che viene dopo della sideboard, in maniera chiara e simpatica»). A fine partita, se l'incontro continua, dopo la
// mossa si passa qui con «Avanti» (passi «1 La mossa · 2 La sideboard»); dal pulsante «Consiglio sideboard» si apre
// da solo. In primo piano solo cosa togliere e cosa mettere; piano, chi inizia e cosa aspettarsi in breve; il resto
// in «Tutti i dettagli».
async function mostraConsiglio(dallaMossa = false) {
  if (!partita || !partita.incontro) return;
  const inc = partita.incontro;
  consiglioMostratoPer = `${partita.id}:${inc.numero}`;  // a fine partita il consiglio compare una volta sola
  const box = $("maestro");
  const giro = ++maestroGiro;
  const chiudi = () => { box.hidden = true; maestroGiro++; disegna(); };
  box.onclick = (e) => { if (e.target === box) chiudi(); };
  box.dataset.vista = "sideboard";
  if (box.hidden || !dallaMossa) {
    box.replaceChildren(el("div", { className: "riquadro maestro-riquadro" }, titoloMaestro(inc.numero, dallaMossa ? 2 : 0),
      scenaMaestro("medita", [el("p", { className: "detto-maestro", textContent: "«Guardo le sue carte. Poi le tue.»" })])));
    box.hidden = false;
  }
  let c;
  try {
    const pronto = consiglioInArrivo.get(`${partita.id}:${inc.numero}`);
    consiglioInArrivo.delete(`${partita.id}:${inc.numero}`);  // una volta sola: dopo un cambio di sideboard si richiede
    c = await (pronto || api(`/api/partite/${partita.id}/consiglio-sideboard`));
  } catch (e) {
    if (giro === maestroGiro) box.hidden = true;
    return avvisa("Errore: " + e.message);
  }
  if (giro !== maestroGiro) return;  // chiuso nel frattempo
  disegnaSideboardMaestro(box, c, chiudi, dallaMossa);
}

function titoloMaestro(numero, passo) {  // passo: 1 la mossa, 2 la sideboard, 0 senza passi
  const titolo = el("h2", { textContent: `🥋 Il Maestro · partita ${numero}` });
  if (!passo) return titolo;
  const voce = (n, testo) => el("span", { className: "passo" + (n === passo ? " attivo" : n < passo ? " fatto" : ""),
    textContent: `${n < passo ? "✓" : n} · ${testo}` });
  return el("div", { className: "titolo-maestro" }, titolo,
    el("div", { className: "passi-maestro" }, voce(1, "La mossa"), voce(2, "La sideboard")));
}

function disegnaSideboardMaestro(box, c, chiudi, dallaMossa) {
  const inc = partita.incontro;
  const prossima = inc.numero + 1;
  const vuoto = !Object.keys(c.entra).length;
  const cambi = Object.values(c.entra).reduce((a, b) => a + b, 0);
  const riga = (nome, n, motivo, segno) => el("li", {},
    conCarta(el("b", { textContent: `${segno}${n} ${nome}` }), nome),
    ...(motivo ? [el("span", { className: "motivo", textContent: motivo })] : []));
  const parlato = [el("p", { className: "battuta", textContent: vuoto
    ? "«Il tuo mazzo è già giusto contro di lei. Non cambiare le carte: cambia come le giochi.»"
    : `«Per la partita ${prossima}, ${cambi === 1 ? "un cambio" : `${cambi} cambi`}. Il bambù che si piega al vento non si spezza.»` })];
  if (c.promemoria && c.promemoria.length) {
    parlato.push(el("div", { className: "promemoria-sideboard" }, el("h3", { textContent: "📋 Promemoria" }),
      el("ul", {}, ...c.promemoria.map((t) => el("li", { textContent: t })))));
  }
  if (!vuoto) {
    parlato.push(el("div", { className: "cambi-maestro" },
      el("div", { className: "esce" }, el("h3", { textContent: "Fuori dal mazzo" }),
        el("ul", {}, ...Object.entries(c.esce).map(([n, q]) => riga(n, q, c.motivi_esce[n], "−")))),
      el("div", { className: "entra" }, el("h3", { textContent: "Dentro dalla sideboard" }),
        el("ul", {}, ...Object.entries(c.entra).map(([n, q]) => riga(n, q, c.motivi_entra[n], "+"))))));
  }
  const piano = [...(c.piano || []).slice(0, 2), ...(c.mulligan ? [c.mulligan] : [])];
  if (piano.length) parlato.push(el("p", { className: "dettaglio" }, el("b", { textContent: "Come giocarla: " }), piano.join(" ")));
  if (c.chi_inizia) parlato.push(el("p", { className: "dettaglio", textContent: c.chi_inizia }));
  if (c.aspettati && c.aspettati.length) {
    parlato.push(el("p", { className: "dettaglio" }, el("b", { textContent: "Occhio: " }),
      `dalla sua sideboard può arrivare ${c.aspettati.slice(0, 2).join("; ")}.`));
  }
  const sezione = (titolo, righe) => (righe && righe.length
    ? [el("h4", { textContent: titolo }), el("ul", {}, ...righe.map((t) => el("li", { textContent: t })))] : []);
  const lettura = c.lei ? ` Lei sembra un mazzo ${c.lei.toLowerCase()}, il tuo è ${c.tu.toLowerCase()}.` : "";
  parlato.push(el("details", { className: "dettagli-maestro" }, el("summary", { textContent: "Tutti i dettagli" }),
    el("p", { className: "dettaglio", textContent: (c.carte_viste
      ? `Hai visto ${c.carte_viste} ${c.carte_viste === 1 ? "carta" : "carte"} dell'avversaria (${c.visto}).`
      : "Non hai ancora visto carte dell'avversaria.") + lettura }),
    ...sezione("Come giocare questo confronto", c.piano),
    ...sezione("Le tue carte migliori qui", c.punti_forti),
    ...sezione("Da non togliere", c.tieni),
    ...sezione("Dalla sua sideboard può arrivare", c.aspettati)));
  const via = () => { box.hidden = true; maestroGiro++; };
  const bottoni = vuoto
    ? [bottone(`Gioca la partita ${prossima}`, () => { via(); prossimaPartita(); }), bottone("Ok", chiudi)]
    : [bottone(`Fai i cambi e gioca la partita ${prossima}`, async () => { via(); await applicaConsiglio(c); prossimaPartita(); }),
       bottone("Fai i cambi e ritocca", () => { via(); applicaInPreparazione(c); disegnaSideboard(); }),
       bottone("Faccio io", chiudi)];
  bottoni[0].classList.add("principale");
  // la finestra copre il pulsante in alto: da qui si può ancora annullare la mossa che ha chiuso la partita
  if (inc.annullabili) bottoni.push(bottone("↶ Annulla l'ultima mossa", () => { via(); annullaMossa(); }));
  box.replaceChildren(el("div", { className: "riquadro maestro-riquadro sideboard-maestro" },
    titoloMaestro(inc.numero, dallaMossa ? 2 : 0), scenaMaestro("indica", parlato), el("div", { className: "riga-bottoni" }, ...bottoni)));
  fermaInPosa(box);
}

// il consiglio dentro il pannello della sideboard, da ritoccare con «−» e «+» prima di confermare
function applicaInPreparazione(c) {
  sb = null;
  const s = sbInPreparazione();
  for (const [nome, q] of Object.entries(c.entra)) { s.side[nome] -= q; s.mazzo[nome] = (s.mazzo[nome] || 0) + q; }
  for (const [nome, q] of Object.entries(c.esce)) { s.mazzo[nome] -= q; s.side[nome] = (s.side[nome] || 0) + q; }
}

async function applicaConsiglio(c) {
  try {
    partita = await api(`/api/partite/${partita.id}/sideboard`, { method: "POST", body: JSON.stringify({ entra: c.entra, esce: c.esce }) });
    sb = null;
    avvisa("Sideboard fatta come consigliato.");
  } catch (e) {
    avvisa("Errore: " + e.message);
  }
}

// Versione in alto: se non corrisponde a quella dello zip, il browser sta usando file vecchi (ricaricare la pagina)
api("/api/versione").then((v) => {
  $("versione").textContent = `v ${v.versione}`;
}).catch(() => {});

// -------------------------------------------------------------------------------------------- Il Maestro del Dojo
function elencoPunti(righe) {
  return el("ul", {}, ...righe.map((t) => el("li", { textContent: t })));
}

// A fine partita il Maestro rivede le tue mosse importanti (app/maestro.py) e ti dice la mossa più importante che hai
// sbagliato, cosa avresti dovuto fare e quale kata del Dojo rileggere. Il server rivede un pezzo alla volta (circa 2 s a chiamata): qui si
// richiama finché non ha finito, mostrando gli errori man mano che li trova. L'ultimo resoconto resta nel browser
// (localStorage «osa-maestro-ultima») e il Dojo lo mostra in cima alla pagina.
let maestroMostratoPer = null;
// Più veloce (2026-11-23, Marco: «devi fare in modo che il dojo sia più veloce»): appena la partita finisce, durante
// l'animazione, si chiede già il resoconto del Maestro (finché non è finito) e il consiglio di sideboard. Quando la
// finestra del Maestro si apre, la mossa è già pronta e il tai chi parte subito; «Annulla mossa» butta via tutto.
const maestroInArrivo = new Map();  // «id:numero» -> Promise del resoconto finito (null se qualcosa va storto)
const consiglioInArrivo = new Map();  // «id:numero» -> Promise del consiglio di sideboard
function preparaMaestro(id, numero, conSideboard) {
  const chiave = `${id}:${numero}`;
  if (!maestroInArrivo.has(chiave)) {
    maestroInArrivo.set(chiave, (async () => {
      let r = null;
      for (let i = 0; i < 300 && !(r && (r.finito || !r.totale)); i++) {
        r = await api(`/api/partite/${id}/maestro?numero=${numero}`, { method: "POST" });
      }
      return r && (r.finito || !r.totale) ? r : null;
    })().catch(() => null));
  }
  if (conSideboard && !consiglioInArrivo.has(chiave)) {
    const c = maestroInArrivo.get(chiave).then(() => api(`/api/partite/${id}/consiglio-sideboard`));
    c.catch(() => consiglioInArrivo.delete(chiave));  // un errore: lo richiederà mostraConsiglio
    consiglioInArrivo.set(chiave, c);
  }
}
let maestroGiro = 0;  // ogni apertura ha il suo numero: chiudendo, il giro vecchio smette di chiamare il server

function linkKata(n, titolo) {
  return el("a", { className: "link-kata", href: `dojo.html#kata-${n}`, target: "_blank", rel: "noopener",
    textContent: `🥋 Kata ${n}: ${titolo}` });
}

// Il Maestro (2026-11-21, Marco: «un maestro giapponese, una sola mossa, la più importante, e cosa dovevo fare con
// un movimento di tai chi»): un vecchio maestro disegnato in SVG. Mentre rivede medita; poi fa «mani come nuvole»
// (la tua mossa se ne va col vento), raccoglie l'energia e la spinge verso il fumetto, dove arriva la mossa giusta.
// Le braccia girano con SMIL (animateTransform con il centro esplicito: va anche su Safari, come l'intro), le
// scritte con le animazioni CSS sugli stessi tempi. Un tocco sulla scena salta alla fine; ↻ rifà il movimento.
const TAICHI_DURATA = 3.6;  // secondi (era 6,5: «il dojo deve essere più veloce», 2026-11-23): alla fine resta ferma l'ultima posa (fill="freeze")
const TAICHI_TEMPI = [0, 0.12, 0.3, 0.48, 0.62, 0.8, 1];  // basse, sx su, dx su, sx su, raccoglie, apre, ferma
const PELLE = "#e2b48a", GI = "#efe9dc", GI_OMBRA = "#c9bfa9";

function animaPosa(tipo, valori) {
  const curve = TAICHI_TEMPI.slice(1).map(() => ".45 0 .55 1").join(";");
  return `<animateTransform attributeName="transform" type="${tipo}" dur="${TAICHI_DURATA}s" fill="freeze"
    calcMode="spline" keyTimes="${TAICHI_TEMPI.join(";")}" keySplines="${curve}" values="${valori.join(";")}"/>`;
}

// Un braccio: spalla (sx, sy) → gomito (ex, ey) → mano (hx, hy) nella posa di riposo (mani davanti alla pancia);
// `spalla` e `gomito` sono gli angoli delle pose nei TAICHI_TEMPI (calcolati per le lunghezze 34 e 36). Posa finale:
// la mano sinistra preme l'energia verso il basso, la destra si apre verso il fumetto.
function braccioMaestro([sx, sy], [ex, ey], [hx, hy], spalla, gomito, anima) {
  const verso = Math.atan2(hy - ey, hx - ex) * 180 / Math.PI;  // mano aperta, dita lungo l'avambraccio
  const giro = (angoli, cx, cy) => (anima ? animaPosa("rotate", angoli.map((a) => `${a} ${cx} ${cy}`)) : "");
  return `<g transform="rotate(0 ${sx} ${sy})">${giro(spalla, sx, sy)}
      <line x1="${sx}" y1="${sy}" x2="${ex}" y2="${ey}" stroke="${GI_OMBRA}" stroke-width="17" stroke-linecap="round"/>
      <line x1="${sx}" y1="${sy}" x2="${ex}" y2="${ey}" stroke="${GI}" stroke-width="15" stroke-linecap="round"/>
      <g transform="rotate(0 ${ex} ${ey})">${giro(gomito, ex, ey)}
        <line x1="${ex}" y1="${ey}" x2="${hx}" y2="${hy}" stroke="${GI_OMBRA}" stroke-width="14" stroke-linecap="round"/>
        <line x1="${ex}" y1="${ey}" x2="${hx}" y2="${hy}" stroke="${GI}" stroke-width="12" stroke-linecap="round"/>
        <ellipse cx="${hx}" cy="${hy}" rx="8" ry="5" transform="rotate(${verso} ${hx} ${hy})" fill="${PELLE}"
          stroke="#b98a60" stroke-width=".8"/>
      </g>
    </g>`;
}

function figuraMaestro(modo) {  // "medita" | "taichi" | "inchino" | "indica" (il tai chi fermo alla fine)
  const taichi = modo === "taichi" || modo === "indica";
  const oscilla = taichi ? animaPosa("translate", ["0 0", "-3 2", "3 2", "-3 2", "0 3", "3 1", "3 1"]) : "";
  const inchino = modo === "inchino" ? `<animateTransform attributeName="transform" type="translate" dur="1.4s"
    begin="0.5s" repeatCount="2" values="0 0;0 8;0 8;0 0" keyTimes="0;.35;.6;1" fill="freeze"/>` : "";
  const enso = taichi
    ? `<animate attributeName="stroke-dashoffset" from="603" to="45" dur="1.8s" begin="0.2s" fill="freeze"/>` : "";
  const qi = taichi ? `<circle cx="110" cy="156" r="0" fill="#ffd77a" opacity="0">
      <animate attributeName="r" dur="${TAICHI_DURATA}s" fill="freeze" keyTimes="0;.6;.7;.8;.9;1" values="0;0;7;9;5;5"/>
      <animate attributeName="cx" dur="${TAICHI_DURATA}s" fill="freeze" keyTimes="0;.6;.7;.8;.9;1" values="110;110;110;200;245;245"/>
      <animate attributeName="cy" dur="${TAICHI_DURATA}s" fill="freeze" keyTimes="0;.6;.7;.8;.9;1" values="156;156;150;98;95;95"/>
      <animate attributeName="opacity" dur="${TAICHI_DURATA}s" fill="freeze" keyTimes="0;.6;.66;.86;.9;1" values="0;0;1;1;0;0"/>
    </circle>` : "";
  const alone = taichi
    ? `<animate attributeName="opacity" dur="${TAICHI_DURATA}s" fill="freeze" keyTimes="0;.58;.66;.86;1" values="0;0;1;.3;0"/>` : "";
  return `<svg viewBox="0 0 220 270" role="img" aria-label="Il Maestro del Dojo">
  <defs><radialGradient id="alone-qi"><stop offset="0" stop-color="#ffd77a" stop-opacity=".55"/>
    <stop offset="1" stop-color="#ffd77a" stop-opacity="0"/></radialGradient></defs>
  <circle cx="110" cy="128" r="96" fill="none" stroke="#b8504a" stroke-opacity=".55" stroke-width="9"
    stroke-linecap="round" stroke-dasharray="603" stroke-dashoffset="${taichi ? 603 : 45}" transform="rotate(-115 110 128)">${enso}</circle>
  <g opacity=".22" fill="#fff">
    <ellipse cx="80" cy="258" rx="70" ry="7"><animate attributeName="cx" values="80;96;80" dur="7s" repeatCount="indefinite"/></ellipse>
    <ellipse cx="150" cy="262" rx="60" ry="6"><animate attributeName="cx" values="150;132;150" dur="9s" repeatCount="indefinite"/></ellipse>
  </g>
  <g>${oscilla}
    <path d="M84 178 L136 178 L162 247 L141 251 L110 202 L79 251 L58 247 Z" fill="${GI}" stroke="${GI_OMBRA}" stroke-width="1.5"/>
    <ellipse cx="62" cy="252" rx="11" ry="5" fill="#1d1b19"/><ellipse cx="158" cy="252" rx="11" ry="5" fill="#1d1b19"/>
    <g>${inchino}
      <path d="M78 114 Q80 104 93 102 L127 102 Q140 104 142 114 L138 182 L82 182 Z" fill="${GI}" stroke="${GI_OMBRA}" stroke-width="1.5"/>
      <path d="M99 102 L110 126 L121 102 Z" fill="${PELLE}"/>
      <path d="M97 102 L110 142 M123 102 L110 142" stroke="${GI_OMBRA}" stroke-width="3" fill="none"/>
      <rect x="81" y="166" width="58" height="9" rx="2" fill="#1d1b19"/>
      <path d="M108 174 l-7 17 h5 l4 -12 l4 12 h5 l-7 -17 z" fill="#1d1b19"/>
      <rect x="103" y="94" width="14" height="12" fill="${PELLE}"/>
      <ellipse cx="89" cy="82" rx="4" ry="6" fill="${PELLE}"/><ellipse cx="131" cy="82" rx="4" ry="6" fill="${PELLE}"/>
      <circle cx="110" cy="79" r="21" fill="${PELLE}"/>
      <path d="M90 68 q-5 9 -1 22 q4 -2 5 -9 z M130 68 q5 9 1 22 q-4 -2 -5 -9 z" fill="#d6d6d6"/>
      <ellipse cx="103" cy="65" rx="5" ry="2.5" fill="#fff" opacity=".25"/>
      <path d="M94 72 q6 -5 13 -1 M113 71 q7 -4 13 1" stroke="#f4f4f4" stroke-width="3.2" fill="none" stroke-linecap="round"/>
      <path d="M97 78 q4 3 8 0 M115 78 q4 3 8 0" stroke="#4a3020" stroke-width="1.6" fill="none" stroke-linecap="round"/>
      <path d="M93 81 l-3 2 M127 81 l3 2" stroke="#b98a60" stroke-width="1" fill="none"/>
      <path d="M110 79 q-3 7 0 8" stroke="#b98a60" stroke-width="1.4" fill="none" stroke-linecap="round"/>
      <path d="M105 104 q5 14 5 17 q0 -3 5 -17 q-5 2 -10 0 z" fill="#f2f2f2"/>
      <path d="M110 89 C102 87 96 92 94 103 C98 96 104 93 110 93 C116 93 122 96 126 103 C124 92 118 87 110 89 Z" fill="#f2f2f2"/>
      <circle cx="110" cy="140" r="26" fill="url(#alone-qi)" opacity="0">${alone}</circle>
      ${braccioMaestro([84, 112], [72.4, 143.9], [106.2, 156.3], [0, 25, 0, 25, 0, 15, 15], [0, -75, 0, -75, 0, -35, -35], taichi)}
      ${braccioMaestro([136, 112], [147.6, 143.9], [113.8, 156.3], [0, 0, -25, 0, 0, -80, -80], [0, 0, 75, 0, 0, -95, -95], taichi)}
    </g>
  </g>
  ${qi}
</svg>`;
}

function scenaMaestro(modo, parlato) {
  const figura = el("div", { className: `maestro-figura ${modo}` });
  figura.innerHTML = figuraMaestro(modo);  // testo fisso, nessun dato della partita
  return el("div", { className: "maestro-scena" }, figura, el("div", { className: "maestro-fumetto" }, ...parlato));
}

function fermaInPosa(box) {  // «indica»: il movimento già finito, la mano aperta verso il fumetto
  const svg = box.querySelector(".maestro-figura.indica svg");
  if (svg && svg.setCurrentTime) svg.setCurrentTime(TAICHI_DURATA + 1);
}

function saltaTaichi(box) {  // alla fine del movimento, subito
  const svg = box.querySelector(".maestro-figura svg");
  if (svg && svg.setCurrentTime) svg.setCurrentTime(TAICHI_DURATA + 1);
  box.querySelector(".maestro-riquadro")?.classList.add("subito");
}

function laMossa(r) {  // la mossa più importante, detta col tai chi
  const m = r.mossa;
  const parlato = [
    el("p", { className: "battuta", textContent: `Turno ${m.turno}. Una sola mossa, la più importante.` }),
    el("p", { className: "sbagliata" }, "Hai giocato: ", el("span", { className: "fatto", textContent: m.tua })),
    el("p", { className: "giusta" }, "Dovevi: ", el("b", { textContent: m.consiglio })),
  ];
  const resto = [];
  if (m.perche.length) resto.push(elencoPunti(m.perche.slice(0, 2)));
  // dalle partite vere dei tornei (app/partite_vere.py), o il piano contro il suo tipo di mazzo (2026-11-23)
  if (m.vera) {
    resto.push(el("p", { className: "partita-vera" }, "📜 Nelle partite vere: ", m.vera.testo, " ",
      el("a", { className: "link-kata", href: `dojo.html#vera-${m.vera.chiave}`, target: "_blank", rel: "noopener",
        textContent: `(${m.vera.chi})` })));
  } else if (m.piano) {
    resto.push(el("p", { className: "partita-vera", textContent: `🗺 ${m.piano.piano}` }));
  }
  if (r.quanti_errori > 1) resto.push(el("p", { className: "foglie", textContent: "Le altre mosse sono foglie. Questa era il ramo." }));
  resto.push(el("p", { className: "kata-errore" }, linkKata(m.kata, m.titolo_kata), el("i", { textContent: ` «${m.detto}»` })));
  parlato.push(el("div", { className: "resto" }, ...resto));
  return parlato;
}

function disegnaMaestro(box, r, chiudi, avanti = null) {  // avanti: alla sideboard (se l'incontro continua)
  const titolo = titoloMaestro(r.numero, avanti ? 1 : 0);
  let modo, parlato;
  if (!r.finito) {
    const pieno = el("span", { className: "pieno" });
    pieno.style.width = `${r.totale ? Math.round(100 * r.fatte / r.totale) : 0}%`;
    modo = "medita";
    parlato = [el("p", { className: "detto-maestro", textContent: "«Prima guardo. Poi parlo.»" }),
      el("div", { className: "stima mia" }, el("span", { className: "etichetta-stima", textContent: "Mosse riviste" }),
        el("span", { className: "barra" }, pieno), el("b", { textContent: `${r.fatte}/${r.totale}` }))];
  } else if (r.mossa) {
    modo = "taichi";
    parlato = laMossa(r);
  } else {
    modo = "inchino";
    parlato = [el("p", { className: "detto-maestro", textContent: `«${r.detto}»` })];
    if (r.lodi.length) {
      parlato.push(el("p", { className: "dettaglio", textContent: `Mi è piaciuto il turno ${r.lodi[0].turno}: ${r.lodi[0].lode}` }));
    }
  }
  if (r.finito && r.parziale) {
    parlato.push(el("p", { className: "dettaglio",
      textContent: "Il gioco è stato riaperto a partita iniziata: le mosse di prima non le ho viste." }));
  }
  const scena = scenaMaestro(modo, parlato);
  const bottoni = [avanti ? bottone(r.finito ? "Ho capito: ora la sideboard ➜" : "Salta alla sideboard ➜", avanti)
    : bottone(r.finito ? "Ok, ho capito" : "Chiudi", chiudi)];
  if (r.finito) bottoni[0].classList.add("principale");
  if (modo === "taichi") {
    scena.title = "Tocca per vedere subito la mossa";
    scena.onclick = (e) => { if (!e.target.closest("a")) saltaTaichi(box); };
    bottoni.push(bottone("↻ Rifai il movimento", () => disegnaMaestro(box, r, chiudi, avanti)));
  }
  bottoni.push(el("a", { className: "link", href: "dojo.html", target: "_blank", rel: "noopener", textContent: "Apri il Dojo" }));
  box.replaceChildren(el("div", { className: `riquadro maestro-riquadro${modo === "taichi" ? " parla" : ""}` }, titolo, scena,
    el("div", { className: "riga-bottoni" }, ...bottoni)));
  if (modo === "taichi" && matchMedia("(prefers-reduced-motion: reduce)").matches) saltaTaichi(box);
}

async function mostraMaestro(numero, automatico) {
  if (!partita || !partita.incontro) return;
  const box = $("maestro");
  const giro = ++maestroGiro;
  const chiudi = () => { box.hidden = true; maestroGiro++; disegna(); };
  box.onclick = (e) => { if (e.target === box) chiudi(); };
  box.dataset.vista = "mossa";
  // a fine partita, se l'incontro continua, dopo la mossa il Maestro passa alla sideboard (stessa finestra)
  const avanti = automatico && partita.incontro.prossima_possibile ? () => mostraConsiglio(true) : null;
  // subito visibile (anche mentre il server pensa): così il consiglio di sideboard aspetta il Maestro
  box.replaceChildren(el("div", { className: "riquadro maestro-riquadro" },
    titoloMaestro(numero || partita.incontro.numero, avanti ? 1 : 0),
    scenaMaestro("medita", [el("p", { className: "detto-maestro", textContent: "«Prima guardo. Poi parlo.»" })])));
  box.hidden = false;
  const id = partita.id;
  const pronto = numero ? maestroInArrivo.get(`${id}:${numero}`) : null;
  for (let i = 0; i < 300; i++) {
    let r;
    try {
      r = (i === 0 && pronto && await pronto)
        || await api(`/api/partite/${id}/maestro` + (numero ? `?numero=${numero}` : ""), { method: "POST" });
    } catch (e) {
      if (giro !== maestroGiro) return;
      box.hidden = true;
      if (!automatico) avvisa("Errore: " + e.message);
      return disegna();
    }
    if (giro !== maestroGiro || !partita || partita.id !== id) return;  // chiuso, o un'altra partita
    if (!r.totale) {  // niente da rivedere (es. il gioco è stato riaperto a fine partita)
      if (avanti) return mostraConsiglio();
      if (automatico) { box.hidden = true; return disegna(); }
      box.replaceChildren(el("div", { className: "riquadro" }, el("h2", { textContent: "🥋 Il Maestro" }),
        el("p", { textContent: "Non ho visto le mosse di questa partita: le guardo solo mentre il gioco resta aperto. "
          + "Gioca la prossima e a fine partita ti dico tutto." }),
        el("div", { className: "riga-bottoni" }, bottone("Ok", chiudi))));
      return;
    }
    disegnaMaestro(box, r, chiudi, avanti);
    if (r.finito) {
      try {
        localStorage.setItem("osa-maestro-ultima", JSON.stringify({ quando: new Date().toISOString(),
          contro: partita.incontro.mazzo_avversaria || "", ...r }));
      } catch { /* solo una comodità: il Dojo non mostrerà l'ultima partita */ }
      return;
    }
  }
}
