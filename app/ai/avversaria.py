"""Avversaria AI. Fa una sola azione per chiamata e viene richiamata finché ha la priorità.

Priorità delle scelte:
0. In combattimento: dichiara attaccanti e bloccanti quando tocca a lei.
1. Rigenerazione o Giant Growth per salvare una sua creatura (da un danno in pila o in combattimento);
   Giant Growth anche per chiudere la partita.
2. Lightning Bolt o un'abilità di danno su una creatura avversaria che muore (anche in risposta).
3. Nel suo turno, fase principale, pila vuota: terra, poi la creatura più cara che può pagare.
4. Sempre nella sua fase principale: Lightning Bolt all'avversario se non ci sono creature da uccidere.
5. Dopo i blocchi: pompa gli attaccanti non bloccati (es. firebreathing) con il mana che ha.
6. Nella fase finale dell'avversario: abilità di danno a {T} rimaste stappate sull'avversario.
7. Altrimenti passa.
"""
from app.ai import politiche, ricerca
from app.ai.politiche import TERRE_BASE
from app.engine import azioni, combattimento, mana, speciali, statici
from app.engine.abilita import analizza_abilita
from app.engine.carte_implementate import CARTE_MIGLIORI, valore_carta
from app.engine.effetti import bersaglio_legale
from app.engine.inneschi import analizza_inneschi
from app.engine.stato import ORDINE_FASI, Carta, Fase, Partita
from app.engine.validazione import FASI_PRINCIPALI, fonti_di_mana, puo_attivare, puo_giocare_terra, puo_lanciare
from app.engine.zone import Zona

DANNI_BOLT = 3
BRUCIATURE = ("Lightning Bolt", "Chain Lightning")  # 3 danni a qualsiasi bersaglio: stesso uso


def _dolore(partita: Partita, nome: str, costo: dict[str, int], esclusa: Carta | None = None) -> int:
    """Danni che si infliggerebbe pagando quel costo (City of Brass tappata nel pagamento)."""
    from app.engine.validazione import fonti_di_mana
    piano = mana.piano_pagamento(partita.giocatore(nome).riserva, fonti_di_mana(partita, nome, esclusa), costo)
    return sum(f.danno for f, _ in piano) if piano else 0


def _meglio_aspettare(partita: Partita, nome: str, fai) -> bool:
    """Da esperta (ricerca.py): confronta «lo faccio adesso» con «passo e aspetto». `fai(p)` esegue l'azione su una
    copia della partita."""
    if not ricerca.accesa():
        return False
    return ricerca.scegli(partita, nome, ["fai", "aspetta"],
                          lambda p, o: fai(p) if o == "fai" else azioni.passa_priorita(p, nome)) == 1


def _lancia(partita: Partita, nome: str, carta: Carta, bersagli: list[str] | None = None, x: int = 0,
            pensaci: bool = False) -> bool:
    """Lancia, tranne se il pagamento la ucciderebbe (City of Brass a 1 punto vita) o se, con `pensaci`, la ricerca
    dice che è meglio aspettare: allora False."""
    from app.engine.validazione import costo_di_lancio
    costo = costo_di_lancio(carta, x, len(bersagli or []), partita)
    if partita.giocatore(nome).vita <= _dolore(partita, nome, costo):
        return False
    if not paga_il_vuoto(partita, nome, costo):
        return False
    fonti = None
    if (factory := factory_per_difendersi(partita, nome)) and not _magia_che_difende(partita, nome, carta, bersagli):
        fonti = pagamento_senza_la_factory(partita, nome, factory, costo, "Artifact" in carta.tipo,
                                           azioni.colori_che_servono(partita.giocatore(nome), carta))
        if fonti is None:
            return False  # pagarla tapperebbe la Factory che le serve per bloccare: aspetta

    def fai(p):
        copia = next(c for c in p.giocatore(nome)[Zona.MANO] if c.id == carta.id)
        azioni.lancia(p, nome, copia, bersagli, x, _stesse_fonti(p, fonti))
    if pensaci and _meglio_aspettare(partita, nome, fai):
        return False
    azioni.lancia(partita, nome, carta, bersagli, x, fonti)
    return True


def _attiva(partita: Partita, nome: str, fonte: Carta, ab, bersagli: list[str] | None = None, margine: int = 0,
            pensaci: bool = False, sacrificio: Carta | None = None) -> bool:
    """Attiva, tranne se pagare la porterebbe a `margine` punti vita o meno (City of Brass) o se, con `pensaci`, la
    ricerca dice che è meglio aspettare: allora False."""
    from app.engine.validazione import costo_abilita
    dolore = _dolore(partita, nome, costo_abilita(partita, fonte, ab), fonte)
    if dolore and partita.giocatore(nome).vita - dolore <= margine:
        return False
    fonti = None
    costo = mana.analizza_costo(ab.costo_mana) if ab.costo_mana else {}
    if (costo and (factory := factory_per_difendersi(partita, nome)) and factory is not fonte
            and not _abilita_che_difende(partita, nome, fonte, bersagli)):
        from app.engine.validazione import costo_abilita
        fonti = pagamento_senza_la_factory(partita, nome, factory, costo_abilita(partita, fonte, ab), False, "",
                                           esclusa=fonte)
        if fonti is None:
            return False

    def fai(p):
        copia = p.trova_in_campo(fonte.id)[1]
        azioni.attiva(p, nome, copia, analizza_abilita(copia)[ab.indice], bersagli,
                      p.trova_in_campo(sacrificio.id)[1] if sacrificio else None, _stesse_fonti(p, fonti))
    if pensaci and _meglio_aspettare(partita, nome, fai):
        return False
    azioni.attiva(partita, nome, fonte, ab, bersagli, sacrificio, fonti)
    return True


def _si_puo_ferire(partita: Partita, nome: str, ab) -> bool:
    """Brothers of Fire fa 1 danno anche a lei: non a 3 vite o meno, se non c'è Ali from Cairo."""
    in_arrivo = sum(getattr(o.abilita, "danni_a_te", 0) for o in partita.pila if o.abilita and o.controllore == nome)
    return (not getattr(ab, "danni_a_te", 0) or partita.giocatore(nome).vita - in_arrivo > 3
            or politiche.protetta_da_ali(partita, nome))


def _danni_oggetto(oggetto) -> int:
    """Danni che un oggetto in pila infliggerà al suo bersaglio (0 se non è un danno noto)."""
    if oggetto.abilita:
        return oggetto.abilita.danni if oggetto.abilita.tipo == "danno" else 0
    return DANNI_BOLT if oggetto.carta.nome in BRUCIATURE else 0


def danni_in_arrivo_da(partita: Partita, nome: str, fonte: Carta) -> float:
    """Stima dei danni che `fonte` sta per farle: magie e abilità in pila contro di lei, attaccanti non bloccati
    (poi bloccati da poco), altrimenti la forza delle creature avversarie (dimezzata: forse non attaccano)."""
    for o in partita.pila:
        if o.carta is fonte and o.controllore != nome and f"giocatore:{nome}" in o.bersagli:
            return max(_danni_oggetto(o), o.x, 1)
    comb = partita.combattimento
    if comb and fonte.id in comb.attaccanti and partita.giocatore_attivo.nome != nome:
        return fonte.forza_attuale if not comb.blocchi.get(fonte.id) else fonte.forza_attuale / 10
    if fonte.is_creatura and fonte in partita.avversario_di(nome)[Zona.CAMPO]:
        return fonte.forza_attuale / 2
    return 0


def attaccanti_liberi(partita: Partita, nome: str) -> list[Carta]:
    """Attaccanti avversari che la colpiranno: dopo i blocchi quelli non bloccati; prima, quelli che nessuna sua
    creatura può bloccare."""
    comb = partita.combattimento
    if not comb or comb.danni_inflitti or partita.giocatore_attivo.nome == nome:
        return []
    attaccanti = [t[1] for i in comb.attaccanti if (t := partita.trova_in_campo(i)) and t[1].forza_attuale > 0]
    if comb.bloccanti_dichiarati:
        return [a for a in attaccanti if not comb.blocchi.get(a.id)]
    bloccanti = combattimento.possibili_bloccanti(partita, nome)
    return [a for a in attaccanti
            if all(combattimento.puo_bloccare_contro(partita, nome, b, a) is not None for b in bloccanti)]


def fonti_minacciose(partita: Partita, nome: str) -> list[Carta]:
    """Le fonti che stanno per farle danni adesso: magie e abilità avversarie in pila contro di lei, attaccanti non
    bloccati dopo i blocchi."""
    fonti = [o.carta for o in partita.pila if o.controllore != nome and f"giocatore:{nome}" in o.bersagli
             and max(_danni_oggetto(o), o.x) > 0]
    return fonti + attaccanti_liberi(partita, nome)


def danni_minacciati(partita: Partita, nome: str) -> float:
    """Danni che stanno per arrivarle adesso: magie e abilità avversarie in pila contro di lei e attaccanti non
    bloccati dopo i blocchi."""
    totale = sum(max(_danni_oggetto(o), o.x) for o in partita.pila
                 if o.controllore != nome and f"giocatore:{nome}" in o.bersagli)
    return totale + sum(a.forza_attuale for a in attaccanti_liberi(partita, nome))


def _danni_in_arrivo(partita: Partita, nome: str, creatura: Carta) -> int:
    """Danni che le magie e abilità dell'AI già in pila stanno per infliggere a quella creatura."""
    return sum(_danni_oggetto(o) for o in partita.pila
               if o.controllore == nome and o.bersagli == [f"carta:{creatura.id}"])


def _vita(c: Carta) -> int:
    return c.costituzione_attuale - c.danni


def _danni_in_combattimento(partita: Partita, c: Carta) -> int:
    """Stima dei danni che c subirà in combattimento."""
    comb = partita.combattimento
    if c.id in comb.blocchi:
        return sum(t[1].forza_attuale for i in comb.blocchi[c.id]
                   if (t := partita.trova_in_campo(i)) and not c.protetta_da(t[1]))
    for attaccante, bloccanti in comb.blocchi.items():
        if c.id in bloccanti and (t := partita.trova_in_campo(attaccante)) and not c.protetta_da(t[1]):
            return t[1].forza_attuale
    return 0


def _rigenerazione_pronta(partita: Partita, nome: str, c: Carta):
    """L'abilità di rigenerazione di c, se si può attivare adesso."""
    return next((ab for ab in analizza_abilita(c) if ab.tipo == "rigenera"
                 and puo_attivare(partita, nome, c, ab) is None), None)


def _potra_rigenerare(partita: Partita, nome: str, c: Carta) -> bool:
    """Per valutare i blocchi: c ha la rigenerazione e il mana per pagarla (si attiverà dopo la dichiarazione)."""
    from app.engine.validazione import fonti_di_mana
    for ab in analizza_abilita(c):
        if ab.tipo == "rigenera":
            fonti = fonti_di_mana(partita, nome, c)
            if mana.piano_pagamento(partita.giocatore(nome).riserva, fonti, mana.analizza_costo(ab.costo_mana)) is not None:
                return True
    return False


def da_rigenerare(partita: Partita, nome: str) -> tuple[Carta, object] | None:
    """Una creatura dell'AI senza scudo che sta per morire (danno in cima alla pila o combattimento) e può rigenerare."""
    minacciate: list[Carta] = []
    if partita.pila:
        cima = partita.pila[-1]
        if cima.abilita is not None and cima.abilita.tipo == "distruggi_tutto":  # Disk, anche il suo
            minacciate = [c for c in partita.giocatore(nome)[Zona.CAMPO] if c.is_creatura]
        elif cima.controllore != nome and cima.bersagli:
            bersaglio = partita.risolvi_bersaglio(cima.bersagli[0])
            if isinstance(bersaglio, Carta) and _vita(bersaglio) <= _danni_oggetto(cima):
                minacciate.append(bersaglio)
    else:
        comb = partita.combattimento
        if comb and comb.bloccanti_dichiarati and not comb.danni_inflitti:
            in_combattimento = set(comb.attaccanti) | comb.bloccanti()
            minacciate = [c for c in partita.giocatore(nome)[Zona.CAMPO]
                          if c.id in in_combattimento and _vita(c) <= _danni_in_combattimento(partita, c)]
    for c in minacciate:
        if c in partita.giocatore(nome)[Zona.CAMPO] and not c.scudi_rigenerazione and not c.disintegrata:
            if ab := _rigenerazione_pronta(partita, nome, c):
                return c, ab
    return None


def bersaglio_growth(partita: Partita, nome: str, growth: Carta | None = None) -> Carta | None:
    """Creatura dell'AI da salvare (o con cui chiudere la partita) con +3/+3, se c'è."""
    mie = [c for c in partita.giocatore(nome)[Zona.CAMPO] if c.is_creatura and not c.protetta_da(growth)]
    if partita.pila:
        cima = partita.pila[-1]
        if cima.controllore != nome and cima.bersagli:
            bersaglio = partita.risolvi_bersaglio(cima.bersagli[0])
            danni = _danni_oggetto(cima)
            if bersaglio in mie and _vita(bersaglio) <= danni < _vita(bersaglio) + 3:
                return bersaglio
        return None
    comb = partita.combattimento
    if not comb or not comb.bloccanti_dichiarati or comb.danni_inflitti:
        return None
    in_combattimento = set(comb.attaccanti) | comb.bloccanti()
    for c in mie:
        if c.id in in_combattimento and _vita(c) <= _danni_in_combattimento(partita, c) < _vita(c) + 3:
            return c
    if partita.giocatore_attivo.nome == nome:
        avversario = partita.avversario_di(nome)
        liberi = [t[1] for i in comb.attaccanti if i not in comb.blocchi and (t := partita.trova_in_campo(i))]
        if liberi and sum(c.forza_attuale for c in liberi) < avversario.vita <= sum(c.forza_attuale for c in liberi) + 3:
            return liberi[0]
    return None


def bersaglio_copia_chain(partita: Partita, nome: str, carta: Carta) -> str | None:
    """Colpita da Chain Lightning con {R}{R} disponibile: la copia è un Lightning Bolt gratis in più, quindi la usa
    sempre (prima su una creatura che muore, altrimenti sull'avversario)."""
    if migliore := _creatura_uccidibile(partita, nome, DANNI_BOLT, carta):
        return f"carta:{migliore.id}"
    return f"giocatore:{partita.avversario_di(nome).nome}"


def bersaglio_di_fork(partita: Partita, nome: str, copia, legali: list[str]) -> str | None:
    """Il bersaglio della copia di Fork (None = quello di prima, se va ancora bene)."""
    avv = partita.avversario_di(nome)
    carta, io, lui = copia.carta, f"giocatore:{nome}", f"giocatore:{avv.nome}"
    if carta.nome in BRUCIATURE or carta.nome in ("Fireball", "Disintegrate", "Drain Life", "Psionic Blast"):
        danni = {"Psionic Blast": 4}.get(carta.nome, copia.x or DANNI_BOLT)
        if danni < avv.vita:
            # non la stessa creatura che muore già per la magia copiata
            vittime = [c for c in avv[Zona.CAMPO] if c.is_creatura and f"carta:{c.id}" in legali and 0 < _vita(c) <= danni
                       and c.forza_attuale >= 2 and not _danni_in_arrivo(partita, nome, c)]
            if vittime:
                return f"carta:{max(vittime, key=lambda c: (c.forza_attuale, c.id)).id}"
        return lui if lui in legali else None
    if carta.nome in ("Ancestral Recall", "Braingeyser"):
        return io if io in legali else None
    if all(r.startswith("giocatore:") for r in legali):
        return lui if lui in legali else None
    nemiche = [r for r in legali if (o := partita.risolvi_bersaglio(r)) is not None
               and (r.startswith("pila:") and o.controllore != nome or r.startswith("carta:") and o in avv[Zona.CAMPO])]
    if carta.nome in ("Giant Growth", "Righteousness"):
        return next((r for r in legali if r not in nemiche), None)
    altre = [r for r in nemiche if r not in copia.bersagli] or nemiche
    if altre and altre[0].startswith("pila:"):
        return altre[-1]  # la magia avversaria più in alto
    return max(altre, key=lambda r: politiche.valore_per_orb(partita.risolvi_bersaglio(r)), default=None)


def bolt_pagabili(partita: Partita, nome: str) -> int:
    """Quanti Bolt (o Chain Lightning) della mano si possono lanciare adesso con il mana che c'è: i danni si contano per
    mana, non per carte (Valerio Gregori, Mondiale 2022: due Bolt e una sola fonte rossa non fanno 6)."""
    from app.engine.validazione import fonti_di_mana
    g = partita.giocatore(nome)
    in_mano = sum(1 for c in g[Zona.MANO] if c.nome in BRUCIATURE)
    fonti = fonti_di_mana(partita, nome)
    for n in range(in_mano, 0, -1):
        if mana.piano_pagamento(g.riserva, fonti, {"generico": 0, "R": n}) is not None:
            return n
    return 0


def mirror_pronto(partita: Partita, chi: str) -> bool:
    """`chi` ha un Mirror Universe stappato: portarlo a poca vita a piccoli passi è un regalo (n00bcon 2024)."""
    return any(c.nome == "Mirror Universe" and not c.tappata for c in partita.giocatore(chi)[Zona.CAMPO])


def risposta_a_balance(partita: Partita, nome: str) -> bool:
    """In cima alla pila c'è un Balance avversario e lei ha più creature: uccidere le sue creature adesso le
    farebbe solo sacrificare di più (report di DreamyDiamondWalls)."""
    if not partita.pila:
        return False
    cima = partita.pila[-1]
    if cima.carta.nome != "Balance" or cima.controllore == nome or cima.abilita:
        return False
    def creature(chi):
        return sum(1 for c in partita.giocatore(chi)[Zona.CAMPO] if c.is_creatura)
    return creature(nome) > creature(partita.avversario_di(nome).nome)


def bersaglio_bolt(partita: Partita, nome: str, bolt: Carta | None = None) -> str | None:
    avversario = partita.avversario_di(nome)
    if avversario.vita <= DANNI_BOLT * bolt_pagabili(partita, nome):
        return f"giocatore:{avversario.nome}"
    if risposta_a_balance(partita, nome):
        return None
    if migliore := _creatura_uccidibile(partita, nome, DANNI_BOLT, bolt):
        return f"carta:{migliore.id}"
    if mirror_pronto(partita, avversario.nome):
        return None  # o lo si uccide in un colpo o niente: con il Mirror scambierebbe la vita
    if partita.pila:
        return None
    if bolt is not None and "Instant" in bolt.tipo:
        # da esperta: in faccia solo alla fine del turno avversario, così fino ad allora può ancora colpire
        # la creatura che l'avversario lancia nel suo turno
        momento = partita.giocatore_attivo.nome != nome and partita.fase == Fase.FINALE
    else:  # Chain Lightning è una stregoneria
        momento = partita.giocatore_attivo.nome == nome and partita.fase in FASI_PRINCIPALI
    return f"giocatore:{avversario.nome}" if momento else None


def valore_terra(c: Carta) -> tuple:
    """Quanto conta una terra per chi la controlla: le non base (doppie, Library, Mishra's Factory...) di più, poi
    quelle che producono più colori."""
    fonte = mana.mana_prodotto(c)
    return (c.nome not in TERRE_BASE, len(fonte.colori) if fonte else 0, not c.tappata)


def paga_il_vuoto(partita: Partita, nome: str, costo: dict[str, int]) -> bool:
    """Nether Void: con {3} in più per ogni Nether Void in campo, la magia si paga ancora? Altrimenti verrebbe
    neutralizzata: meglio non lanciarla."""
    from app.engine import speciali
    from app.engine.validazione import fonti_di_mana
    vuoti = len(speciali.vuoti_del_nulla(partita))
    if not vuoti:
        return True
    totale = dict(costo)
    totale["generico"] = totale.get("generico", 0) + 3 * vuoti
    return mana.piano_pagamento(partita.giocatore(nome).riserva, fonti_di_mana(partita, nome), totale) is not None


def _fonti_non_terra(partita: Partita, chi: str) -> int:
    return sum(1 for c in partita.giocatore(chi)[Zona.CAMPO] if not c.is_terra and mana.mana_prodotto(c))


def _fonti(partita: Partita, chi: str) -> int:
    return sum(1 for c in partita.giocatore(chi)[Zona.CAMPO] if mana.mana_prodotto(c))


def decidi_vermi(partita: Partita, nome: str, vermi: Carta) -> str | None:
    """Worms of the Earth nel mantenimento: «vermi_terre» (sacrifica due terre), «vermi_danni» (5 danni) o None.
    I suoi Worms non li toglie mai. Quelli avversari: li toglie solo se le servono terre (ne ha in mano e poche in
    campo) e se lo può permettere."""
    if any(c is vermi for c in partita.giocatore(nome)[Zona.CAMPO]):
        return None
    g = partita.giocatore(nome)
    terre_in_campo = sum(1 for c in g[Zona.CAMPO] if c.is_terra)
    terre_in_mano = sum(1 for c in g[Zona.MANO] if c.is_terra)
    if not terre_in_mano:
        return None
    if terre_in_campo >= 6:
        return "vermi_terre"  # ne ha abbastanza: due in meno, poi rigioca quelle in mano
    if terre_in_campo < 5 and g.vita > 10 and g.vita - 5 > _forza_avversaria(partita, nome):
        return "vermi_danni"
    return None


def _forza_avversaria(partita: Partita, nome: str) -> int:
    return sum(c.forza_attuale for c in partita.avversario_di(nome)[Zona.CAMPO] if c.is_creatura)


def terra_da_stappare(partita: Partita, nome: str, terre: list[Carta]) -> Carta:
    """Winter Orb: la terra da stappare è quella che dà i colori che servono alle carte in mano."""
    servono = {k for c in partita.giocatore(nome)[Zona.MANO] if not c.is_terra
               for k in mana.analizza_costo(c.costo) if k in mana.COLORI}

    def utile(c: Carta) -> tuple:
        fonte = mana.mana_prodotto(c)
        colori = set(fonte.colori) if fonte else set()
        return (len(colori & servono), bool(fonte), valore_terra(c))
    return max(terre, key=utile)


def terra_per_kudzu(partita: Partita, nome: str, terre: list[Carta]) -> Carta | None:
    """Kudzu, dopo aver distrutto una sua terra: lo sposta sulla terra avversaria migliore (mai su una sua)."""
    sue = [c for c in terre if c in partita.avversario_di(nome)[Zona.CAMPO]]
    return max(sue, key=valore_terra) if sue else None


def bersaglio_aura(partita: Partita, nome: str, aura: Carta) -> Carta | None:
    """Le aure di potenziamento vanno sulla propria creatura più forte che possono incantare; Paralyze (su una
    stappata) e Control Magic sulla creatura avversaria più forte; Kudzu sulla terra avversaria migliore."""
    from app.engine import speciali
    if speciali.is_animate_dead(aura):  # va su un cimitero: vedi rianimazione()
        return None
    if statici.is_aura_terra(aura):
        gia = {a.attaccata_a for g in partita.giocatori for a in g[Zona.CAMPO]
               if statici.is_aura_terra(a) and a.nome == aura.nome}
        terre = [c for c in partita.avversario_di(nome)[Zona.CAMPO] if c.is_terra and not c.protetta_da(aura)
                 and c.id not in gia]  # due Kudzu sulla stessa terra: il secondo andrebbe sprecato
        if speciali.ha_riga(aura, speciali.TERRA_SCELTA):  # Phantasmal Terrain
            return terreno_su(partita, nome, terre)
        if speciali.ha_riga(aura, speciali.EVIL_PRESENCE):
            return presenza_su(partita, nome, terre)
        return terra_per_kudzu(partita, nome, terre)
    if statici.is_aura_artefatto(aura):  # Steal Artifact
        return artefatto_da_rubare(partita, nome, aura)
    if speciali.ha_riga(aura, speciali.CONTROLLO) or speciali.ha_riga(aura, speciali.PARALISI[1]):
        paralisi = speciali.ha_riga(aura, speciali.PARALISI[1])
        sue = [c for c in partita.avversario_di(nome)[Zona.CAMPO] if c.is_creatura and not c.protetta_da(aura)
               and not (paralisi and c.tappata)]
        return max(sue, key=lambda c: (c.forza_attuale, c.costituzione_attuale)) if sue else None
    if passaterra := _solo_passaterra(aura):  # Fishliver Oil
        return creatura_per_l_olio(partita, nome, aura, passaterra)
    candidate = [c for c in partita.giocatore(nome)[Zona.CAMPO] if c.is_creatura and not c.protetta_da(aura)]
    return max(candidate, key=lambda c: (c.forza_attuale, c.costituzione_attuale)) if candidate else None


# Artefatti che copiati fanno più male a lei che all'avversario (o niente): Copy Artifact non li copia.
NON_DA_COPIARE = {"Winter Orb", "Ankh of Mishra", "Dingus Egg", "Howling Mine", "Meekstone", "Tormod's Crypt",
                  "Armageddon Clock", "Copy Artifact", "Black Lotus"}  # il Lotus: {1}{U} per tre mana una volta
SOGLIA_COPIA = 3  # sotto questo valore (Mox = 3, Sol Ring = 4) Copy Artifact resta in mano


# Artefatti che valgono per tutti e due: rubarli cambia poco.
NON_DA_RUBARE = NON_DA_COPIARE - {"Black Lotus", "Tormod's Crypt"}


def artefatto_da_rubare(partita: Partita, nome: str, aura: Carta) -> Carta | None:
    """Steal Artifact: l'artefatto avversario che vale di più (`valore_per_orb`), anche una creatura diventata artefatto
    con Ashnod's Transmogrant; un semplice Mox solo con poche carte in mano (meglio aspettare qualcosa di più)."""
    suoi = [c for c in partita.avversario_di(nome)[Zona.CAMPO]
            if c.nome not in NON_DA_RUBARE and bersaglio_legale(partita, "artefatto_da_incantare", f"carta:{c.id}", aura)
            and not (c.animata and "Artifact" not in c.tipo)]  # Mishra's Factory: a fine turno non è più un artefatto
    if not suoi:
        return None
    migliore = max(suoi, key=lambda c: (politiche.valore_per_orb(c), c.id))
    soglia = SOGLIA_COPIA if len(partita.giocatore(nome)[Zona.MANO]) <= 3 else SOGLIA_COPIA + 1
    return migliore if politiche.valore_per_orb(migliore) >= soglia else None


def artefatto_da_copiare(partita: Partita, nome: str, copia: Carta) -> Carta | None:
    """Copy Artifact: l'artefatto in campo (anche avversario) che vale di più per lei, misurato come per Chaos Orb
    (`valore_per_orb`); niente artefatti simmetrici o che la danneggiano (`NON_DA_COPIARE`) né quelli che valgono
    meno di un Mox."""
    from app.ai.politiche import valore_per_orb
    candidati = [c for g in partita.giocatori for c in g[Zona.CAMPO]
                 if c.nome not in NON_DA_COPIARE and bersaglio_legale(partita, "artefatto", f"carta:{c.id}", copia)
                 and not (c.is_terra and c.animata)]  # Mishra's Factory animata: la copia sarebbe una terra
    if not candidati:
        return None

    def valore(c: Carta) -> float:
        corpo = 2 * (c.forza or 0) + (2 if c.ha("flying") else 0) if "Creature" in c.tipo else 0
        return max(valore_per_orb(c), corpo)  # valori stampati: la copia non prende danni né bonus
    migliore = max(candidati, key=lambda c: (valore(c), c.id))
    return migliore if valore(migliore) >= SOGLIA_COPIA else None


def presenza_su(partita: Partita, nome: str, terre: list[Carta]) -> Carta | None:
    """Evil Presence: la terra avversaria che, diventando una Swamp, gli fa perdere di più: l'ultima fonte di un
    colore che usa, poi una non base (Library, Maze, Factory, doppie). Mai su una Swamp (non cambierebbe niente)."""
    from app.ai.politiche import _colori_che_usa, _fonti_per_colore
    avv = partita.avversario_di(nome).nome
    usati, fonti = _colori_che_usa(partita, avv), _fonti_per_colore(partita, avv)

    def danno(c: Carta) -> float:
        fonte = mana.mana_prodotto(c)
        colori = [k for k in (fonte.colori if fonte else "") if k != "B"]
        punti = sum((1 + usati.get(k, 0)) * (6 if len(fonti.get(k, [])) <= 1 else 2 / len(fonti[k])) for k in colori)
        return punti + (4 if c.nome not in TERRE_BASE else 0) + (3 if analizza_abilita(c) else 0)
    # una terra base qualunque tra tante dello stesso colore non vale l'aura: meglio tenerla
    candidate = [c for c in terre if not c.palude and "Swamp" not in c.tipo_attuale and danno(c) >= 4]
    return max(candidate, key=danno) if candidate else None


CONTROMAGIE = ("Counterspell", "Mana Drain")


def lascia_contromagia(partita: Partita, nome: str, carta: Carta) -> bool:
    """Con una contromagia in mano (e l'avversario con carte in mano) non spende il mana che serve a lanciarla."""
    g = partita.giocatore(nome)
    if not any(c.nome in CONTROMAGIE for c in g[Zona.MANO]) or len(partita.avversario_di(nome)[Zona.MANO]) < 2:
        return True
    if mana.mana_prodotto(carta):
        return True  # Birds of Paradise e simili: più mana anche per le contromagie dei turni dopo
    if carta.is_creatura and not any(c.is_creatura and c.forza_attuale >= 2 for c in g[Zona.CAMPO]):
        return True  # senza minacce in campo una contromagia non vince la partita: prima la creatura
    from app.engine.validazione import fonti_di_mana
    costo = mana.con_x(mana.analizza_costo(carta.costo), 0)
    costo["U"] = costo.get("U", 0) + 2
    return mana.piano_pagamento(g.riserva, fonti_di_mana(partita, nome), costo) is not None


def _forza_terrestre(partita: Partita, chi: str) -> int:
    """Forza delle creature senza volare, contando anche le terre che si animano (Mishra's Factory, 2): per Moat
    le Factory sono attaccanti come le altre (lo studio del mazzo Dreams teneva Moat in mano mentre lo picchiavano)."""
    campo = partita.giocatore(chi)[Zona.CAMPO]
    creature = sum(c.forza_attuale for c in campo if c.is_creatura and not c.ha("flying"))
    terre_animabili = sum(ab.forza for c in campo if c.is_terra and not c.is_creatura
                          for ab in analizza_abilita(c) if ab.tipo == "anima")
    return creature + terre_animabili


def valore_sotto_canzone(c: Carta) -> int:
    """Quanto guadagna chi controlla l'artefatto non creatura `c` se diventa una creatura F/C = costo senza abilità
    (Titania's Song): il corpo, meno quello che perde (un Mox muore, un Sol Ring non dà più mana...)."""
    v = mana.valore(c.costo)
    if v == 0:
        return -3
    perdita = 2 if mana.mana_prodotto(c) else (1 if analizza_abilita(c) or analizza_inneschi(c) else 0)
    return v - perdita


def esito_canzone(partita: Partita, nome: str) -> int:
    """Titania's Song: quanto guadagna `nome` rispetto all'avversario (artefatti non creatura in campo)."""
    def somma(chi):
        return sum(valore_sotto_canzone(c) for c in partita.giocatore(chi)[Zona.CAMPO]
                   if "Artifact" in c.tipo and not c.is_creatura)
    return somma(nome) - somma(partita.avversario_di(nome).nome)


def permanente_utile(partita: Partita, nome: str, carta: Carta) -> bool:
    """Gli incantesimi simmetrici solo quando fanno più male all'avversario."""
    avversario = partita.avversario_di(nome).nome
    if statici.is_canzone(carta):  # Titania's Song
        return not statici.canzone_attiva(partita) and esito_canzone(partita, nome) >= 2
    if ("Artifact" in carta.tipo and not carta.is_creatura and statici.canzone_attiva(partita)
            and mana.valore(carta.costo) == 0):
        return False  # un Mox sotto Titania's Song è un 0/0: muore subito
    if "Creatures without flying can't attack." in carta.testo:  # Moat
        return _forza_terrestre(partita, nome) < _forza_terrestre(partita, avversario)
    if speciali.ha_riga(carta, speciali.NETHER_VOID):  # tassa tutti di {3}: conviene a chi ha meno bisogno di magie
        return not speciali.vuoti_del_nulla(partita) and _fonti(partita, avversario) <= _fonti(partita, nome)
    if speciali.ha_riga(carta, speciali.WINTER_ORB):  # una terra a turno: conviene a chi ha Mox, Birds, Sol Ring
        return _fonti_non_terra(partita, nome) >= _fonti_non_terra(partita, avversario)
    if speciali.ha_riga(carta, speciali.VERMI[0]):  # nessuno gioca terre: conviene se lei ne ha almeno quante lui
        return sum(1 for c in partita.giocatore(nome)[Zona.CAMPO] if c.is_terra) >= \
            sum(1 for c in partita.giocatore(avversario)[Zona.CAMPO] if c.is_terra)
    if carta.nome == "Karma":  # fa male a chi ha Swamp
        def paludi(chi):
            return sum(1 for c in partita.giocatore(chi)[Zona.CAMPO] if c.is_terra and "Swamp" in c.tipo_attuale)
        return paludi(avversario) > paludi(nome)
    if speciali._FLUSSO in carta.testo:  # Energy Flux: conviene se lui ha più artefatti
        def artefatti(chi):
            return sum(1 for c in partita.giocatore(chi)[Zona.CAMPO] if "Artifact" in c.tipo_attuale)
        return artefatti(avversario) >= artefatti(nome) + 2
    if carta.nome == "The Abyss":
        def quante(chi):
            return sum(1 for c in partita.giocatore(chi)[Zona.CAMPO] if c.is_creatura and "Artifact" not in c.tipo_attuale)
        return quante(nome) < quante(avversario)
    return True


def factory_da_animare(partita: Partita, nome: str, per_attaccare: bool, solo_combattimento: bool = False):
    """Mishra's Factory (e simili): animata nella prima fase principale se può attaccare senza farsi uccidere,
    oppure nel combattimento avversario (dopo gli attacchi, prima dei blocchi) se può bloccare bene."""
    comb = partita.combattimento
    avversario = partita.avversario_di(nome).nome
    if not per_attaccare and not (comb and comb.attaccanti_dichiarati and not comb.bloccanti_dichiarati
                                  and partita.giocatore_attivo.nome == avversario and not partita.pila):
        return None
    for c in partita.giocatore(nome)[Zona.CAMPO]:
        if c.animata or c.tappata or partita.ha_debolezza_da_evocazione(c) or c.entrata_nel_turno == partita.turno:
            continue
        for ab in analizza_abilita(c):
            if (ab.tipo != "anima" or (solo_combattimento and not ab.solo_in_combattimento)
                    or puo_attivare(partita, nome, c, ab) is not None):
                continue
            f, cos = ab.forza, ab.costituzione
            if not per_attaccare and _si_pompa_da_sola(c, ab):
                f, cos = f + 1, cos + 1  # blocca e poi si tappa per darsi +1/+1 (vedi pompa_assembly)
            if per_attaccare:
                bloccanti = combattimento.possibili_bloccanti(partita, avversario)
                if not any(b.forza_attuale >= cos and f < b.costituzione_attuale - b.danni for b in bloccanti):
                    return c, ab
            else:
                attaccanti = combattimento.attaccanti_in_campo(partita)
                in_arrivo = sum(x.forza_attuale for x in attaccanti)
                buono = any(x.forza_attuale < cos and x.costituzione_attuale - x.danni <= f and not x.ha("flying")
                            for x in attaccanti)
                if buono or in_arrivo >= partita.giocatore(nome).vita:
                    return c, ab
    return None


def _si_pompa_da_sola(c: Carta, anima) -> bool:
    """Mishra's Factory animata è un Assembly-Worker: in difesa (non si tappa bloccando) può darsi +1/+1 da sola."""
    return "Assembly-Worker" in anima.tipo_animato and any(
        x.tipo == "pompa_bersaglio" and x.tappa and not x.costo_mana for x in analizza_abilita(c))


def _esito_scontro(creatura: Carta, avversari: list[Carta], bonus: int) -> tuple[bool, bool]:
    """(sopravvive, uccide il primo avversario) per `creatura` con +bonus/+bonus contro chi la blocca o è bloccato
    da lei. Chi colpisce per primo e la uccide le toglie i suoi danni."""
    danni = sum(a.forza_attuale for a in avversari if not creatura.protetta_da(a))
    vive = danni < creatura.costituzione_attuale + bonus - creatura.danni
    primo = avversari[0]
    colpita_prima = any(a.ha("first strike") for a in avversari) and not creatura.ha("first strike")
    uccide = ((vive or not colpita_prima) and not primo.protetta_da(creatura)
              and creatura.forza_attuale + bonus >= primo.costituzione_attuale - primo.danni)
    return vive, uccide


def pompa_assembly(partita: Partita, nome: str):
    """Dopo i blocchi, prima dei danni: «{T}: Target Assembly-Worker creature gets +1/+1» (Mishra's Factory) su una
    sua creatura in combattimento quando il +1/+1 la salva o le fa uccidere chi ha davanti. Anche la Factory che
    blocca può tapparsi per pomparsi (il trucco classico: blocca da 2/2 e diventa 3/3)."""
    comb = partita.combattimento
    if not comb or not comb.bloccanti_dichiarati or comb.danni_inflitti:
        return None
    if any(o.controllore != nome for o in partita.pila):
        return None
    gia_pompate = {o.bersagli[0] for o in partita.pila if o.abilita and o.abilita.tipo == "pompa_bersaglio"}
    for fonte, ab in _abilita_pronte(partita, nome, "pompa_bersaglio"):
        for c in partita.giocatore(nome)[Zona.CAMPO]:
            rif = f"carta:{c.id}"
            if not c.is_creatura or rif in gia_pompate or not bersaglio_legale(partita, ab.bersaglio, rif, fonte):
                continue
            if c.id in comb.attaccanti:
                avversari = [x for i in comb.blocchi.get(c.id, []) if (x := partita.trova_in_campo(i)) and (x := x[1])]
            else:
                avversari = [x for a, bl in comb.blocchi.items() if c.id in bl
                             if (x := partita.trova_in_campo(a)) and (x := x[1])]
            if not avversari:
                continue
            senza, con = _esito_scontro(c, avversari, 0), _esito_scontro(c, avversari, 1)
            if (con[0] and not senza[0]) or (con[1] and not senza[1]):
                return fonte, ab, [rif]
    return None


def senza_colori(mano: list[Carta]) -> bool:
    """Le fonti della mano (terre, Mox) non lanciano nessuna delle sue magie per colore (n00bfest 2023: «2 Mox,
    Sol Ring, 1 land ... Mind Twist, but no black mana»: tenuta e persa)."""
    colori = set()
    for c in mano:
        if (c.is_terra or "Artifact" in c.tipo) and (f := mana.mana_prodotto(c)):
            colori |= set(f.colori)
    magie = [c for c in mano if not c.is_terra and not mana.mana_prodotto(c)]
    def lanciabile(c):
        return all(k in colori for k in mana.analizza_costo(c.costo) if k in "WUBRG")
    return len(magie) >= 2 and not any(lanciabile(c) for c in magie)


def decidi_mulligan(partita: Partita, nome: str) -> None:
    """Tiene con 2-5 terre su 7 (o dopo due mulligan); poi mette in fondo le carte che servono di meno."""
    from app.engine import mulligan
    stato = partita.mulligan[nome]
    mano = partita.giocatore(nome)[Zona.MANO]
    if not stato.tenuta:
        terre = sum(c.is_terra for c in mano)
        # Mox, Sol Ring, Black Lotus, Fellwar Stone: con una terra e due acceleratori la mano parte lo stesso
        acceleratori = sum(1 for c in mano if not c.is_terra and (
            ("Artifact" in c.tipo and ((mana.valore(c.costo) <= 1 and mana.mana_prodotto(c))
                                      or mana.da_terre_avversarie(c)))
            or (c.is_creatura and mana.mana_prodotto(c) and mana.valore(c.costo) <= 1)))  # Birds of Paradise
        if ((2 <= terre <= 5 or (terre == 1 and acceleratori >= 2)) and not senza_colori(mano)) or stato.fatti >= 2:
            mulligan.tieni(partita, nome)
        else:
            mulligan.fai_mulligan(partita, nome)
        return
    terre = [c for c in mano if c.is_terra]
    magie = sorted((c for c in mano if not c.is_terra), key=lambda c: -sum(mana.analizza_costo(c.costo).values()))
    via = []
    for _ in range(stato.da_mettere_in_fondo):
        # troppe terre rispetto alle magie: via una terra, altrimenti la magia più cara
        if terre and (len(terre) > len(magie) or not magie):
            via.append(terre.pop())
        else:
            via.append(magie.pop(0))
    mulligan.metti_in_fondo(partita, nome, via)


def scelta_automatica(partita: Partita, nome: str, azione: str, candidate: list[Carta]) -> Carta:
    """Scelte tra carte fatte dall'AI: sacrifica/scarta la meno preziosa; con Erhnam Djinn dà passa-foreste alla
    creatura avversaria più debole."""
    from app.engine.carte_implementate import valore_carta
    if azione == "scarta_bazar":  # Bazaar of Baghdad: le creature grosse nel cimitero, da rianimare
        return scarta_per_il_bazar(partita, nome, candidate)
    if azione == "passaforeste":
        return min(candidate, key=lambda c: (c.forza_attuale, c.costituzione_attuale))
    if azione == "riprendi":  # Recall: la migliore dal cimitero
        return max(candidate, key=valore_carta)
    if azione == "sacrifica_scelta_avversario":  # Demonic Hordes avversaria: la sua terra migliore
        return max(candidate, key=valore_terra)
    if azione == "sacrifica" and all(c.is_terra for c in candidate):  # Worms of the Earth: la terra che conta meno
        return min(candidate, key=valore_terra)
    if azione == "stappa_terra":  # Winter Orb
        return terra_da_stappare(partita, nome, candidate)
    if azione in ("inversione", "circolo", "occhio"):  # la fonte che sta per farle più danni (e non è già coperta)
        g = partita.giocatore(nome)
        coperte = set(getattr(g, "inversioni", [])) | set(getattr(g, "circoli", []))
        if azione == "occhio":  # insieme a Reverse Damage sulla stessa fonte funziona: conta solo un altro Occhio
            coperte = {i for i, _ in getattr(g, "occhi", [])}
        return max(candidate, key=lambda c: (c.id not in coperte, danni_in_arrivo_da(partita, nome, c)))
    if azione == "scarta_per_avversario":  # Psychic Purge: se la scarto per colpa sua, lei perde 5 vite
        purga = next((c for c in candidate if c.nome == "Psychic Purge"), None)
        if purga:
            return purga
        azione = "scarta"
    if azione == "scarta":
        # con poche terre in campo le terre in mano servono: scarta prima le magie che costano di più
        terre_in_campo = sum(1 for c in partita.giocatore(nome)[Zona.CAMPO] if c.is_terra)
        if terre_in_campo < 5 and any(not c.is_terra for c in candidate):
            return min((c for c in candidate if not c.is_terra),
                       key=lambda c: (valore_carta(c)[0], -mana.valore(c.costo)))
    return min(candidate, key=valore_carta)


def decidi_scelta(partita: Partita, nome: str) -> None:
    """«Paga o subisci»: paga se può. (Le divisioni del banding l'AI le fa in automatico, senza Scelta.)"""
    if partita.scelta.tipo == "scegli" and (opzione := opzione_automatica(partita, nome, partita.scelta.dati["carte"])):
        azioni.rispondi_scegli(partita, nome, opzione)
        return
    if partita.scelta.tipo in ("scegli", "cerca"):
        candidate = [c for g in partita.giocatori for z in (Zona.CAMPO, Zona.MANO, Zona.GRIMORIO, Zona.CIMITERO)
                     for c in g[z] if c.id in partita.scelta.dati["carte"]]
        if partita.scelta.tipo == "cerca":
            from app.engine.carte_implementate import scegli_migliore
            azioni.rispondi_cerca(partita, nome, scegli_migliore(candidate).id)
        else:
            azioni.rispondi_scegli(partita, nome, scelta_automatica(partita, nome, partita.scelta.dati["azione"], candidate).id)
        return
    if partita.scelta.tipo == "salta_turno":  # Time Vault: saltare e riattivarlo dà lo stesso turno, gioca
        azioni.rispondi_salta_turno(partita, nome, False)
        return
    if partita.scelta.tipo == "danni":
        from app.engine.combattimento import _assorbitore
        dati = partita.scelta.dati
        candidate = [t[1] for i in dati["candidate"] if (t := partita.trova_in_campo(i))]
        fonte = partita.trova_in_campo(dati["fonte"])[1]
        combattimento.assegna_danni(partita, nome, {_assorbitore(fonte, candidate).id: dati["danni"]})
        return
    s = partita.scelta
    if s.oggetto and s.oggetto.innesco and s.oggetto.innesco.effetto in ("stappa_se_paga", "stappa_incantata_se_paga"):
        # Mana Vault: {4} per stapparlo solo con tanto mana in più (altrimenti il turno ci rimette)
        disponibile = sum(f.quantita for f in fonti_di_mana(partita, nome)) + sum(partita.giocatore(nome).riserva.values())
        azioni.rispondi_scelta(partita, nome, disponibile >= 8 and azioni.puo_pagare_scelta(partita))
        return
    azioni.rispondi_scelta(partita, nome, azioni.puo_pagare_scelta(partita))


def _muore_a_fine_turno(c: Carta) -> bool:
    return any(i.momento == "finale" and i.effetto == "sacrifica" for i in analizza_inneschi(c))


SPAZZATE = {"Wrath of God", "Balance", "Earthquake", "Pestilence", "Nevinyrral's Disk"}
CONTROMAGIE_VISTE = {"Counterspell", "Mana Drain", "Power Sink", "Spell Blast", "Force Spike"}


def _viste(partita: Partita, chi: str) -> set[str]:
    """Le carte di `chi` che si conoscono: in campo e nel cimitero."""
    g = partita.giocatore(chi)
    return {c.nome for c in [*g[Zona.CAMPO], *g[Zona.CIMITERO]]}


def _fonti_stappate(partita: Partita, chi: str, colore: str) -> int:
    altrui = partita.avversario_di(chi)[Zona.CAMPO]
    return sum(1 for c in partita.giocatore(chi)[Zona.CAMPO]
               if not c.tappata and (f := mana.fonte_in_partita(c, altrui)) and colore in f.colori)


def teme_spazzata(partita: Partita, nome: str) -> bool:
    """Non mettere in campo tutto contro chi può spazzare il campo (Wrath of God, Balance; Dojo 2026-11-13): un
    giocatore esperto, con già abbastanza pressione (2+ creature e 5+ di forza), tiene le altre in mano per
    ricostruire dopo."""
    avv = partita.avversario_di(nome)
    mie = [c for c in partita.giocatore(nome)[Zona.CAMPO] if c.is_creatura]
    forza = sum(c.forza_attuale for c in mie)
    if len(mie) < 2 or forza < 5 or avv.vita <= forza:
        return False  # poca pressione, o sta per vincere: niente prudenza
    bianco = any((f := mana.mana_prodotto(c)) and "W" in f.colori for c in avv[Zona.CAMPO])
    return (bool(_viste(partita, avv.nome) & SPAZZATE) or bianco) and len(avv[Zona.MANO]) >= 2


def tiene_per_la_propria_spazzata(partita: Partita, nome: str, carta: Carta) -> bool:
    """Con Earthquake in mano non cala le creature che il terremoto ucciderebbe (senza volare, costituzione ≤ 2): aspetta che
    l'avversario esponga le sue e poi fa due per uno (n00bcon 13: «I didn't play my Lion, hoping to two-for-one
    him»). Con la mano troppo piena gioca comunque."""
    mano = partita.giocatore(nome)[Zona.MANO]
    if len(mano) > 7:
        return False
    # (con Wrath of God no: al banco The Deck teneva in mano le Serra Angel per sempre e perdeva il 6% in più)
    if any(c.nome == "Earthquake" for c in mano):
        return not carta.ha("flying") and (carta.costituzione or 0) <= 2
    return False


def dopo_il_combattimento(partita: Partita, nome: str) -> bool:
    """Arvika: «he kept announcing that he was going to second main before playing his spells». Nella prima fase
    principale, se ha creature pronte ad attaccare, le nuove creature (che non attaccherebbero comunque) si
    giocano dopo il combattimento: l'avversario blocca senza sapere cosa ha in mano e con il suo mana stappato."""
    return (partita.fase == Fase.PRINCIPALE_1 and partita.giocatore_attivo.nome == nome
            and bool(combattimento.possibili_attaccanti(partita, nome)))


def teme_contromagia(partita: Partita, nome: str) -> bool:
    """L'avversario ha {U}{U} stappati e gioca contromagie (viste, o almeno è molto blu): prima si lancia l'esca."""
    avv = partita.avversario_di(nome).nome
    if _fonti_stappate(partita, avv, "U") < 2 or not partita.giocatore(avv)[Zona.MANO]:
        return False
    return bool(_viste(partita, avv) & CONTROMAGIE_VISTE) or _fonti_stappate(partita, avv, "U") >= 3


RISPOSTE_ALLA_FACTORY = {"Swords to Plowshares", "Disenchant", "Shatter", "Lightning Bolt", "Chain Lightning"}


def bloccanti_nascosti(partita: Partita, chi: str) -> list[Carta]:
    """Le terre di `chi` che possono diventare bloccanti (Mishra's Factory): stappate, non animate, con un altro
    mana per pagare l'animazione. Rese come creature finte già pompate dalla loro abilità (la Factory blocca e poi
    si tappa per darsi +1/+1): un giocatore esperto ne tiene conto prima di attaccare (Dojo 2026-11-13)."""
    g = partita.giocatore(chi)
    terre_altrui = partita.avversario_di(chi)[Zona.CAMPO]
    finte = []
    for c in g[Zona.CAMPO]:
        if c.tappata or c.is_creatura:
            continue
        abilita = analizza_abilita(c)
        anima = next((ab for ab in abilita if ab.tipo == "anima"), None)
        if anima is None:
            continue
        # le sue fonti stappate (non serve che abbia la priorità adesso: conta cosa potrà fare quando attacco)
        fonti = [f for x in g[Zona.CAMPO] if x is not c and not x.tappata
                 and not (x.is_creatura and partita.ha_debolezza_da_evocazione(x))
                 and (f := mana.fonte_in_partita(x, terre_altrui))]
        if mana.piano_pagamento(g.riserva, fonti, mana.analizza_costo(anima.costo_mana)) is None:
            continue
        pompa = next((ab for ab in abilita if ab.tipo == "pompa_bersaglio"), None)
        f, cos = anima.forza + (pompa.forza if pompa else 0), anima.costituzione + (pompa.costituzione if pompa else 0)
        finte.append(Carta(c.nome, anima.tipo_animato or "Artifact Creature", "", f, cos))
    return finte


def _ha_risposta_alla_factory(partita: Partita, nome: str) -> bool:
    """Swords, Disenchant, Shatter o Bolt lanciabili: se la Factory blocca, la si toglie di mezzo."""
    return any(c.nome in RISPOSTE_ALLA_FACTORY and puo_lanciare(partita, nome, c) is None
               for c in partita.giocatore(nome)[Zona.MANO])


def scegli_attaccanti(partita: Partita, nome: str) -> list[Carta]:
    """Attacca con ogni creatura che nessun bloccante possibile (anche una Mishra's Factory avversaria pronta ad
    animarsi, vedi bloccanti_nascosti) ucciderebbe senza morire a sua volta.
    Chi verrà sacrificato a fine turno (es. Ball Lightning) attacca sempre."""
    avversario = partita.avversario_di(nome).nome
    difensori = combattimento.possibili_bloccanti(partita, avversario)
    nascosti = [] if _ha_risposta_alla_factory(partita, nome) else bloccanti_nascosti(partita, avversario)
    scelti = []
    for a in combattimento.possibili_attaccanti(partita, nome):
        if a.forza_attuale <= 0 and not _muore_a_fine_turno(a):
            continue  # Birds of Paradise e simili: attaccare non fa danni e le tappa (niente mana dopo)
        possibili = [b for b in difensori if combattimento.puo_bloccare_contro(partita, avversario, b, a) is None]
        possibili += [b for b in nascosti if not a.ha("flying") and not a.protetta_da(b)]
        cattivo_scambio = any(b.forza_attuale >= a.costituzione_attuale - a.danni and not a.protetta_da(b)
                              and (a.forza_attuale < b.costituzione_attuale - b.danni or b.protetta_da(a))
                              for b in possibili)
        if not cattivo_scambio or _muore_a_fine_turno(a):
            scelti.append(a)
    tutti = combattimento.possibili_attaccanti(partita, nome)
    # attacco con tutto se, anche bloccando i più forti, i danni che passano bastano
    forze = sorted((a.forza_attuale for a in tutti), reverse=True)
    if sum(forze[len(difensori) + len(nascosti):]) >= partita.avversario_di(nome).vita:
        return tutti
    return _trattieni_difensori(partita, nome, scelti)


def _danni_al_contrattacco(partita: Partita, nome: str, difensori: list[Carta]) -> int:
    """Stima dei danni che le creature avversarie le farebbero al prossimo turno se a bloccare restano solo
    questi difensori (ognuno ferma l'attaccante più forte che può bloccare)."""
    avversario = partita.avversario_di(nome)
    attaccanti = sorted((c for c in avversario[Zona.CAMPO] if c.is_creatura and not c.ha("defender")
                         and c.forza_attuale > 0), key=lambda c: -c.forza_attuale)
    liberi = list(difensori)
    passano = 0
    for a in attaccanti:
        bloccante = next((b for b in liberi if not a.ha("flying") or b.ha("flying") or b.ha("reach")), None)
        if bloccante is None:
            passano += a.forza_attuale
        else:
            liberi.remove(bloccante)
    return passano


def _trattieni_difensori(partita: Partita, nome: str, scelti: list[Carta]) -> list[Carta]:
    """Da esperta: non lascia la porta aperta. Se dopo l'attacco le creature avversarie la ucciderebbero al prossimo
    turno, tiene a casa i difensori che servono (prima quelli che bloccano meglio); se morirebbe comunque, attacca."""
    vita = partita.giocatore(nome).vita
    creature = [c for c in partita.giocatore(nome)[Zona.CAMPO] if c.is_creatura]

    def dietro(attaccanti):  # chi potrà bloccare al prossimo turno: chi resta a casa e chi attacca con cautela
        in_attacco = {c.id for c in attaccanti}
        return [c for c in creature if c.id not in in_attacco or c.ha("vigilance")]
    if _danni_al_contrattacco(partita, nome, dietro(scelti)) < vita:
        return scelti
    if _danni_al_contrattacco(partita, nome, dietro([])) >= vita:
        return scelti  # anche tenendo tutti a casa non basta: tanto vale correre
    rimasti = sorted(scelti, key=lambda c: (c.ha("flying") or c.ha("reach"), c.costituzione_attuale), reverse=True)
    while rimasti and _danni_al_contrattacco(partita, nome, dietro(rimasti)) >= vita:
        rimasti.pop(0)
    tenuti = {c.id for c in rimasti}
    return [c for c in scelti if c.id in tenuti]


def scegli_bande(attaccanti: list[Carta]) -> list[list[Carta]]:
    """Tutte le creature con banding che attaccano vanno in banda con l'attaccante più forte senza banding,
    così proteggono lui dai blocchi (i danni dei bloccanti li divide l'AI)."""
    con_banding = [c for c in attaccanti if c.ha("banding")]
    senza = [c for c in attaccanti if not c.ha("banding")]
    if not con_banding or len(attaccanti) < 2:
        return []
    banda = con_banding + ([max(senza, key=lambda c: c.forza_attuale)] if senza else [])
    return [banda] if len(banda) > 1 else []


def scegli_bloccanti(partita: Partita, nome: str) -> list[tuple[Carta, Carta]]:
    """Per ogni attaccante (dal più forte): blocca uccidendolo e sopravvivendo, altrimenti sopravvivendo,
    altrimenti scambiando alla pari o in meglio. Se i danni in arrivo la ucciderebbero, blocca comunque
    con la creatura più piccola."""
    disponibili = combattimento.possibili_bloccanti(partita, nome)
    attaccanti = sorted(combattimento.attaccanti_in_campo(partita), key=lambda c: -c.forza_attuale)
    blocchi = []

    def vita(c):
        return c.costituzione_attuale - c.danni

    def legali(a):
        return [b for b in disponibili if combattimento.puo_bloccare_contro(partita, nome, b, a) is None]

    for a in attaccanti:
        uccide = [b for b in legali(a) if b.forza_attuale >= vita(a) and not a.protetta_da(b)]
        sopravvive = [b for b in legali(a)
                      if vita(b) > a.forza_attuale or b.protetta_da(a) or _potra_rigenerare(partita, nome, b)]
        scelta = (next((b for b in uccide if b in sopravvive), None)
                  or (min(sopravvive, key=lambda b: b.forza_attuale) if sopravvive else None)
                  or next((b for b in uccide if b.forza_attuale <= a.forza_attuale), None))
        if scelta:
            blocchi.append((scelta, a))
            disponibili.remove(scelta)
    # Scavenger Folk e simili (Dojo, kata 18): bloccano l'attaccante libero più forte e poi, prima dei danni, si
    # sacrificano per distruggere un artefatto (politiche._sacrificio_artefatto). Contro travolgere non ferma niente.
    for a in [a for a in attaccanti if a.id not in {x.id for _, x in blocchi} and not a.ha("trample")]:
        if folk := next((b for b in legali(a) if politiche.pronta_a_sacrificarsi(partita, nome, b)), None):
            blocchi.append((folk, a))
            disponibili.remove(folk)
    bloccati = {a.id for _, a in blocchi}
    liberi = [a for a in attaccanti if a.id not in bloccati]
    in_arrivo = sum(a.forza_attuale for a in liberi)
    labirinto_stappato = any(ab.tipo == "labirinto" and not c.tappata
                             for c in partita.giocatore(nome)[Zona.CAMPO] for ab in analizza_abilita(c))
    if liberi and labirinto_stappato:
        in_arrivo -= max(a.forza_attuale for a in liberi)  # Maze of Ith fermerà il più forte
    if in_arrivo >= partita.giocatore(nome).vita:
        for a in liberi:
            if not legali(a):
                continue
            piccola = min(legali(a), key=lambda b: b.forza_attuale)
            blocchi.append((piccola, a))
            disponibili.remove(piccola)
    return blocchi


def _abilita_pronte(partita: Partita, nome: str, tipo: str) -> list[tuple[Carta, object]]:
    return [(c, ab) for c in partita.giocatore(nome)[Zona.CAMPO] for ab in analizza_abilita(c)
            if ab.tipo == tipo and puo_attivare(partita, nome, c, ab) is None]


def _peso_per_il_disco(c: Carta) -> int:
    """Quanto pesa perdere questo permanente quando salta Nevinyrral's Disk."""
    punti = mana.valore(c.costo) + (c.forza_attuale if c.is_creatura else 0)
    if not c.is_terra and mana.mana_prodotto(c):
        punti = max(punti, 3)  # Moxen, Sol Ring, Fellwar Stone: costano poco ma valgono molto
    if c.is_terra:
        punti += 2  # Mishra's Factory animata: si perde anche una terra
    if c.nome in CARTE_MIGLIORI:
        punti += 3
    if any(ab.tipo != "rigenera" for ab in analizza_abilita(c)):
        punti += 2  # motori come Millstone o Royal Assassin
    return punti


def disco_da_far_saltare(partita: Partita, nome: str) -> tuple[Carta, object] | None:
    """Nevinyrral's Disk (a pila vuota): lo fa saltare se l'avversario perde chiaramente di più, oppure se le sue
    creature in campo bastano a ucciderla e lo scambio non è in perdita. Le creature che possono rigenerarsi
    (Sedge Troll con {B} libero) non contano: sopravvivono."""
    pronti = _abilita_pronte(partita, nome, "distruggi_tutto")
    if partita.pila or not pronti or partita.fase == Fase.STAP:  # nello stap nessuno ha la priorità
        return None
    fonte, ab = pronti[0]
    avv = partita.avversario_di(nome)

    def colpiti(chi):
        return [c for c in partita.giocatore(chi)[Zona.CAMPO] if c is not fonte and azioni.colpita_dal_disco(c)
                and not (c.is_creatura and _potra_rigenerare(partita, chi, c))]

    sue, mie = sum(map(_peso_per_il_disco, colpiti(avv.nome))), sum(map(_peso_per_il_disco, colpiti(nome)))
    minaccia = sum(c.forza_attuale for c in colpiti(avv.nome) if c.is_creatura)
    if sue >= mie + 4 or (minaccia >= partita.giocatore(nome).vita and sue >= mie):
        return fonte, ab
    return None


def labirinto_da_usare(partita: Partita, nome: str) -> tuple[Carta, object, list[str]] | None:
    """Maze of Ith in difesa, dopo i blocchi e prima dei danni: sull'attaccante non bloccato più forte; se sono tutti
    bloccati, su quello che ucciderebbe un suo bloccante senza morire (i danni che riceve sono prevenuti anche loro)."""
    comb = partita.combattimento
    if (partita.pila or comb is None or partita.giocatore_attivo.nome == nome or not comb.bloccanti_dichiarati
            or comb.danni_inflitti):
        return None
    pronti = _abilita_pronte(partita, nome, "labirinto")
    if not pronti:
        return None
    attaccanti = [a for a in combattimento.attaccanti_in_campo(partita)
                  if not a.senza_danni_da_combattimento and a.forza_attuale > 0]
    liberi = [a for a in attaccanti if a.id not in comb.blocchi]

    def salva_un_bloccante(a):
        bloccanti = [t[1] for i in comb.blocchi.get(a.id, []) if (t := partita.trova_in_campo(i))]
        muore_lui = sum(b.forza_attuale for b in bloccanti if not a.protetta_da(b)) >= _vita(a)
        return not muore_lui and any(_vita(b) <= a.forza_attuale and not b.protetta_da(a) for b in bloccanti)

    candidati = liberi or [a for a in attaccanti if salva_un_bloccante(a)]
    if not candidati:
        return None
    scelto = max(candidati, key=lambda a: (a.forza_attuale, a.ha("trample")))
    fonte, ab = pronti[0]
    return fonte, ab, [f"carta:{scelto.id}"]


def orb_da_lanciare(partita: Partita, nome: str) -> tuple[Carta, object, list[str], bool] | None:
    """Chaos Orb: (fonte, abilità, bersagli, pensaci) o None.
    - In risposta a un Chaos Orb avversario su un suo permanente: lo lancia sull'Orb avversario (che, non essendo più
      in campo, non cade su niente) se il suo permanente vale almeno quanto il miglior permanente avversario;
      altrimenti sul migliore dei suoi (il suo permanente muore comunque).
    - Se il suo Orb sta per andarsene (bersaglio di una magia o abilità avversaria, Nevinyrral's Disk in pila): lo usa
      subito sul miglior permanente avversario.
    - Nella sua fase principale, a pila vuota: sul miglior permanente avversario che vale almeno SOGLIA_ORB
      (Sylvan Library, Moat, creature con forza 3 o più...); sui motori elencati senza la ricerca, che in pochi turni
      simulati non vede quanto vale il vantaggio carte."""
    pronti = _abilita_pronte(partita, nome, "chaos_orb")
    if not pronti or partita.fase == Fase.STAP:
        return None
    fonte, ab = pronti[0]
    avv = partita.avversario_di(nome)
    mie = {c.id for c in partita.giocatore(nome)[Zona.CAMPO]}

    def bersagli(escluso=None):
        return [t for t in avv[Zona.CAMPO] if t is not escluso and bersaglio_legale(partita, "permanente", f"carta:{t.id}", fonte)]

    def migliore(candidati):
        return max(candidati, key=lambda t: (politiche.valore_per_orb(t), valore_carta(t)), default=None)

    for o in reversed(partita.pila):
        if o.controllore == nome:
            continue
        colpiti = {r.removeprefix("carta:") for r in o.bersagli if r.startswith("carta:")}
        orb_avversario = o.abilita and o.abilita.tipo == "chaos_orb" and partita.trova_in_campo(o.carta.id)
        if fonte.id in colpiti or (o.abilita and o.abilita.tipo == "distruggi_tutto"):
            if scelto := migliore(bersagli()):  # il suo Orb se ne va comunque: che cada su qualcosa
                return fonte, ab, [f"carta:{scelto.id}"], False
        elif orb_avversario and colpiti & mie:
            minacciato = partita.trova_in_campo(next(iter(colpiti & mie)))[1]
            altro = migliore(bersagli(escluso=o.carta))
            valore_altro = politiche.valore_per_orb(altro) if altro else 0
            if politiche.valore_per_orb(minacciato) >= valore_altro and bersaglio_legale(
                    partita, "permanente", f"carta:{o.carta.id}", fonte):
                return fonte, ab, [f"carta:{o.carta.id}"], False
            if altro and valore_altro >= 3:
                return fonte, ab, [f"carta:{altro.id}"], False

    # in difesa: se gli attaccanti che passano la uccidono, sul più forte (anche una Factory animata)
    if danni_minacciati(partita, nome) >= partita.giocatore(nome).vita:
        liberi = [t for t in attaccanti_liberi(partita, nome) if t in bersagli()]
        if liberi:
            return fonte, ab, [f"carta:{max(liberi, key=lambda t: t.forza_attuale).id}"], False

    if partita.giocatore_attivo.nome == nome and partita.fase in FASI_PRINCIPALI and not partita.pila:
        scelto = migliore(bersagli())
        if scelto and politiche.valore_per_orb(scelto) >= politiche.SOGLIA_ORB:
            return fonte, ab, [f"carta:{scelto.id}"], scelto.nome not in politiche.VALORE_PER_ORB
    return None


def rituale_utile(partita: Partita, nome: str) -> Carta | None:
    """Dark Ritual nella sua fase principale solo se fa lanciare adesso un permanente da 3 o più che altrimenti non
    potrebbe lanciare (Hypnotic Specter al primo turno, Sengir Vampire con quattro terre)."""
    from app.engine.validazione import fonti_di_mana
    g = partita.giocatore(nome)
    if partita.fase not in FASI_PRINCIPALI or partita.pila or partita.giocatore_attivo.nome != nome:
        return None  # è un istantaneo, ma il mana serve nella fase principale (a fine fase la riserva si svuota)
    rituale = next((c for c in g[Zona.MANO] if c.nome == "Dark Ritual" and puo_lanciare(partita, nome, c) is None), None)
    if rituale is None:
        return None
    for c in g[Zona.MANO]:
        if (c is rituale or not c.is_permanente or c.is_terra or c.is_aura or mana.valore(c.costo) < 3
                or puo_lanciare(partita, nome, c) is None or not permanente_utile(partita, nome, c)):
            continue
        costo, bonus = mana.con_x(mana.analizza_costo(c.costo), 0), 3  # {B}{B}{B}: prima il nero, poi il generico
        dal_nero = min(costo.get("B", 0), bonus)
        costo["B"] = costo.get("B", 0) - dal_nero + 1  # +1: il {B} del rituale stesso
        costo["generico"] -= min(costo["generico"], bonus - dal_nero)
        if mana.piano_pagamento(g.riserva, fonti_di_mana(partita, nome), costo) is not None:
            return rituale
    return None


def _creatura_uccidibile(partita: Partita, nome: str, danni: int, fonte: Carta | None = None) -> Carta | None:
    avversario = partita.avversario_di(nome)
    uccidibili = [c for c in avversario[Zona.CAMPO] if c.is_creatura and not c.protetta_da(fonte)
                  and 0 < _vita(c) - _danni_in_arrivo(partita, nome, c) <= danni]
    return max(uccidibili, key=lambda c: politiche.valore_bersaglio(partita, c)) if uccidibili else None


MAX_OPZIONI = 6


def _aggiungi_opzione(opzioni: list, nuova: list, chiave) -> None:
    if len(opzioni) < MAX_OPZIONI and chiave(nuova) not in [chiave(o) for o in opzioni]:
        opzioni.append(nuova)


def attacco_da_esperta(partita: Partita, nome: str) -> list[Carta]:
    """Gli attaccanti delle regole, messi a confronto (ricerca.py) con: tutti, nessuno, uno in più o in meno."""
    base = scegli_attaccanti(partita, nome)
    tutti = combattimento.possibili_attaccanti(partita, nome)
    if not ricerca.accesa() or not tutti:
        return base

    def chiave(o):
        return frozenset(c.id for c in o)
    opzioni = [base]
    for altra in [tutti, []] + [[x for x in base if x is not c] if c in base else base + [c] for c in tutti]:
        _aggiungi_opzione(opzioni, altra, chiave)

    def applica(p, ids):
        carte = [p.trova_in_campo(i)[1] for i in ids]
        combattimento.dichiara_attaccanti(p, nome, carte, scegli_bande(carte))
    return opzioni[ricerca.scegli(partita, nome, [[c.id for c in o] for o in opzioni], applica, "attacco")]


def blocchi_da_esperta(partita: Partita, nome: str) -> list[tuple[Carta, Carta]]:
    """I blocchi delle regole, messi a confronto (ricerca.py) con: nessun blocco, un blocco in meno, e un blocco in
    più (anche solo per prendere tempo) su ogni attaccante libero."""
    base = scegli_bloccanti(partita, nome)
    attaccanti = sorted(combattimento.attaccanti_in_campo(partita), key=lambda c: -c.forza_attuale)
    if not ricerca.accesa() or not attaccanti or not combattimento.possibili_bloccanti(partita, nome):
        return base

    def chiave(o):
        return frozenset((b.id, a.id) for b, a in o)
    opzioni = [base]
    _aggiungi_opzione(opzioni, [], chiave)
    for blocco in base:
        _aggiungi_opzione(opzioni, [x for x in base if x is not blocco], chiave)
    usati = {b.id for b, _ in base}
    bloccati = {a.id for _, a in base}
    for a in attaccanti:
        legali = [b for b in combattimento.possibili_bloccanti(partita, nome) if b.id not in usati
                  and combattimento.puo_bloccare_contro(partita, nome, b, a) is None]
        if a.id not in bloccati and legali:
            _aggiungi_opzione(opzioni, base + [(min(legali, key=lambda b: (b.forza_attuale, b.costituzione_attuale)), a)], chiave)

    def applica(p, coppie):
        combattimento.dichiara_bloccanti(p, nome, [(p.trova_in_campo(b)[1], p.trova_in_campo(a)[1]) for b, a in coppie])
    return opzioni[ricerca.scegli(partita, nome, [[(b.id, a.id) for b, a in o] for o in opzioni], applica,
                                  "blocco")]


def mana_in_piu_serve(partita: Partita, nome: str) -> bool:
    """Una terra in più servirebbe adesso? Sì se in mano c'è una magia che con il mana di ora non si paga (o con X)."""
    g = partita.giocatore(nome)
    fonti = fonti_di_mana(partita, nome)
    for c in g[Zona.MANO]:
        if c.is_terra or not c.costo:
            continue
        if "{X}" in c.costo or mana.piano_pagamento(g.riserva, fonti, mana.analizza_costo(c.costo),
                                                    "Artifact" in c.tipo) is None:
            return True
    return False


def terra_da_giocare(partita: Partita, nome: str) -> Carta | None:
    """La terra da giocare adesso, o None. Con Ankh of Mishra in campo (di chiunque) ogni terra costa vita: un pro non
    gioca mai la terra che lo uccide e non paga vita per una terra che non gli serve (la tiene in mano per dopo)."""
    terra = next((c for c in partita.giocatore(nome)[Zona.MANO] if puo_giocare_terra(partita, nome, c) is None), None)
    if terra is None:
        return None
    danni = azioni.danni_per_una_terra(partita, nome)
    if not danni:
        return terra
    vita = partita.giocatore(nome).vita
    if vita <= danni or not mana_in_piu_serve(partita, nome):
        return None
    if vita - danni <= DANNI_BOLT:  # resterebbe a portata di un Bolt: lo fa solo se la ricerca dice che conviene
        def fai(p):
            azioni.gioca_terra(p, nome, next(c for c in p.giocatore(nome)[Zona.MANO] if c.id == terra.id))
        if _meglio_aspettare(partita, nome, fai):
            return None
    return terra


def agisci(partita: Partita, nome: str) -> None:
    g = partita.giocatore(nome)
    mano = list(g[Zona.MANO])
    avversario = partita.avversario_di(nome).nome

    if combattimento.deve_dichiarare_bloccanti(partita, nome):
        combattimento.dichiara_bloccanti(partita, nome, blocchi_da_esperta(partita, nome))
        return
    if combattimento.deve_dichiarare_attaccanti(partita, nome):
        attaccanti = attacco_da_esperta(partita, nome)
        combattimento.dichiara_attaccanti(partita, nome, attaccanti, scegli_bande(attaccanti))
        return

    if (salvabile := da_rigenerare(partita, nome)) and _attiva(partita, nome, *salvabile):
        return
    if (scudo := scudo_da_alzare(partita, nome)) and _attiva(partita, nome, *scudo):
        return
    if (colpo := spara_i_segnalini(partita, nome)) and _attiva(partita, nome, *colpo):
        return
    if (valle := valle_da_usare(partita, nome)) and _attiva(partita, nome, valle[0], valle[1], sacrificio=valle[2]):
        return
    if (trasmuta := transmogrant_da_usare(partita, nome)) and _attiva(partita, nome, *trasmuta):
        return
    if (presa := vecchio_da_usare(partita, nome)) and _attiva(partita, nome, *presa, pensaci=True):
        return
    if (barca := barca_da_usare(partita, nome)) and _attiva(partita, nome, *barca):
        return
    if (rimbalzo := karakas_da_usare(partita, nome)) and _attiva(partita, nome, *rimbalzo):
        return

    growth = next((c for c in mano if c.nome == "Giant Growth" and puo_lanciare(partita, nome, c) is None), None)
    if (growth and (da_salvare := bersaglio_growth(partita, nome, growth))
            and _lancia(partita, nome, growth, [f"carta:{da_salvare.id}"])):
        return

    for fonte, ab in _abilita_pronte(partita, nome, "danno"):
        if (ab.bersaglio in ("qualsiasi", "creatura") and _si_puo_ferire(partita, nome, ab) and (vittima := _creatura_uccidibile(partita, nome, ab.danni, fonte))
                and _attiva(partita, nome, fonte, ab, [f"carta:{vittima.id}"])):
            return

    if (labirinto := labirinto_da_usare(partita, nome)) and _attiva(partita, nome, *labirinto):
        return
    if (orb := orb_da_lanciare(partita, nome)) and _attiva(partita, nome, *orb[:3], pensaci=orb[3]):
        return
    # prima delle magie: non distrugge ciò che ha appena lanciato
    if (disco := disco_da_far_saltare(partita, nome)) and _attiva(partita, nome, *disco, pensaci=True):
        return

    if (scelta := politiche.scegli_magia(partita, nome)) and _lancia(partita, nome, *scelta, pensaci=True):
        return
    if scelta := politiche.scegli_abilita(partita, nome):
        fonte, ab, bersagli = scelta
        # pescare e macinare non valgono la vita: con City of Brass solo se resta sopra i 5 punti
        if _attiva(partita, nome, fonte, ab, bersagli, margine=5 if ab.tipo in ("pesca", "macina") else 0, pensaci=True):
            return

    bolt = next((c for c in mano if c.nome in BRUCIATURE and puo_lanciare(partita, nome, c) is None), None)
    if bolt:
        rif = bersaglio_bolt(partita, nome, bolt)
        if (rif and (rif.startswith("carta:") or partita.giocatore_attivo.nome != nome)
                and _lancia(partita, nome, bolt, [rif], pensaci=True)):
            return

    if (bazar := bazar_da_usare(partita, nome)) and _attiva(partita, nome, *bazar):
        return
    if partita.giocatore_attivo.nome == nome and not partita.pila:
        terra = terra_da_giocare(partita, nome)
        if terra:
            azioni.gioca_terra(partita, nome, terra)
            return
        acceleratori = [c for c in mano if "Artifact" in c.tipo and not c.is_creatura
                        and (mana.mana_prodotto(c) or mana.da_terre_avversarie(c))  # anche Fellwar Stone
                        and puo_lanciare(partita, nome, c) is None and not statici.canzone_attiva(partita)]
        # Mox, Sol Ring, Black Lotus: subito, sono mana in più
        if acceleratori and _lancia(partita, nome, acceleratori[0]):
            return
        if (rituale := rituale_utile(partita, nome)) and _lancia(partita, nome, rituale):
            return
        if (furto := furto_da_fare(partita, nome)) and _lancia(partita, nome, furto[0], [f"carta:{furto[1].id}"]):
            return
        if (rianima := rianimazione(partita, nome)) and _lancia(partita, nome, rianima[0], [rianima[1]]):
            return
        lanciabili = [c for c in mano if c.is_creatura and puo_lanciare(partita, nome, c) is None
                      and lascia_contromagia(partita, nome, c)]
        if lanciabili and teme_spazzata(partita, nome):
            lanciabili = []  # ha già abbastanza pressione in campo: le altre creature restano in mano
        lanciabili = [c for c in lanciabili if not tiene_per_la_propria_spazzata(partita, nome, c)]
        lanciabili = [c for c in lanciabili if not (t := speciali.terra_per_vivere(c)) or speciali.controlla_tipo(g, t)]
        if lanciabili and dopo_il_combattimento(partita, nome):
            lanciabili = [c for c in lanciabili if c.ha("haste")]
        if not lanciabili:  # poi le aure, sulla sua creatura migliore
            for aura in (c for c in mano if c.is_aura and puo_lanciare(partita, nome, c) is None):
                if (bersaglio := bersaglio_aura(partita, nome, aura)) and _lancia(partita, nome, aura, [f"carta:{bersaglio.id}"]):
                    return
        if not lanciabili:  # Copy Artifact, sull'artefatto migliore in campo (suo o avversario)
            for copia in (c for c in mano if c.copia_artefatto and puo_lanciare(partita, nome, c) is None):
                if ((modello := artefatto_da_copiare(partita, nome, copia))
                        and _lancia(partita, nome, copia, [f"carta:{modello.id}"], pensaci=True)):
                    return
        if not lanciabili:  # poi gli altri permanenti (artefatti, incantesimi globali)
            lanciabili = [c for c in mano if c.is_permanente and not c.is_terra and not c.is_aura
                          and not c.copia_artefatto
                          and not c.is_creatura and puo_lanciare(partita, nome, c) is None and permanente_utile(partita, nome, c)
                          and lascia_contromagia(partita, nome, c)]
        if lanciabili:
            costo = lambda c: sum(mana.analizza_costo(c.costo).values())
            # contro contromagie pronte prima l'esca (la carta meno cara), altrimenti la minaccia migliore
            scelta = min(lanciabili, key=costo) if teme_contromagia(partita, nome) else max(lanciabili, key=costo)
            if _lancia(partita, nome, scelta, pensaci=True):
                return
        if bolt and (rif := bersaglio_bolt(partita, nome, bolt)) and _lancia(partita, nome, bolt, [rif], pensaci=True):
            return
        if (partita.fase == Fase.PRINCIPALE_1 and (factory := factory_da_animare(partita, nome, per_attaccare=True))
                and _attiva(partita, nome, *factory)):
            return

    if (factory := factory_da_animare(partita, nome, per_attaccare=False)) and _attiva(partita, nome, *factory):
        return
    comb = partita.combattimento
    if (comb and not comb.attaccanti_dichiarati and not partita.pila and partita.giocatore_attivo.nome == nome
            and (statua := factory_da_animare(partita, nome, per_attaccare=True, solo_combattimento=True))
            and _attiva(partita, nome, *statua)):
        return  # Jade Statue: si anima nel combattimento, prima di dichiarare gli attaccanti

    if (pompa := pompa_assembly(partita, nome)) and _attiva(partita, nome, *pompa):
        return

    comb = partita.combattimento
    solo_miei_pompaggi = all(o.controllore == nome and o.abilita and o.abilita.tipo == "pompa" for o in partita.pila)
    if (comb and comb.bloccanti_dichiarati and not comb.danni_inflitti and solo_miei_pompaggi
            and partita.giocatore_attivo.nome == nome):
        for fonte, ab in _abilita_pronte(partita, nome, "pompa"):
            creatura = azioni.creatura_pompata(partita, fonte, ab)
            if (creatura and creatura.id in comb.attaccanti and creatura.id not in comb.blocchi and ab.forza > 0
                    and not ab.sacrifica_tipo and _attiva(partita, nome, fonte, ab)):
                return

    if not partita.pila and partita.fase == Fase.FINALE and partita.giocatore_attivo.nome == avversario:
        for fonte, ab in _abilita_pronte(partita, nome, "danno"):
            brucia = (ab.danni_a_te and _si_puo_ferire(partita, nome, ab)  # Brothers of Fire: se è avanti nella corsa
                      and (g.vita > partita.avversario_di(nome).vita + 2 or politiche.protetta_da_ali(partita, nome)))
            if ((ab.tappa or brucia) and ab.bersaglio in ("qualsiasi", "giocatore")
                    and _attiva(partita, nome, fonte, ab, [f"giocatore:{avversario}"])):
                return

    azioni.passa_priorita(partita, nome)



# --- Per il Maestro Miyagi (app/ai/maestro.py, dalla versione per il browser): le giocate possibili adesso e come
# eseguirle su una copia della partita. Non cambiano le scelte dell'avversaria (quelle passano da ricerca.py).

REGOLE = ("regole",)
PASSA = ("passa",)
MAX_GIOCATE = 7


def _bersagli_candidati(partita: Partita, nome: str, carta: Carta, tipo: str) -> list[str]:
    avversario = partita.avversario_di(nome)
    rif = [f"pila:{o.id}" for o in reversed(partita.pila) if o.controllore != nome]
    ordine = ((lambda c: politiche.punteggio_terra(partita, nome, c) if c.is_terra else -1) if tipo == "terra"
              else valore_carta)  # spaccaterre: Maze of Ith, ultime fonti di un colore, terre utili
    rif += [f"carta:{c.id}" for c in sorted(avversario[Zona.CAMPO], key=ordine, reverse=True)]
    rif.append(f"giocatore:{avversario.nome}")
    if tipo == "giocatore":  # pescate (Ancestral, Braingeyser): su di sé
        rif.append(f"giocatore:{nome}")
    if carta.nome == "Giant Growth":
        rif = [f"carta:{c.id}" for c in partita.giocatore(nome)[Zona.CAMPO] if c.is_creatura]
    if tipo == "creatura_in_un_cimitero":  # Animate Dead: le creature migliori dei due cimiteri
        morti = [c for g in partita.giocatori for c in g[Zona.CIMITERO] if "Creature" in c.tipo]
        rif = [f"cimitero:{c.id}" for c in sorted(morti, key=valore_rianimazione, reverse=True)]
    return [r for r in rif if bersaglio_legale(partita, tipo, r, carta)][:3]


def giocate_possibili(partita: Partita, nome: str) -> list[tuple]:
    """Le giocate da confrontare: le regole, passare, ogni magia lanciabile adesso (con il bersaglio della sua
    politica e i bersagli più interessanti) e le abilità attivabili dei suoi permanenti."""
    from app.engine.effetti import EFFETTI
    giocate = [REGOLE, PASSA]
    for carta in partita.giocatore(nome)[Zona.MANO]:
        if carta.is_terra or puo_lanciare(partita, nome, carta) is not None:
            continue
        comb = partita.combattimento
        if carta.nome == "Giant Growth" and not (partita.pila or (comb and comb.bloccanti_dichiarati)):
            continue  # il pompaggio serve in combattimento o in risposta
        possibili = []
        if (politica := politiche.POLITICHE.get(carta.nome)) and (scelta := politica(partita, nome, carta)):
            possibili.append((list(scelta[0]), scelta[1]))
        effetto = EFFETTI.get(carta.nome)
        if carta.is_aura:
            if bersaglio := bersaglio_aura(partita, nome, carta):
                possibili.append(([f"carta:{bersaglio.id}"], 0))
        elif effetto and effetto.bersaglio:
            for rif in _bersagli_candidati(partita, nome, carta, effetto.bersaglio):
                possibili.append(([rif], max(politiche._x_massimo(partita, nome, carta, [rif]), 0)))
        else:
            possibili.append(([], max(politiche._x_massimo(partita, nome, carta, []), 0)))
        for bersagli, x in possibili:
            if "X" in carta.costo and x < 1:
                continue
            if puo_lanciare(partita, nome, carta, bersagli, x) is None:
                giocata = ("lancia", carta.id, tuple(bersagli), x)
                if giocata not in giocate:
                    giocate.append(giocata)
    for fonte in partita.giocatore(nome)[Zona.CAMPO]:  # abilità (non di mana, non di rigenerazione)
        for ab in analizza_abilita(fonte):
            if ab.tipo in ("rigenera", "mana") or puo_attivare(partita, nome, fonte, ab) is not None:
                continue
            for rif in (_bersagli_candidati(partita, nome, fonte, ab.bersaglio) if ab.bersaglio else [None]):
                bersagli = (rif,) if rif else ()
                if puo_attivare(partita, nome, fonte, ab, list(bersagli)) is None:
                    giocate.append(("attiva", fonte.id, ab.indice, bersagli))
    return giocate[:MAX_GIOCATE]


def _esegui(partita: Partita, nome: str, giocata: tuple) -> None:
    if giocata == REGOLE:
        agisci(partita, nome)
    elif giocata == PASSA:
        azioni.passa_priorita(partita, nome)
    elif giocata[0] == "attiva":
        _, id_carta, indice, bersagli = giocata
        fonte = partita.trova_in_campo(id_carta)[1]
        ab = next(a for a in analizza_abilita(fonte) if a.indice == indice)
        azioni.attiva(partita, nome, fonte, ab, list(bersagli))
    else:
        _, id_carta, bersagli, x = giocata
        carta = next(c for c in partita.giocatore(nome)[Zona.MANO] if c.id == id_carta)
        azioni.lancia(partita, nome, carta, list(bersagli), x)


# --- Mazzo Reanimator (2026-12-15): Animate Dead, Bazaar of Baghdad, Rasputin Dreamweaver, Karakas, Triskelion -----

RIANIMAZIONI = {"Animate Dead", "All Hallow's Eve"}
SOGLIA_RIANIMARE = 8  # valore_rianimazione minimo per spendere Animate Dead (Grizzly Bears = 6, 3/3 = 9)
SOGLIA_DA_SCARTARE = 9  # le creature da scartare col Bazaar per rianimarle (Mahamoti = 16, Su-Chi = 12)


def valore_rianimazione(c: Carta) -> int:
    """Quanto vale riportare in campo una carta creatura (valori stampati, segnalini d'ingresso compresi)."""
    from app.engine import speciali
    forza = (c.forza or 0) + speciali.segnalini_iniziali(c)
    corpo = (c.costituzione or 0) + speciali.segnalini_iniziali(c)
    return 2 * forza + corpo + (3 if c.ha("flying") else 0) + speciali.sogni_iniziali(c)


def rianimazione(partita: Partita, nome: str) -> tuple[Carta, str] | None:
    """Animate Dead da lanciare adesso: (aura, «cimitero:<id>») sulla creatura migliore di un cimitero qualsiasi."""
    from app.engine import speciali
    aura = next((c for c in partita.giocatore(nome)[Zona.MANO]
                 if speciali.is_animate_dead(c) and puo_lanciare(partita, nome, c) is None), None)
    if aura is None:
        return None
    morti = [c for g in partita.giocatori for c in g[Zona.CIMITERO]
             if bersaglio_legale(partita, "creatura_in_un_cimitero", f"cimitero:{c.id}", aura)]
    if not morti:
        return None
    migliore = max(morti, key=lambda c: (valore_rianimazione(c), c.id))
    return (aura, f"cimitero:{migliore.id}") if valore_rianimazione(migliore) >= SOGLIA_RIANIMARE else None


def _ha_rianimazione(partita: Partita, nome: str) -> bool:
    return any(c.nome in RIANIMAZIONI for c in partita.giocatore(nome)[Zona.MANO])


def bazar_da_usare(partita: Partita, nome: str) -> tuple[Carta, object] | None:
    """Bazaar of Baghdad (pesca 2, scarta 3): serve a riempire il cimitero di creature grosse da rianimare. Lo usa
    con Animate Dead (o All Hallow's Eve) in mano, se non ha già una creatura grossa nel cimitero o ne ha una in mano
    da scartare, nella sua fase principale (poi rianima subito) o alla fine del turno avversario. Mai col grimorio
    quasi vuoto."""
    g = partita.giocatore(nome)
    if partita.pila or len(g[Zona.GRIMORIO]) <= 6 or not _ha_rianimazione(partita, nome):
        return None
    mio_turno = partita.giocatore_attivo.nome == nome
    if not ((mio_turno and partita.fase == Fase.PRINCIPALE_1) or (not mio_turno and partita.fase == Fase.FINALE)):
        return None
    grosse_in_mano = [c for c in g[Zona.MANO] if c.is_creatura and valore_rianimazione(c) >= SOGLIA_DA_SCARTARE]
    grosse_nel_cimitero = [c for h in partita.giocatori for c in h[Zona.CIMITERO]
                           if "Creature" in c.tipo and valore_rianimazione(c) >= SOGLIA_DA_SCARTARE]
    if grosse_nel_cimitero and not grosse_in_mano:
        return None
    return next(((c, ab) for c, ab in _abilita_pronte(partita, nome, "bazar")), None)


def scarta_per_il_bazar(partita: Partita, nome: str, candidate: list[Carta]) -> Carta:
    """Con una rianimazione in mano prima le creature grosse (finiscono dove servono), mai la rianimazione;
    altrimenti come uno scarto normale."""
    if _ha_rianimazione(partita, nome):
        grosse = [c for c in candidate if c.is_creatura and valore_rianimazione(c) >= SOGLIA_DA_SCARTARE]
        if grosse:
            return max(grosse, key=valore_rianimazione)
        altre = [c for c in candidate if c.nome not in RIANIMAZIONI]
        if altre:
            return scelta_automatica(partita, nome, "scarta", altre)
    return scelta_automatica(partita, nome, "scarta", candidate)


_DESTINI = {"distruggi_tutto"}
_SPAZZATE = {"Wrath of God", "Balance", "Nevinyrral's Disk", "Shatterstorm", "Earthquake", "Hurricane"}


def sta_per_andarsene(partita: Partita, nome: str, c: Carta) -> bool:
    """Un suo permanente che sta per lasciare il campo: una magia o abilità avversaria in pila lo bersaglia (o
    bersaglia l'Animate Dead che lo tiene in campo), una spazzata in pila, danni letali in pila o in combattimento."""
    da_controllare = {f"carta:{c.id}"}
    if getattr(c, "rianimata_da", None):
        da_controllare.add(f"carta:{c.rianimata_da}")
    for o in partita.pila:
        if o.controllore != nome and da_controllare & set(o.bersagli):
            return True
        if (o.abilita and o.abilita.tipo in _DESTINI) or (not o.abilita and not o.innesco and o.carta.nome in _SPAZZATE
                                                           and c.is_creatura):
            return True
    if c.is_creatura and _vita(c) <= sum(_danni_oggetto(o) for o in partita.pila
                                          if o.controllore != nome and f"carta:{c.id}" in o.bersagli):
        return True
    comb = partita.combattimento
    if (not partita.pila and comb and comb.bloccanti_dichiarati and not comb.danni_inflitti and c.is_creatura
            and (c.id in comb.attaccanti or c.id in comb.bloccanti()) and _vita(c) <= _danni_in_combattimento(partita, c)):
        return True
    return False


def spara_i_segnalini(partita: Partita, nome: str) -> tuple[Carta, object, list[str]] | None:
    """Triskelion (e ogni «Remove a +1/+1 counter: deals 1 damage») che sta per andarsene (Divine Offering,
    Disenchant, Swords, Animate Dead distrutto, morte in combattimento): spara tutti i segnalini prima. Prima su una
    creatura avversaria che così muore (la più pericolosa), altrimenti in faccia all'avversario."""
    avversario = partita.avversario_di(nome)
    for c, ab in _abilita_pronte(partita, nome, "danno"):
        if not (ab.togli_segnalino and c.segnalini > 0 and sta_per_andarsene(partita, nome, c)):
            continue
        uccidibili = [v for v in avversario[Zona.CAMPO] if v.is_creatura and not v.protetta_da(c)
                      and 0 < _vita(v) - _danni_in_arrivo(partita, nome, v) <= c.segnalini * ab.danni
                      and ab.bersaglio in ("qualsiasi", "creatura")]
        if uccidibili:
            vittima = max(uccidibili, key=lambda v: (politiche.valore_bersaglio(partita, v), v.id))
            return c, ab, [f"carta:{vittima.id}"]
        if ab.bersaglio in ("qualsiasi", "giocatore"):
            return c, ab, [f"giocatore:{avversario.nome}"]
    return None


def scudo_da_alzare(partita: Partita, nome: str) -> tuple[Carta, object] | None:
    """Rasputin Dreamweaver: toglie segnalini sogno per prevenire i danni che lo ucciderebbero (magie e abilità in pila
    contro di lui, combattimento dopo i blocchi), solo se ne ha abbastanza per salvarlo."""
    comb = partita.combattimento
    for c, ab in _abilita_pronte(partita, nome, "previeni"):
        in_pila = sum(o.abilita.quante for o in partita.pila
                      if o.controllore == nome and o.carta is c and o.abilita and o.abilita.tipo == "previeni")
        danni = sum(_danni_oggetto(o) for o in partita.pila if o.controllore != nome and f"carta:{c.id}" in o.bersagli)
        if (comb and comb.bloccanti_dichiarati and not comb.danni_inflitti
                and (c.id in comb.attaccanti or c.id in comb.bloccanti())):
            danni += _danni_in_combattimento(partita, c)
        servono = danni - (_vita(c) - 1) - c.scudi_danno - in_pila
        if danni and 0 < servono <= c.sogni * ab.quante:
            return c, ab
    return None


def karakas_da_usare(partita: Partita, nome: str) -> tuple[Carta, object, list[str]] | None:
    """Karakas: salva una sua creatura leggendaria che sta per andarsene (torna in mano), oppure rimanda in mano la
    creatura leggendaria avversaria che la sta attaccando."""
    pronte = [(c, a) for c, a in _abilita_pronte(partita, nome, "rimbalza") if a.bersaglio == "creatura_leggendaria"]
    if not pronte:
        return None
    karakas, ab = pronte[0]
    for c in partita.giocatore(nome)[Zona.CAMPO]:
        if (bersaglio_legale(partita, ab.bersaglio, f"carta:{c.id}", karakas) and sta_per_andarsene(partita, nome, c)
                and not any(o.carta is karakas for o in partita.pila)):
            return karakas, ab, [f"carta:{c.id}"]
    comb = partita.combattimento
    if comb and comb.attaccanti_dichiarati and not comb.danni_inflitti and partita.giocatore_attivo.nome != nome:
        for i in comb.attaccanti:
            if (t := partita.trova_in_campo(i)) and bersaglio_legale(partita, ab.bersaglio, f"carta:{i}", karakas):
                return karakas, ab, [f"carta:{i}"]
    return None


# --- Mazzo Mono Blue (2026-12-22): Steal Artifact, Ashnod's Transmogrant, Diamond Valley ----------------------------

SOGLIA_FURTO = 6  # da qui in su (`valore_per_orb`: una creatura con forza 3) rubarlo viene prima delle creature
_UCCIDONO = {"Swords to Plowshares", "Terror", "Control Magic", "Steal Artifact", "Disenchant", "Shatter",
             "Divine Offering", "Crumble", "Desert Twister"}  # il suo bersaglio non sarà più suo


def _steal_pronto(partita: Partita, nome: str) -> Carta | None:
    return next((c for c in partita.giocatore(nome)[Zona.MANO]
                 if statici.is_aura_artefatto(c) and puo_lanciare(partita, nome, c) is None), None)


def furto_da_fare(partita: Partita, nome: str) -> tuple[Carta, Carta] | None:
    """Steal Artifact subito, prima delle creature, se c'è un artefatto che vale (o una creatura appena trasmutata)."""
    aura = _steal_pronto(partita, nome)
    preda = artefatto_da_rubare(partita, nome, aura) if aura else None
    return (aura, preda) if preda and politiche.valore_per_orb(preda) >= SOGLIA_FURTO else None


def _avversari_nello_scontro(partita: Partita, c: Carta) -> list[Carta]:
    """Dopo i blocchi e prima dei danni: chi blocca `c` o chi è bloccato da lei."""
    comb = partita.combattimento
    if not comb or not comb.bloccanti_dichiarati or comb.danni_inflitti:
        return []
    ids = comb.blocchi.get(c.id, []) if c.id in comb.attaccanti else [a for a, bl in comb.blocchi.items() if c.id in bl]
    return [t[1] for i in ids if (t := partita.trova_in_campo(i))]


def transmogrant_da_usare(partita: Partita, nome: str) -> tuple[Carta, object, list[str]] | None:
    """Ashnod's Transmogrant: +1/+1 su una sua creatura quando la salva da un danno in pila o le fa vincere lo scontro
    (dopo i blocchi); oppure, con Steal Artifact pronto in mano, sulla creatura avversaria migliore, per rubarla."""
    pronte = _abilita_pronte(partita, nome, "trasmuta")
    if not pronte or any(o.controllore == nome and o.abilita and o.abilita.tipo == "trasmuta" for o in partita.pila):
        return None
    fonte, ab = pronte[0]
    for c in partita.giocatore(nome)[Zona.CAMPO]:
        if not bersaglio_legale(partita, ab.bersaglio, f"carta:{c.id}", fonte):
            continue
        if partita.pila:
            cima = partita.pila[-1]
            if (cima.controllore != nome and f"carta:{c.id}" in cima.bersagli
                    and _vita(c) <= _danni_oggetto(cima) < _vita(c) + 1):
                return fonte, ab, [f"carta:{c.id}"]
        elif avversari := _avversari_nello_scontro(partita, c):
            senza, con = _esito_scontro(c, avversari, 0), _esito_scontro(c, avversari, 1)
            if (con[0] and not senza[0]) or (con[1] and not senza[1]):
                return fonte, ab, [f"carta:{c.id}"]
    if partita.pila or partita.giocatore_attivo.nome != nome or partita.fase not in FASI_PRINCIPALI:
        return None
    aura = _steal_pronto(partita, nome)
    if aura is None or furto_da_fare(partita, nome):  # c'è già un artefatto che vale il furto
        return None
    prede = [c for c in partita.avversario_di(nome)[Zona.CAMPO] if "Creature" in c.tipo and not c.protetta_da(aura)
             and bersaglio_legale(partita, ab.bersaglio, f"carta:{c.id}", fonte)
             and politiche.valore_per_orb(c) >= SOGLIA_FURTO]
    if not prede:
        return None
    return fonte, ab, [f"carta:{max(prede, key=lambda c: (politiche.valore_per_orb(c), c.id)).id}"]


def _persa_comunque(partita: Partita, nome: str, c: Carta) -> bool:
    """Una sua creatura che sta per morire, essere rubata o tornare al proprietario, senza uccidere chi ha davanti:
    sacrificarla non costa niente."""
    if c.scudi_rigenerazione:
        return False
    legati = {f"carta:{i}" for i in (c.id, c.rubata_da, c.rianimata_da) if i}
    for o in partita.pila:
        if o.abilita and o.abilita.tipo == "distruggi_tutto":
            return True
        if not o.abilita and not o.innesco and (
                o.carta.nome == "Wrath of God"
                or (o.carta.nome == "Shatterstorm" and "Artifact" in c.tipo_attuale)
                or (o.carta.nome == "Earthquake" and not c.ha("flying") and o.x >= _vita(c))):
            return True
        if o.controllore != nome and legati & set(o.bersagli):
            if (o.abilita.tipo in ("distruggi", "chaos_orb") if o.abilita else o.carta.nome in _UCCIDONO):
                return True
            if f"carta:{c.id}" in o.bersagli and 0 < _vita(c) <= _danni_oggetto(o):
                return True
    avversari = [] if partita.pila else _avversari_nello_scontro(partita, c)
    return bool(avversari) and not c.senza_danni_da_combattimento and _esito_scontro(c, avversari, 0) == (False, False)


def valle_da_usare(partita: Partita, nome: str) -> tuple[Carta, object, Carta] | None:
    """Diamond Valley: (valle, abilità, creatura) — la creatura persa comunque con più costituzione, oppure quella che
    basta a non farla morire per i danni in arrivo."""
    pronte = _abilita_pronte(partita, nome, "vita_costituzione")
    if not pronte:
        return None
    valle, ab = pronte[0]
    creature = sorted((c for c in partita.giocatore(nome)[Zona.CAMPO] if c.is_creatura and c.costituzione_attuale > 0),
                      key=lambda c: (c.costituzione_attuale, c.id), reverse=True)
    if persa := next((c for c in creature if _persa_comunque(partita, nome, c)), None):
        return valle, ab, persa
    in_arrivo = sum(o.vita for o in partita.pila if o.controllore == nome)
    margine = partita.giocatore(nome).vita + in_arrivo - danni_minacciati(partita, nome)
    if margine <= 0:
        salvano = [c for c in creature if margine + c.costituzione_attuale > 0]
        if salvano:  # quella che vale meno tra quelle che bastano
            return valle, ab, min(salvano, key=lambda c: (politiche.valore_per_orb(c), c.id))
    return None


def vecchio_da_usare(partita: Partita, nome: str) -> tuple[Carta, object, list[str]] | None:
    """Old Man of the Sea: prende la creatura avversaria migliore tra quelle non più forti di lui, nella sua fase
    principale oppure quando la sta attaccando (l'attaccante esce dal combattimento)."""
    pronte = _abilita_pronte(partita, nome, "prendi")
    if not pronte or partita.pila:
        return None
    vecchio, ab = pronte[0]
    comb = partita.combattimento
    mio_turno = partita.giocatore_attivo.nome == nome
    attaccata = not mio_turno and comb and comb.attaccanti_dichiarati and not comb.danni_inflitti
    if not attaccata and not (mio_turno and partita.fase in FASI_PRINCIPALI):
        return None
    prede = [c for c in partita.avversario_di(nome)[Zona.CAMPO]
             if bersaglio_legale(partita, ab.bersaglio, f"carta:{c.id}", vecchio) and politiche.valore_per_orb(c) >= 2
             and (c.id in comb.attaccanti if attaccata else "Creature" in c.tipo)]  # una Factory tornerebbe terra
    if not prede:
        return None
    return vecchio, ab, [f"carta:{max(prede, key=lambda c: (politiche.valore_per_orb(c), c.id)).id}"]


def tiene_la_creatura_presa(partita: Partita, nome: str, vecchio: Carta) -> bool:
    """Old Man of the Sea nello stap: resta tappato, tranne se dall'altra parte c'è una preda che vale molto di più."""
    trovato = partita.trova_in_campo(vecchio.trattiene[0]) if vecchio.trattiene else None
    if not trovato:
        return False
    altre = [politiche.valore_per_orb(c) for c in partita.avversario_di(nome)[Zona.CAMPO]
             if "Creature" in c.tipo and bersaglio_legale(partita, "creatura_non_piu_forte", f"carta:{c.id}", vecchio)]
    return max(altre, default=0) < politiche.valore_per_orb(trovato[1]) + 3


# ---------------------------------------------------------------------------------------------------------------
# Mishra's Factory tenuta per bloccare (2026-12-27, Marco: «se ho giù i Savannah Lions e l'avversaria ha in campo una
# Mishra, deve usarla per difendersi quando è in difficoltà, non per pagare le magie»). Tappata per il mana nel suo
# turno, la Factory resta tappata nel turno di lui e non può animarsi per bloccare. Quando è sotto pressione l'AI paga
# le magie con le altre fonti, lasciando stappate la Factory e una fonte per pagare l'animazione; se non ci riesce
# aspetta, tranne per le magie che la difendono comunque (creature, rimozioni sulle creature di lui).

PRESSIONE_VITA = 12  # con questa vita o meno è sempre «in difficoltà» se lui ha creature che la Factory ferma
PRESSIONE_TURNI = 4  # oppure se gli attaccanti che passano la ucciderebbero in questi turni


def factory_per_difendersi(partita: Partita, nome: str) -> Carta | None:
    """La Mishra's Factory (terra con «anima» che diventa una creatura da blocco) da NON tappare per il mana adesso:
    tapparla ora la lascerebbe tappata al prossimo attacco di lui, e lui ha creature che lei blocca bene mentre lei è
    sotto pressione. None se si può usare liberamente."""
    avversario = partita.avversario_di(nome)
    comb = partita.combattimento
    if partita.giocatore_attivo.nome != nome:  # turno di lui: dopo i blocchi tapparla non costa niente
        fase = partita.fase
        if ORDINE_FASI.index(fase) > ORDINE_FASI.index(Fase.COMBATTIMENTO) or (
                fase == Fase.COMBATTIMENTO and (comb is None or comb.bloccanti_dichiarati)):
            return None
    factory, anima = None, None
    for c in partita.giocatore(nome)[Zona.CAMPO]:
        if c.tappata or c.is_creatura or c.canzone:
            continue
        anima = next((ab for ab in analizza_abilita(c) if ab.tipo == "anima" and not ab.solo_in_combattimento), None)
        if anima is not None:
            factory = c
            break
    if factory is None:
        return None
    forza, costituzione = anima.forza, anima.costituzione
    if _si_pompa_da_sola(factory, anima):
        forza, costituzione = forza + 1, costituzione + 1
    attaccanti = [x for x in avversario[Zona.CAMPO] if x.is_creatura and not x.ha("defender")]
    fermabili = [x for x in attaccanti if not x.ha("flying") and x.forza_attuale > 0
                 and x.forza_attuale < costituzione and x.costituzione_attuale - x.danni <= forza]
    if not fermabili:
        return None
    # chi può già bloccare al posto della Factory (le sue creature che non muoiono bloccando)
    sue = [b for b in partita.giocatore(nome)[Zona.CAMPO] if b.is_creatura and not b.ha("defender")]
    liberi = [x for x in attaccanti
              if not any(b.costituzione_attuale - b.danni > x.forza_attuale and (b.ha("flying") or not x.ha("flying"))
                         for b in sue)]
    pressione = sum(x.forza_attuale for x in liberi)
    vita = partita.giocatore(nome).vita
    if not liberi or not any(x in liberi for x in fermabili):
        return None
    if vita <= PRESSIONE_VITA or pressione * PRESSIONE_TURNI >= vita:
        return factory
    return None


def pagamento_senza_la_factory(partita: Partita, nome: str, factory: Carta, costo: dict[str, int], artefatto: bool,
                               preferiti: str, esclusa: Carta | None = None) -> list | None:
    """Il mana per `costo` senza tappare la Factory e lasciando stappata una fonte che paghi la sua animazione
    (coppie (carta, colore) per azioni.lancia/attiva), o None se non si può."""
    g = partita.giocatore(nome)
    fonti = [f for f in fonti_di_mana(partita, nome, esclusa) if f.carta is not factory]
    anima = next(ab for ab in analizza_abilita(factory) if ab.tipo == "anima")
    costo_anima = mana.analizza_costo(anima.costo_mana) if anima.costo_mana else {}
    # prova a tenere da parte ogni fonte che da sola paga l'animazione (prima quelle che servono di meno)
    candidate = [None] if not costo_anima else sorted(
        (f for f in fonti if not f.sogno and mana.piano_pagamento({}, [f], costo_anima) is not None),
        key=lambda f: f.costo_d_uso, reverse=True)
    for tenuta in candidate:
        usabili = [f for f in fonti if f is not tenuta and (tenuta is None or f.carta is not tenuta.carta)]
        piano = azioni.piano_con_riserva_tenuta(g.riserva, usabili, costo, artefatto, preferiti)
        if piano is not None:
            return [(f.carta, colore) for f, colore in piano]
    return None


def _stesse_fonti(p: Partita, fonti: list | None) -> list | None:
    """Le stesse fonti scelte, ritrovate in una copia della partita (le prove della ricerca)."""
    if fonti is None:
        return None
    return [(trovata[1], colore) for carta, colore in fonti if (trovata := p.trova_in_campo(carta.id))]


def _magia_che_difende(partita: Partita, nome: str, carta: Carta, bersagli: list[str] | None) -> bool:
    """Una creatura (blocca anche lei) o una magia su una creatura di lui: si paga anche con la Factory."""
    return carta.is_creatura or _abilita_che_difende(partita, nome, carta, bersagli)


def _abilita_che_difende(partita: Partita, nome: str, fonte: Carta, bersagli: list[str] | None) -> bool:
    avversario = partita.avversario_di(nome)[Zona.CAMPO]
    for b in bersagli or []:
        if b.startswith("carta:") and any(c.id == b[6:] and c.is_creatura for c in avversario):
            return True
    return False


# --- Mazzo Acqua Alta (2026-12-28): Dandân, Phantasmal Terrain, Magical Hack, War Barge, Merfolk Assassin -----------

_PASSATERRE = {f"{t.lower()}walk": t for t in ("Plains", "Island", "Swamp", "Mountain", "Forest")}


def _solo_passaterra(aura: Carta) -> str | None:
    """Fishliver Oil: un'aura che dà solo una passaterra (la parola), altrimenti None."""
    effetti = statici.analizza_statici(aura)
    if len(effetti) != 1 or effetti[0].forza or effetti[0].costituzione or len(effetti[0].parole) != 1:
        return None
    parola = next(iter(effetti[0].parole))
    return parola if parola in _PASSATERRE else None


def _assassino_pronto(partita: Partita, nome: str, parola: str) -> bool:
    """Merfolk Assassin stappato: una creatura avversaria a cui si dà quella passaterra muore."""
    return any(ab.bersaglio == f"creatura_con_{parola}" for _, ab in _abilita_pronte(partita, nome, "distruggi"))


def terra_che_gli_serve(partita: Partita, nome: str) -> str | None:
    """Il tipo di terra che lei vorrebbe vedere dall'altra parte (Island per Dandân, Pirate Ship e chi ha islandwalk),
    contando campo e mano; None se l'avversario ce l'ha già o se non le serve."""
    g, avv = partita.giocatore(nome), partita.avversario_di(nome)
    for c in [*g[Zona.CAMPO], *g[Zona.MANO]]:
        if not c.is_creatura:
            continue
        tipi = [speciali.terra_per_attaccare(c), *(c.passaterre if c in g[Zona.CAMPO] else [])]
        for tipo in filter(None, tipi):
            if not speciali.controlla_tipo(avv, tipo):
                return tipo
    return None


def tipo_per_la_terra(partita: Partita, nome: str, terra: Carta) -> str:
    """Phantasmal Terrain: il tipo che le serve dall'altra parte, altrimenti quello del colore che lui usa di meno."""
    if serve := terra_che_gli_serve(partita, nome):
        return serve
    from app.ai.politiche import _colori_che_usa
    usati = _colori_che_usa(partita, partita.avversario_di(nome).nome)
    return min((t for t in mana.TERRE_BASE if t not in terra.tipo_attuale.split()),
               key=lambda t: usati.get(mana.TERRE_BASE[t], 0))


def terreno_su(partita: Partita, nome: str, terre: list[Carta]) -> Carta | None:
    """Phantasmal Terrain: se le serve un'Isola dall'altra parte su qualunque sua terra (la migliore), altrimenti solo
    dove gli toglie davvero qualcosa, come Evil Presence."""
    libere = [c for c in terre if not c.palude]
    if serve := terra_che_gli_serve(partita, nome):
        return max((c for c in libere if serve not in c.tipo_attuale.split()), key=valore_terra, default=None)
    return presenza_su(partita, nome, libere)


def creatura_per_l_olio(partita: Partita, nome: str, aura: Carta, parola: str) -> Carta | None:
    """Fishliver Oil: con Merfolk Assassin pronto sulla creatura avversaria migliore (che poi muore); altrimenti sulla sua
    più forte, solo se l'avversario controlla la terra giusta."""
    avv = partita.avversario_di(nome)
    if _assassino_pronto(partita, nome, parola):
        prede = [c for c in avv[Zona.CAMPO] if "Creature" in c.tipo and not c.protetta_da(aura) and not c.ha(parola)
                 and politiche.valore_per_orb(c) >= 4]
        if prede:
            return max(prede, key=politiche.valore_per_orb)
    if not speciali.controlla_tipo(avv, _PASSATERRE[parola]):
        return None
    mie = [c for c in partita.giocatore(nome)[Zona.CAMPO] if c.is_creatura and "Creature" in c.tipo and not c.ha(parola)
           and not c.protetta_da(aura) and c.forza_attuale >= 2]
    return max(mie, key=lambda c: (c.forza_attuale, c.costituzione_attuale)) if mie else None


def barca_da_usare(partita: Partita, nome: str) -> tuple[Carta, object, list[str]] | None:
    """War Barge: con Merfolk Assassin pronto sulla creatura avversaria migliore; altrimenti, prima di attaccare, sulla
    sua creatura più forte se l'avversario ha la terra giusta e qualcuno che la bloccherebbe."""
    pronte = _abilita_pronte(partita, nome, "passaterra")
    if not pronte or partita.pila:
        return None
    barca, ab = pronte[0]
    parola, avv = ab.tipo_animato, partita.avversario_di(nome)
    legale = lambda c: bersaglio_legale(partita, ab.bersaglio, f"carta:{c.id}", barca) and not c.ha(parola)  # noqa: E731
    if _assassino_pronto(partita, nome, parola):
        prede = [c for c in avv[Zona.CAMPO] if c.is_creatura and legale(c) and politiche.valore_per_orb(c) >= 2]
        if prede:
            return barca, ab, [f"carta:{max(prede, key=politiche.valore_per_orb).id}"]
    if (partita.giocatore_attivo.nome != nome or partita.fase != Fase.PRINCIPALE_1
            or not speciali.controlla_tipo(avv, _PASSATERRE[parola])):
        return None
    bloccanti = combattimento.possibili_bloccanti(partita, avv.nome)
    mie = [c for c in combattimento.possibili_attaccanti(partita, nome) if c.forza_attuale >= 3 and legale(c)
           and any(combattimento.puo_bloccare_contro(partita, avv.nome, b, c) is None for b in bloccanti)]
    return (barca, ab, [f"carta:{max(mie, key=lambda c: c.forza_attuale).id}"]) if mie else None


def opzione_automatica(partita: Partita, nome: str, opzioni: dict[str, str]) -> str | None:
    """Le Scelte che non sono una carta (tipo di terra di Phantasmal Terrain, parole di Magical Hack): la chiave
    migliore; None se le opzioni sono di un altro genere."""
    prima = next(iter(opzioni), "")
    if prima.startswith("fork_"):  # nelle prove della ricerca: la copia di Fork dell'umano
        return prima
    if prima.startswith("tipo_"):
        aura = partita.trova_in_campo(prima.split(":")[1])
        terra = partita.trova_in_campo(aura[1].attaccata_a or "") if aura else None
        if not terra:
            return prima
        return f"tipo_{tipo_per_la_terra(partita, nome, terra[1]).lower()}:{aura[1].id}"
    if prima.startswith("hack_"):
        serve = terra_che_gli_serve(partita, nome) or "Island"
        return next((k for k in opzioni if k.split(":")[0].endswith(f"_{serve.lower()}")), prima)
    return None
