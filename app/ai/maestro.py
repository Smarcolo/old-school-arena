"""Il Maestro: cosa farebbe l'avversaria al posto dell'umano, con il suo mazzo, e perché.

Gioca una sola mossa per l'umano su una copia della partita (le carte che l'umano non può conoscere sono
rimescolate come nella previsione, quindi il Maestro non bara), legge dal registro cosa è successo e la spiega con
le regole da esperta che l'avversaria ha imparato (report dei tornei, wiki, giocate di Marco).
"""
from app.ai import esperienza, avversaria, politiche, previsione
from app.engine import combattimento, mulligan
from app.engine.eventi import RegistroEventi
from app.engine.stato import Fase, Partita
from app.engine.zone import Zona

# Eventi che non sono la mossa (conseguenze automatiche o rumore)
_RUMORE = {"pesca", "mana", "tappa", "fase", "priorita"}


def _copia(partita: Partita, umano: str) -> Partita:
    """Come la previsione: la mano e il grimorio dell'avversaria sono sconosciuti, quindi rimescolati."""
    # un seme suo, senza toccare il generatore della partita (chiedere al Maestro non cambia i mescolamenti)
    c = previsione._copia(partita, umano, partita.turno * 1009 + len(partita.registro.eventi))
    c.registro = RegistroEventi()
    return c


def _una_mossa(c: Partita, umano: str) -> None:
    if mulligan.in_corso(c):
        avversaria.decidi_mulligan(c, umano)
    elif c.scelta and c.scelta.giocatore == umano:
        avversaria.decidi_scelta(c, umano)
    else:
        avversaria.agisci(c, umano)


def _perche(prima: Partita, umano: str, eventi: list, passa: bool) -> str:
    """Il motivo, preso dalle regole dell'avversaria che hanno deciso la mossa."""
    avv = prima.avversario_di(umano).nome
    testi = " ".join(e.descrizione for e in eventi)
    mano = [c.nome for c in prima.giocatore(umano)[Zona.MANO]]
    if mulligan.in_corso(prima):
        if "mulligan" in testi.lower() and "tiene" not in testi.lower():
            if avversaria.senza_colori(prima.giocatore(umano)[Zona.MANO]):
                return "Le tue fonti non lanciano nessuna delle tue magie: meglio sei carte giocabili di sette ferme."
            return "Troppe o troppo poche terre: con meno di 2 o più di 5 terre su 7 la mano non gira."
        return "Da 2 a 5 terre e i colori giusti: è una mano da tenere."
    if passa:
        if avversaria.dopo_il_combattimento(prima, umano) and any(
                c.is_creatura for c in prima.giocatore(umano)[Zona.MANO]):
            return ("Prima attacca: le creature nuove non attaccherebbero comunque, giocale nella seconda fase "
                    "principale, così l'avversaria blocca senza sapere cosa hai.")
        if any(n in avversaria.CONTROMAGIE for n in mano):
            return "Tieni il mana aperto per la contromagia: usala solo su una carta decisiva."
        return "Adesso non c'è niente che convenga fare: conserva carte e mana per il momento giusto."
    if "Lightning Bolt" in testi and f"{avv}" in testi and "carta:" not in testi:
        return "In faccia solo quando i danni che puoi lanciare adesso bastano a chiudere, o contro chi non ha creature."
    if "Strip Mine" in testi:
        return ("Strip Mine sulla terra che conta: Maze of Ith se hai creature, Library of Alexandria se l'avversaria "
                "ha la mano piena, oppure l'ultima fonte di un colore che usa.")
    if "Balance" in testi:
        return "Balance quando le fa perdere più terre, carte e creature di quante ne perdi tu."
    if "Millstone" in testi or "macina" in testi.lower():
        if politiche._cima_rivelata(prima):
            return ("Con Field of Dreams vedi le cime: si macina la carta che all'avversaria serve, o la tua che non "
                    "ti serve. Se è rimasta senza mana, le servono solo terre e Mox.")
        return "Millstone alla fine del turno avversario: due carte in meno nel suo grimorio a ogni giro."
    if "Swords to Plowshares" in testi or "Terror" in testi:
        return "La rimozione va sulla creatura più pericolosa: prima chi ruba carte, chi ha un'aura, chi vola."
    if "Counterspell" in testi or "Mana Drain" in testi:
        return "È una carta decisiva: la contromagia si spende per questo, non per le carte piccole."
    if "Chaos Orb" in testi:
        return "Chaos Orb sul permanente più pericoloso dell'avversaria (Sylvan Library, Moat, creature grosse)."
    if "attacc" in testi.lower():
        return ("Attacca chi non viene bloccato male: occhio alle Mishra's Factory pronte a bloccare e a cosa succede "
                "nel contrattacco.")
    if "blocc" in testi.lower():
        return "Blocca quando uccidi l'attaccante e sopravvivi, o quando il danno in arrivo ti metterebbe in pericolo."
    if any(e.tipo == "terra" or "gioca" in e.descrizione and "terra" in e.descrizione for e in eventi):
        return "Prima la terra: più mana per tutto il resto del turno."
    return "È la giocata che l'avversaria farebbe con le sue regole da esperta."


def consiglio(partita: Partita, umano: str) -> dict:
    """{"mossa": cosa fare, "perche": il motivo}. Non cambia la partita vera."""
    if partita.vincitore:
        return {"mossa": "La partita è finita.", "perche": ""}
    c = _copia(partita, umano)
    turno, fase = c.turno, c.fase
    comb_prima = combattimento.deve_dichiarare_attaccanti(c, umano) or combattimento.deve_dichiarare_bloccanti(c, umano)
    if not (mulligan.in_corso(c) or (c.scelta and c.scelta.giocatore == umano) or comb_prima
            or c.giocatore_con_priorita.nome == umano):
        return {"mossa": "Adesso tocca all'avversaria.", "perche": ""}
    try:
        _una_mossa(c, umano)
    except Exception as e:  # il Maestro non deve mai rompere la partita
        return {"mossa": "Il Maestro non sa consigliarti in questa situazione.", "perche": str(e)}
    eventi = [e for e in c.registro.eventi if e.giocatore == umano and e.tipo not in _RUMORE]
    passa = not eventi or all(e.tipo == "passa" for e in eventi) or (c.turno, c.fase) != (turno, fase) and not eventi
    if passa:
        mossa = "Passa." if fase not in (Fase.PRINCIPALE_1, Fase.PRINCIPALE_2) else "Non giocare niente adesso: passa."
    else:
        mossa = "; ".join(dict.fromkeys(e.descrizione for e in eventi))
    return {"mossa": mossa, "perche": _perche(partita, umano, eventi, passa)}


# --- L'allenatore: prova le mosse possibili e racconta cosa succede dopo -----------------------------------

import time
from collections import Counter

PROVE_ALLENATORE = 12
TURNI_ALLENATORE = 3  # un turno più della previsione dell'avversaria: le mosse di controllo rendono dopo
LIMITE_ALLENATORE = 4.0  # secondi (sull'iPad il Python è più lento: si decide con le prove già fatte)

# Le lezioni studiate (report dei tornei, wiki, giocate di Marco, banco): per carta
LEZIONI = {
    "Lightning Bolt": "In faccia solo se i danni che lanci adesso bastano a chiudere; altrimenti sulla minaccia (Mondiale 2022).",
    "Counterspell": "La contromagia è per la carta decisiva: non per un Bolt a vita piena né per le carte piccole (n00bcon 13).",
    "Mana Drain": "Come Counterspell; e il mana che dà arriva nella tua prossima fase principale: pensa già a come spenderlo.",
    "Balance": "Balance quando fa perdere all'avversario più terre, carte e creature di te; con Strip Mine sulla tua terra prima, contro The Deck (giocata di Marco).",
    "Strip Mine": "Sulla terra che conta: Maze of Ith se hai creature, Library se ha la mano piena, l'ultima fonte di un colore.",
    "Millstone": "Alla fine del turno avversario; con Field of Dreams anche nel mantenimento, prima della pescata.",
    "Field of Dreams": "Vedi le cime: macina la carta buona dell'avversario o la tua inutile; se lui è senza mana, macina le sue terre.",
    "Moat": "Ferma Zoo, Robots e le Mishra's Factory mentre Millstone lavora; le tue Serra volano sopra.",
    "Mishra's Factory": "Non attaccare contro una Factory pronta a bloccare, salvo avere Swords o Disenchant; contro di lei Wrath non serve.",
    "Swords to Plowshares": "Prima su chi ruba carte o porta un'aura; contro un danno letale in pila anche sulla tua creatura, per la vita.",
    "Wrath of God": "Quando l'avversario ha più forza in campo; se sei in pericolo non aspettare il momento perfetto.",
    "Mirror Universe": "O lo uccidi in un colpo o rompi prima lo specchio: non portarlo a poca vita a piccoli passi.",
    "Maze of Ith": "Dopo i blocchi, sull'attaccante più forte o su quello che ucciderebbe il tuo bloccante.",
    "Black Lotus": "Mana per la carta che conta; il mana che avanza resta in riserva fino alla fine della fase.",
    "Chaos Orb": "Sul permanente più pericoloso (Sylvan Library, Moat, creature grosse); in risposta al suo Orb, sul suo.",
    "Mind Twist": "Grosso e quando l'avversario è tappato; subito dopo un suo Timetwister o Wheel of Fortune.",
    "Library of Alexandria": "Se ti picchiano non inseguirla: gioca le carte.",
    "Serra Angel": "È la carta che chiude con Dreams of the Sea: proteggila con Counterspell.",
    "Sindbad": "Con Field of Dreams solo se in cima c'è una terra o una carta inutile.",
    "Armageddon": "Con Erhnam o Serra in campo e l'avversario senza creature: dopo giochi tu, lui no (nell'Erhnamgeddon quando la lanci vinci quasi sempre).",
    "Erhnam Djinn": "La carta che vince l'Erhnamgeddon (in quasi tutte le partite vinte): giocala presto e proteggila; poi Armageddon.",
    "Birds of Paradise": "Mana di ogni colore dal turno dopo; non attaccare con lei, e contro rosso e nero aspettati il Bolt.",
    "Serendib Efreet": "Ti costa 1 vita a ogni tuo mantenimento: contro Zoo e Nero la corsa è stretta, contala.",
    "Disenchant": "Contro The Deck anche sui Mox: togliergli il mana conta.",
    "passare": "Con mana libero e una carta che migliora il tuo campo, giocala: passare a mani piene è l'errore più comune.",
    "attacco": "Attacca quando i bloccanti non ti uccidono gratis; se l'avversario non ha bloccanti, attacca con tutto quello che non serve in difesa.",
    "blocco": "Blocca quando uccidi l'attaccante e sopravvivi, o quando il danno che passa ti mette in pericolo.",
}


def _testo_bersaglio(rif: str, umano: str) -> str:
    tipo, _, valore = rif.partition(":")
    if tipo == "giocatore":
        return "me" if valore == umano else "avversaria"
    return valore


def _comando(partita: Partita, umano: str, opzione: tuple) -> str | None:
    """Il comando da scrivere (o da far partire col pulsante) per fare questa mossa."""
    tipo = opzione[0]
    if tipo == "passa":
        return "passa"
    if tipo == "lancia":
        _, id_carta, bersagli, x = opzione
        carta = next((c for c in partita.giocatore(umano)[Zona.MANO] if c.id == id_carta), None)
        if carta is None:
            return None
        testo = f"gioca {carta.nome}" + (f" x={x}" if "X" in carta.costo else "")
        return testo + (" su " + " e ".join(_testo_bersaglio(b, umano) for b in bersagli) if bersagli else "")
    if tipo == "terra":
        carta = next((c for c in partita.giocatore(umano)[Zona.MANO] if c.id == opzione[1]), None)
        return f"gioca {carta.nome}" if carta else None
    if tipo == "attiva":
        _, id_carta, indice, bersagli = opzione
        return f"attiva {id_carta} {indice + 1}" + (" su " + " e ".join(_testo_bersaglio(b, umano) for b in bersagli) if bersagli else "")
    if tipo == "attacca":
        return "attacca con " + ", ".join(opzione[1]) if opzione[1] else "non attacco"
    if tipo == "blocca":
        return "blocca " + "; ".join(f"{a} con {b}" for b, a in opzione[1]) if opzione[1] else "nessun blocco"
    return None


def _descrizione(partita: Partita, umano: str, opzione: tuple) -> str:
    def nome(id_carta):
        t = partita.trova_in_campo(id_carta)
        return t[1].nome if t else next((c.nome for c in partita.giocatore(umano)[Zona.MANO] if c.id == id_carta), "?")
    def bersagli(rif):
        out = []
        for b in rif:
            tipo, _, v = b.partition(":")
            out.append("te stesso" if tipo == "giocatore" and v == umano else "l'avversaria" if tipo == "giocatore"
                       else (next((o.carta.nome for o in partita.pila if o.id == v), "magia in pila") if tipo == "pila" else nome(v)))
        return " su " + " e ".join(out) if out else ""
    tipo = opzione[0]
    if tipo == "passa":
        return "Passa (non fare niente adesso)"
    if tipo == "lancia":
        _, id_carta, rif, x = opzione
        carta = next((c for c in partita.giocatore(umano)[Zona.MANO] if c.id == id_carta), None)
        con_x = f" con X={x}" if carta is not None and "X" in carta.costo else ""
        return f"Lancia {nome(id_carta)}{con_x}" + bersagli(rif)
    if tipo == "terra":
        return f"Gioca la terra {nome(opzione[1])}"
    if tipo == "attiva":
        return f"Usa {nome(opzione[1])}" + bersagli(opzione[3])
    if tipo == "attacca":
        return "Attacca con " + ", ".join(nome(i) for i in opzione[1]) if opzione[1] else "Non attaccare"
    if tipo == "blocca":
        return "; ".join(f"{nome(b)} blocca {nome(a)}" for b, a in opzione[1]) if opzione[1] else "Non bloccare"
    return str(opzione)


def _opzioni(partita: Partita, umano: str) -> list[tuple]:
    """Le mosse da provare adesso: attacchi, blocchi, oppure magie e abilità (più «passa»)."""
    if combattimento.deve_dichiarare_attaccanti(partita, umano):
        tutti = combattimento.possibili_attaccanti(partita, umano)
        regole = avversaria.scegli_attaccanti(partita, umano)
        gruppi = [tuple(c.id for c in regole), tuple(c.id for c in tutti), ()]
        gruppi += [(c.id,) for c in tutti if len(tutti) > 1][:3]
        return [("attacca", g) for g in dict.fromkeys(gruppi)]
    if combattimento.deve_dichiarare_bloccanti(partita, umano):
        regole = avversaria.scegli_bloccanti(partita, umano)
        return [("blocca", g) for g in dict.fromkeys([tuple((b.id, a.id) for b, a in regole), ()])]
    giocate = [g for g in avversaria.giocate_possibili(partita, umano) if g != avversaria.REGOLE]
    from app.engine.validazione import puo_giocare_terra
    terre = [("terra", c.id) for c in partita.giocatore(umano)[Zona.MANO]
             if c.is_terra and puo_giocare_terra(partita, umano, c) is None]
    return terre + giocate


def _applica(copia: Partita, umano: str, opzione: tuple) -> None:
    if opzione[0] == "comando":  # la mossa che Marco ha scritto davvero (analisi a fine partita)
        from app.regia import esegui_comando
        esegui_comando(copia, umano, copia.avversario_di(umano).nome, opzione[1])
        return
    if opzione[0] == "attacca":
        attaccanti = [t[1] for i in opzione[1] if (t := copia.trova_in_campo(i))]
        combattimento.dichiara_attaccanti(copia, umano, attaccanti, avversaria.scegli_bande(attaccanti))
    elif opzione[0] == "blocca":
        coppie = [(tb[1], ta[1]) for b, a in opzione[1] if (tb := copia.trova_in_campo(b)) and (ta := copia.trova_in_campo(a))]
        combattimento.dichiara_bloccanti(copia, umano, coppie)
    elif opzione[0] == "terra":
        from app.engine import azioni
        carta = next(c for c in copia.giocatore(umano)[Zona.MANO] if c.id == opzione[1])
        azioni.gioca_terra(copia, umano, carta)
    else:
        avversaria._esegui(copia, umano, opzione)


def _valore(c: Partita, umano: str) -> float:
    """La valutazione dell'avversaria (vita, creature, carte, terre) più quanto sono pericolosi i permanenti rimasti
    in campo: togliere Sol Ring o Jayemdae Tome non vale come togliere un Mox."""
    v = previsione.valuta(c, umano)
    if c.vincitore:
        return v
    def peso(chi):
        return sum(politiche.pericolo(x) for x in c.giocatore(chi)[Zona.CAMPO] if not x.is_creatura)
    return max(-1.0, min(1.0, v + 0.01 * (peso(umano) - peso(c.avversario_di(umano).nome))))


def _mosse_distinte(partita: Partita, umano: str) -> list[tuple]:
    """Una mossa per descrizione (due Disenchant in mano sullo stesso bersaglio sono la stessa mossa)."""
    viste_d, opzioni = set(), []
    for o in _opzioni(partita, umano):
        d = _descrizione(partita, umano, o)
        if d not in viste_d:
            viste_d.add(d); opzioni.append(o)
    return opzioni[:10]


def _comando_della_scelta(partita: Partita, umano: str) -> str | None:
    """Il comando per la scelta in sospeso che l'avversaria farebbe al tuo posto (scarto, Balance, paga...)."""
    if mulligan.in_corso(partita):
        stato = partita.mulligan.get(umano)
        if not stato or stato.finito:
            return None
        c = _copia(partita, umano)
        mano_prima = {x.id for x in c.giocatore(umano)[Zona.MANO]}
        avversaria.decidi_mulligan(c, umano)
        if not stato.tenuta:
            return "tengo" if c.mulligan[umano].tenuta else "mulligan"
        in_fondo = mano_prima - {x.id for x in c.giocatore(umano)[Zona.MANO]}
        return "in fondo " + ", ".join(sorted(in_fondo)) if in_fondo else None
    s = partita.scelta
    if not s or s.giocatore != umano:
        return None
    if s.tipo == "scegli" and (opzione := avversaria.opzione_automatica(partita, umano, s.dati["carte"])):
        return f"scelgo {opzione}"
    if s.tipo == "scegli":
        candidate = [c for g in partita.giocatori for z in (Zona.CAMPO, Zona.MANO, Zona.GRIMORIO, Zona.CIMITERO)
                     for c in g[z] if c.id in s.dati["carte"]]
        if not candidate:
            return None
        return f"scelgo {avversaria.scelta_automatica(partita, umano, s.dati['azione'], candidate).id}"
    if s.tipo == "cerca":
        from app.engine.carte_implementate import scegli_migliore
        candidate = [c for g in partita.giocatori for c in g[Zona.GRIMORIO] if c.id in s.dati["carte"]]
        return f"scelgo {scegli_migliore(candidate).id}" if candidate else None
    if s.tipo == "paga":
        from app.engine import azioni
        return "paga" if azioni.puo_pagare_scelta(partita) else "non pago"
    return None


def _carta_della_mossa(partita: Partita, umano: str, opzione: tuple) -> str | None:
    if opzione[0] in ("lancia", "attiva", "terra"):
        t = partita.trova_in_campo(opzione[1])
        return t[1].nome if t else next((c.nome for c in partita.giocatore(umano)[Zona.MANO] if c.id == opzione[1]), None)
    return None


def _chiave(partita: Partita, umano: str, opzione: tuple) -> str:
    """Come si conta un errore nel Dojo: per carta, oppure per tipo di decisione."""
    if opzione[0] == "comando":
        testo = opzione[1].lower()
        for inizio, chiave in (("attacca", "attacco"), ("non attacco", "attacco"), ("blocca", "blocco"),
                               ("nessun blocco", "blocco"), ("non blocco", "blocco")):
            if testo.startswith(inizio):
                return chiave
        for c in [*partita.giocatore(umano)[Zona.MANO], *partita.giocatore(umano)[Zona.CAMPO]]:
            if c.nome.lower() in testo or c.id in testo:
                return c.nome
        for parola, chiave in (("attacc", "attacco"), ("blocc", "blocco"), ("passa", "passare"), ("fine turno", "passare")):
            if parola in testo:
                return chiave
        return "altro"
    return _carta_della_mossa(partita, umano, opzione) or {"attacca": "attacco", "blocca": "blocco",
                                                            "passa": "passare"}.get(opzione[0], "altro")


def _punteggia(partita: Partita, umano: str, opzioni: list[tuple], prove_max: int, turni: int, limite: float) -> tuple:
    """Gioca ogni opzione su copie della partita, `turni` avanti, con gli stessi rimescolamenti per tutte (confronto
    alla pari). Ritorna (dati per opzione, prove fatte). Non tocca la partita vera."""
    avv = partita.avversario_di(umano).nome
    semi = [partita.turno * 7919 + len(partita.registro.eventi) * 31 + i for i in range(prove_max)]
    fino = partita.turno + turni
    dati = {i: {"valori": [], "mia": [], "sua": [], "risposte": Counter(), "vinte": 0, "perse": 0, "turni": 0}
            for i in range(len(opzioni))}
    inizio, prove = previsione.orologio(), 0
    with previsione.spenta():
        for seme in semi:
            if prove >= 2 and previsione.orologio() - inizio > limite:
                break
            prove += 1
            for i, opzione in enumerate(opzioni):
                previsione.cedi()  # studio a fine partita: si ferma finché il tavolo serve una mossa
                c = previsione._copia(partita, umano, seme)
                c.registro = RegistroEventi()
                try:
                    _applica(c, umano, opzione)
                    previsione._gioca_avanti(c, fino)
                except Exception:
                    continue
                d = dati[i]
                d["valori"].append(_valore(c, umano))
                d["mia"].append(c.giocatore(umano).vita)
                d["sua"].append(c.giocatore(avv).vita)
                d["vinte"] += c.vincitore == umano
                d["turni"] += c.turno if c.vincitore == umano else 0
                d["perse"] += c.vincitore == avv
                d["risposte"].update({e.descrizione.split(" lancia ", 1)[1].split(" su ")[0].split(" (X")[0]
                                      for e in c.registro.eventi if e.giocatore == avv and " lancia " in e.descrizione})
    return dati, prove


def _ricordo(chiave: str | None) -> str:
    """Il Dojo si ricorda: se con questa carta (o in questa situazione) Marco ha già sbagliato più volte."""
    if not chiave:
        return ""
    try:
        from app import dojo
        volte = dict(dojo.errori_ricorrenti(50)).get(chiave, 0)
        if volte < 2:
            return ""
        esempio = (dojo.esempi_di(chiave, 1) or [{}])[0]
        return (f"📓 Nelle tue partite qui hai già sbagliato {volte} volte"
                + (f" (l'ultima: hai fatto «{esempio.get('fatto')}», era meglio «{esempio.get('meglio')}»)" if esempio else "") + ".")
    except Exception:
        return ""


def allenatore(partita: Partita, umano: str, viste_prima: dict | None = None) -> dict:
    """Prova ogni mossa possibile su copie della partita, `TURNI_ALLENATORE` turni avanti (carte nascoste rimescolate:
    mani possibili, non quella vera), e per ognuna dice come va a finire di solito, cosa gioca l'avversaria, la
    lezione studiata e cosa il Dojo ricorda dei tuoi errori. Non cambia la partita vera né il suo caso."""
    if partita.vincitore:
        return {"situazione": "La partita è finita: chiedimi l'analisi per sapere dove potevi giocare meglio.", "opzioni": []}
    if mulligan.in_corso(partita) or (partita.scelta and partita.scelta.giocatore == umano):
        c = consiglio(partita, umano)
        return {"situazione": "Scelta da fare.", "opzioni": [{"mossa": c["mossa"], "perche": c["perche"], "punteggio": None,
                                                                 "esito": "", "risposte": [], "lezione": "",
                                                                 "comando": _comando_della_scelta(partita, umano)}]}
    puo = (combattimento.deve_dichiarare_attaccanti(partita, umano) or combattimento.deve_dichiarare_bloccanti(partita, umano)
           or partita.giocatore_con_priorita.nome == umano)
    if not puo:
        return {"situazione": "Adesso tocca all'avversaria.", "opzioni": []}
    avv = partita.avversario_di(umano).nome
    opzioni = _mosse_distinte(partita, umano)
    if not opzioni:
        return {"situazione": "Non c'è niente da fare: passa.", "opzioni": []}
    dati, prove = _punteggia(partita, umano, opzioni, PROVE_ALLENATORE, TURNI_ALLENATORE, LIMITE_ALLENATORE)
    risultati = []
    for i, opzione in enumerate(opzioni):
        d = dati[i]
        if not d["valori"]:
            continue
        n = len(d["valori"])
        media = sum(d["valori"]) / n
        esito = (f"Tra {TURNI_ALLENATORE} turni, di solito: tu a {round(sum(d['mia']) / n)} vita, l'avversaria a {round(sum(d['sua']) / n)}.")
        if d["vinte"]:
            esito += f" Vinci in {d['vinte']} prove su {n}."
        if d["perse"]:
            esito += f" Perdi in {d['perse']} prove su {n}."
        risposte = [f"{nome} ({100 * k // n}%)" for nome, k in d["risposte"].most_common(3)]
        carta = _carta_della_mossa(partita, umano, opzione)
        lezione = LEZIONI.get(carta, "")
        if not lezione and opzione[0] == "attacca" and any(c.nome == "Mishra's Factory" for c in partita.giocatore(avv)[Zona.CAMPO]):
            lezione = LEZIONI["Mishra's Factory"]
        # a parità: chi vince più spesso, prima, e meglio fare qualcosa che passare (nelle prove, dopo un passaggio
        # le regole giocano comunque la mossa al posto tuo)
        velocita = -(d["turni"] / d["vinte"]) if d["vinte"] else -99
        # la stessa esperienza dell'avversaria: le partite con Marco spostano i casi incerti
        con_esperienza = round(50 + 50 * (media + esperienza.spinta(partita, umano, opzione)))
        risultati.append({"mossa": _descrizione(partita, umano, opzione), "comando": _comando(partita, umano, opzione),
                          "punteggio": con_esperienza, "esito": esito, "risposte": risposte, "lezione": lezione,
                          "ricordo": _ricordo(_chiave(partita, umano, opzione)),
                          "esperienza": esperienza.nota(partita, umano, opzione),
                          "_ordine": (con_esperienza, d["vinte"], velocita, opzione[0] != "passa")})
    risultati.sort(key=lambda r: r.pop("_ordine"), reverse=True)
    regola = consiglio(partita, umano)
    situazione = (f"Ho provato {len(risultati)} mosse, {prove} partite immaginate ciascuna, {TURNI_ALLENATORE} turni avanti"
                  " (le carte che non vedi sono mescolate: mani possibili, non quella vera).")
    if viste_prima:
        situazione += " Nelle partite precedenti l'avversaria ha mostrato: " + ", ".join(
            f"{n}" + (f" ×{k}" if k > 1 else "") for n, k in Counter(viste_prima).most_common(6)) + "."
    return {"situazione": situazione, "opzioni": risultati[:5],
            "regola": {"mossa": regola["mossa"], "perche": regola["perche"]}}


# --- Analisi a fine partita: dove potevi giocare meglio ----------------------------------------------------

SOGLIA_ERRORE = 8  # punti (su 100) di differenza tra la mossa migliore e la tua perché sia un errore
PROVE_ANALISI = 4


def _testo_comando(partita: Partita, umano: str, testo: str) -> str:
    """Il comando scritto, con i nomi delle carte al posto degli id."""
    for g in partita.giocatori:
        for zona in (Zona.CAMPO, Zona.MANO):
            for c in g[zona]:
                testo = testo.replace(c.id, c.nome)
    return testo


def analizza_partita(diario: list, umano: str, limite_totale: float = 90.0, impara: bool = False) -> dict:
    """diario: [(partita prima della mossa, comando scritto)]. Per ogni decisione con più possibilità rigioca la tua
    mossa e le alternative; dove una alternativa rende chiaramente di più (SOGLIA_ERRORE) è un errore, con la mossa
    migliore e la lezione. Si ferma dopo `limite_totale` secondi (analizza le decisioni più importanti per prime)."""
    inizio = previsione.orologio()
    errori, analizzate, saltate, momenti = [], 0, 0, []
    for partita, comando in diario:
        if previsione.orologio() - inizio > limite_totale:
            saltate += 1
            continue
        if partita.vincitore:
            continue
        opzioni = _mosse_distinte(partita, umano)
        if len(opzioni) < 2:
            continue  # mossa obbligata
        analizzate += 1
        tutte = opzioni + [("comando", comando)]
        dati, _ = _punteggia(partita, umano, tutte, PROVE_ANALISI, TURNI_ALLENATORE, 3.0)
        punteggi = {i: 50 + 50 * sum(d["valori"]) / len(d["valori"]) for i, d in dati.items() if d["valori"]}
        mio = punteggi.get(len(tutte) - 1)
        if mio is None or not punteggi:
            continue
        if impara:  # l'esperienza comune di Maestro e avversaria (app/ai/esperienza.py)
            esperienza.impara(partita, umano, opzioni, {i: v for i, v in punteggi.items() if i < len(opzioni)})
        def ordine(i):  # come l'allenatore: a parità chi vince più spesso e prima, e meglio agire che passare
            d = dati[i]
            return (round(punteggi[i]), d["vinte"], -(d["turni"] / d["vinte"]) if d["vinte"] else -99, tutte[i][0] != "passa")
        migliore = max((i for i in punteggi if i < len(tutte) - 1), key=ordine, default=None)
        if migliore is None:
            continue
        meglio = tutte[migliore]
        comando_meglio = _comando(partita, umano, meglio)
        if comando_meglio and comando_meglio.lower() == comando.strip().lower():
            continue
        perdita = punteggi[migliore] - mio
        # per «Rivedi la partita»: com'era il tavolo, cosa hai fatto, cosa rendeva di più e quante prove si vincevano
        io_, lui = partita.giocatore(umano), partita.avversario_di(umano)
        n_prove = max(len(dati[len(tutte) - 1]["valori"]), 1)
        momenti.append({"turno": partita.turno, "fase": partita.fase.value, "vita": [io_.vita, lui.vita],
                        "mano": [c.nome for c in io_[Zona.MANO]], "mano_avversaria": len(lui[Zona.MANO]),
                        "campo": [_in_campo_breve(c) for c in io_[Zona.CAMPO]],
                        "campo_avversaria": [_in_campo_breve(c) for c in lui[Zona.CAMPO]],
                        "fatto": _testo_comando(partita, umano, comando), "punti_fatto": round(mio),
                        "meglio": _descrizione(partita, umano, meglio) if perdita > 0 else None,
                        "punti_meglio": round(punteggi[migliore]), "prove": n_prove,
                        "vinte_fatto": dati[len(tutte) - 1]["vinte"], "vinte_meglio": dati[migliore]["vinte"],
                        "perse_fatto": dati[len(tutte) - 1]["perse"],
                        "errore": perdita >= SOGLIA_ERRORE,
                        "lezione": LEZIONI.get(_carta_della_mossa(partita, umano, meglio), "") if perdita > 0 else ""})
        if perdita >= SOGLIA_ERRORE:
            carta = _carta_della_mossa(partita, umano, meglio)
            errori.append({"turno": partita.turno, "fase": partita.fase.value,
                           "fatto": _testo_comando(partita, umano, comando),
                           "meglio": _descrizione(partita, umano, meglio),
                           "perdita": round(perdita), "chiave": _chiave(partita, umano, ("comando", comando)),
                           "lezione": LEZIONI.get(carta, "") or LEZIONI.get(_chiave(partita, umano, ("comando", comando)), ""),
                           "mano": [c.nome for c in partita.giocatore(umano)[Zona.MANO]]})
    errori.sort(key=lambda e: -e["perdita"])
    # la svolta: il momento in cui un'altra mossa vinceva più prove della tua (o, se non c'è, l'errore più grosso)
    svolta = max(range(len(momenti)), default=None,
                 key=lambda i: (momenti[i]["vinte_meglio"] - momenti[i]["vinte_fatto"],
                                momenti[i]["punti_meglio"] - momenti[i]["punti_fatto"]))
    if svolta is not None and momenti[svolta]["punti_meglio"] - momenti[svolta]["punti_fatto"] < SOGLIA_ERRORE \
            and momenti[svolta]["vinte_meglio"] <= momenti[svolta]["vinte_fatto"]:
        svolta = None
    return {"decisioni": analizzate, "errori": errori, "non_analizzate": saltate, "momenti": momenti, "svolta": svolta}


def _in_campo_breve(c) -> str:
    """Nome della carta in campo con lo stato che conta per capire il momento."""
    extra = [f"{c.forza_attuale}/{c.costituzione_attuale}" if c.is_creatura else "", "tappata" if c.tappata else ""]
    extra = [x for x in extra if x]
    return c.nome + (f" ({', '.join(extra)})" if extra else "")
