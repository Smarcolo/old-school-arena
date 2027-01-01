"""Azioni che modificano lo stato. Validano, applicano e scrivono sempre nel registro eventi."""
import re

from app.engine import carte_implementate  # noqa: F401  registra gli effetti delle carte
from app.engine import mana, speciali, statici
from app.engine.effetti import EFFETTI
from app.engine.eventi import Evento
from app.engine.inneschi import Innesco, analizza_inneschi
from app.engine.stato import ORDINE_FASI, PAREGGIO, TIPI_BASE, Carta, Fase, OggettoPila, Partita, Scelta
from app.engine.effetti import bersaglio_legale
from app.engine.validazione import (AzioneIllegale, costo_abilita, costo_di_lancio, da_sacrificare, fonti_di_mana, puo_attivare,
                                    puo_giocare_terra, puo_lanciare, puo_passare, puo_tappare, puo_usare_sogni,
                                    tipo_bersaglio)
from app.engine.arabian_nights import di_arabian_nights
from app.engine.zone import Zona


def _log(partita: Partita, giocatore: str, tipo: str, descrizione: str, **dati) -> None:
    partita.registro.aggiungi(
        Evento(partita.turno, partita.fase.value, giocatore, tipo, descrizione, dati)
    )


def _verifica(motivo: str | None) -> None:
    if motivo:
        raise AzioneIllegale(motivo)


def trova_in_zona(partita: Partita, giocatore: str, zona: Zona, nome: str) -> Carta | None:
    """Trova per nome o id. Con più copie preferisce quelle stappate."""
    nome = nome.strip().lower()
    candidate = [c for c in partita.giocatore(giocatore)[zona] if c.nome.lower() == nome or c.id == nome]
    candidate.sort(key=lambda c: c.tappata)
    return candidate[0] if candidate else None


def pesca(partita: Partita, giocatore: str, quante: int = 1) -> list[Carta]:
    g = partita.giocatore(giocatore)
    pescate = []
    for _ in range(quante):
        if not g[Zona.GRIMORIO]:
            # 93/94: chi deve pescare da un grimorio vuoto perde (al controllo successivo, vedi controlla_sconfitte)
            if not g.pescato_da_vuoto:
                _log(partita, giocatore, "grimorio_vuoto", f"{giocatore} non può pescare: grimorio vuoto")
            g.pescato_da_vuoto = True
            break
        carta = g[Zona.GRIMORIO].pop()
        carta.pescata_nel_turno = partita.turno
        carta.nota_in_cima = False
        g[Zona.MANO].append(carta)
        pescate.append(carta)
    _log(partita, giocatore, "pesca", f"{giocatore} pesca {len(pescate)} carta/e")
    _inneschi_pescata_avversario(partita, giocatore, len(pescate))
    return pescate


def _inneschi_pescata_avversario(partita: Partita, giocatore: str, quante: int) -> None:
    """«Whenever an opponent draws a card» (Underworld Dreams): un innesco per ogni carta pescata; «that player» è
    chi ha pescato, anche fuori dal suo turno (Ancestral Recall alla fine del tuo turno)."""
    for g in partita.giocatori:
        if g.nome == giocatore:
            continue
        for carta in list(g[Zona.CAMPO]):
            for innesco in analizza_inneschi(carta):
                if innesco.momento == "pesca_avversario":
                    for _ in range(quante):
                        _metti_innesco(partita, g.nome, carta, innesco, quel_giocatore=giocatore)


def _entra_in_campo(partita: Partita, giocatore: str, carta: Carta) -> None:
    carta.entrata_nel_turno = partita.turno
    carta.tappata = speciali.entra_tappata(carta)  # Nevinyrral's Disk
    partita.giocatore(giocatore)[Zona.CAMPO].append(carta)
    carta.segnalini = speciali.segnalini_iniziali(carta)
    carta.sogni = speciali.sogni_iniziali(carta)  # Rasputin Dreamweaver
    statici.aggiorna(partita)
    for innesco in analizza_inneschi(carta):
        if innesco.momento == "entra":
            _metti_innesco(partita, giocatore, carta, innesco)
    if carta.is_terra:  # Ankh of Mishra: «Whenever a land enters the battlefield»
        for g in partita.giocatori:
            for permanente in list(g[Zona.CAMPO]):
                for innesco in analizza_inneschi(permanente):
                    if innesco.momento == "terra_entra":
                        _metti_innesco(partita, g.nome, permanente, innesco, quel_giocatore=giocatore)


def danni_per_una_terra(partita: Partita, giocatore: str) -> int:
    """Quanta vita perde `giocatore` se mette in campo una terra adesso (Ankh of Mishra, di chiunque sia)."""
    totale = 0
    for g in partita.giocatori:
        for permanente in g[Zona.CAMPO]:
            for innesco in analizza_inneschi(permanente):
                if innesco.momento == "terra_entra" and innesco.effetto == "danno_quel_giocatore":
                    totale += innesco.n
                elif innesco.momento == "terra_entra" and innesco.effetto in ("danno_te", "perdi_vita") \
                        and g.nome == giocatore:
                    totale += innesco.n
    return totale


# --- Abilità innescate -------------------------------------------------------------------------

def _metti_innesco(partita: Partita, controllore: str, carta: Carta, innesco, quel_giocatore: str = "",
                   bersagli: list[str] | None = None) -> None:
    partita.pila.append(OggettoPila(carta, controllore, list(bersagli or []), innesco=innesco,
                                    giocatore_del_turno=quel_giocatore or partita.giocatore_attivo.nome))
    partita.passaggi = 0
    _log(partita, controllore, "innesco", f"Si innesca {carta.nome}: {innesco.testo}", carta=carta.id)


def _inneschi_paralisi(partita: Partita) -> None:
    """Paralyze: nel mantenimento di chi controlla la creatura incantata (tappata), quel giocatore può pagare {4}
    per stapparla. L'innesco è di chi controlla l'aura, la scelta di chi controlla la creatura."""
    attivo = partita.giocatore_attivo
    for creatura in attivo[Zona.CAMPO]:
        if not (creatura.is_creatura and creatura.tappata):
            continue
        for controllore, aura in speciali.aure_su(partita, creatura, speciali.PARALISI[2]):
            innesco = Innesco(speciali.PARALISI[2], "mantenimento", "ogni", "stappa_incantata_se_paga", costo="{4}")
            _metti_innesco(partita, controllore, aura, innesco, quel_giocatore=attivo.nome)


def diventa_tappata(partita: Partita, carta: Carta) -> None:
    """Tappa un permanente. Kudzu: «When enchanted land becomes tapped» mette in pila l'innesco (di chi controlla
    l'aura) con la terra come riferimento. City of Brass fa danno a chi la controlla, chiunque l'abbia tappata
    (anche l'Icy Manipulator avversario)."""
    if carta.tappata:
        return
    carta.tappata = True
    if (danno := mana.danno_da_tappata(carta)) and (dove := partita.trova_in_campo(carta.id)):
        # la sconfitta arriva al prossimo controllo (anche a metà pagamento di una magia: non la interrompe)
        modifica_vita(partita, dove[0].nome, -danno, f"(danni da {carta.nome})", danno=True, fonte=carta)
    if not carta.is_terra:
        return
    for g in partita.giocatori:
        for aura in list(g[Zona.CAMPO]):
            if aura.attaccata_a == carta.id and speciali.ha_riga(aura, speciali.KUDZU):
                _metti_innesco(partita, g.nome, aura, Innesco(speciali.KUDZU, "tappata", "ogni", "kudzu"),
                               bersagli=[f"carta:{carta.id}"])
            elif aura.attaccata_a == carta.id and speciali.ha_riga(aura, speciali.BLIGHT):
                _metti_innesco(partita, g.nome, aura, Innesco(speciali.BLIGHT, "tappata", "ogni", "blight"),
                               bersagli=[f"carta:{carta.id}"])
            elif aura.attaccata_a == carta.id and (n := speciali.danni_veleno(aura)):
                # Psychic Venom: «that land's controller» = chi la controlla adesso (anche se poi la terra sparisce)
                controllore = partita.trova_in_campo(carta.id)[0].nome
                _metti_innesco(partita, g.nome, aura, Innesco(
                    f"{carta.nome} si è tappata: {aura.nome} fa {n} danni a {controllore}", "tappata", "ogni",
                    "veleno_terra", n), quel_giocatore=controllore)


def _inneschi_sopra(partita: Partita, prima: int) -> None:
    """La magia o abilità appena messa in pila va sotto gli inneschi nati mentre si pagava (Kudzu su una terra
    tappata per mana): quelli si risolvono prima."""
    if len(partita.pila) - 1 > prima:
        partita.pila.insert(prima, partita.pila.pop())


def inneschi_di_lancio(partita: Partita, carta: Carta) -> None:
    """Sol'kanar: «Whenever a player casts a black spell» (uno per colore della magia). Nether Void: «Whenever a
    player casts a spell, counter it unless that player pays {3}» (la magia è in cima alla pila)."""
    magia = partita.pila[-1] if partita.pila and partita.pila[-1].carta is carta else None
    if magia is not None:
        for g in partita.giocatori:
            for vuoto in speciali.vuoti_del_nulla(partita):
                if vuoto in g[Zona.CAMPO]:
                    _metti_innesco(partita, g.nome, vuoto, Innesco(speciali.NETHER_VOID, "lancio", "ogni",
                                                                   "nether_void", costo="{3}"),
                                   quel_giocatore=magia.controllore, bersagli=[f"pila:{magia.id}"])
    for colore in set(carta.colori):
        for g in partita.giocatori:
            for permanente in list(g[Zona.CAMPO]):
                for innesco in analizza_inneschi(permanente):
                    if innesco.momento == f"magia_{colore}":
                        _metti_innesco(partita, g.nome, permanente, innesco)


def metti_inneschi(partita: Partita, momento: str) -> None:
    """Mette in pila gli inneschi di quel momento: prima quelli del giocatore attivo, poi dell'altro
    (così quelli dell'altro si risolvono per primi)."""
    attivo = partita.giocatore_attivo.nome
    for g in sorted(partita.giocatori, key=lambda x: x.nome != attivo):
        for carta in list(g[Zona.CAMPO]):
            for innesco in analizza_inneschi(carta):
                if (innesco.momento != momento or (innesco.se_stappata and carta.tappata)
                        or (innesco.se_tappata and not carta.tappata)):
                    continue
                if (innesco.chi == "tuo" and g.nome != attivo) or (innesco.chi == "avversario" and g.nome == attivo):
                    continue
                if innesco.effetto == "sogno" and not getattr(carta, "stappata_a_inizio_turno", False):
                    continue  # Rasputin: «if NAME started the turn untapped»
                _metti_innesco(partita, g.nome, carta, innesco)
    if momento == "mantenimento":  # Energy Flux: ogni artefatto di chi è di turno ha «sacrifice unless you pay {2}»
        for flusso in speciali.flussi_di_energia(partita):
            for artefatto in [c for c in partita.giocatore_attivo[Zona.CAMPO] if "Artifact" in c.tipo_attuale]:
                _metti_innesco(partita, attivo, artefatto, Innesco(
                    f"{flusso.nome}: sacrifica {artefatto.nome} se non paghi {{2}}", "mantenimento", "tuo",
                    "sacrifica_salvo_paga", costo="{2}"))
    partita.priorita = partita.attivo


def _schiudi_le_uova(partita: Partita) -> None:
    """Rukh Egg: all'inizio della fase finale ogni uovo morto prima mette in pila il suo innesco ritardato. Vale anche
    se nel frattempo l'uovo ha lasciato il cimitero; se muore durante la fase finale si aspetta la prossima."""
    uova, partita.uova_schiuse = partita.uova_schiuse, ()
    attivo = partita.giocatore_attivo.nome
    for chi, uovo in sorted(uova, key=lambda u: u[0] != attivo):  # prima quelle del giocatore attivo
        _metti_innesco(partita, chi, uovo, Innesco("Create a 4/4 red Bird creature token with flying.", "finale",
                                                   "ogni", "nasce_il_rukh"))


def moneta(partita: Partita, chi: str, fonte: str, chiama: bool = True) -> bool:
    """Lancio di una moneta col dado della partita (`partita.rng`): True = testa, cioè lancio vinto. L'evento «moneta» ha
    l'esito, che il tavolo mostra."""
    testa = partita.rng.random() < 0.5
    esito = "testa" if testa else "croce"
    vinto = f": {'vinto' if testa else 'perso'}" if chiama else ""
    _log(partita, chi, "moneta", f"{fonte}: {chi} lancia la moneta, {esito}{vinto}", testa=testa, fonte=fonte, vale=chiama)
    return testa


def _risolvi_innesco(partita: Partita, oggetto: OggettoPila) -> None:
    inn, carta, chi = oggetto.innesco, oggetto.carta, oggetto.controllore
    quel_giocatore = oggetto.giocatore_del_turno or chi
    in_campo = partita.trova_in_campo(carta.id) is not None
    if inn.se_stappata and (not in_campo or carta.tappata):
        _log(partita, chi, "neutralizzata", f"{carta.nome} non è stappata: l'innesco non ha effetto")
        return
    if inn.se_tappata and (not in_campo or not carta.tappata):
        _log(partita, chi, "neutralizzata", f"{carta.nome} non è tappata: l'innesco non ha effetto")
        return
    mano = len(partita.giocatore(quel_giocatore)[Zona.MANO])
    match inn.effetto:
        case "danno_te":
            modifica_vita(partita, chi, -inn.n, f"(danni da {carta.nome})", danno=True, fonte=carta)
        case "danno_quel_giocatore":
            danni_a_giocatore(partita, carta, quel_giocatore, inn.n)
        case "danno_paludi":  # Karma
            paludi = sum(1 for c in partita.giocatore(quel_giocatore)[Zona.CAMPO]
                         if c.is_terra and "Swamp" in c.tipo_attuale.split())
            danni_a_giocatore(partita, carta, quel_giocatore, paludi)
        case "moneta_attacco" | "moneta_blocco":  # Mijae Djinn, Ydwen Efreet
            from app.engine.combattimento import esce_dal_combattimento
            if not moneta(partita, chi, carta.nome) and in_campo:
                esce_dal_combattimento(partita, carta, libera_i_bloccati=inn.effetto == "moneta_blocco")
                _log(partita, chi, "fuori_combattimento", f"{carta.nome} esce dal combattimento", carta=carta.id)
                if inn.effetto == "moneta_attacco" and not carta.tappata:
                    diventa_tappata(partita, carta)
        case "perdi_vita":
            modifica_vita(partita, chi, -inn.n, f"({carta.nome})")
        case "veleno":
            g = partita.giocatore(quel_giocatore)
            g.veleno += inn.n
            _log(partita, quel_giocatore, "veleno",
                 f"{quel_giocatore} riceve {inn.n} {'segnalino' if inn.n == 1 else 'segnalini'} veleno da {carta.nome} "
                 f"(ora {g.veleno})", carta=carta.id)
        case "guadagna_vita":
            modifica_vita(partita, chi, inn.n, f"({carta.nome})")
        case "danno_mano_meno" | "danno_meno_mano":
            x = max(0, mano - inn.n if inn.effetto == "danno_mano_meno" else inn.n - mano)
            if x:
                modifica_vita(partita, quel_giocatore, -x, f"(danni da {carta.nome})", danno=True, fonte=carta)
            else:
                _log(partita, chi, "risolve", f"{carta.nome} non infligge danni")
        case "vita_mano_meno":
            x = max(0, len(partita.giocatore(chi)[Zona.MANO]) - inn.n)
            if x:
                modifica_vita(partita, chi, x, f"({carta.nome})")
        case "pesca_quel_giocatore":
            pesca(partita, quel_giocatore)
        case "pesca_tu":
            pesca(partita, chi)
        case "sylvan":
            if chi in partita.scelte_manuali:
                dati = {"fase": "pesca", "fonte": "Sylvan Library", "testo_carta": carta.testo}
                if _sylvan_da_chiedere(partita, chi):  # «you may draw»: si chiede solo se pescare può far male
                    partita.scelta = Scelta(chi, testo="Sylvan Library: peschi due carte in più?", tipo="sylvan",
                                            dati=dati)
                else:  # pescare conviene sempre (le carte si possono rimettere): subito le carte pescate
                    _sylvan_pesca(partita, chi, dati)
                return
            if _sylvan_ai_pesca(partita, chi):  # «you may draw»: non se così perde
                pesca(partita, chi, 2)
                carte_implementate.continua_sylvan(partita, chi, 0, ())
        case "segnalino_su_se":
            if in_campo:
                carta.segnalini += 1
                _log(partita, chi, "segnalino", f"{carta.nome} prende un segnalino +1/+1", carta=carta.id)
        case "sacrifica":
            if in_campo:
                distruggi(partita, carta, "(sacrificata)", rigenerabile=False, sacrificio=True)
        case "affonda":  # War Barge ha lasciato il campo: la creatura affonda con lei
            if creatura := partita.risolvi_bersaglio(oggetto.bersagli[0]):
                distruggi(partita, creatura, f"({carta.nome} ha lasciato il campo)", rigenerabile=False)
        case "scarta_caso":
            scarta_a_caso(partita, quel_giocatore, 1, f"({carta.nome})", causato_da=chi)
        case "aggiungi_incolore":
            aggiungi_mana(partita, chi, "C", inn.n, f"({carta.nome})")
        case "abisso":
            creature = [c for c in partita.giocatore(quel_giocatore)[Zona.CAMPO]
                        if c.is_creatura and "Artifact" not in c.tipo_attuale]
            scegli_o_decidi(partita, quel_giocatore, carta.nome, "distruggi", creature,
                            f"{carta.nome}: scegli una tua creatura non artefatto da distruggere")
        case "erhnam":
            avversario = partita.avversario_di(chi).nome
            creature = [c for c in partita.giocatore(avversario)[Zona.CAMPO]
                        if c.is_creatura and "Wall" not in c.tipo_attuale and not c.protetta_da(carta)]
            scegli_o_decidi(partita, chi, carta.nome, "passaforeste", creature,
                            f"{carta.nome}: scegli una creatura avversaria che ottiene passa-foreste")
        case "stappa_incantata_se_paga":  # Paralyze: decide chi controlla la creatura
            creatura = partita.trova_in_campo(carta.attaccata_a or "")
            if in_campo and creatura and creatura[1].tappata:
                partita.scelta = Scelta(quel_giocatore, oggetto, inn.costo,
                                        f"pagare {inn.costo} per stappare {creatura[1].nome} ({carta.nome})?")
                _log(partita, quel_giocatore, "scelta", f"{quel_giocatore} può pagare {inn.costo} per stappare "
                                                         f"{creatura[1].nome}")
        case "stappa_se_paga":  # Mana Vault: «you may pay {4}. If you do, untap»
            if in_campo and carta.tappata:
                partita.scelta = Scelta(chi, oggetto, inn.costo, f"pagare {inn.costo} per stappare {carta.nome}?")
                _log(partita, chi, "scelta", f"{chi} può pagare {inn.costo} per stappare {carta.nome}")
        case "sogno":  # Rasputin Dreamweaver: un segnalino sogno, al massimo sette
            if in_campo:
                massimo = speciali.massimo_sogni(carta)
                carta.sogni = carta.sogni + 1 if massimo is None else min(massimo, carta.sogni + 1)
                _log(partita, chi, "segnalino", f"{carta.nome} prende un segnalino sogno (ora {carta.sogni})",
                     carta=carta.id)
        case "uovo_di_rukh":  # innesco ritardato: il Bird arriva «at the beginning of the next end step»
            partita.uova_schiuse = (*partita.uova_schiuse, (chi, carta))
            _log(partita, chi, "uovo", f"{carta.nome}: all'inizio della prossima fase finale {chi} avrà un Rukh 4/4 "
                                       f"volante", carta=carta.id)
        case "nasce_il_rukh":
            # il testo di oggi dice «Bird»; sulla carta del 1993 la pedina si chiama Rukh, e così la mostra il tavolo
            uccello = Carta("Rukh", "Creature — Bird", "", 4, 4, "Flying", proprietario=chi, pedina=True,
                            colori_pedina="R")
            _log(partita, chi, "pedina", f"{carta.nome} crea una pedina Rukh rossa 4/4 volante per {chi}",
                 carta=uccello.id, schiuso=True)
            _entra_in_campo(partita, chi, uccello)
        case "urlo":
            _urlo(partita, oggetto)
        case "kudzu":
            _kudzu(partita, oggetto)
        case "blight":  # «When enchanted land becomes tapped, destroy it.»
            trovata = partita.trova_in_campo(oggetto.bersagli[0].removeprefix("carta:")) if oggetto.bersagli else None
            if trovata:
                distruggi(partita, trovata[1], f"({carta.nome})")
            else:
                _log(partita, chi, "neutralizzata", f"{carta.nome}: la terra non è più in campo")
        case "veleno_terra":  # Psychic Venom: i danni arrivano anche se nel frattempo l'aura o la terra se ne vanno
            danni_a_giocatore(partita, carta, quel_giocatore, inn.n)
        case "nether_void":
            _nether_void(partita, oggetto)
        case "vermi":
            if in_campo:
                altro = partita.avversario_di(quel_giocatore).nome
                continua_vermi(partita, carta.id, [quel_giocatore, altro])
        case "orde_salvo_paga":  # Demonic Hordes: anche se non è più in campo si paga o si sacrifica una terra
            partita.scelta = Scelta(chi, oggetto, inn.costo, f"pagare {inn.costo} per {carta.nome}? Se non paghi, "
                                                             "si tappa e sacrifichi una terra scelta dall'avversario")
            _log(partita, chi, "scelta", f"{chi} deve scegliere: pagare {inn.costo} o tappare {carta.nome} e "
                                          "sacrificare una terra")
        case "sacrifica_salvo_paga" | "danno_te_salvo_paga":
            if inn.effetto == "sacrifica_salvo_paga" and not in_campo:
                return
            cosa = "sacrificare" if inn.effetto == "sacrifica_salvo_paga" else f"subire {inn.n} danni"
            partita.scelta = Scelta(chi, oggetto, inn.costo, f"pagare {inn.costo} per {carta.nome} o {cosa}?")
            _log(partita, chi, "scelta", f"{chi} deve scegliere: pagare {inn.costo} o {cosa}")


ALL_HALLOWS_EVE = re.compile(r"^At the beginning of your upkeep, if (?P<nome>.+) is (?:exiled|removed from the game) with "
                             r"a scream counter on it, remove a scream counter from it\. If there are no more scream "
                             r"counters on it, put it into your graveyard and each player returns all creature cards "
                             r"from (?:their|his or her) graveyard to the battlefield\.$")


def riga_urlo(carta: Carta) -> str | None:
    """All Hallow's Eve: la riga del mantenimento (vale mentre la carta è rimossa dal gioco con segnalini urlo)."""
    return next((r.strip() for r in carta.testo.splitlines() if ALL_HALLOWS_EVE.match(r.strip())), None)


def _inneschi_dalle_rimosse(partita: Partita) -> None:
    """All Hallow's Eve rimossa dal gioco con segnalini urlo: nel mantenimento di chi la possiede va in pila."""
    attivo = partita.giocatore_attivo
    for carta in list(attivo[Zona.RIMOSSE]):
        if getattr(carta, "urla", 0) > 0 and (riga := riga_urlo(carta)):
            _metti_innesco(partita, attivo.nome, carta, Innesco(riga, "mantenimento", "tuo", "urlo"))
    partita.priorita = partita.attivo


def _urlo(partita: Partita, oggetto: OggettoPila) -> None:
    """Toglie un segnalino urlo; finiti i segnalini All Hallow's Eve va nel cimitero e ogni giocatore rimette in campo
    tutte le carte creatura del suo cimitero (sotto il suo controllo)."""
    carta, chi = oggetto.carta, oggetto.controllore
    g = partita.giocatore(chi)
    if carta not in g[Zona.RIMOSSE] or carta.urla <= 0:
        return
    carta.urla -= 1
    if carta.urla:
        _log(partita, chi, "segnalino", f"{carta.nome}: tolto un segnalino urlo (ne resta {carta.urla})", carta=carta.id)
        return
    g[Zona.RIMOSSE].remove(carta)
    g[Zona.CIMITERO].append(carta)
    riesumate = [c.id for h in partita.giocatori for c in h[Zona.CIMITERO] if "Creature" in c.tipo]
    _log(partita, chi, "risolve", f"{carta.nome}: niente più segnalini urlo, va nel cimitero e tutte le creature dei "
                                  "cimiteri tornano in campo", carta=carta.id, riesumate=riesumate, fonte=carta.nome)
    for giocatore in partita.giocatori:
        for creatura in [c for c in giocatore[Zona.CIMITERO] if "Creature" in c.tipo]:
            giocatore[Zona.CIMITERO].remove(creatura)
            creatura.proprietario = creatura.proprietario or giocatore.nome
            _log(partita, giocatore.nome, "in_campo", f"{creatura.nome} torna in campo ({carta.nome})", carta=creatura.id)
            _entra_in_campo(partita, giocatore.nome, creatura)


def _kudzu(partita: Partita, oggetto: OggettoPila) -> None:
    """Kudzu: distrugge la terra tappata; chi la controllava può spostare l'aura su una terra a sua scelta (l'umano
    con una Scelta "scegli", anche «nessuna»; l'AI con avversaria.terra_per_kudzu). Senza spostamento, l'aura va al
    cimitero con le azioni di stato."""
    aura, chi = oggetto.carta, oggetto.controllore
    trovata = partita.trova_in_campo(oggetto.bersagli[0].removeprefix("carta:")) if oggetto.bersagli else None
    if trovata is None:
        _log(partita, chi, "neutralizzata", f"{aura.nome}: la terra non è più in campo")
        return
    controllore, terra = trovata[0].nome, trovata[1]
    distruggi(partita, terra, f"({aura.nome})")
    if partita.trova_in_campo(aura.id) is None or partita.trova_in_campo(terra.id) is not None:
        return
    terre = [(g.nome, c) for g in partita.giocatori for c in g[Zona.CAMPO] if c.is_terra and not c.protetta_da(aura)]
    if not terre:
        return
    if controllore in partita.scelte_manuali:
        carte = {c.id: f"{c.nome} (" + ("tua" if nome == controllore else "di " + nome) + ")" for nome, c in terre}
        carte["nessuna"] = f"Nessuna: {aura.nome} va al cimitero"
        partita.scelta = Scelta(controllore, testo=f"{aura.nome}: su quale terra lo sposti?", tipo="scegli",
                                dati={"carte": carte, "fonte": aura.nome, "azione": f"kudzu:{aura.id}"})
        return
    from app.ai.avversaria import terra_per_kudzu
    if (nuova := terra_per_kudzu(partita, controllore, [c for _, c in terre])) is not None:
        _applica_scelta(partita, controllore, f"kudzu:{aura.id}", nuova, aura.nome)


def _nether_void(partita: Partita, oggetto: OggettoPila) -> None:
    """Nether Void: la magia si neutralizza se chi l'ha lanciata non paga {3}. Se non può pagare non si chiede."""
    id_magia = oggetto.bersagli[0].removeprefix("pila:") if oggetto.bersagli else ""
    magia = next((o for o in partita.pila if o.id == id_magia), None)
    if magia is None:
        _log(partita, oggetto.controllore, "neutralizzata", f"{oggetto.carta.nome}: la magia non è più in pila")
        return
    chi = magia.controllore
    costo = oggetto.innesco.costo or "{3}"
    partita.scelta = Scelta(chi, magia, costo, f"pagare {costo} perché {oggetto.carta.nome} non neutralizzi "
                                               f"{magia.carta.nome}?", dati={"seguito": ("nether_void", magia.id)})
    if not puo_pagare_scelta(partita):  # (il mana di chi deve pagare si conta solo con la scelta aperta)
        partita.scelta = None
        _log(partita, chi, "non_paga", f"{chi} non può pagare {costo}")
        neutralizza(partita, magia, oggetto.carta.nome)
        return
    _log(partita, chi, "scelta", f"{chi} può pagare {costo} perché {magia.carta.nome} non sia neutralizzata")


def continua_nether_void(partita: Partita, id_magia: str, paga: bool) -> None:
    magia = next((o for o in partita.pila if o.id == id_magia), None)
    if not paga and magia is not None:
        neutralizza(partita, magia, "Nether Void")


VITA_VERMI = 5


def opzioni_vermi(partita: Partita, giocatore: str, vermi: Carta) -> dict[str, str]:
    opzioni = {}
    if sum(1 for c in partita.giocatore(giocatore)[Zona.CAMPO] if c.is_terra) >= 2:
        opzioni[f"vermi_terre:{vermi.id}"] = f"Sacrifichi due terre e {vermi.nome} viene distrutto"
    opzioni[f"vermi_danni:{vermi.id}"] = f"Subisci {VITA_VERMI} danni e {vermi.nome} viene distrutto"
    opzioni["nessuna"] = f"Niente: {vermi.nome} resta in campo"
    return opzioni


def continua_vermi(partita: Partita, id_vermi: str, giocatori: list[str]) -> None:
    """Worms of the Earth nel mantenimento: «any player may sacrifice two lands of their choice or have Worms of the
    Earth deal 5 damage to that player. If a player does either, destroy Worms of the Earth.» Si chiede a un
    giocatore alla volta, prima chi è di turno; l'umano con una Scelta "scegli", l'AI con avversaria.decidi_vermi."""
    trovato = partita.trova_in_campo(id_vermi)
    if partita.scelta or trovato is None:
        return
    vermi = trovato[1]
    for i, nome in enumerate(giocatori):
        if nome in partita.scelte_manuali:
            partita.scelta = Scelta(nome, testo=f"{vermi.nome}: sacrifichi due terre o subisci {VITA_VERMI} danni per "
                                                f"distruggerlo?", tipo="scegli",
                                    dati={"carte": opzioni_vermi(partita, nome, vermi), "fonte": vermi.nome,
                                          "azione": "vermi", "seguito": ("vermi", id_vermi, giocatori[i + 1:])})
            return
        from app.ai.avversaria import decidi_vermi
        if (scelta := decidi_vermi(partita, nome, vermi)) and f"{scelta}:{vermi.id}" in opzioni_vermi(partita, nome, vermi):
            _applica_scelta(partita, nome, scelta, vermi, vermi.nome)
            return
        _log(partita, nome, "nulla", f"{nome} lascia {vermi.nome} in campo")


def vermi_sacrifica(partita: Partita, giocatore: str, id_vermi: str, quante: int) -> None:
    """Worms of the Earth: le due terre si sacrificano una alla volta, poi i Worms vengono distrutti."""
    terre = [c for c in partita.giocatore(giocatore)[Zona.CAMPO] if c.is_terra]
    if quante <= 0 or not terre:
        if trovato := partita.trova_in_campo(id_vermi):
            distruggi(partita, trovato[1], f"({giocatore} ha sacrificato due terre)")
        return
    scegli_o_decidi(partita, giocatore, "Worms of the Earth", "sacrifica", terre,
                    f"Worms of the Earth: scegli una terra da sacrificare (ancora {quante})",
                    seguito=("vermi_sacrifica", giocatore, id_vermi, quante - 1))


def _orde_non_pagate(partita: Partita, giocatore: str, orde: Carta) -> None:
    """Demonic Hordes senza {B}{B}{B}: si tappa e l'avversario sceglie una terra di chi la controlla da sacrificare."""
    if partita.trova_in_campo(orde.id):
        diventa_tappata(partita, orde)
        _log(partita, giocatore, "tappa", f"{orde.nome} si tappa", carta=orde.id)
    terre = [c for c in partita.giocatore(giocatore)[Zona.CAMPO] if c.is_terra]
    avversario = partita.avversario_di(giocatore).nome
    scegli_o_decidi(partita, avversario, orde.nome, "sacrifica_scelta_avversario", terre,
                    f"{orde.nome}: scegli quale terra di {giocatore} va sacrificata")


def rispondi_scelta(partita: Partita, giocatore: str, paga: bool) -> None:
    scelta = partita.scelta
    if scelta is None:
        raise AzioneIllegale("non c'è nessuna scelta in sospeso")
    if scelta.tipo != "paga":
        raise AzioneIllegale("ora non c'è niente da pagare: " + (scelta.testo or "c'è un'altra scelta in sospeso"))
    if scelta.giocatore != giocatore:
        raise AzioneIllegale(f"tocca a {scelta.giocatore} scegliere")
    g = partita.giocatore(giocatore)
    oggetto = scelta.oggetto
    seguito = scelta.dati.get("seguito")  # pagamento chiesto da un effetto (Transmute Artifact): lo riprende
    if paga:
        costo = mana.analizza_costo(scelta.costo)
        piano = mana.piano_pagamento(g.riserva, fonti_di_mana(partita, giocatore), costo)
        if piano is None:
            raise AzioneIllegale(f"non hai abbastanza mana per pagare {scelta.costo}")
        for fonte, colore in piano:
            tappa(partita, giocatore, fonte.carta, colore)
        g.riserva = mana.paga(g.riserva, costo)
        _log(partita, giocatore, "paga", f"{giocatore} paga {scelta.costo} per {oggetto.carta.nome}")
        if oggetto.innesco and oggetto.innesco.effetto == "stappa_se_paga" and partita.trova_in_campo(oggetto.carta.id):
            oggetto.carta.tappata = False
            _log(partita, giocatore, "stappa", f"{oggetto.carta.nome} si stappa")
        if (oggetto.innesco and oggetto.innesco.effetto == "stappa_incantata_se_paga"
                and (creatura := partita.trova_in_campo(oggetto.carta.attaccata_a or ""))):
            creatura[1].tappata = False
            _log(partita, giocatore, "stappa", f"{creatura[1].nome} si stappa")
    orde = False
    if not paga:
        _log(partita, giocatore, "non_paga", f"{giocatore} non paga per {oggetto.carta.nome}")
        if seguito or oggetto.innesco.effetto in ("stappa_se_paga", "stappa_incantata_se_paga"):
            pass
        elif oggetto.innesco.effetto == "orde_salvo_paga":
            orde = True  # dopo aver chiuso questa scelta: può aprirne un'altra (la terra la sceglie l'avversario)
        elif oggetto.innesco.effetto == "sacrifica_salvo_paga":
            distruggi(partita, oggetto.carta, "(sacrificata)", rigenerabile=False, sacrificio=True)
        else:
            modifica_vita(partita, giocatore, -oggetto.innesco.n, f"(danni da {oggetto.carta.nome})", danno=True,
                          fonte=oggetto.carta)
    partita.scelta = None
    if seguito:
        _riprendi(partita, (*seguito, paga))
    if orde:
        _orde_non_pagate(partita, giocatore, oggetto.carta)
    azioni_di_stato(partita)
    partita.priorita = partita.attivo
    partita.passaggi = 0


def puo_pagare_scelta(partita: Partita) -> bool:
    s = partita.scelta
    if s is None:
        return False
    g = partita.giocatore(s.giocatore)
    return mana.piano_pagamento(g.riserva, fonti_di_mana(partita, s.giocatore), mana.analizza_costo(s.costo)) is not None


def gioca_terra(partita: Partita, giocatore: str, carta: Carta) -> None:
    _verifica(puo_giocare_terra(partita, giocatore, carta))
    g = partita.giocatore(giocatore)
    g[Zona.MANO].remove(carta)
    _entra_in_campo(partita, giocatore, carta)
    g.terre_giocate_nel_turno += 1
    partita.passaggi = 0
    _log(partita, giocatore, "terra", f"{giocatore} gioca {carta.nome}", carta=carta.id)


def tappa(partita: Partita, giocatore: str, carta: Carta, colore: str | None = None) -> None:
    """Tappa un permanente. Se ha un'abilità di mana, il mana va nella riserva (abilità di mana: niente pila);
    `colore` sceglie tra le opzioni della fonte (di default la prima). Black Lotus si sacrifica, City of Brass fa
    1 danno a chi la tappa."""
    fonte = mana.fonte_in_partita(carta, partita.avversario_di(giocatore)[Zona.CAMPO])
    if fonte and fonte.sogno:  # Rasputin: «Remove a dream counter: Add {C}.» Non si tappa
        _verifica(puo_usare_sogni(partita, giocatore, carta))
        if colore and colore != "C":
            raise AzioneIllegale(f"{carta.nome} produce solo {{C}}")
        carta.sogni -= 1
        riserva = partita.giocatore(giocatore).riserva
        riserva["C"] = riserva.get("C", 0) + 1
        _log(partita, giocatore, "mana", f"{giocatore} toglie un segnalino sogno da {carta.nome} per {{C}} "
                                         f"(ne restano {carta.sogni})", carta=carta.id)
        return
    _verifica(puo_tappare(partita, giocatore, carta))
    if fonte and colore and colore not in fonte.colori:
        raise AzioneIllegale(f"{carta.nome} non produce {{{colore}}}")
    diventa_tappata(partita, carta)
    if not fonte:
        _log(partita, giocatore, "tappa", f"{giocatore} tappa {carta.nome}", carta=carta.id)
        return
    colore = colore or fonte.colori[0]
    riserva = partita.giocatore(giocatore).riserva
    chiave = "A" if fonte.solo_artefatti else colore  # Mishra's Workshop: mana solo per le magie artefatto
    riserva[chiave] = riserva.get(chiave, 0) + fonte.quantita
    _log(partita, giocatore, "mana", f"{giocatore} tappa {carta.nome} per {('{' + colore + '}') * fonte.quantita}",
         carta=carta.id)
    if fonte.sacrifica:
        distruggi(partita, carta, "(sacrificata)", rigenerabile=False, sacrificio=True)
    if danno := fonte.danno - mana.danno_da_tappata(carta):  # Elves of Deep Shadow; City of Brass in diventa_tappata
        modifica_vita(partita, giocatore, -danno, f"(danni da {carta.nome})", danno=True, fonte=carta)


def colori_che_servono(g, esclusa: Carta | None = None) -> str:
    """I colori delle altre carte in mano, dal più richiesto: il mana che avanza (Black Lotus) va di quel colore."""
    conta: dict[str, int] = {}
    for c in g[Zona.MANO]:
        if c is not esclusa:
            for k, n in mana.analizza_costo(c.costo).items():
                if k in mana.COLORI:
                    conta[k] = conta.get(k, 0) + n
    return "".join(sorted(conta, key=lambda k: -conta[k]))


def piano_con_riserva_tenuta(riserva: dict[str, int], fonti: list, costo: dict[str, int], artefatto: bool,
                             preferiti: str) -> list:
    """Il mana in riserva dei colori che servono alle altre carte in mano si tiene, se il generico si può pagare
    con altre fonti: si prova prima senza quel mana in più, poi con tutta la riserva."""
    tenuta = {k: (min(v, costo.get(k, 0)) if k in preferiti else v) for k, v in riserva.items()}
    piano = mana.piano_pagamento(tenuta, fonti, costo, artefatto, preferiti)
    return piano if piano is not None else mana.piano_pagamento(riserva, fonti, costo, artefatto, preferiti)


def colore_per_fonte(fonte, costo: dict[str, int], gia: dict[str, int]) -> str:
    """Il colore che conviene a una fonte scelta senza colore: incolore se lo dà, altrimenti un colore del costo
    ancora scoperto (`gia` = mana già messo insieme), altrimenti il primo."""
    if "C" in fonte.colori:
        return "C"
    return next((c for c in fonte.colori if gia.get(c, 0) < costo.get(c, 0)), fonte.colori[0])


def controlla_fonti_scelte(partita: Partita, giocatore: str, scelte: list[tuple[Carta, str | None]],
                           costo: dict[str, int], artefatto: bool = False,
                           esclusa: Carta | None = None) -> list[tuple[Carta, str]]:
    """Il mana scelto dal giocatore (2026-11-28, Marco: «voglio selezionare io il mana»): ogni carta deve poter dare
    mana adesso e il colore deve essere suo; con la riserva deve bastare a pagare `costo`. Ritorna le coppie
    (carta, colore) con il colore deciso; solleva AzioneIllegale senza tappare niente."""
    g = partita.giocatore(giocatore)
    disponibili = {f.carta.id: f for f in fonti_di_mana(partita, giocatore, esclusa)}
    simulata, risultato, viste = dict(g.riserva), [], set()
    sogni_usati: dict[str, int] = {}
    for carta, colore in scelte:
        fonte = disponibili.get(carta.id)
        if fonte is not None and fonte.sogno:  # Rasputin: un {C} per segnalino, anche più volte
            sogni_usati[carta.id] = sogni_usati.get(carta.id, 0) + 1
            if sogni_usati[carta.id] > carta.sogni:
                raise AzioneIllegale(f"{carta.nome} non ha abbastanza segnalini sogno")
        elif carta.id in viste:
            raise AzioneIllegale(f"{carta.nome} è scelta due volte")
        viste.add(carta.id)
        if fonte is None:
            raise AzioneIllegale(f"{carta.nome} ora non può dare mana" + (" (è già tappata)" if carta.tappata else ""))
        if fonte.solo_artefatti and not artefatto:
            raise AzioneIllegale(f"il mana di {carta.nome} serve solo per le magie artefatto")
        colore = colore or colore_per_fonte(fonte, costo, simulata)
        if colore not in fonte.colori:
            raise AzioneIllegale(f"{carta.nome} non produce {{{colore}}}")
        chiave = "A" if fonte.solo_artefatti else colore
        simulata[chiave] = simulata.get(chiave, 0) + fonte.quantita
        risultato.append((carta, colore))
    if mana.paga(simulata, costo, artefatto) is None:
        testo = "".join(f"{{{k}}}" * n for k, n in costo.items() if k in mana.COLORI)
        generico = f"{{{costo['generico']}}}" if costo.get("generico") else ""
        raise AzioneIllegale(f"con il mana scelto non paghi {generico + testo or 'il costo'}")
    return risultato


def _paga_con_le_scelte(partita: Partita, giocatore: str, scelte: list[tuple[Carta, str]], costo: dict[str, int],
                        artefatto: bool, preferiti: str) -> None:
    """Tappa le fonti scelte e paga prima con il loro mana, poi con la riserva che c'era (mana.paga_a_strati)."""
    g = partita.giocatore(giocatore)
    prima = dict(g.riserva)
    for carta, colore in scelte:
        tappa(partita, giocatore, carta, colore)
    nuovo = {k: v - prima.get(k, 0) for k, v in g.riserva.items()}
    g.riserva = mana.paga_a_strati([nuovo, prima], costo, artefatto, preferiti)


def lancia(partita: Partita, giocatore: str, carta: Carta, bersagli: list[str] | None = None, x: int = 0,
           fonti: list[tuple[Carta, str | None]] | None = None) -> None:
    """Paga il costo (tappando da solo le fonti necessarie, con X scelto) e mette la magia in pila.
    Chi lancia mantiene la priorità. `fonti`: il mana scelto dal giocatore (carta, colore o None), al posto di
    quello deciso da piano_pagamento; quel che avanza resta nella riserva."""
    bersagli = bersagli or []
    _verifica(puo_lanciare(partita, giocatore, carta, bersagli, x))
    carta.proprietario = carta.proprietario or giocatore
    g = partita.giocatore(giocatore)
    costo = costo_di_lancio(carta, x, len(bersagli), partita)
    prima = len(partita.pila)
    artefatto = "Artifact" in carta.tipo
    preferiti = colori_che_servono(g, carta)
    if fonti is not None:
        _paga_con_le_scelte(partita, giocatore, controlla_fonti_scelte(partita, giocatore, fonti, costo, artefatto),
                            costo, artefatto, preferiti)
    else:
        for fonte, colore in piano_con_riserva_tenuta(g.riserva, fonti_di_mana(partita, giocatore), costo,
                                                      artefatto, preferiti):
            tappa(partita, giocatore, fonte.carta, colore)
        g.riserva = mana.paga(g.riserva, costo, artefatto, preferiti)
    g[Zona.MANO].remove(carta)
    partita.pila.append(OggettoPila(carta, giocatore, bersagli, x=x))
    _inneschi_sopra(partita, prima)
    partita.passaggi = 0
    su = " su " + " e ".join(descrivi_bersaglio(partita, b) for b in bersagli) if bersagli else ""
    con_x = f" (X={x})" if "X" in carta.costo else ""
    _log(partita, giocatore, "lancia", f"{giocatore} lancia {carta.nome}{con_x}{su}", carta=carta.id)
    inneschi_di_lancio(partita, carta)


def piano_abilita(partita: Partita, giocatore: str, carta: Carta, abilita, costo: dict[str, int]) -> list | None:
    """Come piano_pagamento per un'abilità: prima prova senza tappare la carta stessa (es. Mishra's Factory che si
    anima per attaccare), poi anche con lei se il suo costo non ha {T}."""
    g = partita.giocatore(giocatore)
    piano = mana.piano_pagamento(g.riserva, fonti_di_mana(partita, giocatore, carta), costo)
    if piano is None:
        piano = mana.piano_pagamento(g.riserva, fonti_di_mana(partita, giocatore, carta if abilita.tappa else None),
                                     costo)
    return piano


def attiva(partita: Partita, giocatore: str, carta: Carta, abilita, bersagli: list[str] | None = None,
           sacrificio: Carta | None = None, fonti: list[tuple[Carta, str | None]] | None = None) -> None:
    """Paga il costo dell'abilità (mana, {T}, sacrifici) e la mette in pila. Per «Sacrifice an artifact» si può
    indicare quale; altrimenti si sacrifica quello di valore più basso. `fonti`: il mana scelto dal giocatore."""
    bersagli = bersagli or []
    _verifica(puo_attivare(partita, giocatore, carta, abilita, bersagli))
    if abilita.sacrifica_tipo:
        possibili = da_sacrificare(partita, giocatore, carta, abilita.sacrifica_tipo)
        if sacrificio is not None and sacrificio not in possibili:
            raise AzioneIllegale(f"non puoi sacrificare {sacrificio.nome} per questa abilità")
        # le Foreste (Dark Heart of the Wood): prima una tappata e base
        sacrificio = sacrificio or min(possibili, key=lambda c: (mana.valore(c.costo), c is carta) + (
            (not c.tappata, "Basic" not in c.tipo) if abilita.sacrifica_tipo == "foresta" else ()))
    g = partita.giocatore(giocatore)
    costo = costo_abilita(partita, carta, abilita)
    prima = len(partita.pila)
    if fonti is not None:
        _paga_con_le_scelte(partita, giocatore, controlla_fonti_scelte(partita, giocatore, fonti, costo, False,
                                                                       carta if abilita.tappa else None),
                            costo, False, colori_che_servono(g))
    else:
        for fonte, colore in piano_abilita(partita, giocatore, carta, abilita, costo):
            tappa(partita, giocatore, fonte.carta, colore)
        g.riserva = mana.paga(g.riserva, costo)
    if abilita.tappa:
        diventa_tappata(partita, carta)
    vita = 0
    if sacrificio is not None:
        vita = max(0, sacrificio.costituzione_attuale)  # com'era in campo, segnalini e aure compresi (Diamond Valley)
        distruggi(partita, sacrificio, f"(sacrificata per {carta.nome})", rigenerabile=False, sacrificio=True)
    if abilita.sacrifica_se:
        distruggi(partita, carta, "(sacrificata)", rigenerabile=False, sacrificio=True)
    if abilita.togli_segnalino:
        carta.segnalini -= 1
        azioni_di_stato(partita)
    if getattr(abilita, "togli_sogno", False):  # Rasputin
        carta.sogni -= 1
    if costo_vita := getattr(abilita, "costo_vita", 0):  # Greed: si paga, non è un danno
        _verifica(None if g.vita >= costo_vita else f"{carta.nome}: servono {costo_vita} punti vita da pagare")
        modifica_vita(partita, giocatore, -costo_vita, f"(pagata per {carta.nome})")
    partita.pila.append(OggettoPila(carta, giocatore, bersagli, abilita=abilita, vita=vita))
    _inneschi_sopra(partita, prima)
    partita.passaggi = 0
    su = f" su {descrivi_bersaglio(partita, bersagli[0])}" if bersagli else ""
    _log(partita, giocatore, "attiva", f"{giocatore} attiva l'abilità di {carta.nome}{su}", carta=carta.id)


def colpita_dal_disco(c: Carta) -> bool:
    """Artefatto, creatura o incantesimo adesso (Mishra's Factory animata è un artefatto creatura)."""
    return c.is_creatura or "Artifact" in c.tipo_attuale or "Enchantment" in c.tipo_attuale


def creatura_pompata(partita: Partita, fonte: Carta, ab) -> Carta | None:
    """La creatura che riceve un pompaggio: la fonte stessa o, per un'aura, la creatura incantata."""
    if not partita.trova_in_campo(fonte.id):
        return None
    if getattr(ab, "su_incantata", False):
        trovato = partita.trova_in_campo(fonte.attaccata_a) if fonte.attaccata_a else None
        return trovato[1] if trovato else None
    return fonte


def _risolvi_abilita(partita: Partita, oggetto: OggettoPila) -> None:
    ab, fonte, chi = oggetto.abilita, oggetto.carta, oggetto.controllore
    if ab.bersaglio and not bersaglio_legale(partita, ab.bersaglio, oggetto.bersagli[0], fonte, chi):
        _log(partita, chi, "neutralizzata", f"L'abilità di {fonte.nome} non ha più un bersaglio valido")
        return
    if ab.tipo == "pompa":
        creatura = creatura_pompata(partita, fonte, ab)
        if creatura is None:
            _log(partita, chi, "neutralizzata", f"{fonte.nome}: la creatura non è più in campo, l'abilità non ha effetto")
            return
        creatura.bonus_forza += ab.forza
        creatura.bonus_costituzione += ab.costituzione
        _log(partita, chi, "risolve", f"{creatura.nome} prende {ab.forza:+d}/{ab.costituzione:+d} fino a fine turno")
    elif ab.tipo == "danno":
        infliggi_danno(partita, fonte, oggetto.bersagli[0], ab.danni)
        if getattr(ab, "danni_a_te", 0):  # Brothers of Fire
            danni_a_giocatore(partita, fonte, chi, ab.danni_a_te)
    elif ab.tipo == "bottiglia":  # Bottle of Suleiman
        if moneta(partita, chi, fonte.nome):
            djinn = Carta("Djinn", "Artifact Creature — Djinn", "", 5, 5, "Flying", proprietario=chi, pedina=True)
            _log(partita, chi, "pedina", f"{fonte.nome}: entra in campo un Djinn 5/5 con volare", carta=djinn.id)
            _entra_in_campo(partita, chi, djinn)
        else:
            danni_a_giocatore(partita, fonte, chi, ab.danni)
    elif ab.tipo == "ruba":  # Aladdin: «for as long as you control Aladdin»
        trovato = partita.trova_in_campo(fonte.id)
        artefatto = partita.risolvi_bersaglio(oggetto.bersagli[0])
        padrone = partita.trova_in_campo(artefatto.id)[0]
        if not trovato or trovato[0].nome != chi:
            _log(partita, chi, "nulla", f"{fonte.nome} non è più in campo: nessun effetto")
        elif padrone.nome != chi and speciali.indistruttibile(partita, padrone, artefatto):
            _log(partita, chi, "nulla", f"{artefatto.nome} è protetto: nessuno può prenderne il controllo")
        else:
            fonte.artefatti_presi = (*(a for a in fonte.artefatti_presi if a[0] != artefatto.id), (artefatto.id, chi, 0))
    elif ab.tipo == "anima":
        if not partita.trova_in_campo(fonte.id):
            return
        fonte.animata = (ab.forza, ab.costituzione, ab.tipo_animato)
        fonte.animata_fino_combattimento = ab.fino_a_fine_combattimento  # Jade Statue
        fino = "fine combattimento" if ab.fino_a_fine_combattimento else "fine turno"
        _log(partita, chi, "anima", f"{fonte.nome} diventa una creatura {ab.forza}/{ab.costituzione} fino a {fino}")
        statici.aggiorna(partita)
    elif ab.tipo == "pompa_bersaglio":
        creatura = partita.risolvi_bersaglio(oggetto.bersagli[0])
        creatura.bonus_forza += ab.forza
        creatura.bonus_costituzione += ab.costituzione
        _log(partita, chi, "risolve", f"{creatura.nome} prende {ab.forza:+d}/{ab.costituzione:+d} fino a fine turno")
    elif ab.tipo == "scarta":
        bersaglio = partita.risolvi_bersaglio(oggetto.bersagli[0])
        mano = list(bersaglio[Zona.MANO])
        azione = "scarta" if bersaglio.nome == chi else "scarta_per_avversario"  # Psychic Purge
        scegli_o_decidi(partita, bersaglio.nome, fonte.nome, azione, mano, f"{fonte.nome}: scegli una carta da scartare")
    elif ab.tipo == "distruggi":
        distruggi(partita, partita.risolvi_bersaglio(oggetto.bersagli[0]), f"({fonte.nome})")
    elif ab.tipo == "labirinto":  # Maze of Ith
        creatura = partita.risolvi_bersaglio(oggetto.bersagli[0])
        creatura.tappata = False
        creatura.senza_danni_da_combattimento = True
        _log(partita, chi, "risolve", f"{fonte.nome}: {creatura.nome} si stappa e fino a fine turno non dà né riceve "
                                      "danni da combattimento")
    elif ab.tipo == "distruggi_tutto":  # Nevinyrral's Disk: anche se stesso; si può rigenerare
        colpiti = [c for g in partita.giocatori for c in g[Zona.CAMPO] if colpita_dal_disco(c)]
        _log(partita, chi, "risolve", f"{fonte.nome} distrugge tutti gli artefatti, le creature e gli incantesimi")
        for c in colpiti:
            distruggi(partita, c, f"({fonte.nome})")
    elif ab.tipo == "pesca":
        pesca(partita, chi)
    elif ab.tipo == "circolo":  # Circle of Protection: la fonte si sceglie adesso
        fonti = [c for c in fonti_da_scegliere(partita, chi) if fonte_del_colore(c, ab.tipo_animato)]
        in_pila = {o.carta.id for o in partita.pila}
        etichette = {c.id: c.nome + (" (in pila)" if c.id in in_pila else "") for c in fonti}
        scegli_o_decidi(partita, chi, fonte.nome, "circolo", fonti,
                        f"{fonte.nome}: scegli la fonte dei prossimi danni da prevenire", etichette=etichette)
    elif ab.tipo == "sindbad":  # pesca e mostra: se non è una terra la scarta
        for carta in pesca(partita, chi):
            _log(partita, chi, "rivela", f"{fonte.nome}: {chi} pesca e mostra {carta.nome}", carta=carta.id)
            if not carta.is_terra:
                scarta(partita, chi, carta, f"({fonte.nome}: non è una terra)")
    elif ab.tipo == "vita":  # Dark Heart of the Wood
        modifica_vita(partita, chi, ab.quante, f"({fonte.nome})")
    elif ab.tipo == "prendi":  # Old Man of the Sea: solo se è ancora in campo e tappato (altrimenti è già finita)
        if partita.trova_in_campo(fonte.id) and fonte.tappata:
            creatura = partita.risolvi_bersaglio(oggetto.bersagli[0])
            fonte.trattiene, fonte.controllo_dal = (creatura.id, chi), 0
        else:
            _log(partita, chi, "nulla", f"{fonte.nome} non è più tappato in campo: nessun effetto")
    elif ab.tipo == "vita_costituzione":  # Diamond Valley
        modifica_vita(partita, chi, oggetto.vita, f"({fonte.nome})")
    elif ab.tipo == "trasmuta":  # Ashnod's Transmogrant: resta un artefatto finché è in campo
        creatura = partita.risolvi_bersaglio(oggetto.bersagli[0])
        creatura.segnalini += 1
        creatura.anche_artefatto = True
        _log(partita, chi, "segnalino", f"{fonte.nome}: {creatura.nome} prende un segnalino +1/+1 e diventa anche un "
                                        "artefatto", carta=creatura.id)
    elif ab.tipo == "neutralizza":  # Lifeforce
        neutralizza(partita, partita.risolvi_bersaglio(oggetto.bersagli[0]), fonte.nome)
    elif ab.tipo == "rianima":  # Hell's Caretaker
        carta = partita.risolvi_bersaglio(oggetto.bersagli[0])
        proprietario = partita.proprietario_cimitero(carta)
        proprietario[Zona.CIMITERO].remove(carta)
        carta.proprietario = carta.proprietario or proprietario.nome
        _log(partita, chi, "in_campo", f"{carta.nome} torna in campo dal cimitero ({fonte.nome})", carta=carta.id,
             riesumate=[carta.id], fonte=fonte.nome)
        _entra_in_campo(partita, chi, carta)
    elif ab.tipo == "svuota_cimitero":  # Tormod's Crypt
        bersaglio = partita.risolvi_bersaglio(oggetto.bersagli[0])
        bersaglio[Zona.RIMOSSE].extend(bersaglio[Zona.CIMITERO])
        bersaglio[Zona.CIMITERO].clear()
        _log(partita, chi, "rimosse", f"{fonte.nome}: il cimitero di {bersaglio.nome} è rimosso dal gioco")
    elif ab.tipo == "pedina":  # Serpent Generator
        pedina = Carta(ab.tipo_animato, f"Artifact Creature — {ab.tipo_animato}", "", ab.forza, ab.costituzione,
                       ab.testo_pedina, proprietario=chi, pedina=True)
        _log(partita, chi, "pedina", f"{fonte.nome} crea una pedina {ab.tipo_animato} {ab.forza}/{ab.costituzione}")
        _entra_in_campo(partita, chi, pedina)
    elif ab.tipo == "turno_extra":  # Time Vault
        partita.turni_extra.append(chi)
        _log(partita, chi, "turno_extra", f"{chi} giocherà un turno in più ({fonte.nome})")
    elif ab.tipo == "tappa":
        bersaglio = partita.risolvi_bersaglio(oggetto.bersagli[0])
        diventa_tappata(partita, bersaglio)
        _log(partita, chi, "tappa", f"{fonte.nome} tappa {bersaglio.nome}")
    elif ab.tipo == "macina":
        macina(partita, partita.risolvi_bersaglio(oggetto.bersagli[0]).nome, ab.quante, f"({fonte.nome})")
    elif ab.tipo == "scambia_vita":
        altro = partita.risolvi_bersaglio(oggetto.bersagli[0])
        mia, sua = partita.giocatore(chi).vita, altro.vita
        modifica_vita(partita, chi, sua - mia, f"({fonte.nome}: scambio dei punti vita)")
        modifica_vita(partita, altro.nome, mia - sua, f"({fonte.nome}: scambio dei punti vita)")
    elif ab.tipo == "chaos_orb":
        if not partita.trova_in_campo(fonte.id):  # «If Chaos Orb is on the battlefield»: distrutta in risposta
            _log(partita, chi, "neutralizzata", f"{fonte.nome} non è più in campo: non cade su niente")
            return
        colpito = partita.risolvi_bersaglio(oggetto.bersagli[0])
        _log(partita, chi, "chaos_orb", f"{fonte.nome} cade su {colpito.nome}", orb=fonte.id, colpito=colpito.id)
        distruggi(partita, colpito, f"(colpita da {fonte.nome})")
        if partita.trova_in_campo(fonte.id):
            distruggi(partita, fonte, "(Chaos Orb si distrugge)")
    elif ab.tipo == "previeni":  # Rasputin: «Prevent the next N damage that would be dealt to NAME this turn»
        if not partita.trova_in_campo(fonte.id):
            return
        fonte.scudi_danno += ab.quante
        _log(partita, chi, "risolve", f"{fonte.nome}: prevenuti i prossimi {fonte.scudi_danno} danni in questo turno")
    elif ab.tipo == "bazar":  # Bazaar of Baghdad: pesca due carte, poi ne scarta tre
        pesca(partita, chi, 2)
        continua_bazar(partita, chi, fonte.nome, 0)
    elif ab.tipo == "passaterra":  # War Barge
        creatura = partita.risolvi_bersaglio(oggetto.bersagli[0])
        creatura.passaterre_turno = (*creatura.passaterre_turno, ab.tipo_animato)
        if partita.trova_in_campo(fonte.id):  # già andata via: quel «when it leaves» non può più scattare
            creatura.barche = (*creatura.barche, (fonte.id, chi))
        _log(partita, chi, "risolve", f"{creatura.nome} ha passa-{ab.tipo_animato.removesuffix('walk')} fino a fine turno")
        statici.aggiorna(partita)
    elif ab.tipo == "rimbalza":  # Karakas: la creatura leggendaria torna in mano al proprietario
        torna_in_mano(partita, partita.risolvi_bersaglio(oggetto.bersagli[0]))
    elif ab.tipo == "rigenera":
        if not partita.trova_in_campo(fonte.id):
            _log(partita, chi, "neutralizzata", f"{fonte.nome} non è più in campo: niente rigenerazione")
            return
        fonte.scudi_rigenerazione += 1
        _log(partita, chi, "risolve", f"{fonte.nome} ha uno scudo di rigenerazione fino a fine turno")


SCARTI_BAZAR = 3


def continua_bazar(partita: Partita, chi: str, fonte: str, fatte: int) -> None:
    """Bazaar of Baghdad: scarta tre carte, una alla volta (l'umano sceglie con «scelgo»)."""
    g = partita.giocatore(chi)
    if fatte >= SCARTI_BAZAR or not g[Zona.MANO]:
        return
    scegli_o_decidi(partita, chi, fonte, "scarta_bazar", list(g[Zona.MANO]),
                    f"{fonte}: scegli una carta da scartare ({fatte + 1} di {SCARTI_BAZAR})",
                    seguito=("bazar", chi, fonte, fatte + 1))


def _anima_i_morti(partita: Partita, chi: str, carta: Carta, bersagli: list[str]) -> None:
    """Animate Dead: la carta creatura scelta (in un cimitero qualsiasi) torna in campo sotto il controllo di chi ha
    lanciato l'aura, con l'aura attaccata (-1/-0 da statici). Se il bersaglio non c'è più, l'aura va al cimitero."""
    if not bersagli or not bersaglio_legale(partita, "creatura_in_un_cimitero", bersagli[0], carta):
        _log(partita, chi, "neutralizzata", f"{carta.nome} non ha più un bersaglio valido e va al cimitero")
        partita.giocatore(carta.proprietario or chi)[Zona.CIMITERO].append(carta)
        return
    creatura = partita.risolvi_bersaglio(bersagli[0])
    proprietario = partita.proprietario_cimitero(creatura)
    proprietario[Zona.CIMITERO].remove(creatura)
    creatura.proprietario = creatura.proprietario or proprietario.nome
    di = "" if proprietario.nome == chi else f" dal cimitero di {proprietario.nome}"
    _log(partita, chi, "rianima", f"{carta.nome} riporta in campo {creatura.nome}{di} sotto il controllo di {chi}",
         carta=creatura.id, riesumate=[creatura.id], fonte=carta.nome)  # riesumate: l'animazione del tavolo
    _entra_in_campo(partita, chi, creatura)
    creatura.rianimata_da = carta.id
    carta.attaccata_a = creatura.id
    _entra_in_campo(partita, chi, carta)


def _rianimate_senza_aura(partita: Partita) -> bool:
    """«When Animate Dead leaves the battlefield, that creature's controller sacrifices it.»"""
    cambiato = False
    for g in partita.giocatori:
        for c in list(g[Zona.CAMPO]):
            id_aura = getattr(c, "rianimata_da", None)
            if id_aura and not any(a.id == id_aura and a.attaccata_a == c.id for h in partita.giocatori
                                   for a in h[Zona.CAMPO]):
                c.rianimata_da = None
                distruggi(partita, c, "(Animate Dead ha lasciato il campo)", rigenerabile=False, sacrificio=True)
                cambiato = True
    return cambiato


def _copia_artefatto(partita: Partita, chi: str, carta: Carta, bersagli: list[str]) -> None:
    """Copy Artifact entra come copia dell'artefatto scelto al lancio (con le sue abilità, gli inneschi d'entrata e
    «enters tapped»). Se quell'artefatto non c'è più entra lo stesso, come incantesimo che non fa niente: la copia è
    facoltativa («You may»), non una magia che perde il bersaglio."""
    modello = partita.risolvi_bersaglio(bersagli[0]) if bersagli else None
    if bersagli and bersaglio_legale(partita, "artefatto", bersagli[0]):
        nome = carta.nome
        carta.diventa_copia(modello)
        _log(partita, chi, "risolve", f"{nome} entra in campo come copia di {modello.nome}", carta=carta.id)
    else:
        _log(partita, chi, "risolve", f"{carta.nome} entra in campo senza copiare niente: l'artefatto scelto non c'è più",
             carta=carta.id)
    _entra_in_campo(partita, chi, carta)


def _scegli_tipo_terra(partita: Partita, chi: str, aura: Carta) -> None:
    """Phantasmal Terrain: l'umano sceglie con i pulsanti, l'AI con avversaria.tipo_per_la_terra."""
    if chi in partita.scelte_manuali:
        partita.scelta = Scelta(chi, testo=f"{aura.nome}: che tipo di terra diventa?", tipo="scegli", dati={
            "carte": {f"tipo_{t.lower()}:{aura.id}": t for t in TIPI_BASE}, "fonte": aura.nome, "azione": "tipo_terra",
            "seguito": None})
        return
    from app.ai.avversaria import tipo_per_la_terra
    terra = partita.trova_in_campo(aura.attaccata_a)[1]
    _applica_scelta(partita, chi, f"tipo_{tipo_per_la_terra(partita, chi, terra).lower()}", aura, aura.nome)


def scegli_hack(partita: Partita, chi: str, carta: Carta, fonte: str) -> None:
    """Magical Hack: quale tipo di terra scritto su `carta` diventa quale altro."""
    opzioni = {f"hack_{da.lower()}_{a.lower()}:{carta.id}": f"{da} → {a}"
               for da in carta.tipi_terra_nel_testo() for a in TIPI_BASE if a != da}
    if not opzioni:
        _log(partita, chi, "nulla", f"{fonte}: su {carta.nome} non c'è nessun tipo di terra da cambiare")
        return
    if chi in partita.scelte_manuali:
        partita.scelta = Scelta(chi, testo=f"{fonte} su {carta.nome}: cosa cambi?", tipo="scegli", dati={
            "carte": opzioni, "fonte": fonte, "azione": "hack", "seguito": None})
        return
    from app.ai.avversaria import opzione_automatica
    _applica_scelta(partita, chi, opzione_automatica(partita, chi, opzioni).split(":")[0], carta, fonte)


def descrivi_bersaglio(partita: Partita, rif: str) -> str:
    oggetto = partita.risolvi_bersaglio(rif)
    if isinstance(oggetto, OggettoPila):
        return oggetto.descrizione
    return getattr(oggetto, "nome", "un bersaglio scomparso")


def risolvi_pila(partita: Partita) -> None:
    oggetto = partita.pila.pop()
    carta, chi = oggetto.carta, oggetto.controllore
    if oggetto.innesco:
        _risolvi_innesco(partita, oggetto)
    elif oggetto.abilita:
        _risolvi_abilita(partita, oggetto)
    elif speciali.is_animate_dead(carta):
        _anima_i_morti(partita, chi, carta, oggetto.bersagli)
    elif carta.is_aura:
        if not bersaglio_legale(partita, tipo_bersaglio(carta) or "creatura", oggetto.bersagli[0], carta):
            _log(partita, chi, "neutralizzata", f"{carta.nome} non ha più un bersaglio valido e va al cimitero")
            carta.ripristina_testo()
            partita.giocatore(carta.proprietario or chi)[Zona.CIMITERO].append(carta)
        else:
            carta.attaccata_a = oggetto.bersagli[0].removeprefix("carta:")
            _log(partita, chi, "risolve", f"{carta.nome} incanta {descrivi_bersaglio(partita, oggetto.bersagli[0])}",
                 carta=carta.id)
            _entra_in_campo(partita, chi, carta)
            if speciali.ha_riga(carta, speciali.TERRA_SCELTA):  # Phantasmal Terrain: «choose a basic land type»
                _scegli_tipo_terra(partita, chi, carta)
            if speciali.ha_riga(carta, speciali.PARALISI[0]):  # Paralyze: entra e tappa la creatura
                diventa_tappata(partita, partita.risolvi_bersaglio(oggetto.bersagli[0]))
    elif carta.copia_artefatto:
        _copia_artefatto(partita, chi, carta, oggetto.bersagli)
    elif carta.is_permanente:
        _log(partita, chi, "risolve", f"{carta.nome} si risolve ed entra in campo", carta=carta.id)
        _entra_in_campo(partita, chi, carta)
    else:
        effetto = EFFETTI[carta.nome]
        if effetto.bersaglio and not any(bersaglio_legale(partita, effetto.bersaglio, b, carta) for b in oggetto.bersagli):
            _log(partita, chi, "neutralizzata", f"{carta.nome} non ha più un bersaglio valido e non ha effetto")
        else:
            effetto.funzione(partita, oggetto)
            _log(partita, chi, "risolve", f"{carta.nome} si risolve", carta=carta.id)
        if not getattr(oggetto, "copia", False):  # una copia non va da nessuna parte (salvataggi vecchi: no copia)
            carta.ripristina_testo()  # Magical Hack su una magia: nel cimitero torna com'era stampata
            zona = Zona.RIMOSSE if effetto.rimuovi_dal_gioco else Zona.CIMITERO  # Recall: «Exile Recall»
            partita.giocatore(carta.proprietario or chi)[zona].append(carta)
    azioni_di_stato(partita)
    partita.priorita = partita.attivo
    partita.passaggi = 0


def _occhio(partita: Partita, giocatore: str, fonte: Carta | None, quantita: int) -> list[tuple[Carta, str]]:
    """Eye for an Eye scelti contro `fonte`: si consumano adesso. Ritorna (la carta, chi controlla la fonte): dopo i danni a
    `giocatore` (anche se prevenuti da Reverse Damage) ognuno ne fa altrettanti a quel giocatore."""
    g = partita.giocatore(giocatore)
    if fonte is None or quantita <= 0 or not (occhi := getattr(g, "occhi", None)):
        return []
    usati = [carta for id_fonte, carta in occhi if id_fonte == fonte.id]
    g.occhi = [o for o in occhi if o[0] != fonte.id]
    trovato = partita.trova_in_campo(fonte.id)
    chi = trovato[0].nome if trovato else next((o.controllore for o in partita.pila if o.carta is fonte), None)
    return [(carta, chi or fonte.proprietario or partita.avversario_di(giocatore).nome) for carta in usati]


def _occhio_colpisce(partita: Partita, occhi: list[tuple[Carta, str]], quantita: int) -> None:
    for carta, chi in occhi:
        _log(partita, chi, "occhio", f"{carta.nome}: {quantita} danni anche a {chi}", carta=carta.id)
        danni_a_giocatore(partita, carta, chi, quantita)


def _inversione(partita: Partita, giocatore: str, fonte: Carta | None, quantita: int) -> bool:
    """Scudi scelti nel turno contro una fonte (una volta sola ciascuno): Reverse Damage previene e fa guadagnare
    altrettanta vita, Circle of Protection previene e basta. Ritorna True se i danni sono stati prevenuti."""
    g = partita.giocatore(giocatore)
    if fonte is None or quantita <= 0:
        return False
    inversioni, circoli = getattr(g, "inversioni", None) or [], getattr(g, "circoli", None) or []  # salvataggi vecchi
    if fonte.id in inversioni:
        inversioni.remove(fonte.id)
        _log(partita, giocatore, "prevenuto", f"Reverse Damage: prevenuti i {quantita} danni di {fonte.nome} a {giocatore}")
        modifica_vita(partita, giocatore, quantita, "(Reverse Damage)")
        return True
    if fonte.id in circoli:
        circoli.remove(fonte.id)
        _log(partita, giocatore, "prevenuto", f"Circle of Protection: prevenuti i {quantita} danni di {fonte.nome} a "
                                              f"{giocatore}")
        return True
    return False


def fonte_del_colore(fonte: Carta, colore: str) -> bool:
    """Per Circle of Protection: «a red source» (colore "R") o «an artifact source» ("A")."""
    return "Artifact" in fonte.tipo_attuale if colore == "A" else colore in fonte.colori


def fonti_da_scegliere(partita: Partita, giocatore: str) -> list[Carta]:
    """Le fonti di danno che si possono scegliere (Reverse Damage): magie e abilità in pila, poi i permanenti
    dell'avversario e i propri (terre base escluse)."""
    viste, fonti = set(), []
    avversario = partita.avversario_di(giocatore)
    candidate = ([o.carta for o in reversed(partita.pila)] + list(avversario[Zona.CAMPO])
                 + list(partita.giocatore(giocatore)[Zona.CAMPO]))
    for c in candidate:
        if c.id not in viste and "Basic Land" not in c.tipo:
            viste.add(c.id)
            fonti.append(c)
    return fonti


def danni_a_giocatore(partita: Partita, fonte: Carta, giocatore: str, quantita: int) -> None:
    """Danni a un giocatore, con gli inneschi «Whenever NAME deals damage to an opponent» (Hypnotic Specter) e
    «... to a player» (Pit Scorpion: anche a chi la controlla). Reverse Damage li previene (niente inneschi)."""
    if quantita <= 0:
        return
    occhi = _occhio(partita, giocatore, fonte, quantita)
    if _inversione(partita, giocatore, fonte, quantita):
        _occhio_colpisce(partita, occhi, quantita)
        return
    modifica_vita(partita, giocatore, -quantita, f"(danni da {fonte.nome})", danno=True)
    _legame_spirituale(partita, fonte, quantita)
    trovato = partita.trova_in_campo(fonte.id)
    if trovato:
        for innesco in analizza_inneschi(fonte):
            if (innesco.momento == "danno_giocatore"
                    or innesco.momento == "danno_avversario" and trovato[0].nome != giocatore):
                partita.pila.append(OggettoPila(fonte, trovato[0].nome, innesco=innesco, giocatore_del_turno=giocatore))
                partita.passaggi = 0
                _log(partita, trovato[0].nome, "innesco", f"Si innesca {fonte.nome}: {innesco.testo}", carta=fonte.id)
    _occhio_colpisce(partita, occhi, quantita)


def danni_a_creatura(partita: Partita, fonte: Carta, creatura: Carta, quantita: int) -> None:
    if quantita <= 0:
        return
    if creatura.protetta_da(fonte):
        _log(partita, fonte.proprietario, "prevenuto", f"{creatura.nome} ha protezione: niente danni da {fonte.nome}")
        return
    if speciali.danni_prevenuti(creatura, fonte):
        _log(partita, fonte.proprietario, "prevenuto", f"{creatura.nome}: prevenuti i danni da {fonte.nome}")
        return
    if scudi := min(getattr(creatura, "scudi_danno", 0), quantita):  # Rasputin Dreamweaver
        creatura.scudi_danno -= scudi
        quantita -= scudi
        _log(partita, fonte.proprietario, "prevenuto", f"{creatura.nome}: prevenuti {scudi} danni da {fonte.nome}")
        if quantita <= 0:
            return
    creatura.danni += quantita
    creatura.danneggiata_da.add(fonte.id)
    _log(partita, fonte.proprietario, "danno", f"{fonte.nome} infligge {quantita} danni a {creatura.nome}")
    _legame_spirituale(partita, fonte, quantita)


def _legame_spirituale(partita: Partita, fonte: Carta, quantita: int) -> None:
    """Spirit Link: chi controlla l'aura guadagna tanta vita quanti i danni della creatura incantata (subito, senza
    passare dalla pila: semplificazione)."""
    if not fonte.is_creatura:
        return
    for controllore, aura in speciali.aure_su(partita, fonte, speciali.LEGAME):
        modifica_vita(partita, controllore, quantita, f"({aura.nome})")


def infliggi_danno(partita: Partita, fonte: Carta, rif: str, quantita: int) -> None:
    bersaglio = partita.risolvi_bersaglio(rif)
    if isinstance(bersaglio, Carta):
        danni_a_creatura(partita, fonte, bersaglio, quantita)
    elif bersaglio is not None:
        danni_a_giocatore(partita, fonte, bersaglio.nome, quantita)


def _rigenera(partita: Partita, controllore: str, carta: Carta) -> None:
    """Usa uno scudo: niente danni, tappata, fuori dal combattimento. Un attaccante resta «bloccato»."""
    carta.scudi_rigenerazione -= 1
    carta.danni = 0
    carta.tappata = True
    comb = partita.combattimento
    if comb:
        if carta.id in comb.attaccanti:
            comb.attaccanti.remove(carta.id)
            comb.blocchi.pop(carta.id, None)
            for banda in comb.bande:
                if carta.id in banda:
                    banda.remove(carta.id)
        for bloccanti in comb.blocchi.values():
            if carta.id in bloccanti:
                bloccanti.remove(carta.id)
    _log(partita, controllore, "rigenera", f"{carta.nome} si rigenera", carta=carta.id)


def distruggi(partita: Partita, carta: Carta, motivo: str = "", rigenerabile: bool = True,
              sacrificio: bool = False) -> None:
    """Distrugge un permanente; con sacrificio=True lo sacrifica (o lo manda al cimitero una regola: costituzione 0,
    aura senza creatura), cosa che l'indistruttibilità non ferma. Uno scudo di rigenerazione lo salva."""
    trovato = partita.trova_in_campo(carta.id)
    if not trovato:
        return
    controllore, _ = trovato
    if not sacrificio and (protettore := speciali.indistruttibile(partita, controllore, carta)):
        _log(partita, controllore.nome, "indistruttibile",
             f"{carta.nome} è indistruttibile finché {protettore} è stappato", carta=carta.id)
        return
    if rigenerabile and carta.scudi_rigenerazione > 0 and not carta.disintegrata:
        _rigenera(partita, controllore.nome, carta)
        return
    if carta.disintegrata:  # non muore: viene rimossa dal gioco (niente inneschi «quando muore»)
        rimuovi_dal_gioco(partita, carta, motivo)
        return
    danneggiata_da = set(carta.danneggiata_da)
    # com'era in campo (Copy Artifact torna sé stesso lasciando il campo, ma muore da copia)
    nome, era_creatura, era_terra = carta.nome, carta.is_creatura, carta.is_terra
    inneschi_morte = [i for i in analizza_inneschi(carta) if i.momento == "muore"]
    controllore[Zona.CAMPO].remove(carta)
    carta.lascia_il_campo()
    _barca_affonda(partita, carta)
    partita.giocatore(carta.proprietario or controllore.nome)[Zona.CIMITERO].append(carta)
    copia = f" (Copy Artifact)" if carta.nome != nome else ""
    _log(partita, controllore.nome, "muore", f"{nome}{copia} va al cimitero {motivo}".strip(), carta=carta.id)
    if era_creatura:
        for id_fonte in danneggiata_da:  # Sengir Vampire: l'innesco va in pila
            if (t := partita.trova_in_campo(id_fonte)) and speciali.cresce_quando_muore_un_danneggiato(t[1]):
                _metti_innesco(partita, t[0].nome, t[1], Innesco(
                    f"una creatura danneggiata da {t[1].nome} è morta: prende un segnalino +1/+1", "muore", "ogni",
                    "segnalino_su_se"))
        for innesco in inneschi_morte:
            _metti_innesco(partita, controllore.nome, carta, innesco)
    if era_terra:  # Dingus Egg: «Whenever a land is put into a graveyard from the battlefield»
        for g in partita.giocatori:
            for permanente in list(g[Zona.CAMPO]):
                for innesco in analizza_inneschi(permanente):
                    if innesco.momento == "terra_cimitero":
                        _metti_innesco(partita, g.nome, permanente, innesco, quel_giocatore=controllore.nome)


# --- Spostamenti di carte usati dagli effetti ---------------------------------------------------

def _barca_affonda(partita: Partita, barca: Carta) -> None:
    """War Barge: «When NAME leaves the battlefield this turn, destroy that creature.» (un innesco per creatura)"""
    for g in partita.giocatori:
        for c in g[Zona.CAMPO]:
            chi = next((chi for id_barca, chi in c.barche if id_barca == barca.id), None)
            if chi:
                c.barche = tuple(b for b in c.barche if b[0] != barca.id)
                _metti_innesco(partita, chi, barca, Innesco(
                    f"{barca.nome} ha lasciato il campo: {c.nome} viene distrutta", "lascia", "ogni", "affonda"),
                    bersagli=[f"carta:{c.id}"])


def _lascia_il_campo(partita: Partita, carta: Carta) -> str | None:
    """Toglie la carta dal campo (se c'è) azzerandone lo stato; ritorna il nome del controllore."""
    trovato = partita.trova_in_campo(carta.id)
    if not trovato:
        return None
    trovato[0][Zona.CAMPO].remove(carta)
    carta.lascia_il_campo()
    _barca_affonda(partita, carta)
    return trovato[0].nome


def macina(partita: Partita, giocatore: str, quante: int, motivo: str = "") -> list[Carta]:
    """Le prime carte del grimorio nel cimitero (Millstone). Con il grimorio vuoto non succede niente:
    si perde solo quando si deve pescare."""
    g = partita.giocatore(giocatore)
    macinate = [g[Zona.GRIMORIO].pop() for _ in range(min(quante, len(g[Zona.GRIMORIO])))]
    g[Zona.CIMITERO].extend(macinate)
    nomi = ", ".join(c.nome for c in macinate) or "nessuna carta"
    _log(partita, giocatore, "macina", f"{giocatore} mette nel cimitero dal grimorio: {nomi} {motivo}".strip())
    return macinate


def rimuovi_dal_gioco(partita: Partita, carta: Carta, motivo: str = "") -> None:
    """Esilio («rimossa dal gioco» nel 93/94): non si rigenera."""
    chi = _lascia_il_campo(partita, carta)
    if chi is None:
        return
    partita.giocatore(carta.proprietario or chi)[Zona.RIMOSSE].append(carta)
    _log(partita, chi, "rimossa", f"{carta.nome} è rimossa dal gioco {motivo}".strip(), carta=carta.id)


def torna_in_mano(partita: Partita, carta: Carta) -> None:
    chi = _lascia_il_campo(partita, carta)
    if chi is None:
        return
    partita.giocatore(carta.proprietario or chi)[Zona.MANO].append(carta)
    _log(partita, chi, "in_mano", f"{carta.nome} torna in mano a {carta.proprietario or chi}", carta=carta.id)


def scarta(partita: Partita, giocatore: str, carta: Carta, motivo: str = "", causato_da: str | None = None) -> None:
    """`causato_da`: chi controlla la magia o l'abilità che fa scartare (Psychic Purge: se è l'avversario, perde 5
    vite)."""
    g = partita.giocatore(giocatore)
    g[Zona.MANO].remove(carta)
    g[Zona.CIMITERO].append(carta)
    _log(partita, giocatore, "scarta", f"{giocatore} scarta {carta.nome} {motivo}".strip(), carta=carta.id)
    if causato_da and causato_da != giocatore and speciali.ha_riga(carta, speciali.PURGA):
        modifica_vita(partita, causato_da, -5, f"({carta.nome} scartata)")


def scarta_a_caso(partita: Partita, giocatore: str, quante: int, motivo: str = "",
                  causato_da: str | None = None) -> None:
    mano = partita.giocatore(giocatore)[Zona.MANO]
    for carta in partita.rng.sample(mano, min(quante, len(mano))):
        scarta(partita, giocatore, carta, motivo, causato_da)


def neutralizza(partita: Partita, oggetto: OggettoPila, da: str) -> None:
    """Toglie una magia dalla pila e la mette nel cimitero del proprietario."""
    if oggetto not in partita.pila:
        return
    partita.pila.remove(oggetto)
    oggetto.carta.ripristina_testo()
    if not getattr(oggetto, "copia", False):
        partita.giocatore(oggetto.carta.proprietario or oggetto.controllore)[Zona.CIMITERO].append(oggetto.carta)
    _log(partita, oggetto.controllore, "neutralizzata", f"{oggetto.carta.nome} è neutralizzata da {da}")


def riferimenti(partita: Partita) -> list[str]:
    """Tutto ciò che si può bersagliare adesso: giocatori, carte in campo, pila, cimiteri."""
    return ([f"giocatore:{g.nome}" for g in partita.giocatori] + [f"carta:{c.id}" for g in partita.giocatori for c in g[Zona.CAMPO]]
            + [f"pila:{o.id}" for o in partita.pila] + [f"cimitero:{c.id}" for g in partita.giocatori for c in g[Zona.CIMITERO]])


def copia_di_fork(partita: Partita, chi: str, originale: OggettoPila) -> None:
    """Fork: una copia rossa della magia in cima alla pila, con la stessa X e gli stessi bersagli; chi la controlla può
    sceglierne uno nuovo (le magie con più bersagli, come Fireball divisa, tengono quelli di prima). Non è una carta
    (`OggettoPila.copia`): risolta o neutralizzata sparisce."""
    from dataclasses import replace
    from uuid import uuid4
    carta = replace(originale.carta, id=uuid4().hex[:8], proprietario=chi, colore_fisso="R", danneggiata_da=set(),
                    parole_extra=set())
    copia = OggettoPila(carta, chi, list(originale.bersagli), x=originale.x, copia=True)
    partita.pila.append(copia)
    _log(partita, chi, "copia", f"Fork: {chi} copia {carta.nome}", carta=carta.id)
    tipo = tipo_bersaglio(carta)
    if not tipo or len(copia.bersagli) != 1:
        return
    legali = [r for r in riferimenti(partita) if r != f"pila:{copia.id}" and bersaglio_legale(partita, tipo, r, carta, chi)]
    if chi not in partita.scelte_manuali:
        from app.ai.avversaria import bersaglio_di_fork
        copia.bersagli = [bersaglio_di_fork(partita, chi, copia, legali) or copia.bersagli[0]]
        return
    prima = copia.bersagli[0]
    nuovi = [r for r in legali if r != prima]
    if not nuovi:
        return
    opzioni = {}
    if prima in legali:
        opzioni[f"fork_uguale:{carta.id}"] = f"Stesso bersaglio ({descrivi_bersaglio(partita, prima)})"
    for r in nuovi:
        genere, valore = r.split(":", 1)
        if genere == "giocatore":
            i = partita.giocatori.index(partita.giocatore(valore))
            opzioni[f"fork_giocatore_{i}:{carta.id}"] = valore
        else:
            bersaglio = partita.risolvi_bersaglio(r)
            opzioni[bersaglio.carta.id if genere == "pila" else valore] = descrivi_bersaglio(partita, r)
    partita.scelta = Scelta(chi, testo=f"Fork: scegli il bersaglio della copia di {carta.nome}", tipo="scegli",
                            dati={"carte": opzioni, "fonte": "Fork", "azione": "fork_bersaglio", "seguito": None})


def _nuovo_bersaglio_di_fork(partita: Partita, chi: str, azione: str, scelta: Carta) -> None:
    copia = next((o for o in reversed(partita.pila) if o.copia and o.controllore == chi), None)
    if copia is None or azione == "fork_uguale":
        return
    if azione.startswith("fork_giocatore_"):
        rif = f"giocatore:{partita.giocatori[int(azione.rsplit('_', 1)[1])].nome}"
    elif partita.trova_in_campo(scelta.id):
        rif = f"carta:{scelta.id}"
    elif partita.proprietario_cimitero(scelta):
        rif = f"cimitero:{scelta.id}"
    else:
        rif = f"pila:{next(o.id for o in partita.pila if o.carta is scelta)}"
    copia.bersagli = [rif]
    _log(partita, chi, "copia", f"Fork: la copia di {copia.carta.nome} va su {descrivi_bersaglio(partita, rif)}",
         carta=copia.carta.id)


COSTO_COPIA_CHAIN = "{R}{R}"


def offri_copia_chain(partita: Partita, chi: str, carta: Carta) -> None:
    """Dopo Chain Lightning: chi è stato colpito (o controlla il permanente colpito) può pagare {R}{R} per copiarla
    con un nuovo bersaglio. Se non ha il mana non si chiede niente. L'umano sceglie (Scelta "chain"), l'AI da sola."""
    g = partita.giocatore(chi)
    if mana.piano_pagamento(g.riserva, fonti_di_mana(partita, chi), mana.analizza_costo(COSTO_COPIA_CHAIN)) is None:
        return
    if chi in partita.scelte_manuali:
        partita.scelta = Scelta(chi, testo=f"Chain Lightning: paghi {COSTO_COPIA_CHAIN} per copiarla con un nuovo "
                                           "bersaglio?", tipo="chain", dati={"fonte": "Chain Lightning", "carta": carta})
        return
    from app.ai.avversaria import bersaglio_copia_chain
    if rif := bersaglio_copia_chain(partita, chi, carta):
        _copia_chain(partita, chi, carta, rif)


def bersagli_copia_chain(partita: Partita, carta: Carta) -> list[str]:
    rif = [f"giocatore:{g.nome}" for g in partita.giocatori] + \
        [f"carta:{c.id}" for g in partita.giocatori for c in g[Zona.CAMPO]]
    return [r for r in rif if bersaglio_legale(partita, "qualsiasi", r, carta)]


def rispondi_chain(partita: Partita, giocatore: str, bersaglio: str | None) -> None:
    """bersaglio None = non copia; altrimenti paga {R}{R} e mette la copia in pila su quel bersaglio."""
    scelta = partita.scelta
    if scelta is None or scelta.tipo != "chain":
        raise AzioneIllegale("ora non c'è da decidere se copiare Chain Lightning")
    if scelta.giocatore != giocatore:
        raise AzioneIllegale(f"tocca a {scelta.giocatore} scegliere")
    carta = scelta.dati["carta"]
    if bersaglio is not None:  # riferimento «giocatore:<nome>» o «carta:<id>»
        if bersaglio not in bersagli_copia_chain(partita, carta):
            raise AzioneIllegale("bersaglio non valido per la copia di Chain Lightning")
        _copia_chain(partita, giocatore, carta, bersaglio)  # prima paga: se il mana non basta non cambia niente
        partita.scelta = None
    else:
        partita.scelta = None
        _log(partita, giocatore, "non_paga", f"{giocatore} non copia Chain Lightning")
    _ridai_priorita(partita)


def _copia_chain(partita: Partita, chi: str, carta: Carta, rif: str) -> None:
    g = partita.giocatore(chi)
    costo = mana.analizza_costo(COSTO_COPIA_CHAIN)
    piano = mana.piano_pagamento(g.riserva, fonti_di_mana(partita, chi), costo)
    if piano is None:
        raise AzioneIllegale(f"non hai abbastanza mana per pagare {COSTO_COPIA_CHAIN}")
    for fonte, colore in piano:
        tappa(partita, chi, fonte.carta, colore)
    g.riserva = mana.paga(g.riserva, costo)
    partita.pila.append(OggettoPila(carta, chi, bersagli=[rif], copia=True))
    partita.passaggi = 0
    _log(partita, chi, "copia", f"{chi} paga {COSTO_COPIA_CHAIN} e copia Chain Lightning su "
                                f"{descrivi_bersaglio(partita, rif)}", carta=carta.id)


def mescola_nel_grimorio(partita: Partita, giocatore: str, *zone: Zona) -> None:
    g = partita.giocatore(giocatore)
    for zona in zone:
        g[Zona.GRIMORIO].extend(g[zona])
        g[zona].clear()
    partita.rng.shuffle(g[Zona.GRIMORIO])


def aggiungi_mana(partita: Partita, giocatore: str, colore: str, quanto: int, motivo: str = "") -> None:
    partita.giocatore(giocatore).riserva[colore] += quanto
    _log(partita, giocatore, "mana", f"{giocatore} aggiunge {('{' + colore + '}') * quanto} {motivo}".strip())


def cerca_nel_grimorio(partita: Partita, giocatore: str, fonte: Carta, scegli_auto, filtro=None,
                       seguito: tuple | None = None, cosa: str = "una carta") -> None:
    """Demonic Tutor e simili: chi è in scelte_manuali sceglie (Scelta "cerca"), gli altri con scegli_auto(carte).
    `filtro`: solo alcune carte (Transmute Artifact: artefatti). Con `seguito` la carta trovata resta nel grimorio e
    il seguito la riceve (per id) e decide dove va."""
    g = partita.giocatore(giocatore)
    candidate = [c for c in g[Zona.GRIMORIO] if filtro is None or filtro(c)]
    if not candidate:
        _log(partita, giocatore, "nulla", f"{fonte.nome}: nel grimorio non c'è {cosa}")
        if seguito:
            partita.rng.shuffle(g[Zona.GRIMORIO])
        return
    if giocatore in partita.scelte_manuali:
        nomi = {}
        for c in candidate:
            nomi.setdefault(c.nome, c.id)  # una voce per nome
        partita.scelta = Scelta(giocatore, testo=f"scegli {cosa} dal grimorio per {fonte.nome}", tipo="cerca",
                                dati={"carte": {i: n for n, i in sorted(nomi.items())}, "fonte": fonte.nome,
                                      "seguito": seguito})
        return
    scelta = scegli_auto(candidate)
    if seguito:
        _riprendi(partita, (*seguito, scelta.id))
        return
    _prendi_dal_grimorio(partita, giocatore, scelta, fonte.nome)


def in_campo_dal_grimorio(partita: Partita, giocatore: str, carta: Carta, fonte: str) -> None:
    partita.giocatore(giocatore)[Zona.GRIMORIO].remove(carta)
    carta.proprietario = carta.proprietario or giocatore
    _log(partita, giocatore, "in_campo", f"{carta.nome} entra in campo dal grimorio ({fonte})", carta=carta.id)
    _entra_in_campo(partita, giocatore, carta)


def _prendi_dal_grimorio(partita: Partita, giocatore: str, carta: Carta, fonte: str) -> None:
    g = partita.giocatore(giocatore)
    g[Zona.GRIMORIO].remove(carta)
    g[Zona.MANO].append(carta)
    partita.rng.shuffle(g[Zona.GRIMORIO])
    _log(partita, giocatore, "cerca", f"{giocatore} prende una carta dal grimorio con {fonte} e rimescola")


def _applica_scelta(partita: Partita, giocatore: str, azione: str, carta: Carta, fonte: str) -> None:
    if azione == "distruggi":
        distruggi(partita, carta, f"({fonte})", rigenerabile=False)
    elif azione == "passaforeste":
        carta.passaforeste_fino_al_turno = partita.turno + 2  # fino al prossimo mantenimento di chi l'ha scelto
        _log(partita, giocatore, "passaforeste", f"{carta.nome} ha passa-foreste fino al prossimo mantenimento di {giocatore}")
        statici.aggiorna(partita)
    elif azione in ("scarta", "scarta_bazar"):
        scarta(partita, giocatore, carta, f"({fonte})")
    elif azione == "scarta_per_avversario":
        scarta(partita, giocatore, carta, f"({fonte})", causato_da=partita.avversario_di(giocatore).nome)
    elif azione == "riprendi":
        g = partita.giocatore(giocatore)
        if carta in g[Zona.CIMITERO]:
            g[Zona.CIMITERO].remove(carta)
            g[Zona.MANO].append(carta)
            _log(partita, giocatore, "riprende", f"{giocatore} riprende in mano {carta.nome} ({fonte})")
    elif azione == "in_cima":
        g = partita.giocatore(giocatore)
        if carta in g[Zona.MANO]:
            g[Zona.MANO].remove(carta)
            g[Zona.GRIMORIO].append(carta)  # l'ultima della lista è la cima
            carta.nota_in_cima = True
            _log(partita, giocatore, "in_cima", f"{giocatore} rimette una carta in cima al grimorio ({fonte})")
    elif azione in ("sacrifica", "sacrifica_scelta_avversario"):
        distruggi(partita, carta, f"(sacrificata per {fonte})", rigenerabile=False, sacrificio=True)
    elif azione == "inversione":  # Reverse Damage
        g = partita.giocatore(giocatore)
        g.inversioni = [*getattr(g, "inversioni", []), carta.id]
        _log(partita, giocatore, "inversione", f"{fonte}: la prossima volta che {carta.nome} infliggerebbe danni a "
                                               f"{giocatore} in questo turno, {giocatore} guadagna quella vita")
    elif azione == "occhio":  # Eye for an Eye: la carta vera serve come fonte dei danni (colore, Spirit Link...)
        g = partita.giocatore(giocatore)
        occhio = Carta("Eye for an Eye", "Instant", "{W}{W}", proprietario=giocatore)
        g.occhi = [*getattr(g, "occhi", []), (carta.id, occhio)]
        _log(partita, giocatore, "scelta", f"{fonte}: la prossima volta che {carta.nome} infligge danni a {giocatore} in "
                                           "questo turno, altrettanti a chi la controlla")
    elif azione.startswith("fork_"):
        _nuovo_bersaglio_di_fork(partita, giocatore, azione, carta)
    elif azione == "circolo":  # Circle of Protection
        g = partita.giocatore(giocatore)
        g.circoli = [*getattr(g, "circoli", []), carta.id]
        _log(partita, giocatore, "circolo", f"{fonte}: la prossima volta che {carta.nome} infliggerebbe danni a "
                                            f"{giocatore} in questo turno, i danni sono prevenuti")
    elif azione.startswith("tipo_"):  # Phantasmal Terrain
        carta.tipo_scelto = azione.removeprefix("tipo_").capitalize()
        terra = partita.trova_in_campo(carta.attaccata_a or "")
        _log(partita, giocatore, "tipo_terra",
             f"{fonte}: {terra[1].nome if terra else 'la terra'} diventa una {carta.tipo_scelto}", carta=carta.id)
    elif azione.startswith("hack_"):  # Magical Hack
        da, a = (t.capitalize() for t in azione.removeprefix("hack_").split("_"))
        carta.cambia_tipo_terra(da, a)
        _log(partita, giocatore, "hack", f"{fonte}: su {carta.nome} ogni «{da}» diventa «{a}»", carta=carta.id)
    elif azione.startswith("kudzu:"):
        trovata = partita.trova_in_campo(azione.removeprefix("kudzu:"))
        if trovata and partita.trova_in_campo(carta.id):
            trovata[1].attaccata_a = carta.id
            _log(partita, giocatore, "sposta", f"{fonte} passa su {carta.nome}", carta=trovata[1].id)
    elif azione == "vermi_danni":  # Worms of the Earth
        danni_a_giocatore(partita, carta, giocatore, VITA_VERMI)
        distruggi(partita, carta, f"({giocatore} ha subito {VITA_VERMI} danni)")
    elif azione == "vermi_terre":
        vermi_sacrifica(partita, giocatore, carta.id, 2)
    elif azione == "resta_tappato":  # Old Man of the Sea
        _log(partita, giocatore, "resta_tappato", f"{giocatore} lascia tappato {carta.nome}", carta=carta.id)
    elif azione == "stappa_vecchio":
        carta.tappata = False
        _log(partita, giocatore, "stappa", f"{giocatore} stappa {carta.nome}", carta=carta.id)
        azioni_di_stato(partita)  # la creatura presa torna subito
    elif azione == "stappa_terra":  # Winter Orb
        carta.tappata = False
        _log(partita, giocatore, "stap", f"{giocatore} stappa {carta.nome} ({fonte})", carta=carta.id)
    elif azione == "tieni_pagando":
        modifica_vita(partita, giocatore, -4, f"({fonte}: tiene {carta.nome})")
    azioni_di_stato(partita)


def scegli_o_decidi(partita: Partita, giocatore: str, fonte: str, azione: str, candidate: list[Carta], testo: str,
                    seguito: tuple | None = None, etichette: dict[str, str] | None = None) -> None:
    """Una scelta tra carte: chi è in scelte_manuali risponde con «scelgo» (Scelta "scegli"); per gli altri decide
    l'AI (avversaria.scelta_automatica). Con una sola candidata non si chiede niente. `seguito` = (nome in
    carte_implementate.SEGUITI, argomenti...): l'effetto da riprendere dopo la scelta (Balance)."""
    if not candidate:
        _log(partita, giocatore, "nulla", f"{fonte}: nessuna carta da scegliere")
        return
    if len(candidate) == 1 or giocatore not in partita.scelte_manuali:
        from app.ai.avversaria import scelta_automatica
        carta = candidate[0] if len(candidate) == 1 else scelta_automatica(partita, giocatore, azione, candidate)
        _applica_scelta(partita, giocatore, azione, carta, fonte)
        _riprendi(partita, _con_la_carta(seguito, carta))
        return
    partita.scelta = Scelta(giocatore, testo=testo, tipo="scegli",
                            dati={"carte": {c.id: (etichette or {}).get(c.id, c.nome) for c in candidate},
                                  "fonte": fonte, "azione": azione,
                                  "seguito": seguito})


def _con_la_carta(seguito: tuple | None, carta: Carta) -> tuple | None:
    """Transmute Artifact deve sapere quanto costava l'artefatto sacrificato: il seguito riceve il suo valore."""
    if seguito and seguito[0] == "transmute":
        return (*seguito, mana.valore(carta.costo))
    return seguito


def _riprendi(partita: Partita, seguito: tuple | None) -> None:
    if seguito:
        carte_implementate.SEGUITI[seguito[0]](partita, *seguito[1:])


def rispondi_scegli(partita: Partita, giocatore: str, id_carta: str) -> None:
    scelta = partita.scelta
    if scelta is None or scelta.tipo != "scegli":
        raise AzioneIllegale("ora non c'è da scegliere una carta")
    if scelta.giocatore != giocatore:
        raise AzioneIllegale(f"tocca a {scelta.giocatore} scegliere")
    if id_carta not in scelta.dati["carte"]:
        raise AzioneIllegale("non puoi scegliere quella carta")
    azione = scelta.dati["azione"]
    if id_carta == "nessuna":  # «may»: si può non scegliere (Kudzu)
        partita.scelta = None
        _log(partita, giocatore, "nulla", f"{scelta.dati['fonte']}: {giocatore} non sceglie niente")
        _riprendi(partita, scelta.dati.get("seguito"))  # Worms of the Earth: si chiede all'altro giocatore
        azioni_di_stato(partita)
        partita.priorita = partita.attivo
        partita.passaggi = 0
        return
    if ":" in id_carta:  # opzioni con l'azione dentro: «in_cima:<id>» / «tieni_pagando:<id>»
        azione, id_carta = id_carta.split(":", 1)
    carta = next((c for g in partita.giocatori for z in (Zona.CAMPO, Zona.MANO, Zona.CIMITERO) for c in g[z]
                  if c.id == id_carta), None) or next(o.carta for o in partita.pila if o.carta.id == id_carta)
    partita.scelta = None
    _applica_scelta(partita, giocatore, azione, carta, scelta.dati["fonte"])
    seguito = _con_la_carta(scelta.dati.get("seguito"), carta)
    if seguito and seguito[0] == "sylvan":
        seguito = (*seguito[:-1], seguito[-1] + (carta.id,))
    _riprendi(partita, seguito)
    partita.priorita = partita.attivo
    partita.passaggi = 0


VITA_SYLVAN = 4


def rispondi_sylvan(partita: Partita, giocatore: str, pesca_due: bool | None = None,
                    tieni: list[str] | tuple = (), in_cima: list[str] | tuple = ()) -> None:
    """Sylvan Library dell'umano, in due tappe. Testo Oracle: «you may draw two additional cards. If you do, choose
    two cards in your hand drawn this turn. For each of those cards, pay 4 life or put the card on top of your
    library.»
    1) fase "pesca": `pesca_due` True/False. Se False finisce lì.
    2) fase "scegli": la scelta COMPLETA arriva insieme (il tavolo ha «Indietro» finché non si conferma):
       `tieni` = id delle carte per cui paghi 4 vite; `in_cima` = id delle carte rimesse in cima, la PRIMA finisce
       in cima al grimorio. Una scelta non valida non cambia niente e la decisione resta aperta."""
    scelta = partita.scelta
    if scelta is None or scelta.tipo != "sylvan":
        raise AzioneIllegale("ora non c'è da decidere per Sylvan Library")
    if scelta.giocatore != giocatore:
        raise AzioneIllegale(f"tocca a {scelta.giocatore} scegliere")
    g = partita.giocatore(giocatore)
    if scelta.dati["fase"] == "pesca":
        if pesca_due is None:
            raise AzioneIllegale("Sylvan Library: prima scegli se pescare le due carte in più")
        if not pesca_due:
            partita.scelta = None
            _log(partita, giocatore, "sylvan", f"{giocatore} non pesca carte in più con Sylvan Library")
            _ridai_priorita(partita)
            return
        partita.scelta = None
        _sylvan_pesca(partita, giocatore, scelta.dati)
        return
    carte = scelta.dati["carte"]
    tieni, in_cima = list(tieni), list(in_cima)
    scelte = tieni + in_cima
    if len(scelte) != scelta.dati["da_scegliere"] or len(set(scelte)) != len(scelte):
        raise AzioneIllegale(f"Sylvan Library: scegli {scelta.dati['da_scegliere']} carte diverse pescate in questo "
                             "turno, e per ognuna paga 4 vite oppure rimettila in cima")
    estranee = [i for i in scelte if i not in carte]
    if estranee:
        raise AzioneIllegale("Sylvan Library: puoi scegliere solo carte pescate in questo turno")
    if g.vita < VITA_SYLVAN * len(tieni):  # si paga solo se le vite bastano (anche fino a 0)
        raise AzioneIllegale(f"non puoi pagare {VITA_SYLVAN * len(tieni)} vite: ne hai {g.vita}")
    per_id = {c.id: c for c in g[Zona.MANO]}
    if any(i not in per_id for i in scelte):
        raise AzioneIllegale("Sylvan Library: una delle carte scelte non è più nella tua mano")
    partita.scelta = None
    for i in tieni:
        _applica_scelta(partita, giocatore, "tieni_pagando", per_id[i], "Sylvan Library")
    for i in reversed(in_cima):  # l'ultima rimessa finisce sopra: così la prima dell'elenco è in cima
        _applica_scelta(partita, giocatore, "in_cima", per_id[i], "Sylvan Library")
    _ridai_priorita(partita)


def _sylvan_da_chiedere(partita: Partita, giocatore: str) -> bool:
    """Pescare le due carte in più è un danno solo col grimorio quasi vuoto o se l'avversario ha un innesco
    «Whenever an opponent draws a card» (Underworld Dreams): solo allora si chiede «peschi due carte in più?»."""
    if len(partita.giocatore(giocatore)[Zona.GRIMORIO]) < 2:
        return True
    return any(innesco.momento == "pesca_avversario" for g in partita.giocatori if g.nome != giocatore
               for carta in g[Zona.CAMPO] for innesco in analizza_inneschi(carta))


def _sylvan_ai_pesca(partita: Partita, giocatore: str) -> bool:
    """L'AI pesca le due carte in più di Sylvan Library solo se non la fanno perdere: grimorio con almeno 2 carte
    (pescare da un grimorio vuoto fa perdere) e vita sopra i danni degli Underworld Dreams avversari: 1 a carta per
    le due in più, più quello della pescata normale, che può essere ancora in pila sotto Sylvan."""
    g = partita.giocatore(giocatore)
    if len(g[Zona.GRIMORIO]) < 2:
        return False
    sogni = sum(1 for a in partita.giocatori if a.nome != giocatore for carta in a[Zona.CAMPO]
                for innesco in analizza_inneschi(carta) if innesco.momento == "pesca_avversario")
    return g.vita > 3 * sogni


def _sylvan_pesca(partita: Partita, giocatore: str, dati: dict) -> None:
    """Pesca le due carte in più e apre la scelta tra le carte pescate in questo turno (fase "scegli")."""
    g = partita.giocatore(giocatore)
    pesca(partita, giocatore, 2)
    pescate = [c for c in g[Zona.MANO] if c.pescata_nel_turno == partita.turno]
    if not pescate:
        _ridai_priorita(partita)
        return
    partita.scelta = Scelta(giocatore, testo="Sylvan Library: scegli le carte pescate da tenere", tipo="sylvan",
                            dati={**dati, "fase": "scegli", "carte": {c.id: c.nome for c in pescate},
                                  "da_scegliere": min(2, len(pescate))})


def _ridai_priorita(partita: Partita) -> None:
    partita.priorita = partita.attivo
    partita.passaggi = 0


def rispondi_cerca(partita: Partita, giocatore: str, id_carta: str) -> None:
    scelta = partita.scelta
    if scelta is None or scelta.tipo != "cerca":
        raise AzioneIllegale("ora non c'è da scegliere una carta dal grimorio")
    if scelta.giocatore != giocatore:
        raise AzioneIllegale(f"tocca a {scelta.giocatore} scegliere")
    carta = next((c for c in partita.giocatore(giocatore)[Zona.GRIMORIO] if c.id == id_carta), None)
    if carta is None:
        raise AzioneIllegale("quella carta non è nel tuo grimorio")
    partita.scelta = None
    if seguito := scelta.dati.get("seguito"):
        _riprendi(partita, (*seguito, carta.id))
    else:
        _prendi_dal_grimorio(partita, giocatore, carta, scelta.dati["fonte"])
    partita.priorita = partita.attivo
    partita.passaggi = 0


def _controllo_delle_aure(partita: Partita) -> bool:
    """Control Magic, Steal Artifact: il permanente incantato passa a chi controlla l'aura; finita l'aura torna al
    proprietario. Old Man of the Sea: la creatura presa resta di chi l'ha presa finché lui è tappato e lei non è più
    forte di lui. Con più effetti sullo stesso permanente vale l'ultimo iniziato (`Carta.controllo_dal`: numerati qui
    appena compaiono)."""
    cambiato = False
    effetti = []  # (chi prende il controllo, fonte, id del permanente)
    _numera_gli_artefatti_presi(partita)
    for g in partita.giocatori:
        for c in g[Zona.CAMPO]:
            if c.attaccata_a and speciali.da_il_controllo(c):
                effetti.append((g, c, c.attaccata_a))
            elif c.trattiene:
                presa = partita.trova_in_campo(c.trattiene[0])
                if c.tappata and presa and presa[1].is_creatura and presa[1].forza_attuale <= c.forza_attuale:
                    effetti.append((partita.giocatore(c.trattiene[1]), c, c.trattiene[0]))
                else:
                    c.trattiene, c.controllo_dal = None, 0  # finita: non riprende se la condizione torna vera
    di_aladdin = [(partita.giocatore(chi), c, i, n) for g in partita.giocatori for c in g[Zona.CAMPO]
                  for i, chi, n in getattr(c, "artefatti_presi", ())]
    ultimo = max([c.controllo_dal for _, c, _ in effetti] + [n for *_, n in di_aladdin], default=0)
    for _, c, _ in sorted((e for e in effetti if not e[1].controllo_dal), key=lambda e: e[1].entrata_nel_turno or 0):
        ultimo += 1
        c.controllo_dal = ultimo
    # id del permanente -> (chi lo controlla, fonte)
    numerati = [(c.controllo_dal, g, c, i) for g, c, i in effetti] + [(n, g, c, i) for g, c, i, n in di_aladdin]
    ultime = {i: (g, c) for _, g, c, i in sorted(numerati, key=lambda e: e[0])}
    for id_carta, (g, aura) in ultime.items():
        if not (trovato := partita.trova_in_campo(id_carta)):
            continue
        if trovato[0] is not g:
            _passa_di_mano(partita, trovato[1], trovato[0], g, aura.id)
            cambiato = True
        elif trovato[1].rubata_da:  # stesso controllore, ma l'aura che conta può essere un'altra
            trovato[1].rubata_da = aura.id
    for g in partita.giocatori:
        for c in list(g[Zona.CAMPO]):
            if c.rubata_da and c.id not in ultime:
                _passa_di_mano(partita, c, g, partita.giocatore(c.proprietario or g.nome), None)
                cambiato = True
    return cambiato


def _numera_gli_artefatti_presi(partita: Partita) -> None:
    """Aladdin: via gli effetti finiti (lui ha cambiato controllore o l'artefatto non è più in campo), e un numero
    d'ordine a quelli nuovi, dopo tutti gli effetti di controllo già in corso."""
    carte = [(g, c) for g in partita.giocatori for c in g[Zona.CAMPO]]
    ultimo = max([c.controllo_dal for _, c in carte]
                 + [n for _, c in carte for *_, n in getattr(c, "artefatti_presi", ())], default=0)
    in_campo = {c.id for _, c in carte}
    for g, c in carte:
        presi = []
        for id_artefatto, chi, n in getattr(c, "artefatti_presi", ()):
            if chi != g.nome or id_artefatto not in in_campo:
                continue
            if not n:
                ultimo += 1
                n = ultimo
            presi.append((id_artefatto, chi, n))
        if presi or getattr(c, "artefatti_presi", ()):
            c.artefatti_presi = tuple(presi)


def _passa_di_mano(partita: Partita, carta: Carta, da, a, id_aura: str | None) -> None:
    if da is a:
        carta.rubata_da = None
        return
    carta.proprietario = carta.proprietario or da.nome
    da[Zona.CAMPO].remove(carta)
    a[Zona.CAMPO].append(carta)
    carta.rubata_da = id_aura if a.nome != carta.proprietario else None
    carta.entrata_nel_turno = partita.turno  # per il nuovo controllore ha la debolezza da evocazione
    if partita.combattimento:  # esce dal combattimento
        partita.combattimento.attaccanti = [i for i in partita.combattimento.attaccanti if i != carta.id]
        for bloccanti in partita.combattimento.blocchi.values():  # chi aveva bloccato resta bloccato
            bloccanti[:] = [i for i in bloccanti if i != carta.id]
    _log(partita, a.nome, "controllo", f"{a.nome} prende il controllo di {carta.nome}", carta=carta.id)


def _bottiglia(partita: Partita) -> bool:
    """City in a Bottle: gli altri permanenti (non pedine) con un nome di Arabian Nights si sacrificano."""
    bottiglie = speciali.in_campo_con(partita, speciali.BOTTIGLIA[0])
    if not bottiglie:
        return False
    vittime = [c for g in partita.giocatori for c in g[Zona.CAMPO]  # «other»: una bottiglia non conta sé stessa
               if not c.pedina and di_arabian_nights(c.nome) and any(b is not c for b in bottiglie)]
    for c in vittime:
        distruggi(partita, c, "(City in a Bottle)", rigenerabile=False, sacrificio=True)
    return bool(vittime)


def azioni_di_stato(partita: Partita) -> None:
    """Controlli automatici, ripetuti finché qualcosa cambia: aure senza creatura (o su una creatura protetta dal
    loro colore) al cimitero, creature con danni letali o costituzione 0 al cimitero. Ricalcola gli effetti statici."""
    for _ in range(20):
        statici.aggiorna(partita)
        if not _un_giro_di_controlli(partita):
            break
    _senza_la_loro_terra(partita)
    controlla_sconfitte(partita)


def _senza_la_loro_terra(partita: Partita) -> None:
    """Dandân, Pirate Ship: «When you control no Islands, sacrifice NAME.» È un innesco di stato: va in pila una volta e,
    quando si risolve, la creatura si sacrifica anche se nel frattempo un'Isola è tornata."""
    if partita.vincitore:
        return
    for g in partita.giocatori:
        for c in list(g[Zona.CAMPO]):
            tipo = speciali.terra_per_vivere(c)
            if not tipo or speciali.controlla_tipo(g, tipo):
                continue
            if not any(o.innesco and o.carta is c and o.innesco.momento == "senza_terra" for o in partita.pila):
                _metti_innesco(partita, g.nome, c, Innesco(f"{g.nome} non controlla nessuna {tipo}: {c.nome} si sacrifica",
                                                           "senza_terra", "ogni", "sacrifica"))


def _un_giro_di_controlli(partita: Partita) -> bool:
    for g in partita.giocatori:  # una pedina fuori dal campo smette di esistere
        for zona in (Zona.MANO, Zona.CIMITERO, Zona.GRIMORIO, Zona.RIMOSSE):
            g[zona][:] = [c for c in g[zona] if not c.pedina]
    if _controllo_delle_aure(partita) or _bottiglia(partita) or _rianimate_senza_aura(partita):
        return True
    cambiato = False
    mondi = [c for g in partita.giocatori for c in g[Zona.CAMPO] if "World" in c.tipo]
    for vecchio in mondi[:-1] if len(mondi) > 1 else []:  # un solo incantesimo del mondo: resta il più recente
        recente = max(mondi, key=lambda c: c.entrata_nel_turno or 0)
        if vecchio is not recente:
            distruggi(partita, vecchio, "(c'è un altro incantesimo del mondo)", rigenerabile=False, sacrificio=True)
            cambiato = True
    for g in partita.giocatori:
        for c in list(g[Zona.CAMPO]):
            if c.is_aura:
                if partita.scelta and partita.scelta.dati.get("azione") == f"kudzu:{c.id}":
                    continue  # Kudzu: si sta scegliendo la terra su cui spostarlo
                trovato = partita.trova_in_campo(c.attaccata_a) if c.attaccata_a else None
                if statici.is_aura_terra(c):
                    cosa, valida = "una terra", trovato is not None and trovato[1].is_terra
                elif statici.is_aura_artefatto(c):
                    cosa, valida = "un artefatto", trovato is not None and "Artifact" in trovato[1].tipo_attuale
                else:
                    cosa, valida = "una creatura", trovato is not None and trovato[1].is_creatura
                if not valida or trovato[1].protetta_da(c):
                    distruggi(partita, c, f"(non incanta più {cosa} valida)", rigenerabile=False, sacrificio=True)
                    cambiato = True
    statici.aggiorna(partita)
    for g in partita.giocatori:
        for c in list(g[Zona.CAMPO]):
            if c.is_creatura and c.costituzione_attuale <= 0:
                distruggi(partita, c, "(costituzione 0)", rigenerabile=False, sacrificio=True)
                cambiato = True
            elif c.is_creatura and c.danni >= c.costituzione_attuale:
                prima = c.scudi_rigenerazione
                distruggi(partita, c, "(danni letali)")
                cambiato = cambiato or prima == 0 or c.danni == 0
    return cambiato


def passa_priorita(partita: Partita, giocatore: str) -> None:
    """Quando entrambi passano di fila: si risolve la cima della pila, o se è vuota si va alla fase successiva."""
    if not partita.vincitore:
        controlla_sconfitte(partita)  # es. City of Brass tappata a 1 punto vita
        if partita.vincitore:
            return
    _verifica(puo_passare(partita, giocatore))
    partita.passaggi += 1
    if partita.passaggi < 2:
        partita.priorita = 1 - partita.priorita
        return
    if partita.pila:
        risolvi_pila(partita)
        return
    from app.engine import combattimento
    if not combattimento.dopo_doppio_passaggio(partita):
        passa_fase(partita)


def concedi(partita: Partita, giocatore: str) -> None:
    partita.vincitore = partita.avversario_di(giocatore).nome
    partita.scelta = None
    _log(partita, giocatore, "sconfitta", f"{giocatore} concede la partita")


def modifica_vita(partita: Partita, giocatore: str, delta: int, motivo: str = "", danno: bool = False,
                  fonte: Carta | None = None) -> None:
    """danno=True per i danni veri (Ali from Cairo li ferma a 1 punto vita), False per perdite e guadagni di vita.
    `fonte`: la carta che fa i danni (Reverse Damage può prevenirli)."""
    subiti = -delta
    occhi = _occhio(partita, giocatore, fonte, subiti) if danno and delta < 0 else []
    if danno and delta < 0 and _inversione(partita, giocatore, fonte, -delta):
        _occhio_colpisce(partita, occhi, subiti)
        return
    g = partita.giocatore(giocatore)
    if danno and delta < 0 and g.vita >= 1 and g.vita + delta < 1 and speciali.ali_protegge(partita, giocatore):
        delta = 1 - g.vita
        motivo = (motivo + " (Ali from Cairo: resta a 1)").strip()
    g.vita += delta
    _log(partita, giocatore, "vita", f"{giocatore} {delta:+d} vita ({g.vita}) {motivo}".strip())
    _occhio_colpisce(partita, occhi, subiti)


def controlla_sconfitte(partita: Partita) -> None:
    """Azione di stato: perde chi è a 0 o meno punti vita, ha 10 o più segnalini veleno o ha pescato da un grimorio
    vuoto. Si controlla dopo l'effetto intero, non a metà: se perdono tutti insieme (Earthquake, Timetwister) la
    partita è pari."""
    if partita.vincitore:
        return
    perdenti = [g for g in partita.giocatori if g.vita <= 0 or g.veleno >= 10 or g.pescato_da_vuoto]
    for g in perdenti:
        motivo = (f"è a {g.vita} punti vita" if g.vita <= 0 else f"ha {g.veleno} segnalini veleno" if g.veleno >= 10
                  else "ha dovuto pescare da un grimorio vuoto")
        _log(partita, g.nome, "sconfitta", f"{g.nome} {motivo}")
    if len(perdenti) == len(partita.giocatori):
        partita.vincitore = PAREGGIO
        _log(partita, perdenti[0].nome, "pareggio", "Perdono entrambi: la partita è pari")
    elif perdenti:
        partita.vincitore = partita.avversario_di(perdenti[0].nome).nome
    if partita.vincitore:
        partita.scelta = None


def svuota_riserve(partita: Partita) -> None:
    """A fine fase le riserve si svuotano; con il mana burn (regola 93/94, opzione del formato) ogni mana
    inutilizzato fa perdere 1 vita."""
    for g in partita.giocatori:
        avanzato = sum(g.riserva.values())
        g.riserva = dict.fromkeys(g.riserva, 0)
        if avanzato and partita.mana_burn:
            modifica_vita(partita, g.nome, -avanzato, "(mana burn)")


def fine_combattimento(partita: Partita) -> None:
    """Le animazioni «until end of combat» (Jade Statue) finiscono con la fase di combattimento."""
    for g in partita.giocatori:
        for c in g[Zona.CAMPO]:
            if c.animata and c.animata_fino_combattimento:
                c.animata = None
                c.animata_fino_combattimento = False
                _log(partita, g.nome, "fine_animazione", f"{c.nome} torna a non essere una creatura", carta=c.id)
    statici.aggiorna(partita)


def passa_fase(partita: Partita) -> None:
    """Avanza di una fase; dopo la fase finale passa il turno all'avversario."""
    if partita.vincitore:
        raise AzioneIllegale("la partita è finita")
    if partita.pila:
        raise AzioneIllegale("non si cambia fase con la pila piena")
    if partita.scelta:
        raise AzioneIllegale("c'è una scelta in sospeso")
    svuota_riserve(partita)
    controlla_sconfitte(partita)
    if partita.vincitore:
        return
    if partita.fase == ORDINE_FASI[-1] and _scarta_fino_a_sette(partita):
        return  # l'umano sceglie cosa scartare; dopo la scelta passa_fase riparte (SEGUITI["fine_turno"])
    partita.priorita = partita.attivo
    partita.passaggi = 0
    partita.combattimento = None
    if partita.fase == Fase.COMBATTIMENTO:
        fine_combattimento(partita)
    i = ORDINE_FASI.index(partita.fase)
    if i + 1 < len(ORDINE_FASI):
        partita.fase = ORDINE_FASI[i + 1]
        _log(partita, partita.giocatore_attivo.nome, "fase", f"Fase: {partita.fase.value}")
        _automatismi_fase(partita)
        return
    # Fine turno: danni e effetti "fino alla fine del turno" svaniscono.
    for giocatore in partita.giocatori:
        giocatore.inversioni = []  # Reverse Damage e Circle of Protection: valgono fino a fine turno
        giocatore.circoli = []
        giocatore.occhi = []  # Eye for an Eye
        for c in giocatore[Zona.CAMPO]:
            c.azzera_stato_in_campo()
    _prossimo_turno(partita)


def _prossimo_turno(partita: Partita) -> None:
    """Sceglie chi gioca il turno dopo quello di `partita.attivo`: prima i turni extra (Time Walk, Time Vault), poi
    l'ordine normale. Un turno extra preso nel turno avversario (Time Vault) non cambia l'ordine: dopo di lui si
    riprende con chi avrebbe giocato (`turno_normale`), quindi giochi due turni di fila."""
    if partita.turni_extra:
        if partita.turno_normale is None:
            partita.turno_normale = 1 - partita.attivo
        i = [g.nome for g in partita.giocatori].index(partita.turni_extra.pop(0))
    elif partita.turno_normale is not None:
        i, partita.turno_normale = partita.turno_normale, None
    else:
        i = 1 - partita.attivo
    _inizia_turno(partita, i)


def _inizia_turno(partita: Partita, i: int, deciso: bool = False) -> None:
    """Time Vault: chi inizierebbe il turno con un Time Vault tappato può saltarlo per stapparlo (l'umano sceglie con
    una Scelta "salta_turno", l'AI gioca sempre il turno)."""
    chi = partita.giocatori[i]
    vault = next((c for c in chi[Zona.CAMPO] if c.tappata and speciali.salta_il_turno_per_stappare(c)), None)
    if vault and not deciso and chi.nome in partita.scelte_manuali:
        partita.scelta = Scelta(chi.nome, testo=f"{vault.nome} è tappato: salti il turno per stapparlo?",
                                tipo="salta_turno", dati={"indice": i, "carta": vault.id, "fonte": vault.nome})
        return
    partita.attivo = partita.priorita = i
    partita.turno += 1
    partita.fase = Fase.STAP
    g = partita.giocatore_attivo
    g.terre_giocate_nel_turno = 0
    azioni_di_stato(partita)  # effetti che scadono a un certo turno (Erhnam Djinn), aure su una Factory tornata terra
    _log(partita, g.nome, "turno", f"Turno {partita.turno} di {g.nome}")
    _automatismi_fase(partita)
    # Nello stap nessuno riceve la priorità: niente magie né abilità, si passa subito al mantenimento.
    if not partita.vincitore and not partita.pila and not partita.scelta:
        passa_fase(partita)


def rispondi_salta_turno(partita: Partita, giocatore: str, salta: bool) -> None:
    scelta = partita.scelta
    if scelta is None or scelta.tipo != "salta_turno":
        raise AzioneIllegale("ora non c'è da decidere se saltare il turno")
    if scelta.giocatore != giocatore:
        raise AzioneIllegale(f"tocca a {scelta.giocatore} scegliere")
    partita.scelta = None
    i = scelta.dati["indice"]
    if not salta:
        _inizia_turno(partita, i, deciso=True)
        return
    vault = partita.trova_in_campo(scelta.dati["carta"])
    if vault:
        vault[1].tappata = False
    _log(partita, giocatore, "salta_turno", f"{giocatore} salta il turno e stappa {scelta.dati['fonte']}")
    partita.attivo = i  # il turno saltato conta come giocato: si riparte da chi viene dopo
    _prossimo_turno(partita)


MANO_MASSIMA = 7


def _scarta_fino_a_sette(partita: Partita) -> bool:
    """A fine turno chi è di turno scarta fino ad avere 7 carte in mano. True se aspetta una scelta dell'umano."""
    g = partita.giocatore_attivo
    eccesso = len(g[Zona.MANO]) - MANO_MASSIMA
    if eccesso <= 0:
        return False
    if g.nome in partita.scelte_manuali:
        scegli_o_decidi(partita, g.nome, "fine turno", "scarta", list(g[Zona.MANO]),
                        f"Fine turno: hai {len(g[Zona.MANO])} carte in mano, scartane una (ancora {eccesso})",
                        seguito=("fine_turno",))
        return True
    from app.ai.avversaria import scelta_automatica
    for _ in range(eccesso):
        _applica_scelta(partita, g.nome, "scarta", scelta_automatica(partita, g.nome, "scarta", list(g[Zona.MANO])),
                        "fine turno: massimo 7 carte")
    return False


def _automatismi_fase(partita: Partita) -> None:
    g = partita.giocatore_attivo
    if partita.fase == Fase.STAP:
        _stap(partita)
    elif partita.fase == Fase.MANTENIMENTO:
        metti_inneschi(partita, "mantenimento")
        _inneschi_paralisi(partita)
        _inneschi_aure_terra(partita)
        _inneschi_dalle_rimosse(partita)
    elif partita.fase == Fase.PESCATA:
        pesca(partita, g.nome)
        controlla_sconfitte(partita)
        if not partita.vincitore:
            metti_inneschi(partita, "pescata")
    elif partita.fase in (Fase.PRINCIPALE_1, Fase.PRINCIPALE_2):
        # Mana Drain: alla prossima fase principale di chi l'ha lanciata (la 2 dello stesso turno, se era nella 1)
        for m in [m for m in partita.mana_ritardato if m[0] == g.nome and tuple(m[2:]) != (partita.turno, partita.fase)]:
            partita.mana_ritardato.remove(m)
            aggiungi_mana(partita, m[0], "C", m[1], "(Mana Drain)")
    elif partita.fase == Fase.FINALE:
        metti_inneschi(partita, "finale")
        _schiudi_le_uova(partita)
    elif partita.fase == Fase.COMBATTIMENTO:
        from app.engine import combattimento
        combattimento.inizia(partita)


def _stap(partita: Partita) -> None:
    """Stap del giocatore attivo. Winter Orb stappato: «players can't untap more than one land during their untap
    steps»: le altre si stappano, delle terre una sola (l'umano sceglie quale se sono diverse; l'AI con
    avversaria.terra_da_stappare)."""
    g = partita.giocatore_attivo
    orbi = speciali.orbi_stappati(partita)  # conta com'era prima dello stap
    terre, vecchi = [], []
    for c in g[Zona.CAMPO]:  # Rasputin: «if NAME started the turn untapped»
        c.stappata_a_inizio_turno = not c.tappata
    for c in g[Zona.CAMPO]:
        if speciali.resta_tappata(partita, c):  # Time Vault, Paralyze, Meekstone
            continue
        if orbi and c.is_terra and c.tappata:
            terre.append(c)
            continue
        if c.tappata and c.trattiene and speciali.ha_riga(c, speciali.PUO_RESTARE_TAPPATO):
            vecchi.append(c)  # Old Man of the Sea: si può lasciare tappato per tenere la creatura
            continue
        c.tappata = False
    _log(partita, g.nome, "stap", f"{g.nome} stappa i suoi permanenti")
    if vecchi and g.nome not in partita.scelte_manuali:
        from app.ai.avversaria import tiene_la_creatura_presa
        for c in vecchi:
            _applica_scelta(partita, g.nome, "resta_tappato" if tiene_la_creatura_presa(partita, g.nome, c)
                            else "stappa_vecchio", c, c.nome)
        vecchi = []
    da_chiedere = tuple(c.id for c in vecchi)
    if not terre:
        _chiedi_se_stappare(partita, da_chiedere)
        return
    fonte = orbi[0].nome
    if len(terre) == 1:
        _applica_scelta(partita, g.nome, "stappa_terra", terre[0], fonte)
    elif g.nome in partita.scelte_manuali and len({c.nome for c in terre}) > 1:
        partita.scelta = Scelta(g.nome, testo=f"{fonte}: puoi stappare una sola terra. Quale?", tipo="scegli",
                                dati={"carte": {c.id: c.nome for c in terre}, "fonte": fonte, "azione": "stappa_terra",
                                      "seguito": ("fine_stap", da_chiedere)})
        return
    else:
        from app.ai.avversaria import terra_da_stappare
        _applica_scelta(partita, g.nome, "stappa_terra", terra_da_stappare(partita, g.nome, terre), fonte)
    _chiedi_se_stappare(partita, da_chiedere)


def _chiedi_se_stappare(partita: Partita, vecchi: tuple[str, ...]) -> bool:
    """Old Man of the Sea dell'umano, uno alla volta: «you may choose not to untap». True se c'è da scegliere."""
    for n, id_carta in enumerate(vecchi):
        trovato = partita.trova_in_campo(id_carta)
        presa = partita.trova_in_campo(trovato[1].trattiene[0]) if trovato and trovato[1].trattiene else None
        if not presa:
            continue
        nome, creatura = trovato[1].nome, presa[1].nome
        partita.scelta = Scelta(trovato[0].nome, testo=f"{nome} tiene {creatura}, scegli se stapparlo", tipo="scegli", dati={
            "carte": {f"resta_tappato:{id_carta}": f"Resta tappato: tieni {creatura}",
                      f"stappa_vecchio:{id_carta}": f"Stappa: lasci andare {creatura}"},
            "fonte": nome, "azione": "resta_tappato", "seguito": ("fine_stap", vecchi[n + 1:])})
        return True
    return False


def fine_stap(partita: Partita, vecchi: tuple[str, ...] = ()) -> None:
    """Dopo una scelta dello stap (Winter Orb, Old Man of the Sea): la prossima, oppure si va al mantenimento."""
    if not _chiedi_se_stappare(partita, vecchi):
        passa_fase(partita)


def _inneschi_aure_terra(partita: Partita) -> None:
    """Nel mantenimento: Cursed Land (danni a chi controlla la terra incantata) e Worms of the Earth (ogni
    mantenimento, chiunque può sacrificare due terre o subire 5 danni per distruggerlo)."""
    attivo = partita.giocatore_attivo
    for g in partita.giocatori:
        for aura in list(g[Zona.CAMPO]):
            if (n := speciali.danni_maledizione(aura)) and any(c.id == aura.attaccata_a for c in attivo[Zona.CAMPO]):
                riga = next(r.strip() for r in aura.testo.splitlines() if speciali.CURSED_LAND.match(r.strip()))
                _metti_innesco(partita, g.nome, aura, Innesco(riga, "mantenimento", "ogni", "danno_quel_giocatore", n),
                               quel_giocatore=attivo.nome)
            if speciali.ha_riga(aura, speciali.VERMI[2]):
                _metti_innesco(partita, g.nome, aura, Innesco(speciali._riga_con_nome(aura, speciali.VERMI[2]),
                                                              "mantenimento", "ogni", "vermi"),
                               quel_giocatore=attivo.nome)
    partita.priorita = partita.attivo
