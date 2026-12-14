const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...figli) => {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...figli);
  return e;
};
let torneo = null;

async function api(percorso, opzioni = {}) {
  const r = await fetch(percorso, { headers: { "Content-Type": "application/json" }, ...opzioni });
  const testo = await r.text();
  let dati = null;
  try { dati = testo ? JSON.parse(testo) : null; } catch { /* risposta non JSON, es. errore 500 in testo */ }
  if (!r.ok) throw new Error((dati && dati.detail) || testo || r.statusText);
  return dati;
}

function avvisa(testo) {
  $("messaggio").textContent = testo;
}

function disegna() {
  const t = $("tabellone");
  t.hidden = false;
  $("info").textContent = `${torneo.nome} · ${torneo.fase}`;
  const turni = torneo.turni.map((turno) => el("div", { className: "turno" },
    el("h3", { textContent: turno.fase }),
    ...turno.sfide.map((s) => el("div", { className: "sfida" + (s.con_umano ? " tua" : "") },
      ...[[s.a, s.posti[0]], [s.b, s.posti[1]]].map(([nome]) => el("div", {
        className: "concorrente" + (s.vincitore === nome ? " vince" : s.vincitore ? " perde" : ""), textContent: nome })),
      el("div", { className: "punteggio", textContent: s.punteggio || (s.con_umano ? "da giocare" : "") })))));
  const azioni = [];
  if (torneo.da_giocare) azioni.push(el("button", { type: "button", textContent: "Gioca il tuo incontro", onclick: gioca }));
  if (torneo.campione) azioni.push(el("p", { className: "campione", textContent: torneo.campione_umano
    ? `🏆 Sei tu il campione: ${torneo.campione}` : `Vince il torneo: ${torneo.campione}` }));
  t.replaceChildren(el("h2", { textContent: torneo.nome }), el("div", { className: "turni" }, ...turni), ...azioni);
}

// La prima volta che si apre il torneo vinto (se il tavolo non l'ha già mostrata): animazione da campione
function festaSeCampione() {
  if (!torneo.campione_umano) return;
  const chiave = `festa-${torneo.id}`;
  try {
    if (localStorage.getItem(chiave)) return;
    localStorage.setItem(chiave, "1");
  } catch { /* senza memoria del browser la si mostra ogni volta */ }
  const finale = torneo.turni[torneo.turni.length - 1].sfide[0];
  festaCampione([`Hai vinto «${torneo.nome}»`, `Finale ${finale.punteggio}: ${finale.a} contro ${finale.b}`]);
}

async function gioca() {
  try {
    const inc = await api(`/api/tornei/${torneo.id}/gioca`, { method: "POST" });
    location.href = `index.html?incontro=${inc.id}`;
  } catch (e) {
    avvisa("Errore: " + e.message);
  }
}

$("crea").onclick = async () => {
  $("crea").disabled = true;
  avvisa("Sorteggio la top 8 e simulo i quarti che non giochi tu…");
  try {
    torneo = await api("/api/tornei", { method: "POST", body: JSON.stringify({ mazzo: $("mio-mazzo").value }) });
    history.replaceState(null, "", `torneo.html?id=${torneo.id}`);
    avvisa(torneo.avvisi && torneo.avvisi.length ? "Attenzione: " + torneo.avvisi.join("; ") : "Top 8 pronta.");
    disegna();
  } catch (e) {
    avvisa("Errore: " + e.message);
  } finally {
    $("crea").disabled = false;
  }
};

(async () => {
  const mazzi = await api("/api/mazzi");
  $("mio-mazzo").replaceChildren(...mazzi.filter((m) => m.origine !== "tcdecks")
    .map((m) => el("option", { value: m.nome, textContent: `${m.nome} (${m.totale})` })));
  const id = new URLSearchParams(location.search).get("id");
  if (id) {
    try {
      torneo = await api(`/api/tornei/${id}`);
      disegna();
      festaSeCampione();
    } catch (e) {
      avvisa("Torneo non trovato (forse è stato eliminato): creane uno nuovo.");
    }
  }
})();

// Sincronia con l'altro dispositivo (vedi app.js): il tabellone si aggiorna da solo e, se di là si gioca un incontro,
// qui si apre il tavolo con quello stesso incontro.
let giroVisto = null;
async function controllaSincronia() {
  if (document.hidden) return;
  let s;
  try {
    s = await api("/api/sincronia");
  } catch {
    return;
  }
  const primaVolta = giroVisto === null;
  if (s.giro === giroVisto) return;
  giroVisto = s.giro;
  if (primaVolta) return;
  if (s.tipo === "incontro") {
    location.href = `index.html?incontro=${s.id}`;
  } else if (s.tipo === "torneo" && (!torneo || s.id !== torneo.id)) {
    location.href = `torneo.html?id=${s.id}`;
  } else if (s.tipo === "torneo" && torneo) {
    try {
      torneo = await api(`/api/tornei/${torneo.id}`);
      disegna();
    } catch { /* eliminato */ }
  }
}
(function giroDiSincronia() {
  controllaSincronia().finally(() => setTimeout(giroDiSincronia, 1500));
})();
document.addEventListener("visibilitychange", () => { if (!document.hidden) controllaSincronia(); });
