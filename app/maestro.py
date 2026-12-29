"""Il Maestro del Dojo: a fine partita rivede le tue mosse e ti dice cosa hai sbagliato e cosa avresti dovuto fare.

Durante la partita `main.comando` mette nel diario (solo in memoria, `main.diario`) una voce per ogni decisione
importante dell'umano (i comandi che l'allenatore controlla: terre, magie, abilità, attacchi, blocchi, passare,
fine turno, mulligan) con la posizione di PRIMA della mossa. A fine partita il tavolo chiede `/maestro` più volte:
ogni chiamata rivede le voci che restano per circa `TEMPO_PER_GIRO` secondi con `allenatore.esamina` (lo stesso
giudizio dell'allenatore, che prova tutte le mosse senza conoscere le carte nascoste), così il server non resta
bloccato e il tavolo mostra l'avanzamento. Con l'allenatore acceso le mosse sono già state giudicate durante la
partita: la voce nasce già rivista (un consiglio ignorato è un errore, uno seguito no).

Ogni errore rimanda al kata del Dojo (`app/web/dojo.html#kata-N`) che insegna proprio quella cosa.

Ripasso subito (2026-11-21, Marco: «il dojo ci mette molto a riguardare la partita, deve essere più istantaneo»):
ogni mossa si rivede appena fatta, in processi a parte a bassa priorità (`avvia`, `ProcessPoolExecutor`), mentre
si gioca; a fine partita `rivedi` raccoglie i risultati già pronti e aspetta solo gli ultimi. Se i processi non
partono (o `OSA_MAESTRO_PARALLELO=0`, come nei test) si rivede tutto a fine partita come prima.

Nel tavolo il Maestro parla di UNA SOLA mossa (2026-11-21, Marco: «mi dice una sola mossa, la più importante»):
`recensione()["mossa"]`, l'errore più costoso (prima quelli sicuri, poi la differenza più grande nelle prove).

Più preparato (2026-11-23, Marco: «più preparato e pertinente studiando magic fandom e le partite che trova online»):
ogni errore porta con sé, se c'è, la lezione di una partita vera che parla delle stesse carte e dello stesso sbaglio
(`partite_vere.lezione_per`, «vera») e, per gli errori di ruolo, il piano contro il suo tipo di mazzo riconosciuto
dalle carte che ha mostrato («piano»)."""
from __future__ import annotations

import atexit
import os
import pickle
import sys
import time
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, BrokenExecutor, wait
try:
    from concurrent.futures import ProcessPoolExecutor
except ImportError:  # nel browser (iPad, Pyodide) non ci sono processi: si rivede tutto a fine partita
    ProcessPoolExecutor = None

from app import allenatore, partite_vere
from app.engine.stato import PAREGGIO, Partita
from app.engine.zone import Zona

TEMPO_PER_GIRO = 2.0  # secondi di ripasso per ogni chiamata del tavolo (almeno una mossa a chiamata)
GRAVE = 0.20  # differenza nelle prove oltre la quale un errore è grave
MAX_ERRORI = 5  # errori mostrati (i più costosi); gli altri solo contati
MAX_LODI = 2

# Titolo e detto di ogni kata, come in app/web/dojo.html (le sezioni hanno id «kata-N»).
KATA = {
    1: ("Chi picchia e chi si difende", "Due mazzi aggressivi: uno deve diventare la parete."),
    2: ("Metti la cera: prima l'esca", "Contro chi ha due isole stappate, lancia prima quello che puoi permetterti di perdere."),
    3: ("Togli la cera: non scoprirti", "Chi mette tutto sul tavolo, perde tutto con un solo Wrath."),
    4: ("Il mana rubato", "Il controllo non aspetta soltanto: quando prende, restituisce il doppio."),
    5: ("Rispondere costa meno", "Una carta piccola che ferma una carta grande è una vittoria."),
    6: ("Le terre da rompere", "Non rompere la terra più bella. Rompi quella che gli serve."),
    7: ("La fabbrica che osserva", "Una terra stappata può essere un muro. Guarda prima di attaccare."),
    8: ("Orb contro Orb", "Quando il suo Orb vola, il tuo deve già essere in aria."),
    9: ("Il tempo delle giocate", "Il maestro agisce alla fine del giorno dell'altro."),
    10: ("La sideboard guarda avanti", "Non prepararti all'avversario di ieri. Preparati a quello di domani."),
    11: ("Chi inizia e chi pesca", "Chi parte secondo ha una carta in più: usala per rispondere."),
    12: ("Il grimorio è una risorsa", "Se sai cosa c'è in cima e non ti serve, toglilo."),
    13: ("Due per uno", "Un solo colpo, due avversari a terra."),
    14: ("Il ritmo", "Chi gioca due magie mentre l'altro ne gioca una, detta il ritmo."),
    15: ("Il mulino dei sogni", "Chi vede la carta prima che venga pescata decide il destino."),
    16: ("La mossa disperata", "Quando il nemico ti schiaccia, scava fino a trovare la spada."),
    17: ("Sacrifica la tua terra", "Per far cadere il nemico, a volte devi prima inginocchiarti tu."),
    18: ("Para, poi colpisci", "Lo scudo che para il colpo può anche spezzare la spada."),
    19: ("Cambia la mira", "Quando il nemico cambia, cambia anche il tuo colpo."),
    20: ("La minaccia vera", "Le risposte sono poche: tienile per la carta che da sola ti batte, e quando arriva non aspettare."),
    21: ("La fabbrica è un artefatto", "Quando la terra si alza e cammina, è il momento di colpirla."),
    22: ("Conta i danni", "Non correre contro una lama più veloce."),
    23: ("La mano che parte", "Se stai pensando al mulligan, fallo."),
    24: ("Ogni carta costa una carta", "Un grande colpo che prende una carta sola è un colpo sprecato."),
    25: ("La terra giusta", "La prima terra che giochi è quella che puoi permetterti di perdere."),
}

# Gli errori di ruolo (chi picchia, quanto scoprirsi, il ritmo): lì serve il piano contro il suo tipo di mazzo
KATA_DEL_PIANO = {1, 2, 3, 14, 22}

RIMOZIONI = {"Swords to Plowshares", "Terror", "Control Magic", "Royal Assassin", "Paralyze", "Disenchant",
             "Shatter", "Divine Offering", "Crumble", "Psionic Blast", "Fireball", "Disintegrate", "Drain Life"}
SPACCATERRE = {"Strip Mine", "Sinkhole", "Stone Rain", "Ice Storm", "Demonic Hordes", "Desert Twister"}


# ------------------------------------------------------------------------------------------------ il diario

def voce_da_rivedere(numero: int, testo: str, partita: Partita, viste: Counter) -> dict:
    """La posizione di prima della mossa, da rivedere a fine partita."""
    return {"partita": numero, "testo": testo.strip(), "turno": partita.turno, "eventi": len(partita.registro.eventi),
            "stato": pickle.dumps(partita), "viste": Counter(viste), "esito": None, "dettagli": None}


def voce_gia_rivista(numero: int, testo: str, partita: Partita, giudizio: dict | None) -> dict:
    """Una mossa già giudicata dall'allenatore durante la partita (allenamento acceso)."""
    esito = giudizio["tipo"] if giudizio else "ok"
    return {"partita": numero, "testo": testo.strip(), "turno": partita.turno, "eventi": len(partita.registro.eventi),
            "stato": None, "viste": None, "esito": esito, "dettagli": giudizio}


def giudizio(verdetto: allenatore.Verdetto | None, partita: Partita, umano: str) -> dict | None:
    """Dal verdetto dell'allenatore a quello che il Maestro dirà: un errore (con il kata), una lode o niente."""
    if verdetto is None:
        return None
    if verdetto.ferma:
        n = kata(partita, umano, verdetto.mossa_tua, verdetto.mossa_mia, verdetto.perche)
        differenza = verdetto.differenza or 0.0
        vera = partite_vere.lezione_per(partita, umano, verdetto.mossa_tua, verdetto.mossa_mia, n)
        piano = partite_vere.archetipo_di(partita, umano) if n in KATA_DEL_PIANO else None
        esito = {"vera": vera, "piano": piano,"tipo": "errore", "turno": partita.turno, "tua": verdetto.tua, "consiglio": verdetto.consiglio,
                "perche": [r for r in verdetto.perche if not r.startswith("Questa è una giocata da campione")][:3], "differenza": round(differenza, 3),
                "grave": bool(verdetto.certo) or differenza >= GRAVE, "sicuro": bool(verdetto.certo),
                "kata": n, "titolo_kata": KATA[n][0], "detto": KATA[n][1]}
        from app import memoria  # il Dojo mostra gli errori che ripeti di più
        memoria.registra_errore(esito)
        return esito
    if verdetto.lode:
        return {"tipo": "lode", "turno": partita.turno, "tua": verdetto.tua, "lode": verdetto.lode}
    return None


# ------------------------------------------------------------------------------------- il ripasso in parallelo

_esecutore: ProcessPoolExecutor | None = None
_parallelo = ProcessPoolExecutor is not None and os.environ.get("OSA_MAESTRO_PARALLELO", "1") != "0"


def _abbassa_priorita() -> None:
    """Nei processi del ripasso: priorità bassa, così l'avversaria che pensa e il tavolo non rallentano."""
    try:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # sotto il normale
        else:
            os.nice(10)
    except Exception:  # noqa: BLE001  solo una cortesia
        pass


def _chiudi_esecutore() -> None:
    if _esecutore is not None:
        _esecutore.shutdown(wait=False, cancel_futures=True)


def _processi() -> ProcessPoolExecutor:
    global _esecutore
    if _esecutore is None:
        quanti = max(2, min(8, (os.cpu_count() or 2) // 2))  # almeno 2: anche sui PC piccoli si tiene il passo
        _esecutore = ProcessPoolExecutor(max_workers=quanti, initializer=_abbassa_priorita)
        atexit.register(_chiudi_esecutore)
    return _esecutore


def _rivedi_posizione(stato: bytes, testo: str, viste: Counter, umano: str, ai: str) -> dict | None:
    """In un processo a parte: il giudizio di una mossa (lo stesso dell'allenatore)."""
    p = pickle.loads(stato)
    return giudizio(allenatore.esamina(p, umano, ai, testo, viste), p, umano)


def avvia(voce: dict, umano: str, ai: str) -> None:
    """Comincia subito a rivedere la mossa appena fatta, mentre si gioca."""
    global _parallelo
    if not _parallelo or voce["esito"] is not None:
        return
    try:
        voce["futuro"] = _processi().submit(_rivedi_posizione, voce["stato"], voce["testo"], voce["viste"], umano, ai)
    except Exception:  # noqa: BLE001  niente processi: si rivedrà a fine partita, qui
        _parallelo = False
        voce["futuro"] = None


def dimentica(voce: dict) -> None:
    """Una mossa annullata: il suo ripasso non serve più."""
    futuro = voce.get("futuro")
    if futuro is not None:
        futuro.cancel()


def _chiudi(voce: dict, g: dict | None) -> None:
    voce["esito"], voce["dettagli"] = (g["tipo"] if g else "ok"), g
    voce["stato"] = voce["viste"] = voce["futuro"] = None  # la posizione non serve più: libera la memoria


def _raccogli(voce: dict) -> bool:
    """Il risultato di un ripasso in parallelo finito. False se i processi si sono rotti: la voce si rivede qui."""
    global _esecutore, _parallelo
    try:
        g = voce["futuro"].result()
    except BrokenExecutor:
        _esecutore, _parallelo, voce["futuro"] = None, False, None
        return False
    except Exception:  # noqa: BLE001  una posizione che non si riesce a rivedere non ferma il ripasso
        g = None
    _chiudi(voce, g)
    return True


def rivedi(voci: list[dict], umano: str, ai: str, tempo: float = TEMPO_PER_GIRO) -> int:
    """Rivede le voci ancora da fare per circa `tempo` secondi. Restituisce quante ne ha chiuse. Quelle già rivedute
    in parallelo si raccolgono subito; per le altre in corso si aspetta al massimo `tempo`; quelle senza processo
    si rivedono qui (almeno una a chiamata)."""
    inizio, fatte = time.monotonic(), 0
    in_corso = [v for v in voci if v["esito"] is None and v.get("futuro") is not None]
    while in_corso:
        pronte = [v for v in in_corso if v["futuro"].done()]
        for v in pronte:
            fatte += _raccogli(v)
        in_corso = [v for v in in_corso if v["esito"] is None and v.get("futuro") is not None]
        resta = tempo - (time.monotonic() - inizio)
        if not in_corso or resta <= 0:
            break
        wait([v["futuro"] for v in in_corso], timeout=resta, return_when=FIRST_COMPLETED)
    for voce in voci:
        if voce["esito"] is not None or voce.get("futuro") is not None:
            continue
        if fatte and time.monotonic() - inizio >= tempo:
            break
        try:
            p = pickle.loads(voce["stato"])
            g = giudizio(allenatore.esamina(p, umano, ai, voce["testo"], voce["viste"]), p, umano)
        except Exception:  # noqa: BLE001  una posizione che non si riesce a rivedere non ferma il ripasso
            g = None
        _chiudi(voce, g)
        fatte += 1
    return fatte


# ------------------------------------------------------------------------------------------- quale kata

def _nomi(*mosse) -> set[str]:
    nomi = set()
    for m in mosse:
        if m is None:
            continue
        if m.carta is not None:
            nomi.add(m.carta.nome)
        if m.sacrificio is not None:
            nomi.add(m.sacrificio.nome)
        nomi.update(c.nome for c in m.carte)
        nomi.update(b.nome for b, _ in m.blocchi)
    return nomi


def _animata(p: Partita, rif: str) -> bool:
    """Il bersaglio è una terra animata (Mishra's Factory)?"""
    if not rif.startswith("carta:") or not (trovato := p.trova_in_campo(rif[6:])):
        return False
    c = trovato[1]
    return c.is_terra and c.is_creatura


def _rimozione(m) -> bool:
    if m is None or m.tipo != "lancia" or m.carta is None:
        return False
    return (m.carta.nome in RIMOZIONI or m.carta.nome in allenatore.BRUCIATURE
            or "destroy target" in m.carta.testo.lower())


def _su_di_lei(p: Partita, umano: str, m) -> bool:
    lei = p.avversario_di(umano)
    return bool(m and m.bersagli) and any(
        r.startswith("carta:") and (t := p.trova_in_campo(r[6:])) and t[0].nome == lei.nome for r in m.bersagli)


def kata(p: Partita, umano: str, tua, mia, perche: list[str]) -> int:
    """Il kata del Dojo che insegna a non ripetere l'errore (`tua` = la mossa fatta, `mia` = quella giusta).
    Rifatto il 2026-11-22 (Marco: «i consigli non sono pertinenti»): prima quasi tutto finiva in «Il ritmo» o in
    «Chi picchia e chi si difende»; ora ogni famiglia di errori ha la sua lezione (kata 20-25, dalle fonti del Dojo)."""
    nomi = _nomi(tua, mia)
    testo = " ".join(perche).lower()
    in_campo = {c.nome for g in p.giocatori for c in g[Zona.CAMPO]}
    tipo_tua = tua.tipo if tua else ""
    tipo_mia = mia.tipo if mia else ""
    if tipo_tua in ("tengo", "mulligan", "infondo"):
        return 23
    if testo.startswith("occhio al bersaglio"):
        return 20  # una rimozione sulla tua carta: la mira va sulla minaccia vera
    if mia is not None and any(_animata(p, r) for r in mia.bersagli):
        return 21  # la Factory animata: era il momento di colpirla
    if "Chaos Orb" in nomi:
        return 8
    if "Scavenger Folk" in nomi:
        return 18
    if "Millstone" in nomi:
        return 15 if "Field of Dreams" in in_campo else 12
    if "Strip Mine" in nomi and "Balance" in {c.nome for c in p.giocatore(umano)[Zona.MANO]}:
        return 17
    if _nomi(mia) & SPACCATERRE:
        return 6  # la terra giusta da rompere (o era il momento di romperla)
    if "Mana Drain" in nomi:
        return 4
    if tipo_tua == "terra" and tipo_mia == "terra":
        return 25  # la terra sbagliata: quale giocare prima
    if tipo_tua == "attacca" and tua.carte:
        lei = p.avversario_di(umano)
        if any(c.nome == "Mishra's Factory" and not c.tappata for c in lei[Zona.CAMPO]):
            return 7
        if "contrattacco" in testo or "tieni a casa" in testo:
            return 22
        return 1
    if tipo_tua in ("blocca", "nonblocco") or tipo_mia == "blocca":
        return 22 if any(x in testo for x in ("muori", "sacrifichi", "perdi senza", "vite")) else 1
    if tipo_mia == "attacca" and mia.carte:
        return 22 if "letale" in testo else 1
    if tipo_tua == "lancia" and tua.carta is not None:
        passiva = mia is None or mia.passiva
        if _rimozione(tua) and _su_di_lei(p, umano, tua) and passiva:
            return 20  # risposta sprecata su una carta che non conta
        if (tua.carta.nome in allenatore.SPAZZATUTTO or tua.carta.nome == "Mind Twist") and passiva:
            return 24
        if "wrath" in testo or "balance" in testo or "spazz" in testo or "scoprirti" in testo:
            return 3
        if "contromagi" in testo or "counterspell" in testo:
            return 2
        tipo_carta = tua.carta.tipo.lower()
        if "instant" in tipo_carta and p.giocatore_attivo.nome == umano and passiva:
            return 9
        if passiva:
            return 5
    if _rimozione(mia) and _su_di_lei(p, umano, mia):
        return 20  # c'era una minaccia da togliere e non l'hai tolta
    if tipo_tua == "attiva" and mia is not None and mia.passiva and p.giocatore_attivo.nome == umano:
        return 9
    return 14  # terre e magie lasciate in mano, mana sprecato: il ritmo


# ------------------------------------------------------------------------------------------- il resoconto

def _detto_finale(errori: int, gravi: int, risultato: str) -> str:
    if errori == 0:
        if risultato == "vinta":
            return "Nessuna mossa sbagliata e la vittoria. Domani di nuovo: la cera si mette ogni giorno."
        if risultato == "persa":
            return ("Hai giocato come avrei giocato io, e hai perso lo stesso. Succede anche ai maestri: "
                    "le carte non sempre ascoltano. Non cambiare niente.")
        return "Nessuna mossa sbagliata. Così si gioca."
    quante = "un errore" if errori == 1 else f"{errori} errori"
    if risultato == "vinta":
        if gravi:
            return (f"Hai vinto, ma ho visto {quante}. Contro un avversario più forte li avresti pagati: "
                    "guardali con calma.")
        return f"Hai vinto. Solo {quante} {'piccolo' if errori == 1 else 'piccoli'} da limare: la strada è quella giusta."
    if risultato == "persa":
        if gravi:
            return (f"Ho visto {quante}. Non è sfortuna: qui sotto c'è dove la partita è girata. "
                    "Rileggi il kata e riprova.")
        return (f"Ho visto {quante}, ma {'piccolo' if errori == 1 else 'piccoli'}. Hai perso più per le carte che per come hai giocato: "
                "continua così.")
    return f"Ho visto {quante}. Guarda qui sotto cosa avresti dovuto fare."


def recensione(voci: list[dict], numero: int, vincitore: str | None, umano: str) -> dict:
    """Quello che il Maestro dice della partita `numero` (anche a metà del ripasso: `finito` dice se ha finito)."""
    fatte = [v for v in voci if v["esito"] is not None]
    errori = [v["dettagli"] for v in fatte if v["esito"] == "errore"]
    lodi = [v["dettagli"] for v in fatte if v["esito"] == "lode"]
    errori.sort(key=lambda e: (not e["sicuro"], -e["differenza"]))
    gravi = sum(1 for e in errori if e["grave"])
    finito = len(fatte) == len(voci)
    if vincitore is None:
        risultato = "in corso"
    elif vincitore == umano:
        risultato = "vinta"
    elif vincitore == PAREGGIO:
        risultato = "pari"
    else:
        risultato = "persa"
    lezione = None
    if errori:
        conta = Counter(e["kata"] for e in errori)
        n = max(conta, key=lambda k: (conta[k], -min(i for i, e in enumerate(errori) if e["kata"] == k)))
        lezione = {"kata": n, "titolo": KATA[n][0], "detto": KATA[n][1]}
    return {
        "numero": numero, "risultato": risultato, "fatte": len(fatte), "totale": len(voci), "finito": finito,
        "parziale": not voci or voci[0]["turno"] > 2,  # il diario non ha visto l'inizio (gioco riaperto)
        "errori": sorted(errori[:MAX_ERRORI], key=lambda e: e["turno"]), "altri_errori": max(0, len(errori) - MAX_ERRORI),
        "quanti_errori": len(errori), "gravi": gravi, "lodi": lodi[:MAX_LODI],
        "detto": _detto_finale(len(errori), gravi, risultato) if finito else "",
        "lezione": lezione,
        "mossa": errori[0] if finito and errori else None,  # la più importante: l'unica che il Maestro racconta
    }
