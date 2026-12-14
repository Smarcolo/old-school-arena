// Intro all'apertura (2026-10-28): un Juzam Djinn sale dal fumo in una notte d'Arabia e fa dondolare i cinque Mox
// appesi alle catenelle che tiene in mano. Disegno SVG fatto a mano (niente immagini da scaricare), animazioni SMIL
// (vanno anche su Safari). Una volta per sessione del browser, non quando si apre un incontro dal torneo
// (index.html?incontro=...). Un tocco la salta; da sola sparisce dopo 7 s. Con «meno movimento» resta ferma 2 s.
(() => {
  let giaVista = false;
  try {
    giaVista = sessionStorage.getItem("intro-vista") === "1";
    sessionStorage.setItem("intro-vista", "1");
  } catch { /* senza memoria del browser la si mostra */ }
  if (giaVista || new URLSearchParams(location.search).has("incontro")) return;

  const MOX = {  // colore della gemma: chiaro, medio, scuro
    pearl: ["#ffffff", "#eee6d2", "#a89c80"],
    sapphire: ["#bfe0ff", "#2f74d8", "#0d2a66"],
    jet: ["#8a8a8a", "#2b2b2b", "#050505"],
    ruby: ["#ffb3b3", "#d01a2e", "#5c0610"],
    emerald: ["#b8f5c8", "#1f9e4d", "#08401c"],
  };
  const gradienti = Object.entries(MOX).map(([nome, [chiaro, medio, scuro]]) => `
    <radialGradient id="gemma-${nome}" cx="35%" cy="30%" r="75%">
      <stop offset="0" stop-color="${chiaro}"/><stop offset=".45" stop-color="${medio}"/><stop offset="1" stop-color="${scuro}"/>
    </radialGradient>`).join("");

  // Un Mox appeso a una catenella lunga `lunghezza`: oscilla attorno alla mano (0,0) come un pendolo
  function pendolo(nome, lunghezza, ampiezza, durata) {
    const punte = Array.from({ length: 8 }, (_, i) => {
      const a = (i * Math.PI) / 4;
      return `<circle cx="${(21 * Math.cos(a)).toFixed(1)}" cy="${(21 * Math.sin(a)).toFixed(1)}" r="3.6" fill="url(#oro)" stroke="#5a3d08" stroke-width=".8"/>`;
    }).join("");
    return `
    <g>
      <animateTransform attributeName="transform" type="rotate" calcMode="spline" repeatCount="indefinite"
        values="${ampiezza};${-ampiezza};${ampiezza}" keyTimes="0;.5;1" keySplines=".45 0 .55 1;.45 0 .55 1" dur="${durata}s"/>
      <line x1="0" y1="0" x2="0" y2="${lunghezza - 20}" stroke="#e6bf5a" stroke-width="3" stroke-dasharray="5 3" stroke-linecap="round"/>
      <g transform="translate(0 ${lunghezza})">
        <circle r="22" fill="#0007" transform="translate(3 4)"/>
        ${punte}
        <circle r="19" fill="url(#oro)" stroke="#5a3d08" stroke-width="1.2"/>
        <circle r="13" fill="url(#gemma-${nome})" stroke="#3a2705" stroke-width="1"/>
        <ellipse cx="-4.5" cy="-5" rx="4.5" ry="2.6" fill="#fff" opacity=".75" transform="rotate(-30 -4.5 -5)"/>
        <path d="M9 -13 l1.6 4 4 1.6 -4 1.6 -1.6 4 -1.6 -4 -4 -1.6 4 -1.6z" fill="#fff">
          <animate attributeName="opacity" values="0;1;0" dur="${(durata * 0.8).toFixed(2)}s" repeatCount="indefinite"/>
        </path>
      </g>
    </g>`;
  }

  // Braccio dalla spalla al pugno, con bracciale d'oro e i Mox appesi al pugno; oscilla appena attorno alla spalla
  function braccio(spalla, gomito, mano, ampiezza, pendoli) {
    const [sx, sy] = spalla, [gx, gy] = gomito, [mx, my] = mano;
    const bx = gx + (mx - gx) * 0.55, by = gy + (my - gy) * 0.55;
    return `
    <g>
      <animateTransform attributeName="transform" type="rotate" calcMode="spline" repeatCount="indefinite"
        values="${ampiezza} ${sx} ${sy};${-ampiezza} ${sx} ${sy};${ampiezza} ${sx} ${sy}" keyTimes="0;.5;1"
        keySplines=".45 0 .55 1;.45 0 .55 1" dur="2.6s"/>
      <path d="M${sx} ${sy} L${gx} ${gy}" stroke="#3c0c0c" stroke-width="46" stroke-linecap="round"/>
      <path d="M${gx} ${gy} L${mx} ${my}" stroke="#3c0c0c" stroke-width="36" stroke-linecap="round"/>
      <path d="M${sx} ${sy - 8} L${gx} ${gy - 8}" stroke="#6e1d1d" stroke-width="12" stroke-linecap="round" opacity=".7"/>
      <path d="M${gx + (mx - gx) * 0.35} ${gy + (my - gy) * 0.35} L${bx} ${by}" stroke="url(#oro-lineare)" stroke-width="40" stroke-linecap="butt"/>
      <circle cx="${mx}" cy="${my}" r="23" fill="url(#pelle)" stroke="#1a0404" stroke-width="2"/>
      <path d="M${mx - 14} ${my + 10} q14 12 28 0" stroke="#1a0404" stroke-width="3" fill="none"/>
      <g transform="translate(${mx} ${my + 16})">${pendoli}</g>
    </g>`;
  }

  const svg = `
  <svg viewBox="0 0 800 660" role="img" aria-label="Juzam Djinn che fa dondolare i cinque Mox">
    <defs>
      <radialGradient id="pelle" cx="45%" cy="35%" r="70%">
        <stop offset="0" stop-color="#8a2a22"/><stop offset=".55" stop-color="#4a0f0f"/><stop offset="1" stop-color="#160303"/>
      </radialGradient>
      <linearGradient id="fumo" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#4a0f0f"/><stop offset=".6" stop-color="#5b2a6e" stop-opacity=".7"/>
        <stop offset="1" stop-color="#5b2a6e" stop-opacity="0"/>
      </linearGradient>
      <radialGradient id="oro" cx="35%" cy="30%" r="80%">
        <stop offset="0" stop-color="#fff3b0"/><stop offset=".45" stop-color="#d9a93c"/><stop offset="1" stop-color="#6b4a0c"/>
      </radialGradient>
      <linearGradient id="oro-lineare" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#fff0a8"/><stop offset=".5" stop-color="#d4a233"/><stop offset="1" stop-color="#7a560f"/>
      </linearGradient>
      <filter id="bagliore" x="-100%" y="-100%" width="300%" height="300%">
        <feGaussianBlur stdDeviation="4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
      </filter>
      <filter id="nebbia"><feGaussianBlur stdDeviation="6"/></filter>
      ${gradienti}
    </defs>

    <!-- coda di fumo -->
    <g filter="url(#nebbia)" opacity=".9">
      <path fill="url(#fumo)" d="M345 385 C300 450 480 470 425 535 C385 585 470 615 445 660 L380 660 C405 610 330 585 362 535
        C405 480 315 455 455 385 Z">
        <animateTransform attributeName="transform" type="skewX" values="-4;4;-4" dur="3.2s" repeatCount="indefinite"/>
      </path>
    </g>
    <g fill="none" stroke="#7d4a8f" stroke-width="5" stroke-linecap="round" opacity=".55">
      <path d="M370 470 q-40 25 -10 50 q30 25 -5 50"><animate attributeName="opacity" values=".1;.6;.1" dur="2.4s" repeatCount="indefinite"/></path>
      <path d="M430 450 q40 30 5 60 q-30 25 10 55"><animate attributeName="opacity" values=".6;.1;.6" dur="2.8s" repeatCount="indefinite"/></path>
    </g>

    <!-- busto -->
    <path fill="url(#pelle)" stroke="#1a0404" stroke-width="2"
      d="M335 388 C312 330 282 265 268 222 C300 190 352 180 400 180 C448 180 500 190 532 222 C518 265 488 330 465 388 Z"/>
    <path d="M330 250 q35 30 70 8 q35 22 70 -8" stroke="#1f0505" stroke-width="3" fill="none" opacity=".8"/>
    <path d="M400 262 v95 M372 300 h56 M376 330 h48" stroke="#1f0505" stroke-width="2.5" fill="none" opacity=".55"/>
    <rect x="330" y="372" width="140" height="18" rx="6" fill="url(#oro-lineare)" stroke="#5a3d08"/>
    <circle cx="400" cy="381" r="7" fill="url(#gemma-ruby)" stroke="#5a3d08"/>

    <!-- testa -->
    <rect x="384" y="160" width="32" height="32" fill="#3c0c0c"/>
    <path d="M378 95 C366 70 350 60 336 52 C356 72 364 88 378 100 Z" fill="#2a2018" stroke="#0a0705"/>
    <path d="M422 95 C434 70 450 60 464 52 C444 72 436 88 422 100 Z" fill="#2a2018" stroke="#0a0705"/>
    <path d="M364 122 L330 98 L367 140 Z M436 122 L470 98 L433 140 Z" fill="#4a0f0f" stroke="#1a0404"/>
    <circle cx="334" cy="106" r="5" fill="none" stroke="#e6bf5a" stroke-width="2.5"/>
    <circle cx="466" cy="106" r="5" fill="none" stroke="#e6bf5a" stroke-width="2.5"/>
    <path fill="url(#pelle)" stroke="#1a0404" stroke-width="2"
      d="M361 122 C360 84 440 84 439 122 C441 152 426 178 400 185 C374 178 359 152 361 122 Z"/>
    <path d="M370 113 l22 8 M430 113 l-22 8" stroke="#120202" stroke-width="5" stroke-linecap="round"/>
    <g filter="url(#bagliore)" fill="#ffd23a">
      <ellipse cx="384" cy="126" rx="8" ry="3.6" transform="rotate(14 384 126)"/>
      <ellipse cx="416" cy="126" rx="8" ry="3.6" transform="rotate(-14 416 126)"/>
      <animate attributeName="opacity" values="1;.55;1" dur="1.8s" repeatCount="indefinite"/>
    </g>
    <path d="M381 155 Q400 168 419 155" stroke="#120202" stroke-width="3" fill="#2a0505"/>
    <path d="M387 158 l3 7 3 -6 M413 158 l-3 7 -3 -6" fill="#f4ecd8"/>
    <path d="M374 186 q26 14 52 0" stroke="url(#oro-lineare)" stroke-width="7" fill="none" stroke-linecap="round"/>

    <!-- braccia con i Mox: sinistra Pearl e Sapphire, destra Jet, Ruby ed Emerald -->
    ${braccio([290, 225], [222, 292], [178, 352], 3, pendolo("pearl", 112, 17, 2.2) + pendolo("sapphire", 158, -14, 2.6))}
    ${braccio([510, 225], [578, 292], [622, 352], -3,
      pendolo("jet", 96, -18, 2.05) + pendolo("ruby", 140, 15, 2.45) + pendolo("emerald", 184, -12, 2.8))}
  </svg>`;

  const intro = document.createElement("div");
  intro.id = "intro";
  intro.setAttribute("role", "dialog");
  intro.setAttribute("aria-label", "Benvenuto in Old School Arena");
  const stelle = Array.from({ length: 70 }, () => {
    const s = `left:${(Math.random() * 100).toFixed(1)}%;top:${(Math.random() * 62).toFixed(1)}%;`
      + `animation-delay:${(Math.random() * 3).toFixed(2)}s;--lato:${(1 + Math.random() * 2).toFixed(1)}px`;
    return `<span class="stella" style="${s}"></span>`;
  }).join("");
  intro.innerHTML = `
    <div class="cielo">${stelle}<span class="luna"></span></div>
    <div class="dune"></div>
    <div class="djinn">${svg}</div>
    <div class="titolo-intro">
      <div class="nome-intro">Old School Arena</div>
      <div class="sotto-intro">93/94 · regole Swedish</div>
      <div class="tocca-intro">Tocca per entrare</div>
    </div>`;
  document.body.append(intro);
  sulloSchermoVisibile(intro);  // comune.js

  const fermo = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (fermo) intro.querySelector("svg").pauseAnimations();
  let chiusa = false;
  const timer = setTimeout(chiudi, fermo ? 2000 : 7000);
  function chiudi() {
    if (chiusa) return;
    chiusa = true;
    clearTimeout(timer);
    intro.classList.add("esce");
    setTimeout(() => intro.remove(), 700);
  }
  intro.addEventListener("click", chiudi);
  document.addEventListener("keydown", chiudi, { once: true });
})();
