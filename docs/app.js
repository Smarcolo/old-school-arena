let partita = null;
const orbGiaVisti = new Set();  // lanci di Chaos Orb già animati (o già sul tavolo)
let magiaInAttesa = null; // comando ("gioca X" o "attiva X") che aspetta il clic sul bersaglio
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

function scegliBersaglio(rif) {
  const magia = magiaInAttesa;
  magiaInAttesa = null;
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
  return el("div", { className: "faccia-testo" },
    el("div", { className: "riga-nome" }, el("b", { textContent: c.nome }), el("span", { textContent: c.costo || "" })),
    el("div", { className: "riga-tipo", textContent: c.tipo || "" }),
    el("div", { className: "riga-testo", textContent: c.testo || "" }));
}

function faccia(c) {
  // sotto c'è sempre la carta disegnata: si vede mentre l'immagine arriva o se non arriva affatto
  const contenitore = el("div", { className: "faccia" }, facciaTestuale(c));
  if (immaginiNonDisponibili.has(c.nome)) return contenitore;
  const img = el("img", { src: urlImmagine(c.nome), alt: c.nome, draggable: false });
  img.onload = () => img.classList.add("caricata");
  img.onerror = () => { immaginiNonDisponibili.add(c.nome); img.remove(); };
  if (img.complete && img.naturalWidth) img.classList.add("caricata");
  contenitore.append(img);
  return contenitore;
}

function cartaEl(c, azione) {
  const comb = partita.combattimento;
  const inBanda = comb && comb.bande && comb.bande.some((b) => b.includes(c.id));
  const classi = ["carta", c.giocabile && "giocabile", inBanda && "in-banda", c.tappata && "tappata", c.appena_entrata && "appena-entrata", c.danni && "ferita",
    comb && comb.attaccanti.includes(c.id) && "attaccante", comb && comb.bloccanti.includes(c.id) && "bloccante",
    (attaccantiScelti.has(c.id) || inFondoScelte.has(c.id) || bloccanteScelto === c.id || blocchiScelti.some(([, b]) => b === c.id)) && "selezionata"];
  const e = el("div", { className: classi.filter(Boolean).join(" ") }, faccia(c));
  e.dataset.carta = c.nome;
  e.dataset.id = c.id;
  if (c.forza != null) e.append(el("span", { className: "pt", textContent: `${c.forza}/${c.costituzione - c.danni}` }));
  const blocco = coppieBlocco().get(c.id);
  const attacca = comb && comb.attaccanti.includes(c.id);
  const nota_combattimento = blocco ? (attacca ? `bloccato da ${blocco.con.map(nomeCarta).join(" + ")}` : `blocca ${blocco.con.map(nomeCarta).join(" + ")}`)
    : attacca ? (comb.bloccanti_dichiarati ? "non bloccato" : "attacca") : comb && comb.bloccanti.includes(c.id) && "blocca";
  const note = [c.incanta && `incanta ${c.incanta}`, c.scudi && (c.scudi > 1 ? `scudo ×${c.scudi}` : "scudo"),
    nota_combattimento].filter(Boolean);
  if (note.length) e.append(el("span", { className: "nota", textContent: note.join(" · ") }));
  if (blocco) {
    e.style.setProperty("--colore-blocco", blocco.colore);
    e.classList.add("in-blocco");
    e.append(el("span", { className: "segno-blocco", textContent: `⚔${blocco.n}` }));
  }
  e.title = [c.nome, c.tipo, c.costo, (c.abilita || []).join(", "), ...(c.attivabili || []).map((a) => "clic: " + a.testo),
    c.danni ? `${c.danni} danni` : "", c.appena_entrata ? "appena entrata" : "", c.tappata ? "tappata" : ""]
    .filter(Boolean).join(" · ");
  e.onclick = () => azione(c);
  return e;
}

function suCampo(c, mio) {
  if (magiaInAttesa) return scegliBersaglio(c.id);
  if (partita.richiesta === "attaccanti" && mio && c.forza != null) {
    attaccantiScelti.has(c.id) ? attaccantiScelti.delete(c.id) : attaccantiScelti.add(c.id);
    return disegna();
  }
  if (partita.richiesta === "bloccanti") {
    if (mio && c.forza != null && !c.tappata) {
      bloccanteScelto = c.id;
      blocchiScelti = blocchiScelti.filter(([, b]) => b !== c.id);
      avvisa(`Ora clicca la creatura attaccante che ${c.nome} deve bloccare.`);
    } else if (mio) {
      avvisa(c.tappata ? `${c.nome} è tappata e non può bloccare.`
        : `${c.nome} non è una creatura: non può bloccare.` + (c.attivabili && c.attivabili.length
          ? " Mishra's Factory va animata prima dei blocchi, quando ti fermi con «Ti attaccano!»." : ""));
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
    if (a.ora && a.tipo === "macina") {  // Millstone: anche sul proprio grimorio (es. per riempire il cimitero)
      opzioni.push([`Macina l'avversaria`, () => invia(`attiva ${c.id} ${i + 1} su avversaria`)],
        [`Macina il tuo grimorio`, () => invia(`attiva ${c.id} ${i + 1} su me`)]);
    } else if (a.ora) opzioni.push([`Attiva ${descriviAbilita(a.testo)}`, () => attivaAbilita(c, a, i)]);
    // abilità che ora non si può usare per mancanza di mana: si vede lo stesso, con il motivo
    else if (a.motivo && a.motivo.includes("mana")) opzioni.push([`✕ ${descriviAbilita(a.testo)}`, () => avvisa(a.motivo)]);
  });
  // mana a mano: tappi tu le terre (scegliendo il colore) e poi lanci; la magia usa prima il mana in riserva
  // per le terre (Mishra's Factory, City of Brass...) il mana viene per primo nel menu: è l'uso più frequente
  const voci_mana = c.mana_ora ? [...c.mana].map((col) => [[pallino(col), ` mana ${NOMI_MANA[col] || ""}`],
    () => invia(`tappa ${c.id} per ${col.toLowerCase()}`)]) : [];
  if (/\bLand\b/.test(c.tipo)) opzioni.unshift(...voci_mana); else opzioni.push(...voci_mana);
  if (!opzioni.length) {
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
  avvisa(attaccantiScelti.size ? `Attaccanti scelti: ${attaccantiScelti.size}. Premi «⚔ Attacca» in alto.` : "Nessun attaccante scelto.");
  disegna();
}

function attivaAbilita(c, a, i) {
  const cmd = `attiva ${c.id} ${i + 1}`;
  // «Sacrifice an artifact / a creature» (Atog...): un menu con i tuoi artefatti (o creature) e scegli tu
  if (a.sacrifica && !a.bersaglio) {
    const adatte = partita.giocatori[0].campo.filter((x) => a.sacrifica === "artefatto"
      ? /Artifact/.test(x.tipo_attuale || x.tipo) : x.forza != null);
    if (!adatte.length) return avvisa(`Non hai ${a.sacrifica === "artefatto" ? "artefatti" : "creature"} da sacrificare.`);
    avvisa(`Scegli ${a.sacrifica === "artefatto" ? "l'artefatto" : "la creatura"} da sacrificare per ${c.nome}.`);
    return apriMenu(c, adatte.map((x) =>
      [`Sacrifica ${x.nome}${x.tappata ? " (tappato)" : ""}`, () => invia(`${cmd} su ${x.id}`)]));
  }
  if (a.bersaglio === "avversario" || (a.bersaglio && BERSAGLIO_OVVIO[c.nome])) return invia(`${cmd} su avversaria`);
  // Chaos Orb: un menu con i permanenti dell'avversaria (o tocca una carta sul tavolo), poi l'Orb vola e la distrugge
  if (a.tipo === "chaos_orb") {
    const suoi = partita.giocatori[1].campo;
    avvisa(`Su quale carta lanci ${c.nome}?`);
    return apriMenu(c, [...suoi.map((x) => [`🌀 Lancia su ${x.nome}`, () => invia(`${cmd} su ${x.id}`)]),
      ["Scegli un'altra carta sul tavolo", () => {
        magiaInAttesa = cmd; document.body.classList.add("mirino");
        avvisa(`Tocca la carta su cui far cadere ${c.nome}.`); disegna();
      }]]);
  }
  if (a.bersaglio) {
    magiaInAttesa = cmd;
    document.body.classList.add("mirino");
    avvisa(`Scegli il bersaglio dell'abilità di ${c.nome}.`);
    return disegna();
  }
  invia(cmd);
}

// Menu sopra la carta quando un clic può voler dire più cose (attaccare o usare un'abilità).
function apriMenu(c, opzioni) {
  const menu = $("menu-carta");
  menu.replaceChildren(el("div", { className: "titolo-menu", textContent: c.nome }),
    ...opzioni.map(([testo, fai]) => {
      const b = bottone("", () => { chiudiMenu(); fai(); });
      b.append(...(Array.isArray(testo) ? testo : [testo]));  // testo o elementi (pallini del mana)
      return b;
    }));
  const carta = document.querySelector(`.carta[data-id="${c.id}"]`);
  const r = carta ? carta.getBoundingClientRect() : { left: 20, top: 20, bottom: 20 };
  menu.hidden = false;
  menu.style.left = `${Math.max(8, Math.min(r.left + scrollX, innerWidth - menu.offsetWidth - 8))}px`;
  menu.style.top = `${r.top + scrollY - menu.offsetHeight - 6 < scrollY ? r.bottom + scrollY + 6 : r.top + scrollY - menu.offsetHeight - 6}px`;
}

function chiudiMenu() {
  $("menu-carta").hidden = true;
}

async function attaccaConScelte() {
  const ids = [...attaccantiScelti];
  if (partita.richiesta !== "attaccanti") await invia("passa");  // dalla principale 1 si va al combattimento
  if (partita.richiesta === "attaccanti") await invia(`attacca con ${ids.join(", ")}`);
  else avvisa("Non si è arrivati alla dichiarazione degli attaccanti: " + ($("messaggio").textContent || ""));
}

function bottone(testo, azione) {
  return el("button", { type: "button", textContent: testo, onclick: azione });
}

let cambi = { entra: {}, esce: {} };
const conCarta = (e, nome) => { e.dataset.carta = nome; return e; };

function apriSideboard() {
  cambi = { entra: {}, esce: {} };
  disegnaSideboard();
}

function sposta(dove, nome, delta, massimo) {
  const attuale = (cambi[dove][nome] || 0) + delta;
  cambi[dove][nome] = Math.max(0, Math.min(massimo, attuale));
  disegnaSideboard();
}

function disegnaSideboard() {
  const pannello = $("pannello-sideboard");
  const liste = partita.incontro && partita.incontro.liste;
  if (!liste) { pannello.hidden = true; return; }
  pannello.hidden = false;
  const tot = (d) => Object.values(d).reduce((a, b) => a + b, 0);
  const colonna = (titolo, lista, dove, testo) => el("div", { className: "colonna" },
    el("h3", { textContent: titolo }),
    ...Object.entries(lista).sort().map(([nome, q]) => el("div", { className: "riga-side" },
      conCarta(el("span", { textContent: `${q} ${nome}` }), nome),
      el("span", { className: "cambio", textContent: cambi[dove][nome] ? `${testo} ${cambi[dove][nome]}` : "" }),
      bottone("−", () => sposta(dove, nome, -1, q)), bottone("+", () => sposta(dove, nome, 1, q)))));
  const pari = tot(cambi.entra) === tot(cambi.esce);
  pannello.replaceChildren(
    el("h2", { textContent: `Sideboard prima della partita ${partita.incontro.numero + 1}` }),
    el("div", { className: "colonne" },
      colonna("Mazzo (togli)", liste.mazzo, "esce", "esce"),
      colonna("Sideboard (metti)", liste.sideboard, "entra", "entra")),
    el("p", { textContent: pari ? `Scambi: ${tot(cambi.entra)}` : `Togli ${tot(cambi.entra)} carte dal mazzo per metterne ${tot(cambi.entra)} dalla sideboard (ora: ${tot(cambi.esce)}).` }),
    bottone("Conferma", confermaSideboard), bottone("Chiudi", () => { $("pannello-sideboard").hidden = true; }));
}

async function confermaSideboard() {
  try {
    partita = await api(`/api/partite/${partita.id}/sideboard`, { method: "POST", body: JSON.stringify(cambi) });
    cambi = { entra: {}, esce: {} };
    avvisa("Sideboard aggiornata.");
    disegna();
    disegnaSideboard();
  } catch (e) {
    avvisa("Errore: " + e.message);
  }
}

async function prossimaPartita() {
  if (inAttesa) return;
  inAttesa = true;
  $("pannello-sideboard").hidden = true;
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
    return;
  }
  barra.hidden = !partita.richiesta;
  if (partita.richiesta === "mulligan") {
    const m = partita.mulligan;
    barra.replaceChildren(...(m.tenuta
      ? [el("span", { textContent: `Clicca ${m.da_mettere_in_fondo} ${m.da_mettere_in_fondo === 1 ? "carta" : "carte"} della mano da mettere in fondo al mazzo.` }),
         bottone(`Metti in fondo (${inFondoScelte.size}/${m.da_mettere_in_fondo})`, () => invia(`in fondo ${[...inFondoScelte].join(", ")}`))]
      : [el("span", { textContent: m.fatti ? `Mano iniziale (mulligan fatti: ${m.fatti}).` : "Mano iniziale: la tieni?" }),
         bottone("Tengo", () => invia("tengo")),
         bottone("Mulligan", () => invia("mulligan"))]));
  } else if (partita.richiesta === "scelta" && partita.scelta.tipo === "cerca") {
    const sc = partita.scelta;
    const scelta = el("select", {}, ...sc.carte.map((c) => el("option", { value: c.id, textContent: c.nome })));
    barra.replaceChildren(el("span", { textContent: sc.testo ? sc.testo.charAt(0).toUpperCase() + sc.testo.slice(1) + "." : `${sc.fonte}: scegli una carta.` }), scelta,
      bottone("Scegli", () => invia(`scelgo ${scelta.value}`)));
  } else if (partita.richiesta === "scelta" && partita.scelta.tipo === "danni") {
    const sc = partita.scelta;
    barra.replaceChildren(
      el("span", { textContent: `Banding: dividi i ${sc.danni} danni di ${sc.fonte}. Tutti su una creatura, oppure scrivi «danni 2 su …, 1 su …».` }),
      ...sc.candidate.map((c) => bottone(`Tutti su ${c.nome}`, () => invia(`danni su ${c.id}`))));
  } else if (partita.richiesta === "scelta") {
    barra.replaceChildren(
      el("span", { textContent: `${partita.scelta.carta}: ${partita.scelta.testo}` }),
      bottone(`Paga ${partita.scelta.costo}`, () => invia("paga")),
      bottone("Non pago", () => invia("non pago")));
  } else if (partita.richiesta === "attaccanti") {
    barra.replaceChildren(
      el("span", { textContent: "Combattimento: clicca le creature che attaccano." }),
      bottone(`Attacca con le scelte (${attaccantiScelti.size})`, () => attaccantiScelti.size
        ? invia(`attacca con ${[...attaccantiScelti].join(", ")}`)
        : avvisa("Clicca prima le creature che attaccano (o «Non attacco»).")),
      ...(attaccantiScelti.size > 1 ? [bottone("Attacca in banda", () => invia(`attacca con ${[...attaccantiScelti].join(" + ")}`))] : []),
      bottone("Attacca con tutto", () => invia("attacca con tutto")),
      bottone("Nessun attacco", () => invia("non attacco")));
  } else if (partita.richiesta === "bloccanti") {
    const descrizione = blocchiScelti.map(([a, b]) => `${nomeCarta(b)} blocca ${nomeCarta(a)}`).join("; ");
    barra.replaceChildren(
      el("span", { textContent: descrizione || "Ti attaccano: clicca una tua creatura, poi l'attaccante da bloccare." }),
      bottone("Conferma blocchi", () => invia(blocchiScelti.length
        ? "blocca " + blocchiScelti.map(([a, b]) => `${a} con ${b}`).join("; ") : "nessun blocco")),
      bottone("Nessun blocco", () => invia("nessun blocco")),
      bottone("Ricomincia", () => { azzeraScelteCombattimento(); disegna(); }));
  }
}

// Pallino colorato al posto della lettera del mana (W bianco, U blu, B nero, R rosso, G verde, C incolore)
function pallino(colore) {
  return el("span", { className: `pallino pallino-${colore}`, title: NOMI_MANA[colore] || colore });
}

const NOMI_MANA = { W: "bianco", U: "blu", B: "nero", R: "rosso", G: "verde", C: "incolore" };

// Bersagli ovvi: non serve cliccarli (Mind Twist si gioca sempre sull'avversaria).
const BERSAGLIO_OVVIO = { "Mind Twist": "avversaria", "Mirror Universe": "avversaria" };

function chiediX(c) {
  if (!c.x) return "";
  const x = prompt(`${c.nome}: quanto vale X?`, "1");
  return x === null ? null : ` x=${parseInt(x, 10) || 0}`;
}

function suMano(c) {
  // scelte tra le carte della mano (scarto a fine turno, Recall...): basta cliccare la carta
  const sc = partita.scelta;
  if (partita.richiesta === "scelta" && sc && sc.carte && sc.carte.some((x) => x.id === c.id)) return invia(`scelgo ${c.id}`);
  if (partita.richiesta === "mulligan") {
    if (!partita.mulligan.tenuta) return;
    inFondoScelte.has(c.id) ? inFondoScelte.delete(c.id) : inFondoScelte.add(c.id);
    return disegna();
  }
  const x = chiediX(c);
  if (x === null) return;
  if (c.bersaglio && BERSAGLIO_OVVIO[c.nome]) return invia(`gioca ${c.nome}${x} su ${BERSAGLIO_OVVIO[c.nome]}`);
  if (c.bersaglio) {
    if (c.bersaglio === "carta_tuo_cimitero") cimiteroAperto = "tu";  // Regrowth: si sceglie nel cimitero
    magiaInAttesa = `gioca ${c.nome}${x}`;
    document.body.classList.add("mirino");
    avvisa(`Scegli il bersaglio di ${c.nome}: clicca una creatura o il nome di un giocatore (Esc per annullare).`);
    return;
  }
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
    case "mantenimento": return "Mantenimento: scattano gli effetti di inizio turno.";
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

function giocabiliInMano() {
  return partita.giocatori[0].mano.filter((c) => c.giocabile && !/\bLand\b/.test(c.tipo)).map((c) => c.nome);
}

function cosaFare() {
  const p = partita;
  if (p.richiesta === "mulligan") return "Guarda la tua mano: «Tengo» o «Mulligan».";
  if (p.richiesta === "attaccanti") return "Clicca le tue creature che attaccano, poi «Attacca con le scelte» (o «Nessun attacco»).";
  if (p.richiesta === "bloccanti") return "Clicca una tua creatura e poi l'attaccante che deve bloccare, poi «Conferma blocchi».";
  if (p.richiesta === "scelta") return "Rispondi alla scelta qui sotto (se riguarda la tua mano puoi cliccare la carta).";
  if (p.priorita !== "Tu") return "L'avversaria sta giocando…";
  const carte = [...new Set(giocabiliInMano())];
  const puoi = carte.length ? ` Ora puoi usare: ${carte.join(", ")} (illuminate in verde).` : "";
  if (p.pila.length) return `In pila c'è ${p.pila[p.pila.length - 1].nome}.` + puoi + " Altrimenti «Lascia risolvere».";
  if (p.attivo === "Tu" && p.fase === "mantenimento")
    return "Mantenimento: è l'unico momento per usare Mirror Universe (scambia i punti vita). Oppure «Avanti».";
  if (p.attivo === "Tu" && p.fase === "principale 1")
    return ("Clicca una carta della mano per giocarla; clicca una tua creatura per attaccare o usare un'abilità." + puoi).trim();
  return (puoi || "Non hai carte da giocare in questo momento.").trim();
}

// I pulsanti dicono cosa succede davvero passando la priorità in quel momento.
// Pulsanti nel riquadro del turno per le abilità del momento (animare Mishra's Factory, Mirror Universe...)
function bottoniAbilita(adatta, etichetta) {
  return partita.giocatori[0].campo.flatMap((c) => (c.attivabili || []).map((a, i) => [c, a, i]))
    .filter(([, a]) => a.ora && adatta(a)).map(([c, a, i]) => bottone(etichetta(c), () => attivaAbilita(c, a, i)));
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
  if (p.fase === "finale") return [bottone("Passa al mio turno", () => invia("passa"))];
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
      el("span", { className: "tocca" + (tocca ? " a-te" : ""), textContent: tocca ? "● tocca a te" : "○ aspetta" })),
    el("ol", { className: "fasi" }, ...FASI.map((f) => el("li", {
      className: f === partita.fase ? "corrente" : "", textContent: NOMI_FASI[f] }))),
    el("div", { className: "spiegazione" },
      el("div", { className: "fase-ora", textContent: fase() }),
      el("div", { className: "cosa-fare", textContent: cosaFare() })),
    el("div", { className: "azioni-turno" }, ...azioniTurno(),
      ...(partita.incontro && partita.incontro.annullabili ? [el("button", { type: "button", className: "secondario",
        textContent: "↶ Annulla", title: "Torna a prima della tua ultima mossa (Ctrl+Z)", onclick: annullaMossa })] : [])));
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
  const titolo = el("h2", {
    className: "nome-giocatore",
    onclick: () => magiaInAttesa && scegliBersaglio(umano ? "me" : "avversaria"),
  },
    el("span", { className: "nome", textContent: umano ? "Tu" : "Avversaria" }),
    vitaEl(g, umano),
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
  const righe = umano
    ? [fila(altri, suQuesto, "permanenti"), fila(terre, suQuesto, "terre")]
    : [fila(terre, suQuesto, "terre"), fila(altri, suQuesto, "permanenti")];
  const campo = el("div", { className: "campo" }, ...righe);
  if (!g.campo.length) campo.append(el("div", { className: "vuoto", textContent: "Nessun permanente in campo" }));
  sezione.replaceChildren(titolo, el("div", { className: "area-giocatore" }, campo, mucchi(g, umano)));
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
    el("span", { className: "nome-mucchio", textContent: g.cima ? "Grimorio · cima scoperta" : "Grimorio" }));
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
function disegnaCimitero() {
  const box = $("vista-cimitero");
  const g = cimiteroAperto === "tu" ? partita.giocatori[0] : cimiteroAperto === "avversaria" ? partita.giocatori[1] : null;
  box.hidden = !g || !g.cimitero.length;
  if (box.hidden) return;
  box.replaceChildren(el("div", { className: "riquadro" },
    el("div", { className: "testata" },
      el("h2", { textContent: `Cimitero ${cimiteroAperto === "tu" ? "tuo" : "dell'avversaria"} (${g.cimitero.length})` }),
      bottone("✕", () => { cimiteroAperto = null; disegna(); })),
    el("div", { className: "griglia-cimitero" }, ...g.cimitero.slice().reverse().map((c) => cartaEl(c, () => {
      if (magiaInAttesa) { cimiteroAperto = null; scegliBersaglio(c.id); }
    })))));
}

function disegnaMano() {
  const g = partita.giocatori[0];
  $("mano").replaceChildren(el("div", { className: "etichetta", textContent: `La tua mano (${g.mano.length})` }),
    el("div", { className: "fila mano-carte" }, ...g.mano.map((c) => cartaEl(c, suMano))));
}

function disegna() {
  (partita.chaos_orb || []).forEach((l) => orbGiaVisti.add(l.chiave));  // già sul tavolo: niente animazione
  (partita.spazzate || []).forEach((l) => orbGiaVisti.add(l.chiave));
  const inc = partita.incontro;
  const punteggio = inc ? `Incontro ${inc.vittorie["Tu"]}-${inc.vittorie["Avversaria"]} · partita ${inc.numero}` : "";
  $("info").textContent = punteggio + (inc && inc.mazzo_avversaria ? ` · contro ${inc.mazzo_avversaria}` : "");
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
        const voce = el("div", { className: `oggetto-pila ${o.controllore === "Tu" ? "mia" : "sua"}`,
          title: o.testo || o.nome, onclick: () => magiaInAttesa && scegliBersaglio(o.id) },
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
  if (inc && inc.prossima_possibile && consiglioMostratoPer !== `${partita.id}:${inc.numero}`) {
    consiglioMostratoPer = `${partita.id}:${inc.numero}`;  // a fine partita il consiglio compare da solo, una volta
    mostraConsiglio();
  }
  disegnaCimitero();
  $("eventi").replaceChildren(...partita.eventi.slice().reverse().map((t) => el("li", { textContent: t })));
}

let inAttesa = false;  // una richiesta di gioco alla volta: un doppio clic non manda due comandi

async function invia(testo) {
  if (inAttesa) return;
  inAttesa = true;
  try {
    const r = await api(`/api/partite/${partita.id}/comando`, { method: "POST", body: JSON.stringify({ testo }) });
    if (r.partita.richiesta !== partita.richiesta || !r.messaggio.startsWith("Mossa non valida")) azzeraScelteCombattimento();
    await animaChaosOrb(r.partita);  // sul tavolo di prima: l'Orb vola sulla carta colpita
    await animaSpazzate(r.partita);  // Armageddon: esplosione e via tutte le terre
    partita = r.partita;
    avvisa(r.messaggio);
    disegna();
  } catch (e) {
    avvisa("Errore: " + e.message);
  } finally {
    inAttesa = false;
  }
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

function scrittaGrande(testo, classe) {
  const s = el("div", { className: `scritta-spazzata ${classe}`, textContent: testo });
  document.body.append(s);
  return s.animate([{ opacity: 0, transform: "translate(-50%,-50%) scale(.5)" },
    { opacity: 1, transform: "translate(-50%,-50%) scale(1.05)", offset: 0.3 },
    { opacity: 1, transform: "translate(-50%,-50%) scale(1)", offset: 0.75 },
    { opacity: 0, transform: "translate(-50%,-50%) scale(1.2)" }], { duration: 1900, fill: "forwards" })
    .finished.finally(() => s.remove());
}

// Wrath of God: una colonna di luce bianca scende dal cielo, le creature si sbiancano e salgono svanendo.
function luceDivina(ids) {
  const carte = ids.map((id) => document.querySelector(`.carta[data-id="${id}"]`)).filter(Boolean);
  const luce = el("div", { className: "luce-divina" });
  document.body.append(luce);
  const anim = [scrittaGrande("WRATH OF GOD", "scritta-wrath"),
    luce.animate([{ opacity: 0, transform: "scaleY(0)" }, { opacity: 1, transform: "scaleY(1)", offset: 0.3 },
      { opacity: 1, offset: 0.7 }, { opacity: 0 }], { duration: 1900, easing: "ease-out", fill: "forwards" })
      .finished.finally(() => luce.remove())];
  carte.forEach((c, i) => anim.push(c.animate([
    { transform: "translateY(0)", filter: "none", opacity: 1 },
    { transform: "translateY(0)", filter: "brightness(2.2) grayscale(1)", opacity: 1, offset: 0.35 },
    { transform: "translateY(-120px) scale(.85)", filter: "brightness(3) grayscale(1) blur(3px)", opacity: 0 },
  ], { duration: 1400, delay: 350 + i * 60, easing: "ease-in", fill: "forwards" }).finished));
  return Promise.all(anim);
}

// Shatterstorm: lampi sul tavolo, gli artefatti si incrinano e vanno in pezzi (schegge che cadono).
function tempestaDiSchegge(ids) {
  const carte = ids.map((id) => document.querySelector(`.carta[data-id="${id}"]`)).filter(Boolean);
  const lampo = el("div", { className: "lampo-tempesta" });
  document.body.append(lampo);
  const anim = [scrittaGrande("SHATTERSTORM", "scritta-shatter"),
    lampo.animate([{ opacity: 0 }, { opacity: .8, offset: .08 }, { opacity: 0, offset: .16 }, { opacity: .6, offset: .26 },
      { opacity: 0, offset: .34 }, { opacity: 0 }], { duration: 1500, fill: "forwards" }).finished.finally(() => lampo.remove())];
  const schegge = [];
  carte.forEach((c, i) => {
    const r = c.getBoundingClientRect();
    anim.push(c.animate([{ transform: "translate(0,0)", opacity: 1, filter: "none" },
      { transform: "translate(-3px,2px) rotate(-2deg)", filter: "brightness(1.8) contrast(1.4)", opacity: 1, offset: 0.4 },
      { transform: "translate(3px,-2px) rotate(2deg)", opacity: 1, offset: 0.5 },
      { transform: "scale(.9)", opacity: 0, offset: 0.55 }, { opacity: 0 }],
      { duration: 1500, delay: 200 + i * 80, fill: "forwards" }).finished);
    for (let k = 0; k < 10; k++) {  // pezzi della carta che cadono girando
      const p = el("div", { className: "scheggia" });
      const w = r.width * (.2 + Math.random() * .2), h = r.height * (.15 + Math.random() * .2);
      Object.assign(p.style, { left: `${r.left + Math.random() * (r.width - w)}px`, top: `${r.top + Math.random() * (r.height - h)}px`,
        width: `${w}px`, height: `${h}px` });
      document.body.append(p); schegge.push(p);
      anim.push(p.animate([{ opacity: 0, transform: "translate(0,0) rotate(0)" }, { opacity: 0, offset: .5 },
        { opacity: 1, transform: "translate(0,0) rotate(0)", offset: .52, easing: "ease-in" },
        { opacity: 0, transform: `translate(${(Math.random() - .5) * 160}px, ${120 + Math.random() * 160}px) rotate(${(Math.random() - .5) * 540}deg)` }],
        { duration: 1700, delay: 200 + i * 80, fill: "forwards" }).finished);  // easing sul tratto di caduta, non su tutto
    }
  });
  return Promise.all(anim).finally(() => schegge.forEach((p) => p.remove()));
}

function esplosione(ids) {
  const carte = ids.map((id) => document.querySelector(`.carta[data-id="${id}"]`)).filter(Boolean);
  const cx = innerWidth / 2, cy = innerHeight / 2;
  const lampo = el("div", { className: "esplosione" }), onda = el("div", { className: "onda-urto" });
  const scritta = el("div", { className: "scritta-armageddon", textContent: "ARMAGEDDON" });
  document.body.append(lampo, onda, scritta);
  const animazioni = [
    lampo.animate([{ opacity: 0, transform: "translate(-50%,-50%) scale(.1)" },
      { opacity: 1, transform: "translate(-50%,-50%) scale(1)", offset: 0.25 },
      { opacity: 0, transform: "translate(-50%,-50%) scale(1.8)" }], { duration: 1100, easing: "ease-out", fill: "forwards" }),
    onda.animate([{ opacity: .9, transform: "translate(-50%,-50%) scale(.05)" },
      { opacity: 0, transform: "translate(-50%,-50%) scale(3)" }], { duration: 1200, easing: "ease-out", fill: "forwards" }),
    scritta.animate([{ opacity: 0, transform: "translate(-50%,-50%) scale(.4)" },
      { opacity: 1, transform: "translate(-50%,-50%) scale(1.1)", offset: 0.3 },
      { opacity: 1, transform: "translate(-50%,-50%) scale(1)", offset: 0.75 },
      { opacity: 0, transform: "translate(-50%,-50%) scale(1.3)" }], { duration: 1800, fill: "forwards" }),
    document.querySelector("main").animate([{ transform: "translate(0,0)" }, { transform: "translate(-10px,6px)" },
      { transform: "translate(9px,-7px)" }, { transform: "translate(-6px,-4px)" }, { transform: "translate(0,0)" }],
      { duration: 450, delay: 150 }),
  ];
  carte.forEach((c) => {
    const r = c.getBoundingClientRect();
    const dx = r.left + r.width / 2 - cx, dy = r.top + r.height / 2 - cy, d = Math.hypot(dx, dy) || 1;
    const via = 500 + Math.random() * 300, giro = (Math.random() - .5) * 720;
    animazioni.push(c.animate([
      { transform: "translate(0,0) rotate(0)", filter: "none", opacity: 1 },
      { transform: "translate(-4px,3px) rotate(-3deg)", filter: "brightness(2) sepia(1) saturate(4)", opacity: 1, offset: 0.25 },
      { transform: `translate(${dx / d * via}px, ${dy / d * via}px) rotate(${giro}deg) scale(.4)`, filter: "brightness(.3)", opacity: 0 },
    ], { duration: 1300, delay: 200 + Math.random() * 250, easing: "cubic-bezier(.5,0,.8,.6)", fill: "forwards" }));
  });
  return Promise.all(animazioni.map((a) => a.finished)).finally(() => { lampo.remove(); onda.remove(); scritta.remove(); });
}

function volaOrb(lancio) {
  const bersaglio = document.querySelector(`.carta[data-id="${lancio.colpito}"]`);
  if (!bersaglio) return Promise.resolve();
  const partenza = document.querySelector(`.carta[data-id="${lancio.orb}"]`);
  const arrivo = bersaglio.getBoundingClientRect();
  const da = partenza ? partenza.getBoundingClientRect()
    : { left: innerWidth / 2 - arrivo.width / 2, top: innerHeight - arrivo.height - 20, width: arrivo.width, height: arrivo.height };
  const orb = el("img", { className: "orb-in-volo", src: urlImmagine("Chaos Orb"), alt: "Chaos Orb" });
  Object.assign(orb.style, { left: `${da.left}px`, top: `${da.top}px`, width: `${da.width}px`, height: `${da.height}px` });
  document.body.append(orb);
  const dx = arrivo.left - da.left, dy = arrivo.top - da.top;
  const alto = -Math.max(220, innerHeight * 0.35);
  const volo = orb.animate([
    { transform: "translate(0, 0) rotateY(0) rotateZ(0) scale(1)" },
    { transform: `translate(${dx * 0.3}px, ${alto}px) rotateY(540deg) rotateZ(200deg) scale(1.5)`, offset: 0.35 },
    { transform: `translate(${dx * 0.7}px, ${alto * 0.8}px) rotateY(1080deg) rotateZ(420deg) scale(1.4)`, offset: 0.65 },
    { transform: `translate(${dx}px, ${dy}px) rotateY(1440deg) rotateZ(720deg) scale(1)` },
  ], { duration: 1700, easing: "cubic-bezier(.3,.1,.3,1)", fill: "forwards" });
  return volo.finished.then(() => {
    bersaglio.classList.add("colpita-da-orb");
    const colpo = bersaglio.animate([
      { transform: "translate(0,0) rotate(0)" }, { transform: "translate(-8px,4px) rotate(-6deg)" },
      { transform: "translate(8px,-4px) rotate(5deg)" }, { transform: "translate(0,0) rotate(0) scale(.2)", opacity: 0 },
    ], { duration: 600, easing: "ease-in", fill: "forwards" });
    orb.animate([{ opacity: 1 }, { opacity: 0, transform: `translate(${dx}px, ${dy}px) rotateZ(720deg) scale(1.2)` }],
      { duration: 600, fill: "forwards" });
    return colpo.finished;
  }).finally(() => orb.remove());
}

async function caricaMazzi() {
  const mazzi = await api("/api/mazzi");
  const opzioni = (predefinito) => mazzi.map((m) => el("option", { value: m.nome, textContent: `${m.nome} (${m.totale})`, selected: m.nome === predefinito }));
  $("mazzo").replaceChildren(...opzioni("Verde (prova)"));
  const tc = mazzi.filter((m) => m.origine === "tcdecks").length;
  $("mazzo-avversaria").replaceChildren(
    el("option", { value: "auto", textContent: tc ? `Automatico (top 8 TCDecks: ${tc})` : "Automatico (nessun mazzo TCDecks: prova)", selected: true }),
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
  document.body.classList.remove("mirino");
  avvisa("Annullato.");
  disegna();
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    chiudiMenu();
    if (cimiteroAperto) { cimiteroAperto = null; disegna(); }
    if (magiaInAttesa) annullaBersaglio();
  }
});
document.addEventListener("click", (e) => {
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
$("maestro").onclick = () => {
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
$("apri-registro").onclick = () => apriPannello("pannello-registro");
document.querySelectorAll("[data-chiudi]").forEach((b) => (b.onclick = () => { $(b.dataset.chiudi).hidden = true; }));

// Quando l'avversaria mette qualcosa in pila la carta compare in primo piano: «Lascia risolvere» oppure
// «Rispondi» (si chiude il riquadro e si gioca un istantaneo, illuminato in verde).
let rispostaPer = null;  // id dell'oggetto in pila a cui si sta rispondendo (riquadro chiuso)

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
    ...io.mano.filter((c) => c.giocabile && !/\bLand\b/.test(c.tipo)).map((c) => [c, () =>
      // contromagie e Blast su una magia in pila: il bersaglio è la magia appena lanciata
      cima.tipo === "magia" && (c.bersaglio === "magia" || (c.bersaglio === "blu" && cima.colori.includes("U"))
        || (c.bersaglio === "rosso" && cima.colori.includes("R"))) ? invia(`gioca ${c.nome} su ${cima.id}`) : suMano(c)]),
    ...io.campo.filter((c) => c.giocabile).map((c) => [c, () => suCampo(c, true)]),
  ];
  const sceltaRisposta = risposte.length ? el("div", { className: "risposte" },
    el("div", { className: "etichetta", textContent: "Rispondi con:" }),
    el("div", { className: "fila" }, ...risposte.map(([c, usa]) => cartaEl(c, () => { rispostaPer = cima.id; usa(); disegna(); })))) : null;
  const carta = el("div", { className: "carta grande" }, faccia({ nome: cima.carta, tipo: "", costo: "", testo: cima.testo }));
  carta.dataset.carta = cima.carta;
  box.replaceChildren(el("div", { className: "riquadro" },
    el("div", { className: "titolo-giocata", textContent: titolo }),
    carta,
    el("div", { className: "dettaglio-giocata", textContent: cima.nome
      + (cima.x ? ` (X=${cima.x})` : "") + (cima.bersaglio ? ` → ${cima.bersaglio}` : "") }),
    ...(sceltaRisposta ? [sceltaRisposta] : []),
    el("div", { className: "azioni-giocata" },
      bottone("Lascia risolvere", () => invia("passa")),
      ...(partita.incontro && partita.incontro.annullabili ? [bottone("↶ Annulla la mia ultima mossa", annullaMossa)] : []),
      ...(risposte.length ? [bottone("Guarda il tavolo", () => { rispostaPer = cima.id; disegna();
        avvisa("Clicca la carta con cui rispondi (illuminata in verde), oppure «Lascia risolvere» in alto."); })] : []))));
}

$("vista-cimitero").addEventListener("click", (e) => {
  if (e.target.id === "vista-cimitero") { cimiteroAperto = null; disegna(); }  // clic fuori dal riquadro
});

// Consiglio di sideboard tra una partita e l'altra (dalle carte dell'avversaria viste finora)
let consiglioMostratoPer = null;

async function mostraConsiglio() {
  let c;
  try {
    c = await api(`/api/partite/${partita.id}/consiglio-sideboard`);
  } catch (e) {
    return avvisa("Errore: " + e.message);
  }
  const box = $("consiglio-sideboard");
  const riga = (nome, n, motivo, segno) => el("li", {},
    conCarta(el("b", { textContent: `${segno} ${n} ${nome}` }), nome), el("span", { className: "dettaglio", textContent: ` — ${motivo}` }));
  const prossima = partita.incontro.numero + 1;
  const vuoto = !Object.keys(c.entra).length;
  box.replaceChildren(el("div", { className: "riquadro" },
    el("h2", { textContent: `Sideboard per la partita ${prossima}` }),
    el("p", { className: "dettaglio", textContent: `Basato su ${c.base}: ${c.visto}.` }),
    ...(c.promemoria && c.promemoria.length ? [el("h3", { textContent: "📋 Promemoria" }),
      el("ul", {}, ...c.promemoria.map((t) => el("li", { textContent: t })))] : []),
    ...(vuoto ? [el("p", { textContent: "Consiglio: nessun cambio. Le carte della tua sideboard non servono più di quelle che hai nel mazzo contro quello che hai visto." })]
      : [el("h3", { textContent: "Metti dentro" }),
         el("ul", {}, ...Object.entries(c.entra).map(([n, q]) => riga(n, q, c.motivi_entra[n], "+"))),
         el("h3", { textContent: "Togli" }),
         el("ul", {}, ...Object.entries(c.esce).map(([n, q]) => riga(n, q, c.motivi_esce[n], "−")))]),
    el("div", { className: "riga-bottoni" },
      ...(vuoto ? [] : [
        bottone(`Applica e gioca la partita ${prossima}`, async () => { box.hidden = true; await applicaConsiglio(c); prossimaPartita(); }),
        bottone("Applica e ritocca", async () => { box.hidden = true; cambi = { entra: { ...c.entra }, esce: { ...c.esce } }; disegnaSideboard(); })]),
      bottone(vuoto ? "Ok" : "Lo faccio io", () => { box.hidden = true; }))));
  box.hidden = false;
}

async function applicaConsiglio(c) {
  try {
    partita = await api(`/api/partite/${partita.id}/sideboard`, { method: "POST", body: JSON.stringify({ entra: c.entra, esce: c.esce }) });
    avvisa("Sideboard fatta come consigliato.");
  } catch (e) {
    avvisa("Errore: " + e.message);
  }
}

// Versione in alto: se non corrisponde a quella dello zip, il browser sta usando file vecchi (ricaricare la pagina)
api("/api/versione").then((v) => {
  $("versione").textContent = `v ${v.versione}`;
}).catch(() => {});

// «Annulla»: torna a prima della tua ultima mossa (anche più volte, dentro la partita in corso)
async function annullaMossa() {
  if (inAttesa) return;
  inAttesa = true;
  try {
    const r = await api(`/api/partite/${partita.id}/annulla`, { method: "POST" });
    azzeraScelteCombattimento();
    magiaInAttesa = null;
    rispostaPer = null;
    document.body.classList.remove("mirino");
    partita = r.partita;
    avvisa(r.messaggio);
    disegna();
  } catch (e) {
    avvisa("Errore: " + e.message);
  } finally {
    inAttesa = false;
  }
}

document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && partita && partita.incontro && partita.incontro.annullabili
      && !["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)) {
    e.preventDefault();
    annullaMossa();
  }
});
