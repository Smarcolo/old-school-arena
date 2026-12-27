// Anteprima dell'immagine della carta al passaggio del mouse (se il server riesce a ottenerla).
const anteprima = Object.assign(document.createElement("img"), { id: "anteprima", alt: "" });
document.body.append(anteprima);
const immaginiMancanti = new Set();

// «v=1993»: le immagini con la cornice old school hanno un indirizzo nuovo, così il browser non mostra più quelle
// moderne che aveva in memoria dalle versioni precedenti.
function urlImmagine(nome) {
  return `/api/immagini/${encodeURIComponent(nome)}?v=1993`;
}

// Pedine disegnate per il gioco: il drago di Rukh Egg.
const IMMAGINI_PEDINE = { "Rukh": "pedina_rukh.svg" };
function immagineDi(nome) {
  return IMMAGINI_PEDINE[nome] || urlImmagine(nome);
}

function mostraAnteprima(nome, evento, elemento) {
  if (!nome || immaginiMancanti.has(nome) || matchMedia("(hover: none)").matches) return;
  const src = immagineDi(nome);
  if (anteprima.getAttribute("src") !== src) anteprima.src = src;
  anteprima.onerror = () => { immaginiMancanti.add(nome); anteprima.classList.remove("visibile"); };
  anteprima.onload = () => anteprima.classList.add("visibile");
  if (anteprima.complete && anteprima.naturalWidth) anteprima.classList.add("visibile");
  posizionaAnteprima(evento, elemento);
}

// Accanto alla carta (non sotto il mouse), sempre tutta dentro lo schermo e sopra i pop-up: prima stava sotto il
// riquadro della giocata e il menu della carta la copriva in parte («le carte si vedono nel pop up tagliate», Marco
// 2026-12-27). Dal lato opposto al menu della carta, se è aperto.
function posizionaAnteprima(evento, elemento) {
  const larghezza = Math.round(Math.min(280, (innerHeight - 20) * 488 / 680, innerWidth * .4)), altezza = larghezza * 680 / 488;
  anteprima.style.width = `${larghezza}px`;
  let r = elemento ? elemento.getBoundingClientRect() : { left: evento.clientX, right: evento.clientX, top: evento.clientY, bottom: evento.clientY };
  const menu = document.getElementById("menu-carta");
  if (menu && !menu.hidden) {
    const m = menu.getBoundingClientRect();
    if (m.right > r.left && m.left < r.right) r = { left: Math.min(r.left, m.left), right: Math.max(r.right, m.right), top: r.top, bottom: r.bottom };
  }
  const destra = r.right + 12, sinistra = r.left - 12 - larghezza;
  const x = destra + larghezza <= innerWidth - 10 ? destra : sinistra >= 10 ? sinistra : innerWidth - larghezza - 10;
  const y = (r.top + r.bottom) / 2 - altezza / 2;
  anteprima.style.left = `${Math.max(10, x)}px`;
  anteprima.style.top = `${Math.max(10, Math.min(y, innerHeight - altezza - 10))}px`;
}

function nascondiAnteprima() {
  anteprima.classList.remove("visibile");
}

// Delegato: qualunque elemento con data-carta mostra l'anteprima.
document.addEventListener("mouseover", (e) => {
  const t = e.target.closest("[data-carta]");
  if (t) mostraAnteprima(t.dataset.carta, e, t);
});
document.addEventListener("mouseout", (e) => {
  if (e.target.closest("[data-carta]")) nascondiAnteprima();
});

// iPad e telefoni: niente passaggio del mouse. Tenendo premuta una carta compare grande al centro finché non si
// alza il dito; il tocco normale resta un clic (gioca, attacca...). Dopo una pressione lunga il clic si annulla.
let pressioneLunga = null;
let mostrataColTocco = false;

document.addEventListener("touchstart", (e) => {
  const t = e.target.closest("[data-carta]");
  if (!t) return;
  clearTimeout(pressioneLunga);
  pressioneLunga = setTimeout(() => {
    const nome = t.dataset.carta;
    if (immaginiMancanti.has(nome)) return;
    anteprima.src = immagineDi(nome);
    anteprima.onload = () => anteprima.classList.add("visibile");
    if (anteprima.complete && anteprima.naturalWidth) anteprima.classList.add("visibile");
    const larghezza = Math.min(320, innerWidth - 40);
    anteprima.style.width = `${larghezza}px`;
    anteprima.style.left = `${(innerWidth - larghezza) / 2}px`;
    anteprima.style.top = `${Math.max(10, (innerHeight - larghezza * 1.394) / 2)}px`;
    mostrataColTocco = true;
  }, 450);
}, { passive: true });

function fineTocco() {
  clearTimeout(pressioneLunga);
  if (!mostrataColTocco) return;
  nascondiAnteprima();
  setTimeout(() => { mostrataColTocco = false; }, 500);  // il clic che segue l'alzata del dito arriva prima
}
document.addEventListener("touchend", fineTocco);
document.addEventListener("touchcancel", fineTocco);
document.addEventListener("touchmove", () => clearTimeout(pressioneLunga), { passive: true });
document.addEventListener("click", (e) => {
  if (mostrataColTocco) {  // il dito si è alzato dopo una pressione lunga: non è un clic sulla carta
    mostrataColTocco = false;
    e.stopPropagation();
    e.preventDefault();
  }
}, true);

// Riquadri a schermo intero (fine partita, campione, intro): su iPhone il tavolo è più largo dello schermo (la pagina
// misura ~510 punti, se ne vedono 390) e `position: fixed; inset: 0` copriva anche la parte fuori vista. Così il
// riquadro prende la parte visibile (visualViewport); dentro si usano unità cqw/cqh (container-type: size).
function sulloSchermoVisibile(el) {
  const vv = window.visualViewport;
  if (!vv) return;
  const metti = () => {
    if (!el.isConnected) return;
    Object.assign(el.style, { left: `${vv.offsetLeft}px`, top: `${vv.offsetTop}px`, width: `${vv.width}px`,
      height: `${vv.height}px`, right: "auto", bottom: "auto" });
  };
  metti();
  vv.addEventListener("resize", metti);
  vv.addEventListener("scroll", metti);
}

// Animazione da campione (2026-10-28), quando vinci la finale di un torneo: nel tavolo al posto della vittoria normale
// e nella pagina del torneo la prima volta che la apri. Trofeo che sale, «CAMPIONE!» lettera per lettera, fuochi
// d'artificio, coriandoli e raggi d'oro. Si chiude con un tocco o da sola dopo 12 s; poi `dopo()`.
// Con «meno movimento» nelle impostazioni del sistema resta solo una dissolvenza (stile.css).
const COLORI_FESTA = ["#f6d77a", "#f8f3d8", "#3f8fd9", "#d9452f", "#2f9a4a", "#c9a24a", "#ffffff"];

function festaCampione(righe, bottoni = [], dopo = null) {
  const crea = (tag, classe, testo) => {
    const e = document.createElement(tag);
    if (classe) e.className = classe;
    if (testo !== undefined) e.textContent = testo;
    return e;
  };
  const caso = (min, max) => min + Math.random() * (max - min);
  const colore = () => COLORI_FESTA[Math.floor(Math.random() * COLORI_FESTA.length)];
  document.getElementById("festa-campione")?.remove();
  const box = crea("div");
  box.id = "festa-campione";
  box.setAttribute("role", "dialog");
  box.setAttribute("aria-label", "Campione del torneo");

  const fuochi = crea("div", "fuochi");
  for (let f = 0; f < 9; f++) {
    const scoppio = crea("div", "scoppio");
    scoppio.style.left = `${caso(10, 90)}%`;
    scoppio.style.top = `${caso(8, 55)}%`;
    scoppio.style.setProperty("--ritardo", `${0.6 + f * 0.75 + caso(0, 0.4)}s`);
    const tinta = colore();
    for (let i = 0; i < 26; i++) {
      const s = crea("span");
      s.style.setProperty("--angolo", `${(360 / 26) * i}deg`);
      s.style.setProperty("--distanza", `${caso(70, 140)}px`);
      s.style.setProperty("--colore", i % 4 ? tinta : "#fff");
      scoppio.append(s);
    }
    fuochi.append(scoppio);
  }
  const coriandoli = crea("div", "particelle");
  for (let i = 0; i < 140; i++) {
    const p = crea("span", "particella");
    p.style.setProperty("--x", `${caso(0, 100)}cqw`);
    p.style.setProperty("--ritardo", `${caso(0.8, 4)}s`);
    p.style.setProperty("--durata", `${caso(3, 5.5)}s`);
    p.style.setProperty("--deriva", `${caso(-18, 18)}cqw`);
    p.style.setProperty("--giro", `${caso(-900, 900)}deg`);
    p.style.setProperty("--colore", colore());
    coriandoli.append(p);
  }
  const titolo = crea("div", "titolo-campione");
  [..."CAMPIONE!"].forEach((lettera, i) => {
    const l = crea("span", "", lettera);
    l.style.setProperty("--i", i);
    titolo.append(l);
  });
  const scritta = crea("div", "scritta");
  scritta.append(crea("div", "trofeo", "🏆"), titolo,
    ...righe.filter(Boolean).map((r, i) => {
      const d = crea("div", i ? "sotto-campione dettaglio-campione" : "sotto-campione", r);
      return d;
    }));
  if (bottoni.length) {
    const riga = crea("div", "bottoni-campione");
    bottoni.forEach(([testo, azione]) => {
      const b = crea("button", "", testo);
      b.type = "button";
      b.onclick = (e) => { e.stopPropagation(); chiudi(); azione(); };
      riga.append(b);
    });
    scritta.append(riga);
  }
  scritta.append(crea("div", "tocca-per-chiudere", "Tocca per continuare"));
  box.append(crea("div", "raggi"), fuochi, coriandoli, scritta);

  let chiusa = false;
  const timer = setTimeout(() => chiudi(), 12000);
  function chiudi() {
    if (chiusa) return;
    chiusa = true;
    clearTimeout(timer);
    box.remove();
    if (dopo) dopo();
  }
  box.onclick = chiudi;
  document.body.append(box);
  sulloSchermoVisibile(box);
  return box;
}
