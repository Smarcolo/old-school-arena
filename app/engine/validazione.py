"""Controlli di legalità delle azioni. Ogni funzione ritorna None se l'azione è legale, altrimenti il motivo."""
from app.engine import mana, speciali
from app.engine.arabian_nights import di_arabian_nights
from app.engine.effetti import EFFETTI, bersaglio_legale
from app.engine.stato import Carta, Fase, Partita
from app.engine.zone import Zona

FASI_PRINCIPALI = {Fase.PRINCIPALE_1, Fase.PRINCIPALE_2}


class _NomiBersagli(dict):
    def __missing__(self, tipo):
        from app.engine.effetti import nome_tipo
        return nome_tipo(tipo)


NOMI_BERSAGLI = _NomiBersagli()


class AzioneIllegale(Exception):
    pass


def _mulligan_in_corso(partita: Partita) -> bool:
    return bool(partita.mulligan) and not all(s.finito for s in partita.mulligan.values())


def _priorita(partita: Partita, nome_giocatore: str) -> str | None:
    if partita.vincitore:
        return "la partita è finita"
    if partita.scelta:
        return f"prima {partita.scelta.giocatore} deve rispondere: {partita.scelta.testo}"
    if _mulligan_in_corso(partita):
        return "prima finite i mulligan"
    if partita.giocatore_con_priorita.nome != nome_giocatore:
        return "non hai la priorità"
    return None


def _velocita_stregoneria(partita: Partita, nome_giocatore: str, cosa: str) -> str | None:
    if partita.giocatore_attivo.nome != nome_giocatore:
        return f"{cosa} solo nel tuo turno"
    if partita.fase not in FASI_PRINCIPALI:
        return f"{cosa} solo in una fase principale"
    if partita.pila:
        return "la pila deve essere vuota"
    return None


def puo_giocare_terra(partita: Partita, nome_giocatore: str, carta: Carta) -> str | None:
    g = partita.giocatore(nome_giocatore)
    if partita.vincitore:
        return "la partita è finita"
    if motivo := vietata_da_bottiglia(partita, carta):
        return motivo
    if partita.scelta:
        return "c'è una scelta in sospeso"
    if _mulligan_in_corso(partita):
        return "prima finite i mulligan"
    if g is not partita.giocatore_attivo:
        return "puoi giocare terre solo nel tuo turno"
    if motivo := _velocita_stregoneria(partita, nome_giocatore, "le terre si giocano"):
        return motivo
    if motivo := _priorita(partita, nome_giocatore):
        return motivo
    if not carta.is_terra:
        return f"{carta.nome} non è una terra"
    from app.engine.speciali import vermi_in_campo
    if vermi := vermi_in_campo(partita):
        return f"con {vermi.nome} in campo nessuno può giocare terre"
    if carta not in g[Zona.MANO]:
        return f"{carta.nome} non è nella tua mano"
    if g.terre_giocate_nel_turno >= 1:
        return "hai già giocato una terra in questo turno"
    return None


def puo_tappare(partita: Partita, nome_giocatore: str, carta: Carta) -> str | None:
    g = partita.giocatore(nome_giocatore)
    # il mana si produce quando hai la priorità o quando devi pagare una scelta tua («paga»)
    if not (partita.scelta and partita.scelta.giocatore == nome_giocatore and not partita.vincitore):
        if motivo := _priorita(partita, nome_giocatore):
            return motivo
    if carta not in g[Zona.CAMPO]:
        return f"{carta.nome} non è sul tuo campo di battaglia"
    if carta.tappata:
        return f"{carta.nome} è già tappata"
    if partita.ha_debolezza_da_evocazione(carta):
        return f"{carta.nome} è entrata in questo turno e non può tappare"
    return None


def puo_usare_sogni(partita: Partita, nome_giocatore: str, carta: Carta) -> str | None:
    """Rasputin Dreamweaver: «Remove a dream counter: Add {C}.» Niente {T}: va bene anche tappato o appena entrato."""
    if not (partita.scelta and partita.scelta.giocatore == nome_giocatore and not partita.vincitore):
        if motivo := _priorita(partita, nome_giocatore):
            return motivo
    if carta not in partita.giocatore(nome_giocatore)[Zona.CAMPO]:
        return f"{carta.nome} non è sul tuo campo di battaglia"
    if getattr(carta, "sogni", 0) < 1:
        return f"{carta.nome} non ha più segnalini sogno"
    return None


def fonti_di_mana(partita: Partita, nome_giocatore: str, esclusa: Carta | None = None) -> list:
    """Fonti di mana (mana.FonteMana) su permanenti stappati che possono produrre mana adesso."""
    from dataclasses import replace
    from app.engine import speciali
    fonti = []
    terre_avversarie = partita.avversario_di(nome_giocatore)[Zona.CAMPO]
    aure = [a for g in partita.giocatori for a in g[Zona.CAMPO] if a.attaccata_a]
    for c in partita.giocatore(nome_giocatore)[Zona.CAMPO]:
        fonte = mana.fonte_in_partita(c, terre_avversarie)
        if fonte and fonte.sogno:  # Rasputin: una fonte da {C} per ogni segnalino sogno
            if c is not esclusa and puo_usare_sogni(partita, nome_giocatore, c) is None:
                fonti.extend(replace(fonte) for _ in range(c.sogni))
            continue
        if fonte and c is not esclusa and puo_tappare(partita, nome_giocatore, c) is None:
            # Psychic Venom sulla terra: tapparla costa vita come City of Brass (il pagamento la usa per ultima e
            # l'AI non si uccide); i danni veri li fa l'innesco in diventa_tappata, non tappa()
            if veleno := sum(speciali.danni_veleno(a) for a in aure if a.attaccata_a == c.id):
                fonte = replace(fonte, danno=fonte.danno + veleno)
            fonti.append(fonte)
    return fonti


def _colori_mancanti(riserva: dict[str, int], fonti: list, costo: dict[str, int]) -> str:
    """Per i messaggi: «: nessuna fonte che puoi usare adesso produce mana bianco» se un colore del costo non ha
    proprio fonti (né in riserva). Vuoto se il problema è solo la quantità."""
    from app.engine.stato import NOMI_COLORI
    mancanti = [NOMI_COLORI[c] for c in mana.COLORI
                if costo.get(c, 0) and not riserva.get(c, 0) and not any(c in f.colori for f in fonti)]
    if not mancanti:
        return ""
    return f": nessuna fonte che puoi usare adesso produce mana {' né '.join(mancanti)}"


def _quanto_manca(partita: Partita, nome_giocatore: str, fonti: list, costo: dict[str, int], artefatto: bool = False) -> str:
    """Per i messaggi: «: servono 4 mana e ne hai 3 (Diamond Valley non dà mana)». Vuoto se il mana basterebbe come
    numero (allora il problema è il colore)."""
    g = partita.giocatore(nome_giocatore)
    servono = sum(n for k, n in costo.items() if k != "X")
    hai = (sum(n for k, n in g.riserva.items() if artefatto or k != "A")
           + sum(f.quantita for f in fonti if artefatto or not f.solo_artefatti))
    if hai >= servono:
        return ""
    terre_avversarie = partita.avversario_di(nome_giocatore)[Zona.CAMPO]
    senza = sorted({c.nome for c in g[Zona.CAMPO]
                    if c.is_terra and not c.tappata and mana.fonte_in_partita(c, terre_avversarie) is None})
    nota = f" ({' e '.join(senza)} non {'dà' if len(senza) == 1 else 'danno'} mana)" if senza else ""
    return f": {'serve' if servono == 1 else 'servono'} {servono} mana e ne hai {hai}{nota}"


def _motivo_bersaglio(partita: Partita, rif: str, fonte: Carta, altrimenti: str) -> str:
    from app.engine.stato import NOMI_COLORI
    oggetto = partita.risolvi_bersaglio(rif)
    if isinstance(oggetto, Carta) and oggetto.protetta_da(fonte):
        colori = ", ".join(NOMI_COLORI[c] for c in sorted(oggetto.protezioni & fonte.caratteristiche_protezione))
        return f"{oggetto.nome} ha protezione {'dagli' if colori == 'artefatti' else 'dal'} {colori}"
    return altrimenti


def tipo_bersaglio(carta: Carta) -> str | None:
    from app.engine.statici import is_aura_artefatto, is_aura_creatura, is_aura_terra
    if speciali.is_animate_dead(carta):  # Animate Dead: una carta creatura in un cimitero qualsiasi
        return "creatura_in_un_cimitero"
    if is_aura_creatura(carta):
        return "creatura"
    if is_aura_terra(carta):
        return "terra"
    if is_aura_artefatto(carta):  # Steal Artifact
        return "artefatto_da_incantare"
    if carta.copia_artefatto:  # l'artefatto da copiare si sceglie al lancio, come il bersaglio di un'aura
        return "artefatto"
    effetto = EFFETTI.get(carta.nome)
    return effetto.bersaglio if effetto else None


def puo_lanciare(partita: Partita, nome_giocatore: str, carta: Carta, bersagli: list[str] | None = None,
                 x: int = 0) -> str | None:
    g = partita.giocatore(nome_giocatore)
    if partita.combattimento and partita.combattimento.attesa_bloccanti:
        return "prima vanno dichiarati i bloccanti"
    if motivo := _priorita(partita, nome_giocatore):
        return motivo
    if motivo := vietata_da_bottiglia(partita, carta):
        return motivo
    if carta not in g[Zona.MANO]:
        return f"{carta.nome} non è nella tua mano"
    if carta.is_terra:
        return f"{carta.nome} è una terra: si gioca, non si lancia"
    if not carta.is_istantaneo:
        if motivo := _velocita_stregoneria(partita, nome_giocatore, f"{carta.nome} si può lanciare"):
            return motivo
    if not carta.is_permanente and carta.nome not in EFFETTI:
        return f"l'effetto di {carta.nome} non è ancora implementato"
    if carta.is_aura and tipo_bersaglio(carta) is None:
        return f"{carta.nome}: questo tipo di aura non è ancora gestito"
    if bersagli is not None:  # None = controlla solo se è lanciabile, senza ancora il bersaglio
        tipo = tipo_bersaglio(carta)
        massimo = max_bersagli(carta)
        if tipo and not bersagli:
            return f"{carta.nome} ha bisogno di un bersaglio ({NOMI_BERSAGLI[tipo]})"
        if tipo and massimo and len(bersagli) > massimo:
            return f"{carta.nome} ha un solo bersaglio" if massimo == 1 else f"{carta.nome} ha al massimo {massimo} bersagli"
        if len(set(bersagli)) != len(bersagli):
            return "lo stesso bersaglio non si può scegliere due volte"
        for rif in bersagli if tipo else []:
            if not bersaglio_legale(partita, tipo, rif, carta):
                return _motivo_bersaglio(partita, rif, carta, f"bersaglio non valido per {carta.nome}: serve {NOMI_BERSAGLI[tipo]}")
        if not tipo and bersagli:
            return f"{carta.nome} non ha bersagli"
    if x < 0:
        return "X non può essere negativo"
    costo = costo_di_lancio(carta, x, len(bersagli or []), partita)
    fonti = fonti_di_mana(partita, nome_giocatore)
    if mana.piano_pagamento(g.riserva, fonti, costo, "Artifact" in carta.tipo) is None:
        con = f" con X={x}" if "X" in carta.costo else ""
        extra = f" per {len(bersagli)} bersagli" if bersagli and len(bersagli) > 1 else ""
        return (f"non hai abbastanza mana per {carta.nome} ({carta.costo}{con}{extra})"
                + (_colori_mancanti(g.riserva, fonti, costo)
                   or _quanto_manca(partita, nome_giocatore, fonti, costo, "Artifact" in carta.tipo)))
    return None


def max_bersagli(carta: Carta) -> int:
    effetto = EFFETTI.get(carta.nome)
    return effetto.max_bersagli if effetto else 1


def costo_di_lancio(carta: Carta, x: int = 0, n_bersagli: int = 1, partita: Partita | None = None) -> dict[str, int]:
    """Costo con X scelto, più l'eventuale costo per ogni bersaglio oltre il primo (Fireball) e Gloom (con la
    partita)."""
    costo = mana.con_x(mana.analizza_costo(carta.costo), x)
    if tassa := speciali.tassa_gloom(partita, carta):
        costo["generico"] = costo.get("generico", 0) + tassa
    effetto = EFFETTI.get(carta.nome)
    if effetto and effetto.x_colore and x:  # la parte X si paga solo con quel colore (Drain Life)
        quante = mana.analizza_costo(carta.costo).get("X", 0) * x
        costo["generico"] -= quante
        costo[effetto.x_colore] = costo.get(effetto.x_colore, 0) + quante
    if effetto and effetto.costo_per_bersaglio and n_bersagli > 1:
        for colore, q in mana.analizza_costo(effetto.costo_per_bersaglio).items():
            costo[colore] = costo.get(colore, 0) + q * (n_bersagli - 1)
    return costo


def costo_abilita(partita: Partita | None, carta: Carta, abilita) -> dict[str, int]:
    """Il costo di mana di un'abilità, con Gloom sulle abilità degli incantesimi bianchi."""
    costo = mana.analizza_costo(abilita.costo_mana)
    if tassa := speciali.tassa_gloom_abilita(partita, carta):
        costo["generico"] = costo.get("generico", 0) + tassa
    return costo


def vietata_da_bottiglia(partita: Partita, carta: Carta) -> str | None:
    """City in a Bottle: niente magie né terre con un nome di Arabian Nights."""
    if di_arabian_nights(carta.nome) and speciali.in_campo_con(partita, speciali.BOTTIGLIA[1]):
        return f"con City in a Bottle in campo non si gioca {carta.nome} (è di Arabian Nights)"
    return None


def puo_passare(partita: Partita, nome_giocatore: str) -> str | None:
    if partita.combattimento and partita.combattimento.attesa_bloccanti:
        return "prima vanno dichiarati i bloccanti (anche «nessun blocco»)"
    return _priorita(partita, nome_giocatore)


def puo_attivare(partita: Partita, nome_giocatore: str, carta: Carta, abilita, bersagli: list[str] | None = None) -> str | None:
    """abilita è un AbilitaAttivata di quella carta. bersagli None = controlla solo se è attivabile."""
    if partita.combattimento and partita.combattimento.attesa_bloccanti:
        return "prima vanno dichiarati i bloccanti"
    if motivo := _priorita(partita, nome_giocatore):
        return motivo
    if carta not in partita.giocatore(nome_giocatore)[Zona.CAMPO]:
        return f"{carta.nome} non è sul tuo campo di battaglia"
    if abilita.solo_nel_mantenimento and (partita.giocatore_attivo.nome != nome_giocatore
                                          or partita.fase != Fase.MANTENIMENTO):
        return f"{carta.nome}: si attiva solo nel tuo mantenimento"
    if abilita.solo_in_combattimento and partita.fase != Fase.COMBATTIMENTO:
        return f"{carta.nome}: si attiva solo durante il combattimento"
    if abilita.solo_nel_tuo_turno and partita.giocatore_attivo.nome != nome_giocatore:
        return f"{carta.nome}: si attiva solo nel tuo turno"
    if abilita.tappa and (motivo := puo_tappare(partita, nome_giocatore, carta)):
        return motivo
    if abilita.togli_segnalino and carta.segnalini < 1:
        return f"{carta.nome} non ha segnalini +1/+1 da togliere"
    if getattr(abilita, "togli_sogno", False) and getattr(carta, "sogni", 0) < 1:
        return f"{carta.nome} non ha segnalini sogno da togliere"
    if (vita := getattr(abilita, "costo_vita", 0)) > partita.giocatore(nome_giocatore).vita:
        return f"{carta.nome}: servono {vita} punti vita da pagare"
    if abilita.solo_con_sette and len(partita.giocatore(nome_giocatore)[Zona.MANO]) != 7:
        return f"{carta.nome}: si attiva solo con esattamente sette carte in mano"
    if abilita.sacrifica_tipo and not da_sacrificare(partita, nome_giocatore, carta, abilita.sacrifica_tipo):
        return {"artefatto": "non hai un artefatto da sacrificare", "creatura": "non hai una creatura da sacrificare",
                "foresta": "non hai una Foresta da sacrificare"}[abilita.sacrifica_tipo]
    fonti = fonti_di_mana(partita, nome_giocatore, carta if abilita.tappa else None)
    riserva, costo = partita.giocatore(nome_giocatore).riserva, costo_abilita(partita, carta, abilita)
    if mana.piano_pagamento(riserva, fonti, costo) is None:
        return (f"non hai abbastanza mana per l'abilità di {carta.nome} ({abilita.costo_mana})"
                + (_colori_mancanti(riserva, fonti, costo) or _quanto_manca(partita, nome_giocatore, fonti, costo)))
    if bersagli is not None:
        if abilita.bersaglio and len(bersagli) != 1:
            return f"l'abilità di {carta.nome} ha bisogno di un bersaglio ({NOMI_BERSAGLI[abilita.bersaglio]})"
        if abilita.bersaglio and not bersaglio_legale(partita, abilita.bersaglio, bersagli[0], carta,
                                                          nome_giocatore):
            return _motivo_bersaglio(partita, bersagli[0], carta, f"bersaglio non valido: serve {NOMI_BERSAGLI[abilita.bersaglio]}")
    return None


def da_sacrificare(partita: Partita, nome_giocatore: str, fonte: Carta, tipo: str) -> list[Carta]:
    """Permanenti che si possono sacrificare per un costo «Sacrifice an artifact / a creature / a Forest» (le terre
    doppie con il tipo Forest contano: Bayou, Savannah...)."""
    def adatto(c: Carta) -> bool:
        if tipo == "foresta":
            return c.is_terra and "Forest" in c.tipo_attuale
        return ("Artifact" in c.tipo_attuale) if tipo == "artefatto" else c.is_creatura
    return [c for c in partita.giocatore(nome_giocatore)[Zona.CAMPO] if adatto(c)]
