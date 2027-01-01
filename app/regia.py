"""Regia della partita umano contro AI: esegue i comandi, fa agire l'AI quando ha la priorità e salta
in automatico le priorità dell'umano in cui non c'è niente da decidere."""
from app.ai import avversaria, ricerca
from app.commands.esegui import esegui
from app.commands.parser import analizza
from app.engine import azioni, combattimento, mulligan
from app.engine.abilita import analizza_abilita
from app.engine.effetti import bersaglio_legale
from app.engine.stato import PAREGGIO, Fase, Partita
from app.engine.validazione import FASI_PRINCIPALI, puo_attivare, puo_lanciare
from app.engine.zone import Zona

MAX_PASSI = 1000  # protezione contro cicli infiniti


def _ha_un_bersaglio(partita: Partita, carta, ab) -> bool:
    """Un'abilità con bersaglio è usabile solo se ne ha uno legale adesso (Maze of Ith senza attaccanti: no)."""
    if not ab.bersaglio:
        return True
    rif = ([f"giocatore:{g.nome}" for g in partita.giocatori]
           + [f"carta:{c.id}" for g in partita.giocatori for c in g[Zona.CAMPO]] + [f"pila:{o.id}" for o in partita.pila])
    return any(bersaglio_legale(partita, ab.bersaglio, r, carta) for r in rif)


def _utile_adesso(partita: Partita, umano: str, carta, ab) -> bool:
    """Old Man of the Sea può sempre bersagliare anche sé stesso: ci si ferma solo se c'è una creatura avversaria."""
    if ab.tipo == "tappa" and ab.bersaglio == "artefatto":  # Relic Barrier può sempre bersagliare sé stessa: serve altro
        return any(c is not carta and not c.tappata and bersaglio_legale(partita, ab.bersaglio, f"carta:{c.id}", carta)
                   for g in partita.giocatori for c in g[Zona.CAMPO])
    if ab.tipo != "prendi":
        return True
    return any(bersaglio_legale(partita, ab.bersaglio, f"carta:{c.id}", carta)
               for c in partita.avversario_di(umano)[Zona.CAMPO])


def ha_istantanei(partita: Partita, umano: str) -> bool:
    """Ha un istantaneo lanciabile o un'abilità attivabile adesso (con almeno un bersaglio legale)?"""
    g = partita.giocatore(umano)
    return (any(c.is_istantaneo and puo_lanciare(partita, umano, c) is None for c in g[Zona.MANO])
            or any(puo_attivare(partita, umano, c, ab) is None and _ha_un_bersaglio(partita, c, ab)
                   and _utile_adesso(partita, umano, c, ab)
                   for c in g[Zona.CAMPO] for ab in analizza_abilita(c)))


def abilita_del_mantenimento(partita: Partita, umano: str) -> list[str]:
    """Carte con un'abilità «Activate only during your upkeep» (Mirror Universe) attivabile adesso."""
    return [c.nome for c in partita.giocatore(umano)[Zona.CAMPO] for ab in analizza_abilita(c)
            if ab.solo_nel_mantenimento and puo_attivare(partita, umano, c, ab) is None]


def abilita_del_combattimento(partita: Partita, umano: str) -> list[str]:
    """Carte non ancora animate con un'abilità «Activate only during combat» (Jade Statue) attivabile adesso, che
    animate potrebbero attaccare (stappate e in campo dall'inizio del turno)."""
    return [c.nome for c in partita.giocatore(umano)[Zona.CAMPO]
            if not c.animata and not c.tappata and c.entrata_nel_turno != partita.turno
            for ab in analizza_abilita(c) if ab.solo_in_combattimento and puo_attivare(partita, umano, c, ab) is None]


def millstone_con_cima_scoperta(partita: Partita, umano: str) -> bool:
    """Millstone pronto e Field of Dreams in campo: nel mantenimento (tuo o dell'avversaria) vedi la prima carta
    del grimorio e puoi macinarla prima che venga pescata, la tua se non ti serve, la sua se le serve."""
    if not any(c.nome == "Field of Dreams" for g in partita.giocatori for c in g[Zona.CAMPO]):
        return False
    return any(ab.tipo == "macina" and puo_attivare(partita, umano, c, ab) is None
               for c in partita.giocatore(umano)[Zona.CAMPO] for ab in analizza_abilita(c))


def puo_tappare_nel_mantenimento(partita: Partita, umano: str) -> bool:
    """Relic Barrier e Icy Manipulator: il momento giusto è il mantenimento dell'avversario, prima che usi le sue carte.
    Vale solo se ha qualcosa di stappato da tappare."""
    return any(ab.tipo == "tappa" and puo_attivare(partita, umano, c, ab) is None
               and any(not t.tappata and bersaglio_legale(partita, ab.bersaglio, f"carta:{t.id}", c)
                       for t in partita.avversario_di(umano)[Zona.CAMPO])
               for c in partita.giocatore(umano)[Zona.CAMPO] for ab in analizza_abilita(c))


def ha_abilita_del_mantenimento(partita: Partita, umano: str) -> bool:
    """Un'abilità che si può usare solo nel proprio mantenimento (Mirror Universe) ed è attivabile adesso."""
    return any(ab.solo_nel_mantenimento and puo_attivare(partita, umano, c, ab) is None
               for c in partita.giocatore(umano)[Zona.CAMPO] for ab in analizza_abilita(c))


def fork_sulla_tua_magia(partita: Partita, umano: str) -> bool:
    """Hai in cima alla pila una tua magia da copiare e un Fork lanciabile: ci si ferma prima che si risolva."""
    cima = partita.pila[-1]
    if cima.copia or cima.carta.nome == "Fork":
        return False
    return any(c.nome == "Fork" and puo_lanciare(partita, umano, c, [f"pila:{cima.id}"]) is None
               for c in partita.giocatore(umano)[Zona.MANO])


def deve_fermarsi(partita: Partita, umano: str) -> bool:
    """Vedi sotto; in più: le scelte in sospeso dell'umano lo fermano sempre; quello che l'umano ha messo in pila
    si risolve senza chiedergli niente (se l'avversaria risponde, l'umano si ferma sulla sua risposta); un innesco
    dell'avversaria in cima alla pila lo ferma solo se può rispondere."""
    if partita.scelta:
        return partita.scelta.giocatore == umano
    if partita.pila and partita.pila[-1].controllore == umano:
        if fork_sulla_tua_magia(partita, umano):
            return True
        return False  # le tue magie e abilità si risolvono da sole (salvo risposta dell'avversaria)
    if partita.pila and partita.pila[-1].innesco and not ha_istantanei(partita, umano):
        return False
    return _deve_fermarsi(partita, umano)


def _deve_fermarsi(partita: Partita, umano: str) -> bool:
    """L'umano decide quando: c'è qualcosa in pila; è nelle fasi principali del suo turno; deve dichiarare
    attaccanti o bloccanti; i blocchi sono fatti e può ancora lanciare un istantaneo prima dei danni; è nel suo
    mantenimento con un'abilità che si attiva solo lì (Mirror Universe).
    Il resto (mantenimento, pescata, turno dell'AI a pila vuota) scorre da solo."""
    if partita.pila:
        return True
    if combattimento.deve_dichiarare_bloccanti(partita, umano) or combattimento.deve_dichiarare_attaccanti(partita, umano):
        return True
    comb = partita.combattimento
    if (comb and not comb.attaccanti_dichiarati and partita.giocatore_attivo.nome == umano
            and abilita_del_combattimento(partita, umano)):
        return True  # Jade Statue: si anima solo in combattimento, prima di dichiarare gli attaccanti
    if comb and comb.bloccanti_dichiarati and not comb.danni_inflitti and comb.attaccanti:
        return ha_istantanei(partita, umano)
    turno_avversario = partita.giocatore_attivo.nome != umano
    if partita.fase == Fase.MANTENIMENTO and millstone_con_cima_scoperta(partita, umano):
        return True  # Field of Dreams: si vede la carta in cima e la si può macinare prima della pescata
    if turno_avversario and partita.fase == Fase.MANTENIMENTO and puo_tappare_nel_mantenimento(partita, umano):
        return True
    if not turno_avversario and partita.fase == Fase.MANTENIMENTO:
        return bool(abilita_del_mantenimento(partita, umano))
    if (turno_avversario and comb and comb.attaccanti_dichiarati and comb.attaccanti
            and not comb.bloccanti_dichiarati and not comb.attesa_bloccanti):
        return ha_istantanei(partita, umano)  # ti attaccano: prima dei blocchi (es. animare Mishra's Factory)
    if turno_avversario and partita.fase == Fase.FINALE:
        return ha_istantanei(partita, umano)  # fine del turno avversario: Ancestral Recall, Library of Alexandria...
    if partita.fase == Fase.MANTENIMENTO and millstone_con_cima_scoperta(partita, umano):
        return True  # Field of Dreams: si vede la carta in cima e la si può macinare prima della pescata
    if not turno_avversario and partita.fase == Fase.MANTENIMENTO:
        return ha_abilita_del_mantenimento(partita, umano)  # Mirror Universe si usa solo qui
    return partita.giocatore_attivo.nome == umano and partita.fase in FASI_PRINCIPALI


def avanza(partita: Partita, umano: str, ai: str, fino_a_fine_turno: bool = False) -> None:
    with ricerca.risposta():  # l'avversaria risponde entro pochi secondi anche su un PC lento
        _avanza(partita, umano, ai, fino_a_fine_turno)


def _avanza(partita: Partita, umano: str, ai: str, fino_a_fine_turno: bool) -> None:
    turno = partita.turno
    for _ in range(MAX_PASSI):
        if partita.vincitore:
            return
        if mulligan.in_corso(partita):
            if not partita.mulligan[ai].finito:
                avversaria.decidi_mulligan(partita, ai)
                continue
            return  # tocca all'umano
        if partita.scelta:
            if partita.scelta.giocatore != ai:
                return
            avversaria.decidi_scelta(partita, ai)
            continue
        if partita.giocatore_con_priorita.nome == ai:
            from app.ai.lezioni import agisci_da_lezione  # prima le lezioni imparate dai suoi errori (app/memoria.py)
            if not agisci_da_lezione(partita, ai):
                avversaria.agisci(partita, ai)
            continue
        if fino_a_fine_turno and partita.turno == turno:  # fa risolvere anche la pila, senza rispondere
            if combattimento.deve_dichiarare_attaccanti(partita, umano):
                combattimento.dichiara_attaccanti(partita, umano, [])
            azioni.passa_priorita(partita, umano)
            continue
        if deve_fermarsi(partita, umano):
            return
        azioni.passa_priorita(partita, umano)
    raise RuntimeError("la regia non riesce a far avanzare la partita")


def suggerimento(partita: Partita, umano: str) -> str:
    """Cosa può fare l'umano adesso, detto in una riga."""
    if partita.vincitore:
        return "Partita finita pari." if partita.vincitore == PAREGGIO else f"Partita finita: vince {partita.vincitore}."
    if partita.mulligan and not partita.mulligan[umano].finito:
        stato = partita.mulligan[umano]
        if stato.tenuta:
            n = stato.da_mettere_in_fondo
            return f"Scegli {n} {'carta' if n == 1 else 'carte'} da mettere in fondo al mazzo: «in fondo <carta>, <carta>»."
        return "Mano iniziale: «tengo» oppure «mulligan»."
    if partita.scelta and partita.scelta.giocatore == umano:
        if partita.scelta.tipo == "cerca":
            return f"{partita.scelta.dati['fonte']}: scegli una carta dal grimorio con «scelgo <carta>»."
        if partita.scelta.tipo == "scegli":
            return f"{partita.scelta.testo}: «scelgo <carta>»."
        if partita.scelta.tipo == "danni":
            return f"Banding: {partita.scelta.testo}. «danni su <creatura>» o «danni 2 su <creatura>, 1 su <altra>»."
        if partita.scelta.tipo == "sylvan":
            return ("Sylvan Library: peschi due carte in più? Rispondi nel riquadro." if partita.scelta.dati["fase"] == "pesca"
                    else "Sylvan Library: clicca nel riquadro le carte che tieni, poi «Conferma».")
        if partita.scelta.tipo == "chain":
            return partita.scelta.testo
        if partita.scelta.tipo == "salta_turno":
            return f"{partita.scelta.testo} «salto il turno» o «gioco il turno»."
        return f"Scegli: {partita.scelta.testo} «paga» o «non pago»."
    if combattimento.deve_dichiarare_bloccanti(partita, umano):
        nomi = ", ".join(c.nome for c in combattimento.attaccanti_in_campo(partita))
        return f"Ti attaccano con {nomi}: dichiara i bloccanti o «nessun blocco»."
    if combattimento.deve_dichiarare_attaccanti(partita, umano):
        return "Combattimento: «attacca con ...», «attacca con tutto» o «non attacco»."
    if partita.pila:
        cima = partita.pila[-1]
        if cima.controllore != umano:
            return f"{cima.controllore} ha messo in pila {cima.descrizione}: puoi rispondere o passare."
        if fork_sulla_tua_magia(partita, umano):
            return f"{cima.descrizione} è in pila: puoi copiarla con Fork, oppure passa per farla risolvere."
        return f"{cima.descrizione} è in pila: passa per farla risolvere."
    comb = partita.combattimento
    if comb and comb.bloccanti_dichiarati and not comb.danni_inflitti and comb.attaccanti:
        if "primo" in comb.passi_fatti:
            return ("Danni di «attacca per primo» fatti: puoi lanciare un istantaneo o attivare un'abilità "
                    "prima dei danni normali, o passare.")
        return "Blocchi fatti: puoi lanciare un istantaneo o attivare un'abilità prima dei danni, o passare."
    if partita.giocatore_attivo.nome == umano and partita.fase == Fase.MANTENIMENTO:
        if carte := abilita_del_mantenimento(partita, umano):
            return f"Mantenimento: puoi attivare {', '.join(dict.fromkeys(carte))} adesso, oppure «passa» per andare avanti."
    g = partita.giocatore(umano)
    if any(v for k, v in g.riserva.items()):
        from app.engine import mana
        return f"Hai {mana.formatta(g.riserva)} in riserva: usalo in questa fase, alla fine della fase si perde."
    return ""


def esegui_comando(partita: Partita, umano: str, ai: str, testo: str, giudice=None) -> str:
    cmd = analizza(testo)
    if cmd.azione == "fineturno":
        if mulligan.in_corso(partita):
            return "Prima finisci il mulligan. " + suggerimento(partita, umano)
        if partita.giocatore_attivo.nome != umano:
            return "Non è il tuo turno."
        turno = partita.turno
        avanza(partita, umano, ai, fino_a_fine_turno=True)
        fatto = "Turno passato." if partita.turno != turno or partita.vincitore else "Il turno non è ancora finito."
        return " ".join(filter(None, [fatto, suggerimento(partita, umano)]))
    messaggio = esegui(partita, umano, cmd, giudice)
    avanza(partita, umano, ai)
    return " ".join(filter(None, [messaggio, suggerimento(partita, umano)]))
