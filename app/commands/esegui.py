"""Esegue un Comando sulla partita e ritorna un messaggio in italiano per l'interfaccia."""
from app.commands.parser import Comando, analizza
import re

from app.engine import azioni, combattimento, mana, mulligan
from app.engine.abilita import analizza_abilita
from app.engine.stato import Partita
from app.engine.validazione import AzioneIllegale, costo_abilita, costo_di_lancio, fonti_di_mana, max_bersagli
from app.engine.zone import Zona

COLORI_PAROLE = {"bianco": "W", "blu": "U", "nero": "B", "rosso": "R", "verde": "G", "incolore": "C"}
GIOCATORI_IO = {"me", "io", "me stesso", "tu"}
GIOCATORI_AVVERSARIO = {"avversaria", "avversario", "lei", "faccia", "lui"}


def trova_bersaglio(partita: Partita, giocatore: str, testo: str, esclusi: tuple[str, ...] = ()) -> str | None:
    """Da testo libero a riferimento: nome di un giocatore, «me»/«avversaria», nome o id di una creatura
    in campo (con più omonime preferisce quelle dell'avversario). `esclusi`: riferimenti già scelti (più bersagli)."""
    t = testo.strip().lower()
    if t in GIOCATORI_IO:
        return f"giocatore:{giocatore}"
    if t in GIOCATORI_AVVERSARIO:
        return f"giocatore:{partita.avversario_di(giocatore).nome}"
    for g in partita.giocatori:
        if g.nome.lower() == t:
            return f"giocatore:{g.nome}"
    ordine = [partita.avversario_di(giocatore), partita.giocatore(giocatore)]
    for g in ordine:
        for c in g[Zona.CAMPO]:
            if (c.id == t or c.nome.lower() == t) and f"carta:{c.id}" not in esclusi:
                return f"carta:{c.id}"
    # magie in pila (prima quelle dell'avversario, dalla cima), poi il tuo cimitero (Regrowth)
    for o in sorted(reversed(partita.pila), key=lambda o: o.controllore == giocatore):
        if o.id == t or o.carta.nome.lower() == t:
            return f"pila:{o.id}"
    for g in (partita.giocatore(giocatore), partita.avversario_di(giocatore)):  # Animate Dead: anche il suo cimitero
        for c in g[Zona.CIMITERO]:
            if c.id == t or c.nome.lower() == t:
                return f"cimitero:{c.id}"
    return None


AIUTO = ("Comandi: gioca <carta> (terre e magie), gioca <carta> [x=N] su <bersaglio>, scelgo <carta>, tappa <carta> [per <colore>], "
         "attiva <carta> [su <bersaglio>], passa, fine turno, "
         "tengo / mulligan / in fondo <carte>, concedo, danni [n] su <creatura> (banding), attacca con <carte>|tutto (con «+» in banda), non attacco, paga / non pago, blocca <attaccante> con <bloccante>; ..., nessun blocco, "
         "mano, mana, stato, pesca [n], vita <+/-n>, giudice <domanda>")
TUTTO = {"", "tutto", "tutte", "tutti", "con tutto", "con tutte"}


def _scegli(candidate, testo: str, gia_usate: set[str]):
    """Prima carta tra le candidate con quel nome o id, non ancora usata."""
    t = testo.strip().lower()
    return next((c for c in candidate if c.id not in gia_usate and (c.id == t or c.nome.lower() == t)), None)


def _dividi_danni(partita: Partita, giocatore: str, argomento: str) -> str:
    """«danni su orso» (tutti) oppure «danni 2 su orso, 1 su gigante»."""
    scelta = partita.scelta
    if scelta is None or scelta.tipo != "danni":
        return "Ora non c'è da dividere danni."
    candidate = scelta.dati["candidate"]
    ripartizione: dict[str, int] = {}
    for parte in re.split(r",|\s+e\s+", argomento):
        if not parte.strip():
            continue
        m = re.match(r"^\s*(?:(\d+)\s+)?su\s+(.+?)\s*$", parte)
        if not m:
            return "Scrivi «danni su <creatura>» oppure «danni 2 su <creatura>, 1 su <altra>»."
        nome = m.group(2).lower()
        id_ = next((i for i, n in candidate.items() if i == nome or n.lower() == nome and i not in ripartizione), None)
        if id_ is None:
            return f"«{m.group(2)}» non è tra le creature coinvolte ({', '.join(candidate.values())})."
        ripartizione[id_] = int(m.group(1)) if m.group(1) else scelta.dati["danni"] - sum(ripartizione.values())
    combattimento.assegna_danni(partita, giocatore, ripartizione)
    return "Danni divisi."


def _sylvan(partita: Partita, giocatore: str, argomento: str) -> str:
    """«sylvan pesco» / «sylvan non pesco»; poi «sylvan tieni <carte> cima <carte>» (carte per id o nome, separate da
    virgole; in «cima» la prima finisce in cima al grimorio). Si può omettere una delle due parti."""
    scelta = partita.scelta
    if scelta is None or scelta.tipo != "sylvan":
        return "Ora non c'è da decidere per Sylvan Library."
    t = argomento.strip()
    if scelta.dati["fase"] == "pesca":
        if t in ("pesco", "pesca", "si", "sì"):
            azioni.rispondi_sylvan(partita, giocatore, pesca_due=True)
            return "Peschi due carte in più: ora scegli due carte pescate in questo turno."
        if t in ("non pesco", "non pescare", "no"):
            azioni.rispondi_sylvan(partita, giocatore, pesca_due=False)
            return "Non peschi carte in più."
        return "Scrivi «sylvan pesco» oppure «sylvan non pesco»."
    m = re.fullmatch(r"(?:tieni\s+(?P<tieni>.*?))?\s*(?:cima\s+(?P<cima>.*))?", t)
    if not m or not (m["tieni"] or m["cima"]):
        return "Scrivi «sylvan tieni <carta> cima <carta>» (la prima di «cima» finisce in cima al grimorio)."
    carte, usate = scelta.dati["carte"], set()

    def ids(testo: str | None) -> list[str] | str:
        risultato = []
        for nome in re.split(r",|\s+e\s+", testo or ""):
            n = nome.strip()
            if not n:
                continue
            id_ = next((i for i, x in carte.items() if i not in usate and (i == n or x.lower() == n)), None)
            if id_ is None:
                return f"«{n}» non è tra le carte pescate in questo turno ({', '.join(carte.values())})."
            usate.add(id_)
            risultato.append(id_)
        return risultato

    tieni, cima = ids(m["tieni"]), ids(m["cima"])
    for errore in (tieni, cima):
        if isinstance(errore, str):
            return errore
    azioni.rispondi_sylvan(partita, giocatore, tieni=tieni, in_cima=cima)
    parti = ([f"paghi {4 * len(tieni)} vite e tieni {', '.join(carte[i] for i in tieni)}"] if tieni else []) + \
        ([f"rimetti in cima {', '.join(carte[i] for i in cima)}"] if cima else [])
    return "Sylvan Library: " + "; ".join(parti) + "."


def _attacca(partita: Partita, giocatore: str, argomento: str) -> str:
    """«attacca con a, b e c»; con «+» si forma una banda: «attacca con benalish hero + grizzly bears, hill giant»."""
    possibili = combattimento.possibili_attaccanti(partita, giocatore)
    bande = []
    if argomento.strip() in TUTTO:
        scelti = possibili
    else:
        scelti, usati = [], set()
        for gruppo in re.split(r",|\s+e\s+", argomento):
            membri = []
            for nome in gruppo.split("+"):
                if not nome.strip():
                    continue
                c = _scegli(possibili, nome, usati)
                if c is None:
                    return f"«{nome.strip()}» non può attaccare."
                membri.append(c)
                usati.add(c.id)
            scelti += membri
            if len(membri) > 1:
                bande.append(membri)
    combattimento.dichiara_attaccanti(partita, giocatore, scelti, bande)
    testo = "Attacchi con " + (", ".join(c.nome for c in scelti) or "nessuna creatura") + "."
    for banda in bande:
        testo += " In banda: " + " + ".join(c.nome for c in banda) + "."
    return testo


def _blocca(partita: Partita, giocatore: str, argomento: str) -> str:
    attaccanti = combattimento.attaccanti_in_campo(partita)
    possibili = combattimento.possibili_bloccanti(partita, giocatore)
    coppie, usati = [], set()
    for parte in re.split(r";|\s+poi\s+", argomento):
        if not parte.strip():
            continue
        if " con " not in parte:
            return "Scrivi «blocca <attaccante> con <tua creatura>»."
        nome_att, nome_blocc = parte.split(" con ", 1)
        attaccante = _scegli(attaccanti, nome_att, set())
        if attaccante is None:
            return f"«{nome_att.strip()}» non sta attaccando."
        bloccante = _scegli(possibili, nome_blocc, usati)
        if bloccante is None:
            return f"«{nome_blocc.strip()}» non può bloccare."
        coppie.append((bloccante, attaccante))
        usati.add(bloccante.id)
    combattimento.dichiara_bloccanti(partita, giocatore, coppie)
    return "Blocchi: " + "; ".join(f"{b.nome} blocca {a.nome}" for b, a in coppie) + "."


def _fonti_scelte(partita: Partita, giocatore: str, testo: str) -> list | str | None:
    """«pagando 12ab:w, 34cd, black lotus:blu» -> [(carta, "W"), (carta, None), ...]; None se non c'è (paga il gioco);
    una stringa con l'errore se una fonte non si trova."""
    if not testo:
        return None
    if testo.strip() == "riserva":  # nessuna carta scelta: paga solo il mana in riserva
        return []
    fonti = []
    for parte in re.split(r"\s*,\s*|\s+e\s+", testo.strip()):
        if not parte:
            continue
        nome, colore = parte, None
        if m := re.match(r"^(.+?)\s*(?::|\s+per\s+)\{?([wubrgc]|bianco|blu|nero|rosso|verde|incolore)\}?$", parte):
            nome, colore = m.group(1), COLORI_PAROLE.get(m.group(2), m.group(2).upper())
        usate = {c.id for c, _ in fonti}
        carta = next((c for c in partita.giocatore(giocatore)[Zona.CAMPO]
                      if c.id not in usate and (c.id == nome.strip() or c.nome.lower() == nome.strip())
                      and not c.tappata), None) or azioni.trova_in_zona(partita, giocatore, Zona.CAMPO, nome)
        if carta is None:
            return f"Non hai «{nome.strip()}» sul campo per pagare."
        fonti.append((carta, colore))
    return fonti


def testo_costo(costo: dict[str, int]) -> str:
    """{'generico': 2, 'W': 2} -> '{2}{W}{W}'."""
    return ((f"{{{costo['generico']}}}" if costo.get("generico") else "")
            + "".join(f"{{{k}}}" * n for k, n in costo.items() if k in mana.COLORI)) or "{0}"


def proposta_pagamento(partita: Partita, giocatore: str, testo: str) -> dict | None:
    """Per il riquadro «Paga il mana» del tavolo (2026-11-28, Marco: «voglio selezionare io il mana... spesso mi
    tappa la Library che vorrei usare per pescare»): costo della magia o abilità del comando, le fonti che possono
    pagarla adesso e le fonti che sceglierebbe il gioco (`piano`). `scelta` dice se c'è davvero da scegliere: con
    tre Island per {U} no. None se il comando non paga mana o non si può pagare (allora si manda com'è)."""
    cmd = analizza(testo)
    if cmd.azione not in ("gioca", "lancia", "attiva") or cmd.pagando:
        return None
    g = partita.giocatore(giocatore)
    if cmd.azione == "attiva":
        nome, indice = cmd.argomento, 0
        if m := re.match(r"^(.+?)\s+(\d)$", nome):
            nome, indice = m.group(1), int(m.group(2)) - 1
        carta = azioni.trova_in_zona(partita, giocatore, Zona.CAMPO, nome)
        abilita = analizza_abilita(carta) if carta else []
        if not 0 <= indice < len(abilita):
            return None
        costo, artefatto = costo_abilita(partita, carta, abilita[indice]), False
        esclusa = carta if abilita[indice].tappa else None
        piano = azioni.piano_abilita(partita, giocatore, carta, abilita[indice], costo)
    else:
        carta = azioni.trova_in_zona(partita, giocatore, Zona.MANO, cmd.argomento)
        if carta is None or carta.is_terra:
            return None
        quanti = 0
        if cmd.bersaglio:
            quanti = len(re.split(r"\s*,\s*|\s+e\s+", cmd.bersaglio)) if max_bersagli(carta) != 1 else 1
        costo, artefatto, esclusa = costo_di_lancio(carta, cmd.x, quanti, partita), "Artifact" in carta.tipo, None
        piano = azioni.piano_con_riserva_tenuta(g.riserva, fonti_di_mana(partita, giocatore), costo, artefatto,
                                                azioni.colori_che_servono(g, carta))
    fonti = [f for f in fonti_di_mana(partita, giocatore, esclusa) if artefatto or not f.solo_artefatti]
    if piano is None or not fonti or not any(n for k, n in costo.items() if k != "X"):
        return None
    usate = {f.carta.id for f, _ in piano}
    nomi_usati = {f.carta.nome for f, _ in piano}
    scelta = (bool(piano) and (any(f.carta.id not in usate and f.carta.nome not in nomi_usati for f in fonti)
                               or any(len(f.colori) > 1 and f.quantita > 1 for f, _ in piano))  # Black Lotus
              # mana in riserva (Black Lotus tappato prima): puoi pagare con altre carte e tenerlo per dopo
              or any(n for k, n in g.riserva.items() if k != "A"))
    preferiti = azioni.colori_che_servono(g, None if cmd.azione == "attiva" else carta)
    return {"carta": carta.nome, "costo": costo, "costo_testo": testo_costo(costo), "artefatto": artefatto,
            "preferiti": preferiti,
            "riserva": {k: n for k, n in g.riserva.items() if n},
            "piano": [[f.carta.id, colore] for f, colore in piano], "scelta": scelta,
            "fonti": [{"id": f.carta.id, "nome": f.carta.nome, "colori": f.colori, "quantita": f.quantita,
                       "sacrifica": f.sacrifica, "danno": f.danno,
                       "altri_usi": f.altri_usi, "solo_artefatti": f.solo_artefatti} for f in fonti]}


def esegui(partita: Partita, giocatore: str, cmd: Comando, giudice=None) -> str:
    try:
        match cmd.azione:
            case "aiuto":
                return AIUTO
            case "mano":
                mano = partita.giocatore(giocatore)[Zona.MANO]
                return "Mano: " + (", ".join(f"{c.nome} {c.costo}".strip() for c in mano) or "vuota")
            case "mana":
                return "Riserva di mana: " + mana.formatta(partita.giocatore(giocatore).riserva)
            case "stato":
                return " | ".join(f"{g.nome}: {g.vita} vita, {len(g[Zona.MANO])} in mano, "
                                  f"{len(g[Zona.GRIMORIO])} nel grimorio" for g in partita.giocatori)
            case "pesca" | "vita" if partita.vincitore or mulligan.in_corso(partita):
                return "Ora no: la partita è finita o il mulligan è in corso."
            case "pesca":
                carte = azioni.pesca(partita, giocatore, cmd.numero or 1)
                azioni.azioni_di_stato(partita)
                return "Hai pescato: " + ", ".join(c.nome for c in carte)
            case "gioca" | "lancia":
                carta = azioni.trova_in_zona(partita, giocatore, Zona.MANO, cmd.argomento)
                if carta is None:
                    return f"Non hai «{cmd.argomento}» in mano."
                if carta.is_terra:
                    azioni.gioca_terra(partita, giocatore, carta)
                    return f"Hai giocato {carta.nome}."
                bersagli = []
                if cmd.bersaglio:
                    # più bersagli (Fireball): «su avversaria e orso», «su a, b e c»
                    testi = re.split(r"\s*,\s*|\s+e\s+", cmd.bersaglio) if max_bersagli(carta) != 1 else [cmd.bersaglio]
                    for testo in testi:
                        rif = trova_bersaglio(partita, giocatore, testo, tuple(bersagli))
                        if rif is None:
                            return f"Non trovo il bersaglio «{testo}»."
                        bersagli.append(rif)
                fonti = _fonti_scelte(partita, giocatore, cmd.pagando)
                if isinstance(fonti, str):
                    return fonti
                azioni.lancia(partita, giocatore, carta, bersagli, cmd.x, fonti)
                return f"Hai lanciato {carta.nome}: è in pila. Scrivi «passa» per farla risolvere."
            case "attiva":
                nome, indice = cmd.argomento, 0
                if m := re.match(r"^(.+?)\s+(\d)$", nome):
                    nome, indice = m.group(1), int(m.group(2)) - 1
                carta = azioni.trova_in_zona(partita, giocatore, Zona.CAMPO, nome)
                if carta is None:
                    return f"Non hai «{nome}» sul campo."
                abilita = analizza_abilita(carta)
                if not abilita:
                    return f"{carta.nome} non ha abilità attivabili che il motore conosca."
                if indice >= len(abilita):
                    return f"{carta.nome} ha solo {len(abilita)} abilità."
                bersagli = []
                if cmd.bersaglio:
                    rif = trova_bersaglio(partita, giocatore, cmd.bersaglio)
                    if rif is None:
                        return f"Non trovo il bersaglio «{cmd.bersaglio}»."
                    bersagli = [rif]
                sacrificio = None
                if cmd.bersaglio and abilita[indice].sacrifica_tipo and not abilita[indice].bersaglio:
                    sacrificio = azioni.trova_in_zona(partita, giocatore, Zona.CAMPO, cmd.bersaglio)
                    if sacrificio is None:  # non si sceglie a caso al posto tuo (Atog)
                        cosa = {"artefatto": "artefatto", "foresta": "Forest"}.get(abilita[indice].sacrifica_tipo,
                                                                                    "creatura")
                        return f"Da sacrificare puoi scegliere solo un tuo {cosa} in campo."
                    bersagli = []
                fonti = _fonti_scelte(partita, giocatore, cmd.pagando)
                if isinstance(fonti, str):
                    return fonti
                azioni.attiva(partita, giocatore, carta, abilita[indice], bersagli, sacrificio, fonti)
                if sacrificio is not None:
                    return f"Hai sacrificato {sacrificio.nome}: l'abilità di {carta.nome} è in pila."
                return f"Hai attivato l'abilità di {carta.nome}: è in pila."
            case "tappa":
                nome, colore = cmd.argomento, None
                if m := re.match(r"^(.+?)\s+per\s+\{?([wubrgc]|bianco|blu|nero|rosso|verde|incolore)\}?$", nome):
                    nome, colore = m.group(1), COLORI_PAROLE.get(m.group(2), m.group(2).upper())
                carta = azioni.trova_in_zona(partita, giocatore, Zona.CAMPO, nome)
                if carta is None:
                    return f"Non hai «{nome}» sul campo."
                azioni.tappa(partita, giocatore, carta, colore)
                return f"Hai tappato {carta.nome}. Riserva: {mana.formatta(partita.giocatore(giocatore).riserva)}"
            case "vita":
                azioni.modifica_vita(partita, giocatore, cmd.numero, "(manuale)")
                azioni.azioni_di_stato(partita)
                return f"Vita: {partita.giocatore(giocatore).vita}"
            case "attacca":
                return _attacca(partita, giocatore, cmd.argomento)
            case "nonattacco":
                combattimento.dichiara_attaccanti(partita, giocatore, [])
                return "Non attacchi."
            case "blocca":
                return _blocca(partita, giocatore, cmd.argomento)
            case "nonblocco":
                combattimento.dichiara_bloccanti(partita, giocatore, [])
                return "Non blocchi."
            case "concedo":
                if partita.vincitore:
                    return "La partita è già finita."
                azioni.concedi(partita, giocatore)
                return "Hai concesso la partita."
            case "tengo":
                mulligan.tieni(partita, giocatore)
                da_mettere = partita.mulligan[giocatore].da_mettere_in_fondo
                parola = "carta" if da_mettere == 1 else "carte"
                return f"Tieni la mano. Ora metti in fondo {da_mettere} {parola}." if da_mettere else "Tieni la mano."
            case "mulligan":
                mulligan.fai_mulligan(partita, giocatore)
                return "Mulligan: nuova mano di 7 carte."
            case "infondo":
                mano = partita.giocatore(giocatore)[Zona.MANO]
                scelte, usate = [], set()
                for nome in re.split(r",|\s+e\s+", cmd.argomento):
                    if not nome.strip():
                        continue
                    c = _scegli(mano, nome, usate)
                    if c is None:
                        return f"Non hai «{nome.strip()}» in mano."
                    scelte.append(c)
                    usate.add(c.id)
                mulligan.metti_in_fondo(partita, giocatore, scelte)
                return "Carte messe in fondo al mazzo."
            case "scelgo":
                scelta = partita.scelta
                if scelta is None or scelta.tipo not in ("cerca", "scegli"):
                    return "Ora non c'è da scegliere una carta."
                t = cmd.argomento.strip().lower()
                id_ = next((i for i, n in scelta.dati["carte"].items() if i == t or n.lower() == t), None)
                if id_ is None:
                    return f"«{cmd.argomento}» non è tra le carte che puoi scegliere."
                if scelta.tipo == "cerca":
                    azioni.rispondi_cerca(partita, giocatore, id_)
                    return "Carta presa e grimorio rimescolato."
                azioni.rispondi_scegli(partita, giocatore, id_)
                return "Fatto."
            case "sylvan":
                return _sylvan(partita, giocatore, cmd.argomento)
            case "chain":
                if partita.scelta is None or partita.scelta.tipo != "chain":
                    return "Ora non c'è da decidere se copiare Chain Lightning."
                t = cmd.argomento.strip()
                if t in ("non copio", "no", "non pago"):
                    azioni.rispondi_chain(partita, giocatore, None)
                    return "Non copi Chain Lightning."
                m = re.fullmatch(r"copia\s+su\s+(.+)", t)
                if not m:
                    return "Scrivi «chain copia su <bersaglio>» oppure «chain non copio»."
                rif = trova_bersaglio(partita, giocatore, m.group(1))
                if rif is None:
                    return f"Non trovo il bersaglio «{m.group(1)}»."
                azioni.rispondi_chain(partita, giocatore, rif)
                return "Hai pagato {R}{R}: la copia di Chain Lightning è in pila."
            case "danni":
                return _dividi_danni(partita, giocatore, cmd.argomento)
            case "saltoturno" | "giocoturno":
                azioni.rispondi_salta_turno(partita, giocatore, cmd.azione == "saltoturno")
                return "Salti il turno e stappi Time Vault." if cmd.azione == "saltoturno" else "Giochi il turno."
            case "paga" | "nonpago":
                azioni.rispondi_scelta(partita, giocatore, cmd.azione == "paga")
                return "Hai pagato." if cmd.azione == "paga" else "Non hai pagato."
            case "passa":
                if combattimento.deve_dichiarare_bloccanti(partita, giocatore):
                    combattimento.dichiara_bloccanti(partita, giocatore, [])
                    return "Non blocchi."
                azioni.passa_priorita(partita, giocatore)
                return "Passi."
            case "giudice":
                if giudice is None:
                    return "Il giudice non è disponibile."
                return giudice.rispondi(cmd.argomento)["risposta"]
            case _:
                return f"Non ho capito «{cmd.argomento}». {AIUTO}"
    except AzioneIllegale as e:
        return f"Mossa non valida: {e}."
